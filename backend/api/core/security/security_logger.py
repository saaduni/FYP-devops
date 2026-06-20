"""Security Logger for comprehensive security event logging and monitoring.

This module provides structured logging for security-relevant events including:
- Authentication failures
- Rate limit violations
- Invalid input detection
- Connection lifecycle events
- Suspicious pattern detection and alerting

The logger ensures sensitive data (passwords, JWT tokens) is never logged.
"""

import logging
import json
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from collections import defaultdict, deque
from dataclasses import dataclass, asdict
from enum import Enum


class SecurityEventType(str, Enum):
    """Types of security events that can be logged."""
    AUTH_FAILURE = "auth_failure"
    RATE_LIMIT_VIOLATION = "rate_limit_violation"
    INVALID_INPUT = "invalid_input"
    CONNECTION_ESTABLISHED = "connection_established"
    CONNECTION_TERMINATED = "connection_terminated"
    SUSPICIOUS_PATTERN = "suspicious_pattern"
    TOKEN_EXPIRED = "token_expired"
    UNAUTHORIZED_ACCESS = "unauthorized_access"


class AlertLevel(str, Enum):
    """Alert severity levels."""
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class SecurityEvent:
    """Structured security event data."""
    event_type: SecurityEventType
    timestamp: str
    ip_address: Optional[str] = None
    user_id: Optional[str] = None
    tenant_id: Optional[str] = None
    reason: Optional[str] = None
    details: Optional[Dict[str, Any]] = None
    alert_level: AlertLevel = AlertLevel.INFO
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert event to dictionary for logging."""
        return {k: v for k, v in asdict(self).items() if v is not None}


class SecurityLogger:
    """Service for logging security events and detecting suspicious patterns.
    
    Features:
    - Structured logging with consistent format
    - Automatic sensitive data filtering
    - Suspicious pattern detection (repeated failures)
    - Alert mechanism for critical security events
    - Connection lifecycle tracking
    
    The logger maintains in-memory tracking of recent events to detect patterns
    like repeated authentication failures from the same IP or user.
    """
    
    # Thresholds for suspicious pattern detection
    MAX_AUTH_FAILURES_PER_IP = 5  # Within time window
    MAX_AUTH_FAILURES_PER_USER = 3  # Within time window
    PATTERN_DETECTION_WINDOW_SECONDS = 300  # 5 minutes
    MAX_RATE_LIMIT_VIOLATIONS = 3  # Within time window
    
    # Sensitive data patterns to filter from logs
    SENSITIVE_PATTERNS = [
        "password",
        "token",
        "jwt",
        "secret",
        "api_key",
        "apikey",
        "authorization",
        "auth",
        "bearer",
    ]
    
    def __init__(self, logger_name: str = "security"):
        """Initialize security logger.
        
        Args:
            logger_name: Name for the logger instance
        """
        self.logger = logging.getLogger(logger_name)
        self.logger.setLevel(logging.INFO)
        
        # Configure structured logging format
        if not self.logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            )
            handler.setFormatter(formatter)
            self.logger.addHandler(handler)
        
        # In-memory tracking for pattern detection
        # Using deque for efficient FIFO operations
        self._auth_failures_by_ip: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self._auth_failures_by_user: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self._rate_limit_violations: Dict[str, deque] = defaultdict(lambda: deque(maxlen=100))
        self._active_connections: Dict[str, SecurityEvent] = {}
    
    def _get_timestamp(self) -> str:
        """Get current timestamp in ISO format with UTC timezone."""
        return datetime.now(timezone.utc).isoformat()
    
    def _sanitize_data(self, data: Any) -> Any:
        """Remove sensitive data from log entries.
        
        Args:
            data: Data to sanitize (can be dict, list, str, or primitive)
            
        Returns:
            Sanitized data with sensitive fields masked
        """
        if isinstance(data, dict):
            sanitized = {}
            for key, value in data.items():
                # Check if key contains sensitive pattern
                key_lower = key.lower()
                if any(pattern in key_lower for pattern in self.SENSITIVE_PATTERNS):
                    sanitized[key] = "[REDACTED]"
                else:
                    sanitized[key] = self._sanitize_data(value)
            return sanitized
        elif isinstance(data, list):
            return [self._sanitize_data(item) for item in data]
        elif isinstance(data, str):
            # Mask potential JWT tokens (format: xxx.yyy.zzz)
            if '.' in data and len(data) > 50:
                parts = data.split('.')
                if len(parts) == 3:
                    return f"{parts[0][:10]}...[REDACTED]"
            return data
        else:
            return data
    
    def _log_event(self, event: SecurityEvent):
        """Log a security event with appropriate level.
        
        Args:
            event: Security event to log
        """
        # Sanitize event data
        event_dict = event.to_dict()
        sanitized_event = self._sanitize_data(event_dict)
        
        # Format as JSON for structured logging
        log_message = json.dumps(sanitized_event, default=str)
        
        # Log at appropriate level
        if event.alert_level == AlertLevel.CRITICAL:
            self.logger.critical(log_message)
        elif event.alert_level == AlertLevel.WARNING:
            self.logger.warning(log_message)
        else:
            self.logger.info(log_message)
    
    def _clean_old_events(self, event_queue: deque) -> deque:
        """Remove events outside the detection window.
        
        Args:
            event_queue: Queue of timestamped events
            
        Returns:
            Cleaned queue with only recent events
        """
        current_time = datetime.now(timezone.utc)
        cutoff_time = current_time.timestamp() - self.PATTERN_DETECTION_WINDOW_SECONDS
        
        # Remove old events from the front of the queue
        while event_queue and event_queue[0] < cutoff_time:
            event_queue.popleft()
        
        return event_queue
    
    def _check_suspicious_auth_pattern(self, ip_address: Optional[str], user_id: Optional[str]) -> bool:
        """Check if authentication failures indicate suspicious pattern.
        
        Args:
            ip_address: IP address of the failed attempt
            user_id: User ID of the failed attempt
            
        Returns:
            True if suspicious pattern detected
        """
        suspicious = False
        
        # Check IP-based failures
        if ip_address:
            self._auth_failures_by_ip[ip_address] = self._clean_old_events(
                self._auth_failures_by_ip[ip_address]
            )
            if len(self._auth_failures_by_ip[ip_address]) >= self.MAX_AUTH_FAILURES_PER_IP:
                suspicious = True
        
        # Check user-based failures
        if user_id:
            self._auth_failures_by_user[user_id] = self._clean_old_events(
                self._auth_failures_by_user[user_id]
            )
            if len(self._auth_failures_by_user[user_id]) >= self.MAX_AUTH_FAILURES_PER_USER:
                suspicious = True
        
        return suspicious
    
    def _check_rate_limit_pattern(self, identifier: str) -> bool:
        """Check if rate limit violations indicate suspicious pattern.
        
        Args:
            identifier: User ID or connection ID
            
        Returns:
            True if suspicious pattern detected
        """
        self._rate_limit_violations[identifier] = self._clean_old_events(
            self._rate_limit_violations[identifier]
        )
        return len(self._rate_limit_violations[identifier]) >= self.MAX_RATE_LIMIT_VIOLATIONS
    
    def log_auth_failure(
        self,
        ip_address: str,
        reason: str,
        user_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        additional_details: Optional[Dict[str, Any]] = None
    ):
        """Log authentication failure event.
        
        Args:
            ip_address: IP address of the failed authentication attempt
            reason: Reason for authentication failure
            user_id: Optional user ID if available
            tenant_id: Optional tenant ID if available
            additional_details: Optional additional context
        """
        timestamp = self._get_timestamp()
        current_time = datetime.now(timezone.utc).timestamp()
        
        # Track failure for pattern detection
        if ip_address:
            self._auth_failures_by_ip[ip_address].append(current_time)
        if user_id:
            self._auth_failures_by_user[user_id].append(current_time)
        
        # Check for suspicious patterns
        is_suspicious = self._check_suspicious_auth_pattern(ip_address, user_id)
        
        event = SecurityEvent(
            event_type=SecurityEventType.AUTH_FAILURE,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            tenant_id=tenant_id,
            reason=reason,
            details=additional_details,
            alert_level=AlertLevel.WARNING if is_suspicious else AlertLevel.INFO
        )
        
        self._log_event(event)
        
        # Send alert if suspicious pattern detected
        if is_suspicious:
            self._send_suspicious_pattern_alert(
                pattern_type="repeated_auth_failures",
                ip_address=ip_address,
                user_id=user_id,
                details={
                    "failure_count_by_ip": len(self._auth_failures_by_ip.get(ip_address, [])),
                    "failure_count_by_user": len(self._auth_failures_by_user.get(user_id, [])) if user_id else 0
                }
            )
    
    def log_rate_limit_violation(
        self,
        user_id: str,
        violation_type: str,
        ip_address: Optional[str] = None,
        connection_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        additional_details: Optional[Dict[str, Any]] = None
    ):
        """Log rate limit violation event.
        
        Args:
            user_id: User ID that violated rate limit
            violation_type: Type of rate limit violated (e.g., 'connection_limit', 'message_rate')
            ip_address: Optional IP address
            connection_id: Optional connection identifier
            tenant_id: Optional tenant ID
            additional_details: Optional additional context
        """
        timestamp = self._get_timestamp()
        current_time = datetime.now(timezone.utc).timestamp()
        
        # Track violation for pattern detection
        identifier = connection_id or user_id
        self._rate_limit_violations[identifier].append(current_time)
        
        # Check for suspicious patterns
        is_suspicious = self._check_rate_limit_pattern(identifier)
        
        details = {
            "violation_type": violation_type,
            "connection_id": connection_id,
            **(additional_details or {})
        }
        
        event = SecurityEvent(
            event_type=SecurityEventType.RATE_LIMIT_VIOLATION,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            tenant_id=tenant_id,
            reason=f"Rate limit exceeded: {violation_type}",
            details=details,
            alert_level=AlertLevel.WARNING if is_suspicious else AlertLevel.INFO
        )
        
        self._log_event(event)
        
        # Send alert if suspicious pattern detected
        if is_suspicious:
            self._send_suspicious_pattern_alert(
                pattern_type="repeated_rate_limit_violations",
                user_id=user_id,
                ip_address=ip_address,
                details={
                    "violation_count": len(self._rate_limit_violations[identifier]),
                    "violation_type": violation_type
                }
            )
    
    def log_invalid_input(
        self,
        input_sample: str,
        reason: str,
        ip_address: Optional[str] = None,
        user_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        threat_types: Optional[List[str]] = None
    ):
        """Log invalid input detection event.
        
        Args:
            input_sample: Sanitized sample of the invalid input (first 200 chars)
            reason: Reason why input was rejected
            ip_address: Optional IP address
            user_id: Optional user ID
            tenant_id: Optional tenant ID
            threat_types: Optional list of detected threat types
        """
        timestamp = self._get_timestamp()
        
        # Sanitize and truncate input sample
        sanitized_sample = self._sanitize_data(input_sample)
        if isinstance(sanitized_sample, str) and len(sanitized_sample) > 200:
            sanitized_sample = sanitized_sample[:200] + "...[truncated]"
        
        details = {
            "input_sample": sanitized_sample,
            "threat_types": threat_types or []
        }
        
        event = SecurityEvent(
            event_type=SecurityEventType.INVALID_INPUT,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            tenant_id=tenant_id,
            reason=reason,
            details=details,
            alert_level=AlertLevel.WARNING if threat_types else AlertLevel.INFO
        )
        
        self._log_event(event)
    
    def log_connection_established(
        self,
        user_id: str,
        tenant_id: str,
        connection_id: str,
        ip_address: Optional[str] = None,
        additional_details: Optional[Dict[str, Any]] = None
    ):
        """Log connection establishment event.
        
        Args:
            user_id: User ID establishing connection
            tenant_id: Tenant ID for the connection
            connection_id: Unique connection identifier
            ip_address: Optional IP address
            additional_details: Optional additional context
        """
        timestamp = self._get_timestamp()
        
        details = {
            "connection_id": connection_id,
            **(additional_details or {})
        }
        
        event = SecurityEvent(
            event_type=SecurityEventType.CONNECTION_ESTABLISHED,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            tenant_id=tenant_id,
            reason="WebSocket connection established",
            details=details,
            alert_level=AlertLevel.INFO
        )
        
        # Store connection info for lifecycle tracking
        self._active_connections[connection_id] = event
        
        self._log_event(event)
    
    def log_connection_terminated(
        self,
        connection_id: str,
        reason: str,
        user_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        additional_details: Optional[Dict[str, Any]] = None
    ):
        """Log connection termination event.
        
        Args:
            connection_id: Unique connection identifier
            reason: Reason for connection termination
            user_id: Optional user ID
            tenant_id: Optional tenant ID
            ip_address: Optional IP address
            additional_details: Optional additional context
        """
        timestamp = self._get_timestamp()
        
        # Get connection info if available
        connection_info = self._active_connections.pop(connection_id, None)
        if connection_info and not user_id:
            user_id = connection_info.user_id
        if connection_info and not tenant_id:
            tenant_id = connection_info.tenant_id
        
        details = {
            "connection_id": connection_id,
            **(additional_details or {})
        }
        
        event = SecurityEvent(
            event_type=SecurityEventType.CONNECTION_TERMINATED,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            tenant_id=tenant_id,
            reason=reason,
            details=details,
            alert_level=AlertLevel.INFO
        )
        
        self._log_event(event)
    
    def _send_suspicious_pattern_alert(
        self,
        pattern_type: str,
        ip_address: Optional[str] = None,
        user_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        """Send alert for suspicious pattern detection.
        
        Args:
            pattern_type: Type of suspicious pattern detected
            ip_address: Optional IP address involved
            user_id: Optional user ID involved
            details: Optional additional details
        """
        timestamp = self._get_timestamp()
        
        event = SecurityEvent(
            event_type=SecurityEventType.SUSPICIOUS_PATTERN,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            reason=f"Suspicious pattern detected: {pattern_type}",
            details=details,
            alert_level=AlertLevel.CRITICAL
        )
        
        self._log_event(event)
    
    def log_token_expired(
        self,
        user_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        additional_details: Optional[Dict[str, Any]] = None
    ):
        """Log token expiration event.
        
        Args:
            user_id: Optional user ID
            tenant_id: Optional tenant ID
            ip_address: Optional IP address
            additional_details: Optional additional context
        """
        timestamp = self._get_timestamp()
        
        event = SecurityEvent(
            event_type=SecurityEventType.TOKEN_EXPIRED,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            tenant_id=tenant_id,
            reason="JWT token expired",
            details=additional_details,
            alert_level=AlertLevel.INFO
        )
        
        self._log_event(event)
    
    def log_unauthorized_access(
        self,
        user_id: str,
        tenant_id: str,
        resource: str,
        reason: str,
        ip_address: Optional[str] = None,
        additional_details: Optional[Dict[str, Any]] = None
    ):
        """Log unauthorized access attempt.
        
        Args:
            user_id: User ID attempting access
            tenant_id: Tenant ID of the user
            resource: Resource being accessed
            reason: Reason for denial
            ip_address: Optional IP address
            additional_details: Optional additional context
        """
        timestamp = self._get_timestamp()
        
        details = {
            "resource": resource,
            **(additional_details or {})
        }
        
        event = SecurityEvent(
            event_type=SecurityEventType.UNAUTHORIZED_ACCESS,
            timestamp=timestamp,
            ip_address=ip_address,
            user_id=user_id,
            tenant_id=tenant_id,
            reason=reason,
            details=details,
            alert_level=AlertLevel.WARNING
        )
        
        self._log_event(event)
    
    def get_active_connections_count(self) -> int:
        """Get count of currently active connections.
        
        Returns:
            Number of active connections being tracked
        """
        return len(self._active_connections)
    
    def get_recent_auth_failures(self, ip_address: Optional[str] = None, user_id: Optional[str] = None) -> int:
        """Get count of recent authentication failures.
        
        Args:
            ip_address: Optional IP address to filter by
            user_id: Optional user ID to filter by
            
        Returns:
            Count of recent failures within detection window
        """
        if ip_address:
            self._auth_failures_by_ip[ip_address] = self._clean_old_events(
                self._auth_failures_by_ip[ip_address]
            )
            return len(self._auth_failures_by_ip[ip_address])
        elif user_id:
            self._auth_failures_by_user[user_id] = self._clean_old_events(
                self._auth_failures_by_user[user_id]
            )
            return len(self._auth_failures_by_user[user_id])
        return 0


# Global singleton instance
_security_logger_instance = None


def get_security_logger() -> SecurityLogger:
    """Get or create the global security logger instance.
    
    Returns:
        SecurityLogger: The global security logger instance
    """
    global _security_logger_instance
    if _security_logger_instance is None:
        _security_logger_instance = SecurityLogger()
    return _security_logger_instance
