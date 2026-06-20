"""Feature flag helpers for optional platform capabilities."""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_flag(name: str, default: bool = False) -> bool:
    """Parse a boolean environment flag."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class FeatureFlags:
    """Runtime feature flags with safe defaults."""

    enable_redis: bool = False
    enable_celery: bool = False
    enable_multi_tenancy: bool = False
    enable_sts_assume_role: bool = False
    enable_enhanced_monitoring: bool = True
    default_tenant_id: str = "default"


def get_feature_flags() -> FeatureFlags:
    """Load feature flags from environment variables."""
    return FeatureFlags(
        enable_redis=_env_flag("ENABLE_REDIS", False),
        enable_celery=_env_flag("ENABLE_CELERY", False),
        enable_multi_tenancy=_env_flag("ENABLE_MULTI_TENANCY", False),
        enable_sts_assume_role=_env_flag("ENABLE_STS_ASSUME_ROLE", False),
        enable_enhanced_monitoring=_env_flag("ENABLE_ENHANCED_MONITORING", True),
        default_tenant_id=os.getenv("DEFAULT_TENANT_ID", "default"),
    )
