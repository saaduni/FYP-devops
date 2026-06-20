"""
WebSocket authentication middleware for secure WebSocket connections.
"""
from typing import Optional, Tuple
from fastapi import WebSocket, status
from urllib.parse import parse_qs

from core.security.jwt_auth import (
    JWTAuthService,
    TokenExpiredError,
    InvalidTokenError,
)
from core.rate_limiter import RateLimiter
from core.security.security_logger import get_security_logger


class WebSocketAuthMiddleware:
    """Middleware for authenticating WebSocket connections."""

    def __init__(self):
        """Initialize WebSocket authentication middleware."""
        self.jwt_service = JWTAuthService()
        self.rate_limiter = RateLimiter()
        self.security_logger = get_security_logger()

    def extract_token_from_websocket(self, websocket: WebSocket) -> Optional[str]:
        """
        Extract JWT token from WebSocket connection.

        Checks both query parameters and headers for the token.

        Args:
            websocket: WebSocket connection

        Returns:
            JWT token string or None if not found
        """
        # Try to get token from query parameters
        query_string = websocket.scope.get("query_string", b"").decode()
        if query_string:
            params = parse_qs(query_string)
            if "token" in params:
                return params["token"][0]

        # Try to get token from headers
        headers = dict(websocket.scope.get("headers", []))
        auth_header = headers.get(b"authorization", b"").decode()
        if auth_header.startswith("Bearer "):
            return auth_header[7:]  # Remove "Bearer " prefix

        return None

    async def authenticate_websocket(
        self, websocket: WebSocket
    ) -> Tuple[bool, Optional[str], Optional[str], Optional[int]]:
        """
        Authenticate a WebSocket connection.

        Args:
            websocket: WebSocket connection to authenticate

        Returns:
            Tuple of (success, user_id, tenant_id, close_code)
            - success: True if authentication succeeded
            - user_id: User ID if authenticated, None otherwise
            - tenant_id: Tenant ID if authenticated, None otherwise
            - close_code: WebSocket close code if authentication failed
        """
        # Get client IP for rate limiting
        client_host = websocket.client.host if websocket.client else "unknown"

        # Check IP-based rate limit
        if not self.rate_limiter.check_ip_connection_attempts(client_host):
            self.security_logger.log_rate_limit_violation(
                user_id=None,
                ip_address=client_host,
                limit_type="ip_connection_attempts",
                details={"connection_type": "websocket"},
            )
            return False, None, None, status.WS_1008_POLICY_VIOLATION

        # Record connection attempt
        self.rate_limiter.record_connection_attempt(client_host)

        # Extract token
        token = self.extract_token_from_websocket(websocket)
        if not token:
            self.security_logger.log_authentication_failure(
                user_id=None,
                ip_address=client_host,
                reason="Missing JWT token",
                details={"connection_type": "websocket"},
            )
            return False, None, None, status.WS_1008_POLICY_VIOLATION

        # Validate token
        try:
            user_id, tenant_id = self.jwt_service.extract_user_info(token)

            # Check user connection limit
            if not self.rate_limiter.check_concurrent_connections(user_id):
                self.security_logger.log_rate_limit_violation(
                    user_id=user_id,
                    ip_address=client_host,
                    limit_type="concurrent_connections",
                    details={"tenant_id": tenant_id},
                )
                return False, None, None, status.WS_1008_POLICY_VIOLATION

            # Authentication successful
            self.security_logger.log_connection_established(
                user_id=user_id,
                tenant_id=tenant_id,
                ip_address=client_host,
                connection_type="websocket",
            )

            return True, user_id, tenant_id, None

        except TokenExpiredError:
            self.security_logger.log_authentication_failure(
                user_id=None,
                ip_address=client_host,
                reason="Expired JWT token",
                details={"connection_type": "websocket"},
            )
            return False, None, None, status.WS_1008_POLICY_VIOLATION

        except InvalidTokenError as e:
            self.security_logger.log_authentication_failure(
                user_id=None,
                ip_address=client_host,
                reason=f"Invalid JWT token: {str(e)}",
                details={"connection_type": "websocket"},
            )
            return False, None, None, status.WS_1008_POLICY_VIOLATION

        except Exception as e:
            self.security_logger.log_authentication_failure(
                user_id=None,
                ip_address=client_host,
                reason=f"Authentication error: {str(e)}",
                details={"connection_type": "websocket"},
            )
            return False, None, None, status.WS_1011_INTERNAL_ERROR

    async def close_with_error(
        self, websocket: WebSocket, code: int, reason: str
    ):
        """
        Close WebSocket connection with error code and reason.

        Args:
            websocket: WebSocket connection to close
            code: WebSocket close code
            reason: Close reason message
        """
        try:
            await websocket.close(code=code, reason=reason)
        except Exception:
            # Connection might already be closed
            pass


# Singleton instance - lazy initialization
_websocket_auth_middleware = None

def get_websocket_auth_middleware():
    """Get or create the WebSocket auth middleware singleton."""
    global _websocket_auth_middleware
    if _websocket_auth_middleware is None:
        _websocket_auth_middleware = WebSocketAuthMiddleware()
    return _websocket_auth_middleware

# For backward compatibility
websocket_auth_middleware = property(lambda self: get_websocket_auth_middleware())
