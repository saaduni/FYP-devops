"""Optional cache service with Redis-backed and in-memory fallbacks."""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

from services.redis_service import RedisService

logger = logging.getLogger(__name__)


class CacheService:
    """Application cache that prefers Redis but remains functional without it."""

    def __init__(self, redis_service: Optional[RedisService] = None) -> None:
        self.redis_service = redis_service or RedisService()
        self._memory_cache: dict[str, tuple[float | None, Any]] = {}
        self._last_reported_backend: str | None = None

    def _report_backend(self, backend: str) -> None:
        if self._last_reported_backend == backend:
            return
        if backend == "redis":
            logger.info("CacheService using Redis-backed cache.")
        else:
            logger.info("CacheService using in-memory fallback cache.")
        self._last_reported_backend = backend

    async def get(self, key: str) -> Optional[Any]:
        """Get a cached value from Redis or local memory."""
        cached = await self.redis_service.get_json(key)
        if cached is not None:
            self._report_backend("redis")
            return cached

        self._report_backend("memory")
        expires_at, value = self._memory_cache.get(key, (None, None))
        if expires_at is not None and expires_at <= time.time():
            self._memory_cache.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        """Set a cached value in Redis and local memory."""
        expires_at = None if ttl_seconds is None else time.time() + ttl_seconds
        self._memory_cache[key] = (expires_at, value)
        wrote_to_redis = await self.redis_service.set_json(key, value, ttl_seconds)
        self._report_backend("redis" if wrote_to_redis else "memory")
        return wrote_to_redis

    async def get_cached_llm_response(self, prompt_hash: str) -> Optional[str]:
        """Get a cached LLM response."""
        return await self.get(f"llm:{prompt_hash}")

    async def cache_llm_response(self, prompt_hash: str, response: str, ttl_seconds: int = 3600) -> bool:
        """Cache an LLM response."""
        return await self.set(f"llm:{prompt_hash}", response, ttl_seconds)
