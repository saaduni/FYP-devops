"""Unit tests for security logger."""

import pytest
import json
import time
from datetime import datetime, timezone
from unittest.mock import Mock, patch, MagicMock
from backend.api.core.security.security_logger import (
    SecurityLogger,
    SecurityEvent,
    SecurityEventType,
    AlertLevel,
    get_security_logger
)


class TestSecurityEvent:
    """Tests for SecurityEvent dataclass."""
    
    def test_security_event_creation(self):
        """Test creating a security event with all fields."""
        event = SecurityEvent(
            event_type=SecurityEventType.AUTH_FAILURE,
            timestamp="2024-01-01T00:00:00Z",
            ip_address="192.168.1.1",
            user_id="user123",
            tenant_id="tenant456",
            reason="Invalid credentials",
            details={"attempt": 1},
            alert_level=AlertLevel.WARNING
        )
        
        assert event.event_type == SecurityEventType.AUTH_FAILURE
        assert event.ip_address == "192.168.1.1"
        assert event.user_id == "user123"
        assert event.tenant_id == "tenant456"
        assert event.reason == "Invalid credentials"
        assert event.details == {"attempt": 1}
        assert event.alert_level == AlertLevel.WARNING
    
    def test_security_event_to_dict(self):
        """Test converting security event to dictionary."""
        event = SecurityEvent(
            event_type=SecurityEventType.AUTH_FAILURE,
            timestamp="2024-01-01T00:00:00Z",
            ip_address="192.168.1.1",
            reason="Invalid credentials"
        )
        
        event_dict = event.to_dict()
        
        assert event_dict["event_type"] == SecurityEventType.AUTH_FAILURE
        assert event_dict["timestamp"] == "2024-01-01T00:00:00Z"
        assert event_dict["ip_address"] == "192.168.1.1"
        assert event_dict["reason"] == "Invalid credentials"
        # Optional fields with None should not be in dict
        assert "user_id" not in event_dict or event_dict["user_id"] is None


class TestSecurityLogger:
    """Tests for SecurityLogger class."""
    
    @pytest.fixture
    def logger(self):
        """Create a fresh security logger instance for each test."""
        return SecurityLogger(logger_name="test_security")
    
    def test_logger_initialization(self, logger):
        """Test security logger initializes correctly."""
        assert logger.logger.name == "test_security"
        assert logger.logger.level == 20  # INFO level
        assert len(logger._auth_failures_by_ip) == 0
        assert len(logger._auth_failures_by_user) == 0
        assert len(logger._active_connections) == 0
    
    def test_sanitize_sensitive_dict_data(self, logger):
        """Test sanitization removes sensitive data from dictionaries."""
        data = {
            "username": "john",
            "password": "secret123",
            "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature",
            "api_key": "sk_live_123456",
            "normal_field": "safe_value"
        }
        
        sanitized = logger._sanitize_data(data)
        
        assert sanitized["username"] == "john"
        assert sanitized["password"] == "[REDACTED]"
        assert sanitized["token"] == "[REDACTED]"
        assert sanitized["api_key"] == "[REDACTED]"
        assert sanitized["normal_field"] == "safe_value"
    
    def test_sanitize_jwt_token_string(self, logger):
        """Test sanitization masks JWT tokens in strings."""
        token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
        
        sanitized = logger._sanitize_data(token)
        
        assert sanitized.startswith("eyJhbGciOi")
        assert "[REDACTED]" in sanitized
        assert len(sanitized) < len(token)
    
    def test_sanitize_nested_structures(self, logger):
        """Test sanitization works on nested data structures."""
        data = {
            "user": {
                "name": "john",
                "password": "secret"
            },
            "tokens": ["token1", "token2"],
            "metadata": {
                "jwt": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature"
            }
        }
        
        sanitized = logger._sanitize_data(data)
        
        assert sanitized["user"]["name"] == "john"
        assert sanitized["user"]["password"] == "[REDACTED]"
        assert sanitized["metadata"]["jwt"] == "[REDACTED]"
    
    def test_log_auth_failure_basic(self, logger):
        """Test logging authentication failure."""
        with patch.object(logger.logger, 'info') as mock_log:
            logger.log_auth_failure(
                ip_address="192.168.1.1",
                reason="Invalid credentials",
                user_id="user123",
                tenant_id="tenant456"
            )
            
            # Verify log was called
            assert mock_log.called
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.AUTH_FAILURE
            assert log_data["ip_address"] == "192.168.1.1"
            assert log_data["user_id"] == "user123"
            assert log_data["tenant_id"] == "tenant456"
            assert log_data["reason"] == "Invalid credentials"
    
    def test_log_auth_failure_tracks_attempts(self, logger):
        """Test authentication failures are tracked for pattern detection."""
        logger.log_auth_failure(
            ip_address="192.168.1.1",
            reason="Invalid credentials"
        )
        
        assert len(logger._auth_failures_by_ip["192.168.1.1"]) == 1
        
        # Add more failures
        for _ in range(4):
            logger.log_auth_failure(
                ip_address="192.168.1.1",
                reason="Invalid credentials"
            )
        
        assert len(logger._auth_failures_by_ip["192.168.1.1"]) == 5
    
    def test_suspicious_pattern_detection_by_ip(self, logger):
        """Test suspicious pattern alert for repeated failures from same IP."""
        with patch.object(logger.logger, 'critical') as mock_critical:
            # Trigger 5 failures to reach threshold
            for i in range(5):
                logger.log_auth_failure(
                    ip_address="192.168.1.1",
                    reason="Invalid credentials"
                )
            
            # Should trigger suspicious pattern alert
            assert mock_critical.called
            log_message = mock_critical.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.SUSPICIOUS_PATTERN
            assert "repeated_auth_failures" in log_data["reason"]
    
    def test_suspicious_pattern_detection_by_user(self, logger):
        """Test suspicious pattern alert for repeated failures for same user."""
        with patch.object(logger.logger, 'critical') as mock_critical:
            # Trigger 3 failures to reach threshold
            for i in range(3):
                logger.log_auth_failure(
                    ip_address=f"192.168.1.{i}",  # Different IPs
                    user_id="user123",
                    reason="Invalid credentials"
                )
            
            # Should trigger suspicious pattern alert
            assert mock_critical.called
    
    def test_log_rate_limit_violation(self, logger):
        """Test logging rate limit violation."""
        with patch.object(logger.logger, 'info') as mock_log:
            logger.log_rate_limit_violation(
                user_id="user123",
                violation_type="message_rate",
                ip_address="192.168.1.1",
                connection_id="conn_456",
                tenant_id="tenant789"
            )
            
            assert mock_log.called
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.RATE_LIMIT_VIOLATION
            assert log_data["user_id"] == "user123"
            assert log_data["ip_address"] == "192.168.1.1"
            assert log_data["details"]["violation_type"] == "message_rate"
            assert log_data["details"]["connection_id"] == "conn_456"
    
    def test_rate_limit_violation_pattern_detection(self, logger):
        """Test suspicious pattern detection for repeated rate limit violations."""
        with patch.object(logger.logger, 'critical') as mock_critical:
            # Trigger 3 violations to reach threshold
            for i in range(3):
                logger.log_rate_limit_violation(
                    user_id="user123",
                    violation_type="message_rate",
                    connection_id="conn_456"
                )
            
            # Should trigger suspicious pattern alert
            assert mock_critical.called
    
    def test_log_invalid_input(self, logger):
        """Test logging invalid input detection."""
        with patch.object(logger.logger, 'warning') as mock_log:
            logger.log_invalid_input(
                input_sample="<script>alert('xss')</script>",
                reason="XSS attempt detected",
                ip_address="192.168.1.1",
                user_id="user123",
                threat_types=["XSS"]
            )
            
            assert mock_log.called
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.INVALID_INPUT
            assert log_data["reason"] == "XSS attempt detected"
            assert log_data["details"]["threat_types"] == ["XSS"]
            assert "input_sample" in log_data["details"]
    
    def test_log_invalid_input_truncates_long_samples(self, logger):
        """Test invalid input samples are truncated to prevent log bloat."""
        long_input = "A" * 500
        
        with patch.object(logger.logger, 'info') as mock_log:
            logger.log_invalid_input(
                input_sample=long_input,
                reason="Input too long"
            )
            
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            sample = log_data["details"]["input_sample"]
            assert len(sample) <= 220  # 200 chars + "[truncated]"
            assert "[truncated]" in sample
    
    def test_log_connection_established(self, logger):
        """Test logging connection establishment."""
        with patch.object(logger.logger, 'info') as mock_log:
            logger.log_connection_established(
                user_id="user123",
                tenant_id="tenant456",
                connection_id="conn_789",
                ip_address="192.168.1.1"
            )
            
            assert mock_log.called
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.CONNECTION_ESTABLISHED
            assert log_data["user_id"] == "user123"
            assert log_data["tenant_id"] == "tenant456"
            assert log_data["details"]["connection_id"] == "conn_789"
            
            # Verify connection is tracked
            assert "conn_789" in logger._active_connections
    
    def test_log_connection_terminated(self, logger):
        """Test logging connection termination."""
        # First establish a connection
        logger.log_connection_established(
            user_id="user123",
            tenant_id="tenant456",
            connection_id="conn_789",
            ip_address="192.168.1.1"
        )
        
        with patch.object(logger.logger, 'info') as mock_log:
            logger.log_connection_terminated(
                connection_id="conn_789",
                reason="Client disconnected"
            )
            
            assert mock_log.called
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.CONNECTION_TERMINATED
            assert log_data["reason"] == "Client disconnected"
            assert log_data["details"]["connection_id"] == "conn_789"
            
            # Verify connection is removed from tracking
            assert "conn_789" not in logger._active_connections
    
    def test_log_connection_terminated_retrieves_user_info(self, logger):
        """Test connection termination retrieves user info from established connection."""
        # Establish connection
        logger.log_connection_established(
            user_id="user123",
            tenant_id="tenant456",
            connection_id="conn_789"
        )
        
        with patch.object(logger.logger, 'info') as mock_log:
            # Terminate without providing user_id/tenant_id
            logger.log_connection_terminated(
                connection_id="conn_789",
                reason="Timeout"
            )
            
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            # Should retrieve from stored connection info
            assert log_data["user_id"] == "user123"
            assert log_data["tenant_id"] == "tenant456"
    
    def test_log_token_expired(self, logger):
        """Test logging token expiration."""
        with patch.object(logger.logger, 'info') as mock_log:
            logger.log_token_expired(
                user_id="user123",
                tenant_id="tenant456",
                ip_address="192.168.1.1"
            )
            
            assert mock_log.called
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.TOKEN_EXPIRED
            assert log_data["reason"] == "JWT token expired"
    
    def test_log_unauthorized_access(self, logger):
        """Test logging unauthorized access attempt."""
        with patch.object(logger.logger, 'warning') as mock_log:
            logger.log_unauthorized_access(
                user_id="user123",
                tenant_id="tenant456",
                resource="deployment_789",
                reason="Cross-tenant access denied",
                ip_address="192.168.1.1"
            )
            
            assert mock_log.called
            log_message = mock_log.call_args[0][0]
            log_data = json.loads(log_message)
            
            assert log_data["event_type"] == SecurityEventType.UNAUTHORIZED_ACCESS
            assert log_data["reason"] == "Cross-tenant access denied"
            assert log_data["details"]["resource"] == "deployment_789"
    
    def test_get_active_connections_count(self, logger):
        """Test getting count of active connections."""
        assert logger.get_active_connections_count() == 0
        
        logger.log_connection_established("user1", "tenant1", "conn1")
        assert logger.get_active_connections_count() == 1
        
        logger.log_connection_established("user2", "tenant1", "conn2")
        assert logger.get_active_connections_count() == 2
        
        logger.log_connection_terminated("conn1", "Disconnected")
        assert logger.get_active_connections_count() == 1
    
    def test_get_recent_auth_failures_by_ip(self, logger):
        """Test getting count of recent auth failures by IP."""
        ip = "192.168.1.1"
        
        assert logger.get_recent_auth_failures(ip_address=ip) == 0
        
        logger.log_auth_failure(ip_address=ip, reason="Test")
        assert logger.get_recent_auth_failures(ip_address=ip) == 1
        
        logger.log_auth_failure(ip_address=ip, reason="Test")
        assert logger.get_recent_auth_failures(ip_address=ip) == 2
    
    def test_get_recent_auth_failures_by_user(self, logger):
        """Test getting count of recent auth failures by user."""
        user_id = "user123"
        
        assert logger.get_recent_auth_failures(user_id=user_id) == 0
        
        logger.log_auth_failure(ip_address="192.168.1.1", user_id=user_id, reason="Test")
        assert logger.get_recent_auth_failures(user_id=user_id) == 1
    
    def test_clean_old_events(self, logger):
        """Test old events are cleaned from tracking queues."""
        # Manually add old events (outside detection window)
        old_timestamp = time.time() - (logger.PATTERN_DETECTION_WINDOW_SECONDS + 100)
        logger._auth_failures_by_ip["192.168.1.1"].append(old_timestamp)
        
        # Add recent event
        logger.log_auth_failure(ip_address="192.168.1.1", reason="Test")
        
        # Clean should remove old event
        cleaned = logger._clean_old_events(logger._auth_failures_by_ip["192.168.1.1"])
        
        # Should only have the recent event
        assert len(cleaned) == 1
    
    def test_sensitive_data_never_logged(self, logger):
        """Test that sensitive data is never logged."""
        with patch.object(logger.logger, 'info') as mock_log:
            logger.log_auth_failure(
                ip_address="192.168.1.1",
                reason="Invalid credentials",
                additional_details={
                    "password": "secret123",
                    "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature",
                    "username": "john"
                }
            )
            
            log_message = mock_log.call_args[0][0]
            
            # Verify sensitive data is not in log
            assert "secret123" not in log_message
            assert "payload.signature" not in log_message
            assert "[REDACTED]" in log_message
            assert "john" in log_message  # Non-sensitive data should be present


class TestGetSecurityLogger:
    """Tests for get_security_logger singleton function."""
    
    def test_get_security_logger_returns_singleton(self):
        """Test get_security_logger returns the same instance."""
        logger1 = get_security_logger()
        logger2 = get_security_logger()
        
        assert logger1 is logger2
    
    def test_get_security_logger_returns_security_logger_instance(self):
        """Test get_security_logger returns SecurityLogger instance."""
        logger = get_security_logger()
        
        assert isinstance(logger, SecurityLogger)
