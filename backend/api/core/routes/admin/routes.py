"""
Admin API routes for managing tenants and resources.

Read operations return from Firestore cache (instant).
Write/heavy operations dispatch Celery tasks and return a task_id for polling.
All routes require admin authentication.
"""

from fastapi import APIRouter, HTTPException, Query, Request, status
from typing import Optional
from pydantic import BaseModel
from middleware.admin_auth import verify_admin, log_admin_action
from core.services.admin_service import AdminService
from core.services.resource_cache_service import ResourceCacheService


admin_router = APIRouter()
admin_service = AdminService()
cache_service = ResourceCacheService()


class CleanupRequest(BaseModel):
    resource_type: Optional[str] = None  # s3, cloudfront, ec2, rds, ecs, all


class SuspendRequest(BaseModel):
    reason: Optional[str] = None


class TenantUpdateRequest(BaseModel):
    name: Optional[str] = None
    subscriptionTierId: Optional[str] = None


class UserRoleUpdateRequest(BaseModel):
    role: str


# ── Tenant listing (fast — Firestore only) ────────────────────────────

@admin_router.get("/tenants")
async def list_tenants(request: Request):
    """List all tenants with AWS accounts. Fast — Firestore only."""
    admin_id = verify_admin(request)

    try:
        tenants = await admin_service.list_all_tenants()

        await log_admin_action(
            admin_id=admin_id,
            action="list_tenants",
            details={'tenant_count': len(tenants)}
        )

        return {
            'tenants': tenants,
            'total': len(tenants)
        }

    except Exception as e:
        print(f"✗ Error listing tenants: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list tenants: {str(e)}"
        )


# ── Tenant details (cached — instant, with optional refresh) ──────────

@admin_router.get("/tenants/{user_id}")
async def get_tenant_details(
    user_id: str,
    request: Request,
    refresh: bool = Query(False, description="Force a fresh AWS scan via Celery"),
):
    """
    Get tenant details with resources and costs.

    By default returns from Firestore cache (instant).
    Pass ?refresh=true to dispatch a background scan and return cached data.
    """
    admin_id = verify_admin(request)

    try:
        # If refresh requested, dispatch Celery scan
        if refresh:
            from tasks.admin_tasks import scan_tenant_resources_task
            result = scan_tenant_resources_task.delay(user_id)
            cache_service.set_scan_pending(user_id, result.id)

            await log_admin_action(
                admin_id=admin_id,
                action="refresh_tenant_resources",
                target_user_id=user_id,
                details={'task_id': result.id}
            )

        # Return from cache (may be stale or pending)
        cached = cache_service.get_tenant_cache(user_id)

        if cached:
            # Enrich with user info from Firestore
            from core.database.firebase import initialize_store
            db = initialize_store()
            user_doc = db.collection("users").document(user_id).get()

            user_info = {}
            if user_doc.exists:
                user_data = user_doc.to_dict()
                user_info = {
                    'user_id': user_id,
                    'email': user_data.get('email'),
                    'display_name': user_data.get('displayName'),
                    'created_at': user_data.get('createdAt'),
                    'suspended': user_data.get('suspended', False),
                }

            # Get deployments
            deployments_query = db.collection('deployments').where('user_id', '==', user_id)
            deployments = [doc.to_dict() for doc in deployments_query.stream()]

            return {
                'user': user_info,
                'aws_account': {
                    'account_id': cached.get('aws_account_id'),
                    'status': 'SUSPENDED' if user_info.get('suspended') else 'ACTIVE',
                },
                'deployments': deployments,
                'resources': cached.get('resources', {}),
                'costs': cached.get('costs', {}),
                'scan_status': cached.get('scan_status', 'unknown'),
                'scanned_at': cached.get('scanned_at'),
                'from_cache': True,
            }

        # No cache at all — fall back to live scan for first-time access
        details = await admin_service.get_tenant_details(user_id)

        # Cache the result for next time
        cache_service.update_tenant_cache(
            user_id=user_id,
            resources=details.get('resources', {}),
            costs=details.get('costs', {}),
            email=details.get('user', {}).get('email'),
            aws_account_id=details.get('aws_account', {}).get('account_id'),
        )

        await log_admin_action(
            admin_id=admin_id,
            action="view_tenant_details",
            target_user_id=user_id,
            target_user_email=details.get('user', {}).get('email')
        )

        details['from_cache'] = False
        return details

    except Exception as e:
        print(f"✗ Error getting tenant details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get tenant details: {str(e)}"
        )


@admin_router.patch("/tenants/{user_id}")
async def update_tenant(
    user_id: str,
    request: Request,
    update: TenantUpdateRequest,
):
    """Update tenant name and/or subscription tier."""
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()
        tenant_ref = db.collection("tenants").document(user_id)
        tenant_doc = tenant_ref.get()

        if not tenant_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Tenant {user_id} not found"
            )

        update_data: dict[str, Any] = {}
        if update.name is not None:
            update_data["name"] = update.name
        if update.subscriptionTierId is not None:
            update_data["subscriptionTierId"] = update.subscriptionTierId

        if not update_data:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No fields to update"
            )

        update_data["updatedAt"] = datetime.utcnow().isoformat()
        tenant_ref.update(update_data)

        await log_admin_action(
            admin_id=admin_id,
            action="update_tenant",
            target_user_id=user_id,
            details=update_data,
        )

        return {"success": True, "updated": update_data}

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating tenant: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update tenant: {str(e)}"
        )


# ── User role management ─────────────────────────────────────────────

@admin_router.patch("/users/{user_id}/role")
async def update_user_role(
    user_id: str,
    request: Request,
    update: UserRoleUpdateRequest,
):
    """Update a user's role."""
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()
        user_ref = db.collection("users").document(user_id)
        user_doc = user_ref.get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {user_id} not found"
            )

        valid_roles = {"admin", "devops_engineer", "developer", "business", "viewer"}
        if update.role not in valid_roles:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role. Must be one of: {', '.join(valid_roles)}"
            )

        user_ref.update({
            "role": update.role,
            "updated_at": datetime.utcnow().isoformat(),
        })

        await log_admin_action(
            admin_id=admin_id,
            action="update_user_role",
            target_user_id=user_id,
            details={"role": update.role},
        )

        return {"success": True, "role": update.role}

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error updating user role: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update user role: {str(e)}"
        )


# ── Dashboard stats (fast — Firestore aggregation) ────────────────────

@admin_router.get("/dashboard-stats")
async def get_dashboard_stats(request: Request):
    """
    Get aggregated dashboard stats: tenant counts, revenue, subscribers,
    tier distribution, and user counts. Fast — Firestore only.
    """
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()

        # ── Tenants ──────────────────────────────────────────────────
        tenants_snap = db.collection('tenants').stream()
        tenants = [doc.to_dict() | {'id': doc.id} for doc in tenants_snap]

        total_tenants = len(tenants)
        active_tenants = sum(1 for t in tenants if t.get('status') == 'active')
        suspended_tenants = sum(1 for t in tenants if t.get('status') == 'suspended')

        # ── Subscription tier distribution ───────────────────────────
        tier_counts: dict[str, int] = {}
        for t in tenants:
            tier_id = t.get('subscriptionTierId', 'unknown')
            tier_counts[tier_id] = tier_counts.get(tier_id, 0) + 1

        # ── Revenue estimate from tier prices ───────────────────────
        tier_prices = {
            'tier-hobby': 0,
            'tier-production': 49,
            'tier-pro': 49,
            'tier-high-traffic': 149,
            'tier-enterprise': 499,
        }
        monthly_revenue = sum(
            tier_prices.get(t.get('subscriptionTierId', ''), 0)
            for t in tenants
            if t.get('status') == 'active'
        )

        # ── Users ────────────────────────────────────────────────────
        users_snap = db.collection('users').stream()
        users = [doc.to_dict() for doc in users_snap]

        total_users = len(users)
        active_users = sum(1 for u in users if u.get('status') == 'active')
        suspended_users = sum(1 for u in users if u.get('status') == 'suspended')

        role_distribution: dict[str, int] = {}
        for u in users:
            role = u.get('role', 'unknown')
            role_distribution[role] = role_distribution.get(role, 0) + 1

        # ── Deployments ──────────────────────────────────────────────
        deployments_snap = db.collection('deployments').stream()
        total_deployments = sum(1 for _ in deployments_snap)

        # ── Recent sign-ups (last 30 days) ───────────────────────────
        from datetime import datetime, timedelta
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        recent_signups = 0
        for u in users:
            created = u.get('createdAt')
            if created:
                if isinstance(created, datetime) and created > thirty_days_ago:
                    recent_signups += 1
                elif isinstance(created, str):
                    try:
                        if datetime.fromisoformat(created.replace('Z', '+00:00')).replace(tzinfo=None) > thirty_days_ago:
                            recent_signups += 1
                    except (ValueError, TypeError):
                        pass

        await log_admin_action(
            admin_id=admin_id,
            action="view_dashboard_stats",
            details={'total_tenants': total_tenants}
        )

        return {
            'tenants': {
                'total': total_tenants,
                'active': active_tenants,
                'suspended': suspended_tenants,
            },
            'users': {
                'total': total_users,
                'active': active_users,
                'suspended': suspended_users,
            },
            'revenue': {
                'monthly_estimated': monthly_revenue,
            },
            'subscriptions': {
                'tier_distribution': tier_counts,
            },
            'roles': {
                'distribution': role_distribution,
            },
            'deployments': {
                'total': total_deployments,
            },
            'recent_signups_30d': recent_signups,
        }

    except Exception as e:
        print(f"✗ Error getting dashboard stats: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get dashboard stats: {str(e)}"
        )


# ── Global summary (cached) ───────────────────────────────────────────

@admin_router.get("/resources/summary")
async def get_resources_summary(
    request: Request,
    refresh: bool = Query(False, description="Force a fresh scan of all tenants"),
):
    """
    Get global summary of all tenants and resources.

    Returns from cache by default (instant).
    Pass ?refresh=true to dispatch background scans for all tenants.
    """
    admin_id = verify_admin(request)

    try:
        if refresh:
            from tasks.admin_tasks import scan_all_tenants_task
            result = scan_all_tenants_task.delay()

            await log_admin_action(
                admin_id=admin_id,
                action="refresh_global_summary",
                details={'task_id': result.id}
            )

        # Return from cache
        summary = cache_service.get_global_summary_from_cache()

        await log_admin_action(
            admin_id=admin_id,
            action="view_global_summary",
            details=summary
        )

        return summary

    except Exception as e:
        print(f"✗ Error getting global summary: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get global summary: {str(e)}"
        )


# ── ECS cleanup (Celery dispatch) ─────────────────────────────────────

@admin_router.delete("/tenants/{user_id}/resources/ecs")
async def cleanup_tenant_ecs_resources(
    user_id: str,
    request: Request,
    app_id: Optional[str] = None,
    dry_run: bool = False
):
    """
    Clean up ECS resources for a tenant.

    Dispatches a Celery task. Returns task_id for polling.
    """
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"User {user_id} not found"
            )

        user_data = user_doc.to_dict()
        user_email = user_data.get('email', 'unknown')
        aws_account_id = user_data.get('aws_account_id')

        if not aws_account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"User {user_id} does not have an AWS account"
            )

        # Dispatch Celery task
        from tasks.admin_tasks import cleanup_tenant_ecs_resources_task
        result = cleanup_tenant_ecs_resources_task.delay(
            user_id=user_id,
            app_id=app_id,
            dry_run=dry_run,
        )

        await log_admin_action(
            admin_id=admin_id,
            action="cleanup_ecs_resources_dispatched",
            target_user_id=user_id,
            target_user_email=user_email,
            details={
                'app_id': app_id,
                'dry_run': dry_run,
                'task_id': result.id,
            }
        )

        return {
            'status': 'queued',
            'task_id': result.id,
            'message': 'ECS cleanup task dispatched. Poll /admin/tasks/{task_id} for status.',
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error dispatching ECS cleanup: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to dispatch ECS cleanup: {str(e)}"
        )


# ── General cleanup (Celery dispatch) ──────────────────────────────────

@admin_router.delete("/tenants/{user_id}/resources")
async def cleanup_tenant_resources(
    user_id: str,
    request: Request,
    resource_type: Optional[str] = Query(None, description="Resource type: s3, cloudfront, ec2, rds, ecs, all"),
):
    """
    Clean up AWS resources for a tenant.

    Dispatches a Celery task. Returns task_id for polling.
    """
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()
        user_email = user_doc.to_dict().get('email') if user_doc.exists else 'unknown'

        # Dispatch Celery task
        from tasks.admin_tasks import cleanup_tenant_resources_task
        result = cleanup_tenant_resources_task.delay(
            user_id=user_id,
            resource_type=resource_type,
        )

        await log_admin_action(
            admin_id=admin_id,
            action="cleanup_resources_dispatched",
            target_user_id=user_id,
            target_user_email=user_email,
            details={
                'resource_type': resource_type or 'all',
                'task_id': result.id,
            }
        )

        return {
            'status': 'queued',
            'task_id': result.id,
            'message': 'Cleanup task dispatched. Poll /admin/tasks/{task_id} for status.',
        }

    except Exception as e:
        print(f"✗ Error dispatching cleanup: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to dispatch cleanup: {str(e)}"
        )


# ── Suspend tenant (Celery dispatch — actually stops AWS resources) ────

@admin_router.post("/tenants/{user_id}/suspend")
async def suspend_tenant(
    user_id: str,
    request: Request,
    suspend_request: Optional[SuspendRequest] = None
):
    """
    Suspend a tenant: scale ECS to 0, disable CloudFront, mark in Firestore.

    Dispatches a Celery task. Returns task_id for polling.
    """
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()
        user_email = user_doc.to_dict().get('email') if user_doc.exists else 'unknown'

        reason = suspend_request.reason if suspend_request else None

        # Dispatch Celery task
        from tasks.admin_tasks import suspend_tenant_task
        result = suspend_tenant_task.delay(user_id=user_id, reason=reason)

        await log_admin_action(
            admin_id=admin_id,
            action="suspend_tenant_dispatched",
            target_user_id=user_id,
            target_user_email=user_email,
            details={'reason': reason, 'task_id': result.id}
        )

        return {
            'status': 'queued',
            'task_id': result.id,
            'message': 'Suspend task dispatched. Poll /admin/tasks/{task_id} for status.',
        }

    except Exception as e:
        print(f"✗ Error dispatching suspend: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to dispatch suspend: {str(e)}"
        )


# ── Activate tenant (Celery dispatch — actually restarts AWS resources) ─

@admin_router.post("/tenants/{user_id}/activate")
async def activate_tenant(user_id: str, request: Request):
    """
    Activate a suspended tenant: restore ECS services, re-enable CloudFront.

    Dispatches a Celery task. Returns task_id for polling.
    """
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()
        user_email = user_doc.to_dict().get('email') if user_doc.exists else 'unknown'

        # Dispatch Celery task
        from tasks.admin_tasks import activate_tenant_task
        result = activate_tenant_task.delay(user_id=user_id)

        await log_admin_action(
            admin_id=admin_id,
            action="activate_tenant_dispatched",
            target_user_id=user_id,
            target_user_email=user_email,
            details={'task_id': result.id}
        )

        return {
            'status': 'queued',
            'task_id': result.id,
            'message': 'Activate task dispatched. Poll /admin/tasks/{task_id} for status.',
        }

    except Exception as e:
        print(f"✗ Error dispatching activate: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to dispatch activate: {str(e)}"
        )


# ── Task status polling ────────────────────────────────────────────────

@admin_router.get("/tasks/{task_id}")
async def get_task_status(task_id: str, request: Request):
    """
    Poll the status of a Celery admin task.

    Returns:
        { task_id, status, result }
        status: PENDING | STARTED | SUCCESS | FAILURE | RETRY | REVOKED
    """
    admin_id = verify_admin(request)

    try:
        from celery_app import celery_app as celery

        result = celery.AsyncResult(task_id)

        response = {
            'task_id': task_id,
            'status': result.status,
        }

        if result.ready():
            response['result'] = result.result
        elif result.status == 'PROGRESS':
            response['progress'] = result.info

        return response

    except Exception as e:
        print(f"✗ Error polling task {task_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get task status: {str(e)}"
        )


# ── Tenant scan status ─────────────────────────────────────────────────

@admin_router.get("/tenants/{user_id}/scan-status")
async def get_tenant_scan_status(user_id: str, request: Request):
    """
    Get the current scan status for a tenant's resource cache.

    Returns:
        { status, task_id, scanned_at, error }
        status: never_scanned | running | completed | failed
    """
    admin_id = verify_admin(request)

    try:
        return cache_service.get_task_status(user_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get scan status: {str(e)}"
        )


# ── Subscription tiers (fast — Firestore only) ──────────────────────

@admin_router.get("/subscription-tiers")
async def list_subscription_tiers(request: Request):
    """List all subscription tiers. Fast — Firestore only."""
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store
        db = initialize_store()

        tiers = []
        for doc in db.collection('subscription_tiers').stream():
            tier_data = doc.to_dict()
            tier_data['id'] = doc.id
            tiers.append(tier_data)

        # If no tiers in Firestore yet, return defaults
        if not tiers:
            tiers = [
                {
                    'id': 'tier-hobby',
                    'tier_id': 'tier-hobby',
                    'name': 'hobby',
                    'price_monthly': 0,
                    'max_ecs_instances': 1,
                    'max_deployments_monthly': 3,
                    'max_storage_gb': 5,
                    'max_bandwidth_gb': 10,
                    'can_connect_aws': False,
                    'priority_support': False,
                    'advanced_monitoring': False,
                },
                {
                    'id': 'tier-production',
                    'tier_id': 'tier-production',
                    'name': 'production',
                    'price_monthly': 49,
                    'max_ecs_instances': 5,
                    'max_deployments_monthly': 30,
                    'max_storage_gb': 50,
                    'max_bandwidth_gb': 100,
                    'can_connect_aws': True,
                    'priority_support': True,
                    'advanced_monitoring': False,
                },
                {
                    'id': 'tier-high-traffic',
                    'tier_id': 'tier-high-traffic',
                    'name': 'high_traffic',
                    'price_monthly': 149,
                    'max_ecs_instances': 20,
                    'max_deployments_monthly': -1,
                    'max_storage_gb': 200,
                    'max_bandwidth_gb': 500,
                    'can_connect_aws': True,
                    'priority_support': True,
                    'advanced_monitoring': True,
                },
                {
                    'id': 'tier-enterprise',
                    'tier_id': 'tier-enterprise',
                    'name': 'enterprise',
                    'price_monthly': 499,
                    'max_ecs_instances': -1,
                    'max_deployments_monthly': -1,
                    'max_storage_gb': -1,
                    'max_bandwidth_gb': -1,
                    'can_connect_aws': True,
                    'priority_support': True,
                    'advanced_monitoring': True,
                },
            ]

        await log_admin_action(
            admin_id=admin_id,
            action="list_subscription_tiers",
            details={'tier_count': len(tiers)}
        )

        return {
            'tiers': tiers,
            'total': len(tiers)
        }

    except Exception as e:
        print(f"✗ Error listing subscription tiers: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to list subscription tiers: {str(e)}"
        )


# ── Audit logs (fast — Firestore only) ────────────────────────────────

@admin_router.get("/audit-logs")
async def get_audit_logs(request: Request, limit: int = 100):
    """Get admin audit logs. Fast — Firestore only."""
    admin_id = verify_admin(request)

    try:
        from core.database.firebase import initialize_store

        db = initialize_store()

        logs_query = (
            db.collection('admin_audit_logs')
            .order_by('timestamp', direction='DESCENDING')
            .limit(limit)
        )

        logs = []
        for doc in logs_query.stream():
            log_data = doc.to_dict()
            log_data['id'] = doc.id
            logs.append(log_data)

        return {
            'logs': logs,
            'total': len(logs)
        }

    except Exception as e:
        print(f"✗ Error getting audit logs: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get audit logs: {str(e)}"
        )
