"""
Rate Limiter for Environment Variable Operations
Prevents abuse and brute force attacks
"""

from fastapi import HTTPException, Request
from datetime import datetime, timedelta
from typing import Dict
import asyncio


class RateLimiter:
    """Simple in-memory rate limiter"""
    
    def __init__(self):
        self.requests: Dict[str, list] = {}
        self.lock = asyncio.Lock()
    
    async def check_rate_limit(
        self,
        key: str,
        max_requests: int = 10,
        window_seconds: int = 60
    ):
        """
        Check if request is within rate limit
        
        Args:
            key: Unique identifier (user_id + endpoint)
            max_requests: Max requests allowed in window
            window_seconds: Time window in seconds
        
        Raises:
            HTTPException: If rate limit exceeded
        """
        async with self.lock:
            now = datetime.utcnow()
            cutoff = now - timedelta(seconds=window_seconds)
            
            # Clean old requests
            if key in self.requests:
                self.requests[key] = [
                    req_time for req_time in self.requests[key]
                    if req_time > cutoff
                ]
            else:
                self.requests[key] = []
            
            # Check limit
            if len(self.requests[key]) >= max_requests:
                raise HTTPException(
                    status_code=429,
                    detail=f"Rate limit exceeded. Max {max_requests} requests per {window_seconds} seconds."
                )
            
            # Add current request
            self.requests[key].append(now)


# Global rate limiter instance
rate_limiter = RateLimiter()
