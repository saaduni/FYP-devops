"""
Unit tests for API Gateway authentication and validation.
"""
import pytest
from unittest.mock import Mock, patch, AsyncMock
from fastapi import HTTPException
import sys
import os

# Add backend/api to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../../api'))

from core.gateway import APIGateway


class TestAPIGateway:
    """Test suite for API Gateway."""
    
    @pytest.fixture
    def gateway(self):
        """Create API Gateway instance."""
        return APIGateway()
    
    @pytest.mark.asyncio
    async def test_authenticate_valid_token(self, gateway):
        """Test authentication with valid Firebase token."""
        mock_decoded = {
            "uid": "test_user_123",
            "email": "test@example.com",
            "email_verified": True
        }
        
        with patch('firebase_admin.auth.verify_id_token', return_value=mock_decoded):
            result = await gateway.authenticate("valid_token")
            
            assert result["uid"] == "test_user_123"
            assert result["email"] == "test@example.com"
            assert result["email_verified"] is True
    
    @pytest.mark.asyncio
    async def test_authenticate_invalid_token(self, gateway):
        """Test authentication with invalid token."""
        from firebase_admin import auth as firebase_auth
        
        with patch('firebase_admin.auth.verify_id_token', side_effect=firebase_auth.InvalidIdTokenError("Invalid token")):
            with pytest.raises(HTTPException) as exc_info:
                await gateway.authenticate("invalid_token")
            
            assert exc_info.value.status_code == 401
            assert "Invalid authentication token" in exc_info.value.detail
    
    @pytest.mark.asyncio
    async def test_authenticate_expired_token(self, gateway):
        """Test authentication with expired token."""
        from firebase_admin import auth as firebase_auth
        
        with patch('firebase_admin.auth.verify_id_token', side_effect=firebase_auth.ExpiredIdTokenError("Token expired")):
            with pytest.raises(HTTPException) as exc_info:
                await gateway.authenticate("expired_token")
            
            assert exc_info.value.status_code == 401
            assert "expired" in exc_info.value.detail.lower()
    
    @pytest.mark.asyncio
    async def test_authenticate_no_sensitive_info_on_error(self, gateway):
        """Test that authentication errors don't expose sensitive information."""
        with patch('firebase_admin.auth.verify_id_token', side_effect=Exception("Internal database connection failed")):
            with pytest.raises(HTTPException) as exc_info:
                await gateway.authenticate("token")
            
            # Should return generic error, not internal details
            assert "database" not in exc_info.value.detail.lower()
            assert exc_info.value.detail == "Authentication failed"
    
    @pytest.mark.asyncio
    async def test_validate_request_empty(self, gateway):
        """Test validation with empty request."""
        with pytest.raises(HTTPException) as exc_info:
            await gateway.validate_request({})
        
        assert exc_info.value.status_code == 400
        assert "empty" in exc_info.value.detail.lower()
    
    @pytest.mark.asyncio
    async def test_validate_request_sanitizes_strings(self, gateway):
        """Test that request validation sanitizes string inputs."""
        request_data = {
            "name": "test\x00name",  # Null byte
            "description": "test\x01description"  # Control character
        }
        
        result = await gateway.validate_request(request_data)
        
        assert "\x00" not in result["name"]
        assert "\x01" not in result["description"]
        assert result["name"] == "testname"
        assert result["description"] == "testdescription"
    
    @pytest.mark.asyncio
    async def test_validate_request_nested_dict(self, gateway):
        """Test validation with nested dictionaries."""
        request_data = {
            "config": {
                "key": "value\x00",
                "nested": {
                    "deep": "data\x01"
                }
            }
        }
        
        result = await gateway.validate_request(request_data)
        
        assert "\x00" not in result["config"]["key"]
        assert "\x01" not in result["config"]["nested"]["deep"]
    
    @pytest.mark.asyncio
    async def test_validate_request_list_items(self, gateway):
        """Test validation with list items."""
        request_data = {
            "items": ["item1\x00", "item2\x01", "item3"]
        }
        
        result = await gateway.validate_request(request_data)
        
        assert "\x00" not in result["items"][0]
        assert "\x01" not in result["items"][1]
        assert result["items"][2] == "item3"
    
    @pytest.mark.asyncio
    async def test_validate_request_length_limit(self, gateway):
        """Test that validation enforces string length limits."""
        # Create a very long string
        long_string = "a" * 20000
        request_data = {"data": long_string}
        
        result = await gateway.validate_request(request_data)
        
        # Should be truncated to max length (default 10000)
        assert len(result["data"]) <= 10000
    
    @pytest.mark.asyncio
    async def test_check_rate_limit_within_limit(self, gateway):
        """Test rate limit check when within limit."""
        result = await gateway.check_rate_limit("user_123")
        assert result is True
    
    @pytest.mark.asyncio
    async def test_check_rate_limit_uses_rate_limiter(self, gateway):
        """Test that check_rate_limit delegates to rate limiter."""
        with patch.object(gateway.rate_limiter, 'check_rate_limit', new_callable=AsyncMock) as mock_check:
            mock_check.return_value = False
            
            result = await gateway.check_rate_limit("user_123")
            
            assert result is False
            mock_check.assert_called_once_with("user_123")
