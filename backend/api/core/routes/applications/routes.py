"""
Application management API routes.
"""

from fastapi import APIRouter, HTTPException, Query, Request, status, UploadFile, File, Form
from typing import Optional, List
from pydantic import BaseModel
from datetime import datetime
import asyncio
import time as time_module
import uuid

from core.deployment_contracts import (
    build_application_summary,
    list_deployments_for_app,
)
from core.utils.blocking_io import run_blocking

applications_router = APIRouter()

# Maximum ZIP file size: 100MB
MAX_ZIP_SIZE = 100 * 1024 * 1024


def _build_component_summary(db, child_app_data: dict) -> dict:
    """
    Compact view of a child component-app suitable for rendering a drill-in
    row on the parent application card / detail page.

    Resolves the latest deployment for the child so we can surface its
    current status + URL without a second fetch from the frontend. Falls
    back to the child's `last_deployment_url` if the deployments query
    fails (e.g. partial provisioning).
    """
    comp_app_id = (
        child_app_data.get("appId")
        or child_app_data.get("app_id")
        or child_app_data.get("id")
    )
    latest_status = None
    latest_url = child_app_data.get("last_deployment_url")
    latest_deployment_id = None
    try:
        deployments = list_deployments_for_app(db, comp_app_id)
        if deployments:
            # Latest first — the contract sorts by createdAt desc.
            latest = deployments[0]
            latest_status = latest.get("status") or latest.get("canonicalStatus")
            latest_url = latest.get("url") or latest_url
            latest_deployment_id = latest.get("deploymentId") or latest.get("id")
    except Exception as err:
        print(f"⚠ _build_component_summary: could not load deployments for {comp_app_id}: {err}")

    return {
        "componentAppId": comp_app_id,
        "componentId": child_app_data.get("component_id"),
        "componentType": child_app_data.get("component_type"),
        "componentPath": child_app_data.get("component_path"),
        "name": child_app_data.get("name"),
        "url": latest_url,
        "status": latest_status,
        "latestDeploymentId": latest_deployment_id,
    }

# In-memory storage (replace with database in production)
applications_db = {}


class ResourceConfig(BaseModel):
    vcpu: int
    memoryGb: int
    minReplicas: int
    maxReplicas: int


class Environment(BaseModel):
    name: str
    region: str
    desiredResources: ResourceConfig


class SourceRepo(BaseModel):
    owner: str
    repo: str
    branch: str


class CreateApplicationRequest(BaseModel):
    appId: Optional[str] = None
    name: str
    description: Optional[str] = None
    sourceType: str  # 'github' or 'zip'
    sourceRepo: Optional[SourceRepo] = None
    techStack: str
    environments: List[Environment]
    deploymentMode: Optional[str] = 'ai'  # 'ai' | 'manual'


@applications_router.post("/applications")
async def create_application(request: Request, app_request: CreateApplicationRequest):
    """
    Create a new application.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    # If not in cookies, check Authorization header
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        from firebase_admin import firestore

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get user from Firestore
        db = initialize_store()
        user_doc = await run_blocking(
            lambda: db.collection("users").document(uid).get(),
            timeout=5.0,
            operation=f"Firestore user lookup in create_application for {uid}",
        )

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        # Generate application ID
        app_id = app_request.appId or str(uuid.uuid4())

        # Build source repo object if GitHub
        source_repo = None
        if app_request.sourceType == 'github' and app_request.sourceRepo:
            source_repo = {
                "owner": app_request.sourceRepo.owner,
                "repo": app_request.sourceRepo.repo,
                "branch": app_request.sourceRepo.branch
            }

        # Build environments
        environments = []
        for env in app_request.environments:
            env_id = str(uuid.uuid4())
            environments.append({
                "envId": env_id,
                "name": env.name,
                "region": env.region,
                "status": "active",
                "desiredResources": {
                    "vcpu": env.desiredResources.vcpu,
                    "memoryGb": env.desiredResources.memoryGb,
                    "minReplicas": env.desiredResources.minReplicas,
                    "maxReplicas": env.desiredResources.maxReplicas
                }
            })

        # Resolve the tenant for this app. We support a per-user tenant model
        # (each user is their own tenant) by falling back to `uid` when the
        # user record does not carry an explicit `tenantId`.
        user_data = user_doc.to_dict() if user_doc.exists else {}
        tenant_id = user_data.get("tenantId") or uid

        # Create application document
        application = {
            "appId": app_id,
            "tenantId": tenant_id,
            "name": app_request.name,
            "description": app_request.description,
            "sourceType": app_request.sourceType,
            "sourceRepo": source_repo,
            "techStack": app_request.techStack,
            "deploymentMode": app_request.deploymentMode or 'ai',
            "createdByUserId": uid,
            "createdAt": firestore.SERVER_TIMESTAMP,
            "updatedAt": firestore.SERVER_TIMESTAMP,
            "environments": environments
        }

        # Store in Firestore
        db.collection("applications").document(app_id).set(application)

        print(f"✓ Application created: {app_id} - {app_request.name} (mode: {app_request.deploymentMode or 'ai'})")

        # Auto-trigger analysis for GitHub repositories using AI (v3.0)
        # Skip AI analysis entirely when user chose manual deployment
        is_manual_mode = (app_request.deploymentMode or 'ai') == 'manual'
        if app_request.sourceType == 'github' and source_repo and not is_manual_mode:
            # Run AI analysis in background so the API returns immediately
            import asyncio
            from core.services.ai_code_analyzer import AICodeAnalyzer
            from core.services.github_service import GitHubService

            owner = source_repo['owner']
            repo_name = source_repo['repo']
            branch = source_repo.get('branch', 'main')
            user_data = user_doc.to_dict()
            github_token = user_data.get('github_access_token')
            _app_id = app_id  # capture for closure

            async def _run_analysis():
                try:
                    db.collection("applications").document(_app_id).update({
                        'analysis_status': 'RUNNING',
                    })
                    print(f"→ Background structure analysis started for {_app_id}...")

                    github_service = GitHubService(github_token)
                    from core.services.structure_analyzer import StructureAnalyzer
                    structure_analyzer = StructureAnalyzer(github_service)

                    structure = await structure_analyzer.analyze_structure(
                        owner=owner,
                        repo=repo_name,
                        branch=branch
                    )

                    # Build minimal codeAnalysis from structure result
                    components = structure.get("standaloneApps", [])
                    deployable_components = [
                        {
                            "id": (app.get('path') or app.get('id', '')).strip().rstrip('/') or app.get('id'),
                            "name": app.get('name'),
                            "path": app.get('path'),
                            "type": app.get('type'),
                            "framework": app.get('framework'),
                            "confidence": app.get('confidence', 'medium'),
                            "files_to_read": app.get('files_to_read', [])
                        }
                        for app in components
                    ]

                    analysis = {
                        "analysisVersion": "3.0",
                        "isDeployable": True,
                        "requiresUserChoice": structure.get("requiresUserChoice", False),
                        "appType": "monorepo" if structure.get("isMonorepo", False) else "single_app",
                        "deployableComponents": deployable_components,
                        "structureOnly": True,
                        "framework": deployable_components[0].get("framework") if deployable_components else None,
                        "aiSummary": structure.get("reasoning", ""),
                    }

                    db.collection("applications").document(_app_id).update({
                        'codeAnalysis': analysis,
                        'codeAnalysisVersion': '3.0',
                        'analysis_status': 'COMPLETED',
                        'analysis_completed_at': firestore.SERVER_TIMESTAMP
                    })

                    print(f"✓ Structure analysis completed for {_app_id}")

                    try:
                        from core.services.repo_classifier import RepoClassifier
                        # Build deterministic classification from structure data
                        classification = RepoClassifier.classify_from_analysis(analysis)
                        db.collection("applications").document(_app_id).update({
                            'repo_mode': classification.repo_mode.value,
                            'components': [c.to_dict() for c in classification.components],
                            'is_fullstack_coupled': classification.is_fullstack_coupled,
                            'classification_reasoning': classification.reasoning,
                        })
                        print(f"✓ Repo classified as {classification.repo_mode.value} with {len(classification.components)} components")
                    except Exception as classify_error:
                        print(f"⚠ Warning: Repo classification failed: {str(classify_error)}")

                except Exception as analysis_error:
                    print(f"⚠ Warning: Structure analysis failed: {str(analysis_error)}")
                    try:
                        db.collection("applications").document(_app_id).update({
                            'analysis_status': 'FAILED',
                            'analysis_error': str(analysis_error),
                        })
                    except Exception:
                        pass

            if not github_token:
                print(f"⚠ Warning: No GitHub token found for user, analysis may fail for private repos")

            task = asyncio.create_task(_run_analysis())
            task.add_done_callback(lambda t: t.exception() and print(f"⚠ Background analysis task failed: {t.exception()}"))

        # Return application with ISO timestamps for response
        response_app = {
            **application,
            "createdAt": datetime.utcnow().isoformat(),
            "updatedAt": datetime.utcnow().isoformat()
        }

        return response_app

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error creating application: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create application: {str(e)}"
        )


@applications_router.get("/applications")
async def list_applications(request: Request):
    """
    List all applications for the authenticated user.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get applications from Firestore
        db = initialize_store()
        apps_ref = db.collection("applications").where("createdByUserId", "==", uid)
        apps = await run_blocking(
            lambda: list(apps_ref.stream()),
            timeout=3.0,
            operation="Firestore applications query",
        )

        # Two-pass so we can attach child-component metadata onto the
        # parent record. Fullstack deployments materialise one "component
        # app" per subdirectory (e.g. `<appId>-client`, `<appId>-server`)
        # for isolated AWS resources. Those are internal bookkeeping and
        # must NOT show up as separate cards on the applications list:
        # the user should see a single card per repo, tagged "fullstack",
        # and drill into the components from the detail page.
        raw_docs: list[dict] = []
        for app_doc in apps:
            data = app_doc.to_dict()
            data.setdefault("appId", app_doc.id)
            raw_docs.append(data)

        # Group children by parent_app_id
        children_by_parent: dict[str, list[dict]] = {}
        for d in raw_docs:
            parent = d.get("parent_app_id") or d.get("parentAppId")
            if parent:
                children_by_parent.setdefault(parent, []).append(d)

        applications = []
        async def _prepare_application(app_data: dict) -> dict:
            # Skip child component apps — they surface via parent.components
            if app_data.get("parent_app_id") or app_data.get("parentAppId"):
                return {}

            # Convert Firestore timestamps to ISO strings
            if hasattr(app_data.get("createdAt"), "isoformat"):
                app_data["createdAt"] = app_data["createdAt"].isoformat()
            if hasattr(app_data.get("updatedAt"), "isoformat"):
                app_data["updatedAt"] = app_data["updatedAt"].isoformat()

            app_id_value = app_data.get("appId") or app_data.get("app_id") or app_data.get("id")

            # Attach component children so the card can render a "Fullstack"
            # badge and the detail page can render drill-in rows without
            # needing a second round-trip.
            children = children_by_parent.get(app_id_value, [])
            if children:
                app_data["components"] = []
                for child in children:
                    try:
                        component = await run_blocking(
                            lambda child_data=child: _build_component_summary(db, child_data),
                            timeout=10.0,
                            operation=f"Firestore component summary lookup for {child.get('appId') or child.get('id') or 'component'}",
                        )
                        app_data["components"].append(component)
                    except HTTPException as component_err:
                        print(f"Warning: {component_err.detail}")
                app_data["isFullstack"] = True

            # Attach canonical deployment summary (B1). This is the frontend's
            # source of truth for the app card — status, production URL,
            # active/failed/resume, monitoring/cost availability. Legacy
            # fields like `environments[]` are preserved for backward compat.
            try:
                deployments = await run_blocking(
                    lambda app_id=app_id_value: list_deployments_for_app(db, app_id),
                    timeout=15.0,
                    operation=f"Firestore deployments lookup for {app_id_value}",
                )
                summary = build_application_summary(app_id_value, deployments)
                app_data["deploymentSummary"] = summary.model_dump(
                    by_alias=True, exclude_none=False
                )
            except Exception as summary_err:
                print(f"⚠ Could not build deployment summary for {app_id_value}: {summary_err}")
                app_data["deploymentSummary"] = None

            return app_data

        prepared = await asyncio.gather(*[_prepare_application(dict(app_data)) for app_data in raw_docs])
        applications = [app for app in prepared if app]

        return applications

    except HTTPException as e:
        if e.status_code == status.HTTP_503_SERVICE_UNAVAILABLE:
            print(f"Warning: applications list degraded due to Firestore timeout: {e.detail}")
            return []
        raise
    except Exception as e:
        print(f"Error listing applications: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list applications"
        )


@applications_router.get("/applications/{app_id}")
async def get_application(app_id: str, request: Request):
    """
    Get a specific application.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get application from Firestore
        db = initialize_store()
        app_doc = await run_blocking(
            lambda: db.collection("applications").document(app_id).get(),
            timeout=10.0,
            operation=f"Firestore application lookup for {app_id}",
        )

        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )

        app_data = app_doc.to_dict()

        # Verify ownership
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )

        # Convert timestamps
        if hasattr(app_data.get("createdAt"), "isoformat"):
            app_data["createdAt"] = app_data["createdAt"].isoformat()
        if hasattr(app_data.get("updatedAt"), "isoformat"):
            app_data["updatedAt"] = app_data["updatedAt"].isoformat()

        # Attach component children (fullstack) so the detail page renders
        # the drill-in rows. Child fetches (GET on a `-client`/`-server`
        # appId) still succeed — they just come back without components.
        try:
            children = await run_blocking(
                lambda: [c.to_dict() for c in db.collection("applications")
                    .where("parent_app_id", "==", app_id).stream()],
                timeout=15.0,
                operation=f"Firestore children lookup (parent_app_id) for {app_id}",
            )
            # Also honour the camelCase parentAppId field just in case.
            if not children:
                children = await run_blocking(
                    lambda: [c.to_dict() for c in db.collection("applications")
                        .where("parentAppId", "==", app_id).stream()],
                    timeout=15.0,
                    operation=f"Firestore children lookup (parentAppId) for {app_id}",
                )
            if children:
                app_data["components"] = [_build_component_summary(db, c) for c in children]
                app_data["isFullstack"] = True
        except Exception as children_err:
            print(f"⚠ Could not load components for {app_id}: {children_err}")

        # Attach canonical deployment summary (B1 — see applications list
        # endpoint for rationale).
        try:
            deployments = await run_blocking(
                lambda: list_deployments_for_app(db, app_id),
                timeout=15.0,
                operation=f"Firestore deployments lookup for {app_id}",
            )
            summary = build_application_summary(app_id, deployments)
            app_data["deploymentSummary"] = summary.model_dump(
                by_alias=True, exclude_none=False
            )
        except Exception as summary_err:
            print(f"⚠ Could not build deployment summary for {app_id}: {summary_err}")
            app_data["deploymentSummary"] = None

        return app_data

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting application: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get application"
        )


@applications_router.delete("/applications/{app_id}")
async def delete_application(app_id: str, request: Request):
    """
    Delete an application.

    Flow:
      1. Fetch app metadata + user aws_account_id from Firestore.
      2. Discover component apps (fullstack).
      3. IMMEDIATELY delete all Firestore documents so the UI reflects the change.
      4. Queue a Celery task with every detail the worker needs for AWS cleanup.
      5. Return 202 — the app is already gone from Firestore.
    """
    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    try:
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store

        payload = decode_token(token)
        uid = payload.get("sub")
        if not uid:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

        db = initialize_store()

        # ── 1. Fetch app metadata (must happen BEFORE deleting Firestore) ──
        app_doc = await run_blocking(
            lambda: db.collection("applications").document(app_id).get(),
            timeout=10.0,
            operation=f"Firestore lookup for delete {app_id}",
        )
        if not app_doc.exists:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

        app_data = app_doc.to_dict()
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        deployment_type = app_data.get("deployment_type")
        resources = app_data.get("resources", {})

        # ── 2. Fetch user AWS account id ─────────────────────────────────
        user_doc = await run_blocking(
            lambda: db.collection("users").document(uid).get(),
            timeout=10.0,
            operation=f"Firestore user lookup for delete {app_id}",
        )
        aws_account_id = user_doc.to_dict().get("aws_account_id") if user_doc.exists else None

        # ── 3. Discover component apps (fullstack) ───────────────────────
        component_docs = await run_blocking(
            lambda: list(db.collection("applications").where("parent_app_id", "==", app_id).stream()),
            timeout=10.0,
            operation=f"Firestore component lookup for delete {app_id}",
        )
        component_apps = []
        for comp_doc in component_docs:
            c = comp_doc.to_dict()
            component_apps.append({
                "app_id": comp_doc.id,
                "deployment_type": c.get("deployment_type"),
                "resources": c.get("resources", {}),
            })

        # ── 4. IMMEDIATELY delete all Firestore documents ────────────────
        def _delete_all_firestore():
            # Delete main app subcollections
            for doc in db.collection("applications").document(app_id).collection("codeAnalysis").stream():
                doc.reference.delete()
            for doc in db.collection("deployments").where("app_id", "==", app_id).stream():
                doc.reference.delete()
            for doc in db.collection("applications").document(app_id).collection("environments").stream():
                doc.reference.delete()
            db.collection("applications").document(app_id).delete()

            # Delete component app docs + subcollections
            for comp in component_apps:
                cid = comp["app_id"]
                for doc in db.collection("applications").document(cid).collection("codeAnalysis").stream():
                    doc.reference.delete()
                for doc in db.collection("deployments").where("app_id", "==", cid).stream():
                    doc.reference.delete()
                for doc in db.collection("applications").document(cid).collection("environments").stream():
                    doc.reference.delete()
                db.collection("applications").document(cid).delete()

        await run_blocking(_delete_all_firestore, timeout=15.0, operation=f"Firestore deletion for {app_id}")
        print(f"✓ Firestore documents deleted for {app_id} + {len(component_apps)} component(s)")

        # ── 5. Queue Celery AWS cleanup task ─────────────────────────────
        try:
            from tasks.deletion_tasks import delete_application_task
            result = delete_application_task.delay(
                app_id=app_id,
                user_id=uid,
                aws_account_id=aws_account_id or "",
                deployment_type=deployment_type,
                resources=resources,
                component_apps=component_apps,
            )
            print(f"✓ Queued AWS cleanup task for {app_id}: task_id={result.id}")
            return {
                "success": True,
                "status": "deleted",
                "message": "Application deleted. AWS cleanup is running in the background.",
                "appId": app_id,
                "taskId": result.id,
            }
        except Exception as queue_error:
            print(f"⚠ Failed to queue Celery task: {queue_error}")
            # Firestore is already deleted — nothing more to do
            return {
                "success": True,
                "status": "deleted",
                "message": "Application deleted. AWS resources may need manual cleanup.",
                "appId": app_id,
            }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error deleting application: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete application: {str(e)}"
        )


@applications_router.post("/applications/{app_id}/analyze")
async def analyze_application_code(app_id: str, request: Request):
    """
    Analyze repository code using AI (v3.0).
    Fast, intelligent analysis powered by LLM.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        from core.services.ai_code_analyzer import AICodeAnalyzer
        from core.services.github_service import GitHubService

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get application from Firestore
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()

        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )

        app_data = app_doc.to_dict()

        # Verify ownership
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )

        # Check if it's a GitHub repository
        if app_data.get("sourceType") != "github":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only GitHub repositories can be analyzed"
            )

        source_repo = app_data.get("sourceRepo")
        if not source_repo:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No source repository configured"
            )

        owner = source_repo['owner']
        repo = source_repo['repo']
        branch = source_repo.get('branch', 'main')

        # Get user's GitHub token
        user_doc = db.collection("users").document(uid).get()
        user_data = user_doc.to_dict() if user_doc.exists else {}
        github_token = user_data.get("githubAccessToken") or user_data.get("github_access_token")

        print(f"🤖 Starting AI analysis for {app_id}")
        print(f"   Repository: {owner}/{repo}")
        print(f"   Branch: {branch}")

        # Run AI-powered analysis
        github_service = GitHubService(github_token)
        ai_analyzer = AICodeAnalyzer(github_service)

        result = await ai_analyzer.analyze_repository(
            owner=owner,
            repo=repo,
            branch=branch
        )

        # Store in Firestore
        db.collection("applications").document(app_id).update({
            'codeAnalysis': result,
            'codeAnalysisVersion': '3.0',
            'analysis_status': 'COMPLETED',
            'analysis_completed_at': datetime.utcnow().isoformat(),
            'analyzedAt': datetime.utcnow().isoformat()
        })

        print(f"✓ AI analysis completed for {app_id}")

        return {
            "success": True,
            "status": "COMPLETED",
            "version": "3.0",
            "analysis": result,
            "message": "AI-powered analysis completed successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ AI analysis failed: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"AI analysis failed: {str(e)}"
        )


@applications_router.get("/applications/{app_id}/analysis")
async def get_application_analysis(app_id: str, request: Request):
    """
    Get stored code analysis for an application.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        # Import here to avoid circular dependency
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get application from Firestore
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()

        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )

        app_data = app_doc.to_dict()

        # Verify ownership
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )

        # Get analysis
        analysis = app_data.get("codeAnalysis")
        analyzed_at = app_data.get("analyzedAt")

        if not analysis:
            return {
                "success": False,
                "message": "No analysis available. Run analysis first.",
                "analysis": None
            }

        # Convert timestamp if exists
        if analyzed_at and hasattr(analyzed_at, "isoformat"):
            analyzed_at = analyzed_at.isoformat()

        return {
            "success": True,
            "analysis": analysis,
            "analyzedAt": analyzed_at
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting analysis: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get analysis"
        )



@applications_router.get("/applications/{app_id}/analysis/status")
async def get_analysis_status(app_id: str, request: Request):
    """
    Get current analysis status for an application.
    Used by frontend to poll CodeBuild progress.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get application from Firestore
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()

        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )

        app_data = app_doc.to_dict()

        # Verify ownership
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )

        # For ZIP uploads, analysis is done during upload - but verify it actually completed
        if app_data.get("sourceType") == "zip":
            # Only return COMPLETED if codeAnalysis was actually stored
            if app_data.get("codeAnalysis"):
                analysis_status = app_data.get("analysis_status", "COMPLETED")
            else:
                analysis_status = app_data.get("analysis_status", "PENDING_UPLOAD")
            print(f"→ ZIP upload analysis status for {app_id}: {analysis_status}")
            return {
                "success": True,
                "status": analysis_status,
                "build_id": None,
                "started_at": app_data.get("createdAt"),
                "completed_at": app_data.get("analysis_completed_at"),
                "error": None if app_data.get("codeAnalysis") else "ZIP file was not uploaded. Please re-create the application using the ZIP upload flow.",
                "version": app_data.get("codeAnalysisVersion", "3.0")
            }

        # For GitHub repos, check if analysis is already complete in Firestore
        if app_data.get("analysis_status") == "COMPLETED" and app_data.get("codeAnalysis"):
            return {
                "success": True,
                "status": "COMPLETED",
                "build_id": app_data.get("analysis_build_id"),
                "started_at": app_data.get("analysis_started_at"),
                "completed_at": app_data.get("analysis_completed_at"),
                "error": None,
                "version": app_data.get("codeAnalysisVersion", "3.0")
            }

        # Cheap status lookup from Firestore only.
        # Do not instantiate RepoAnalysisService here because that eagerly
        # re-validates analysis infrastructure on every poll request.
        status_info = {
            "status": app_data.get("analysis_status", "UNKNOWN"),
            "build_id": app_data.get("analysis_build_id"),
            "started_at": app_data.get("analysis_started_at"),
            "completed_at": app_data.get("analysis_completed_at"),
            "error": app_data.get("analysis_error"),
            "version": app_data.get("codeAnalysisVersion", "1.0"),
        }

        return {
            "success": True,
            "status": status_info['status'],
            "build_id": status_info.get('build_id'),
            "started_at": status_info.get('started_at'),
            "completed_at": status_info.get('completed_at'),
            "error": status_info.get('error'),
            "version": status_info.get('version', '1.0')
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error getting analysis status: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get analysis status: {str(e)}"
        )



@applications_router.get("/applications/{app_id}/environments")
async def get_application_environments(app_id: str, request: Request):
    """
    Get real deployment environments and their architecture.
    Returns actual AWS resources, not mock data.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    from utils.jwt.index import decode_token
    from core.database.firebase import initialize_store

    payload = decode_token(token)  # Let HTTPException bubble up
    uid = payload.get("sub")

    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
        )

    db = initialize_store()

    # Get application
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found"
        )

    app_data = app_doc.to_dict()

    # Verify ownership
    if app_data.get("createdByUserId") != uid and app_data.get("user_id") != uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized"
        )

    # Get deployment type and resources
    deployment_type = app_data.get("deployment_type")
    resources = app_data.get("resources", {})

    # Debug logging
    print(f"🔍 Building environments for app {app_id}:")
    print(f"   - deployment_type: {deployment_type}")
    print(f"   - status: {app_data.get('status')}")
    print(f"   - url: {app_data.get('url')}")
    print(f"   - resources keys: {list(resources.keys())}")

    # Build environment data based on actual deployment
    environments = []

    # Map application status to environment status
    app_status = app_data.get("status", "")
    if app_status in ("deployed", "succeeded", "completed"):
        env_status = "active"
    elif app_status == "failed":
        env_status = "failed"
    elif app_status in ("pending_approval", "partial"):
        env_status = "failed"
    elif app_status in ("deploying", "building", "applying", "in_progress", "pending", "starting"):
        env_status = "deploying"
    else:
        env_status = "inactive"

    if deployment_type in ["ecs_app", "ecs_with_db"]:
            # ECS deployment
            environments.append({
                "name": "production",
                "status": env_status,
                "deployment_type": deployment_type,
                "architecture": {
                    "compute": {
                        "type": "ECS Fargate",
                        "cluster": resources.get("ecs_cluster_name"),
                        "service": resources.get("ecs_service_name"),
                        "task_definition": resources.get("task_definition_arn"),
                    },
                    "networking": {
                        "load_balancer": resources.get("load_balancer_arn"),
                        "target_group": resources.get("target_group_arn"),
                        "url": app_data.get("url"),
                    },
                    "container": {
                        "image": resources.get("ecr_repository_uri"),
                        "cpu": "256",
                        "memory": "512",
                    },
                    "logging": {
                        "log_group": resources.get("log_group_name"),
                    },
                },
                "resources": resources,
            })

            if deployment_type == "ecs_with_db":
                environments[0]["architecture"]["database"] = {
                    "type": "RDS PostgreSQL",
                    "endpoint": resources.get("db_endpoint"),
                    "name": resources.get("db_name"),
                }

    elif deployment_type == "static_site":
            # Static site deployment
            environments.append({
                "name": "production",
                "status": env_status,
                "deployment_type": deployment_type,
                "architecture": {
                    "storage": {
                        "type": "S3",
                        "bucket": resources.get("s3_bucket_name"),
                    },
                    "cdn": {
                        "type": "CloudFront",
                        "distribution_id": resources.get("cloudfront_distribution_id"),
                        "domain": resources.get("cloudfront_domain"),
                        "url": app_data.get("url"),
                    },
                },
                "resources": resources,
            })

    elif deployment_type == "lambda":
            # Lambda deployment
            environments.append({
                "name": "production",
                "status": env_status,
                "deployment_type": deployment_type,
                "architecture": {
                    "compute": {
                        "type": "AWS Lambda",
                        "function_name": resources.get("lambda_function_name"),
                        "function_arn": resources.get("lambda_function_arn"),
                    },
                    "api": {
                        "type": "API Gateway",
                        "api_id": resources.get("api_gateway_id"),
                        "url": app_data.get("url"),
                    },
                },
                "resources": resources,
            })

    return {
        "app_id": app_id,
        "environments": environments,
    }


@applications_router.get("/applications/{app_id}/logs")
async def get_application_live_logs(
    app_id: str,
    limit: int = 100,
    next_token: Optional[str] = None,
    start_time: Optional[int] = None,
):
    """
    Get live CloudWatch logs from a deployed application.

    Fetches logs from the application's ECS container CloudWatch log group.
    Supports pagination via next_token and time filtering via start_time.

    Args:
        app_id: Application ID
        limit: Max number of log events to return (default 100, max 500)
        next_token: Forward token from previous response for pagination
        start_time: Start time as epoch ms (default: last 30 minutes)

    Returns:
        JSON with logs, nextToken, and metadata
    """
    from core.database.firebase import initialize_store

    print(f"👉 Fetching live logs for app_id={app_id}, limit={limit}, start_time={start_time}")

    try:
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()

        if not app_doc.exists:
            print(f"  ✗ App not found: {app_id}")
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )

        app_data = app_doc.to_dict()

        # Get the deployments to find AWS resources
        from google.cloud import firestore
        deployments_ref = db.collection("deployments").where(filter=firestore.FieldFilter("app_id", "==", app_id))

        # Sort manually since Firestore composite index may be missing
        app_deployments = []
        for dep_doc in deployments_ref.stream():
            app_deployments.append(dep_doc.to_dict())

        app_deployments.sort(key=lambda d: d.get("created_at") or "", reverse=True)

        latest_deployment = None
        for dep in app_deployments:
            if dep.get("resources"):
                latest_deployment = dep
                break

        if not latest_deployment:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": None,
                "message": "No deployment found with resources. Deploy your application first."
            }

        aws_account_id = latest_deployment.get("aws_account_id", "")
        region = latest_deployment.get("region", "us-east-1")

        if not aws_account_id:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": None,
                "message": "No AWS account ID found in deployment record."
            }

        # Find the log group from resources
        resources = latest_deployment.get("resources", [])
        log_group = None

        if isinstance(resources, list):
            for r in resources:
                if r.get("type") == "log_group":
                    log_group = r.get("name")
                    break

            # Fallback: try standard naming convention
            if not log_group:
                log_group = f"/ecs/opsynth-{app_id}"

        if not log_group:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": None,
                "message": "Could not determine CloudWatch log group."
            }

        # Assume role into user's AWS account
        from core.services.aws_account_service import AWSAccountService

        try:
            account_service = AWSAccountService()
            user_session = account_service.assume_user_account_role(aws_account_id)
            cw_client = user_session.client("logs", region_name=region)
        except Exception as role_err:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": log_group,
                "message": f"Could not access AWS account: {str(role_err)[:200]}"
            }

        # Clamp limit
        limit = min(max(limit, 1), 500)

        # Default start_time: 30 minutes ago
        import time as time_module
        if not start_time:
            start_time = int((time_module.time() - 1800) * 1000)  # 30 min ago

        try:
            # Get log streams (most recent first)
            streams_resp = cw_client.describe_log_streams(
                logGroupName=log_group,
                orderBy="LastEventTime",
                descending=True,
                limit=5,
            )

            log_streams = streams_resp.get("logStreams", [])

            if not log_streams:
                return {
                    "logs": [],
                    "nextToken": None,
                    "logGroup": log_group,
                    "streamCount": 0,
                    "message": "No log streams found. The container may not have started yet."
                }

            # Fetch events from each stream and merge by timestamp
            all_events = []
            response_next_token = None

            for stream in log_streams[:3]:  # Read up to 3 streams
                stream_name = stream.get("logStreamName", "")

                params = {
                    "logGroupName": log_group,
                    "logStreamName": stream_name,
                    "limit": limit,
                    "startFromHead": False,
                }

                if start_time:
                    params["startTime"] = start_time

                if next_token and stream == log_streams[0]:
                    params["nextForwardToken"] = next_token

                try:
                    events_resp = cw_client.get_log_events(**params)

                    for event in events_resp.get("events", []):
                        ts_ms = event.get("timestamp", 0)
                        from datetime import timezone
                        ts_dt = datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)
                        message = event.get("message", "").strip()

                        # Detect log level from message
                        level = "info"
                        msg_lower = message.lower()
                        if any(kw in msg_lower for kw in ["error", "err ", "exception", "traceback", "fatal"]):
                            level = "error"
                        elif any(kw in msg_lower for kw in ["warn", "warning"]):
                            level = "warn"
                        elif any(kw in msg_lower for kw in ["debug"]):
                            level = "debug"

                        all_events.append({
                            "timestamp": ts_dt.isoformat(),
                            "timestampMs": ts_ms,
                            "level": level,
                            "message": message,
                            "stream": stream_name.split("/")[-1][:12] if "/" in stream_name else stream_name[:20],
                        })

                    # Get the next token from the first (primary) stream
                    if stream == log_streams[0]:
                        response_next_token = events_resp.get("nextForwardToken")

                except Exception as stream_err:
                    print(f"  ⚠ Error reading stream {stream_name[:50]}: {stream_err}")
                    continue

            # Sort by timestamp
            all_events.sort(key=lambda e: e["timestampMs"])

            # Trim to limit
            if len(all_events) > limit:
                all_events = all_events[-limit:]

            return {
                "logs": all_events,
                "nextToken": response_next_token,
                "logGroup": log_group,
                "streamCount": len(log_streams),
                "totalEvents": len(all_events),
            }

        except cw_client.exceptions.ResourceNotFoundException:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": log_group,
                "message": f"Log group '{log_group}' not found. Container may not have started yet."
            }
        except Exception as cw_err:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": log_group,
                "message": f"Error fetching logs: {str(cw_err)[:200]}"
            }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Error fetching application logs: {e}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch logs: {str(e)}"
        )


@applications_router.get("/applications/{app_id}/logs-v2")
async def get_application_live_logs_v2(
    app_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    next_token: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
):
    """
    Get filtered application logs using incremental CloudWatch pagination.

    This avoids repeatedly scanning multiple streams on every refresh and lets
    the UI request only new events within a bounded time window.
    """
    from core.database.firebase import initialize_store
    from core.services.aws_account_service import AWSAccountService
    from google.cloud import firestore

    try:
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found",
            )

        deployments_ref = db.collection("deployments").where(
            filter=firestore.FieldFilter("app_id", "==", app_id)
        )

        app_deployments = [dep_doc.to_dict() for dep_doc in deployments_ref.stream()]
        app_deployments.sort(key=lambda d: d.get("created_at") or "", reverse=True)
        latest_deployment = next((dep for dep in app_deployments if dep.get("resources")), None)

        if not latest_deployment:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": None,
                "message": "No deployment found with resources. Deploy your application first.",
            }

        aws_account_id = latest_deployment.get("aws_account_id", "")
        region = latest_deployment.get("region", "us-east-1")
        if not aws_account_id:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": None,
                "message": "No AWS account ID found in deployment record.",
            }

        resources = latest_deployment.get("resources", [])
        log_group = None
        if isinstance(resources, dict):
            log_group = resources.get("log_group_name") or resources.get("log_group")
        elif isinstance(resources, list):
            for resource in resources:
                if resource.get("type") == "log_group":
                    log_group = resource.get("name")
                    break

        log_group = log_group or f"/ecs/opsynth-{app_id}"

        try:
            account_service = AWSAccountService()
            user_session = account_service.assume_user_account_role(aws_account_id)
            logs_client = user_session.client("logs", region_name=region)
        except Exception as role_err:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": log_group,
                "message": f"Could not access AWS account: {str(role_err)[:200]}",
            }

        if end_time is None:
            end_time = int(time_module.time() * 1000)
        if start_time is None:
            start_time = end_time - (15 * 60 * 1000)
        if start_time > end_time:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="start_time must be less than or equal to end_time",
            )

        try:
            streams_resp = logs_client.describe_log_streams(
                logGroupName=log_group,
                orderBy="LastEventTime",
                descending=True,
                limit=10,
            )
            log_streams = streams_resp.get("logStreams", [])

            filter_params = {
                "logGroupName": log_group,
                "startTime": start_time,
                "endTime": end_time,
                "limit": limit,
            }
            if next_token:
                filter_params["nextToken"] = next_token

            events_resp = logs_client.filter_log_events(**filter_params)
            logs = []

            for event in events_resp.get("events", []):
                ts_ms = event.get("timestamp", 0)
                message = event.get("message", "").strip()
                stream_name = event.get("logStreamName", "")
                msg_lower = message.lower()
                level = "info"
                if any(keyword in msg_lower for keyword in ["error", "err ", "exception", "traceback", "fatal"]):
                    level = "error"
                elif any(keyword in msg_lower for keyword in ["warn", "warning"]):
                    level = "warn"
                elif "debug" in msg_lower:
                    level = "debug"

                logs.append({
                    "timestamp": datetime.utcfromtimestamp(ts_ms / 1000).isoformat() + "Z",
                    "timestampMs": ts_ms,
                    "level": level,
                    "message": message,
                    "stream": stream_name.split("/")[-1][:20] if "/" in stream_name else stream_name[:20],
                })

            return {
                "logs": logs,
                "nextToken": events_resp.get("nextToken"),
                "logGroup": log_group,
                "streamCount": len(log_streams),
                "totalEvents": len(logs),
                "windowStart": start_time,
                "windowEnd": end_time,
            }
        except logs_client.exceptions.ResourceNotFoundException:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": log_group,
                "message": f"Log group '{log_group}' not found. Container may not have started yet.",
            }
        except Exception as cw_err:
            return {
                "logs": [],
                "nextToken": None,
                "logGroup": log_group,
                "message": f"Error fetching logs: {str(cw_err)[:200]}",
            }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch logs: {str(exc)}",
        )


@applications_router.post("/applications/upload-zip")
async def create_application_with_zip(
    request: Request,
    zipFile: UploadFile = File(...),
    appId: Optional[str] = Form(None),
    name: str = Form(...),
    description: str = Form(None),
    techStack: str = Form(...),
    environments: str = Form(...),
):
    """
    Create a new application from a ZIP file upload.

    This endpoint:
    1. Receives the ZIP file and metadata
    2. Stores the ZIP in the user's S3 bucket
    3. Extracts and analyzes the code using AI
    4. Creates the application record with analysis results

    The ZIP file is stored in S3 and used as the source for CodeBuild
    instead of a GitHub repository.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        from firebase_admin import firestore
        from core.services.aws_account_service import AWSAccountService
        from core.services.zip_upload_service import ZipUploadService
        from core.services.ai_code_analyzer import AICodeAnalyzer
        import json as json_module

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get user from Firestore
        db = initialize_store()
        user_doc = db.collection("users").document(uid).get()

        if not user_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )

        user_data = user_doc.to_dict()

        # Validate ZIP file
        if not zipFile.filename or not zipFile.filename.endswith('.zip'):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be a ZIP archive"
            )

        # Read file content
        file_content = await zipFile.read()

        if len(file_content) > MAX_ZIP_SIZE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"ZIP file too large. Maximum size is {MAX_ZIP_SIZE // (1024*1024)}MB"
            )

        if len(file_content) < 100:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="ZIP file is too small or empty"
            )

        print(f"📦 Received ZIP upload: {zipFile.filename} ({len(file_content) / 1024:.1f} KB)")

        # Generate application ID
        app_id = appId or str(uuid.uuid4())

        # Get user's AWS session
        aws_account_id = user_data.get("aws_account_id")
        if not aws_account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No AWS account linked. Please connect your AWS account first."
            )

        account_service = AWSAccountService()
        user_session = account_service.assume_user_account_role(aws_account_id)

        # Upload ZIP to S3
        zip_service = ZipUploadService(user_session)
        upload_result = await zip_service.upload_zip(
            file_content=file_content,
            app_id=app_id,
            original_filename=zipFile.filename,
        )

        print(f"✓ ZIP uploaded to S3: {upload_result['bucket']}/{upload_result['key']}")

        # Analyze the ZIP contents
        print(f"→ Analyzing ZIP contents...")
        analysis = await zip_service.analyze_zip(
            bucket=upload_result['bucket'],
            key=upload_result['key'],
            app_id=app_id,
        )

        print(f"✓ Analysis complete: {analysis.get('detectedTechStack', 'Unknown')}")

        # Parse environments
        try:
            environments_list = json_module.loads(environments)
        except json_module.JSONDecodeError:
            environments_list = []

        # Build environments
        env_records = []
        for env in environments_list:
            env_id = str(uuid.uuid4())
            env_records.append({
                "envId": env_id,
                "name": env.get("name", "Production"),
                "region": env.get("region", "us-east-1"),
                "status": "active",
                "desiredResources": env.get("desiredResources", {
                    "vcpu": 2,
                    "memoryGb": 4,
                    "minReplicas": 1,
                    "maxReplicas": 2
                })
            })

        # Create application document. Use the user's tenantId (or fall back
        # to `uid` for the per-user tenant model) instead of the legacy
        # hardcoded "default" sentinel.
        application = {
            "appId": app_id,
            "tenantId": user_data.get("tenantId") or uid,
            "name": name,
            "description": description,
            "sourceType": "zip",
            "sourceZip": {
                "bucket": upload_result['bucket'],
                "key": upload_result['key'],
                "originalFilename": zipFile.filename,
                "uploadedAt": upload_result['uploaded_at'],
                "sizeBytes": upload_result['size_bytes'],
            },
            "techStack": techStack,
            "createdByUserId": uid,
            "createdAt": firestore.SERVER_TIMESTAMP,
            "updatedAt": firestore.SERVER_TIMESTAMP,
            "environments": env_records,
            "codeAnalysis": analysis,
            "codeAnalysisVersion": "3.0",
            "analysis_status": "COMPLETED",
            "analysis_completed_at": firestore.SERVER_TIMESTAMP,
        }

        # Store in Firestore
        db.collection("applications").document(app_id).set(application)

        print(f"✓ Application created: {app_id} - {name} (ZIP upload)")

        # Return application with ISO timestamps for response
        response_app = {
            **application,
            "createdAt": datetime.utcnow().isoformat(),
            "updatedAt": datetime.utcnow().isoformat(),
            "analysis_completed_at": datetime.utcnow().isoformat(),
        }

        return response_app

    except HTTPException:
        raise
    except ValueError as ve:
        # Validation errors from ZIP service
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(ve)
        )
    except Exception as e:
        print(f"✗ Error creating application from ZIP: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create application: {str(e)}"
        )


@applications_router.post("/applications/{app_id}/analyze-zip")
async def analyze_zip_application(app_id: str, request: Request):
    """
    Re-analyze a ZIP-uploaded application.
    Downloads the ZIP from S3 and runs AI analysis.
    """
    # Get token from cookie or Authorization header
    token = request.cookies.get("auth_token") or request.cookies.get("token")

    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated"
        )

    try:
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        from core.services.aws_account_service import AWSAccountService
        from core.services.zip_upload_service import ZipUploadService

        # Decode JWT to get user ID
        payload = decode_token(token)
        uid = payload.get("sub")

        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token"
            )

        # Get application from Firestore
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()

        if not app_doc.exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Application not found"
            )

        app_data = app_doc.to_dict()

        # Verify ownership
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied"
            )

        # Check if it's a ZIP upload
        if app_data.get("sourceType") != "zip":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This endpoint is only for ZIP-uploaded applications"
            )

        source_zip = app_data.get("sourceZip")
        if not source_zip:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No ZIP source found for this application"
            )

        # Get user's AWS session
        user_doc = db.collection("users").document(uid).get()
        user_data = user_doc.to_dict() if user_doc.exists else {}
        aws_account_id = user_data.get("aws_account_id")

        if not aws_account_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No AWS account linked"
            )

        account_service = AWSAccountService()
        user_session = account_service.assume_user_account_role(aws_account_id)

        # Analyze the ZIP
        zip_service = ZipUploadService(user_session)
        analysis = await zip_service.analyze_zip(
            bucket=source_zip['bucket'],
            key=source_zip['key'],
            app_id=app_id,
        )

        # Update Firestore
        db.collection("applications").document(app_id).update({
            'codeAnalysis': analysis,
            'codeAnalysisVersion': '3.0',
            'analysis_status': 'COMPLETED',
            'analysis_completed_at': datetime.utcnow().isoformat(),
        })

        print(f"✓ ZIP analysis completed for {app_id}")

        return {
            "success": True,
            "status": "COMPLETED",
            "version": "3.0",
            "analysis": analysis,
            "message": "ZIP analysis completed successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ ZIP analysis failed: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"ZIP analysis failed: {str(e)}"
        )


@applications_router.post("/applications/{app_id}/classify")
async def classify_application(app_id: str, request: Request):
    """
    Classify repository structure and detect components.

    Uses the deterministic RepoClassifier to determine repo_mode
    (single_app, fullstack_coupled, monorepo_multi_app, ambiguous)
    and detect deployable components.
    """
    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    try:
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        from core.services.repo_classifier import RepoClassifier

        payload = decode_token(token)
        uid = payload.get("sub")
        if not uid:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

        app_data = app_doc.to_dict()
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        # Need code analysis to classify
        analysis = app_data.get("codeAnalysis")
        if not analysis:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No code analysis available. Run analysis first."
            )

        # Run classifier
        classification = RepoClassifier.classify_from_analysis(analysis)

        # Store results in Firestore
        db.collection("applications").document(app_id).update({
            'repo_mode': classification.repo_mode.value,
            'components': [c.to_dict() for c in classification.components],
            'is_fullstack_coupled': classification.is_fullstack_coupled,
            'classification_reasoning': classification.reasoning,
        })

        print(f"✓ Repo classified as {classification.repo_mode.value} with {len(classification.components)} components")

        return {
            "success": True,
            "repo_mode": classification.repo_mode.value,
            "components": [c.to_dict() for c in classification.components],
            "is_fullstack_coupled": classification.is_fullstack_coupled,
            "reasoning": classification.reasoning,
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Classification failed: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to classify application: {str(e)}"
        )


@applications_router.get("/applications/{app_id}/deployment-options")
async def get_deployment_options(app_id: str, request: Request):
    """
    Get deployment options for an application based on repo mode and user technical level.

    Returns the policy decision (auto_fullstack, choose_mode, select_component, etc.)
    along with available deployment options and a friendly message for the UI.
    """
    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    try:
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store
        from core.services.repo_classifier import RepoClassifier, RepoMode, ClassificationResult, DetectedComponent, ComponentType
        from core.services.deployment_policy_service import DeploymentPolicyService

        payload = decode_token(token)
        uid = payload.get("sub")
        if not uid:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

        db = initialize_store()

        # Get application
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

        app_data = app_doc.to_dict()
        if app_data.get("createdByUserId") != uid:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

        # Get user's technical level
        user_doc = db.collection("users").document(uid).get()
        technical_level = "non_technical"
        if user_doc.exists:
            technical_level = user_doc.to_dict().get("technical_level", "non_technical")

        # Get stored classification or run it now
        repo_mode_str = app_data.get("repo_mode")
        components_data = app_data.get("components", [])

        if repo_mode_str and components_data:
            # Reconstruct ClassificationResult from stored data
            try:
                repo_mode = RepoMode(repo_mode_str)
            except ValueError:
                repo_mode = RepoMode.AMBIGUOUS

            components = []
            for c in components_data:
                comp_type_str = c.get("type", "unknown")
                try:
                    comp_type = ComponentType(comp_type_str)
                except ValueError:
                    comp_type = ComponentType.UNKNOWN
                components.append(DetectedComponent(
                    component_id=c.get("id", c.get("path", "unknown")),
                    path=c.get("path", ""),
                    component_type=comp_type,
                    framework=c.get("framework", ""),
                    confidence=c.get("confidence", "medium"),
                    has_api=c.get("hasApi", False),
                    has_database=c.get("hasDatabase", False),
                    build_command=c.get("buildCommand"),
                    start_command=c.get("startCommand"),
                    port=c.get("port"),
                ))

            classification = ClassificationResult(
                repo_mode=repo_mode,
                components=components,
                reasoning=app_data.get("classification_reasoning", ""),
                is_fullstack_coupled=app_data.get("is_fullstack_coupled", False),
            )
        else:
            # No stored classification — try to run it from analysis
            analysis = app_data.get("codeAnalysis")
            if analysis:
                classification = RepoClassifier.classify_from_analysis(analysis)
                # Store for future use
                db.collection("applications").document(app_id).update({
                    'repo_mode': classification.repo_mode.value,
                    'components': [c.to_dict() for c in classification.components],
                    'is_fullstack_coupled': classification.is_fullstack_coupled,
                    'classification_reasoning': classification.reasoning,
                })
            else:
                # No analysis at all — default to single_app
                classification = ClassificationResult(
                    repo_mode=RepoMode.SINGLE_APP,
                    components=[DetectedComponent(
                        component_id="root",
                        path=".",
                        component_type=ComponentType.FULLSTACK,
                        framework=app_data.get("techStack", "unknown"),
                        confidence="low",
                    )],
                    reasoning="No analysis available, defaulting to single app.",
                )

        # Resolve policy
        project_override = app_data.get("deployment_policy", {}).get("preferred_mode") if isinstance(app_data.get("deployment_policy"), dict) else None
        policy = DeploymentPolicyService.resolve(classification, technical_level, project_override)

        return policy.to_dict()

    except HTTPException:
        raise
    except Exception as e:
        print(f"✗ Failed to get deployment options: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get deployment options: {str(e)}"
        )


@applications_router.get("/applications/{app_id}/deletion-status")
async def get_deletion_status(app_id: str, request: Request):
    """Poll the status of an async application deletion task."""
    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    try:
        from utils.jwt.index import decode_token
        from core.database.firebase import initialize_store

        payload = decode_token(token)
        uid = payload.get("sub")
        if not uid:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

        db = initialize_store()
        status_doc = db.collection("applicationCleanups").document(app_id).get()

        if status_doc.exists:
            data = status_doc.to_dict()
            return {
                "appId": app_id,
                "status": data.get("status", "unknown"),
                "startedAt": data.get("started_at"),
                "completedAt": data.get("completed_at"),
                "resourcesDeleted": data.get("resources_deleted", []),
                "resourcesFailed": data.get("resources_failed", []),
                "error": data.get("error"),
            }

        # If no cleanup doc exists, check if the app itself is gone
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            return {"appId": app_id, "status": "completed", "message": "Application deleted"}

        return {"appId": app_id, "status": "unknown", "message": "No deletion in progress"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to get deletion status: {str(e)}"
        )


@applications_router.get("/applications/{app_id}/repo-tree")
async def get_application_repo_tree(request: Request, app_id: str):
    """
    Fetch the GitHub repository tree for an application.
    Used by the manual deployment form to show a directory tree selector.
    """
    from utils.jwt.index import decode_token
    from core.database.firebase import initialize_store
    from core.services.github_service import GitHubService

    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    payload = decode_token(token)
    uid = payload.get("sub")
    if not uid:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    db = initialize_store()
    user_doc = db.collection("users").document(uid).get()
    if not user_doc.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user_data = user_doc.to_dict()

    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")
    app_data = app_doc.to_dict()

    source_repo = app_data.get("sourceRepo", {}) or {}
    owner = source_repo.get("owner", "")
    repo = source_repo.get("repo", "")
    branch = source_repo.get("branch", "main")
    repo_url = source_repo.get("url", "")

    if not owner or not repo:
        if repo_url and "/" in repo_url:
            parts = repo_url.rstrip("/").split("/")
            owner = parts[-2] if len(parts) >= 2 else ""
            repo = parts[-1].replace(".git", "") if len(parts) >= 1 else ""

    github_token = user_data.get("github_access_token")
    if not github_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="GitHub not connected"
        )

    try:
        github_service = GitHubService(github_token)
        tree_entries = await github_service.fetch_repository_tree(owner, repo, branch)

        # Build a clean tree response: only directories, with depth info
        dirs = []
        for entry in tree_entries:
            path = entry.get("path", "")
            typ = entry.get("type", "")
            if not path or typ != "tree":
                continue
            # Only include directories up to depth 3 to keep payload small
            depth = path.count("/")
            if depth <= 3:
                dirs.append({
                    "path": path,
                    "depth": depth,
                })

        return {
            "repo": f"{owner}/{repo}",
            "branch": branch,
            "directories": dirs,
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch repository tree: {str(e)}"
        )


@applications_router.post("/applications/{app_id}/redeploy-code")
async def redeploy_application_code(app_id: str, request: Request):
    """
    Redeploy an application with updated code.
    Uses the build-only pipeline (no AI agents, no infrastructure provisioning).

    For ECS: clones repo, builds Docker image, pushes to ECR, updates ECS service.
    For static sites: builds app, uploads to S3, invalidates CloudFront.
    """
    from utils.jwt.index import decode_token
    from core.database.firebase import initialize_store

    token = request.cookies.get("auth_token") or request.cookies.get("token")
    if not token:
        auth_header = request.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header.replace("Bearer ", "")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    payload = decode_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    db = initialize_store()

    # Get application
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application not found")

    app_data = app_doc.to_dict()
    if app_data.get("user_id") != user_id and app_data.get("createdByUserId") != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized")

    # Get latest successful deployment
    all_deployments = list(db.collection("deployments").where("app_id", "==", app_id).stream())
    successful_deployments = [
        d for d in all_deployments
        if d.to_dict().get("status") in ["success", "succeeded", "completed"]
    ]

    if not successful_deployments:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No previous successful deployment found. Deploy the application first."
        )

    def _get_created_at(deployment):
        data = deployment.to_dict()
        created_at = data.get("created_at")
        if isinstance(created_at, str):
            try:
                return datetime.fromisoformat(created_at.replace('Z', '+00:00'))
            except:
                return datetime.min
        return created_at or datetime.min

    successful_deployments.sort(key=_get_created_at, reverse=True)
    last_deployment = successful_deployments[0].to_dict()

    # Get user's AWS account ID
    user_doc = db.collection("users").document(user_id).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}
    aws_account_id = user_data.get("aws_account_id")
    tenant_id = user_data.get("tenant_id") or user_id

    if not aws_account_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AWS account not configured. Please connect your AWS account first."
        )

    from core.services.redeploy_service import RedeployService

    redeploy_service = RedeployService()

    # Create deployment record
    new_deployment_id = await redeploy_service.create_redeploy_record(
        app_id=app_id,
        user_id=user_id,
        aws_account_id=aws_account_id,
        last_deployment=last_deployment,
        trigger="code_change",
        branch=last_deployment.get("branch", "main"),
        # Code redeploy intentionally targets latest branch head. The
        # build agent records the resolved commit after cloning.
        commit_sha="",
        tenant_id=tenant_id,
    )

    # Trigger async build-only redeploy
    asyncio.create_task(
        redeploy_service.redeploy_code_change(
            user_id=user_id,
            app_id=app_id,
            app_data=app_data,
            deployment_id=new_deployment_id,
            last_deployment=last_deployment,
            # Empty commit means deploy latest branch head. Env-var redeploys
            # are the path that pin the currently deployed commit.
            commit_sha="",
            branch=last_deployment.get("branch", "main"),
        )
    )

    return {
        "success": True,
        "message": "Code redeployment triggered (build-only pipeline)",
        "deployment_id": new_deployment_id,
    }
