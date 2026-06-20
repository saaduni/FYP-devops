"""Middleware for extracting tenant context from incoming requests."""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from services.tenant_service import TenantService


class TenantMiddleware(BaseHTTPMiddleware):
    """Attach tenant context to request.state with safe single-tenant defaults."""

    def __init__(self, app):
        super().__init__(app)
        self.tenant_service = TenantService()

    async def dispatch(self, request: Request, call_next):
        header_tenant_id = request.headers.get("X-Tenant-ID")
        request.state.tenant_id = self.tenant_service.resolve_tenant_id(
            header_tenant_id=header_tenant_id,
        )
        request.state.multi_tenancy_enabled = self.tenant_service.is_enabled()
        response = await call_next(request)
        response.headers["X-Tenant-ID"] = request.state.tenant_id
        return response
