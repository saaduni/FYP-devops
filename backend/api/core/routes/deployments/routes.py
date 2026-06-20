"""
Deployment API routes for managing application deployments.

Includes:
- POST /deployments - Create a new deployment (runs 5-agent pipeline)
- GET /deployments - List deployments
- GET /deployments/{id} - Get deployment details
- DELETE /deployments/{id} - Delete deployment
- POST /deployments/{id}/approve - Approve/reject deployment (Phase 3)
- POST /deployments/{id}/rollback - Rollback deployment (Phase 5)
"""

import os
from datetime import datetime
from typing import Any, Dict, Optional

from core.deployment_contracts import (
    build_deployment_timeline,
    build_logs_response,
    deployment_belongs_to_user,
    fetch_deployment_logs,
    fetch_latest_deployment_event,
    normalize_status,
    resolve_monitoring_target,
)
from core.utils.blocking_io import run_blocking
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel

from services.deployment_job_service import (
    run_deployment_pipeline_job,
    run_fullstack_deployment_job,
)
from services.task_dispatcher import TaskDispatcher
from tasks.deployment_tasks import (
    run_deployment_pipeline_task,
    run_fullstack_deployment_task,
)

deployments_router = APIRouter()


def _overlay_live_event_fields(deployment: dict, latest_event: Optional[dict]) -> dict:
    """Prefer live event progress/current-step for active deployments."""
    if not latest_event:
        return deployment

    event_progress = latest_event.get("progress")
    event_message = latest_event.get("message") or latest_event.get("current_step")
    event_status = latest_event.get("agent_status") or latest_event.get("status")
    mapped_status = {
        "complete": "completed",
        "error": "failed",
        "failed": "failed",
    }.get(event_status, event_status)

    if event_progress is not None:
        deployment["progress"] = event_progress
    if event_message:
        deployment["currentStep"] = event_message
        deployment["current_step"] = event_message
    if mapped_status and normalize_status(deployment.get("status")).value in (
        "running",
        "awaiting_approval",
        "pending",
    ):
        deployment["status"] = mapped_status
        deployment["canonicalStatus"] = normalize_status(mapped_status).value
    return deployment


class DeploymentRequest(BaseModel):
    app_id: str
    deployment_type: str = (
        "auto"  # 'auto', 'static_site', 'ec2_app', 'ecs_app', 'ec2_with_db'
    )
    instance_type: Optional[str] = "t3.micro"
    db_instance_type: Optional[str] = "db.t3.micro"
    region: Optional[str] = "us-east-1"
    selected_component: Optional[str] = None  # For monorepo: which component to deploy
    # Manual override fields
    build_command: Optional[str] = None
    start_command: Optional[str] = None
    port: Optional[int] = None
    health_check_path: Optional[str] = None
    base_path: Optional[str] = None
    env_vars: Optional[Dict[str, str]] = None
    resources: Optional[Dict[str, Any]] = None


class ApprovalRequest(BaseModel):
    approved: bool
    reason: Optional[str] = None


class RollbackRequest(BaseModel):
    target_deployment_id: Optional[str] = None  # Rollback to specific deployment
    mode: Optional[str] = "all"  # "all" | "component"


class FullStackDeploymentRequest(BaseModel):
    app_id: str
    component_ids: list = []  # Component IDs to deploy
    deployment_type: str = "auto"
    instance_type: Optional[str] = "t3.micro"
    db_instance_type: Optional[str] = "db.t3.micro"
    region: Optional[str] = "us-east-1"
    # Manual override fields
    build_command: Optional[str] = None
    start_command: Optional[str] = None
    port: Optional[int] = None
    health_check_path: Optional[str] = None
    base_path: Optional[str] = None
    env_vars: Optional[Dict[str, str]] = None
    resources: Optional[Dict[str, Any]] = None


def get_user_from_token(request: Request) -> str:
    """Extract user ID from JWT token in cookies or Authorization header."""
    from utils.jwt.index import decode_token

    token = request.cookies.get("auth_token") or request.cookies.get("token")

    # Fallback: check Authorization header (used by Next.js server-side fetch)
    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated"
        )

    try:
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token"
            )

        return uid
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token"
        )


@deployments_router.post("/deployments")
async def create_deployment(request: Request, deployment_request: DeploymentRequest):
    """
    Create a new deployment.

    Runs the application through the 5-agent orchestration pipeline:
    1. Deployment Planner → resource ordering
    2. Security Agent → IAM/security validation
    3. Cost Optimizer → cost estimation
    4. Approval Gate → cost threshold check
    5. Infrastructure Agent → AWS provisioning
    6. Monitoring Agent → CloudWatch setup
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.services.deployment_service import DeploymentService
        from core.websocket_manager import websocket_manager

        # Verify application exists and user owns it
        db = initialize_store()
        app_doc = (
            db.collection("applications").document(deployment_request.app_id).get()
        )

        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )

        app_data = app_doc.to_dict()

        if app_data.get("createdByUserId") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        # Check if user has AWS tenant
        user_doc = db.collection("users").document(user_id).get()
        user_data = user_doc.to_dict()

        if not user_data.get("aws_account_id"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="AWS tenant not created. Please create AWS tenant in settings first.",
            )

        # Create deployment config
        deployment_config = {
            "type": deployment_request.deployment_type,
            "instance_type": deployment_request.instance_type,
            "db_instance_type": deployment_request.db_instance_type,
            "region": deployment_request.region,
            "build_command": deployment_request.build_command,
            "start_command": deployment_request.start_command,
            "port": deployment_request.port,
            "health_check_path": deployment_request.health_check_path,
            "base_path": deployment_request.base_path,
            "env_vars": deployment_request.env_vars,
            "resources": deployment_request.resources,
        }

        # Generate deployment ID
        import uuid

        deployment_id = str(uuid.uuid4())

        dispatcher = TaskDispatcher()
        dispatcher.submit_background_job(
            coroutine_factory=lambda: run_deployment_pipeline_job(
                user_id=user_id,
                deployment_id=deployment_id,
                app_id=deployment_request.app_id,
                deployment_type=deployment_request.deployment_type,
                instance_type=deployment_request.instance_type or "t3.micro",
                db_instance_type=deployment_request.db_instance_type or "db.t3.micro",
                region=deployment_request.region or "us-east-1",
                selected_component=deployment_request.selected_component,
                build_command=deployment_request.build_command,
                start_command=deployment_request.start_command,
                port=deployment_request.port,
                health_check_path=deployment_request.health_check_path,
                base_path=deployment_request.base_path,
                env_vars=deployment_request.env_vars,
                resources=deployment_request.resources,
            ),
            celery_task=run_deployment_pipeline_task,
            task_kwargs={
                "user_id": user_id,
                "deployment_id": deployment_id,
                "app_id": deployment_request.app_id,
                "deployment_type": deployment_request.deployment_type,
                "instance_type": deployment_request.instance_type or "t3.micro",
                "db_instance_type": deployment_request.db_instance_type
                or "db.t3.micro",
                "region": deployment_request.region or "us-east-1",
                "selected_component": deployment_request.selected_component,
                "build_command": deployment_request.build_command,
                "start_command": deployment_request.start_command,
                "port": deployment_request.port,
                "health_check_path": deployment_request.health_check_path,
                "base_path": deployment_request.base_path,
                "env_vars": deployment_request.env_vars,
                "resources": deployment_request.resources,
            },
        )

        # Return immediately with deployment_id so frontend can connect WebSocket
        return {
            "deployment_id": deployment_id,
            "app_id": deployment_request.app_id,
            "status": "starting",
            "message": "Deployment pipeline started. Follow progress via WebSocket.",
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error creating deployment: {str(e)}")
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create deployment: {str(e)}",
        )


@deployments_router.get("/deployments")
async def list_deployments(
    request: Request,
    app_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    limit: Optional[int] = 10,
    page: Optional[int] = 1,
):
    """
    List deployments for the authenticated user.
    Returns paginated response matching frontend PaginatedResponse<Deployment> type.
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.deployment_contracts import (
            iter_deployments_for_app,
            iter_deployments_for_user,
        )

        db = initialize_store()

        # Read deployments tolerant of legacy mixed snake_case/camelCase
        # writes. Single-app pipeline writes `user_id`/`app_id`; fullstack
        # orchestrator writes `userId`/`appId`. Using a direct
        # where("user_id",...) query used to hide every fullstack run from
        # this list — hence the dedicated adapter.
        if app_id:
            raw_docs = list(iter_deployments_for_app(db, app_id))
            # Filter to this user (adapter is app-scoped, not user-scoped)
            raw_docs = [
                x
                for x in raw_docs
                if (x.get("user_id") == user_id or x.get("userId") == user_id)
            ]
        else:
            raw_docs = list(iter_deployments_for_user(db, user_id))

        # Get all deployments (Firestore doesn't support offset natively)
        all_deployments = []
        for d in raw_docs:
            # Normalize status: backend uses "success", frontend expects "succeeded"
            raw_status = d.get("status", "pending")
            status_map = {"success": "succeeded", "completed": "succeeded"}
            d["status"] = status_map.get(raw_status, raw_status)

            # Canonical 7-state mapping for frontend (F1 migrates UI to this).
            d["canonicalStatus"] = normalize_status(raw_status).value

            # Convert Firestore timestamps to ISO strings
            def to_iso(val):
                if not val:
                    return ""
                if isinstance(val, str):
                    return val
                try:
                    return val.isoformat()
                except:
                    return str(val)

            created_at = to_iso(d.get("created_at") or d.get("createdAt") or "")

            # Add camelCase mappings for frontend, tolerating fullstack records
            # whose source fields were written in camelCase.
            d["deploymentId"] = (
                d.get("deployment_id") or d.get("deploymentId") or d.get("id", "")
            )
            d["appId"] = d.get("app_id") or d.get("appId", "")
            d["envId"] = d.get("env_id") or d.get("envId", "")
            d["startTime"] = created_at
            d["endTime"] = to_iso(
                d.get("completed_at")
                or d.get("completedAt")
                or d.get("failed_at")
                or d.get("failedAt")
                or ""
            )
            d["triggeredByUserId"] = d.get("user_id") or d.get("userId", "")
            d["currentStep"] = d.get("current_step") or d.get("currentStep", "")
            d["awsRegion"] = (
                d.get("region")
                or d.get("aws_region")
                or d.get("awsRegion")
                or "us-east-1"
            )
            d["commitSha"] = d.get("commit_sha") or d.get("commitSha", "")
            d["commitMessage"] = d.get("commit_message") or d.get("commitMessage", "")
            d["infraVersion"] = d.get("version", 1)
            d["errorDetails"] = (
                d.get("error") or d.get("error_details") or d.get("errorDetails", "")
            )
            d["url"] = d.get("url", "")
            d["trigger"] = d.get("trigger", "")
            d["branch"] = d.get("branch") or d.get("config", {}).get("branch", "")
            d["deployment_type"] = d.get("deployment_type") or d.get(
                "deploymentType", ""
            )
            d["selected_component"] = d.get("selected_component") or d.get(
                "selectedComponent", ""
            )
            d["version"] = d.get("version", None)
            d["progress"] = d.get("progress", 0)
            d["rollbackTargetId"] = d.get("rollback_target_id") or d.get(
                "rollbackTargetId", ""
            )
            d["rollbackReason"] = d.get("rollback_reason") or d.get(
                "rollbackReason", ""
            )
            d["deploymentMode"] = d.get("deploymentMode") or d.get(
                "deployment_mode", ""
            )
            # Ensure created_at is serializable
            d["created_at"] = created_at

            if normalize_status(d.get("status")).value in (
                "pending",
                "running",
                "awaiting_approval",
            ):
                latest_event = fetch_latest_deployment_event(
                    db,
                    d["deploymentId"],
                )
                d = _overlay_live_event_fields(d, latest_event)

            all_deployments.append(d)

        # Apply status filter if specified, matching against the canonical
        # 7-state vocabulary so ``?status_filter=running`` catches
        # ``deploying``, ``in_progress``, ``starting``, etc.
        if status_filter:
            canonical_filter = normalize_status(status_filter).value
            all_deployments = [
                d
                for d in all_deployments
                if d.get("canonicalStatus") == canonical_filter
            ]

        # Sort by created_at descending (handle both string as datetime types)
        def get_sort_key(deployment):
            created_at = deployment.get("created_at", "")
            if not created_at:
                return 0
            if isinstance(created_at, str):
                try:
                    from datetime import datetime as dt

                    parsed = dt.fromisoformat(created_at.replace("Z", "+00:00"))
                    return parsed.timestamp()
                except:
                    return 0
            # It's a datetime object (Firestore DatetimeWithNanoseconds)
            try:
                return created_at.timestamp()
            except:
                return 0

        all_deployments.sort(key=get_sort_key, reverse=True)

        # Enrich with app name
        app_cache = {}
        for dep in all_deployments:
            aid = dep.get("app_id", "")
            if aid and aid not in app_cache:
                try:
                    app_doc = db.collection("applications").document(aid).get()
                    app_cache[aid] = (
                        app_doc.to_dict().get("name", "Unknown")
                        if app_doc.exists
                        else "Unknown"
                    )
                except Exception:
                    app_cache[aid] = "Unknown"
            dep["appName"] = app_cache.get(aid, "Unknown")

        # Paginate
        total = len(all_deployments)
        total_pages = max(1, (total + limit - 1) // limit) if limit else 1
        start_idx = ((page or 1) - 1) * (limit or 10)
        paginated = all_deployments[start_idx : start_idx + (limit or 10)]

        return {
            "data": paginated,
            "pagination": {
                "page": page or 1,
                "limit": limit or 10,
                "total": total,
                "totalPages": total_pages,
            },
        }

    except Exception as e:
        print(f"✗ Error listing deployments: {str(e)}")
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list deployments",
        )


@deployments_router.get("/deployments/recent")
async def get_recent_deployments(request: Request, limit: int = 5):
    """
    Get the most recent deployments for the dashboard.
    Returns a flat array of deployment objects.
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.deployment_contracts import iter_deployments_for_user

        db = initialize_store()
        raw_deployments = await run_blocking(
            lambda: list(iter_deployments_for_user(db, user_id)),
            timeout=3.0,
            operation="Firestore recent deployments query",
        )

        deployments = []
        for d in raw_deployments:
            raw_status = d.get("status", "pending")
            d["canonicalStatus"] = normalize_status(raw_status).value
            d["deploymentId"] = (
                d.get("deployment_id") or d.get("deploymentId") or d.get("id", "")
            )
            d["appId"] = d.get("app_id") or d.get("appId", "")
            d["envId"] = d.get("env_id") or d.get("envId", "")
            d["startTime"] = d.get("created_at") or d.get("createdAt") or ""
            d["endTime"] = (
                d.get("completed_at")
                or d.get("completedAt")
                or d.get("failed_at")
                or d.get("failedAt")
                or ""
            )
            d["triggeredByUserId"] = d.get("user_id") or d.get("userId", "")
            d["currentStep"] = d.get("current_step") or d.get("currentStep", "")
            d["awsRegion"] = (
                d.get("region")
                or d.get("aws_region")
                or d.get("awsRegion")
                or "us-east-1"
            )
            d["commitSha"] = d.get("commit_sha") or d.get("commitSha", "")
            d["commitMessage"] = d.get("commit_message") or d.get("commitMessage", "")
            d["infraVersion"] = d.get("version", 1)

            deployments.append(d)

        deployments.sort(key=lambda x: str(x.get("startTime") or ""), reverse=True)
        deployments = deployments[:limit]

        app_ids = {d["appId"] for d in deployments if d.get("appId")}
        app_names: dict[str, str] = {}
        for aid in app_ids:
            try:
                app_doc = await run_blocking(
                    lambda app_id=aid: (
                        db.collection("applications").document(app_id).get()
                    ),
                    timeout=2.0,
                    operation=f"Firestore app lookup for deployment {aid}",
                )
                app_names[aid] = (
                    app_doc.to_dict().get("name", "Unknown")
                    if app_doc.exists
                    else "Unknown"
                )
            except HTTPException:
                app_names[aid] = "Unknown"

        for d in deployments:
            d["appName"] = app_names.get(d.get("appId", ""), "Unknown")

        return deployments

    except Exception as e:
        print(f"✗ Error getting recent deployments: {str(e)}")
        return []


@deployments_router.get("/deployments/stats")
async def get_deployment_stats(request: Request):
    """
    Get deployment statistics for the dashboard.
    Returns { total, active, succeeded, failed, successRate }
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.deployment_contracts import (
            CanonicalStatus,
            iter_deployments_for_user,
        )

        db = initialize_store()

        total = 0
        succeeded = 0
        failed = 0
        active = 0

        for data in iter_deployments_for_user(db, user_id):
            total += 1
            canonical = normalize_status(data.get("status"))
            if canonical == CanonicalStatus.SUCCEEDED:
                succeeded += 1
            elif canonical in (CanonicalStatus.FAILED, CanonicalStatus.ROLLED_BACK):
                failed += 1
            elif canonical in (
                CanonicalStatus.PENDING,
                CanonicalStatus.RUNNING,
                CanonicalStatus.AWAITING_APPROVAL,
            ):
                active += 1
            # PARTIAL intentionally not counted as active or failed — it's
            # terminal and has its own semantics; treat it as a half-success
            # so success_rate reflects delivery truth.

        completed = succeeded + failed
        success_rate = round((succeeded / completed) * 100) if completed > 0 else 0

        return {
            "total": total,
            "active": active,
            "succeeded": succeeded,
            "failed": failed,
            "successRate": success_rate,
        }

    except Exception as e:
        print(f"✗ Error getting deployment stats: {str(e)}")
        return {"total": 0, "active": 0, "succeeded": 0, "failed": 0, "successRate": 0}


@deployments_router.get("/deployments/versions/{app_id}")
async def get_deployment_versions(app_id: str, request: Request, limit: int = 20):
    """
    Get deployment version history for an application.
    Returns deployments with version metadata (commit, trigger, rollback info).
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.deployment_contracts import iter_deployments_for_app

        db = initialize_store()

        # Verify app ownership
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            raise HTTPException(status_code=404, detail="Application not found")

        app_data = app_doc.to_dict()
        if (
            app_data.get("createdByUserId") != user_id
            and app_data.get("userId") != user_id
            and app_data.get("user_id") != user_id
        ):
            raise HTTPException(status_code=403, detail="Access denied")

        # Get deployments for this app
        versions = []
        for data in iter_deployments_for_app(db, app_id):
            if data.get("trigger") == "env_vars_update":
                continue
            versions.append(
                {
                    "deploymentId": data.get("deployment_id")
                    or data.get("deploymentId")
                    or data.get("id", ""),
                    "version": data.get("version"),
                    "status": data.get("status"),
                    "commitSha": data.get("commit_sha"),
                    "commitMessage": data.get("commit_message"),
                    "branch": data.get("branch"),
                    "trigger": data.get("trigger", "manual"),
                    "pusher": data.get("pusher"),
                    "url": data.get("url"),
                    "rollbackTargetId": data.get("rollback_target_id"),
                    "rollbackReason": data.get("rollback_reason"),
                    "createdAt": data.get("created_at"),
                    "completedAt": data.get("completed_at"),
                }
            )

        # Sort by version desc (or created_at if no version)
        versions.sort(
            key=lambda x: (x.get("version") or 0, x.get("createdAt") or ""),
            reverse=True,
        )

        return {
            "versions": versions[:limit],
            "total": len(versions),
            "appName": app_data.get("name", "Unknown"),
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error getting deployment versions: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get deployment versions")


@deployments_router.get("/deployments/{deployment_id}")
async def get_deployment(deployment_id: str, request: Request):
    """
    Get a specific deployment with camelCase field mapping.
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store

        db = initialize_store()
        deployment_doc = db.collection("deployments").document(deployment_id).get()

        if not deployment_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found"
            )

        d = deployment_doc.to_dict()

        # Verify ownership tolerant of fullstack camelCase records
        if not deployment_belongs_to_user(d, user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        # Enrich with app name
        app_name = "Unknown"
        aid = d.get("app_id") or d.get("appId") or ""
        if aid:
            try:
                app_doc = db.collection("applications").document(aid).get()
                if app_doc.exists:
                    app_name = app_doc.to_dict().get("name", "Unknown")
            except Exception:
                pass

        # Canonical contract payloads (B1). Frontend migrates to reading
        # `timeline` + `monitoringTarget` + `canonicalStatus`; legacy fields
        # are preserved for backward compatibility with existing UI code.
        latest_event = None
        if normalize_status(d.get("status")).value in (
            "pending",
            "running",
            "awaiting_approval",
        ):
            latest_event = fetch_latest_deployment_event(db, deployment_id)
            d = _overlay_live_event_fields(d, latest_event)

        canonical_timeline = None
        monitoring_target = None
        canonical_status_value = normalize_status(d.get("status")).value
        try:
            raw_log_docs = []
            try:
                raw_log_docs = fetch_deployment_logs(db, deployment_id, limit=200)
            except Exception as log_err:
                print(f"⚠ Could not read logs for timeline {deployment_id}: {log_err}")
            timeline = build_deployment_timeline(d, log_entries=raw_log_docs)
            canonical_timeline = timeline.model_dump(by_alias=True, exclude_none=False)
            monitoring_target = resolve_monitoring_target(d).model_dump(
                by_alias=True, exclude_none=False
            )
        except Exception as tl_err:
            print(f"⚠ Could not build canonical timeline for {deployment_id}: {tl_err}")

        # Map snake_case → camelCase (frontend expects both)
        return {
            "canonicalStatus": canonical_status_value,
            "timeline": canonical_timeline,
            "monitoringTarget": monitoring_target,
            # Identity (tolerant of fullstack camelCase writes)
            "deploymentId": d.get("deployment_id")
            or d.get("deploymentId")
            or deployment_id,
            "deployment_id": d.get("deployment_id")
            or d.get("deploymentId")
            or deployment_id,
            "tenantId": d.get("tenant_id") or d.get("tenantId", "default"),
            "appId": d.get("app_id") or d.get("appId", ""),
            "app_id": d.get("app_id") or d.get("appId", ""),
            "appName": app_name,
            "envId": d.get("env_id") or d.get("envId", ""),
            "planId": d.get("plan_id") or d.get("planId", ""),
            "triggeredByUserId": d.get("user_id") or d.get("userId", ""),
            "user_id": d.get("user_id") or d.get("userId", ""),
            "deploymentMode": d.get("deploymentMode") or d.get("deployment_mode", ""),
            "componentRuns": d.get("componentRuns") or d.get("component_runs", []),
            # Status
            "status": d.get("status", "unknown"),
            "progress": latest_event.get("progress", d.get("progress", 0))
            if latest_event
            else d.get("progress", 0),
            "currentStep": (
                latest_event.get("message") or latest_event.get("current_step")
            )
            if latest_event
            else (d.get("current_step") or d.get("currentStep", "")),
            # Deployment info
            "deployment_type": d.get("deployment_type") or d.get("deploymentType", ""),
            "awsRegion": d.get("region")
            or d.get("aws_region")
            or d.get("awsRegion")
            or "us-east-1",
            "url": d.get("url", ""),
            "error": d.get("error", ""),
            "errorDetails": d.get("error")
            or d.get("error_details")
            or d.get("errorDetails", ""),
            # Timing
            "startTime": d.get("created_at") or d.get("createdAt", ""),
            "created_at": d.get("created_at") or d.get("createdAt", ""),
            "endTime": d.get("completed_at")
            or d.get("completedAt")
            or d.get("failed_at")
            or d.get("failedAt", ""),
            "completed_at": d.get("completed_at") or d.get("completedAt", ""),
            # Version tracking
            "version": d.get("version"),
            "infraVersion": d.get("version", 1),
            "commitSha": d.get("commit_sha", ""),
            "commit_sha": d.get("commit_sha", ""),
            "commitMessage": d.get("commit_message", ""),
            "commit_message": d.get("commit_message", ""),
            "branch": d.get("branch", ""),
            "trigger": d.get("trigger", "manual"),
            "pusher": d.get("pusher", ""),
            # Rollback
            "previousVersionId": d.get("previous_version_id", ""),
            "rollbackOfDeploymentId": d.get("rollback_from_id", ""),
            "rollbackTargetId": d.get("rollback_target_id", ""),
            "rollbackReason": d.get("rollback_reason", ""),
            # Resources
            "resources": d.get("resources", {}),
            "config": d.get("config", {}),
            "build_result": d.get("build_result", {}),
            # AWS info
            "aws_account_id": d.get("aws_account_id", ""),
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error getting deployment: {str(e)}")
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get deployment",
        )


@deployments_router.delete("/deployments/{deployment_id}")
async def delete_deployment(deployment_id: str, request: Request):
    """
    Delete a deployment and clean up AWS resources.
    """
    user_id = get_user_from_token(request)

    try:
        from core.services.deployment_service import DeploymentService

        deployment_service = DeploymentService()

        print(f"→ Deleting deployment {deployment_id}")

        result = await deployment_service.delete_deployment(deployment_id, user_id)

        print(f"✓ Deployment deleted: {deployment_id}")

        return result

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error deleting deployment: {str(e)}")
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete deployment: {str(e)}",
        )


@deployments_router.post("/deployments/{deployment_id}/approve")
async def approve_deployment(
    deployment_id: str, request: Request, approval: ApprovalRequest = None
):
    """
    Approve a pending deployment and resume the pipeline.

    Used when cost exceeds threshold and requires user approval.
    (Phase 3 - Approval Gates)
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.websocket_manager import websocket_manager

        db = initialize_store()
        deployment_doc = db.collection("deployments").document(deployment_id).get()

        if not deployment_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found"
            )

        deployment_data = deployment_doc.to_dict()

        if (
            deployment_data.get("user_id") != user_id
            and deployment_data.get("userId") != user_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        if deployment_data.get("status") != "pending_approval":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Deployment is not awaiting approval (status: {deployment_data.get('status')})",
            )

        # Update approval status and mark as deploying again
        update_data = {
            "approval_status": "approved",
            "approved_by": user_id,
            "approved_at": datetime.utcnow().isoformat(),
            "status": "deploying",
            "current_step": "Approved — resuming deployment pipeline...",
        }

        db.collection("deployments").document(deployment_id).update(update_data)

        # Broadcast approval via WebSocket (both in-process and Redis LIST)
        approval_message = {
            "type": "status_update",
            "agent": "approval_gate",
            "agent_status": "approved",
            "stage": "approved",
            "message": "✅ Approved — resuming deployment pipeline...",
            "current_step": "Approved — resuming deployment pipeline...",
            "progress": 45,
            "timestamp": datetime.utcnow().isoformat(),
            "additional_data": {"agent": "approval_gate", "agent_status": "approved"},
        }
        try:
            await websocket_manager.broadcast_to_tenant(
                tenant_id=user_id,
                deployment_id=deployment_id,
                message=approval_message,
            )
        except Exception as e:
            print(f"⚠ WebSocket broadcast error on approval: {e}")
        # Also push to Redis LIST so the polling WebSocket handler delivers it
        try:
            import json as _json

            import redis as sync_redis

            redis_url = os.getenv("REDIS_URL")
            r = (
                sync_redis.from_url(redis_url, decode_responses=True)
                if redis_url
                else sync_redis.Redis(
                    host=os.getenv("REDIS_HOST", "localhost"),
                    port=int(os.getenv("REDIS_PORT", "6379")),
                    db=int(os.getenv("REDIS_DB", "0")),
                    password=os.getenv("REDIS_PASSWORD"),
                    decode_responses=True,
                )
            )
            list_key = f"deployment:{deployment_id}:messages"
            r.rpush(list_key, _json.dumps(approval_message))
            r.expire(list_key, 3600)
            r.close()
        except Exception as e:
            print(f"⚠ Redis push error on approval: {e}")

        # Resume the deployment pipeline via Celery (same as initial deployment)
        # This ensures: (1) runs in worker process, (2) status_callback pushes to Redis LIST,
        # (3) doesn't block API event loop with subprocess calls
        app_id = deployment_data.get("app_id") or deployment_data.get("appId")
        config = deployment_data.get("config", {})

        from services.deployment_job_service import (
            run_deployment_pipeline_job,
            run_fullstack_deployment_job,
        )
        from services.task_dispatcher import TaskDispatcher
        from tasks.deployment_tasks import (
            run_deployment_pipeline_task,
            run_fullstack_deployment_task,
        )

        dispatcher = TaskDispatcher()
        if deployment_data.get("deploymentMode") == "fullstack_bundle":
            component_ids = [
                cr.get("componentId")
                for cr in deployment_data.get("componentRuns", [])
                if cr.get("componentId")
            ]
            dispatcher.submit_background_job(
                coroutine_factory=lambda: run_fullstack_deployment_job(
                    user_id=user_id,
                    deployment_id=deployment_id,
                    app_id=app_id,
                    component_ids=component_ids,
                    deployment_type=config.get("type", "auto"),
                    instance_type=config.get("instance_type", "t3.micro"),
                    db_instance_type=config.get("db_instance_type", "db.t3.micro"),
                    region=config.get("region", "us-east-1"),
                    pre_approved=True,
                ),
                celery_task=run_fullstack_deployment_task,
                task_kwargs={
                    "user_id": user_id,
                    "deployment_id": deployment_id,
                    "app_id": app_id,
                    "component_ids": component_ids,
                    "deployment_type": config.get("type", "auto"),
                    "instance_type": config.get("instance_type", "t3.micro"),
                    "db_instance_type": config.get("db_instance_type", "db.t3.micro"),
                    "region": config.get("region", "us-east-1"),
                    "pre_approved": True,
                },
            )
        else:
            dispatcher.submit_background_job(
                coroutine_factory=lambda: run_deployment_pipeline_job(
                    user_id=user_id,
                    deployment_id=deployment_id,
                    app_id=app_id,
                    deployment_type=config.get("type", "auto"),
                    instance_type=config.get("instance_type", "t3.micro"),
                    db_instance_type=config.get("db_instance_type", "db.t3.micro"),
                    region=config.get("region", "us-east-1"),
                    selected_component=deployment_data.get("selected_component"),
                    pre_approved=True,
                ),
                celery_task=run_deployment_pipeline_task,
                task_kwargs={
                    "user_id": user_id,
                    "deployment_id": deployment_id,
                    "app_id": app_id,
                    "deployment_type": config.get("type", "auto"),
                    "instance_type": config.get("instance_type", "t3.micro"),
                    "db_instance_type": config.get("db_instance_type", "db.t3.micro"),
                    "region": config.get("region", "us-east-1"),
                    "selected_component": deployment_data.get("selected_component"),
                    "pre_approved": True,
                },
            )

        return {
            "deployment_id": deployment_id,
            "approved": True,
            "message": "Deployment approved — resuming pipeline",
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error approving deployment: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process approval: {str(e)}",
        )


@deployments_router.post("/deployments/{deployment_id}/reject")
async def reject_deployment(deployment_id: str, request: Request):
    """
    Reject a pending deployment (cost threshold exceeded).
    Marks the deployment as rejected/failed.
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.websocket_manager import websocket_manager

        db = initialize_store()
        deployment_doc = db.collection("deployments").document(deployment_id).get()

        if not deployment_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found"
            )

        deployment_data = deployment_doc.to_dict()

        if deployment_data.get("user_id") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        # Update status to rejected/failed
        update_data = {
            "approval_status": "rejected",
            "rejected_by": user_id,
            "rejected_at": datetime.utcnow().isoformat(),
            "status": "failed",
            "errorDetails": "Deployment rejected by user (cost threshold exceeded)",
        }

        db.collection("deployments").document(deployment_id).update(update_data)

        # Broadcast rejection via WebSocket
        try:
            await websocket_manager.broadcast_to_tenant(
                tenant_id=user_id,
                deployment_id=deployment_id,
                message={
                    "type": "status_update",
                    "agent": "approval_gate",
                    "agent_status": "failed",
                    "stage": "failed",
                    "message": "Deployment rejected by user",
                    "current_step": "Deployment rejected by user",
                    "progress": 40,
                    "timestamp": datetime.utcnow().isoformat(),
                    "additional_data": {
                        "agent": "approval_gate",
                        "agent_status": "failed",
                    },
                },
            )
        except Exception:
            pass

        return {
            "deployment_id": deployment_id,
            "approved": False,
            "message": "Deployment rejected",
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error rejecting deployment: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process rejection: {str(e)}",
        )


@deployments_router.post("/deployments/{deployment_id}/rollback")
async def rollback_deployment(
    deployment_id: str, request: Request, rollback: RollbackRequest = None
):
    """
    Rollback a deployment to previous state.
    (Phase 5 - Rollback Capability)

    Supports two modes:
    - mode="all": Rollback entire deployment (default)
    - mode="component": Rollback only a specific component (requires component_id in target_deployment_id)
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.services.deployment_service import DeploymentService

        db = initialize_store()
        deployment_doc = db.collection("deployments").document(deployment_id).get()

        if not deployment_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found"
            )

        deployment_data = deployment_doc.to_dict()

        if (
            deployment_data.get("user_id") != user_id
            and deployment_data.get("userId") != user_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        rollback_mode = rollback.mode if rollback else "all"

        # Component-level rollback for fullstack deployments
        if (
            rollback_mode == "component"
            and deployment_data.get("deploymentMode") == "fullstack_bundle"
        ):
            component_id = rollback.target_deployment_id  # Reuse field for component_id
            if not component_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Component rollback requires component_id in target_deployment_id field",
                )

            component_runs = deployment_data.get("componentRuns", [])
            target_comp = None
            for cr in component_runs:
                if cr.get("componentId") == component_id:
                    target_comp = cr
                    break

            if not target_comp:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Component {component_id} not found in deployment",
                )

            # Mark component as rolled back
            target_comp["status"] = "rolled_back"
            target_comp["rolledBackAt"] = datetime.utcnow().isoformat()
            target_comp["errorDetails"] = None

            # Update overall status
            all_rolled_back = all(
                cr.get("status") == "rolled_back" for cr in component_runs
            )
            new_overall_status = "rolled_back" if all_rolled_back else "partial"

            db.collection("deployments").document(deployment_id).update(
                {
                    "componentRuns": component_runs,
                    "status": new_overall_status,
                    "updatedAt": datetime.utcnow().isoformat(),
                }
            )

            return {
                "deployment_id": deployment_id,
                "component_id": component_id,
                "status": "rolled_back",
                "overall_status": new_overall_status,
                "message": f"Component {component_id} rolled back successfully",
            }

        # Full rollback (default behavior): restore an immutable previous artifact
        # instead of deleting the current resources. If the caller provides a
        # target_deployment_id, use it; otherwise use previous_version_id.
        target_deployment_id = rollback.target_deployment_id if rollback else None
        target_deployment_id = target_deployment_id or deployment_data.get(
            "previous_version_id"
        )
        if not target_deployment_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No rollback target found for this deployment",
            )

        target_doc = db.collection("deployments").document(target_deployment_id).get()
        if not target_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Rollback target deployment not found",
            )
        target_data = target_doc.to_dict() or {}
        target_data.setdefault("deployment_id", target_doc.id)
        if target_data.get("status") not in ("succeeded", "success", "completed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Rollback target must be a successful deployment",
            )

        if (target_data.get("deployment_type") or "").lower() in (
            "ecs_app",
            "ecs_with_db",
        ):
            from core.services.webhook_build_service import WebhookBuildService

            await WebhookBuildService()._rollback_ecs(
                db=db,
                app_id=target_data.get("app_id") or deployment_data.get("app_id"),
                last_good_deployment=target_data,
                rollback_deployment_id=deployment_id,
            )
        else:
            deployment_service = DeploymentService()
            await deployment_service.delete_deployment(deployment_id, user_id)

        # Update status
        update_data = {
            "status": "rolled_back",
            "rolled_back_at": datetime.utcnow().isoformat(),
            "rollback_target_id": target_deployment_id,
        }

        # For fullstack deployments, also mark all components as rolled back
        if deployment_data.get("deploymentMode") == "fullstack_bundle":
            component_runs = deployment_data.get("componentRuns", [])
            for cr in component_runs:
                cr["status"] = "rolled_back"
                cr["rolledBackAt"] = datetime.utcnow().isoformat()
            update_data["componentRuns"] = component_runs

        db.collection("deployments").document(deployment_id).update(update_data)

        return {
            "deployment_id": deployment_id,
            "status": "rolled_back",
            "message": "Deployment rolled back successfully",
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error rolling back deployment: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to rollback deployment: {str(e)}",
        )


# ---------------------------------------------------------------------------
# Smart Deployment Mode endpoints
# ---------------------------------------------------------------------------


@deployments_router.post("/deployments/fullstack")
async def create_fullstack_deployment(
    request: Request, fs_request: FullStackDeploymentRequest
):
    """
    Create a full-stack deployment (frontend + backend together).

    Deploys both components sequentially with automatic environment linking:
    1. Deploy backend → discover URL
    2. Deploy frontend with backend URL injected
    3. Update backend CORS with frontend URL
    4. Health checks on both
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store

        db = initialize_store()

        # Verify application
        app_doc = db.collection("applications").document(fs_request.app_id).get()
        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )

        app_data = app_doc.to_dict()
        if app_data.get("createdByUserId") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        # Check AWS tenant
        user_doc = db.collection("users").document(user_id).get()
        user_data = user_doc.to_dict()
        if not user_data.get("aws_account_id"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="AWS tenant not created. Please create AWS tenant in settings first.",
            )

        # Get components from app data
        components = app_data.get("components", [])

        # Recovery: if components are empty, try to re-classify from code analysis
        if not components and app_data.get("codeAnalysis"):
            try:
                from core.services.repo_classifier import RepoClassifier

                classification = RepoClassifier.classify_from_analysis(
                    app_data["codeAnalysis"]
                )
                components = [c.to_dict() for c in classification.components]
                # Persist the recovered components so we don't have to re-classify again
                db.collection("applications").document(fs_request.app_id).update(
                    {
                        "components": components,
                        "repo_mode": classification.repo_mode.value,
                    }
                )
                print(
                    f"✓ Recovered {len(components)} components from code analysis re-classification"
                )
            except Exception as e:
                print(f"⚠ Could not recover components from analysis: {e}")

        # Filter to requested component IDs if specified
        if fs_request.component_ids:
            components = [
                c for c in components if c.get("id") in fs_request.component_ids
            ]

        if not components:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No components found for full-stack deployment. Ensure repo is classified.",
            )

        deployment_config = {
            "type": fs_request.deployment_type,
            "instance_type": fs_request.instance_type,
            "db_instance_type": fs_request.db_instance_type,
            "region": fs_request.region,
            "build_command": fs_request.build_command,
            "start_command": fs_request.start_command,
            "port": fs_request.port,
            "health_check_path": fs_request.health_check_path,
            "base_path": fs_request.base_path,
            "env_vars": fs_request.env_vars,
            "resources": fs_request.resources,
        }

        # Status callback for WebSocket updates
        # Create a deployment ID up front so Celery, Firestore, and the WebSocket use the same ID
        import uuid as _uuid

        preliminary_id = str(_uuid.uuid4())

        dispatcher = TaskDispatcher()
        dispatcher.submit_background_job(
            coroutine_factory=lambda: run_fullstack_deployment_job(
                user_id=user_id,
                deployment_id=preliminary_id,
                app_id=fs_request.app_id,
                component_ids=list(fs_request.component_ids or []),
                deployment_type=fs_request.deployment_type,
                instance_type=fs_request.instance_type or "t3.micro",
                db_instance_type=fs_request.db_instance_type or "db.t3.micro",
                region=fs_request.region or "us-east-1",
                pre_approved=False,
                build_command=fs_request.build_command,
                start_command=fs_request.start_command,
                port=fs_request.port,
                health_check_path=fs_request.health_check_path,
                base_path=fs_request.base_path,
                env_vars=fs_request.env_vars,
                resources=fs_request.resources,
            ),
            celery_task=run_fullstack_deployment_task,
            task_kwargs={
                "user_id": user_id,
                "deployment_id": preliminary_id,
                "app_id": fs_request.app_id,
                "component_ids": list(fs_request.component_ids or []),
                "deployment_type": fs_request.deployment_type,
                "instance_type": fs_request.instance_type or "t3.micro",
                "db_instance_type": fs_request.db_instance_type or "db.t3.micro",
                "region": fs_request.region or "us-east-1",
                "pre_approved": False,
                "build_command": fs_request.build_command,
                "start_command": fs_request.start_command,
                "port": fs_request.port,
                "health_check_path": fs_request.health_check_path,
                "base_path": fs_request.base_path,
                "env_vars": fs_request.env_vars,
                "resources": fs_request.resources,
            },
        )

        return {
            "deployment_id": preliminary_id,
            "status": "pending",
            "message": "Full-stack deployment started. Monitor progress via WebSocket.",
            "app_id": fs_request.app_id,
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error creating full-stack deployment: {str(e)}")
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create full-stack deployment: {str(e)}",
        )


@deployments_router.post(
    "/deployments/{deployment_id}/redeploy-component/{component_id}"
)
async def redeploy_component(deployment_id: str, component_id: str, request: Request):
    """
    Redeploy a single component within an existing full-stack deployment.

    Preserves the state of other components.
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.services.fullstack_orchestrator import FullStackOrchestrator

        db = initialize_store()

        # Verify deployment exists and belongs to user
        deploy_doc = db.collection("deployments").document(deployment_id).get()
        if not deploy_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found"
            )

        deploy_data = deploy_doc.to_dict()
        if (
            deploy_data.get("userId") != user_id
            and deploy_data.get("user_id") != user_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        # Verify it's a fullstack deployment
        if deploy_data.get("deploymentMode") != "fullstack_bundle":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Component redeploy is only available for full-stack deployments.",
            )

        app_id = deploy_data.get("appId") or deploy_data.get("app_id")

        # Status callback for WebSocket updates during redeploy
        from core.websocket_manager import websocket_manager

        _redeploy_progress = {"value": 0}

        async def status_callback(agent: str, stage: str, message: str):
            agent_progress = {
                "deployment_planner": 15,
                "security_agent": 25,
                "cost_optimizer": 35,
                "approval_gate": 40,
                "infrastructure_agent": 60,
                "build_agent": 80,
                "monitoring_agent": 90,
            }
            if stage in ("failed", "error"):
                progress = _redeploy_progress["value"]
            elif stage == "completed":
                progress = 100
            else:
                base = agent_progress.get(agent, _redeploy_progress["value"])
                progress = max(base, _redeploy_progress["value"])
            _redeploy_progress["value"] = progress

            try:
                await websocket_manager.broadcast_to_tenant(
                    tenant_id=user_id,
                    deployment_id=deployment_id,
                    message={
                        "type": "status_update",
                        "agent": agent,
                        "agent_status": stage,
                        "stage": stage,
                        "message": message,
                        "current_step": message,
                        "progress": progress,
                        "timestamp": datetime.utcnow().isoformat(),
                        "deployment_mode": "fullstack_bundle",
                        "component_id": component_id,
                        "additional_data": {"agent": agent, "agent_status": stage},
                    },
                )
            except Exception as e:
                print(f"⚠ WebSocket broadcast error during redeploy: {e}")

        orchestrator = FullStackOrchestrator()
        result = await orchestrator.redeploy_component(
            deployment_id=deployment_id,
            component_id=component_id,
            user_id=user_id,
            app_id=app_id,
            deployment_config=deploy_data.get("config", {}),
            status_callback=status_callback,
        )

        return result

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error redeploying component: {str(e)}")
        import traceback

        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to redeploy component: {str(e)}",
        )


@deployments_router.get("/deployments/{deployment_id}/logs")
async def get_deployment_logs(
    deployment_id: str,
    request: Request,
    component_id: Optional[str] = None,
    stage: Optional[str] = None,
    limit: Optional[int] = None,
):
    """
    Get deployment logs, optionally filtered by component_id and stage.

    Logs are stored in Firestore sub-collection: /deployments/{id}/logs/{log_id}
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store

        db = initialize_store()

        # Verify deployment exists and belongs to user
        deploy_doc = db.collection("deployments").document(deployment_id).get()
        if not deploy_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found"
            )

        deploy_data = deploy_doc.to_dict()
        if not deployment_belongs_to_user(deploy_data, user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        # Fetch raw logs (newest first from Firestore), then let the canonical
        # assembler sort ascending for streaming consumers.
        raw_logs = fetch_deployment_logs(
            db,
            deployment_id,
            component_id=component_id,
            stage=stage,
            limit=limit or 0,
        )

        canonical = build_logs_response(
            deployment_id=deployment_id,
            raw_logs=raw_logs,
            component_id=component_id,
            stage=stage,
        )
        # Emit the canonical (camelCase) shape plus a small set of legacy
        # snake_case aliases so existing frontend log consumers don't break
        # before F1 migrates them to the canonical contract.
        payload = canonical.model_dump(by_alias=True, exclude_none=False)
        payload["deployment_id"] = payload.get("deploymentId")
        payload["component_id"] = payload.get("componentId")
        return payload

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error getting deployment logs: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get deployment logs: {str(e)}",
        )


@deployments_router.get("/applications/{app_id}/components")
async def get_application_components(app_id: str, request: Request):
    """
    Get components for an application with their current deployment status.

    Returns component info merged with latest deployment status, URL, and last deploy time.
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store

        db = initialize_store()

        # Verify application
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Application not found"
            )

        app_data = app_doc.to_dict()
        if app_data.get("createdByUserId") != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Access denied"
            )

        components = app_data.get("components", [])

        # Get latest deployment for this app to get component status
        latest_deployment = None
        deploy_query = (
            db.collection("deployments")
            .where("appId", "==", app_id)
            .order_by("createdAt", direction="DESCENDING")
            .limit(1)
        )

        # Try with userId field too
        try:
            for doc in deploy_query.stream():
                latest_deployment = doc.to_dict()
                break
        except Exception:
            # Fallback: get all and sort manually
            deploy_query = db.collection("deployments").where("appId", "==", app_id)
            all_deploys = []
            for doc in deploy_query.stream():
                d = doc.to_dict()
                all_deploys.append(d)
            if all_deploys:
                latest_deployment = max(
                    all_deploys, key=lambda d: d.get("createdAt", "")
                )

        # Merge component info with deployment status
        component_runs = {}
        if latest_deployment:
            for cr in latest_deployment.get("componentRuns", []):
                component_runs[cr.get("componentId", "")] = cr

        enriched_components = []
        for comp in components:
            comp_id = comp.get("id", "")
            run = component_runs.get(comp_id, {})

            enriched = {
                **comp,
                "status": run.get("status", "not_deployed"),
                "url": run.get("url"),
                "lastDeployedAt": run.get("completedAt") or run.get("startedAt"),
                "errorDetails": run.get("errorDetails"),
            }
            enriched_components.append(enriched)

        return {
            "app_id": app_id,
            "repo_mode": app_data.get("repo_mode", "single_app"),
            "is_fullstack_coupled": app_data.get("is_fullstack_coupled", False),
            "components": enriched_components,
            "latest_deployment_id": latest_deployment.get("id")
            if latest_deployment
            else None,
            "latest_deployment_status": latest_deployment.get("status")
            if latest_deployment
            else None,
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error getting application components: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get application components: {str(e)}",
        )
