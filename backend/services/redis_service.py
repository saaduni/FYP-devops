"""Optional Redis connectivity with graceful degradation."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

from core.feature_flags import get_feature_flags

logger = logging.getLogger(__name__)


class RedisService:
    """Thin Redis wrapper that can be disabled without breaking callers."""

    def __init__(self) -> None:
        self._client = None
        self._enabled = get_feature_flags().enable_redis
        self._initialized = False
        self._logged_available = False
        self._logged_unavailable = False

    @property
    def is_available(self) -> bool:
        """Return whether Redis is enabled and connected."""
        self._ensure_client()
        return self._client is not None

    def _ensure_client(self) -> None:
        """Lazily initialize the Redis client."""
        if self._initialized:
            return

        self._initialized = True
        if not self._enabled:
            if not self._logged_unavailable:
                logger.info("Redis disabled via ENABLE_REDIS=false; cache will use in-memory fallback only.")
                self._logged_unavailable = True
            return

        try:
            import redis.asyncio as redis

            host = os.getenv("REDIS_HOST", "localhost")
            port = int(os.getenv("REDIS_PORT", "6379"))
            db = int(os.getenv("REDIS_DB", "0"))
            password = os.getenv("REDIS_PASSWORD")
            redis_url = os.getenv("REDIS_URL")

            if redis_url:
                self._client = redis.from_url(redis_url, decode_responses=True)
            else:
                self._client = redis.Redis(
                    host=host,
                    port=port,
                    db=db,
                    password=password,
                    decode_responses=True,
                )
            logger.info("Redis client initialized; remote cache path is available.")
            self._logged_available = True
        except Exception as exc:
            self._client = None
            if not self._logged_unavailable:
                logger.warning("Redis unavailable; falling back without remote cache: %s", exc)
                self._logged_unavailable = True

    async def ping(self) -> bool:
        """Check Redis connectivity."""
        self._ensure_client()
        if not self._client:
            return False

        try:
            await self._client.ping()
            if not self._logged_available:
                logger.info("Redis ping succeeded; remote cache path confirmed.")
                self._logged_available = True
            return True
        except Exception as exc:
            logger.warning("Redis ping failed; disabling remote cache path: %s", exc)
            self._client = None
            self._logged_available = False
            self._logged_unavailable = True
            return False

    async def get_json(self, key: str) -> Optional[Any]:
        """Read JSON data from Redis."""
        self._ensure_client()
        if not self._client:
            return None

        try:
            value = await self._client.get(key)
            return None if value is None else json.loads(value)
        except Exception as exc:
            logger.warning("Redis get failed for key %s: %s", key, exc)
            return None

    async def set_json(self, key: str, value: Any, ttl_seconds: Optional[int] = None) -> bool:
        """Write JSON data to Redis."""
        self._ensure_client()
        if not self._client:
            return False

        try:
            payload = json.dumps(value)
            if ttl_seconds:
                await self._client.setex(key, ttl_seconds, payload)
            else:
                await self._client.set(key, payload)
            return True
        except Exception as exc:
            logger.warning("Redis set failed for key %s: %s", key, exc)
            return False
