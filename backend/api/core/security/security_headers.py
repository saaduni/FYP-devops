"""
Security Headers Middleware

This module implements middleware to add security headers to all HTTP responses.
Includes CSP, HSTS, X-Content-Type-Options, X-Frame-Options, and X-XSS-Protection.
"""

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
import os


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Middleware that adds security headers to all HTTP responses.
    
    Headers added:
    - Content-Security-Policy: Restricts resource loading
    - Strict-Transport-Security: Enforces HTTPS
    - X-Content-Type-Options: Prevents MIME sniffing
    - X-Frame-Options: Prevents clickjacking
    - X-XSS-Protection: Enables XSS filtering
    """
    
    def __init__(self, app, csp_policy: str = None):
        super().__init__(app)
        # Default CSP policy - can be overridden via environment variable
        self.csp_policy = csp_policy or os.getenv(
            "CSP_POLICY",
            "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self' ws: wss:;"
        )
        
    async def dispatch(self, request: Request, call_next):
        """Add security headers to the response. Skip for WebSocket connections."""
        # Skip security headers for WebSocket upgrade requests
        # BaseHTTPMiddleware can interfere with WebSocket connections
        scope_type = request.scope.get("type")
        upgrade_header = request.headers.get("upgrade", "").lower()
        
        if scope_type == "websocket" or upgrade_header == "websocket":
            print(f"🛡️ SecurityHeaders: bypassing for WebSocket {request.scope.get('path', 'unknown')}")
            response = await call_next(request)
            return response
        
        response: Response = await call_next(request)
        
        # Content Security Policy
        response.headers["Content-Security-Policy"] = self.csp_policy
        
        # Strict Transport Security (HSTS) - enforce HTTPS
        # max-age=31536000 (1 year), includeSubDomains
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"
        
        # Prevent clickjacking
        response.headers["X-Frame-Options"] = "DENY"
        
        # Enable XSS protection
        response.headers["X-XSS-Protection"] = "1; mode=block"
        
        return response
