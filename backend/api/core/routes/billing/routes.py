"""
Billing & Cost API routes for the cost tracking dashboard.

Provides endpoints for:
- GET /billing/summary - Current month cost summary
- GET /billing/history - Historical cost data
- GET /billing/by-app - Costs grouped by application
- GET /billing/alerts - Budget alerts
- POST /billing/budget - Set monthly budget
"""

import asyncio
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status
from typing import Optional
from pydantic import BaseModel
from core.utils.blocking_io import run_blocking

billing_router = APIRouter()


class BudgetRequest(BaseModel):
    monthly_budget: float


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
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )
    
    try:
        payload = decode_token(token)
        uid = payload.get("sub")
        
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )
        
        return uid
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )


@billing_router.get("/billing/summary")
async def get_billing_summary(request: Request, start_date: Optional[str] = None, end_date: Optional[str] = None):
    """
    Get current month's billing summary.
    
    Returns total cost, service breakdown, daily costs, and projected monthly cost.
    """
    user_id = get_user_from_token(request)
    
    try:
        from core.database.firebase import initialize_store
        from core.services.cost_tracking_service import CostTrackingService
        
        db = initialize_store()
        
        # Get user's AWS account ID
        user_doc = await run_blocking(
            lambda: db.collection("users").document(user_id).get(),
            timeout=7.0,
            operation="Firestore billing user lookup",
        )
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")
        
        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")
        
        if not aws_account_id:
            return {
                "total_cost": 0.0,
                "projected_monthly": 0.0,
                "currency": "USD",
                "service_breakdown": {},
                "daily_costs": [],
                "message": "No AWS tenant configured"
            }
        
        month_key = datetime.utcnow().strftime("%Y-%m")
        if not start_date and not end_date:
            snapshot_doc = await run_blocking(
                lambda: db.collection("costs").document(user_id).collection("monthly").document(month_key).get(),
                timeout=7.0,
                operation="Firestore billing snapshot lookup",
            )
            if snapshot_doc.exists:
                snapshot = snapshot_doc.to_dict()
                return {
                    "total_cost": snapshot.get("total_cost", 0.0),
                    "projected_monthly": snapshot.get("projected_monthly", 0.0),
                    "currency": snapshot.get("currency", "USD"),
                    "service_breakdown": snapshot.get("service_breakdown", {}),
                    "daily_costs": snapshot.get("daily_costs", []),
                    "period": {
                        "start": f"{month_key}-01",
                        "end": datetime.utcnow().strftime("%Y-%m-%d"),
                    },
                    "billing_status": "snapshot",
                    "message": "Showing the latest stored billing snapshot for fast loading.",
                    "updated_at": snapshot.get("updated_at"),
                }

            cost_service = CostTrackingService(firestore_db=db, aws_account_id=aws_account_id)
            summary = await cost_service.get_account_costs(
                aws_account_id=aws_account_id,
                start_date=f"{month_key}-01",
                end_date=datetime.utcnow().strftime("%Y-%m-%d")
            )

            # Fire-and-forget store so the next request is cached
            asyncio.create_task(
                cost_service.store_monthly_costs(user_id, aws_account_id)
            )

            return summary

        cost_service = CostTrackingService(firestore_db=db, aws_account_id=aws_account_id)
        summary = await cost_service.get_account_costs(
            aws_account_id=aws_account_id,
            start_date=start_date,
            end_date=end_date
        )

        return summary
        
    except HTTPException as he:
        if he.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            # Firestore timeout - return fallback zeros instead of crashing the UI
            return {
                "total_cost": 0.0,
                "projected_monthly": 0.0,
                "currency": "USD",
                "service_breakdown": {},
                "daily_costs": [],
                "billing_status": "timeout",
                "message": "Billing backend timed out connecting to the data store. Costs will appear once the connection stabilizes.",
            }
        raise
    except Exception as e:
        print(f"✗ Error getting billing summary: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get billing data"
        )


@billing_router.get("/billing/history")
async def get_billing_history(request: Request, months: int = 6):
    """
    Get historical monthly billing data.
    
    Returns cost data for the last N months.
    """
    user_id = get_user_from_token(request)
    
    try:
        from core.database.firebase import initialize_store
        from core.services.cost_tracking_service import CostTrackingService
        
        db = initialize_store()
        
        # Build month keys and document refs up front
        now = datetime.utcnow()
        month_keys = []
        doc_refs = []
        for offset in range(months):
            month_date = now.replace(day=1)
            month_date = datetime(month_date.year, month_date.month, 1)
            month_cursor = month_date.month - offset
            year = month_date.year
            while month_cursor <= 0:
                month_cursor += 12
                year -= 1
            month_key = f"{year:04d}-{month_cursor:02d}"
            month_keys.append(month_key)
            doc_refs.append(
                db.collection("costs").document(user_id).collection("monthly").document(month_key)
            )

        # Single batch get — one network round trip instead of N sequential calls
        docs = await run_blocking(
            lambda: list(db.get_all(doc_refs)),
            timeout=10.0,
            operation=f"Firestore billing history batch lookup ({months} months)",
        )

        # Map results by document ID
        doc_map = {doc.id: doc for doc in docs}

        history = []
        for month_key in month_keys:
            doc = doc_map.get(month_key)
            if doc and doc.exists:
                history.append(doc.to_dict())
            else:
                history.append({
                    "month": month_key,
                    "total_cost": 0.0,
                    "projected_monthly": 0.0,
                })

        return {"months": history}
        
    except HTTPException as e:
        if e.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            print(f"✗ Billing history degraded due to Firestore timeout: {e.detail}")
            history = []
            now = datetime.utcnow()
            for offset in range(months):
                month_date = now.replace(day=1)
                month_date = datetime(month_date.year, month_date.month, 1)
                month_cursor = month_date.month - offset
                year = month_date.year
                while month_cursor <= 0:
                    month_cursor += 12
                    year -= 1
                month_key = f"{year:04d}-{month_cursor:02d}"
                history.append({
                    "month": month_key,
                    "total_cost": 0.0,
                    "projected_monthly": 0.0,
                    "degraded": True,
                })
            return {"months": history}
        raise
    except Exception as e:
        print(f"✗ Error getting billing history: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get billing history"
        )


@billing_router.get("/billing/by-app")
async def get_billing_by_app(request: Request, start_date: Optional[str] = None, end_date: Optional[str] = None):
    """
    Get costs grouped by application.
    
    Uses cost allocation tags to break down costs per application.
    """
    user_id = get_user_from_token(request)
    
    try:
        from core.database.firebase import initialize_store
        from core.services.cost_tracking_service import CostTrackingService
        
        db = initialize_store()
        
        user_doc = db.collection("users").document(user_id).get()
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")
        
        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")
        
        if not aws_account_id:
            return {"apps": []}
        
        cost_service = CostTrackingService(firestore_db=db, aws_account_id=aws_account_id)
        app_costs = await cost_service.get_costs_by_application(
            aws_account_id=aws_account_id,
            start_date=start_date,
            end_date=end_date
        )
        
        # Enrich with app names
        enriched = []
        for app_cost in app_costs:
            app_doc = db.collection("applications").document(app_cost["app_id"]).get()
            app_name = app_doc.to_dict().get("name", "Unknown") if app_doc.exists else "Unknown"
            enriched.append({
                **app_cost,
                "app_name": app_name,
            })
        
        return {"apps": enriched}
        
    except HTTPException as he:
        if he.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            return {"apps": [], "billing_status": "timeout"}
        raise
    except Exception as e:
        print(f"✗ Error getting billing by app: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get app costs"
        )


@billing_router.get("/billing/alerts")
async def get_billing_alerts(request: Request):
    """
    Get budget alerts and spending warnings.
    """
    user_id = get_user_from_token(request)
    
    try:
        from core.database.firebase import initialize_store
        from core.services.cost_tracking_service import CostTrackingService
        
        db = initialize_store()
        
        user_doc = db.collection("users").document(user_id).get()
        if not user_doc.exists:
            raise HTTPException(status_code=404, detail="User not found")
        
        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")
        
        if not aws_account_id:
            return {"alerts": [], "current_cost": 0.0, "budget": 100.0}
        
        cost_service = CostTrackingService(firestore_db=db, aws_account_id=aws_account_id)
        alerts = await cost_service.check_budget_alerts(
            user_id=user_id,
            aws_account_id=aws_account_id
        )
        
        return alerts
        
    except HTTPException as he:
        if he.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            return {"alerts": [], "current_cost": 0.0, "budget": 100.0, "billing_status": "timeout"}
        raise
    except Exception as e:
        print(f"✗ Error getting billing alerts: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get alerts"
        )


@billing_router.post("/billing/budget")
async def set_monthly_budget(request: Request, budget_request: BudgetRequest):
    """
    Set the user's monthly budget.
    
    Used for budget alerts and approval gate thresholds.
    """
    user_id = get_user_from_token(request)
    
    try:
        from core.database.firebase import initialize_store
        
        db = initialize_store()
        
        db.collection("users").document(user_id).update({
            "monthly_budget": budget_request.monthly_budget
        })
        
        return {
            "success": True,
            "monthly_budget": budget_request.monthly_budget,
            "message": f"Monthly budget set to ${budget_request.monthly_budget:.2f}"
        }
        
    except Exception as e:
        print(f"✗ Error setting budget: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to set budget"
        )
