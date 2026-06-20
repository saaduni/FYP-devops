"""Tests for optional feature fallbacks."""

import asyncio
from unittest.mock import patch

import pytest

from core.feature_flags import FeatureFlags
from services.cache_service import CacheService
from services.task_dispatcher import TaskDispatcher
from services.tenant_service import TenantService


@pytest.mark.asyncio
async def test_cache_service_falls_back_to_memory():
    """Cache reads should still work without Redis."""
    cache = CacheService()
    await cache.set("key", {"ok": True}, ttl_seconds=60)
    assert await cache.get("key") == {"ok": True}


@pytest.mark.asyncio
async def test_task_dispatcher_falls_back_to_asyncio():
    """Task dispatcher should use local asyncio when Celery is disabled."""
    with patch("services.task_dispatcher.get_feature_flags", return_value=FeatureFlags()):
        dispatcher = TaskDispatcher()
        marker = {"ran": False}

        async def fake_job():
            marker["ran"] = True

        result = dispatcher.submit_background_job(coroutine_factory=fake_job)
        assert result["mode"] == "asyncio"
        await asyncio.sleep(0)
        assert marker["ran"] is True


def test_tenant_service_defaults_to_single_tenant():
    """Tenant resolution should fall back to the configured default."""
    with patch(
        "services.tenant_service.get_feature_flags",
        return_value=FeatureFlags(default_tenant_id="default-tenant"),
    ):
        service = TenantService()
        assert service.resolve_tenant_id() == "default-tenant"
