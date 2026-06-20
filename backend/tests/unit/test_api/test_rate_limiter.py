"""
Unit tests for rate limiter.
"""
import pytest
import asyncio
import time
from unittest.mock import patch
import sys
import os

# Add backend/api to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../../api'))

from core.rate_limiter import RateLimiter


class TestRateLimiter:
    """Test suite for rate limiter."""
    
    @pytest.fixture
    def rate_limiter(self):
        """Create rate limiter instance."""
        return RateLimiter()
    
    @pytest.mark.asyncio
    async def test_first_request_allowed(self, rate_limiter):
        """Test that first request is always allowed."""
        result = await rate_limiter.check_rate_limit("user_1", limit=10, window_seconds=60)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_within_limit_allowed(self, rate_limiter):
        """Test that requests within limit are allowed."""
        user_id = "user_2"
        limit = 5
        
        # Make requests within limit
        for i in range(limit):
            result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
            assert result is True, f"Request {i+1} should be allowed"
    
    @pytest.mark.asyncio
    async def test_exceeding_limit_blocked(self, rate_limiter):
        """Test that requests exceeding limit are blocked."""
        user_id = "user_3"
        limit = 3
        
        # Make requests up to limit
        for i in range(limit):
            result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
            assert result is True
        
        # Next request should be blocked
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
        assert result is False
    
    @pytest.mark.asyncio
    async def test_window_expiration(self, rate_limiter):
        """Test that rate limit resets after window expires."""
        user_id = "user_4"
        limit = 2
        window = 1  # 1 second window
        
        # Use up the limit
        await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
        await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
        
        # Should be blocked
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
        assert result is False
        
        # Wait for window to expire
        await asyncio.sleep(window + 0.1)
        
        # Should be allowed again
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_different_users_independent(self, rate_limiter):
        """Test that rate limits are independent per user."""
        limit = 2
        
        # User 1 uses up their limit
        await rate_limiter.check_rate_limit("user_5", limit=limit, window_seconds=60)
        await rate_limiter.check_rate_limit("user_5", limit=limit, window_seconds=60)
        result = await rate_limiter.check_rate_limit("user_5", limit=limit, window_seconds=60)
        assert result is False
        
        # User 2 should still have their full limit
        result = await rate_limiter.check_rate_limit("user_6", limit=limit, window_seconds=60)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_get_remaining_requests(self, rate_limiter):
        """Test getting remaining request count."""
        user_id = "user_7"
        limit = 5
        
        # Initially should have full limit
        remaining = await rate_limiter.get_remaining_requests(user_id, limit=limit, window_seconds=60)
        assert remaining == limit
        
        # After one request
        await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
        remaining = await rate_limiter.get_remaining_requests(user_id, limit=limit, window_seconds=60)
        assert remaining == limit - 1
        
        # After using all requests
        for _ in range(limit - 1):
            await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
        
        remaining = await rate_limiter.get_remaining_requests(user_id, limit=limit, window_seconds=60)
        assert remaining == 0
    
    @pytest.mark.asyncio
    async def test_reset_user_limit(self, rate_limiter):
        """Test resetting rate limit for a user."""
        user_id = "user_8"
        limit = 2
        
        # Use up the limit
        await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
        await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
        
        # Should be blocked
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
        assert result is False
        
        # Reset the limit
        await rate_limiter.reset_user_limit(user_id)
        
        # Should be allowed again
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=60)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_sliding_window_behavior(self, rate_limiter):
        """Test sliding window counter algorithm."""
        user_id = "user_9"
        limit = 3
        window = 2  # 2 second window
        
        # Make 3 requests at time 0
        for _ in range(limit):
            result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
            assert result is True
        
        # 4th request should be blocked
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
        assert result is False
        
        # Wait 1 second (still within window)
        await asyncio.sleep(1)
        
        # Should still be blocked
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
        assert result is False
        
        # Wait another 1.1 seconds (total 2.1 seconds, outside window)
        await asyncio.sleep(1.1)
        
        # Should be allowed again
        result = await rate_limiter.check_rate_limit(user_id, limit=limit, window_seconds=window)
        assert result is True
    
    @pytest.mark.asyncio
    async def test_default_limit_from_env(self, rate_limiter):
        """Test that default limit is read from environment."""
        with patch.dict(os.environ, {"RATE_LIMIT_REQUESTS": "5"}):
            limiter = RateLimiter()
            assert limiter._default_limit == 5
    
    @pytest.mark.asyncio
    async def test_default_window_from_env(self, rate_limiter):
        """Test that default window is read from environment."""
        with patch.dict(os.environ, {"RATE_LIMIT_WINDOW_SECONDS": "120"}):
            limiter = RateLimiter()
            assert limiter._default_window == 120


class TestWebSocketRateLimiting:
    """Test suite for WebSocket-specific rate limiting."""
    
    @pytest.fixture
    def rate_limiter(self):
        """Create rate limiter instance."""
        return RateLimiter()
    
    # Concurrent connection tests
    
    def test_check_concurrent_connections_within_limit(self, rate_limiter):
        """Test that connections within limit are allowed."""
        user_id = "ws_user_1"
        
        # Add connections up to limit
        for i in range(rate_limiter._max_concurrent_connections):
            assert rate_limiter.check_concurrent_connections(user_id) is True
            rate_limiter.add_connection(user_id, f"conn_{i}")
    
    def test_check_concurrent_connections_exceeds_limit(self, rate_limiter):
        """Test that connections exceeding limit are blocked."""
        user_id = "ws_user_2"
        
        # Add connections up to limit
        for i in range(rate_limiter._max_concurrent_connections):
            rate_limiter.add_connection(user_id, f"conn_{i}")
        
        # Next connection should be blocked
        assert rate_limiter.check_concurrent_connections(user_id) is False
    
    def test_add_connection(self, rate_limiter):
        """Test adding WebSocket connections."""
        user_id = "ws_user_3"
        
        rate_limiter.add_connection(user_id, "conn_1")
        assert rate_limiter.get_connection_count(user_id) == 1
        
        rate_limiter.add_connection(user_id, "conn_2")
        assert rate_limiter.get_connection_count(user_id) == 2
    
    def test_add_duplicate_connection(self, rate_limiter):
        """Test that duplicate connection IDs are not added twice."""
        user_id = "ws_user_4"
        
        rate_limiter.add_connection(user_id, "conn_1")
        rate_limiter.add_connection(user_id, "conn_1")
        
        assert rate_limiter.get_connection_count(user_id) == 1
    
    def test_remove_connection(self, rate_limiter):
        """Test removing WebSocket connections."""
        user_id = "ws_user_5"
        
        rate_limiter.add_connection(user_id, "conn_1")
        rate_limiter.add_connection(user_id, "conn_2")
        assert rate_limiter.get_connection_count(user_id) == 2
        
        rate_limiter.remove_connection(user_id, "conn_1")
        assert rate_limiter.get_connection_count(user_id) == 1
        
        rate_limiter.remove_connection(user_id, "conn_2")
        assert rate_limiter.get_connection_count(user_id) == 0
    
    def test_remove_nonexistent_connection(self, rate_limiter):
        """Test removing a connection that doesn't exist."""
        user_id = "ws_user_6"
        
        # Should not raise an error
        rate_limiter.remove_connection(user_id, "nonexistent")
        assert rate_limiter.get_connection_count(user_id) == 0
    
    def test_get_connection_count(self, rate_limiter):
        """Test getting connection count for a user."""
        user_id = "ws_user_7"
        
        assert rate_limiter.get_connection_count(user_id) == 0
        
        rate_limiter.add_connection(user_id, "conn_1")
        assert rate_limiter.get_connection_count(user_id) == 1
        
        rate_limiter.add_connection(user_id, "conn_2")
        rate_limiter.add_connection(user_id, "conn_3")
        assert rate_limiter.get_connection_count(user_id) == 3
    
    # IP-based connection attempt tests
    
    def test_check_ip_connection_attempts_within_limit(self, rate_limiter):
        """Test that IP connection attempts within limit are allowed."""
        ip = "192.168.1.1"
        
        # Make attempts up to limit
        for i in range(rate_limiter._max_ip_attempts_per_minute):
            assert rate_limiter.check_ip_connection_attempts(ip) is True
            rate_limiter.record_connection_attempt(ip)
    
    def test_check_ip_connection_attempts_exceeds_limit(self, rate_limiter):
        """Test that IP connection attempts exceeding limit are blocked."""
        ip = "192.168.1.2"
        
        # Make attempts up to limit
        for i in range(rate_limiter._max_ip_attempts_per_minute):
            rate_limiter.record_connection_attempt(ip)
        
        # Next attempt should be blocked
        assert rate_limiter.check_ip_connection_attempts(ip) is False
    
    def test_record_connection_attempt(self, rate_limiter):
        """Test recording connection attempts."""
        ip = "192.168.1.3"
        
        rate_limiter.record_connection_attempt(ip)
        rate_limiter.record_connection_attempt(ip)
        
        # Verify attempts were recorded
        assert len(rate_limiter._ip_connection_attempts[ip]) == 2
    
    @pytest.mark.asyncio
    async def test_ip_attempts_window_expiration(self, rate_limiter):
        """Test that IP attempt tracking resets after window expires."""
        ip = "192.168.1.4"
        
        # Use up the limit
        for i in range(rate_limiter._max_ip_attempts_per_minute):
            rate_limiter.record_connection_attempt(ip)
        
        # Should be blocked
        assert rate_limiter.check_ip_connection_attempts(ip) is False
        
        # Wait for window to expire (simulate by manipulating timestamps)
        current_time = time.time()
        rate_limiter._ip_connection_attempts[ip] = [current_time - 61]  # 61 seconds ago
        
        # Should be allowed again
        assert rate_limiter.check_ip_connection_attempts(ip) is True
    
    # Per-connection message rate tests
    
    def test_check_message_rate_within_limit(self, rate_limiter):
        """Test that messages within rate limit are allowed."""
        conn_id = "conn_msg_1"
        
        # Send messages up to limit
        for i in range(rate_limiter._max_messages_per_minute):
            assert rate_limiter.check_message_rate(conn_id) is True
            rate_limiter.record_message(conn_id)
    
    def test_check_message_rate_exceeds_limit(self, rate_limiter):
        """Test that messages exceeding rate limit are blocked."""
        conn_id = "conn_msg_2"
        
        # Send messages up to limit
        for i in range(rate_limiter._max_messages_per_minute):
            rate_limiter.record_message(conn_id)
        
        # Next message should be blocked
        assert rate_limiter.check_message_rate(conn_id) is False
    
    def test_record_message(self, rate_limiter):
        """Test recording messages."""
        conn_id = "conn_msg_3"
        
        rate_limiter.record_message(conn_id)
        rate_limiter.record_message(conn_id)
        
        assert rate_limiter.get_message_count(conn_id) == 2
    
    def test_get_message_count(self, rate_limiter):
        """Test getting message count for a connection."""
        conn_id = "conn_msg_4"
        
        assert rate_limiter.get_message_count(conn_id) == 0
        
        rate_limiter.record_message(conn_id)
        assert rate_limiter.get_message_count(conn_id) == 1
        
        rate_limiter.record_message(conn_id)
        rate_limiter.record_message(conn_id)
        assert rate_limiter.get_message_count(conn_id) == 3
    
    @pytest.mark.asyncio
    async def test_message_rate_window_expiration(self, rate_limiter):
        """Test that message rate tracking resets after window expires."""
        conn_id = "conn_msg_5"
        
        # Use up the limit
        for i in range(rate_limiter._max_messages_per_minute):
            rate_limiter.record_message(conn_id)
        
        # Should be blocked
        assert rate_limiter.check_message_rate(conn_id) is False
        
        # Simulate window expiration
        current_time = time.time()
        rate_limiter._connection_messages[conn_id] = [current_time - 61]
        
        # Should be allowed again
        assert rate_limiter.check_message_rate(conn_id) is True
    
    # IP blocking tests
    
    def test_block_ip(self, rate_limiter):
        """Test blocking an IP address."""
        ip = "192.168.1.5"
        
        rate_limiter.block_ip(ip, duration_seconds=60)
        assert rate_limiter.is_ip_blocked(ip) is True
    
    def test_block_ip_default_duration(self, rate_limiter):
        """Test blocking an IP with default duration."""
        ip = "192.168.1.6"
        
        rate_limiter.block_ip(ip)
        assert rate_limiter.is_ip_blocked(ip) is True
        
        # Check remaining time is approximately the default duration
        remaining = rate_limiter.get_ip_block_remaining(ip)
        assert remaining > 0
        assert remaining <= rate_limiter._ip_block_duration
    
    def test_unblock_ip(self, rate_limiter):
        """Test manually unblocking an IP address."""
        ip = "192.168.1.7"
        
        rate_limiter.block_ip(ip)
        assert rate_limiter.is_ip_blocked(ip) is True
        
        rate_limiter.unblock_ip(ip)
        assert rate_limiter.is_ip_blocked(ip) is False
    
    def test_is_ip_blocked(self, rate_limiter):
        """Test checking if an IP is blocked."""
        ip = "192.168.1.8"
        
        assert rate_limiter.is_ip_blocked(ip) is False
        
        rate_limiter.block_ip(ip)
        assert rate_limiter.is_ip_blocked(ip) is True
    
    def test_ip_block_expiration(self, rate_limiter):
        """Test that IP blocks expire automatically."""
        ip = "192.168.1.9"
        
        # Block with very short duration
        rate_limiter.block_ip(ip, duration_seconds=1)
        assert rate_limiter.is_ip_blocked(ip) is True
        
        # Simulate time passing
        current_time = time.time()
        rate_limiter._blocked_ips[ip] = current_time - 1  # Expired 1 second ago
        
        # Should be unblocked
        assert rate_limiter.is_ip_blocked(ip) is False
    
    def test_get_ip_block_remaining(self, rate_limiter):
        """Test getting remaining block time for an IP."""
        ip = "192.168.1.10"
        
        # Not blocked
        assert rate_limiter.get_ip_block_remaining(ip) == 0
        
        # Block for 60 seconds
        rate_limiter.block_ip(ip, duration_seconds=60)
        remaining = rate_limiter.get_ip_block_remaining(ip)
        assert remaining > 0
        assert remaining <= 60
    
    def test_blocked_ip_prevents_connection_attempts(self, rate_limiter):
        """Test that blocked IPs cannot make connection attempts."""
        ip = "192.168.1.11"
        
        rate_limiter.block_ip(ip)
        
        # Should be blocked even without exceeding rate limit
        assert rate_limiter.check_ip_connection_attempts(ip) is False
    
    # Cleanup tests
    
    def test_cleanup_expired_entries(self, rate_limiter):
        """Test cleanup of expired rate limit entries."""
        # Add some test data
        rate_limiter.add_connection("user_1", "conn_1")
        rate_limiter.record_connection_attempt("192.168.1.12")
        rate_limiter.record_message("conn_msg_6")
        rate_limiter.block_ip("192.168.1.13", duration_seconds=1)
        
        # Simulate time passing
        current_time = time.time()
        rate_limiter._ip_connection_attempts["192.168.1.12"] = [current_time - 61]
        rate_limiter._connection_messages["conn_msg_6"] = [current_time - 61]
        rate_limiter._blocked_ips["192.168.1.13"] = current_time - 1
        
        # Run cleanup
        stats = rate_limiter.cleanup_expired_entries()
        
        # Verify cleanup occurred
        assert stats["ip_attempts"] >= 0
        assert stats["connection_messages"] >= 0
        assert stats["blocked_ips"] >= 0
    
    def test_cleanup_empty_connection_lists(self, rate_limiter):
        """Test cleanup removes empty connection lists."""
        user_id = "user_cleanup"
        
        rate_limiter.add_connection(user_id, "conn_1")
        rate_limiter.remove_connection(user_id, "conn_1")
        
        # Run cleanup
        stats = rate_limiter.cleanup_expired_entries()
        
        # Verify empty list was removed
        assert user_id not in rate_limiter._concurrent_connections
        assert stats["empty_connections"] >= 0
    
    def test_cleanup_returns_stats(self, rate_limiter):
        """Test that cleanup returns statistics."""
        stats = rate_limiter.cleanup_expired_entries()
        
        # Verify all expected keys are present
        assert "rate_limits" in stats
        assert "ip_attempts" in stats
        assert "connection_messages" in stats
        assert "blocked_ips" in stats
        assert "empty_connections" in stats
        
        # All values should be non-negative integers
        for key, value in stats.items():
            assert isinstance(value, int)
            assert value >= 0
    
    # Integration tests
    
    def test_different_users_independent_connections(self, rate_limiter):
        """Test that connection limits are independent per user."""
        user1 = "ws_user_ind_1"
        user2 = "ws_user_ind_2"
        
        # User 1 uses up their limit
        for i in range(rate_limiter._max_concurrent_connections):
            rate_limiter.add_connection(user1, f"conn_u1_{i}")
        
        assert rate_limiter.check_concurrent_connections(user1) is False
        
        # User 2 should still have their full limit
        assert rate_limiter.check_concurrent_connections(user2) is True
    
    def test_different_connections_independent_message_rates(self, rate_limiter):
        """Test that message rates are independent per connection."""
        conn1 = "conn_ind_1"
        conn2 = "conn_ind_2"
        
        # Connection 1 uses up their limit
        for i in range(rate_limiter._max_messages_per_minute):
            rate_limiter.record_message(conn1)
        
        assert rate_limiter.check_message_rate(conn1) is False
        
        # Connection 2 should still have their full limit
        assert rate_limiter.check_message_rate(conn2) is True
