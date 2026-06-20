"""
Canonical payload assemblers.

These functions take raw Firestore-shaped dicts (which may be mixed
snake_case/camelCase because of legacy writes) and produce the canonical
schemas from :mod:`schemas`. They never raise on malformed inputs — missing
fields degrade to sensible defaults so a bad record can never take down an
application list.

Nothing here talks to Firestore directly. That keeps the assemblers
trivially testable.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence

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
from .status import CanonicalStatus, is_active_status, normalize_status


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _first(*values: Any, default: Any = None) -> Any:
    """Return the first value that is not None/empty-string."""
    for v in values:
        if v is None:
            continue
        if isinstance(v, str) and v == "":
            continue
        return v
    return default


def _to_iso(value: Any) -> Optional[str]:
    """Coerce Firestore timestamps, datetimes, or strings to ISO-8601 strings."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value
    iso = getattr(value, "isoformat", None)
    if callable(iso):
        try:
            return iso()
        except Exception:
            return None
    return str(value)


def _to_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _sort_key(doc: Dict[str, Any]) -> float:
    """Newest-first sort key that tolerates strings, datetimes, and None."""
    ts = _first(
        doc.get("_normalized_created_at"),
        doc.get("createdAt"),
        doc.get("created_at"),
        default="",
    )
    if not ts:
        return 0.0
    if isinstance(ts, str):
        try:
            parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return parsed.timestamp()
        except Exception:
            return 0.0
    try:
        return ts.timestamp()
    except Exception:
        return 0.0


# ---------------------------------------------------------------------------
# Raw document normalization
# ---------------------------------------------------------------------------


def normalize_deployment_doc(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Unify snake_case / camelCase into a single canonical view.

    Key fields the rest of the codebase consumes are populated under their
    canonical camelCase name, with the snake_case originals preserved so
    downstream code that still reads them is not broken. The returned dict
    is a shallow copy so the caller can mutate without aliasing Firestore.

    This is the one place that decides what a deployment id / app id / user
    id *means* for a given record.
    """
    d = dict(raw) if raw else {}

    deployment_id = _first(
        d.get("deploymentId"),
        d.get("deployment_id"),
        d.get("id"),
        default="",
    )
    app_id = _first(d.get("appId"), d.get("app_id"), default="")
    user_id = _first(d.get("userId"), d.get("user_id"), default="")
    env_id = _first(d.get("envId"), d.get("env_id"), default="")
    region = _first(
        d.get("awsRegion"), d.get("region"), d.get("aws_region"), default="us-east-1"
    )

    raw_status = _first(d.get("status"), default="pending")
    canonical = normalize_status(raw_status)

    created_at = _to_iso(_first(d.get("createdAt"), d.get("created_at")))
    updated_at = _to_iso(_first(d.get("updatedAt"), d.get("updated_at")))
    completed_at = _to_iso(
        _first(
            d.get("completedAt"),
            d.get("completed_at"),
            d.get("failedAt"),
            d.get("failed_at"),
        )
    )

    d["deploymentId"] = deployment_id
    d["appId"] = app_id
    d["userId"] = user_id
    d["envId"] = env_id
    d["awsRegion"] = region
    d["canonicalStatus"] = canonical.value
    d["rawStatus"] = raw_status
    d["_normalized_created_at"] = created_at
    d["_normalized_updated_at"] = updated_at
    d["_normalized_completed_at"] = completed_at

    # Preserve snake_case shadows so legacy consumers keep working
    d.setdefault("deployment_id", deployment_id)
    d.setdefault("app_id", app_id)
    d.setdefault("user_id", user_id)
    d.setdefault("env_id", env_id)
    d.setdefault("aws_region", region)
    return d


# ---------------------------------------------------------------------------
# Per-deployment summary
# ---------------------------------------------------------------------------


def build_deployment_summary(raw: Dict[str, Any]) -> DeploymentSummary:
    """Build a :class:`DeploymentSummary` from a raw Firestore doc."""
    d = normalize_deployment_doc(raw)
    status = normalize_status(d.get("rawStatus"))

    rollback_reason = _first(d.get("rollbackReason"), d.get("rollback_reason"))
    rollback_target = _first(
        d.get("rollbackTargetId"),
        d.get("rollback_target_id"),
        d.get("rollbackOfDeploymentId"),
        d.get("rollback_from_id"),
    )

    return DeploymentSummary(
        deploymentId=d["deploymentId"],
        appId=d["appId"],
        userId=d["userId"],
        status=status,
        rawStatus=d.get("rawStatus"),
        progress=_to_int(d.get("progress"), 0),
        currentStep=_first(d.get("currentStep"), d.get("current_step")),
        url=_first(d.get("url")),
        deploymentMode=_first(d.get("deploymentMode"), d.get("deployment_mode")),
        isProduction=False,  # populated by application summary
        isActive=is_active_status(status),
        isRollback=bool(rollback_target or rollback_reason),
        version=d.get("version") if isinstance(d.get("version"), int) else None,
        commitSha=_first(d.get("commitSha"), d.get("commit_sha")),
        commitMessage=_first(d.get("commitMessage"), d.get("commit_message")),
        branch=_first(d.get("branch")),
        trigger=_first(d.get("trigger")),
        createdAt=d.get("_normalized_created_at"),
        updatedAt=d.get("_normalized_updated_at"),
        completedAt=d.get("_normalized_completed_at"),
        errorDetails=_first(
            d.get("errorDetails"), d.get("error_details"), d.get("error")
        ),
    )


# ---------------------------------------------------------------------------
# Application-level summary
# ---------------------------------------------------------------------------


_HEALTH_VALUES = {h.value for h in DeploymentHealth}
_MONITORING_VALUES = {m.value for m in MonitoringAvailability}
_COST_VALUES = {c.value for c in CostAvailability}


def _resolve_health(
    summary: Optional[DeploymentSummary],
    raw_doc: Optional[Dict[str, Any]] = None,
) -> DeploymentHealth:
    """Return the deployment's health state.

    If the write-side (B2) already persisted an authoritative
    ``deploymentHealth`` value on the record, trust that. Otherwise fall
    back to the status-derived heuristic — the same one B1 has always used,
    so cards never render blank for legacy records.
    """
    if raw_doc is not None:
        persisted = raw_doc.get("deploymentHealth") or raw_doc.get("deployment_health")
        if isinstance(persisted, str) and persisted in _HEALTH_VALUES:
            return DeploymentHealth(persisted)
    if summary is None:
        return DeploymentHealth.UNKNOWN
    status = (
        summary.status
        if isinstance(summary.status, CanonicalStatus)
        else CanonicalStatus(summary.status)
    )
    if status == CanonicalStatus.SUCCEEDED:
        return DeploymentHealth.HEALTHY
    if status == CanonicalStatus.PARTIAL:
        return DeploymentHealth.DEGRADED
    if status in (CanonicalStatus.FAILED, CanonicalStatus.ROLLED_BACK):
        return DeploymentHealth.UNHEALTHY
    return DeploymentHealth.UNKNOWN


def _resolve_monitoring_availability(
    production: Optional[DeploymentSummary],
    active: Optional[DeploymentSummary],
    production_raw: Optional[Dict[str, Any]] = None,
) -> MonitoringAvailability:
    """Availability for the monitoring tab.

    If the production deployment record already carries an authoritative
    ``monitoringStatus`` (written by B2 finalization), use it. Otherwise
    fall back to the heuristic: available when we have a succeeded
    production with a URL; pending while something is running; otherwise
    unavailable.
    """
    if production_raw is not None:
        persisted = production_raw.get("monitoringStatus") or production_raw.get("monitoring_status")
        if isinstance(persisted, str) and persisted in _MONITORING_VALUES:
            return MonitoringAvailability(persisted)
    if production and production.url:
        return MonitoringAvailability.AVAILABLE
    if active is not None:
        return MonitoringAvailability.PENDING
    return MonitoringAvailability.UNAVAILABLE


def _resolve_cost_availability(
    production: Optional[DeploymentSummary],
    active: Optional[DeploymentSummary],
    production_raw: Optional[Dict[str, Any]] = None,
) -> CostAvailability:
    """Mirror of :func:`_resolve_monitoring_availability` for cost."""
    if production_raw is not None:
        persisted = production_raw.get("costStatus") or production_raw.get("cost_status")
        if isinstance(persisted, str) and persisted in _COST_VALUES:
            return CostAvailability(persisted)
    if production and production.url:
        return CostAvailability.AVAILABLE
    if active is not None:
        return CostAvailability.PENDING
    return CostAvailability.UNAVAILABLE


def _pick_active(summaries: Sequence[DeploymentSummary]) -> Optional[DeploymentSummary]:
    """First active deployment, newest first. Awaiting-approval wins over
    pure running/pending because it's the one most likely to need the user."""
    awaiting = [
        s for s in summaries if s.status == CanonicalStatus.AWAITING_APPROVAL.value
    ]
    if awaiting:
        return awaiting[0]
    for s in summaries:
        if is_active_status(CanonicalStatus(s.status)):
            return s
    return None


def _pick_production(
    summaries: Sequence[DeploymentSummary],
) -> Optional[DeploymentSummary]:
    """Most recent succeeded deployment that has a URL and is not a
    rollback-in-flight. Rolled-back deployments are intentionally excluded
    — they're terminal but not serving production traffic."""
    for s in summaries:
        if s.status == CanonicalStatus.SUCCEEDED.value and s.url:
            return s
    return None


def _pick_latest_failed(
    summaries: Sequence[DeploymentSummary],
) -> Optional[DeploymentSummary]:
    for s in summaries:
        if s.status == CanonicalStatus.FAILED.value:
            return s
    return None


def _pick_resume(
    active: Optional[DeploymentSummary],
    latest_failed: Optional[DeploymentSummary],
    production: Optional[DeploymentSummary],
    latest: Optional[DeploymentSummary],
) -> Optional[str]:
    """Priority order for the app-card resume action:

    1. an active run (pending/running/awaiting_approval)
    2. the most recent failure the user should investigate
    3. the current production deployment (so they can inspect it)
    4. the latest deployment of any kind
    """
    for candidate in (active, latest_failed, production, latest):
        if candidate is not None:
            return candidate.deployment_id
    return None


def build_application_summary(
    app_id: str,
    deployments: Iterable[Dict[str, Any]],
) -> ApplicationDeploymentSummary:
    """Assemble the canonical per-application deployment summary.

    ``deployments`` is the iterable of raw Firestore docs for this app,
    in any order. We tolerate mixed snake/camel via
    :func:`normalize_deployment_doc`.
    """
    normalized = [normalize_deployment_doc(d) for d in deployments]
    normalized.sort(key=_sort_key, reverse=True)

    summaries: List[DeploymentSummary] = [
        build_deployment_summary(d) for d in normalized
    ]

    # Maintain a lookup from deployment id → raw normalized doc so we can
    # consult authoritative persisted fields (deploymentHealth etc.) when
    # resolving per-application state below.
    raw_by_id: Dict[str, Dict[str, Any]] = {}
    for n in normalized:
        dep_id = n.get("deploymentId") or ""
        if dep_id:
            raw_by_id[dep_id] = n

    active = _pick_active(summaries)
    production = _pick_production(summaries)
    latest = summaries[0] if summaries else None
    latest_failed = _pick_latest_failed(summaries)

    active_count = sum(
        1 for s in summaries if is_active_status(CanonicalStatus(s.status))
    )

    # Mark the production deployment in the per-row summary so callers that
    # use the rendered list know which one is serving traffic.
    if production is not None:
        production = production.model_copy(update={"is_production": True})

    production_raw = raw_by_id.get(production.deployment_id) if production else None
    # For an app with no production target, prefer the latest failure's
    # persisted finalization data over an "unknown" default so the card
    # still surfaces a concrete unhealthy/unavailable state.
    fallback_raw = (
        production_raw
        if production_raw is not None
        else (raw_by_id.get(latest_failed.deployment_id) if latest_failed else None)
    )

    resume_id = _pick_resume(active, latest_failed, production, latest)

    # Display status precedence: active > partial/failed > production > latest
    if active is not None:
        display = CanonicalStatus(active.status)
    elif latest is not None and CanonicalStatus(latest.status) in (
        CanonicalStatus.PARTIAL,
        CanonicalStatus.FAILED,
        CanonicalStatus.ROLLED_BACK,
    ):
        display = CanonicalStatus(latest.status)
    elif production is not None:
        display = CanonicalStatus.SUCCEEDED
    elif latest is not None:
        display = CanonicalStatus(latest.status)
    else:
        display = CanonicalStatus.PENDING

    monitoring_target: Optional[MonitoringTarget] = None
    for candidate in (active, production, latest):
        if candidate is not None:
            monitoring_target = MonitoringTarget(
                deploymentId=candidate.deployment_id,
                appId=app_id,
                region=_first(
                    # we lost awsRegion in the summary shape on purpose —
                    # pull it back from the raw doc
                    *(
                        [d.get("awsRegion") for d in normalized if d.get("deploymentId") == candidate.deployment_id]
                        or [None]
                    ),
                    default="us-east-1",
                ),
            )
            break

    return ApplicationDeploymentSummary(
        appId=app_id,
        activeDeployment=active,
        activeDeploymentCount=active_count,
        latestDeployment=latest,
        currentProductionDeployment=production,
        latestFailedDeployment=latest_failed,
        resumeDeploymentId=resume_id,
        productionUrl=production.url if production else None,
        deploymentHealth=_resolve_health(production or latest_failed, fallback_raw),
        monitoringStatus=_resolve_monitoring_availability(
            production, active, fallback_raw
        ),
        costStatus=_resolve_cost_availability(
            production, active, fallback_raw
        ),
        monitoringTarget=monitoring_target,
        displayStatus=display,
        lastDeployedAt=(production.completed_at if production else (latest.created_at if latest else None)),
        totalDeployments=len(summaries),
    )


# ---------------------------------------------------------------------------
# Timeline
# ---------------------------------------------------------------------------


def build_deployment_timeline(
    raw: Dict[str, Any],
    log_entries: Optional[Sequence[Dict[str, Any]]] = None,
) -> DeploymentTimeline:
    """Build a :class:`DeploymentTimeline` from a raw deployment doc + logs.

    ``log_entries`` are raw Firestore log docs, ordered any way; we sort
    ascending by timestamp and collapse each into a :class:`TimelineEvent`.
    """
    d = normalize_deployment_doc(raw)
    status = normalize_status(d.get("rawStatus"))

    component_runs = d.get("componentRuns") or d.get("component_runs") or []

    # frontend/backend URLs from fullstack component runs
    frontend_url: Optional[str] = None
    backend_url: Optional[str] = None
    for cr in component_runs:
        ctype = cr.get("type")
        curl = cr.get("url")
        if ctype == "frontend" and curl:
            frontend_url = curl
        elif ctype == "backend" and curl:
            backend_url = curl

    events: List[TimelineEvent] = []
    if log_entries:
        sorted_logs = sorted(
            list(log_entries),
            key=lambda e: _to_iso(e.get("timestamp")) or "",
        )
        for entry in sorted_logs:
            events.append(
                TimelineEvent(
                    stage=str(entry.get("stage") or ""),
                    message=str(entry.get("message") or ""),
                    status=normalize_status(entry.get("status")),
                    timestamp=_to_iso(entry.get("timestamp")),
                    componentId=_first(
                        entry.get("componentId"), entry.get("component_id")
                    ),
                    level=str(entry.get("level") or "info"),
                )
            )

    monitoring_target = resolve_monitoring_target(d)

    # Prefer authoritative persisted values over heuristics. B2 writes these
    # on every terminal-state write, so for a recent deployment we get the
    # probed health / monitoring / cost availability directly.
    persisted_health = d.get("deploymentHealth") or d.get("deployment_health")
    if isinstance(persisted_health, str) and persisted_health in _HEALTH_VALUES:
        health_value = DeploymentHealth(persisted_health)
    else:
        health_value = _resolve_health(build_deployment_summary(d), d)

    persisted_mon = d.get("monitoringStatus") or d.get("monitoring_status")
    if isinstance(persisted_mon, str) and persisted_mon in _MONITORING_VALUES:
        monitoring_status = MonitoringAvailability(persisted_mon)
    elif status == CanonicalStatus.SUCCEEDED and d.get("url"):
        monitoring_status = MonitoringAvailability.AVAILABLE
    elif is_active_status(status):
        monitoring_status = MonitoringAvailability.PENDING
    else:
        monitoring_status = MonitoringAvailability.UNAVAILABLE

    persisted_cost = d.get("costStatus") or d.get("cost_status")
    if isinstance(persisted_cost, str) and persisted_cost in _COST_VALUES:
        cost_status = CostAvailability(persisted_cost)
    elif status == CanonicalStatus.SUCCEEDED and d.get("url"):
        cost_status = CostAvailability.AVAILABLE
    elif is_active_status(status):
        cost_status = CostAvailability.PENDING
    else:
        cost_status = CostAvailability.UNAVAILABLE

    return DeploymentTimeline(
        deploymentId=d["deploymentId"],
        appId=d["appId"],
        status=status,
        progress=_to_int(d.get("progress"), 0),
        currentStep=_first(d.get("currentStep"), d.get("current_step")),
        events=events,
        componentRuns=list(component_runs),
        frontendUrl=frontend_url or _first(d.get("frontendUrl"), d.get("frontend_url")),
        backendUrl=backend_url or _first(d.get("backendUrl"), d.get("backend_url")),
        url=_first(d.get("url")),
        health=health_value,
        monitoringTarget=monitoring_target,
        monitoringStatus=monitoring_status,
        costStatus=cost_status,
        isFinalized=not is_active_status(status),
        startedAt=d.get("_normalized_created_at"),
        completedAt=d.get("_normalized_completed_at"),
        errorDetails=_first(
            d.get("errorDetails"), d.get("error_details"), d.get("error")
        ),
    )


# ---------------------------------------------------------------------------
# Monitoring target resolver
# ---------------------------------------------------------------------------


def resolve_monitoring_target(raw: Dict[str, Any]) -> MonitoringTarget:
    """Build a canonical monitoring target from a deployment doc.

    The frontend calls the metrics API with this target's ``deploymentId``
    directly; no guessing. Resource hints (ECS/ALB/CloudFront/S3 ids) are
    surfaced opportunistically so downstream metric lookups don't have to
    re-read the deployment record.
    """
    d = normalize_deployment_doc(raw) if not raw.get("_normalized_created_at") else raw
    resources = d.get("resources") if isinstance(d.get("resources"), dict) else {}
    hints: Dict[str, Any] = {}
    for key in (
        "ecs_cluster_name",
        "ecs_service_name",
        "load_balancer_arn",
        "target_group_arn",
        "cloudfront_distribution_id",
        "s3_bucket_name",
        "task_definition_arn",
    ):
        if resources.get(key):
            hints[key] = resources[key]
    return MonitoringTarget(
        deploymentId=d.get("deploymentId", ""),
        appId=d.get("appId", ""),
        region=d.get("awsRegion", "us-east-1"),
        resourceHints=hints,
    )


# ---------------------------------------------------------------------------
# Logs response
# ---------------------------------------------------------------------------


def build_logs_response(
    deployment_id: str,
    raw_logs: Iterable[Dict[str, Any]],
    component_id: Optional[str] = None,
    stage: Optional[str] = None,
    next_token: Optional[str] = None,
) -> DeploymentLogsResponse:
    """Build a :class:`DeploymentLogsResponse` from raw Firestore log docs.

    Entries are returned in ascending timestamp order so streaming
    consumers can append without re-sorting.
    """
    entries: List[DeploymentLogEntry] = []
    sorted_docs = sorted(
        list(raw_logs),
        key=lambda e: _to_iso(e.get("timestamp")) or "",
    )
    for doc in sorted_docs:
        entries.append(
            DeploymentLogEntry(
                id=str(doc.get("id") or doc.get("log_id") or ""),
                deploymentId=str(
                    _first(
                        doc.get("deploymentId"),
                        doc.get("deployment_id"),
                        default=deployment_id,
                    )
                ),
                timestamp=_to_iso(doc.get("timestamp")) or "",
                stage=str(doc.get("stage") or ""),
                level=str(doc.get("level") or "info"),
                message=str(doc.get("message") or ""),
                componentId=_first(
                    doc.get("componentId"), doc.get("component_id")
                ),
            )
        )
    return DeploymentLogsResponse(
        deploymentId=deployment_id,
        componentId=component_id,
        stage=stage,
        logs=entries,
        count=len(entries),
        nextToken=next_token,
    )
