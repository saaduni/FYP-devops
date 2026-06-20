"""Helpers for isolating blocking SDK calls from the API event loop."""

from __future__ import annotations

import asyncio
from typing import Callable, TypeVar

from fastapi import HTTPException, status

T = TypeVar("T")


async def run_blocking(
    func: Callable[[], T],
    *,
    timeout: float = 3.0,
    operation: str = "blocking operation",
) -> T:
    """Run a synchronous SDK call in a worker thread with a hard timeout.

    Many cloud/admin SDKs used by this app are synchronous. Calling them
    directly inside ``async def`` routes can freeze the entire event loop if
    the remote service stalls. This helper keeps the API responsive and turns
    dependency hangs into fast HTTP errors instead.
    """

    try:
        return await asyncio.wait_for(asyncio.to_thread(func), timeout=timeout)
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{operation} timed out",
        ) from exc
