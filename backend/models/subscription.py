"""Subscription Firestore schemas."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import Field

from .base import FirestoreDocumentModel, utcnow


class TierName(str, Enum):
    """Supported subscription tiers."""

    HOBBY = "hobby"
    PRODUCTION = "production"
    HIGH_TRAFFIC = "high_traffic"
    ENTERPRISE = "enterprise"


class Subscription(FirestoreDocumentModel):
    """Tenant subscription document tracking billing state over time."""

    subscription_id: str = Field(..., min_length=1)
    tenant_id: str = Field(..., min_length=1)
    tier_id: str = Field(..., min_length=1)
    tier_name: TierName
    status: str = Field(default="active", pattern=r"^(active|trialing|past_due|cancelled|expired)$")
    started_at: datetime = Field(default_factory=utcnow)
    current_period_start: datetime = Field(default_factory=utcnow)
    current_period_end: Optional[datetime] = None
    cancel_at_period_end: bool = False
    external_customer_id: Optional[str] = None
    external_subscription_id: Optional[str] = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class SubscriptionTier(FirestoreDocumentModel):
    """Subscription tier catalog document describing limits and entitlements."""

    tier_id: str = Field(..., min_length=1)
    name: TierName
    price_monthly: float = Field(..., ge=0)
    max_ecs_instances: int = Field(..., ge=-1)
    max_deployments_monthly: int = Field(..., ge=-1)
    max_storage_gb: int = Field(..., ge=-1)
    max_bandwidth_gb: int = Field(..., ge=-1)
    can_connect_aws: bool = False
    priority_support: bool = False
    advanced_monitoring: bool = False
