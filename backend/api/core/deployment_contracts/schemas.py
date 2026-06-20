"""
Pydantic schemas for canonical deployment payloads.

Naming convention: camelCase on the wire (the frontend is TypeScript), snake_case
internal field names configured via ``populate_by_name=True`` so the
assemblers can write either style. The frontend should treat these shapes as
the single contract surface.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .status import CanonicalStatus


class _CanonicalModel(BaseModel):
    """Shared base: camelCase wire format, tolerant to unknown fields."""

    model_config = ConfigDict(
        populate_by_name=True,
        use_enum_values=True,
        extra="ignore",
    )


# ---------------------------------------------------------------------------
# Health + monitoring + cost state enums
# ---------------------------------------------------------------------------


class DeploymentHealth(str, Enum):
    """Overall health of the production target."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class MonitoringAvailability(str, Enum):
    """Three-state monitoring visibility model, per the product spec."""

    AVAILABLE = "available"
    PENDING = "pending"
    UNAVAILABLE = "unavailable"


class CostAvailability(str, Enum):
    """Three-state cost visibility model, per the product spec."""

    AVAILABLE = "available"
    PENDING = "pending"
    UNAVAILABLE = "unavailable"


# ---------------------------------------------------------------------------
# Monitoring target (stable identifier the frontend passes to the metrics API)
# ---------------------------------------------------------------------------


class MonitoringTarget(_CanonicalModel):
    """Canonical, stable identifier for a monitoring view.

    The frontend should never infer this from ``deployment_id`` vs
    ``env_id`` — it reads ``monitoringTarget`` from a summary or timeline
    payload and passes it straight through. In B1 we expose one primary
    identifier (``deploymentId``) and the AWS region + optional resource
    hints. In B2 the write-side will attach concrete ECS/ALB/CloudFront
    identifiers once finalization completes.
    """

    kind: Literal["deployment"] = Field(default="deployment")
    deployment_id: str = Field(alias="deploymentId")
    app_id: str = Field(alias="appId")
    region: str = Field(default="us-east-1")
    resource_hints: Dict[str, Any] = Field(
        default_factory=dict,
        alias="resourceHints",
        description="Optional AWS resource ids (ecs cluster/service, alb arn, cloudfront id, s3 bucket).",
    )


# ---------------------------------------------------------------------------
# Deployment summary (one row per deployment)
# ---------------------------------------------------------------------------


class DeploymentSummary(_CanonicalModel):
    """Compact deployment entry used inside application summaries and lists."""

    deployment_id: str = Field(alias="deploymentId")
    app_id: str = Field(alias="appId")
    user_id: str = Field(alias="userId")
    status: CanonicalStatus
    raw_status: Optional[str] = Field(default=None, alias="rawStatus")
    progress: int = Field(default=0, ge=0, le=100)
    current_step: Optional[str] = Field(default=None, alias="currentStep")
    url: Optional[str] = None
    deployment_mode: Optional[str] = Field(default=None, alias="deploymentMode")
    is_production: bool = Field(default=False, alias="isProduction")
    is_active: bool = Field(default=False, alias="isActive")
    is_rollback: bool = Field(default=False, alias="isRollback")
    version: Optional[int] = None
    commit_sha: Optional[str] = Field(default=None, alias="commitSha")
    commit_message: Optional[str] = Field(default=None, alias="commitMessage")
    branch: Optional[str] = None
    trigger: Optional[str] = None
    created_at: Optional[str] = Field(default=None, alias="createdAt")
    updated_at: Optional[str] = Field(default=None, alias="updatedAt")
    completed_at: Optional[str] = Field(default=None, alias="completedAt")
    error_details: Optional[str] = Field(default=None, alias="errorDetails")


# ---------------------------------------------------------------------------
# Application-level deployment summary (the "cards" truth object)
# ---------------------------------------------------------------------------


class ApplicationDeploymentSummary(_CanonicalModel):
    """Per-application deployment truth for app cards and detail headers.

    All derivations the frontend needs to render an application card happen
    here, not on the frontend. This replaces the old habit of deriving state
    from ``application.environments[]`` or ``application.updatedAt``.
    """

    app_id: str = Field(alias="appId")

    # "the run that is currently in-flight for this app" (pending, running,
    # or awaiting approval). There can be more than one in flight across
    # components; we additionally expose the count.
    active_deployment: Optional[DeploymentSummary] = Field(
        default=None, alias="activeDeployment"
    )
    active_deployment_count: int = Field(default=0, alias="activeDeploymentCount")

    # "the most recent deployment, regardless of outcome"
    latest_deployment: Optional[DeploymentSummary] = Field(
        default=None, alias="latestDeployment"
    )

    # "the deployment currently serving traffic". For now: most recent
    # terminal-succeeded deployment that has a URL. Rolled-back deployments
    # do not count.
    current_production_deployment: Optional[DeploymentSummary] = Field(
        default=None, alias="currentProductionDeployment"
    )

    # "the most recent failed deployment" — surfaces a failure badge on
    # the card even when there is also a successful deploy in history.
    latest_failed_deployment: Optional[DeploymentSummary] = Field(
        default=None, alias="latestFailedDeployment"
    )

    # "the deployment the app card resume action should target first".
    # Prefers active (running/awaiting_approval) over latest failed over
    # current production.
    resume_deployment_id: Optional[str] = Field(
        default=None, alias="resumeDeploymentId"
    )

    # Convenience fields for cards
    production_url: Optional[str] = Field(default=None, alias="productionUrl")
    deployment_health: DeploymentHealth = Field(
        default=DeploymentHealth.UNKNOWN, alias="deploymentHealth"
    )
    monitoring_status: MonitoringAvailability = Field(
        default=MonitoringAvailability.PENDING, alias="monitoringStatus"
    )
    cost_status: CostAvailability = Field(
        default=CostAvailability.PENDING, alias="costStatus"
    )
    monitoring_target: Optional[MonitoringTarget] = Field(
        default=None, alias="monitoringTarget"
    )

    # A display-friendly rollup status for the app card badge
    display_status: CanonicalStatus = Field(
        default=CanonicalStatus.PENDING, alias="displayStatus"
    )

    last_deployed_at: Optional[str] = Field(default=None, alias="lastDeployedAt")
    total_deployments: int = Field(default=0, alias="totalDeployments")


# ---------------------------------------------------------------------------
# Timeline (ordered event stream for a single deployment)
# ---------------------------------------------------------------------------


class TimelineEvent(_CanonicalModel):
    """One row in a deployment's normalized event feed."""

    stage: str
    message: str
    status: CanonicalStatus = CanonicalStatus.RUNNING
    timestamp: Optional[str] = None
    component_id: Optional[str] = Field(default=None, alias="componentId")
    level: str = "info"


class DeploymentTimeline(_CanonicalModel):
    """Normalized timeline view for a deployment.

    Covers what the deploy page, the deployment detail page, the
    app-level deployment tab, and the logs view all need to share.
    """

    deployment_id: str = Field(alias="deploymentId")
    app_id: str = Field(alias="appId")
    status: CanonicalStatus
    progress: int = Field(default=0, ge=0, le=100)
    current_step: Optional[str] = Field(default=None, alias="currentStep")
    events: List[TimelineEvent] = Field(default_factory=list)
    component_runs: List[Dict[str, Any]] = Field(
        default_factory=list, alias="componentRuns"
    )
    frontend_url: Optional[str] = Field(default=None, alias="frontendUrl")
    backend_url: Optional[str] = Field(default=None, alias="backendUrl")
    url: Optional[str] = None
    health: DeploymentHealth = DeploymentHealth.UNKNOWN
    monitoring_target: Optional[MonitoringTarget] = Field(
        default=None, alias="monitoringTarget"
    )
    monitoring_status: MonitoringAvailability = Field(
        default=MonitoringAvailability.PENDING, alias="monitoringStatus"
    )
    cost_status: CostAvailability = Field(
        default=CostAvailability.PENDING, alias="costStatus"
    )
    is_finalized: bool = Field(default=False, alias="isFinalized")
    started_at: Optional[str] = Field(default=None, alias="startedAt")
    completed_at: Optional[str] = Field(default=None, alias="completedAt")
    error_details: Optional[str] = Field(default=None, alias="errorDetails")


# ---------------------------------------------------------------------------
# Logs
# ---------------------------------------------------------------------------


class DeploymentLogEntry(_CanonicalModel):
    """One structured log line. Matches what the frontend inline and
    full-screen log views will both consume."""

    id: str
    deployment_id: str = Field(alias="deploymentId")
    timestamp: str
    stage: str = ""
    level: str = "info"
    message: str = ""
    component_id: Optional[str] = Field(default=None, alias="componentId")


class DeploymentLogsResponse(_CanonicalModel):
    """Canonical logs API payload.

    The frontend always receives this exact shape from
    ``GET /deployments/{id}/logs``; no string-array fallback, no raw
    Firestore-specific keys. Ordering is ascending by timestamp so clients
    can append new entries without sorting.
    """

    deployment_id: str = Field(alias="deploymentId")
    component_id: Optional[str] = Field(default=None, alias="componentId")
    stage: Optional[str] = None
    logs: List[DeploymentLogEntry] = Field(default_factory=list)
    count: int = 0
    next_token: Optional[str] = Field(default=None, alias="nextToken")
