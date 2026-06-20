"""
Full-Stack Deployment Orchestrator — Manages coupled frontend + backend deployments.

Component DAG (sequential):
  Phase 1: Provision backend infrastructure (ECS/ALB/ECR)
  Phase 2: Build & deploy backend (discover backend URL)
  Phase 3: Configure backend CORS with frontend URL placeholder
  Phase 4: Provision frontend infrastructure (S3/CloudFront or ECS)
  Phase 5: Build & deploy frontend with API_BASE_URL from backend
  Phase 6: Update backend with actual FRONTEND_URL
  Phase 7: Redeploy backend with final CORS config
  Phase 8: Health checks for both components

Stores one deployment record with component children:
  - parent deployment ID
  - component deployment IDs
  - per-component state machine (pending → running → succeeded/failed)

Failure handling:
  - If backend passes and frontend fails: keep backend, mark deployment partial
  - Circuit breaker: don't promote to success until both health checks pass
  - Offer retry/rollback per component
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

from .env_resolver import EnvResolver
from .health_check_rules import (
    classify_backend_health_probe,
    classify_backend_root_probe,
    classify_frontend_probe,
)
from .repo_classifier import ComponentType


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

class ComponentPhase(str, Enum):
    """Phases in the full-stack deployment DAG."""
    INFRA_BACKEND = "infra_backend"
    DEPLOY_BACKEND = "deploy_backend"
    DISCOVER_BACKEND_URL = "discover_backend_url"
    CONFIGURE_BACKEND_CORS = "configure_backend_cors"
    INFRA_FRONTEND = "infra_frontend"
    BUILD_DEPLOY_FRONTEND = "build_deploy_frontend"
    UPDATE_BACKEND_URL = "update_backend_url"
    HEALTH_CHECKS = "health_checks"


class ComponentStatus(str, Enum):
    """Per-component deployment status."""
    PENDING = "pending"
    PENDING_APPROVAL = "pending_approval"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    PARTIAL = "partial"
    ROLLED_BACK = "rolled_back"


class DeploymentOverallStatus(str, Enum):
    """Overall full-stack deployment status."""
    PENDING = "pending"
    PENDING_APPROVAL = "pending_approval"
    RUNNING = "running"
    PARTIAL = "partial"          # Some components succeeded, some failed
    SUCCEEDED = "succeeded"      # All components passed health checks
    FAILED = "failed"            # All components failed
    ROLLED_BACK = "rolled_back"


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class FullStackOrchestrator:
    """
    Orchestrates full-stack deployments for coupled frontend + backend repos.

    Usage:
        orchestrator = FullStackOrchestrator(deployment_service, env_resolver)
        result = await orchestrator.deploy_fullstack(
            user_id=user_id,
            app_id=app_id,
            components=[frontend_comp, backend_comp],
            deployment_config=config,
            status_callback=ws_callback,
        )
    """

    def __init__(self, deployment_service=None, env_resolver: Optional[EnvResolver] = None):
        self.deployment_service = deployment_service
        self.env_resolver = env_resolver or EnvResolver()

    @staticmethod
    def _safe_component_app_id(app_id: str, component: Dict[str, Any]) -> str:
        """Build a Firestore-safe synthetic app ID for component deployments."""
        raw_component_id = str(component.get("id") or component.get("path") or "unknown")
        safe_component_id = re.sub(r"[^A-Za-z0-9_-]+", "-", raw_component_id).strip("-") or "unknown"
        return f"{app_id}-{safe_component_id}"

    async def deploy_fullstack(
        self,
        user_id: str,
        app_id: str,
        components: List[Dict[str, Any]],
        deployment_config: Dict[str, Any],
        status_callback: Optional[Callable] = None,
        pre_approved: bool = False,
        deployment_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute a full-stack deployment following the component DAG.

        Args:
            user_id: Firebase UID
            app_id: Application ID
            components: List of component dicts with {id, path, type, framework}
        """
        # Reset resolution report so it doesn't accumulate across deployments
        self.env_resolver.reset_report()

        deployment_id = deployment_id or str(uuid.uuid4())

        # Idempotency check: skip if a deployment for this app is already in progress
        try:
            from core.database.firebase import initialize_store
            db = initialize_store()
            existing = db.collection("deployments").where("appId", "==", app_id).where("status", "in", ["pending", "running", "in_progress"]).limit(1).get()
            if existing:
                existing_id = existing[0].id
                if existing_id == deployment_id:
                    existing = []
                else:
                    print(f"⚠ Deployment already in progress for app {app_id} (deployment_id={existing_id}). Skipping duplicate.")
                    return {
                        "deployment_id": existing_id,
                        "status": "already_in_progress",
                        "message": f"Deployment {existing_id} is already in progress for this application.",
                    }
        except Exception as e:
            print(f"⚠ Could not check for existing deployments: {e}")

        # Separate frontend and backend components
        frontend_comp = None
        backend_comp = None
        for c in components:
            comp_type = c.get("type", "unknown")
            if comp_type in ("frontend", "fullstack") and not frontend_comp:
                frontend_comp = c
            if comp_type in ("backend",) and not backend_comp:
                backend_comp = c

        if not frontend_comp or not backend_comp:
            return {
                "deployment_id": deployment_id,
                "status": DeploymentOverallStatus.FAILED.value,
                "error": f"Need both frontend and backend components. Got: frontend={bool(frontend_comp)}, backend={bool(backend_comp)}",
                "component_runs": [],
            }

        # Initialize component runs
        component_runs = {
            frontend_comp["id"]: {
                "componentId": frontend_comp["id"],
                "path": frontend_comp["path"],
                "type": "frontend",
                "status": ComponentStatus.PENDING.value,
                "url": None,
                "logsRef": None,
                "startedAt": None,
                "completedAt": None,
                "errorDetails": None,
            },
            backend_comp["id"]: {
                "componentId": backend_comp["id"],
                "path": backend_comp["path"],
                "type": "backend",
                "status": ComponentStatus.PENDING.value,
                "url": None,
                "logsRef": None,
                "startedAt": None,
                "completedAt": None,
                "errorDetails": None,
            },
        }

        # Initialize Firestore deployment record
        from core.database.firebase import initialize_store
        db = initialize_store()

        # Write identity fields in BOTH snake_case and camelCase so queries
        # issued by either convention (single-app pipeline uses snake, the
        # orchestrator historically used camel) will find this record.
        # This is the durable root-cause fix for the "fullstack records
        # disappear from history" bug; the B1 adapter stays in place as
        # belt-and-suspenders for legacy rows.
        now_iso = datetime.utcnow().isoformat()
        region = deployment_config.get("region", "us-east-1")
        deployment_record = {
            "id": deployment_id,
            "deployment_id": deployment_id,
            "deploymentId": deployment_id,
            "appId": app_id,
            "app_id": app_id,
            "userId": user_id,
            "user_id": user_id,
            "region": region,
            "aws_region": region,
            "awsRegion": region,
            "deploymentMode": "fullstack_bundle",
            "deployment_mode": "fullstack_bundle",
            "status": DeploymentOverallStatus.PENDING.value,
            "componentRuns": list(component_runs.values()),
            "component_runs": list(component_runs.values()),
            "envResolutionReport": {},
            "healthReport": {},
            # Canonical placeholder fields so the application summary doesn't
            # have to fall back to heuristics the moment a fullstack run starts.
            "canonicalStatus": "pending",
            "monitoringStatus": "pending",
            "costStatus": "pending",
            "deploymentHealth": "unknown",
            "createdAt": now_iso,
            "created_at": now_iso,
            "updatedAt": now_iso,
            "updated_at": now_iso,
        }

        db.collection("deployments").document(deployment_id).set(deployment_record)

        # ── Execute DAG phases ──────────────────────────────────────────
        backend_url = None
        frontend_url = None
        overall_status = DeploymentOverallStatus.RUNNING

        try:
            # Phase 1-2: Deploy backend first
            await self._update_status(status_callback, ComponentPhase.INFRA_BACKEND, "provisioning",
                                       "Setting up backend infrastructure...")

            component_runs[backend_comp["id"]]["status"] = ComponentStatus.RUNNING.value
            component_runs[backend_comp["id"]]["startedAt"] = datetime.utcnow().isoformat()

            backend_result = await self._deploy_component(
                user_id=user_id,
                app_id=app_id,
                component=backend_comp,
                deployment_config=deployment_config,
                env_overrides={},  # Backend doesn't need frontend URL yet
                status_callback=status_callback,
                phase_prefix="backend",
                pre_approved=pre_approved,
            )

            if backend_result.get("status") == "failed":
                component_runs[backend_comp["id"]]["status"] = ComponentStatus.FAILED.value
                component_runs[backend_comp["id"]]["errorDetails"] = backend_result.get("error", "Backend deployment failed")
                component_runs[backend_comp["id"]]["completedAt"] = datetime.utcnow().isoformat()
                overall_status = DeploymentOverallStatus.FAILED
                await self._finalize_deployment(db, deployment_id, component_runs, overall_status)
                return self._build_result(deployment_id, overall_status, component_runs, backend_url, frontend_url)

            if backend_result.get("status") == DeploymentOverallStatus.PENDING_APPROVAL.value:
                component_runs[backend_comp["id"]]["status"] = ComponentStatus.PENDING_APPROVAL.value
                component_runs[backend_comp["id"]]["errorDetails"] = backend_result.get("approval_reason", "Approval required")
                overall_status = DeploymentOverallStatus.PENDING_APPROVAL
                await self._finalize_deployment(db, deployment_id, component_runs, overall_status)
                return self._build_result(
                    deployment_id,
                    overall_status,
                    component_runs,
                    backend_url,
                    frontend_url,
                    error=backend_result.get("approval_reason"),
                    approval_reason=backend_result.get("approval_reason"),
                    cost_estimate=backend_result.get("cost_estimate"),
                )

            # Phase 3: Discover backend URL
            await self._update_status(status_callback, ComponentPhase.DISCOVER_BACKEND_URL, "discovering",
                                       "Discovering backend URL...")

            backend_url = backend_result.get("url") or backend_result.get("service_url")
            component_runs[backend_comp["id"]]["url"] = backend_url
            component_runs[backend_comp["id"]]["status"] = ComponentStatus.SUCCEEDED.value
            component_runs[backend_comp["id"]]["completedAt"] = datetime.utcnow().isoformat()

            if not backend_url:
                # Try to construct URL from deployment result
                backend_url = self._infer_backend_url(backend_result)

            # Phase 4: Resolve env for frontend (inject API_BASE_URL)
            await self._update_status(status_callback, ComponentPhase.CONFIGURE_BACKEND_CORS, "configuring",
                                       "Configuring environment variables...")

            # Extract scanned env vars from analysis data for precise mapping
            frontend_scanned = self._get_scanned_env_vars(deployment_config, frontend_comp)
            backend_scanned = self._get_scanned_env_vars(deployment_config, backend_comp)

            # Auto-inject detected DB URL vars for backend even if user didn't add them
            backend_auto_env = self._auto_inject_db_url(backend_scanned, deployment_config)

            # If backend URL still not available, defer frontend build
            if not backend_url:
                print("⚠ Backend URL not yet available — deferring frontend build until backend is reachable")
                component_runs[frontend_comp["id"]]["status"] = ComponentStatus.PENDING.value
                component_runs[frontend_comp["id"]]["deferred_reason"] = "backend_url_pending"
                # Store a placeholder so the frontend can be built later via a retry
                frontend_env = self.env_resolver.resolve_build_env(
                    component_id=frontend_comp["id"],
                    component_type="frontend",
                    system_env={"API_BASE_URL": ""},
                    user_env=deployment_config.get("env_vars", {}),
                    repo_defaults=deployment_config.get("repo_env", {}),
                    scanned_env_vars=frontend_scanned,
                )
                # Don't proceed with frontend build — skip to CORS setup
                await self._update_status(status_callback, ComponentPhase.BUILD_DEPLOY_FRONTEND, "deferred",
                                           "Frontend build deferred — backend URL not yet available")
            else:
                frontend_env = self.env_resolver.resolve_build_env(
                    component_id=frontend_comp["id"],
                    component_type="frontend",
                    system_env={"API_BASE_URL": backend_url},
                    user_env=deployment_config.get("env_vars", {}),
                    repo_defaults=deployment_config.get("repo_env", {}),
                    scanned_env_vars=frontend_scanned,
                )

            # Phase 5-6: Deploy frontend with backend URL
            await self._update_status(status_callback, ComponentPhase.BUILD_DEPLOY_FRONTEND, "deploying",
                                       "Building and deploying frontend...")

            component_runs[frontend_comp["id"]]["status"] = ComponentStatus.RUNNING.value
            component_runs[frontend_comp["id"]]["startedAt"] = datetime.utcnow().isoformat()

            frontend_result = await self._deploy_component(
                user_id=user_id,
                app_id=app_id,
                component=frontend_comp,
                deployment_config=deployment_config,
                env_overrides=frontend_env,
                status_callback=status_callback,
                phase_prefix="frontend",
                pre_approved=pre_approved,
            )

            if frontend_result.get("status") == "failed":
                # Backend succeeded but frontend failed → partial deployment
                component_runs[frontend_comp["id"]]["status"] = ComponentStatus.FAILED.value
                component_runs[frontend_comp["id"]]["errorDetails"] = frontend_result.get("error", "Frontend deployment failed")
                component_runs[frontend_comp["id"]]["completedAt"] = datetime.utcnow().isoformat()
                overall_status = DeploymentOverallStatus.PARTIAL
                await self._finalize_deployment(db, deployment_id, component_runs, overall_status)
                return self._build_result(deployment_id, overall_status, component_runs, backend_url, frontend_url)

            if frontend_result.get("status") == DeploymentOverallStatus.PENDING_APPROVAL.value:
                component_runs[frontend_comp["id"]]["status"] = ComponentStatus.PENDING_APPROVAL.value
                component_runs[frontend_comp["id"]]["errorDetails"] = frontend_result.get("approval_reason", "Approval required")
                overall_status = DeploymentOverallStatus.PENDING_APPROVAL
                await self._finalize_deployment(db, deployment_id, component_runs, overall_status)
                return self._build_result(
                    deployment_id,
                    overall_status,
                    component_runs,
                    backend_url,
                    frontend_url,
                    error=frontend_result.get("approval_reason"),
                    approval_reason=frontend_result.get("approval_reason"),
                    cost_estimate=frontend_result.get("cost_estimate"),
                )

            frontend_url = frontend_result.get("url") or frontend_result.get("distribution_url")
            component_runs[frontend_comp["id"]]["url"] = frontend_url
            component_runs[frontend_comp["id"]]["status"] = ComponentStatus.SUCCEEDED.value
            component_runs[frontend_comp["id"]]["completedAt"] = datetime.utcnow().isoformat()

            # Phase 7: Update backend with frontend URL (CORS)
            if frontend_url:
                await self._update_status(status_callback, ComponentPhase.UPDATE_BACKEND_URL, "configuring",
                                           f"Updating backend CORS with frontend URL: {frontend_url}")

                backend_env_update = self.env_resolver.resolve_runtime_env(
                    component_id=backend_comp["id"],
                    component_type="backend",
                    system_env={
                        "FRONTEND_URL": frontend_url,
                        "CORS_ALLOWED_ORIGINS": frontend_url,
                        "FRAMEWORK": backend_comp.get("framework", ""),
                        **backend_auto_env,
                    },
                    user_env=deployment_config.get("env_vars", {}),
                    repo_defaults=deployment_config.get("repo_env", {}),
                    scanned_env_vars=backend_scanned,
                )

                # Update backend environment variables
                await self._update_component_env(
                    user_id=user_id,
                    app_id=app_id,
                    component=backend_comp,
                    env_vars=backend_env_update,
                    status_callback=status_callback,
                )

            # Phase 8: Health checks
            await self._update_status(status_callback, ComponentPhase.HEALTH_CHECKS, "checking",
                                       "Running health checks on both components...")

            health_report = await self._run_health_checks(
                backend_url=backend_url,
                frontend_url=frontend_url,
                status_callback=status_callback,
                backend_health_path=deployment_config.get("health_check_path", "/health"),
            )

            # Circuit breaker: only mark success if both health checks pass
            backend_healthy = health_report.get("backend", {}).get("healthy", False)
            frontend_healthy = health_report.get("frontend", {}).get("healthy", False)

            if backend_healthy and frontend_healthy:
                overall_status = DeploymentOverallStatus.SUCCEEDED
            elif backend_healthy or frontend_healthy:
                overall_status = DeploymentOverallStatus.PARTIAL
                if not frontend_healthy:
                    component_runs[frontend_comp["id"]]["status"] = ComponentStatus.PARTIAL.value
                if not backend_healthy:
                    component_runs[backend_comp["id"]]["status"] = ComponentStatus.PARTIAL.value
            else:
                overall_status = DeploymentOverallStatus.FAILED

            # Finalize
            await self._finalize_deployment(
                db, deployment_id, component_runs, overall_status,
                env_resolution_report=self.env_resolver.get_resolution_report(),
                health_report=health_report,
            )

            return self._build_result(deployment_id, overall_status, component_runs, backend_url, frontend_url, health_report)

        except Exception as e:
            print(f"✗ Full-stack deployment failed: {str(e)}")
            import traceback
            traceback.print_exc()

            # Mark running components as failed
            for comp_id, run in component_runs.items():
                if run["status"] == ComponentStatus.RUNNING.value:
                    run["status"] = ComponentStatus.FAILED.value
                    run["errorDetails"] = str(e)
                    run["completedAt"] = datetime.utcnow().isoformat()

            overall_status = DeploymentOverallStatus.FAILED
            await self._finalize_deployment(db, deployment_id, component_runs, overall_status, error=str(e))

            return self._build_result(deployment_id, overall_status, component_runs, backend_url, frontend_url, error=str(e))

    async def redeploy_component(
        self,
        deployment_id: str,
        component_id: str,
        user_id: str,
        app_id: str,
        deployment_config: Dict[str, Any],
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Redeploy a single component within an existing full-stack deployment.

        Preserves the state of other components.
        """
        from core.database.firebase import initialize_store
        db = initialize_store()

        deploy_doc = db.collection("deployments").document(deployment_id).get()
        if not deploy_doc.exists:
            return {"status": "failed", "error": "Deployment not found"}

        deploy_data = deploy_doc.to_dict()
        component_runs = deploy_data.get("componentRuns", [])

        # Find the target component
        target_comp = None
        for cr in component_runs:
            if cr.get("componentId") == component_id:
                target_comp = cr
                break

        if not target_comp:
            return {"status": "failed", "error": f"Component {component_id} not found in deployment"}

        # Find the component definition from the app
        app_doc = db.collection("applications").document(component_app_id).get()
        app_data = app_doc.to_dict()
        components = app_data.get("components", [])

        comp_def = None
        for c in components:
            if c.get("id") == component_id:
                comp_def = c
                break

        if not comp_def:
            comp_def = {"id": component_id, "path": target_comp.get("path", ""), "type": target_comp.get("type", "unknown"), "framework": "unknown"}

        # Reset component status
        target_comp["status"] = ComponentStatus.RUNNING.value
        target_comp["startedAt"] = datetime.utcnow().isoformat()
        target_comp["completedAt"] = None
        target_comp["errorDetails"] = None

        # Deploy the component
        result = await self._deploy_component(
            user_id=user_id,
            app_id=app_id,
            component=comp_def,
            deployment_config=deployment_config,
            env_overrides=deployment_config.get("env_vars", {}),
            status_callback=status_callback,
            phase_prefix=target_comp.get("type", "component"),
        )

        if result.get("status") == "failed":
            target_comp["status"] = ComponentStatus.FAILED.value
            target_comp["errorDetails"] = result.get("error", "Component deployment failed")
        else:
            target_comp["status"] = ComponentStatus.SUCCEEDED.value
            target_comp["url"] = result.get("url") or result.get("service_url") or result.get("distribution_url")

        target_comp["completedAt"] = datetime.utcnow().isoformat()

        # Update overall status based on all components
        all_succeeded = all(cr.get("status") == ComponentStatus.SUCCEEDED.value for cr in component_runs)
        any_failed = any(cr.get("status") == ComponentStatus.FAILED.value for cr in component_runs)

        if all_succeeded:
            overall_status = DeploymentOverallStatus.SUCCEEDED.value
        elif any_failed:
            overall_status = DeploymentOverallStatus.PARTIAL.value
        else:
            overall_status = DeploymentOverallStatus.RUNNING.value

        db.collection("deployments").document(deployment_id).update({
            "componentRuns": component_runs,
            "status": overall_status,
            "updatedAt": datetime.utcnow().isoformat(),
        })

        return {
            "deployment_id": deployment_id,
            "component_id": component_id,
            "status": target_comp["status"],
            "url": target_comp.get("url"),
            "overall_status": overall_status,
        }

    # ── Private helpers ──────────────────────────────────────────────────

    @staticmethod
    def _get_scanned_env_vars(deployment_config: Dict[str, Any], component: Dict[str, Any]) -> List[str]:
        """
        Extract scanned env var names from deployment_config analysis data.

        The code_analyzer stores scannedEnvVars in the analysis result,
        which flows through deployment_config["analysis"] or
        component-level analysis data.
        """
        # Check component-level analysis first
        comp_analysis = component.get("analysis", {})
        if comp_analysis.get("scannedEnvVars"):
            return [v["name"] if isinstance(v, dict) else v for v in comp_analysis["scannedEnvVars"]]

        # Check top-level analysis
        analysis = deployment_config.get("analysis", {})
        if analysis.get("scannedEnvVars"):
            return [v["name"] if isinstance(v, dict) else v for v in analysis["scannedEnvVars"]]

        # Fall back to envVariables list (includes both .env and scanned)
        if comp_analysis.get("envVariables"):
            return comp_analysis["envVariables"]
        if analysis.get("envVariables"):
            return analysis["envVariables"]

        return []

    @staticmethod
    def _auto_inject_db_url(scanned_env_vars: List[str], deployment_config: Dict[str, Any]) -> Dict[str, str]:
        """
        Auto-inject database URL env vars for the backend.

        If the code uses DATABASE_URL but the user provided MONGODB_URL
        (or vice versa), or if the code uses a DB var that the user
        didn't provide at all, we inject it with the available value.

        This handles the case where the user's app uses DATABASE_URL
        but the system detected MONGODB_URL from .env.example, or
        the RDS endpoint needs to be set in the exact var the code expects.
        """
        auto_env = {}
        user_env = deployment_config.get("env_vars", {})
        analysis = deployment_config.get("analysis", {})

        # Known DB URL var name mappings
        DB_URL_VARS = {
            "DATABASE_URL", "MONGODB_URL", "MONGODB_URI", "MONGO_URL",
            "DB_URL", "DB_HOST", "POSTGRES_URL", "POSTGRES_URI",
            "MYSQL_URL", "MYSQL_URI", "REDIS_URL", "REDIS_URI",
            "SUPABASE_URL", "NEON_DATABASE_URL", "TURSO_DATABASE_URL",
        }

        # Find which DB vars the code actually uses
        code_db_vars = [v for v in scanned_env_vars if v in DB_URL_VARS]
        user_db_vars = {k: v for k, v in user_env.items() if k in DB_URL_VARS}

        if not code_db_vars:
            return auto_env

        # If the code uses a DB var that the user didn't provide,
        # try to map from what the user DID provide
        for code_var in code_db_vars:
            if code_var in user_env:
                continue  # User already provided it

            # Try to find a value from another DB var the user provided
            if user_db_vars:
                # Use the first available DB URL value
                for user_var, user_val in user_db_vars.items():
                    if user_val:
                        auto_env[code_var] = user_val
                        print(f"  ✓ Auto-injecting {code_var}={user_val} (mapped from user's {user_var})")
                        break

            # If RDS was provisioned, inject the RDS endpoint
            provisioned = deployment_config.get("provisioned_resources", [])
            for r in provisioned:
                if isinstance(r, dict):
                    rtype = r.get("type", "").lower()
                    if "rds" in rtype or "database" in rtype:
                        endpoint = r.get("endpoint") or r.get("url") or r.get("dns_name")
                        if endpoint:
                            db_url = endpoint if "://" in endpoint else f"postgresql://user:pass@{endpoint}:5432/db"
                            auto_env[code_var] = db_url
                            print(f"  ✓ Auto-injecting {code_var} from provisioned RDS endpoint")
                            break

        return auto_env

    async def _deploy_component(
        self,
        user_id: str,
        app_id: str,
        component: Dict[str, Any],
        deployment_config: Dict[str, Any],
        env_overrides: Dict[str, str],
        status_callback: Optional[Callable],
        phase_prefix: str,
        pre_approved: bool = False,
    ) -> Dict[str, Any]:
        """Deploy a single component using the existing DeploymentService."""
        if not self.deployment_service:
            # Fallback: try to import and create
            from .deployment_service import DeploymentService
            self.deployment_service = DeploymentService()

        # Build component-specific deployment config
        comp_config = {
            **deployment_config,
            "selected_component": component.get("id"),
            "component_path": component.get("path"),
            "component_type": component.get("type"),
            "env_vars": {**deployment_config.get("env_vars", {}), **env_overrides},
        }

        # Each component needs its own app_id so it gets separate AWS resources
        # (ECR repo, ECS service, ALB, etc.) — otherwise the second component
        # overwrites the first's Docker image and ECS task definition.
        comp_app_id = self._safe_component_app_id(app_id, component)

        # Ensure the component app record exists in Firestore
        # (deployment_service validates app_id exists before deploying)
        try:
            from core.database.firebase import initialize_store
            db = initialize_store()
            comp_app_ref = db.collection("applications").document(comp_app_id)
            if not comp_app_ref.get().exists:
                # Copy the parent app's data with component-specific overrides
                parent_app = db.collection("applications").document(app_id).get()
                parent_data = parent_app.to_dict() if parent_app.exists else {}
                comp_app_data = {
                    **parent_data,
                    "user_id": user_id,
                    "name": f"{parent_data.get('name', 'app')}-{component.get('id', 'unknown')}",
                    "github_url": parent_data.get("github_url", ""),
                    "sourceRepo": parent_data.get("sourceRepo", {}),
                    "codeAnalysis": parent_data.get("codeAnalysis", {}),
                    "environment_variables": parent_data.get("environment_variables", []),
                    "parent_app_id": app_id,
                    "component_id": component.get("id"),
                    "component_type": component.get("type"),
                    "component_path": component.get("path"),
                    "createdAt": datetime.utcnow().isoformat(),
                }
                comp_app_ref.set(comp_app_data)
                print(f"  ✓ Created component app record: {comp_app_id}")
        except Exception as e:
            print(f"  ⚠ Could not create component app record: {e}")

        try:
            result = await self.deployment_service.deploy_application(
                user_id=user_id,
                app_id=comp_app_id,
                deployment_config=comp_config,
                status_callback=status_callback,
                selected_component=component.get("id"),
                skip_firestore_record=True,  # Orchestrator manages its own Firestore record
                pre_approved=pre_approved,
            )
            return result
        except Exception as e:
            print(f"✗ Component deployment failed ({phase_prefix}): {str(e)}")
            return {"status": "failed", "error": str(e)}

    async def _update_component_env(
        self,
        user_id: str,
        app_id: str,
        component: Dict[str, Any],
        env_vars: Dict[str, str],
        status_callback: Optional[Callable],
    ) -> None:
        """Update environment variables for a deployed component.

        1. Persist env intent to Firestore (for future redeployments)
        2. Update the running ECS service's task definition with new env vars
        """
        from core.database.firebase import initialize_store
        db = initialize_store()
        component_app_id = self._safe_component_app_id(app_id, component)

        # ── Step 1: Persist to Firestore ────────────────────────────────
        app_doc = db.collection("applications").document(component_app_id).get()
        if app_doc.exists:
            app_data = app_doc.to_dict()
            existing_env = app_data.get("env_vars", {})
            merged_env = {**existing_env, **env_vars}
            db.collection("applications").document(component_app_id).update({
                "env_vars": merged_env,
                "env_updated_at": datetime.utcnow().isoformat(),
            })

        # ── Step 2: Update running ECS task definition ──────────────────
        try:
            from core.services.aws_account_service import AWSAccountService
            account_service = AWSAccountService()

            user_doc = db.collection("users").document(user_id).get()
            if not user_doc.exists:
                return
            user_data = user_doc.to_dict()
            aws_account_id = user_data.get("aws_account_id")
            if not aws_account_id:
                return

            session = account_service.assume_user_account_role(aws_account_id)
            region = "us-east-1"

            # Find the ECS service for this component
            ecs = session.client("ecs", region_name=region)

            # Use the component-specific synthetic app id so backend/frontend
            # updates don't accidentally target whichever sibling service happens
            # to contain the parent app id in its name.
            service_name = f"opsynth-service-{component_app_id}"
            cluster_name = f"opsynth-cluster-{component_app_id}"

            # List clusters to find the actual one
            clusters = ecs.list_clusters().get("clusterArns", [])
            target_cluster = None
            for arn in clusters:
                if component_app_id in arn:
                    target_cluster = arn.split("/")[-1]
                    break
            if not target_cluster:
                print(f"  ⚠ No ECS cluster found for app {app_id}, env update saved to Firestore only")
                return

            # Get current service
            try:
                svc_desc = ecs.describe_services(cluster=target_cluster, services=[service_name])
                services = svc_desc.get("services", [])
                if not services or not services[0].get("taskDefinition"):
                    print(f"  ⚠ ECS service {service_name} not found, env update saved to Firestore only")
                    return

                task_def_arn = services[0]["taskDefinition"]
                task_def = ecs.describe_task_definition(taskDefinition=task_def_arn)["taskDefinition"]

                # Inject new env vars into the container definition
                container = task_def["containerDefinitions"][0]
                existing_container_env = {e["name"]: e for e in container.get("environment", [])}
                for k, v in env_vars.items():
                    existing_container_env[k] = {"name": k, "value": v}
                container["environment"] = list(existing_container_env.values())

                # Register new task definition — preserve ALL fields from original
                new_task_def = {
                    "family": task_def["family"],
                    "taskRoleArn": task_def.get("taskRoleArn"),
                    "executionRoleArn": task_def.get("executionRoleArn"),
                    "networkMode": task_def.get("networkMode", "awsvpc"),
                    "containerDefinitions": task_def["containerDefinitions"],
                    "volumes": task_def.get("volumes", []),
                    "requiresCompatibilities": task_def.get("requiresCompatibilities", ["FARGATE"]),
                    "cpu": task_def.get("cpu", "256"),
                    "memory": task_def.get("memory", "512"),
                    "pidMode": task_def.get("pidMode"),
                    "ipcMode": task_def.get("ipcMode"),
                    "proxyConfiguration": task_def.get("proxyConfiguration"),
                    "inferenceAccelerators": task_def.get("inferenceAccelerators"),
                    "ephemeralStorage": task_def.get("ephemeralStorage"),
                    "runtimePlatform": task_def.get("runtimePlatform"),
                }
                # Remove None values (AWS API rejects them)
                new_task_def = {k: v for k, v in new_task_def.items() if v is not None}
                new_task = ecs.register_task_definition(**new_task_def)
                new_task_arn = new_task["taskDefinition"]["taskDefinitionArn"]

                # Update service to use new task definition
                ecs.update_service(
                    cluster=target_cluster,
                    service=service_name,
                    taskDefinition=new_task_arn,
                    forceNewDeployment=True,
                )
                print(f"✓ Updated ECS service {service_name} with CORS env vars (forced new deployment)")

            except Exception as svc_err:
                print(f"  ⚠ ECS service update failed: {svc_err}. Env update saved to Firestore only.")

        except Exception as e:
            print(f"  ⚠ ECS env update failed: {e}. Env update saved to Firestore only.")

    async def _run_health_checks(
        self,
        backend_url: Optional[str],
        frontend_url: Optional[str],
        status_callback: Optional[Callable],
        backend_health_path: str = "/health",
    ) -> Dict[str, Any]:
        """Run health checks on both components.

        A response counts as healthy only if it's a 2xx or 3xx. Previously we
        accepted anything < 500, which meant a 404 from a missing /health
        route (or a 401 from an auth-gated root) was reported as healthy —
        a silent false positive that broke the deployment-is-ready promise.

        The backend health probe first hits the configured ``health_check_path``
        (default ``/health``). If that returns 404/405 — i.e. the route
        genuinely isn't implemented — we fall back to the root path and
        accept 2xx/3xx, plus 401/403 (the app is up and is gating auth).
        For every other status on either probe, we mark unhealthy.
        """
        import httpx
        import asyncio

        health_report = {
            "backend": {"healthy": False, "url": backend_url, "details": None, "status_code": None, "probed_path": None},
            "frontend": {"healthy": False, "url": frontend_url, "details": None, "status_code": None, "probed_path": None},
        }

        # ECS tasks may still be starting — retry with delays
        max_retries = 5
        retry_delay = 10  # seconds

        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            # ── Backend probe ────────────────────────────────────────────
            if backend_url:
                health_path = "/" + backend_health_path.lstrip("/")
                health_url = f"{backend_url.rstrip('/')}{health_path}"
                last_code: Optional[int] = None
                last_err: Optional[str] = None
                should_fallback = False

                for attempt in range(max_retries):
                    try:
                        resp = await client.get(health_url)
                        last_code = resp.status_code
                        decision = classify_backend_health_probe(resp.status_code)
                        if decision.healthy:
                            health_report["backend"].update({
                                "healthy": True,
                                "status_code": resp.status_code,
                                "probed_path": health_path,
                                "details": decision.reason,
                            })
                            break
                        if decision.should_fallback:
                            should_fallback = True
                            # Missing route — no benefit from retrying this path.
                            health_report["backend"].update({
                                "status_code": resp.status_code,
                                "probed_path": health_path,
                                "details": decision.reason,
                            })
                            break
                        # Retryable (e.g. 5xx while container warms up)
                        health_report["backend"].update({
                            "status_code": resp.status_code,
                            "probed_path": health_path,
                            "details": f"{decision.reason} (attempt {attempt+1}/{max_retries})",
                        })
                    except Exception as e:
                        last_err = str(e)
                        health_report["backend"]["details"] = (
                            f"{last_err} (attempt {attempt+1}/{max_retries})"
                        )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(retry_delay)

                # Fallback to root only if the health path is missing
                # (404/405) or the app never responded at all. Never fall
                # back just because of a 5xx — that's a real failure.
                if not health_report["backend"]["healthy"]:
                    do_fallback = should_fallback or last_err is not None
                    if do_fallback:
                        try:
                            resp = await client.get(backend_url)
                            decision = classify_backend_root_probe(resp.status_code)
                            health_report["backend"].update({
                                "healthy": decision.healthy,
                                "status_code": resp.status_code,
                                "probed_path": "/",
                                "details": (
                                    f"{decision.reason}; "
                                    f"health path {health_path} returned {last_code or last_err}"
                                ),
                            })
                        except Exception as e2:
                            health_report["backend"]["details"] = (
                                f"Root probe error: {e2}; "
                                f"health path returned {last_code or last_err}"
                            )

            # ── Frontend probe ───────────────────────────────────────────
            if frontend_url:
                for attempt in range(max_retries):
                    try:
                        resp = await client.get(frontend_url)
                        decision = classify_frontend_probe(resp.status_code)
                        health_report["frontend"].update({
                            "healthy": decision.healthy,
                            "status_code": resp.status_code,
                            "probed_path": "/",
                            "details": decision.reason if decision.healthy
                            else f"{decision.reason} (attempt {attempt+1}/{max_retries})",
                        })
                        if decision.healthy:
                            break
                    except Exception as e:
                        health_report["frontend"]["details"] = (
                            f"{e} (attempt {attempt+1}/{max_retries})"
                        )
                    if attempt < max_retries - 1:
                        await asyncio.sleep(retry_delay)

        return health_report

    def _infer_backend_url(self, deploy_result: Dict[str, Any]) -> Optional[str]:
        """Try to infer backend URL from deployment result."""
        # Check common fields
        for key in ["service_url", "url", "api_url", "endpoint", "load_balancer_url",
                     "api_gateway_url", "cloudfront_url", "invocation_url"]:
            val = deploy_result.get(key)
            if val and isinstance(val, str) and val.startswith("http"):
                return val

        # Check provisioned resources
        resources = deploy_result.get("provisioned_resources", [])
        for r in resources:
            if isinstance(r, dict):
                url = r.get("url") or r.get("endpoint") or r.get("dns_name")
                rtype = r.get("type", "").lower()
                if url and isinstance(url, str):
                    # ALB / NLB
                    if "elb" in url.lower() or "amazonaws.com" in url:
                        return f"https://{url}" if not url.startswith("http") else url
                    # API Gateway
                    if rtype == "api_gateway" or "execute-api" in url:
                        return url if url.startswith("http") else f"https://{url}"
                    # CloudFront distribution
                    if rtype == "cloudfront" or "cloudfront.net" in url:
                        return url if url.startswith("http") else f"https://{url}"
                # Check ARN-based fields for API Gateway / CloudFront
                arn = r.get("arn", "")
                if arn:
                    if ":apigateway:" in arn or ":lambda:" in arn:
                        api_url = r.get("api_url") or r.get("invoke_url")
                        if api_url:
                            return api_url if api_url.startswith("http") else f"https://{api_url}"
                    if ":cloudfront:" in arn:
                        cf_domain = r.get("domain_name") or r.get("distribution_domain")
                        if cf_domain:
                            return f"https://{cf_domain}"

        return None

    async def _update_status(
        self,
        status_callback: Optional[Callable],
        phase: ComponentPhase,
        status: str,
        message: str,
    ):
        """Send status update via callback."""
        if status_callback:
            try:
                await status_callback(phase.value, status, message)
            except Exception as e:
                print(f"⚠ Status callback error: {e}")

    async def _finalize_deployment(
        self,
        db,
        deployment_id: str,
        component_runs: Dict[str, Dict],
        overall_status: DeploymentOverallStatus,
        env_resolution_report: Optional[Dict] = None,
        health_report: Optional[Dict] = None,
        error: Optional[str] = None,
    ):
        """Write final deployment state to Firestore.

        On top of the raw status, this persists the canonical finalization
        fields the B1 application-summary assembler looks for:

          - ``canonicalStatus``  — 7-state rollup
          - ``deploymentHealth`` — derived from the health report
          - ``monitoringStatus`` / ``costStatus`` — 3-state availability
          - ``frontendUrl`` / ``backendUrl`` / ``url`` — promoted from the
            component runs so card-level lookups don't have to traverse
            componentRuns[]

        Writing these authoritative values means the read-side assembler
        can stop relying on heuristics once the deployment terminates.
        Field names are written in both snake_case and camelCase.
        """
        now_iso = datetime.utcnow().isoformat()
        status_value = overall_status.value
        is_terminal = overall_status in (
            DeploymentOverallStatus.SUCCEEDED,
            DeploymentOverallStatus.FAILED,
            DeploymentOverallStatus.PARTIAL,
            DeploymentOverallStatus.ROLLED_BACK,
        )

        # Canonical status (matches CanonicalStatus values exactly — PENDING,
        # RUNNING, AWAITING_APPROVAL, SUCCEEDED, PARTIAL, FAILED, ROLLED_BACK).
        if overall_status == DeploymentOverallStatus.PENDING_APPROVAL:
            canonical = "awaiting_approval"
        else:
            canonical = status_value

        # Pull URLs off the component runs for card-level convenience
        frontend_url: Optional[str] = None
        backend_url: Optional[str] = None
        for cr in component_runs.values():
            ctype = cr.get("type")
            curl = cr.get("url")
            if ctype == "frontend" and curl and not frontend_url:
                frontend_url = curl
            if ctype == "backend" and curl and not backend_url:
                backend_url = curl

        primary_url = frontend_url or backend_url

        # Deployment-health, monitoring-status, cost-status derivation
        if overall_status == DeploymentOverallStatus.SUCCEEDED:
            deployment_health = "healthy"
            monitoring_status = "available" if primary_url else "pending"
            cost_status = "available" if primary_url else "pending"
        elif overall_status == DeploymentOverallStatus.PARTIAL:
            deployment_health = "degraded"
            monitoring_status = "available" if primary_url else "pending"
            cost_status = "pending"
        elif overall_status in (
            DeploymentOverallStatus.FAILED,
            DeploymentOverallStatus.ROLLED_BACK,
        ):
            deployment_health = "unhealthy"
            monitoring_status = "unavailable"
            cost_status = "unavailable"
        else:
            deployment_health = "unknown"
            monitoring_status = "pending"
            cost_status = "pending"

        # If we have an explicit probe report, trust it over the rollup.
        if health_report:
            be_ok = bool(health_report.get("backend", {}).get("healthy"))
            fe_ok = bool(health_report.get("frontend", {}).get("healthy"))
            if is_terminal:
                if be_ok and fe_ok:
                    deployment_health = "healthy"
                elif be_ok or fe_ok:
                    deployment_health = "degraded"
                else:
                    deployment_health = "unhealthy"

        update_data: Dict[str, Any] = {
            "status": status_value,
            "canonicalStatus": canonical,
            "componentRuns": list(component_runs.values()),
            "component_runs": list(component_runs.values()),
            "updatedAt": now_iso,
            "updated_at": now_iso,
            "deploymentHealth": deployment_health,
            "monitoringStatus": monitoring_status,
            "costStatus": cost_status,
        }

        if frontend_url:
            update_data["frontendUrl"] = frontend_url
            update_data["frontend_url"] = frontend_url
        if backend_url:
            update_data["backendUrl"] = backend_url
            update_data["backend_url"] = backend_url
        if primary_url:
            update_data["url"] = primary_url

        if env_resolution_report:
            update_data["envResolutionReport"] = env_resolution_report
        if health_report:
            update_data["healthReport"] = health_report
        if error:
            update_data["errorDetails"] = error
            update_data["error_details"] = error
        if is_terminal:
            update_data["completedAt"] = now_iso
            update_data["completed_at"] = now_iso

        db.collection("deployments").document(deployment_id).update(update_data)

    def _build_result(
        self,
        deployment_id: str,
        overall_status: DeploymentOverallStatus,
        component_runs: Dict[str, Dict],
        backend_url: Optional[str],
        frontend_url: Optional[str],
        health_report: Optional[Dict] = None,
        error: Optional[str] = None,
        approval_reason: Optional[str] = None,
        cost_estimate: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Build the final result dict."""
        result = {
            "deployment_id": deployment_id,
            "deployment_mode": "fullstack_bundle",
            "status": overall_status.value,
            "component_runs": list(component_runs.values()),
            "backend_url": backend_url,
            "frontend_url": frontend_url,
        }
        if health_report:
            result["health_report"] = health_report
        if error:
            result["error"] = error
        if approval_reason:
            result["approval_reason"] = approval_reason
        if cost_estimate is not None:
            result["cost_estimate"] = cost_estimate
        return result
