from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
import uuid
from core.dependencies import get_current_user
from core.database.firebase import initialize_store
from services.cache_service import CacheService
from services.task_dispatcher import TaskDispatcher

deployment_router = APIRouter()


def get_db():
    """Get Firestore database instance."""
    return initialize_store()


@deployment_router.post("/deploy")
async def deploy(
    request: Dict[str, Any],
    user: Dict = Depends(get_current_user)
):
    """
    Initiate a new deployment from natural language command.

    This endpoint integrates all components for end-to-end deployment:
    1. Natural language command → Intent (LLM Service)
    2. Intent → Deployment Specification (LLM Service)
    3. Specification → Multi-agent orchestration (Orchestration Engine)
    4. Orchestration → AWS provisioning (AWS Integration Layer)
    5. Real-time status updates via WebSocket
    6. Template generation and storage

    Args:
        request: Request body containing:
            - command: Natural language deployment command
            - app_id: Application ID
            - env_id: Environment ID
            - context: Optional conversation context
        user: Authenticated user from dependency

    Returns:
        Dict containing:
        - deployment_id: Unique deployment identifier
        - status: Initial deployment status
        - message: Success message

    Raises:
        HTTPException: If deployment initiation fails
    """
    from services.deployment_integration_service import DeploymentIntegrationService
    from services.llm_service import LLMService
    from services.template_generator import TemplateGenerator
    from services.template_storage_service import TemplateStorageService
    from services.logging_service import LoggingService
    from services.rollback_service import RollbackService
    from services.notification_service import NotificationService
    from services.cost_threshold_service import CostThresholdService

    from core.websocket_manager import websocket_manager

    try:
        # Extract request parameters
        command = request.get("command")
        app_id = request.get("app_id")
        env_id = request.get("env_id")
        context = request.get("context")

        if not command:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing required field: command"
            )

        if not app_id or not env_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Missing required fields: app_id and env_id"
            )

        # Get user's tenant_id
        import asyncio
        db = get_db()
        user_ref = db.collection("users").document(user["uid"])
        user_doc = await asyncio.to_thread(user_ref.get)

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_data = user_doc.to_dict()
        tenant_id = user_data.get("tenant_id") or user.get("tenant_id")

        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User not associated with a tenant"
            )

        # Initialize services
        llm_service = LLMService(cache_service=CacheService())
        template_generator = TemplateGenerator(llm_service=llm_service)
        template_storage_service = TemplateStorageService()
        logging_service = LoggingService()
        rollback_service = RollbackService()
        notification_service = NotificationService()
        cost_threshold_service = CostThresholdService()

        # Initialize integration service with WebSocket manager for real-time updates
        integration_service = DeploymentIntegrationService(
            llm_service=llm_service,
            template_generator=template_generator,
            template_storage_service=template_storage_service,
            logging_service=logging_service,
            rollback_service=rollback_service,
            notification_service=notification_service,
            cost_threshold_service=cost_threshold_service,
            websocket_manager=websocket_manager,
            firestore_db=db
        )

        # Fix #5: hand the orchestration engine the repository code analysis
        # produced by the analysis pipeline (CodeBuild → Firestore). Without
        # this the AI agents always saw ``None`` and silently fell back to
        # rule-based mode, regardless of repo contents.
        code_analysis = None
        try:
            app_ref = db.collection("applications").document(app_id)
            app_doc = await asyncio.to_thread(app_ref.get)
            if app_doc.exists:
                code_analysis = (app_doc.to_dict() or {}).get("codeAnalysis")
        except Exception:
            code_analysis = None

        # Return immediately with deployment ID
        # The actual deployment runs in background
        deployment_id = str(uuid.uuid4())
        dispatcher = TaskDispatcher()
        _did = deployment_id  # capture for closure
        _code_analysis = code_analysis  # capture for closure
        dispatcher.submit_background_job(
            coroutine_factory=lambda: integration_service.execute_end_to_end_deployment(
                command=command,
                user_id=user["uid"],
                tenant_id=tenant_id,
                app_id=app_id,
                env_id=env_id,
                context=context,
                deployment_id=_did,
                code_analysis=_code_analysis,
            )
        )

        return {
            "deployment_id": deployment_id,
            "status": "pending",
            "message": "Deployment initiated successfully. Use WebSocket or polling to track progress."
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to initiate deployment: {str(e)}"
        )


@deployment_router.post("/undeploy")
async def undeploy(user: Dict = Depends(get_current_user)):
    """
    Undeploy an existing deployment.

    TODO: Implement undeployment logic in future tasks.
    """
    return {"message": "Undeploy successful", "user_id": user["uid"]}


@deployment_router.get("/status/{deployment_id}")
async def get_deployment_status(
    deployment_id: str,
    user: Dict = Depends(get_current_user)
):
    """
    Get current deployment status (polling fallback for WebSocket).

    This endpoint provides a polling alternative when WebSocket connections
    are not available or fail. Clients should poll this endpoint every 5 seconds
    as specified in Requirement 5.6.

    Args:
        deployment_id: Deployment ID to query
        user: Authenticated user from dependency

    Returns:
        Dict containing deployment status, progress, and current step

    Raises:
        HTTPException: If deployment not found or access denied
    """
    db = get_db()

    try:
        # Query deployment from Firestore
        deployment_ref = db.collection("deployments").document(deployment_id)
        deployment_doc = deployment_ref.get()

        if not deployment_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Deployment not found"
            )

        deployment_data = deployment_doc.to_dict()

        # Verify user has access to this deployment
        if deployment_data.get("user_id") != user["uid"]:
            # Check if user is in the same tenant
            user_ref = db.collection("users").document(user["uid"])
            user_doc = user_ref.get()

            if not user_doc.exists:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied"
                )

            user_data = user_doc.to_dict()
            if user_data.get("tenant_id") != deployment_data.get("tenant_id"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Access denied"
                )

        # Return deployment status
        return {
            "deployment_id": deployment_id,
            "status": deployment_data.get("status", "unknown"),
            "progress": deployment_data.get("progress", 0),
            "current_step": deployment_data.get("current_step", ""),
            "started_at": deployment_data.get("start_time"),
            "updated_at": deployment_data.get("updated_at"),
            "error_details": deployment_data.get("error_details") if deployment_data.get("status") == "failed" else None
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve deployment status"
        )



@deployment_router.get("/history")
async def get_deployment_history(
    user: Dict = Depends(get_current_user),
    user_id: Optional[str] = Query(None, description="Filter by user ID"),
    app_id: Optional[str] = Query(None, description="Filter by application ID"),
    env_id: Optional[str] = Query(None, description="Filter by environment ID"),
    deployment_status: Optional[str] = Query(None, description="Filter by status (pending, applying, succeeded, failed, rolled_back)"),
    start_date: Optional[str] = Query(None, description="Filter by start date (ISO format)"),
    end_date: Optional[str] = Query(None, description="Filter by end date (ISO format)"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page (fixed at 20 per requirement)")
):
    """
    Get deployment history with filtering and pagination.

    Supports filtering by:
    - user_id: Filter deployments by specific user
    - app_id: Filter deployments by application
    - env_id: Filter deployments by environment
    - status: Filter by deployment status
    - start_date/end_date: Filter by date range

    Implements pagination with 20 items per page as per Requirement 9.5.

    Args:
        user: Authenticated user from dependency
        user_id: Optional user ID filter
        app_id: Optional application ID filter
        env_id: Optional environment ID filter
        status: Optional status filter
        start_date: Optional start date filter (ISO format)
        end_date: Optional end date filter (ISO format)
        page: Page number (1-indexed)
        page_size: Items per page (default 20)

    Returns:
        Dict containing:
        - deployments: List of deployment records
        - total: Total number of matching deployments
        - page: Current page number
        - page_size: Items per page
        - total_pages: Total number of pages

    Raises:
        HTTPException: If query fails or access denied
    """
    db = get_db()

    try:
        # Get user's tenant_id for multi-tenant isolation
        user_ref = db.collection("users").document(user["uid"])
        user_doc = user_ref.get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_data = user_doc.to_dict()
        tenant_id = user_data.get("tenant_id")

        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User not associated with a tenant"
            )

        # Build query with tenant isolation
        query = db.collection("deployments").where("tenant_id", "==", tenant_id)

        # Apply filters
        if user_id:
            query = query.where("user_id", "==", user_id)

        if app_id:
            query = query.where("app_id", "==", app_id)

        if env_id:
            query = query.where("env_id", "==", env_id)

        if deployment_status:
            query = query.where("status", "==", deployment_status)

        # Date range filtering (requires composite index in Firestore)
        if start_date and isinstance(start_date, str):
            try:
                start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                query = query.where("created_at", ">=", start_dt)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid start_date format. Use ISO format (YYYY-MM-DDTHH:MM:SS)"
                )

        if end_date and isinstance(end_date, str):
            try:
                end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                query = query.where("created_at", "<=", end_dt)
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Invalid end_date format. Use ISO format (YYYY-MM-DDTHH:MM:SS)"
                )

        # Order by created_at descending (most recent first)
        query = query.order_by("created_at", direction="DESCENDING")

        # Get total count (for pagination metadata)
        all_docs = query.stream()
        all_deployments = [
            doc.to_dict()
            for doc in all_docs
            if (doc.to_dict() or {}).get("trigger") != "env_vars_update"
        ]
        total = len(all_deployments)

        # Calculate pagination
        # Handle Query objects in tests (convert to actual values)
        if not isinstance(page, int):
            page = 1
        if not isinstance(page_size, int):
            page_size = 20

        page_size = 20  # Fixed at 20 per Requirement 9.5
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1

        # Validate page number
        if page > total_pages and total > 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Page {page} exceeds total pages {total_pages}"
            )

        # Apply pagination
        start_idx = (page - 1) * page_size
        end_idx = start_idx + page_size
        paginated_deployments = all_deployments[start_idx:end_idx]

        # Format response
        deployments = []
        for deployment in paginated_deployments:
            deployments.append({
                "id": deployment.get("id"),
                "tenant_id": deployment.get("tenant_id"),
                "user_id": deployment.get("user_id"),
                "app_id": deployment.get("app_id"),
                "env_id": deployment.get("env_id"),
                "status": deployment.get("status"),
                "progress": deployment.get("progress", 0),
                "current_step": deployment.get("current_step", ""),
                "aws_region": deployment.get("aws_region"),
                "created_at": deployment.get("created_at").isoformat() if deployment.get("created_at") else None,
                "updated_at": deployment.get("updated_at").isoformat() if deployment.get("updated_at") else None,
                "completed_at": deployment.get("completed_at").isoformat() if deployment.get("completed_at") else None,
                "cloudwatch_dashboard_url": deployment.get("cloudwatch_dashboard_url"),
                "error_details": deployment.get("error_details") if deployment.get("status") == "failed" else None
            })

        return {
            "deployments": deployments,
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": total_pages
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve deployment history: {str(e)}"
        )



@deployment_router.get("/metrics")
async def get_deployment_metrics(
    user: Dict = Depends(get_current_user)
):
    """
    Get aggregated deployment metrics for dashboard.

    Calculates and returns:
    - Total deployments count
    - Success rate (percentage)
    - Average deployment time (seconds)
    - Deployments by status breakdown
    - Deployments by day (last 30 days)
    - Total cost this month

    Implements Requirement 9.4 for aggregated metrics display.

    Args:
        user: Authenticated user from dependency

    Returns:
        Dict containing:
        - total_deployments: Total number of deployments
        - success_rate: Percentage of successful deployments
        - average_deployment_time: Average time in seconds
        - deployments_by_status: Count by status
        - deployments_by_day: Daily deployment counts (last 30 days)
        - total_cost_this_month: Total cost in USD

    Raises:
        HTTPException: If query fails or access denied
    """
    db = get_db()

    try:
        # Get user's tenant_id for multi-tenant isolation
        user_ref = db.collection("users").document(user["uid"])
        user_doc = user_ref.get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_data = user_doc.to_dict()
        tenant_id = user_data.get("tenant_id")

        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User not associated with a tenant"
            )

        # Query all deployments for tenant
        query = db.collection("deployments").where("tenant_id", "==", tenant_id)
        docs = query.stream()
        deployments = [doc.to_dict() for doc in docs]

        # Calculate total deployments
        total_deployments = len(deployments)

        # Calculate success rate
        succeeded_count = sum(1 for d in deployments if d.get("status") == "succeeded")
        success_rate = (succeeded_count / total_deployments * 100) if total_deployments > 0 else 0.0

        # Calculate average deployment time
        deployment_times = []
        for d in deployments:
            if d.get("created_at") and d.get("completed_at"):
                created = d["created_at"]
                completed = d["completed_at"]
                if isinstance(created, datetime) and isinstance(completed, datetime):
                    duration = (completed - created).total_seconds()
                    deployment_times.append(duration)

        average_deployment_time = sum(deployment_times) / len(deployment_times) if deployment_times else 0.0

        # Calculate deployments by status
        deployments_by_status = {}
        for d in deployments:
            status_val = d.get("status", "unknown")
            deployments_by_status[status_val] = deployments_by_status.get(status_val, 0) + 1

        # Calculate deployments by day (last 30 days)
        now = datetime.utcnow()
        thirty_days_ago = now - timedelta(days=30)

        deployments_by_day = {}
        for i in range(30):
            day = thirty_days_ago + timedelta(days=i)
            day_str = day.strftime("%Y-%m-%d")
            deployments_by_day[day_str] = 0

        for d in deployments:
            created_at = d.get("created_at")
            if created_at and isinstance(created_at, datetime):
                if created_at >= thirty_days_ago:
                    day_str = created_at.strftime("%Y-%m-%d")
                    if day_str in deployments_by_day:
                        deployments_by_day[day_str] += 1

        # Convert to list format for easier frontend consumption
        deployments_by_day_list = [
            {"date": date, "count": count}
            for date, count in sorted(deployments_by_day.items())
        ]

        # Calculate total cost this month
        now = datetime.utcnow()
        first_day_of_month = datetime(now.year, now.month, 1)

        total_cost_this_month = 0.0
        for d in deployments:
            created_at = d.get("created_at")
            if created_at and isinstance(created_at, datetime):
                if created_at >= first_day_of_month:
                    cost_estimate = d.get("cost_estimate", {})
                    if isinstance(cost_estimate, dict):
                        # Sum all service costs
                        for service_cost in cost_estimate.values():
                            if isinstance(service_cost, (int, float)):
                                total_cost_this_month += service_cost

        return {
            "total_deployments": total_deployments,
            "success_rate": round(success_rate, 2),
            "average_deployment_time": round(average_deployment_time, 2),
            "deployments_by_status": deployments_by_status,
            "deployments_by_day": deployments_by_day_list,
            "total_cost_this_month": round(total_cost_this_month, 2)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve deployment metrics: {str(e)}"
        )



@deployment_router.get("/active")
async def get_active_deployments(
    user: Dict = Depends(get_current_user)
):
    """
    Get all active (in-progress) deployments.

    Returns deployments with status "pending" or "applying" for real-time monitoring.
    Supports real-time updates via WebSocket as per Requirement 9.3.

    Args:
        user: Authenticated user from dependency

    Returns:
        Dict containing:
        - deployments: List of active deployment records with current status
        - count: Number of active deployments

    Raises:
        HTTPException: If query fails or access denied
    """
    db = get_db()

    try:
        # Get user's tenant_id for multi-tenant isolation
        user_ref = db.collection("users").document(user["uid"])
        user_doc = user_ref.get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_data = user_doc.to_dict()
        tenant_id = user_data.get("tenant_id")

        if not tenant_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User not associated with a tenant"
            )

        # Query active deployments (pending or applying status)
        # Use 'in' operator to query multiple statuses in one query
        active_statuses = ["pending", "applying"]
        query = db.collection("deployments")\
            .where("tenant_id", "==", tenant_id)\
            .where("status", "in", active_statuses)\
            .order_by("created_at", direction="DESCENDING")

        docs = query.stream()
        deployments = []
        for doc in docs:
            deployment = doc.to_dict()
            deployments.append({
                "id": deployment.get("id"),
                "tenant_id": deployment.get("tenant_id"),
                "user_id": deployment.get("user_id"),
                "app_id": deployment.get("app_id"),
                "env_id": deployment.get("env_id"),
                "status": deployment.get("status"),
                "progress": deployment.get("progress", 0),
                "current_step": deployment.get("current_step", ""),
                "aws_region": deployment.get("aws_region"),
                "created_at": deployment.get("created_at").isoformat() if deployment.get("created_at") else None,
                "updated_at": deployment.get("updated_at").isoformat() if deployment.get("updated_at") else None,
                "estimated_completion": None  # Could be calculated based on average deployment time
            })

        return {
            "deployments": deployments,
            "count": len(deployments)
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve active deployments: {str(e)}"
        )



@deployment_router.post("/applications/{app_id}/reset-build")
async def reset_build_environment(
    app_id: str,
    clean_artifacts: bool = Query(True, description="Whether to clean up old artifacts from S3"),
    user: Dict = Depends(get_current_user)
):
    """
    Reset/clean the CodeBuild environment for an application.

    This will:
    - Delete the CodeBuild project (forces recreation with fresh config)
    - Optionally clean up old build artifacts from S3
    - Clear CloudWatch log groups
    - Clear build cache

    Useful when:
    - Build is stuck or failing due to cached issues
    - Need to force a completely fresh build
    - Updating build configuration
    - Troubleshooting build problems

    Args:
        app_id: Application ID
        clean_artifacts: Whether to delete old artifacts from S3 (default: True)
        user: Authenticated user from dependency

    Returns:
        Dict containing:
        - status: Operation status
        - message: Success message
        - details: Details about what was cleaned

    Raises:
        HTTPException: If reset fails
    """
    from core.services.codebuild_service import CodeBuildService
    from core.services.aws_account_service import AWSAccountService

    try:
        # Get user's AWS account
        db = get_db()
        user_ref = db.collection("users").document(user["uid"])
        user_doc = user_ref.get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")

        if not aws_account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User doesn't have AWS tenant. Create one first."
            )

        # Get user's AWS session
        account_service = AWSAccountService()
        user_session = account_service.assume_user_account_role(aws_account_id)

        # Initialize CodeBuild service
        codebuild = CodeBuildService(session=user_session)

        # Reset the build environment
        result = await codebuild.reset_build_environment(
            app_id=app_id,
            clean_artifacts=clean_artifacts
        )

        return {
            "status": "success",
            "message": f"Build environment reset for application {app_id}",
            "details": result,
            "next_deployment_will_be_fresh": True
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Failed to reset build environment: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to reset build environment: {str(e)}"
        )


@deployment_router.post("/applications/{app_id}/clear-cache")
async def clear_build_cache(
    app_id: str,
    user: Dict = Depends(get_current_user)
):
    """
    Clear the build cache for an application.

    This forces the next build to run without cached node_modules,
    which can help resolve dependency issues.

    Args:
        app_id: Application ID
        user: Authenticated user from dependency

    Returns:
        Dict containing:
        - status: Operation status
        - message: Success message

    Raises:
        HTTPException: If cache clear fails
    """
    from core.services.codebuild_service import CodeBuildService
    from core.services.aws_account_service import AWSAccountService

    try:
        # Get user's AWS account
        db = get_db()
        user_ref = db.collection("users").document(user["uid"])
        user_doc = user_ref.get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")

        if not aws_account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User doesn't have AWS tenant. Create one first."
            )

        # Get user's AWS session
        account_service = AWSAccountService()
        user_session = account_service.assume_user_account_role(aws_account_id)

        # Initialize CodeBuild service
        codebuild = CodeBuildService(session=user_session)

        # Clear the cache
        result = await codebuild.clear_build_cache(app_id=app_id)

        return {
            "status": result["status"],
            "message": result["message"],
            "next_build_will_be_fresh": result.get("next_build_will_be_fresh", False)
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Failed to clear build cache: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to clear build cache: {str(e)}"
        )
