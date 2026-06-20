"""Celery tasks for background cost tracking and Firestore caching."""

from __future__ import annotations

import asyncio
import logging

from celery_app import celery_app
from core.database.firebase import initialize_store
from core.services.cost_tracking_service import CostTrackingService

logger = logging.getLogger(__name__)


@celery_app.task(name="billing.sync_monthly_costs")
def sync_monthly_costs_task(user_id: str):
    """
    Fetch current month costs from AWS Cost Explorer and cache in Firestore.
    Should be scheduled to run once daily via Celery beat.
    """
    db = initialize_store()
    user_doc = db.collection("users").document(user_id).get()
    if not user_doc.exists:
        return {"status": "failed", "error": "User not found"}

    aws_account_id = user_doc.to_dict().get("aws_account_id")
    if not aws_account_id:
        return {"status": "skipped", "reason": "No AWS account linked"}

    cost_service = CostTrackingService(firestore_db=db, aws_account_id=aws_account_id)
    try:
        result = asyncio.run(cost_service.store_monthly_costs(user_id, aws_account_id))
        logger.info(
            "Billing sync completed: user_id=%s total_cost=%.2f",
            user_id,
            result.get("total_cost", 0),
        )
        return {"status": "completed", "data": result}
    except Exception as e:
        logger.error("Billing sync failed: user_id=%s error=%s", user_id, e)
        return {"status": "failed", "error": str(e)}
