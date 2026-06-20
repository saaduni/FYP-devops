"""Tests for Firestore-backed schema validation."""

from datetime import datetime, timedelta

import pytest
from pydantic import ValidationError

from backend.core.models import DeploymentRecord, DeploymentSpecification, Intent, MetricsCostSummary
from backend.models import Subscription, Tenant, TierName, validate_firestore_document
from backend.core.models import AppType


def build_spec() -> DeploymentSpecification:
    """Create a small deployment specification for schema tests."""
    return DeploymentSpecification(
        intent=Intent(
            app_type=AppType.PYTHON,
            target_services=["lambda"],
            configuration={"region": "us-east-1"},
        ),
        resources=[{"type": "lambda"}],
        security_config={"iam": "least-privilege"},
        monitoring_config={"cloudwatch": True},
    )


def test_tenant_schema_accepts_valid_payload():
    """Tenant documents should validate and serialize cleanly."""
    tenant = validate_firestore_document(
        Tenant,
        {
            "tenant_id": "tenant-123",
            "name": "Acme Corp",
            "primary_user_id": "user-1",
            "subscription_tier_id": "production",
            "aws_account_id": "123456789012",
            "status": "active",
        },
    )

    assert tenant.tenant_id == "tenant-123"
    assert tenant.to_firestore()["aws_account_id"] == "123456789012"


def test_subscription_schema_uses_tier_enum():
    """Subscriptions should enforce known tier names."""
    subscription = Subscription(
        subscription_id="sub-1",
        tenant_id="tenant-123",
        tier_id="production",
        tier_name=TierName.PRODUCTION,
    )

    assert subscription.tier_name == TierName.PRODUCTION.value


def test_metrics_cost_summary_rejects_invalid_period():
    """Metrics summaries should reject reversed reporting windows."""
    with pytest.raises(ValidationError):
        MetricsCostSummary(
            summary_id="summary-1",
            tenant_id="tenant-123",
            app_id="app-1",
            env_id="prod",
            period_start=datetime.utcnow(),
            period_end=datetime.utcnow() - timedelta(hours=1),
            cpu_avg=45.5,
            memory_avg=60.0,
            requests=100,
            error_rate=0.2,
            cost_usd=12.5,
        )


def test_deployment_record_enforces_progress_range():
    """Deployment records should reject impossible progress values."""
    with pytest.raises(ValidationError):
        DeploymentRecord(
            id="deploy-1",
            tenant_id="tenant-123",
            user_id="user-1",
            app_id="app-1",
            env_id="prod",
            plan_id="plan-1",
            specification=build_spec(),
            status="pending",
            progress=101,
            current_step="Starting",
            provisioned_resources=[],
            cost_estimate={"monthly": 10.0},
            aws_region="us-east-1",
            infra_version=1,
        )
