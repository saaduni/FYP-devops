"""Celery tasks for admin operations — resource scanning, cleanup, suspend, activate."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from celery_app import celery_app

logger = logging.getLogger(__name__)


# ── Resource scanning ──────────────────────────────────────────────────

@celery_app.task(name="admin.scan_tenant_resources", bind=True)
def scan_tenant_resources_task(self, user_id: str):
    """
    Scan all AWS resources for a single tenant and cache results in Firestore.

    This is the heavy operation (5-15s of AWS API calls) that should NOT
    run on the FastAPI event loop.
    """
    from core.services.resource_cache_service import ResourceCacheService
    from core.services.resource_scanner import ResourceScanner
    from core.services.cost_calculator import CostCalculator
    from core.services.aws_account_service import AWSAccountService
    from core.database.firebase import initialize_store

    cache = ResourceCacheService()

    try:
        # 1. Get tenant AWS account info
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()
        if not user_doc.exists:
            cache.set_scan_failed(user_id, "User not found")
            return {"status": "failed", "error": "User not found"}

        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")
        email = user_data.get("email")

        if not aws_account_id:
            cache.set_scan_failed(user_id, "No AWS account linked")
            return {"status": "failed", "error": "No AWS account linked"}

        # 2. Assume into tenant AWS account
        aws_service = AWSAccountService()
        user_session = aws_service.assume_user_account_role(aws_account_id)

        # 3. Scan all resources
        scanner = ResourceScanner()
        resources = scanner.scan_all_resources(user_session)

        # 4. Calculate costs
        calculator = CostCalculator()
        costs = calculator.calculate_total_cost(resources)

        # 5. Write to cache
        cache.update_tenant_cache(
            user_id=user_id,
            resources=resources,
            costs=costs,
            email=email,
            aws_account_id=aws_account_id,
        )

        logger.info("Tenant scan completed: user_id=%s cost=%.2f", user_id, costs.get("total_monthly_cost", 0))
        return {"status": "completed", "user_id": user_id}

    except Exception as e:
        logger.error("Tenant scan failed: user_id=%s error=%s", user_id, e)
        cache.set_scan_failed(user_id, str(e))
        return {"status": "failed", "user_id": user_id, "error": str(e)}


@celery_app.task(name="admin.scan_all_tenants")
def scan_all_tenants_task():
    """
    Dispatch individual scan tasks for every tenant with an AWS account.

    Returns a group result so the caller can track overall progress.
    """
    from core.database.firebase import initialize_store

    db = initialize_store()
    users_ref = db.collection("users")
    query = users_ref.where("aws_account_id", "!=", None)

    task_ids = []
    for user_doc in query.stream():
        user_id = user_doc.id
        result = scan_tenant_resources_task.delay(user_id)
        task_ids.append({"user_id": user_id, "task_id": result.id})

    logger.info("Dispatched scans for %d tenants", len(task_ids))
    return {"status": "dispatched", "tenant_count": len(task_ids), "tasks": task_ids}


# ── Resource cleanup ──────────────────────────────────────────────────

@celery_app.task(name="admin.cleanup_tenant_resources", bind=True)
def cleanup_tenant_resources_task(self, user_id: str, resource_type: str = None):
    """
    Clean up AWS resources for a tenant (runs in Celery worker).

    After cleanup, re-scans to update the cache.
    """
    from core.services.admin_service import AdminService

    try:
        admin_service = AdminService()
        report = asyncio.run(admin_service.cleanup_tenant_resources(user_id, resource_type))

        # Re-scan after cleanup to update cache
        scan_tenant_resources_task.delay(user_id)

        logger.info("Tenant cleanup completed: user_id=%s report=%s", user_id, report)
        return {"status": "completed", "user_id": user_id, "report": report}

    except Exception as e:
        logger.error("Tenant cleanup failed: user_id=%s error=%s", user_id, e)
        return {"status": "failed", "user_id": user_id, "error": str(e)}


@celery_app.task(name="admin.cleanup_tenant_ecs_resources", bind=True)
def cleanup_tenant_ecs_resources_task(self, user_id: str, app_id: str = None, dry_run: bool = False):
    """
    Clean up ECS resources for a tenant (runs in Celery worker).
    """
    from core.database.firebase import initialize_store
    from core.services.aws_account_service import AWSAccountService

    try:
        db = initialize_store()
        user_doc = db.collection("users").document(user_id).get()
        if not user_doc.exists:
            return {"status": "failed", "error": "User not found"}

        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")
        if not aws_account_id:
            return {"status": "failed", "error": "No AWS account linked"}

        aws_service = AWSAccountService()
        user_session = aws_service.assume_user_account_role(aws_account_id)

        import sys
        import os
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))

        from cleanup_ecs_resources import ECSResourceCleaner

        cleaner = ECSResourceCleaner(
            aws_account_id=aws_account_id,
            region="us-east-1",
            dry_run=dry_run,
        )

        import io
        from contextlib import redirect_stdout

        output_buffer = io.StringIO()
        with redirect_stdout(output_buffer):
            cleaner.cleanup_all(prefix="opsynth", app_id=app_id)

        cleanup_output = output_buffer.getvalue()

        deleted_resources = []
        failed_resources = []
        for line in cleanup_output.split("\n"):
            if "✓ Deleted" in line or "✓ Deregistered" in line:
                deleted_resources.append(line.strip())
            elif "✗ Failed" in line:
                failed_resources.append(line.strip())

        # Re-scan after cleanup
        scan_tenant_resources_task.delay(user_id)

        logger.info("ECS cleanup completed: user_id=%s deleted=%d failed=%d",
                     user_id, len(deleted_resources), len(failed_resources))

        return {
            "status": "completed",
            "user_id": user_id,
            "app_id": app_id,
            "dry_run": dry_run,
            "deleted_resources": deleted_resources,
            "failed_resources": failed_resources,
            "output": cleanup_output,
        }

    except Exception as e:
        logger.error("ECS cleanup failed: user_id=%s error=%s", user_id, e)
        return {"status": "failed", "user_id": user_id, "error": str(e)}


# ── Suspend / Activate ────────────────────────────────────────────────

@celery_app.task(name="admin.suspend_tenant", bind=True)
def suspend_tenant_task(self, user_id: str, reason: str = None):
    """
    Suspend a tenant: scale ECS to 0, disable CloudFront, update Firestore.

    This completes the TODO items in AdminService.suspend_tenant().
    """
    from core.database.firebase import initialize_store
    from core.services.aws_account_service import AWSAccountService

    db = initialize_store()
    user_doc = db.collection("users").document(user_id).get()
    if not user_doc.exists:
        return {"status": "failed", "error": "User not found"}

    user_data = user_doc.to_dict()
    aws_account_id = user_data.get("aws_account_id")

    actions_taken = []

    # 1. Mark suspended in Firestore
    db.collection("users").document(user_id).update({
        "suspended": True,
        "suspended_at": datetime.utcnow().isoformat(),
        "suspension_reason": reason,
    })
    actions_taken.append("firestore_marked_suspended")

    if not aws_account_id:
        return {"status": "completed", "user_id": user_id, "actions": actions_taken,
                "warning": "No AWS account — only Firestore updated"}

    try:
        aws_service = AWSAccountService()
        session = aws_service.assume_user_account_role(aws_account_id)
        region = "us-east-1"

        # 2. Scale all ECS services to 0
        try:
            ecs = session.client("ecs", region_name=region)
            clusters = ecs.list_clusters().get("clusterArns", [])
            for cluster_arn in clusters:
                cluster_name = cluster_arn.split("/")[-1]
                svc_arns = ecs.list_services(cluster=cluster_name).get("serviceArns", [])
                for svc_arn in svc_arns:
                    svc_name = svc_arn.split("/")[-1]
                    ecs.update_service(cluster=cluster_name, service=svc_name, desiredCount=0)
                    actions_taken.append(f"scaled_{svc_name}_to_0")
            logger.info("Suspended ECS services for user %s", user_id)
        except Exception as e:
            actions_taken.append(f"ecs_suspend_error: {e}")
            logger.warning("ECS suspend error for %s: %s", user_id, e)

        # 3. Disable CloudFront distributions
        try:
            cloudfront = session.client("cloudfront")
            dists = cloudfront.list_distributions()
            for dist in dists.get("DistributionList", {}).get("Items", []):
                dist_id = dist["Id"]
                config_resp = cloudfront.get_distribution_config(Id=dist_id)
                config = config_resp["DistributionConfig"]
                etag = config_resp["ETag"]
                if config.get("Enabled"):
                    config["Enabled"] = False
                    cloudfront.update_distribution(Id=dist_id, DistributionConfig=config, IfMatch=etag)
                    actions_taken.append(f"disabled_cf_{dist_id}")
            logger.info("Suspended CloudFront for user %s", user_id)
        except Exception as e:
            actions_taken.append(f"cloudfront_suspend_error: {e}")
            logger.warning("CloudFront suspend error for %s: %s", user_id, e)

    except Exception as e:
        actions_taken.append(f"aws_assume_error: {e}")
        logger.error("AWS assume error for %s: %s", user_id, e)

    # Re-scan to reflect suspended state
    scan_tenant_resources_task.delay(user_id)

    return {"status": "completed", "user_id": user_id, "actions": actions_taken}


@celery_app.task(name="admin.activate_tenant", bind=True)
def activate_tenant_task(self, user_id: str):
    """
    Activate a suspended tenant: restore ECS services, re-enable CloudFront.
    """
    from core.database.firebase import initialize_store
    from core.services.aws_account_service import AWSAccountService

    db = initialize_store()
    user_doc = db.collection("users").document(user_id).get()
    if not user_doc.exists:
        return {"status": "failed", "error": "User not found"}

    user_data = user_doc.to_dict()
    aws_account_id = user_data.get("aws_account_id")

    actions_taken = []

    # 1. Mark active in Firestore
    db.collection("users").document(user_id).update({
        "suspended": False,
        "suspended_at": None,
        "suspension_reason": None,
    })
    actions_taken.append("firestore_marked_active")

    if not aws_account_id:
        return {"status": "completed", "user_id": user_id, "actions": actions_taken,
                "warning": "No AWS account — only Firestore updated"}

    try:
        aws_service = AWSAccountService()
        session = aws_service.assume_user_account_role(aws_account_id)
        region = "us-east-1"

        # 2. Scale ECS services back to 1
        try:
            ecs = session.client("ecs", region_name=region)
            clusters = ecs.list_clusters().get("clusterArns", [])
            for cluster_arn in clusters:
                cluster_name = cluster_arn.split("/")[-1]
                svc_arns = ecs.list_services(cluster=cluster_name).get("serviceArns", [])
                for svc_arn in svc_arns:
                    svc_name = svc_arn.split("/")[-1]
                    ecs.update_service(
                        cluster=cluster_name,
                        service=svc_name,
                        desiredCount=1,
                        forceNewDeployment=True,
                    )
                    actions_taken.append(f"scaled_{svc_name}_to_1")
            logger.info("Activated ECS services for user %s", user_id)
        except Exception as e:
            actions_taken.append(f"ecs_activate_error: {e}")
            logger.warning("ECS activate error for %s: %s", user_id, e)

        # 3. Re-enable CloudFront distributions
        try:
            cloudfront = session.client("cloudfront")
            dists = cloudfront.list_distributions()
            for dist in dists.get("DistributionList", {}).get("Items", []):
                dist_id = dist["Id"]
                config_resp = cloudfront.get_distribution_config(Id=dist_id)
                config = config_resp["DistributionConfig"]
                etag = config_resp["ETag"]
                if not config.get("Enabled"):
                    config["Enabled"] = True
                    cloudfront.update_distribution(Id=dist_id, DistributionConfig=config, IfMatch=etag)
                    actions_taken.append(f"enabled_cf_{dist_id}")
            logger.info("Activated CloudFront for user %s", user_id)
        except Exception as e:
            actions_taken.append(f"cloudfront_activate_error: {e}")
            logger.warning("CloudFront activate error for %s: %s", user_id, e)

    except Exception as e:
        actions_taken.append(f"aws_assume_error: {e}")
        logger.error("AWS assume error for %s: %s", user_id, e)

    # Re-scan to reflect activated state
    scan_tenant_resources_task.delay(user_id)

    return {"status": "completed", "user_id": user_id, "actions": actions_taken}
