"""
Redis-based rate limiting for API Gateway.
Enhanced with WebSocket-specific rate limiting capabilities.
"""
from typing import Optional, Dict, List
import time
import os
from datetime import datetime, timedelta


class RateLimiter:
    """
    Rate limiter using sliding window counter algorithm.
    Enhanced with WebSocket-specific rate limiting:
    - Concurrent connection tracking per user
    - IP-based connection attempt tracking
    - Per-connection message rate tracking
    - IP blocking mechanism
    
    Note: This implementation uses in-memory storage for simplicity.
    In production, use Redis for distributed rate limiting.
    """
    
    def __init__(self):
        """Initialize rate limiter with in-memory storage."""
        self._storage: dict = {}
        self._default_limit = int(os.getenv("RATE_LIMIT_REQUESTS", "100"))
        self._default_window = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
        
        # WebSocket-specific storage
        self._concurrent_connections: Dict[str, List[str]] = {}  # user_id -> [connection_ids]
        self._ip_connection_attempts: Dict[str, List[float]] = {}  # ip -> [timestamps]
        self._connection_messages: Dict[str, List[float]] = {}  # connection_id -> [timestamps]
        self._blocked_ips: Dict[str, float] = {}  # ip -> unblock_timestamp
        
        # WebSocket-specific limits (configurable via environment)
        self._max_concurrent_connections = int(os.getenv("WS_MAX_CONCURRENT_CONNECTIONS", "5"))
        self._max_ip_attempts_per_minute = int(os.getenv("WS_MAX_IP_ATTEMPTS_PER_MINUTE", "10"))
        self._max_messages_per_minute = int(os.getenv("WS_MAX_MESSAGES_PER_MINUTE", "100"))
        self._ip_block_duration = int(os.getenv("WS_IP_BLOCK_DURATION_SECONDS", "300"))  # 5 minutes
    
    async def check_rate_limit(
        self,
        user_id: str,
        limit: Optional[int] = None,
        window_seconds: Optional[int] = None
    ) -> bool:
        """
        Check if user is within rate limit.
        
        Args:
            user_id: User identifier
            limit: Maximum requests allowed (default from env)
            window_seconds: Time window in seconds (default from env)
            
        Returns:
            True if within limit, False if exceeded
        """
        limit = limit or self._default_limit
        window_seconds = window_seconds or self._default_window
        
        current_time = time.time()
        key = f"ratelimit:{user_id}"
        
        # Get or initialize user's request history
        if key not in self._storage:
            self._storage[key] = []
        
        # Remove requests outside the current window
        window_start = current_time - window_seconds
        self._storage[key] = [
            timestamp for timestamp in self._storage[key]
            if timestamp > window_start
        ]
        
        # Check if limit exceeded
        if len(self._storage[key]) >= limit:
            return False
        
        # Add current request
        self._storage[key].append(current_time)
        
        return True
    
    async def get_remaining_requests(
        self,
        user_id: str,
        limit: Optional[int] = None,
        window_seconds: Optional[int] = None
    ) -> int:
        """
        Get number of remaining requests for user.
        
        Args:
            user_id: User identifier
            limit: Maximum requests allowed
            window_seconds: Time window in seconds
            
        Returns:
            Number of remaining requests
        """
        limit = limit or self._default_limit
        window_seconds = window_seconds or self._default_window
        
        current_time = time.time()
        key = f"ratelimit:{user_id}"
        
        if key not in self._storage:
            return limit
        
        # Count requests in current window
        window_start = current_time - window_seconds
        current_requests = sum(
            1 for timestamp in self._storage[key]
            if timestamp > window_start
        )
        
        return max(0, limit - current_requests)
    
    async def reset_user_limit(self, user_id: str) -> None:
        """
        Reset rate limit for a specific user.
        
        Args:
            user_id: User identifier
        """
        key = f"ratelimit:{user_id}"
        if key in self._storage:
            del self._storage[key]
    
    # WebSocket-specific rate limiting methods
    
    def check_concurrent_connections(self, user_id: str) -> bool:
        """
        Check if user is within concurrent connection limit.
        
        Args:
            user_id: User identifier
            
        Returns:
            True if within limit, False if exceeded
        """
        if user_id not in self._concurrent_connections:
            return True
        
        return len(self._concurrent_connections[user_id]) < self._max_concurrent_connections
    
    def add_connection(self, user_id: str, connection_id: str) -> None:
        """
        Register a new WebSocket connection for a user.
        
        Args:
            user_id: User identifier
            connection_id: Unique connection identifier
        """
        if user_id not in self._concurrent_connections:
            self._concurrent_connections[user_id] = []
        
        if connection_id not in self._concurrent_connections[user_id]:
            self._concurrent_connections[user_id].append(connection_id)
    
    def remove_connection(self, user_id: str, connection_id: str) -> None:
        """
        Remove a WebSocket connection for a user.
        
        Args:
            user_id: User identifier
            connection_id: Unique connection identifier
        """
        if user_id in self._concurrent_connections:
            if connection_id in self._concurrent_connections[user_id]:
                self._concurrent_connections[user_id].remove(connection_id)
            
            # Clean up empty lists
            if not self._concurrent_connections[user_id]:
                del self._concurrent_connections[user_id]
    
    def get_connection_count(self, user_id: str) -> int:
        """
        Get current number of concurrent connections for a user.
        
        Args:
            user_id: User identifier
            
        Returns:
            Number of active connections
        """
        if user_id not in self._concurrent_connections:
            return 0
        return len(self._concurrent_connections[user_id])
    
    def check_ip_connection_attempts(self, ip_address: str) -> bool:
        """
        Check if IP address is within connection attempt rate limit.
        
        Args:
            ip_address: IP address to check
            
        Returns:
            True if within limit, False if exceeded
        """
        # Check if IP is blocked
        if self.is_ip_blocked(ip_address):
            return False
        
        current_time = time.time()
        window_start = current_time - 60  # 1 minute window
        
        # Get or initialize IP's attempt history
        if ip_address not in self._ip_connection_attempts:
            self._ip_connection_attempts[ip_address] = []
        
        # Remove attempts outside the current window
        self._ip_connection_attempts[ip_address] = [
            timestamp for timestamp in self._ip_connection_attempts[ip_address]
            if timestamp > window_start
        ]
        
        # Check if limit exceeded
        return len(self._ip_connection_attempts[ip_address]) < self._max_ip_attempts_per_minute
    
    def record_connection_attempt(self, ip_address: str) -> None:
        """
        Record a connection attempt from an IP address.
        
        Args:
            ip_address: IP address making the attempt
        """
        current_time = time.time()
        
        if ip_address not in self._ip_connection_attempts:
            self._ip_connection_attempts[ip_address] = []
        
        self._ip_connection_attempts[ip_address].append(current_time)
    
    def check_message_rate(self, connection_id: str) -> bool:
        """
        Check if connection is within message rate limit.
        
        Args:
            connection_id: Connection identifier
            
        Returns:
            True if within limit, False if exceeded
        """
        current_time = time.time()
        window_start = current_time - 60  # 1 minute window
        
        # Get or initialize connection's message history
        if connection_id not in self._connection_messages:
            self._connection_messages[connection_id] = []
        
        # Remove messages outside the current window
        self._connection_messages[connection_id] = [
            timestamp for timestamp in self._connection_messages[connection_id]
            if timestamp > window_start
        ]
        
        # Check if limit exceeded
        return len(self._connection_messages[connection_id]) < self._max_messages_per_minute
    
    def record_message(self, connection_id: str) -> None:
        """
        Record a message from a connection.
        
        Args:
            connection_id: Connection identifier
        """
        current_time = time.time()
        
        if connection_id not in self._connection_messages:
            self._connection_messages[connection_id] = []
        
        self._connection_messages[connection_id].append(current_time)
    
    def get_message_count(self, connection_id: str) -> int:
        """
        Get current message count for a connection in the current window.
        
        Args:
            connection_id: Connection identifier
            
        Returns:
            Number of messages in current window
        """
        current_time = time.time()
        window_start = current_time - 60
        
        if connection_id not in self._connection_messages:
            return 0
        
        # Count messages in current window
        return sum(
            1 for timestamp in self._connection_messages[connection_id]
            if timestamp > window_start
        )
    
    def block_ip(self, ip_address: str, duration_seconds: Optional[int] = None) -> None:
        """
        Block an IP address for a specified duration.
        
        Args:
            ip_address: IP address to block
            duration_seconds: Block duration in seconds (default from config)
        """
        duration = duration_seconds if duration_seconds is not None else self._ip_block_duration
        unblock_time = time.time() + duration
        self._blocked_ips[ip_address] = unblock_time
    
    def unblock_ip(self, ip_address: str) -> None:
        """
        Manually unblock an IP address.
        
        Args:
            ip_address: IP address to unblock
        """
        if ip_address in self._blocked_ips:
            del self._blocked_ips[ip_address]
    
    def is_ip_blocked(self, ip_address: str) -> bool:
        """
        Check if an IP address is currently blocked.
        
        Args:
            ip_address: IP address to check
            
        Returns:
            True if blocked, False otherwise
        """
        if ip_address not in self._blocked_ips:
            return False
        
        current_time = time.time()
        unblock_time = self._blocked_ips[ip_address]
        
        # Check if block has expired
        if current_time >= unblock_time:
            del self._blocked_ips[ip_address]
            return False
        
        return True
    
    def get_ip_block_remaining(self, ip_address: str) -> int:
        """
        Get remaining block time for an IP address.
        
        Args:
            ip_address: IP address to check
            
        Returns:
            Remaining seconds until unblock, or 0 if not blocked
        """
        if not self.is_ip_blocked(ip_address):
            return 0
        
        current_time = time.time()
        unblock_time = self._blocked_ips[ip_address]
        return int(unblock_time - current_time)
    
    def cleanup_expired_entries(self) -> Dict[str, int]:
        """
        Clean up expired rate limit entries to free memory.
        Removes old timestamps from all tracking structures.
        
        Returns:
            Dictionary with counts of cleaned entries per category
        """
        current_time = time.time()
        cleanup_stats = {
            "rate_limits": 0,
            "ip_attempts": 0,
            "connection_messages": 0,
            "blocked_ips": 0,
            "empty_connections": 0
        }
        
        # Clean up rate limit entries (older than default window)
        window_start = current_time - self._default_window
        for key in list(self._storage.keys()):
            if key.startswith("ratelimit:"):
                self._storage[key] = [
                    timestamp for timestamp in self._storage[key]
                    if timestamp > window_start
                ]
                if not self._storage[key]:
                    del self._storage[key]
                    cleanup_stats["rate_limits"] += 1
        
        # Clean up IP connection attempts (older than 1 minute)
        window_start = current_time - 60
        for ip in list(self._ip_connection_attempts.keys()):
            self._ip_connection_attempts[ip] = [
                timestamp for timestamp in self._ip_connection_attempts[ip]
                if timestamp > window_start
            ]
            if not self._ip_connection_attempts[ip]:
                del self._ip_connection_attempts[ip]
                cleanup_stats["ip_attempts"] += 1
        
        # Clean up connection message tracking (older than 1 minute)
        for conn_id in list(self._connection_messages.keys()):
            self._connection_messages[conn_id] = [
                timestamp for timestamp in self._connection_messages[conn_id]
                if timestamp > window_start
            ]
            if not self._connection_messages[conn_id]:
                del self._connection_messages[conn_id]
                cleanup_stats["connection_messages"] += 1
        
        # Clean up expired IP blocks
        for ip in list(self._blocked_ips.keys()):
            if current_time >= self._blocked_ips[ip]:
                del self._blocked_ips[ip]
                cleanup_stats["blocked_ips"] += 1
        
        # Clean up empty connection lists
        for user_id in list(self._concurrent_connections.keys()):
            if not self._concurrent_connections[user_id]:
                del self._concurrent_connections[user_id]
                cleanup_stats["empty_connections"] += 1
        
        return cleanup_stats


# Singleton instance
rate_limiter = RateLimiter()
