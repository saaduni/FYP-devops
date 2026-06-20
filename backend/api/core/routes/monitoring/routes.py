"""
Monitoring API routes for dashboard stats and CloudWatch metrics.

Provides endpoints for:
- GET /monitoring/dashboard - Dashboard stats (app count, deployments, costs, success rate)
- GET /monitoring/get-resources - Placeholder for resource listing
- GET /monitoring/environments/{env_id}/metrics - CloudWatch metrics for an environment
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, status
from core.utils.blocking_io import run_blocking

monitoring_router = APIRouter()


def get_user_from_token(request: Request) -> str:
    """Extract user ID from JWT token in cookies or Authorization header."""
    from utils.jwt.index import decode_token

    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.removeprefix("Bearer ").strip()

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    try:
        payload = decode_token(token)
        uid = payload.get("sub")
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token",
            )
        return uid
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )


@monitoring_router.get("/dashboard")
async def get_dashboard_stats(request: Request):
    """
    Get dashboard overview stats from real data.

    Returns:
    - totalApplications: count of user's apps
    - activeDeployments: count of succeeded deployments with URLs
    - monthlyCost: latest stored monthly cost snapshot
    - successRate: deployment success percentage
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from core.deployment_contracts import iter_deployments_for_user

        db = initialize_store()

        app_docs = await run_blocking(
            lambda: list(db.collection("applications").where("createdByUserId", "==", user_id).stream()),
            timeout=3.0,
            operation="Firestore monitoring applications query",
        )
        total_apps = len(app_docs)

        deployment_docs = await run_blocking(
            lambda: list(iter_deployments_for_user(db, user_id)),
            timeout=3.0,
            operation="Firestore monitoring deployments query",
        )

        succeeded = 0
        failed = 0
        active = 0
        for data in deployment_docs:
            status_value = data.get("status", "")
            if status_value in ("succeeded", "completed"):
                succeeded += 1
                if data.get("url"):
                    active += 1
            elif status_value == "failed":
                failed += 1

        completed = succeeded + failed
        success_rate = round((succeeded / completed) * 100) if completed > 0 else 0

        monthly_cost = 0.0
        try:
            month_key = datetime.utcnow().strftime("%Y-%m")
            cost_doc = await run_blocking(
                lambda: db.collection("costs").document(user_id).collection("monthly").document(month_key).get(),
                timeout=2.0,
                operation="Firestore dashboard cost lookup",
            )
            if cost_doc.exists:
                monthly_cost = float(cost_doc.to_dict().get("total_cost", 0.0) or 0.0)
        except Exception as cost_err:
            print(f"Could not fetch cached costs for dashboard: {cost_err}")

        return {
            "totalApplications": total_apps,
            "activeDeployments": active,
            "monthlyCost": monthly_cost,
            "successRate": success_rate,
        }

    except HTTPException as e:
        if e.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            print(f"Monitoring dashboard degraded due to Firestore timeout: {e.detail}")
            return {
                "totalApplications": 0,
                "activeDeployments": 0,
                "monthlyCost": 0.0,
                "successRate": 0,
                "degraded": True,
            }
        raise
    except Exception as e:
        print(f"Error getting dashboard stats: {str(e)}")
        return {
            "totalApplications": 0,
            "activeDeployments": 0,
            "monthlyCost": 0.0,
            "successRate": 0,
            "degraded": True,
        }


@monitoring_router.get("/get-resources")
def get_resources():
    return {"message": "Get resources successful"}


@monitoring_router.get("/environments/{env_id}/metrics")
async def get_environment_metrics(
    env_id: str,
    request: Request,
    timeRange: str = "24h",
):
    """
    Get CloudWatch metrics for an environment/deployment.

    Fetches real-time metrics from the tenant's AWS account using
    CloudWatch for ECS services, ALBs, etc.
    """
    user_id = get_user_from_token(request)

    try:
        from core.database.firebase import initialize_store
        from services.metrics_service import MetricsService

        db = initialize_store()

        dep_doc = db.collection("deployments").document(env_id).get()
        if not dep_doc.exists:
            return {
                "envId": env_id,
                "periodStart": "",
                "periodEnd": "",
                "cpuAvg": 0,
                "cpuP95": 0,
                "memoryAvg": 0,
                "requests": 0,
                "errorRate": 0,
                "costUsd": 0,
                "metricSources": {
                    "requestCount": "none",
                    "errorRate": "none",
                    "responseTime": "none",
                },
                "series": [
                    {"name": "CPU Utilization", "unit": "%", "dataPoints": []},
                    {"name": "Memory Utilization", "unit": "%", "dataPoints": []},
                    {"name": "Request Count", "unit": "requests", "dataPoints": []},
                    {"name": "Error Rate", "unit": "%", "dataPoints": []},
                    {"name": "Response Time", "unit": "ms", "dataPoints": []},
                ],
            }

        dep_data = dep_doc.to_dict()
        if dep_data.get("user_id") != user_id:
            raise HTTPException(status_code=403, detail="Access denied")

        resources = dep_data.get("resources", {})
        app_id = dep_data.get("app_id", "")

        user_doc = db.collection("users").document(user_id).get()
        user_data = user_doc.to_dict() if user_doc.exists else {}
        metrics_service = MetricsService(firestore_db=db)
        return await metrics_service.get_environment_metrics(
            account_id=user_data.get("aws_account_id"),
            app_id=app_id,
            env_id=env_id,
            time_range=timeRange,
            region_name=dep_data.get("region", "us-east-1"),
            resources=resources,
        )

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting metrics: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get metrics",
        )
