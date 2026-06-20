"""Tenant Firestore schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import Field

from .base import FirestoreDocumentModel, utcnow


class Tenant(FirestoreDocumentModel):
    """Tenant document for organization-level ownership and isolation."""

    tenant_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1, max_length=200)
    primary_user_id: str = Field(..., min_length=1)
    subscription_tier_id: str = Field(..., min_length=1)
    aws_account_id: Optional[str] = Field(default=None, pattern=r"^\d{12}$")
    aws_role_arn: Optional[str] = Field(default=None, min_length=20)
    status: str = Field(default="active", pattern=r"^(active|suspended|pending)$")
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
