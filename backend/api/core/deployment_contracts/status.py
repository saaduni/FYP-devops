"""
Canonical status vocabulary for deployments.

Seven UI-safe states shared across backend payloads and the frontend:

    pending             — queued, not yet started
    running             — any in-flight agent/infra/build/deploy work
    awaiting_approval   — blocked on user approval (e.g. cost gate)
    succeeded           — terminal, all components healthy
    partial             — terminal, some components succeeded, some failed
    failed              — terminal, unrecoverable
    rolled_back         — terminal, rolled back to a previous version

The backend pipeline may use richer internal stages; they all collapse into
one of these seven on the way out. Mapping is intentionally tolerant: unknown
values collapse to ``pending`` rather than raising, so a legacy document can
never block a response.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional


class CanonicalStatus(str, Enum):
    """UI-safe, cross-surface deployment status."""

    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


# Raw → canonical. Lowercased-before-lookup so we tolerate any casing written
# by legacy code paths.
_STATUS_MAP: dict[str, CanonicalStatus] = {
    # pending family
    "pending": CanonicalStatus.PENDING,
    "queued": CanonicalStatus.PENDING,
    "created": CanonicalStatus.PENDING,
    "not_started": CanonicalStatus.PENDING,
    # running family
    "running": CanonicalStatus.RUNNING,
    "in_progress": CanonicalStatus.RUNNING,
    "starting": CanonicalStatus.RUNNING,
    "deploying": CanonicalStatus.RUNNING,
    "applying": CanonicalStatus.RUNNING,
    "building": CanonicalStatus.RUNNING,
    "redeploying_env": CanonicalStatus.RUNNING,
    "stabilizing": CanonicalStatus.RUNNING,
    "provisioning": CanonicalStatus.RUNNING,
    "approved": CanonicalStatus.RUNNING,
    # approval family
    "awaiting_approval": CanonicalStatus.AWAITING_APPROVAL,
    "pending_approval": CanonicalStatus.AWAITING_APPROVAL,
    "needs_approval": CanonicalStatus.AWAITING_APPROVAL,
    # success family
    "succeeded": CanonicalStatus.SUCCEEDED,
    "success": CanonicalStatus.SUCCEEDED,
    "completed": CanonicalStatus.SUCCEEDED,
    "complete": CanonicalStatus.SUCCEEDED,
    "deployed": CanonicalStatus.SUCCEEDED,
    # partial
    "partial": CanonicalStatus.PARTIAL,
    "partial_success": CanonicalStatus.PARTIAL,
    "partially_succeeded": CanonicalStatus.PARTIAL,
    # failure family (cancelled/rejected collapse here — no "cancelled" in
    # the 7-state vocabulary)
    "failed": CanonicalStatus.FAILED,
    "failure": CanonicalStatus.FAILED,
    "error": CanonicalStatus.FAILED,
    "rejected": CanonicalStatus.FAILED,
    "cancelled": CanonicalStatus.FAILED,
    "canceled": CanonicalStatus.FAILED,
    "timeout": CanonicalStatus.FAILED,
    # rollback
    "rolled_back": CanonicalStatus.ROLLED_BACK,
    "rollback": CanonicalStatus.ROLLED_BACK,
    "reverted": CanonicalStatus.ROLLED_BACK,
}


_ACTIVE = {
    CanonicalStatus.PENDING,
    CanonicalStatus.RUNNING,
    CanonicalStatus.AWAITING_APPROVAL,
}

_TERMINAL = {
    CanonicalStatus.SUCCEEDED,
    CanonicalStatus.PARTIAL,
    CanonicalStatus.FAILED,
    CanonicalStatus.ROLLED_BACK,
}


def normalize_status(raw: Optional[str]) -> CanonicalStatus:
    """Map any raw status string to a canonical state.

    Unknown or empty values collapse to ``pending`` rather than raising so a
    legacy document can never prevent a response from rendering. Already-
    normalized :class:`CanonicalStatus` values are returned as-is (needed
    because on Python 3.12 ``str(CanonicalStatus.SUCCEEDED)`` is
    ``"CanonicalStatus.SUCCEEDED"``, not ``"succeeded"``).
    """
    if raw is None or raw == "":
        return CanonicalStatus.PENDING
    if isinstance(raw, CanonicalStatus):
        return raw
    key = str(raw).strip().lower()
    return _STATUS_MAP.get(key, CanonicalStatus.PENDING)


def is_active_status(status: CanonicalStatus | str) -> bool:
    """True if the deployment is not yet in a terminal state."""
    if isinstance(status, str):
        status = normalize_status(status)
    return status in _ACTIVE


def is_terminal_status(status: CanonicalStatus | str) -> bool:
    """True if the deployment has reached a terminal state."""
    if isinstance(status, str):
        status = normalize_status(status)
    return status in _TERMINAL
