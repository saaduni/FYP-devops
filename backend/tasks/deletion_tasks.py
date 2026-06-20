"""Celery tasks for async AWS resource cleanup.

The API route is responsible for:
  1. Fetching all app metadata from Firestore.
  2. Deleting Firestore documents immediately so the frontend reflects the change.
  3. Queuing this task with every piece of data the worker needs.

The worker therefore NEVER has to read the application or user document from
Firestore.  It only writes to ``applicationCleanups/{app_id}`` for progress
tracking, and even that is wrapped in a broad try/except so a transient
Firestore failure does not abort the AWS cleanup.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from celery_app import celery_app

logger = logging.getLogger(__name__)


def _write_cleanup_status(
    app_id: str,
    status: str,
    deleted_resources: Optional[List[str]] = None,
    failed_resources: Optional[List[str]] = None,
    error: Optional[str] = None,
    user_id: Optional[str] = None,
):
    """Best-effort progress write to Firestore.  Never raises."""
    try:
        from core.database.firebase import initialize_store

        db = initialize_store()
        doc_ref = db.collection("applicationCleanups").document(app_id)
        existing = doc_ref.get().to_dict() or {}

        update: Dict[str, Any] = {
            "status": status,
            "updated_at": datetime.utcnow().isoformat(),
        }
        if user_id:
            update["user_id"] = user_id
        if deleted_resources is not None:
            merged = list({*existing.get("resources_deleted", []), *deleted_resources})
            update["resources_deleted"] = merged
        if failed_resources is not None:
            merged = list({*existing.get("resources_failed", []), *failed_resources})
            update["resources_failed"] = merged
        if error:
            update["error"] = error
        if status in ("completed", "failed"):
            update["completed_at"] = datetime.utcnow().isoformat()
        if status == "in_progress" and not existing.get("started_at"):
            update["started_at"] = datetime.utcnow().isoformat()

        doc_ref.set(update, merge=True)
    except Exception as e:
        logger.warning("Could not write cleanup status for %s: %s", app_id, e)


@celery_app.task(name="deletion.delete_application", bind=True, max_retries=2, default_retry_delay=60)
def delete_application_task(
    self,
    app_id: str,
    user_id: str,
    aws_account_id: str,
    deployment_type: Optional[str],
    resources: Dict[str, Any],
    component_apps: List[Dict[str, Any]],
):
    """
    Background AWS resource cleanup.

    All Firestore documents (including the app record) have already been
    deleted by the API route.  The worker only touches AWS and the optional
    ``applicationCleanups`` progress document.
    """
    try:
        asyncio.run(
            _run_aws_cleanup(
                app_id=app_id,
                user_id=user_id,
                aws_account_id=aws_account_id,
                deployment_type=deployment_type,
                resources=resources,
                component_apps=component_apps,
            )
        )
    except Exception as exc:
        logger.exception("delete_application_task failed for app=%s", app_id)
        _write_cleanup_status(app_id, "failed", error=str(exc), user_id=user_id)
        raise self.retry(exc=exc)


async def _run_aws_cleanup(
    app_id: str,
    user_id: str,
    aws_account_id: str,
    deployment_type: Optional[str],
    resources: Dict[str, Any],
    component_apps: List[Dict[str, Any]],
):
    from core.services.aws_account_service import AWSAccountService
    from core.services.cleanup_service import CleanupService

    _write_cleanup_status(app_id, "in_progress", user_id=user_id)

    # ── 1. Assume into tenant AWS account ───────────────────────────
    try:
        aws_service = AWSAccountService()
        session = aws_service.assume_user_account_role(aws_account_id)
    except Exception as e:
        logger.error("Failed to assume AWS role for account %s: %s", aws_account_id, e)
        _write_cleanup_status(app_id, "failed", error=f"AWS role assumption failed: {e}", user_id=user_id)
        return

    cleanup_service = CleanupService(session)

    # ── 2. Main app AWS cleanup ─────────────────────────────────────
    aws_ok = True
    aws_error: Optional[str] = None
    all_deleted: List[str] = []
    all_failed: List[str] = []

    if deployment_type and resources:
        try:
            result = await cleanup_service.cleanup_application(
                app_id=app_id,
                deployment_type=deployment_type,
                resources=resources,
            )
            all_deleted.extend(result.get("deleted_resources", []))
            all_failed.extend(result.get("failed_resources", []))
            _write_cleanup_status(
                app_id, "in_progress",
                deleted_resources=all_deleted,
                failed_resources=all_failed,
                user_id=user_id,
            )
            if all_failed:
                aws_ok = False
                aws_error = f"AWS cleanup partially failed: {len(all_failed)} resource(s) could not be deleted"
        except Exception as e:
            logger.exception("AWS cleanup failed for main app=%s", app_id)
            aws_ok = False
            aws_error = str(e)
            all_failed.append(str(e))
    else:
        logger.info("No AWS resources to clean for app=%s (deployment_type=%s, resources=%s)", app_id, deployment_type, bool(resources))

    # ── 3. Component apps (fullstack) AWS cleanup ────────────────────
    for comp in component_apps:
        comp_id = comp.get("app_id")
        comp_type = comp.get("deployment_type")
        comp_resources = comp.get("resources", {})
        if not (comp_type and comp_resources):
            continue
        try:
            comp_result = await cleanup_service.cleanup_application(
                app_id=comp_id,
                deployment_type=comp_type,
                resources=comp_resources,
            )
            all_deleted.extend(comp_result.get("deleted_resources", []))
            all_failed.extend(comp_result.get("failed_resources", []))
        except Exception as e:
            logger.warning("Component AWS cleanup failed for %s: %s", comp_id, e)
            all_failed.append(f"{comp_id}: {e}")

    # ── 4. Schedule CloudFront chained deletion ──────────────────────
    dist_id = resources.get("cloudfront_distribution_id")
    if dist_id:
        delete_cloudfront_task.apply_async(
            kwargs={
                "dist_id": dist_id,
                "app_id": app_id,
                "user_id": user_id,
                "aws_account_id": aws_account_id,
            },
            countdown=900,  # 15 minutes
        )

    # ── 5. Final status ──────────────────────────────────────────────
    if aws_ok:
        _write_cleanup_status(
            app_id,
            "completed",
            deleted_resources=all_deleted,
            failed_resources=all_failed,
            user_id=user_id,
        )
        logger.info("AWS cleanup completed for app=%s  deleted=%d failed=%d", app_id, len(all_deleted), len(all_failed))
    else:
        _write_cleanup_status(
            app_id,
            "failed",
            deleted_resources=all_deleted,
            failed_resources=all_failed,
            error=aws_error,
            user_id=user_id,
        )
        logger.error("AWS cleanup failed for app=%s: %s", app_id, aws_error)


@celery_app.task(name="deletion.delete_cloudfront_distribution", bind=True, max_retries=10, default_retry_delay=300)
def delete_cloudfront_task(self, *, dist_id: str, app_id: str, user_id: str, aws_account_id: str):
    """
    Wait for a CloudFront distribution to be fully disabled, then delete it.

    Scheduled ~15 minutes after the main cleanup disables the distribution.
    Retries every 5 minutes until the distribution status is ``Deployed``
    and ``Enabled == False``.
    """
    try:
        from core.services.aws_account_service import AWSAccountService

        aws_service = AWSAccountService()
        session = aws_service.assume_user_account_role(aws_account_id)
        cloudfront = session.client("cloudfront")

        resp = cloudfront.get_distribution(Id=dist_id)
        dist = resp["Distribution"]
        status = dist.get("Status", "")
        enabled = dist.get("DistributionConfig", {}).get("Enabled", True)

        if status == "Deployed" and not enabled:
            etag = resp["ETag"]
            cloudfront.delete_distribution(Id=dist_id, IfMatch=etag)
            _write_cleanup_status(
                app_id,
                "completed",
                deleted_resources=[f"cloudfront_deleted:{dist_id}"],
                user_id=user_id,
            )
            logger.info("CloudFront distribution %s deleted for app=%s", dist_id, app_id)
        else:
            raise self.retry(
                exc=Exception(
                    f"CloudFront {dist_id} not ready: status={status}, enabled={enabled}"
                )
            )
    except Exception as exc:
        logger.exception("delete_cloudfront_task failed for dist=%s app=%s", dist_id, app_id)
        raise self.retry(exc=exc)
