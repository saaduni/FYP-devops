"""
API Gateway module for handling authentication, validation, and rate limiting.
"""
from typing import Dict, Any, Optional
from fastapi import HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from firebase_admin import auth as firebase_auth
from datetime import datetime
import re
import os
from core.rate_limiter import rate_limiter


class APIGateway:
    """FastAPI-based API gateway with authentication and validation."""
    
    def __init__(self):
        """Initialize API Gateway."""
        self.security = HTTPBearer()
        self.rate_limiter = rate_limiter
    
    async def authenticate(self, token: str) -> Dict[str, Any]:
        """
        Validate JWT token and return user info.
        
        Args:
            token: JWT token from Authorization header
            
        Returns:
            Dict containing user information (uid, email, etc.)
            
        Raises:
            HTTPException: If authentication fails (no sensitive info exposed)
        """
        try:
            # Verify Firebase ID token
            decoded_token = firebase_auth.verify_id_token(token)
            
            return {
                "uid": decoded_token.get("uid"),
                "email": decoded_token.get("email"),
                "email_verified": decoded_token.get("email_verified", False)
            }
        except firebase_auth.InvalidIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token",
                headers={"WWW-Authenticate": "Bearer"}
            )
        except firebase_auth.ExpiredIdTokenError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication token has expired",
                headers={"WWW-Authenticate": "Bearer"}
            )
        except Exception:
            # Don't expose internal error details
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed",
                headers={"WWW-Authenticate": "Bearer"}
            )
    
    async def validate_request(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and sanitize incoming request data.
        
        Args:
            request_data: Raw request data dictionary
            
        Returns:
            Sanitized request data
            
        Raises:
            HTTPException: If validation fails
        """
        if not request_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Request body cannot be empty"
            )
        
        # Sanitize string fields to prevent injection attacks
        sanitized_data = {}
        for key, value in request_data.items():
            if isinstance(value, str):
                # Remove potentially dangerous characters
                sanitized_value = self._sanitize_string(value)
                sanitized_data[key] = sanitized_value
            elif isinstance(value, dict):
                # Recursively sanitize nested dictionaries
                sanitized_data[key] = await self.validate_request(value)
            elif isinstance(value, list):
                # Sanitize list items
                sanitized_data[key] = [
                    self._sanitize_string(item) if isinstance(item, str) else item
                    for item in value
                ]
            else:
                sanitized_data[key] = value
        
        return sanitized_data
    
    def _sanitize_string(self, value: str) -> str:
        """
        Sanitize string value to prevent injection attacks.
        
        Args:
            value: String to sanitize
            
        Returns:
            Sanitized string
        """
        # Remove null bytes
        value = value.replace('\x00', '')
        
        # Remove control characters except newlines and tabs
        value = re.sub(r'[\x01-\x08\x0B\x0C\x0E-\x1F\x7F]', '', value)
        
        # Limit length to prevent DoS
        max_length = int(os.getenv("MAX_STRING_LENGTH", "10000"))
        if len(value) > max_length:
            value = value[:max_length]
        
        return value
    
    async def check_rate_limit(self, user_id: str) -> bool:
        """
        Check if user has exceeded rate limit.
        
        Args:
            user_id: User identifier
            
        Returns:
            True if within limit, False if exceeded
        """
        return await self.rate_limiter.check_rate_limit(user_id)


# Singleton instance
api_gateway = APIGateway()
