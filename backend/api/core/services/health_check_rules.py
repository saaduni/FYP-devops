"""
Pure decision rules for deployment health checks.

Extracted from the fullstack orchestrator so the classification logic can
be unit-tested without touching httpx or a real network. The orchestrator
calls these helpers after every HTTP probe.

The central invariant: only 2xx/3xx responses count as healthy. Previously
we accepted anything < 500, which silently treated 404 (missing /health
route) and 401 (auth-gated root) as healthy — a false-positive that
corrupted the deployment-is-ready signal the frontend trusts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class HealthDecision:
    """Outcome of classifying a single HTTP probe response."""

    healthy: bool
    # True iff the caller should try a different path (e.g. root) next.
    # Fallback is only signalled when the probed path *might* be the wrong
    # path (404/405), never when a 5xx says the service itself is broken.
    should_fallback: bool
    # Terse rationale for logs/timeline events. Never contains secrets.
    reason: str


def is_success(code: int) -> bool:
    """2xx/3xx only. 3xx covered because CloudFront/ALB redirects are fine."""
    return 200 <= code < 400


def is_auth_gated(code: int) -> bool:
    """Backend auth gate: service is up and deliberately refusing anonymous.

    Acceptable at the root-path fallback; treated as unhealthy on the
    configured health path, where the service owner has opted in to a
    public readiness endpoint.
    """
    return code in (401, 403)


def looks_like_missing_route(code: int) -> bool:
    """Probed path isn't implemented. Fallback to root is justified."""
    return code in (404, 405)


def classify_backend_health_probe(code: int) -> HealthDecision:
    """Decide after probing the configured backend health path."""
    if is_success(code):
        return HealthDecision(True, False, f"health path returned {code}")
    if looks_like_missing_route(code):
        return HealthDecision(
            False, True, f"health path returned {code} — try root"
        )
    return HealthDecision(False, False, f"health path returned {code}")


def classify_backend_root_probe(code: int) -> HealthDecision:
    """Decide after the fallback root-path probe on the backend."""
    if is_success(code):
        return HealthDecision(True, False, f"root returned {code}")
    if is_auth_gated(code):
        return HealthDecision(
            True, False, f"root returned {code} (auth-gated, service is up)"
        )
    return HealthDecision(False, False, f"root returned {code}")


def classify_frontend_probe(code: int) -> HealthDecision:
    """Decide after probing the frontend root. 401/403 is not healthy for a
    public frontend — a user can't load a card that auth-gates the home page."""
    if is_success(code):
        return HealthDecision(True, False, f"frontend returned {code}")
    return HealthDecision(False, False, f"frontend returned {code}")


def is_overall_healthy(
    backend_code: Optional[int],
    frontend_code: Optional[int],
    health_path_first: bool = True,
) -> bool:
    """Combine classification for a fullstack probe pair.

    ``backend_code`` should be the *final* status code observed for the
    backend (either at the health path or the root fallback); this helper
    is not aware of the probe sequence. Use the ``classify_*`` helpers to
    derive the final code first.
    """
    if backend_code is None or frontend_code is None:
        return False
    backend_ok = is_success(backend_code) or is_auth_gated(backend_code)
    frontend_ok = is_success(frontend_code)
    return backend_ok and frontend_ok
