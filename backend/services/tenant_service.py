"""Helpers for tenant-aware request handling."""

from __future__ import annotations

from typing import Any, Optional

from core.feature_flags import get_feature_flags


class TenantService:
    """Resolve tenant context with single-tenant fallback behavior."""

    def __init__(self) -> None:
        self.flags = get_feature_flags()

    def get_default_tenant_id(self) -> str:
        """Return the default tenant identifier."""
        return self.flags.default_tenant_id

    def resolve_tenant_id(
        self,
        *,
        header_tenant_id: Optional[str] = None,
        user_data: Optional[dict[str, Any]] = None,
    ) -> str:
        """Resolve tenant ID from the request or user document."""
        if self.flags.enable_multi_tenancy:
            if header_tenant_id:
                return header_tenant_id
            if user_data and user_data.get("tenant_id"):
                return str(user_data["tenant_id"])
        return self.get_default_tenant_id()

    def is_enabled(self) -> bool:
        """Return whether multi-tenancy is enabled."""
        return self.flags.enable_multi_tenancy
