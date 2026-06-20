"""
Canonical deployment contracts (B1 — read-side truth).

This package defines the single source of truth for what the frontend reads
about applications and deployments. It is deliberately separate from the
storage layer (Firestore) and the write-side pipeline so that:

  1. The frontend consumes stable, normalized shapes regardless of how the
     underlying documents were written (snake_case vs. camelCase, legacy
     "success" vs. new "succeeded", etc.).
  2. The write-side can evolve without breaking the frontend.
  3. Tests can verify the shapes without touching Firestore.

Public surface:
  - CanonicalStatus, normalize_status, is_active_status, is_terminal_status
  - DeploymentSummary, ApplicationDeploymentSummary, DeploymentTimeline,
    DeploymentLogEntry, DeploymentLogsResponse, MonitoringTarget
  - assemblers: build_deployment_summary, build_application_summary,
    build_deployment_timeline, build_logs_response, resolve_monitoring_target
  - normalize_deployment_doc (internal helper, exposed for tests)
"""

from .status import (
    CanonicalStatus,
    is_active_status,
    is_terminal_status,
    normalize_status,
)
from .schemas import (
    ApplicationDeploymentSummary,
    CostAvailability,
    DeploymentHealth,
    DeploymentLogEntry,
    DeploymentLogsResponse,
    DeploymentSummary,
    DeploymentTimeline,
    MonitoringAvailability,
    MonitoringTarget,
    TimelineEvent,
)
from .assemblers import (
    build_application_summary,
    build_deployment_summary,
    build_deployment_timeline,
    build_logs_response,
    normalize_deployment_doc,
    resolve_monitoring_target,
)
from .firestore_adapter import (
    deployment_belongs_to_user,
    fetch_deployment_logs,
    fetch_latest_deployment_event,
    get_deployment_owner,
    iter_deployments_for_app,
    iter_deployments_for_user,
    list_deployments_for_app,
    list_deployments_for_user,
)

__all__ = [
    "CanonicalStatus",
    "is_active_status",
    "is_terminal_status",
    "normalize_status",
    "ApplicationDeploymentSummary",
    "CostAvailability",
    "DeploymentHealth",
    "DeploymentLogEntry",
    "DeploymentLogsResponse",
    "DeploymentSummary",
    "DeploymentTimeline",
    "MonitoringAvailability",
    "MonitoringTarget",
    "TimelineEvent",
    "build_application_summary",
    "build_deployment_summary",
    "build_deployment_timeline",
    "build_logs_response",
    "normalize_deployment_doc",
    "resolve_monitoring_target",
    "deployment_belongs_to_user",
    "fetch_deployment_logs",
    "fetch_latest_deployment_event",
    "get_deployment_owner",
    "iter_deployments_for_app",
    "iter_deployments_for_user",
    "list_deployments_for_app",
    "list_deployments_for_user",
]
