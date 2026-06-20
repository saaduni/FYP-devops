"""JWT Authentication Service for WebSocket and API authentication.

This module provides JWT token validation, signature verification, and user
information extraction for secure authentication in the DevOps AI Agent.
"""

import os
from datetime import datetime, timezone
from typing import Dict, Tuple, Optional

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError, JWTClaimsError


class JWTAuthenticationError(Exception):
    """Base exception for JWT authentication errors."""
    pass


class TokenExpiredError(JWTAuthenticationError):
    """Raised when a JWT token has expired."""
    pass


class InvalidTokenError(JWTAuthenticationError):
    """Raised when a JWT token is invalid or has an invalid signature."""
    pass


class JWTAuthService:
    """Service for JWT token validation and user information extraction.
    
    This service handles:
    - JWT token validation with signature verification
    - Token expiration checking
    - User information extraction (user_id, tenant_id)
    - Loading JWT configuration from environment variables
    
    Environment Variables:
        JWT_SECRET_KEY: Secret key for JWT signature verification (defaults to SECRET_KEY)
        JWT_ALGORITHM: Algorithm for JWT encoding/decoding (defaults to ALGORITHM or HS256)
    """
    
    def __init__(self):
        """Initialize JWT authentication service with configuration from environment."""
        # Load JWT signing key from environment (fallback to SECRET_KEY for backward compatibility)
        self.secret_key = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY")
        if not self.secret_key:
            raise ValueError("JWT_SECRET_KEY or SECRET_KEY environment variable must be set")
        
        # Load JWT algorithm from environment (fallback to ALGORITHM or default to HS256)
        self.algorithm = os.getenv("JWT_ALGORITHM") or os.getenv("ALGORITHM", "HS256")
    
    def validate_token(self, token: str) -> Dict:
        """Validate JWT token signature and expiration.
        
        Args:
            token: JWT token string to validate
            
        Returns:
            Dictionary containing decoded token claims (payload)
            
        Raises:
            TokenExpiredError: If the token has expired
            InvalidTokenError: If the token signature is invalid or token is malformed
        """
        if not token:
            raise InvalidTokenError("Token cannot be empty")
        
        try:
            # Decode and verify the JWT token
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm]
            )
            
            # Additional expiration check (jose library should handle this, but double-check)
            if self.is_token_expired(token):
                raise TokenExpiredError("Token has expired")
            
            return payload
            
        except ExpiredSignatureError as e:
            raise TokenExpiredError(f"Token has expired: {str(e)}")
        except JWTClaimsError as e:
            raise InvalidTokenError(f"Invalid token claims: {str(e)}")
        except JWTError as e:
            raise InvalidTokenError(f"Invalid token: {str(e)}")
        except Exception as e:
            raise InvalidTokenError(f"Token validation failed: {str(e)}")
    
    def extract_user_info(self, token: str) -> Tuple[str, str]:
        """Extract user_id and tenant_id from JWT token.
        
        Args:
            token: JWT token string
            
        Returns:
            Tuple of (user_id, tenant_id)
            
        Raises:
            TokenExpiredError: If the token has expired
            InvalidTokenError: If the token is invalid or missing required claims
        """
        # Validate token first (this will raise appropriate exceptions)
        payload = self.validate_token(token)
        
        # Extract user_id and tenant_id from token claims
        user_id = payload.get("sub") or payload.get("user_id")
        tenant_id = payload.get("tenant_id")
        
        if not user_id:
            raise InvalidTokenError("Token missing required 'sub' or 'user_id' claim")
        
        # tenant_id is optional — fall back to user_id
        # In single-user-per-account setups, user_id effectively IS the tenant_id
        if not tenant_id:
            tenant_id = user_id
        
        return (user_id, tenant_id)
    
    def is_token_expired(self, token: str) -> bool:
        """Check if a JWT token has expired.
        
        Args:
            token: JWT token string
            
        Returns:
            True if token is expired, False otherwise
            
        Note:
            This method does NOT validate the token signature.
            Use validate_token() for full validation.
        """
        try:
            # Decode without verification to check expiration
            payload = jwt.decode(
                token,
                self.secret_key,
                algorithms=[self.algorithm],
                options={"verify_signature": False}
            )
            
            # Check expiration claim
            exp = payload.get("exp")
            if not exp:
                # If no expiration claim, consider it as not expired
                # (though this is unusual for production tokens)
                return False
            
            # Compare expiration time with current time
            current_time = datetime.now(timezone.utc).timestamp()
            return current_time > exp
            
        except JWTError:
            # If we can't decode the token at all, consider it expired/invalid
            return True
    
    def get_token_claims(self, token: str, verify: bool = True) -> Optional[Dict]:
        """Get all claims from a JWT token.
        
        Args:
            token: JWT token string
            verify: Whether to verify the signature (default: True)
            
        Returns:
            Dictionary of token claims, or None if token is invalid
        """
        try:
            if verify:
                return self.validate_token(token)
            else:
                # Decode without verification - don't check expiration
                return jwt.decode(
                    token,
                    self.secret_key,
                    algorithms=[self.algorithm],
                    options={"verify_signature": False, "verify_exp": False}
                )
        except (JWTAuthenticationError, JWTError):
            return None


# Global instance for easy import (lazy initialization)
_jwt_auth_service_instance = None


def get_jwt_auth_service() -> JWTAuthService:
    """Get or create the global JWT authentication service instance.
    
    Returns:
        JWTAuthService: The global JWT authentication service instance
    """
    global _jwt_auth_service_instance
    if _jwt_auth_service_instance is None:
        _jwt_auth_service_instance = JWTAuthService()
    return _jwt_auth_service_instance
