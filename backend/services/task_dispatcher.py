"""Task dispatch abstraction for Celery or local async fallback."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Awaitable, Callable, Optional

from core.feature_flags import get_feature_flags

logger = logging.getLogger(__name__)


class TaskDispatcher:
    """Dispatch jobs to Celery when enabled, otherwise run them locally."""

    def __init__(self) -> None:
        self.flags = get_feature_flags()

    def submit_background_job(
        self,
        *,
        coroutine_factory: Callable[[], Awaitable[Any]],
        celery_task: Optional[Callable[..., Any]] = None,
        task_kwargs: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Submit a background job with graceful local fallback."""
        if self.flags.enable_celery and celery_task is not None:
            try:
                result = celery_task.delay(**(task_kwargs or {}))
                logger.info("Background job dispatched through Celery with task_id=%s.", result.id)
                return {"mode": "celery", "task_id": result.id}
            except Exception as exc:
                logger.warning("Celery unavailable; falling back to local async task: %s", exc)

        task = asyncio.create_task(coroutine_factory())
        if self.flags.enable_celery and celery_task is None:
            logger.info("Celery is enabled but no Celery task was provided; using local async fallback.")
        else:
            logger.info("Background job running via local asyncio fallback with task_id=%s.", id(task))
        return {"mode": "asyncio", "task_id": id(task)}
