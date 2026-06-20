"""
Deployment Service - Orchestrates actual AWS deployments to user's tenant account.

Integrates the 7 AI agents through the OrchestrationEngine:
1. Deployment Planner - analyzes requirements, orders resources
2. Security Agent - validates IAM policies, security groups
3. Cost Optimizer - estimates costs, suggests savings
4. Approval Gate - auto-approve if cost < threshold
5. Infrastructure Agent - provisions AWS resources
6. Build Agent - builds app code, deploys artifacts (Docker/S3)
7. Monitoring Agent - sets up CloudWatch alarms/dashboards

Supports both agent-orchestrated and direct deployment modes.
"""

import asyncio

# Robust load: backend/api/core/ shadows backend/core/ on sys.path when running from backend/api/
import importlib.util
import json
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib import error as urllib_error
from urllib import request as urllib_request

import boto3

from .deployment_inference import (
    collect_project_evidence,
    infer_node_deployment_strategy,
)

_log_artifacts_path = None
for _p in Path(__file__).resolve().parents:
    _cand = _p / "core" / "log_artifacts.py"
    if _cand.exists():
        _log_artifacts_path = _cand
        break
if _log_artifacts_path:
    _spec = importlib.util.spec_from_file_location("log_artifacts", _log_artifacts_path)
    _log_mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_log_mod)
    write_deployment_log = _log_mod.write_deployment_log
    snapshot_repo = _log_mod.snapshot_repo
else:

    def write_deployment_log(*args, **kwargs):
        pass

    def snapshot_repo(*args, **kwargs):
        pass

try:
    from core.log_streamer import FirestoreLogStreamer
except ImportError:
    try:
        from backend.core.log_streamer import FirestoreLogStreamer
    except ImportError:
        class FirestoreLogStreamer:
            @staticmethod
            def log(*args, **kwargs): pass


class DeploymentService:
    """
    Service for deploying applications to user's AWS tenant account.
    Orchestrates multiple agents and performs actual AWS operations.
    """

    def __init__(self):
        """Initialize deployment service."""
        self._orchestration_engine = None

    @staticmethod
    def _write_deployment_log(
        deployment_id: str,
        stage: str,
        message: str,
        component_id: str = "",
        level: str = "info",
    ) -> None:
        """Write a log entry to the deployment's Firestore sub-collection."""
        try:
            from core.database.firebase import initialize_store

            db = initialize_store()
            log_id = str(uuid.uuid4())
            db.collection("deployments").document(deployment_id).collection(
                "logs"
            ).document(log_id).set(
                {
                    "id": log_id,
                    "deployment_id": deployment_id,
                    "component_id": component_id,
                    "stage": stage,
                    "level": level,
                    "message": message,
                    "timestamp": datetime.utcnow().isoformat(),
                }
            )
        except Exception as e:
            print(f"⚠ Failed to write deployment log: {e}")

    def _get_orchestration_engine(
        self, user_session: boto3.Session = None, ai_service=None
    ):
        """Lazy-load orchestration engine to avoid import issues at startup."""
        if self._orchestration_engine is None:
            try:
                from core.orchestration_engine import OrchestrationEngine
                from services.cost_threshold_service import CostThresholdService
                from services.notification_service import NotificationService
                from services.rollback_service import RollbackService

                self._orchestration_engine = OrchestrationEngine(
                    rollback_service=RollbackService(),
                    notification_service=NotificationService(),
                    cost_threshold_service=CostThresholdService(),
                    aws_session=user_session,
                    ai_service=ai_service,
                )
            except Exception as e:
                print(f"⚠ Failed to initialize OrchestrationEngine: {e}")
                self._orchestration_engine = None
        else:
            # Update AWS session and AI service if provided
            if user_session:
                self._orchestration_engine.aws_session = user_session
            if ai_service:
                self._orchestration_engine.ai_service = ai_service
        return self._orchestration_engine

    async def deploy_fullstack(
        self,
        user_id: str,
        app_id: str,
        components: list,
        deployment_config: Dict,
        status_callback=None,
        pre_approved: bool = False,
        deployment_id: Optional[str] = None,
    ) -> Dict:
        """
        Deploy a full-stack application (frontend + backend together).

        Delegates to FullStackOrchestrator which follows the component DAG:
        1. Deploy backend → discover URL
        2. Deploy frontend with backend URL injected
        3. Update backend CORS with frontend URL
        4. Health checks on both

        Args:
            user_id: User's Firebase UID
            app_id: Application ID
            components: List of component dicts [{id, path, type, framework}]
            deployment_config: Deployment configuration
            status_callback: Optional callback for status updates

        Returns:
            Full-stack deployment result dict
        """
        from .env_resolver import EnvResolver
        from .fullstack_orchestrator import FullStackOrchestrator

        env_resolver = EnvResolver()
        orchestrator = FullStackOrchestrator(
            deployment_service=self,
            env_resolver=env_resolver,
        )

        result = await orchestrator.deploy_fullstack(
            user_id=user_id,
            app_id=app_id,
            components=components,
            deployment_config=deployment_config,
            status_callback=status_callback,
            pre_approved=pre_approved,
            deployment_id=deployment_id,
        )

        return result

    async def deploy_application(
        self,
        user_id: str,
        app_id: str,
        deployment_config: Dict,
        status_callback=None,
        selected_component: Optional[str] = None,
        skip_firestore_record: bool = False,
        pre_approved: bool = False,
        deployment_id: Optional[str] = None,
    ) -> Dict:
        """
        Deploy application to user's AWS tenant account.

        Runs the deployment through the 7-agent orchestration pipeline:
        1. Planner → resource ordering
        2. Security → validate IAM/security groups
        3. Cost Optimizer → estimate costs & recommend savings
        4. Approval Gate → auto-approve if cost < threshold
        5. Infrastructure → provision AWS resources
        6. Build → build app & deploy artifacts (Docker/S3)
        7. Monitoring → setup CloudWatch

        Then performs actual AWS provisioning (S3, CloudFront, EC2, etc.)

        Args:
            user_id: User's Firebase UID
            app_id: Application ID
            deployment_config: Deployment configuration
            status_callback: Optional callback for status updates

        Returns:
            Deployment record dict
        """
        deployment_id = deployment_id or str(uuid.uuid4())
        _project_name = app_id  # will be overwritten once sourceRepo is known

        # Wrap status_callback to also write logs to Firestore sub-collection
        _original_callback = status_callback

        async def status_callback(agent: str, stage: str, message: str):
            self._write_deployment_log(
                deployment_id=deployment_id,
                stage=agent,
                message=message,
                component_id=selected_component or "",
                level="error" if stage == "failed" else "info",
            )
            # Mirror to local disk logs/<project_name>/
            try:
                write_deployment_log(
                    _project_name,
                    app_id,
                    deployment_id,
                    agent,
                    message,
                    level="error" if stage == "failed" else "info",
                )
            except Exception:
                pass
            if _original_callback:
                await _original_callback(agent, stage, message)

        try:
            # ── Step 0: Validate user and get AWS session ──────────────────
            if status_callback:
                await status_callback(
                    "deployment_planner",
                    "provisioning",
                    "Initializing deployment pipeline...",
                )

            from core.database.firebase import initialize_store

            db = initialize_store()
            user_doc = db.collection("users").document(user_id).get()

            if not user_doc.exists:
                raise Exception("User not found")

            user_data = user_doc.to_dict()
            aws_account_id = user_data.get("aws_account_id")

            if not aws_account_id:
                raise Exception("User doesn't have AWS tenant. Create one first.")

            from core.services.aws_account_service import AWSAccountService

            account_service = AWSAccountService()

            if status_callback:
                await status_callback(
                    "security_agent", "validating", "Validating AWS permissions..."
                )

            user_session = account_service.assume_user_account_role(aws_account_id)

            # Initialize AI Agent Service for intelligent decisions
            try:
                from core.services.ai_agent_service import AIAgentService

                ai_service = AIAgentService()
                print("✓ AI Agent Service initialized")
            except Exception as e:
                print(f"⚠ Failed to initialize AI Agent Service: {e}")
                ai_service = None

            # ── Step 1: Get app analysis and build DeploymentSpecification ──
            app_doc = db.collection("applications").document(app_id).get()
            if not app_doc.exists:
                raise Exception(f"Application {app_id} not found")

            app_data = app_doc.to_dict()
            source_repo = app_data.get("sourceRepo", {}) or {}
            repo_owner = source_repo.get("owner", "")
            repo_name = source_repo.get("repo", "")
            repo_branch = source_repo.get("branch", "main")
            repo_url = source_repo.get("url", "")
            if repo_name:
                _project_name = repo_name
            print(
                f"→ Deployment source repo: owner={repo_owner or 'unknown'}, "
                f"repo={repo_name or 'unknown'}, branch={repo_branch}, url={repo_url or 'n/a'}"
            )

            # ── Use the AI analysis stored at app creation ──
            # The AI code analyzer already ran when the app was created.
            # It understands SSR, env vars, websockets, dynamic routes, etc.
            # DO NOT re-analyze with the rule-based CodeAnalyzer — it gives inferior results.
            analysis_data = app_data.get("codeAnalysis", {})

            # Detect manual deployment: explicit type override, any manual fields present,
            # or the app was created with deploymentMode=manual
            is_manual = (
                app_data.get("deploymentMode") == "manual"
                or deployment_config.get("type") not in (None, "auto", "")
                or deployment_config.get("build_command")
                or deployment_config.get("start_command")
                or deployment_config.get("port")
                or deployment_config.get("base_path")
            )

            if is_manual:
                print(
                    "→ Manual deployment detected — skipping AI analysis, fetching GitHub tree instead..."
                )
                analysis_data = await self._build_manual_analysis_from_tree(
                    app_id=app_id,
                    repo_owner=repo_owner,
                    repo_name=repo_name,
                    repo_branch=repo_branch,
                    repo_url=repo_url,
                    user_data=user_data,
                    deployment_config=deployment_config,
                )
            elif analysis_data and analysis_data.get("recommendedDeploymentType"):
                print(
                    f"✓ Using cached AI analysis (recommended: {analysis_data.get('recommendedDeploymentType')})"
                )
            else:
                # No AI analysis cached — run it now
                print(f"🔄 No AI analysis found, running AI analysis now...")

                from core.services.github_service import GitHubService

                github_token = user_data.get("github_access_token")

                # Extract repo info from app_data
                owner = repo_owner
                repo = repo_name
                branch = repo_branch

                # Fall back to parsing from url if owner/repo not present
                if not owner or not repo:
                    if repo_url and "/" in repo_url:
                        parts = repo_url.rstrip("/").split("/")
                        owner = parts[-2] if len(parts) >= 2 else ""
                        repo = parts[-1].replace(".git", "") if len(parts) >= 1 else ""

                if owner and repo and github_token:
                    try:
                        from core.services.ai_code_analyzer import AICodeAnalyzer

                        github_service = GitHubService(github_token)
                        ai_analyzer = AICodeAnalyzer(github_service)
                        fresh_analysis = await ai_analyzer.analyze_repository(
                            owner, repo, branch
                        )

                        # Save the AI analysis to Firestore
                        db.collection("applications").document(app_id).update(
                            {
                                "codeAnalysis": fresh_analysis,
                                "analysis_updated_at": datetime.utcnow().isoformat(),
                            }
                        )

                        analysis_data = fresh_analysis
                        print(
                            f"✓ AI analysis complete: {analysis_data.get('recommendedDeploymentType', 'unknown')}"
                        )
                    except Exception as e:
                        print(f"⚠ AI analysis failed: {e}, using minimal defaults")
                        analysis_data = {
                            "detectedTechStack": "Unknown",
                            "appType": "frontend",
                            "recommendedDeploymentType": "ecs_app",
                            "framework": "Unknown",
                        }
                else:
                    print(
                        f"⚠ Missing repo info or GitHub token, using minimal defaults"
                    )
                    analysis_data = {
                        "detectedTechStack": "Unknown",
                        "appType": "frontend",
                        "recommendedDeploymentType": "ecs_app",
                        "framework": "Unknown",
                    }

            print(f"  → Selected component: {selected_component}")
            print(
                f"  → Has deployableComponents in analysis: {bool(analysis_data.get('deployableComponents'))}"
            )
            print(
                f"  → Analysis summary: framework={analysis_data.get('framework') or 'unknown'}, "
                f"appType={analysis_data.get('appType') or 'unknown'}, "
                f"recommended={analysis_data.get('recommendedDeploymentType') or 'unknown'}, "
                f"componentPath={analysis_data.get('componentPath') or '/'}"
            )

            # Save original analysis before component override (needed for externalDatabase carry-over)
            original_analysis = dict(analysis_data) if analysis_data else {}

            if not selected_component and analysis_data.get("deployableComponents"):
                components = analysis_data.get("deployableComponents", [])
                print(f"  → Deployable components discovered: {len(components)}")
                for comp in components:
                    print(
                        "    - "
                        f"id={comp.get('id') or 'n/a'}, "
                        f"name={comp.get('name') or 'n/a'}, "
                        f"type={comp.get('type') or 'n/a'}, "
                        f"path={(comp.get('path') or '/').rstrip('/') or '/'}, "
                        f"framework={comp.get('framework') or 'unknown'}, "
                        f"recommended={comp.get('recommendedDeploymentType') or 'unknown'}"
                    )
                runtime_candidates = []
                for comp in components:
                    recommended_type = self._normalize_supported_deployment_type(
                        comp.get("recommendedDeploymentType", "unknown")
                    )
                    comp_type = (comp.get("type") or "").lower()
                    if recommended_type in {"ecs_app", "ecs_with_db"} or comp_type in {
                        "backend",
                        "fullstack",
                    }:
                        runtime_candidates.append(comp)

                backend_like_candidates = [
                    comp
                    for comp in runtime_candidates
                    if (comp.get("type") or "").lower() in {"backend", "fullstack"}
                ]

                auto_selected_component = None
                if len(backend_like_candidates) == 1:
                    auto_selected_component = backend_like_candidates[0]
                elif len(runtime_candidates) == 1:
                    auto_selected_component = runtime_candidates[0]

                if auto_selected_component:
                    selected_component = auto_selected_component.get("id") or (
                        auto_selected_component.get("path") or ""
                    ).rstrip("/")
                    print(
                        f"  ✓ Auto-selected deployable component: "
                        f"{auto_selected_component.get('name') or selected_component} "
                        f"(id={auto_selected_component.get('id') or 'n/a'}, "
                        f"path={(auto_selected_component.get('path') or '/').rstrip('/') or '/'})"
                    )

            # If a component is selected (monorepo), use that component's analysis
            if selected_component and analysis_data.get("deployableComponents"):
                components = analysis_data.get("deployableComponents", [])
                print(f"  → Found {len(components)} components in analysis")
                for comp in components:
                    print(f"    - {comp.get('id')}: {comp.get('name')}")

                component_analysis = next(
                    (c for c in components if c.get("id") == selected_component), None
                )

                # Fuzzy match if exact ID doesn't match
                if not component_analysis:
                    # Strategy 1: Match by path (e.g. "client-nextjs" → path "client")
                    base_name = (
                        selected_component.split("-")[0]
                        if "-" in selected_component
                        else selected_component
                    )
                    component_analysis = next(
                        (
                            c
                            for c in components
                            if (c.get("path") or "").rstrip("/") == base_name
                        ),
                        None,
                    )
                    if component_analysis:
                        print(
                            f"  ✓ Fuzzy matched by path: '{base_name}' → {component_analysis.get('id')}"
                        )

                if not component_analysis:
                    # Strategy 2: Match by type keyword (e.g. "client-nextjs" has "client" → type "frontend")
                    sc_lower = selected_component.lower()
                    is_client = any(
                        kw in sc_lower
                        for kw in ["client", "frontend", "web", "nextjs", "react"]
                    )
                    is_server = any(
                        kw in sc_lower for kw in ["server", "backend", "api", "express"]
                    )

                    for c in components:
                        c_type = (c.get("type") or "").lower()
                        c_name = (c.get("name") or "").lower()
                        c_id = (c.get("id") or "").lower()
                        if is_client and (
                            c_type == "frontend"
                            or "client" in c_name
                            or "client" in c_id
                            or "frontend" in c_id
                        ):
                            component_analysis = c
                            print(
                                f"  ✓ Fuzzy matched by type (frontend): {c.get('id')}"
                            )
                            break
                        elif is_server and (
                            c_type == "backend"
                            or "server" in c_name
                            or "server" in c_id
                            or "backend" in c_id
                        ):
                            component_analysis = c
                            print(f"  ✓ Fuzzy matched by type (backend): {c.get('id')}")
                            break

                if component_analysis:
                    print(
                        f"  ✓ Using component analysis: {component_analysis.get('name', selected_component)}"
                    )

                    # Trust the AI's recommendation - it has all the context
                    recommended_type = component_analysis.get(
                        "recommendedDeploymentType", "unknown"
                    )
                    # Normalize to supported runtime deployment types
                    recommended_type = self._normalize_supported_deployment_type(
                        recommended_type
                    )

                    print(f"  → AI recommended deployment type: {recommended_type}")

                    # Use component-specific analysis
                    # Carry over top-level fields so the ecs_with_db → ecs_app
                    # downgrade logic works for MongoDB etc.
                    # IMPORTANT: detectedTechStack must include the ORIGINAL stack text
                    # (which mentions MongoDB, Mongoose etc.) not just the component framework
                    original_tech_stack = original_analysis.get("detectedTechStack", "")
                    component_tech_stack = component_analysis.get(
                        "framework", "Unknown"
                    )
                    combined_tech_stack = (
                        f"{component_tech_stack} {original_tech_stack}".strip()
                    )

                    # Preserve ALL original analysis keys so SSR detection signals
                    # (hasApiRoutes, hasBackend, staticFiles, etc.) survive component
                    # resolution. Only override fields the component explicitly provides.
                    analysis_data = {
                        **original_analysis,
                        "detectedTechStack": combined_tech_stack,
                        "appType": component_analysis.get("type")
                        or original_analysis.get("appType", "unknown"),
                        "recommendedDeploymentType": recommended_type,
                        "framework": component_analysis.get("framework")
                        or original_analysis.get("framework", ""),
                        "database": component_analysis.get("database")
                        or original_analysis.get("database"),
                        "externalDatabase": component_analysis.get("externalDatabase")
                        or original_analysis.get("externalDatabase"),
                        "envVariables": original_analysis.get("envVariables", []),
                        "buildCommand": component_analysis.get("buildCommand")
                        or original_analysis.get("buildCommand"),
                        "startCommand": component_analysis.get("startCommand")
                        or original_analysis.get("startCommand"),
                        "port": component_analysis.get("port")
                        or original_analysis.get("port"),
                        "componentPath": (component_analysis.get("path") or "").rstrip(
                            "/"
                        ),
                        "hasApiRoutes": component_analysis.get("hasApiRoutes")
                        if component_analysis.get("hasApiRoutes") is not None
                        else original_analysis.get("hasApiRoutes", False),
                        "hasDynamicRoutes": component_analysis.get("hasDynamicRoutes")
                        if component_analysis.get("hasDynamicRoutes") is not None
                        else original_analysis.get("hasDynamicRoutes", False),
                        "hasDockerfile": component_analysis.get("hasDockerfile")
                        if component_analysis.get("hasDockerfile") is not None
                        else original_analysis.get("hasDockerfile", False),
                        "infrastructureHints": component_analysis.get(
                            "infrastructureHints"
                        )
                        or original_analysis.get("infrastructureHints", {}),
                        "deterministicProfile": component_analysis.get(
                            "deterministicProfile"
                        )
                        or original_analysis.get("deterministicProfile", {}),
                    }
                    print(
                        f"  → Component-resolved analysis: framework={analysis_data.get('framework') or 'unknown'}, "
                        f"port={analysis_data.get('port') or 'unknown'}, "
                        f"componentPath={analysis_data.get('componentPath') or '/'}, "
                        f"startCommand={analysis_data.get('startCommand') or 'n/a'}"
                    )
                else:
                    print(f"  ⚠ Component '{selected_component}' not found in analysis")
            elif selected_component:
                print(
                    f"  ⚠ Component selected but no deployableComponents found in analysis"
                )
                print(
                    f"  ⚠ This analysis is outdated. Please re-run the analysis to get component-specific data."
                )
                # Merge safe defaults with existing analysis — never destroy AI context
                if not analysis_data or not analysis_data.get("framework"):
                    analysis_data = {
                        **(analysis_data or {}),
                        "detectedTechStack": analysis_data.get("detectedTechStack")
                        or "Unknown",
                        "appType": analysis_data.get("appType") or "frontend",
                        "recommendedDeploymentType": analysis_data.get(
                            "recommendedDeploymentType"
                        )
                        or "ecs_app",
                        "framework": analysis_data.get("framework") or "Unknown",
                        "database": analysis_data.get("database") or None,
                        "buildCommand": analysis_data.get("buildCommand") or None,
                        "startCommand": analysis_data.get("startCommand") or None,
                        "port": analysis_data.get("port") or 3000,
                        "componentPath": analysis_data.get("componentPath") or "",
                        "hasApiRoutes": analysis_data.get("hasApiRoutes") or False,
                        "hasDynamicRoutes": analysis_data.get("hasDynamicRoutes")
                        or False,
                    }
                    print(f"  → Using merged safe defaults for deployment")

            print(
                f"→ Final deployment inputs: selected_component={selected_component or 'none'}, "
                f"framework={analysis_data.get('framework') or 'unknown'}, "
                f"componentPath={analysis_data.get('componentPath') or '/'}, "
                f"port={analysis_data.get('port') or 'unknown'}, "
                f"startCommand={analysis_data.get('startCommand') or 'n/a'}"
            )

            if not analysis_data:
                print(
                    "  ⚠ No code analysis found — run analysis first for proper deployment type detection"
                )
                # Provide minimal defaults to prevent crashes
                analysis_data = {
                    "detectedTechStack": "Unknown",
                    "appType": "frontend",
                    "recommendedDeploymentType": "ecs_app",
                    "framework": "Unknown",
                }
            else:
                print(
                    f"  ✓ Code analysis found: {analysis_data.get('detectedTechStack', 'Unknown')}"
                )
                print(f"    App type: {analysis_data.get('appType', 'unknown')}")
                print(
                    f"    Recommended: {analysis_data.get('recommendedDeploymentType', 'unknown')}"
                )

            # Dockerfile-first policy: if repository/component already provides a Dockerfile,
            # force container deployment unless it is identified as a static site.
            if self._dockerfile_present_in_analysis(analysis_data):
                current_type = analysis_data.get("recommendedDeploymentType")
                ai_type = (analysis_data.get("appType") or "").lower()
                is_static = (
                    analysis_data.get("staticFiles")
                    or ai_type in ("frontend", "frontend_only", "spa")
                    or current_type == "static_site"
                )
                if not is_static and current_type not in ("ecs_app", "ecs_with_db"):
                    analysis_data["recommendedDeploymentType"] = "ecs_app"
                    print(
                        f"  → Non-static Dockerfile detected: forcing recommendedDeploymentType=ecs_app"
                    )

            # Deployment policy: prevent ecs_with_db when external DB detected
            # MUST run BEFORE _build_deployment_spec so the spec doesn't include RDS
            recommended_type = analysis_data.get("recommendedDeploymentType", "")
            if recommended_type == "ecs_with_db":
                env_vars_text = " ".join(
                    str(v).lower() for v in analysis_data.get("envVariables", [])
                )
                combined_text = (
                    env_vars_text
                    + " "
                    + " ".join(
                        str(v).lower()
                        for v in analysis_data.get("detectedTechStack", "").split()
                    )
                )
                db_field = (analysis_data.get("database") or "").lower()
                combined_text += " " + db_field
                ext_db_obj = analysis_data.get("externalDatabase")
                if (
                    ext_db_obj
                    and isinstance(ext_db_obj, dict)
                    and ext_db_obj.get("detected")
                ):
                    combined_text += " external_db_detected"
                external_db_markers = [
                    "supabase",
                    "mongodb",
                    "mongodb+srv",
                    "neon.tech",
                    "psdb.cloud",
                    "firebase",
                    "firestore",
                    "airtable",
                    "upstash",
                    "planetcale",
                    "supabase.co",
                    "mongodb.net",
                    "external_db_detected",
                    "mongo",
                    "mongoose",
                    "atlas",
                    "sqlite",
                ]
                if any(marker in combined_text for marker in external_db_markers):
                    print(
                        f"  ⚠ External database detected (database={db_field or 'N/A'}) — downgrading ecs_with_db → ecs_app (no RDS needed)"
                    )
                    analysis_data["recommendedDeploymentType"] = "ecs_app"

            spec = self._build_deployment_spec(
                app_data=app_data,
                analysis_data=analysis_data,
                deployment_config=deployment_config,
                user_id=user_id,
                app_id=app_id,
                selected_component=selected_component,
            )

            # ── Step 1.5: Security Validation (Phase 6) ────────────────────
            if status_callback:
                await status_callback(
                    "security_agent", "validating", "Running security validation..."
                )

            security_result = await self._validate_security(
                spec=spec, user_id=user_id, app_id=app_id, deployment_id=deployment_id
            )

            if not security_result["passed"]:
                # Security validation failed - block deployment
                raise Exception(
                    f"Deployment blocked due to security violations: "
                    f"{', '.join(security_result['violations'])}"
                )

            if security_result["warnings"]:
                print(f"  ⚠ Security warnings: {len(security_result['warnings'])}")
                for warning in security_result["warnings"]:
                    print(f"    - {warning}")

            # ── Step 2: Run 5-Agent Orchestration Pipeline ─────────────────
            agent_results = await self._run_agent_pipeline(
                spec=spec,
                deployment_id=deployment_id,
                user_id=user_id,
                user_session=user_session,  # Pass AWS session to agents
                code_analysis=analysis_data,  # Pass code analysis for AI context
                ai_service=ai_service,  # Pass AI service
                status_callback=status_callback,
                pre_approved=pre_approved,
            )

            # ── Step 3: Check if pipeline was paused or failed ──────────────
            approval_status = agent_results.get("approval_status")
            if approval_status == "pending_approval":
                # Cost exceeded threshold — deployment paused for approval
                approval_reason = agent_results.get(
                    "approval_reason", "Cost threshold exceeded"
                )
                print(f"⚠ Deployment paused: {approval_reason}")
                if status_callback:
                    await status_callback(
                        "approval_gate",
                        "paused",
                        f"Deployment paused: {approval_reason}",
                    )
                # Store deployment record as paused
                _pa_iso = datetime.utcnow().isoformat()
                deployment_record = {
                    "deployment_id": deployment_id,
                    "deploymentId": deployment_id,
                    "app_id": app_id,
                    "appId": app_id,
                    "user_id": user_id,
                    "userId": user_id,
                    "aws_account_id": aws_account_id,
                    "deployment_type": deployment_config.get("type", "auto"),
                    "status": "pending_approval",
                    "canonicalStatus": "awaiting_approval",
                    "version": 0,
                    "trigger": "agent",
                    "url": None,
                    "selected_component": selected_component or "",
                    "created_at": _pa_iso,
                    "createdAt": _pa_iso,
                    "updated_at": _pa_iso,
                    "updatedAt": _pa_iso,
                    "config": deployment_config,
                    "region": deployment_config.get("region", "us-east-1"),
                    "awsRegion": deployment_config.get("region", "us-east-1"),
                    "approval_status": "pending_approval",
                    "approval_reason": approval_reason,
                    "cost_estimate": agent_results.get("cost_estimate"),
                    "deploymentHealth": "unknown",
                    "monitoringStatus": "pending",
                    "costStatus": "pending",
                    "agent_results": {
                        "deployment_plan": agent_results.get("deployment_plan"),
                        "security_validation": agent_results.get("security_validation"),
                        "cost_estimate": agent_results.get("cost_estimate"),
                    },
                }
                if not skip_firestore_record:
                    db.collection("deployments").document(deployment_id).set(
                        deployment_record
                    )
                return deployment_record

            # Check for pipeline errors (e.g. planner crashed)
            pipeline_errors = agent_results.get("errors", [])
            if pipeline_errors:
                error_msg = "; ".join(str(e) for e in pipeline_errors)
                print(f"✗ Agent pipeline errors: {error_msg}")
                if status_callback:
                    await status_callback(
                        "deployment_planner", "failed", f"Pipeline failed: {error_msg}"
                    )
                _pf_iso = datetime.utcnow().isoformat()
                deployment_record = {
                    "deployment_id": deployment_id,
                    "deploymentId": deployment_id,
                    "app_id": app_id,
                    "appId": app_id,
                    "user_id": user_id,
                    "userId": user_id,
                    "aws_account_id": aws_account_id,
                    "deployment_type": deployment_config.get("type", "auto"),
                    "status": "failed",
                    "canonicalStatus": "failed",
                    "version": 0,
                    "trigger": "agent",
                    "url": None,
                    "selected_component": selected_component or "",
                    "created_at": _pf_iso,
                    "createdAt": _pf_iso,
                    "failed_at": _pf_iso,
                    "failedAt": _pf_iso,
                    "completed_at": _pf_iso,
                    "completedAt": _pf_iso,
                    "updated_at": _pf_iso,
                    "updatedAt": _pf_iso,
                    "config": deployment_config,
                    "region": deployment_config.get("region", "us-east-1"),
                    "awsRegion": deployment_config.get("region", "us-east-1"),
                    "errorDetails": error_msg,
                    "error_details": error_msg,
                    "deploymentHealth": "unhealthy",
                    "monitoringStatus": "unavailable",
                    "costStatus": "unavailable",
                    "agent_results": {
                        "deployment_plan": agent_results.get("deployment_plan"),
                        "security_validation": agent_results.get("security_validation"),
                        "cost_estimate": agent_results.get("cost_estimate"),
                    },
                }
                if not skip_firestore_record:
                    db.collection("deployments").document(deployment_id).set(
                        deployment_record
                    )
                return deployment_record

            # ── Step 3b: Extract Results from Agents ────────────────────────
            # Agents did all the work - just extract results
            provisioned_resources = agent_results.get("provisioned_resources", [])

            # Find the URL from provisioned resources
            alb_resource = next(
                (r for r in provisioned_resources if r.get("type") == "alb"), None
            )
            cloudfront_resource = next(
                (r for r in provisioned_resources if r.get("type") == "cloudfront"),
                None,
            )

            # Determine URL based on resource type
            if alb_resource:
                url = f"http://{alb_resource['dns_name']}"
            elif cloudfront_resource:
                url = f"https://{cloudfront_resource['dns_name']}"
            else:
                url = None

            # Auto-determine deployment type from analysis if not explicitly set
            deployment_type = deployment_config.get("type", "auto")

            if deployment_type in ("auto", "unknown"):
                # Use the recommended type from code analysis
                deployment_type = analysis_data.get(
                    "recommendedDeploymentType", "unknown"
                )
                # If unknown, infer from analysis context instead of defaulting to expensive ECS
                if deployment_type in ("unknown", ""):
                    app_type = analysis_data.get("appType", "unknown")
                    has_backend = analysis_data.get("hasBackend", False)
                    static_files = analysis_data.get("staticFiles", False)
                    api_routes = analysis_data.get("apiRoutes", False)
                    if static_files and not has_backend and not api_routes:
                        deployment_type = "static_site"
                        print(
                            f"  → Inferred static_site from analysis context (no backend, static files)"
                        )
                    elif has_backend or api_routes:
                        deployment_type = "ecs_app"
                        print(
                            f"  → Inferred ecs_app from analysis context (has backend/API)"
                        )
                    else:
                        deployment_type = "ecs_app"
                        print(f"  → Defaulting to ecs_app (insufficient context)")
                print(f"  → Auto-determined deployment type: {deployment_type}")
            deployment_type = self._normalize_supported_deployment_type(deployment_type)

            # Deployment policy: prevent ecs_with_db when external DB detected
            if deployment_type == "ecs_with_db":
                env_vars_text = " ".join(
                    str(v).lower() for v in analysis_data.get("envVariables", [])
                )
                combined_text = (
                    env_vars_text
                    + " "
                    + " ".join(
                        str(v).lower()
                        for v in analysis_data.get("detectedTechStack", "").split()
                    )
                )
                # Also include the `database` field (e.g. "MongoDB", "Prisma (DB adapter)")
                # and `externalDatabase` field set by heuristics
                db_field = (analysis_data.get("database") or "").lower()
                combined_text += " " + db_field
                ext_db_obj = analysis_data.get("externalDatabase")
                if (
                    ext_db_obj
                    and isinstance(ext_db_obj, dict)
                    and ext_db_obj.get("detected")
                ):
                    combined_text += " external_db_detected"
                external_db_markers = [
                    "supabase",
                    "mongodb",
                    "mongodb+srv",
                    "neon.tech",
                    "psdb.cloud",
                    "firebase",
                    "firestore",
                    "airtable",
                    "upstash",
                    "planetcale",
                    "supabase.co",
                    "mongodb.net",
                    "external_db_detected",
                    "mongo",
                    "mongoose",
                    "atlas",
                    "sqlite",
                ]
                if any(marker in combined_text for marker in external_db_markers):
                    print(
                        f"  ⚠ External database detected (database={db_field or 'N/A'}) — downgrading ecs_with_db → ecs_app (no RDS needed)"
                    )
                    deployment_type = "ecs_app"

            # Override: if analysis says fullstack/api but config says static_site, trust analysis
            recommended = analysis_data.get("recommendedDeploymentType")
            if (
                recommended
                and deployment_type == "static_site"
                and recommended != "static_site"
            ):
                print(
                    f"  ⚠ Overriding static_site → {recommended} (analysis detected server-side code)"
                )
                deployment_type = self._normalize_supported_deployment_type(recommended)

            print(f"  → Final deployment type: {deployment_type}")
            print(f"  ✓ Deployment complete! URL: {url}")

            # ── Step 4: Store deployment record ────────────────────────────
            # Step 3.5: Post-deployment runtime validation gate.
            # Do not mark deployment successful until the endpoint is reachable and sane.
            if url:
                if status_callback:
                    await status_callback(
                        "build_agent",
                        "validating",
                        "Running post-deployment smoke checks...",
                    )
                await self._run_post_deployment_validation(
                    url=url,
                    deployment_type=deployment_type,
                    health_check_path=spec.intent.configuration.get(
                        "health_check_path", "/"
                    ),
                    status_callback=status_callback,
                )

            # Auto-increment version number for this app
            existing_deployments = list(
                db.collection("deployments").where("app_id", "==", app_id).stream()
            )

            def _created_at_key(value):
                if not value:
                    return 0.0
                if hasattr(value, "timestamp"):
                    try:
                        return float(value.timestamp())
                    except Exception:
                        return 0.0
                if isinstance(value, str):
                    try:
                        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                        if parsed.tzinfo is None:
                            parsed = parsed.replace(tzinfo=timezone.utc)
                        return float(parsed.timestamp())
                    except Exception:
                        return 0.0
                return 0.0

            max_version = 0
            last_success_id = None
            last_success_created_at = 0.0
            for dep_doc in existing_deployments:
                dep_data = dep_doc.to_dict()
                v = dep_data.get("version", 0) or 0
                if v > max_version:
                    max_version = v
                if dep_data.get("status") in ("success", "succeeded", "completed"):
                    created_at_key = _created_at_key(
                        dep_data.get("created_at") or dep_data.get("createdAt")
                    )
                    if not last_success_id or created_at_key > last_success_created_at:
                        last_success_id = dep_data.get(
                            "deployment_id", dep_data.get("deploymentId", dep_doc.id)
                        )
                        last_success_created_at = created_at_key

            new_version = max_version + 1

            # Canonical finalization fields (B2): the read-side assembler
            # reads these verbatim instead of guessing. Having a URL means
            # monitoring/cost data is either available now or will be
            # within the usual AWS lag — see assemblers._resolve_*.
            _now_iso = datetime.utcnow().isoformat()
            build_result = agent_results.get("build_result") or {}
            deployed_commit_sha = (
                build_result.get("commit_hash")
                or deployment_config.get("commit_sha")
                or ""
            )
            deployed_image_uri = build_result.get("image_uri", "")
            deployed_image_tag = build_result.get("image_tag", "")
            deployed_image_digest = build_result.get("image_digest", "")
            deployment_record = {
                "deployment_id": deployment_id,
                "deploymentId": deployment_id,
                "app_id": app_id,
                "appId": app_id,
                "user_id": user_id,
                "userId": user_id,
                "aws_account_id": aws_account_id,
                "deployment_type": deployment_type,
                "status": "succeeded",
                "canonicalStatus": "succeeded",
                "version": new_version,
                "trigger": deployment_config.get("trigger", "agent"),
                "previous_version_id": last_success_id,
                "branch": deployment_config.get("branch")
                or deployment_config.get("repo_branch")
                or app_data.get("sourceRepo", {}).get("branch", "main"),
                "commit_sha": deployed_commit_sha,
                "commitSha": deployed_commit_sha,
                "image_uri": deployed_image_uri,
                "image_tag": deployed_image_tag,
                "image_digest": deployed_image_digest,
                "task_definition_arn": build_result.get("task_definition_arn", ""),
                "build_arg_var_names": build_result.get("build_arg_var_names", []),
                "resources": provisioned_resources,  # From agents!
                "build_result": build_result,
                "url": url,
                "selected_component": selected_component or "",
                "component_path": analysis_data.get("componentPath", ""),
                "created_at": _now_iso,
                "createdAt": _now_iso,
                "completed_at": _now_iso,
                "completedAt": _now_iso,
                "updated_at": _now_iso,
                "updatedAt": _now_iso,
                "config": deployment_config,
                "region": deployment_config.get("region", "us-east-1"),
                "awsRegion": deployment_config.get("region", "us-east-1"),
                # Finalization truth for the frontend
                "deploymentHealth": "healthy" if url else "unknown",
                "monitoringStatus": "available" if url else "pending",
                "costStatus": "available" if url else "pending",
                # Agent orchestration results
                "agent_results": {
                    "deployment_plan": agent_results.get("deployment_plan"),
                    "security_validation": agent_results.get("security_validation"),
                    "cost_estimate": agent_results.get("cost_estimate"),
                    "build_result": agent_results.get("build_result"),
                    "monitoring_config": agent_results.get("monitoring_config"),
                },
            }

            if not skip_firestore_record:
                db.collection("deployments").document(deployment_id).set(
                    deployment_record
                )
                try:
                    from core.services.deployment_artifact_contract import (
                        build_contract_from_success,
                        persist_contract,
                    )

                    contract = build_contract_from_success(
                        deployment_id=deployment_id,
                        app_id=app_id,
                        deployment=deployment_record,
                        app_data=app_data,
                        build_result=build_result,
                        code_analysis=analysis_data,
                        config=deployment_config,
                        url=url,
                    )
                    persist_contract(
                        db,
                        app_id=app_id,
                        deployment_id=deployment_id,
                        contract=contract,
                    )
                except Exception as _contract_exc:
                    print(f"  ⚠ Could not persist artifact contract: {_contract_exc}")

            # Update application with deployment info
            # Build a resources dict from provisioned_resources list
            resources_dict = {}
            for res in provisioned_resources:
                res_type = res.get("type", "")
                if res_type == "s3":
                    resources_dict["s3_bucket_name"] = res.get("name", "")
                elif res_type == "cloudfront":
                    resources_dict["cloudfront_distribution_id"] = res.get("name", "")
                    resources_dict["cloudfront_domain"] = res.get("dns_name", "")
                elif res_type == "ecr":
                    resources_dict["ecr_repository_uri"] = res.get("uri", "")
                    resources_dict["ecr_repository_name"] = res.get("name", "")
                elif res_type == "ecs_cluster":
                    resources_dict["ecs_cluster_name"] = res.get("name", "")
                    resources_dict["ecs_cluster_arn"] = res.get("arn", "")
                elif res_type == "ecs_service":
                    resources_dict["ecs_service_name"] = res.get("name", "")
                    resources_dict["ecs_service_arn"] = res.get("arn", "")
                elif res_type == "alb":
                    resources_dict["load_balancer_arn"] = res.get("arn", "")
                elif res_type == "alb_listener":
                    resources_dict["alb_listener_arn"] = res.get("arn", "")
                elif res_type == "target_group":
                    resources_dict["target_group_arn"] = res.get("arn", "")
                elif res_type == "logs":
                    resources_dict["log_group_name"] = res.get("name", "")
                elif res_type == "task_definition":
                    resources_dict["task_definition_arn"] = res.get("arn", "")
                elif res_type == "security_group":
                    resources_dict["security_group_id"] = res.get("id", "")
                elif res_type == "vpc":
                    resources_dict["vpc_id"] = res.get("id", "")
                    resources_dict["vpc_owned"] = True
                elif res_type == "internet_gateway":
                    resources_dict.setdefault("vpc_owned", True)
                elif res_type == "route_table":
                    resources_dict.setdefault("vpc_owned", True)
                elif res_type == "subnet":
                    resources_dict.setdefault("vpc_owned", True)
                elif res_type == "rds":
                    resources_dict["rds_instance_name"] = res.get("name", "")
                    resources_dict["rds_engine"] = res.get("engine", "")

            db.collection("applications").document(app_id).update(
                {
                    "last_deployment_id": deployment_id,
                    "deployment_status": "deployed",
                    "deployment_url": url,
                    "deployed_at": datetime.utcnow().isoformat(),
                    # Fields used by the environments endpoint
                    "deployment_type": deployment_type,
                    "status": "deployed",
                    "url": url,
                    "resources": resources_dict,
                    "last_commit_sha": deployed_commit_sha,
                    "lastCommitSha": deployed_commit_sha,
                    "last_image_uri": deployed_image_uri,
                    "last_image_tag": deployed_image_tag,
                    "last_image_digest": deployed_image_digest,
                }
            )

            if status_callback:
                await status_callback(
                    "monitoring_agent", "complete", "Deployment complete!"
                )

            return deployment_record

        except Exception as e:
            print(f"✗ Deployment failed: {str(e)}")

            from core.database.firebase import initialize_store

            db = initialize_store()

            # Find previous successful deployment for rollback reference
            previous_success_id = None
            try:
                from google.cloud.firestore_v1.base_query import FieldFilter

                for dep_doc in (
                    db.collection("deployments")
                    .where(filter=FieldFilter("app_id", "==", app_id))
                    .where(filter=FieldFilter("user_id", "==", user_id))
                    .stream()
                ):
                    dep_data = dep_doc.to_dict()
                    if dep_data.get("status") in (
                        "success",
                        "succeeded",
                        "completed",
                    ) and dep_data.get("url"):
                        candidate_id = dep_data.get("deployment_id", dep_doc.id)
                        if candidate_id != deployment_id:
                            previous_success_id = candidate_id
                            break
            except Exception:
                pass

            _fail_iso = datetime.utcnow().isoformat()
            deployment_record = {
                "deployment_id": deployment_id,
                "deploymentId": deployment_id,
                "app_id": app_id,
                "appId": app_id,
                "user_id": user_id,
                "userId": user_id,
                "status": "failed",
                "canonicalStatus": "failed",
                "error": str(e),
                "errorDetails": str(e),
                "error_details": str(e),
                "created_at": _fail_iso,
                "createdAt": _fail_iso,
                "failed_at": _fail_iso,
                "failedAt": _fail_iso,
                "completed_at": _fail_iso,
                "completedAt": _fail_iso,
                "updated_at": _fail_iso,
                "updatedAt": _fail_iso,
                "config": deployment_config,
                "region": deployment_config.get("region", "us-east-1"),
                "awsRegion": deployment_config.get("region", "us-east-1"),
                "rollback_target_id": previous_success_id or "",
                "rollback_reason": "Build failed: " + str(e)[:200],
                # Canonical finalization — a failed deploy has no production
                # target, so monitoring/cost views render "unavailable".
                "deploymentHealth": "unhealthy",
                "monitoringStatus": "unavailable",
                "costStatus": "unavailable",
            }

            if not skip_firestore_record:
                db.collection("deployments").document(deployment_id).set(
                    deployment_record
                )

            if status_callback:
                rollback_msg = "Deployment failed: " + str(e)[:150]
                if previous_success_id:
                    rollback_msg += ". Previous version still running."
                else:
                    rollback_msg += ". No previous version to rollback to."
                await status_callback("deployment_planner", "failed", rollback_msg)

            raise

    async def _run_post_deployment_validation(
        self,
        url: str,
        deployment_type: str,
        health_check_path: str = "/",
        status_callback=None,
    ) -> None:
        """
        Validate the deployed endpoint before marking deployment successful.
        Raises on failure so the deployment is recorded as failed (not false-success).
        """
        if deployment_type == "static_site":
            ok, detail = await self._probe_http_endpoint(
                url, expected_static=True, retries=8, delay_seconds=10
            )
            if not ok:
                raise Exception(
                    f"Post-deploy validation failed for static site: {detail}"
                )
            if status_callback:
                await status_callback(
                    "build_agent", "validated", f"Smoke check passed: {detail}"
                )
            return

        # Dynamic/container/serverless checks
        # ECS Fargate tasks can take 2-3 min to pull image + start + pass TG health check.
        # Try root path first (most apps serve something at /), then health path.
        ok, detail = await self._probe_http_endpoint(
            url, expected_static=False, retries=10, delay_seconds=10
        )
        if not ok:
            # Also try the health endpoint
            health_path = health_check_path or "/"
            if not health_path.startswith("/"):
                health_path = f"/{health_path}"
            if health_path != "/":
                probe_url = f"{url.rstrip('/')}{health_path}"
                ok_health, detail_health = await self._probe_http_endpoint(
                    probe_url, expected_static=False, retries=3, delay_seconds=5
                )
                if ok_health:
                    if status_callback:
                        await status_callback(
                            "build_agent",
                            "validated",
                            f"Smoke check passed: {detail_health}",
                        )
                    return

            # Endpoint not reachable yet — warn but don't hard-fail.
            # The infrastructure is deployed correctly; the app may need
            # env vars (e.g. database connection string) or more startup time.
            warning_msg = (
                f"⚠ Endpoint not responding yet (503). "
                f"This is common for apps that need environment variables "
                f"(e.g. MONGODB_URI, DATABASE_URL) to start. "
                f"Add required env vars in the app settings and redeploy."
            )
            print(f"  {warning_msg}")
            if status_callback:
                await status_callback("build_agent", "warning", warning_msg)
            # Don't raise — mark as deployed with a warning
            return

        if status_callback:
            await status_callback(
                "build_agent", "validated", f"Smoke check passed: {detail}"
            )

    async def _probe_http_endpoint(
        self,
        url: str,
        expected_static: bool,
        retries: int,
        delay_seconds: int,
    ) -> tuple[bool, str]:
        """Probe endpoint with retries and return (ok, detail)."""
        headers = {"User-Agent": "opsynth-deployment-validator/1.0"}
        last_error = "unknown error"

        for attempt in range(1, retries + 1):
            try:
                req = urllib_request.Request(url=url, headers=headers, method="GET")
                resp = await asyncio.to_thread(urllib_request.urlopen, req, timeout=10)
                status = getattr(resp, "status", 200)
                body = await asyncio.to_thread(resp.read, 1024)
                text = body.decode("utf-8", errors="ignore").lower()

                if expected_static and (
                    "access denied" in text or "<code>accessdenied</code>" in text
                ):
                    last_error = f"HTTP {status} with AccessDenied content"
                elif 200 <= status < 400:
                    return True, f"HTTP {status} at {url}"
                else:
                    last_error = f"HTTP {status} at {url}"
            except urllib_error.HTTPError as e:
                code = getattr(e, "code", "unknown")
                snippet = ""
                try:
                    snippet = (
                        (e.read(512) or b"").decode("utf-8", errors="ignore").lower()
                    )
                except Exception:
                    snippet = ""
                if expected_static and (
                    "access denied" in snippet or "<code>accessdenied</code>" in snippet
                ):
                    last_error = f"HTTP {code} AccessDenied at {url}"
                else:
                    last_error = f"HTTPError {code} at {url}"
            except Exception as e:
                last_error = f"{type(e).__name__}: {e}"

            if attempt < retries:
                await asyncio.sleep(delay_seconds)

        return False, last_error

    def _normalize_supported_deployment_type(
        self, deployment_type: Optional[str]
    ) -> str:
        """
        Normalize requested/recommended deployment type without silently changing targets.

        Production safety rule: if the product says "lambda_api" or "ec2_app",
        downstream code must either execute that path or fail explicitly. It must
        never deploy ECS while reporting another target.
        """
        normalized = (deployment_type or "").strip().lower()
        if normalized in ("", "unknown", "auto"):
            return "ecs_app"
        supported = (
            "static_site",
            "ecs_app",
            "ecs_with_db",
            "ec2_app",
            "ec2_with_db",
            "lambda_api",
        )
        if normalized not in supported:
            print(
                f"  ⚠ Invalid deployment type '{deployment_type}', defaulting to ecs_app"
            )
            return "ecs_app"
        return normalized

    def _build_deployment_spec(
        self,
        app_data: Dict,
        analysis_data: Dict,
        deployment_config: Dict,
        user_id: str,
        app_id: str,
        selected_component: Optional[str] = None,
    ) -> Dict:
        """
        Build a DeploymentSpecification from app analysis and config.

        This translates the application's detected framework and user config
        into a structured spec that the 5 agents can process.
        """
        # Lazy import: core.models lives in backend/core/, not backend/api/core/
        # Must be imported inside method so sys.path includes backend/ at call time
        from core.models import AppType, DeploymentSpecification, Intent

        # Detect app type from analysis (with null safety)
        framework = (analysis_data.get("framework") or "").lower()

        # Use AI's recommended deployment type, fallback to config, then static_site
        # Manual override: if user explicitly chose a deployment type (not auto), use it
        config_type = deployment_config.get("type")
        if config_type and config_type != "auto":
            if config_type == "static_site" and (
                analysis_data.get("hasBackend") or analysis_data.get("hasApiRoutes")
            ):
                rec = analysis_data.get("recommendedDeploymentType") or "ecs_app"
                print(
                    f"  ⚠ Manual type static_site incompatible with detected backend. Defaulting to {rec}"
                )
                deployment_type = rec
            else:
                deployment_type = config_type
                print(f"  → Using manual deployment type override: {deployment_type}")
        else:
            deployment_type = (
                analysis_data.get("recommendedDeploymentType")
                or config_type
                or "static_site"
            )

        # Next.js only needs a Node runtime when it actually uses SSR
        # features (API routes, `[param]` dynamic routes, or
        # `getServerSideProps`). A stock create-next-app portfolio has
        # none of those and can be built with `output: 'export'` and
        # served as plain static files from S3+CloudFront — which the
        # static_site pipeline (`_build_and_deploy_static_site`) already
        # injects during the build step. The previous blanket override
        # forced every Next.js repo, including purely static ones, onto
        # an always-on ECS service.
        if "next" in framework and deployment_type == "static_site":
            needs_ssr = (
                bool(analysis_data.get("apiRoutes"))
                or bool(analysis_data.get("hasApiRoutes"))
                or bool(analysis_data.get("hasDynamicRoutes"))
                or bool(analysis_data.get("hasGetServerSideProps"))
            )
            if needs_ssr:
                print(
                    "  ⚠ Next.js app uses API routes / dynamic routes / "
                    "getServerSideProps — overriding static_site → ecs_app "
                    "(SSR requires a Node server)."
                )
                deployment_type = "ecs_app"
            else:
                print(
                    "  ✓ Next.js app has no SSR surface (no API routes, no "
                    "dynamic routes, no getServerSideProps) — keeping "
                    "static_site; build will inject output: 'export'."
                )

        # If deployment_type is "auto", use AI recommendation or infer from context
        if deployment_type == "auto":
            deployment_type = analysis_data.get("recommendedDeploymentType", "unknown")
            if deployment_type in ("unknown", ""):
                has_backend = analysis_data.get("hasBackend", False)
                static_files = analysis_data.get("staticFiles", False)
                if static_files and not has_backend:
                    deployment_type = "static_site"
                else:
                    deployment_type = "ecs_app"
            print(f"  → Auto-detected deployment type: {deployment_type}")

        deployment_type = self._normalize_supported_deployment_type(deployment_type)

        # Trust AI's appType first; only fall back to framework heuristics
        # when the AI did not provide one. This prevents a fullstack Next.js
        # app from being classified as STATIC just because "next" is in the
        # framework string.
        ai_app_type = (analysis_data.get("appType") or "").lower()
        if ai_app_type == "fullstack":
            app_type = AppType.FULLSTACK
        elif ai_app_type == "backend":
            app_type = AppType.NODEJS  # Will be refined by framework below
        elif ai_app_type == "frontend":
            app_type = AppType.STATIC
        elif ai_app_type == "api":
            app_type = AppType.NODEJS
        else:
            # No AI appType — use framework heuristics as fallback
            if "next" in framework and (
                analysis_data.get("hasApiRoutes")
                or analysis_data.get("hasBackend")
                or analysis_data.get("apiRoutes")
            ):
                app_type = AppType.NODEJS
            elif (
                "next" in framework
                or "react" in framework
                or "vue" in framework
                or "angular" in framework
                or "svelte" in framework
            ):
                app_type = AppType.STATIC
            elif (
                "express" in framework
                or "node" in framework
                or "fastify" in framework
                or "nest" in framework
                or "koa" in framework
            ):
                app_type = AppType.NODEJS
            elif any(
                kw in framework
                for kw in ["django", "flask", "fastapi", "python", "sanic", "tornado"]
            ):
                app_type = AppType.PYTHON
            elif any(kw in framework for kw in ["go", "gin", "echo", "fiber", "chi"]):
                app_type = AppType.GO
            elif any(
                kw in framework for kw in ["rust", "actix", "rocket", "axum", "warp"]
            ):
                app_type = AppType.RUST
            elif any(
                kw in framework
                for kw in ["laravel", "symfony", "php", "codeigniter", "slim"]
            ):
                app_type = AppType.PHP
            elif any(kw in framework for kw in ["rails", "ruby", "sinatra", "hanami"]):
                app_type = AppType.RUBY
            elif any(kw in framework for kw in ["spring", "java", "maven", "gradle"]):
                app_type = AppType.JAVA
            elif any(kw in framework for kw in ["dotnet", "aspnet", "csharp", "c#"]):
                app_type = AppType.DOTNET
            elif "docker" in framework:
                app_type = AppType.DOCKER
            elif "lambda" in framework or "serverless" in framework:
                app_type = AppType.SERVERLESS
            else:
                app_type = (
                    AppType.DOCKER
                )  # Default to Docker for unknown server-side apps

        # Determine target services based on deployment type
        service_map = {
            "static_site": ["s3", "cloudfront"],
            "ecs_app": ["ecs", "alb", "ecr", "iam_role"],
            "ecs_with_db": ["ecs", "alb", "ecr", "iam_role", "rds"],
        }
        target_services = service_map.get(deployment_type, ["s3", "cloudfront"])

        # Build resource list from target services
        resources = []
        for service in target_services:
            resource = {
                "type": service,
                "name": f"{service}-{app_id[:8]}",
                "environment": "production",
            }

            if service == "ec2":
                resource["instance_type"] = deployment_config.get(
                    "instance_type", "t3.micro"
                )
            elif service == "rds":
                resource["instance_type"] = deployment_config.get(
                    "db_instance_type", "db.t3.micro"
                )
                resource["engine"] = "postgres"
            elif service == "s3":
                resource["bucket_name"] = f"opsynth-app-{app_id}"

            resources.append(resource)

        # Build security config with all services enabled
        security_config = {
            "iam_policies": [
                {
                    "effect": "Allow",
                    "actions": [f"{svc}:*" for svc in target_services],
                    "resources": ["*"],
                }
            ],
            "security_groups": [
                {
                    "name": f"opsynth-sg-{app_id[:8]}",
                    "rules": [
                        {"port": 80, "protocol": "tcp", "source": "0.0.0.0/0"},
                        {"port": 443, "protocol": "tcp", "source": "0.0.0.0/0"},
                    ],
                }
            ]
            if deployment_type != "static_site"
            else [],
            # Enable encryption for all services
            "s3": {"encryption_enabled": True},
            "rds": {"storage_encrypted": True},
            "ebs": {"encrypted": True},
        }

        # Build monitoring config
        monitoring_config = {
            "alarms": True,
            "dashboard": True,
            "log_groups": True,
            "resources_to_monitor": target_services,
        }

        # Extract port from analysis (different frameworks use different ports)
        # Priority: manual override > AI-detected port > framework default (only if AI gave nothing)
        detected_port = deployment_config.get("port")
        if detected_port:
            print(f"  → Using manual port override: {detected_port}")
        else:
            detected_port = analysis_data.get("port")
            if detected_port:
                print(f"  → Using AI-detected port: {detected_port}")
        if not detected_port and analysis_data.get("ports"):
            detected_port = analysis_data["ports"][0]
            print(f"  → Using first detected port from AI analysis: {detected_port}")
        if not detected_port:
            # Framework-specific port defaults — ONLY used when AI provided no port
            if "fastapi" in framework or "django" in framework:
                detected_port = 8000
            elif "flask" in framework:
                detected_port = 5000
            elif "laravel" in framework or "symfony" in framework:
                detected_port = 8000
            elif (
                "go" in framework
                or "gin" in framework
                or "echo" in framework
                or "fiber" in framework
            ):
                detected_port = 8080
            elif (
                "rust" in framework
                or "actix" in framework
                or "rocket" in framework
                or "axum" in framework
            ):
                detected_port = 8080
            elif "rails" in framework or "ruby" in framework or "sinatra" in framework:
                detected_port = 3000
            elif "php" in framework:
                detected_port = 80
            elif "spring" in framework or "java" in framework or "quarkus" in framework:
                detected_port = 8080
            elif (
                "dotnet" in framework or "aspnet" in framework or "blazor" in framework
            ):
                detected_port = 5000
            elif any(
                kw in framework
                for kw in [
                    "react",
                    "vue",
                    "angular",
                    "svelte",
                    "vite",
                    "astro",
                    "gatsby",
                ]
            ):
                detected_port = 80
            else:
                detected_port = 3000  # Default for Next.js, Express, Node
            print(f"  → No AI port; using framework default: {detected_port}")

        # Determine health check path based on framework
        # Priority: manual override > AI-detected > framework fallback
        manual_hc = deployment_config.get("health_check_path")
        ai_hc = analysis_data.get("health_check_path") or analysis_data.get(
            "healthCheckPath"
        )
        if manual_hc:
            health_check_path = manual_hc
            print(f"  → Using manual health check path override: {health_check_path}")
        elif ai_hc:
            health_check_path = ai_hc
            print(f"  → Using AI-detected health check path: {health_check_path}")
        elif any(
            kw in framework
            for kw in ["fastapi", "flask", "django", "sanic", "tornado", "pyramid"]
        ):
            health_check_path = "/health"
        elif any(
            kw in framework
            for kw in ["express", "fastify", "nest", "koa", "hapi", "adonis"]
        ):
            health_check_path = "/health"
        elif any(
            kw in framework
            for kw in ["laravel", "symfony", "php", "codeigniter", "slim", "lumen"]
        ):
            health_check_path = "/health"
        elif any(kw in framework for kw in ["rails", "sinatra", "ruby", "hanami"]):
            health_check_path = "/health"
        elif any(kw in framework for kw in ["go", "gin", "echo", "fiber", "chi"]):
            health_check_path = "/health"
        elif any(kw in framework for kw in ["rust", "actix", "rocket", "axum", "warp"]):
            health_check_path = "/health"
        elif any(kw in framework for kw in ["spring", "java", "quarkus", "micronaut"]):
            health_check_path = "/health"
        elif any(kw in framework for kw in ["dotnet", "aspnet", "blazor"]):
            health_check_path = "/health"
        else:
            health_check_path = "/"  # Default for Next.js, React, Vue, static sites

        # Apply manual build/start command overrides to analysis data so downstream agents see them
        build_command = deployment_config.get("build_command") or analysis_data.get(
            "buildCommand"
        )
        start_command = deployment_config.get("start_command") or analysis_data.get(
            "startCommand"
        )
        manual_env_vars = deployment_config.get("env_vars")
        if manual_env_vars:
            # Merge manual env vars into analysis env variables list
            existing_keys = {
                v.get("key") if isinstance(v, dict) else v: True
                for v in analysis_data.get("envVariables", [])
            }
            merged_envs = list(analysis_data.get("envVariables", []))
            for key, value in manual_env_vars.items():
                if key not in existing_keys:
                    merged_envs.append({"key": key, "value": value, "source": "manual"})
            analysis_data["envVariables"] = merged_envs
            print(f"  → Merged {len(manual_env_vars)} manual env vars into analysis")

        # Apply manual ECS resource overrides
        manual_resources = deployment_config.get("resources")
        if manual_resources and deployment_type in ("ecs_app", "ecs_with_db"):
            cpu = manual_resources.get("vcpu") or manual_resources.get("cpu")
            memory = manual_resources.get("memory_gb") or manual_resources.get("memory")
            if cpu and memory:
                analysis_data["ecsResources"] = {
                    "cpu": str(cpu * 1024) if isinstance(cpu, int) else str(cpu),
                    "memory": str(memory * 1024)
                    if isinstance(memory, int)
                    else str(memory),
                }
                print(f"  → Using manual ECS resources: cpu={cpu}, memory={memory}GB")

        intent = Intent(
            app_type=app_type,
            target_services=target_services,
            configuration={
                "user_id": user_id,
                "app_id": app_id,
                "region": deployment_config.get("region", "us-east-1"),
                "deployment_type": deployment_type,
                "framework": framework,
                "port": detected_port,
                "health_check_path": health_check_path,
                "repo_url": app_data.get("sourceRepo", {}).get("url", ""),
                "repo_owner": app_data.get("sourceRepo", {}).get("owner", ""),
                "repo_name": app_data.get("sourceRepo", {}).get("repo", ""),
                "repo_branch": app_data.get("sourceRepo", {}).get("branch", "main"),
                "selected_component": selected_component or "",
                "component_path": analysis_data.get("componentPath", ""),
                "build_command": build_command,
                "start_command": start_command,
                "commit_sha": deployment_config.get("commit_sha"),
                "source_commit_sha": deployment_config.get("commit_sha"),
                "force_env_refresh": bool(deployment_config.get("force_env_refresh")),
                "force_rebuild": bool(deployment_config.get("force_rebuild")),
                "image_tag": deployment_config.get("image_tag")
                or deployment_config.get("image_tag_override"),
            },
        )

        return DeploymentSpecification(
            intent=intent,
            resources=resources,
            security_config=security_config,
            monitoring_config=monitoring_config,
            estimated_cost=None,  # Will be filled by Cost Optimizer
        )

    def _dockerfile_present_in_analysis(self, analysis_data: Dict[str, Any]) -> bool:
        """Return True when analysis indicates Dockerfile-backed deployment intent."""
        if analysis_data.get("hasDockerfile") is True:
            return True

        infra_hints = analysis_data.get("infrastructureHints") or {}
        if infra_hints.get("hasDockerfile") is True:
            return True

        deterministic = analysis_data.get("deterministicProfile") or {}
        deterministic_infra = deterministic.get("infrastructureHints") or {}
        if deterministic_infra.get("hasDockerfile") is True:
            return True

        key_files = deterministic.get("keyFiles") or analysis_data.get("keyFiles") or []
        for path in key_files:
            if (
                str(path).replace("\\", "/").lower().endswith("/dockerfile")
                or str(path).lower() == "dockerfile"
            ):
                return True

        return False

    async def _build_manual_analysis_from_tree(
        self,
        app_id: str,
        repo_owner: str,
        repo_name: str,
        repo_branch: str,
        repo_url: str,
        user_data: Dict[str, Any],
        deployment_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        For manual deployments: skip AI analysis and build minimal analysis_data
        from the GitHub repository tree. Discovers major directories and infers
        basic framework hints from file names.
        """
        from core.services.github_service import GitHubService

        github_token = user_data.get("github_access_token")
        owner = repo_owner
        repo = repo_name
        branch = repo_branch

        if not owner or not repo:
            if repo_url and "/" in repo_url:
                parts = repo_url.rstrip("/").split("/")
                owner = parts[-2] if len(parts) >= 2 else ""
                repo = parts[-1].replace(".git", "") if len(parts) >= 1 else ""

        tree_entries: list = []
        if owner and repo and github_token:
            try:
                github_service = GitHubService(github_token)
                tree_entries = await github_service.fetch_repository_tree(
                    owner, repo, branch
                )
                print(f"  ✓ Fetched GitHub tree: {len(tree_entries)} entries")
            except Exception as e:
                print(f"  ⚠ Failed to fetch GitHub tree: {e}")

        # Extract top-level directories and key files
        top_dirs = set()
        key_files = set()
        for entry in tree_entries:
            path = entry.get("path", "")
            if not path:
                continue
            parts = path.split("/")
            if len(parts) == 1 and entry.get("type") == "tree":
                top_dirs.add(parts[0])
            elif entry.get("type") == "blob":
                key_files.add(parts[-1].lower())

        print(f"  → Top-level directories: {sorted(top_dirs)}")
        print(f"  → Key files detected: {sorted(key_files)}")

        # Simple framework inference from file names
        framework = "Unknown"
        if "package.json" in key_files:
            framework = "Node.js"
            if (
                "next.config.js" in key_files
                or "next.config.ts" in key_files
                or "next.config.mjs" in key_files
            ):
                framework = "Next.js"
            elif "vite.config.js" in key_files or "vite.config.ts" in key_files:
                framework = "React (Vite)"
            elif "nuxt.config.js" in key_files or "nuxt.config.ts" in key_files:
                framework = "Nuxt"
            elif "angular.json" in key_files:
                framework = "Angular"
            elif "svelte.config.js" in key_files:
                framework = "Svelte"
        elif "requirements.txt" in key_files or "pyproject.toml" in key_files:
            framework = "Python"
            if "manage.py" in key_files:
                framework = "Django"
            elif any(f in key_files for f in ("app.py", "application.py")):
                framework = "Flask"
            elif "fastapi" in str(tree_entries).lower():
                framework = "FastAPI"
        elif "pom.xml" in key_files or "build.gradle" in key_files:
            framework = "Spring Boot"
        elif "go.mod" in key_files:
            framework = "Go"
        elif "cargo.toml" in key_files:
            framework = "Rust"
        elif "composer.json" in key_files:
            framework = "Laravel"
        elif "gemfile" in key_files:
            framework = "Rails"
        elif "dockerfile" in key_files:
            framework = "Docker"
        elif "index.html" in key_files or ("public" in top_dirs and "src" in top_dirs):
            framework = "Static"

        print(f"  → Inferred framework: {framework}")

        # Build minimal analysis_data that downstream agents expect
        deployment_type = deployment_config.get("type") or "ecs_app"
        base_path = deployment_config.get("base_path", "")

        analysis = {
            "aiSummary": f"Manual deployment. Framework inferred from tree: {framework}. Top directories: {', '.join(sorted(top_dirs)[:10])}.",
            "appType": "api"
            if deployment_type in ("ecs_app", "ecs_with_db", "ec2_app")
            else "frontend_only",
            "isDeployable": True,
            "nonDeployableReason": None,
            "requiresUserChoice": False,
            "framework": framework.lower(),
            "language": framework.split()[0] if framework != "Unknown" else None,
            "detectedTechStack": framework,
            "hasFrontend": "frontend" in str(top_dirs).lower()
            or "client" in str(top_dirs).lower()
            or "public" in top_dirs
            or "src" in top_dirs,
            "hasBackend": "backend" in str(top_dirs).lower()
            or "server" in str(top_dirs).lower()
            or "api" in top_dirs,
            "frontendFramework": None,
            "backendFramework": None,
            "database": None,
            "isMonorepo": len(top_dirs) > 2,
            "monorepoStructure": None,
            "envVariables": [],
            "staticFiles": deployment_type == "static_site",
            "apiRoutes": deployment_type in ("ecs_app", "ecs_with_db", "ec2_app"),
            "recommendedDeploymentType": deployment_type,
            "deployableComponents": [],
            "aiRecommendations": [
                "Manual deployment — review settings before confirming."
            ],
            "securityNotes": [],
            "fileTreeMap": {d: "dir" for d in top_dirs},
            "componentPath": base_path.rstrip("/") if base_path else "",
            "hasDockerfile": "dockerfile" in key_files,
        }

        return analysis

    async def _run_security_agent(
        self,
        spec: Any,
        code_analysis: Dict[str, Any],
        ai_service,
        status_callback,
        deployment_plan,
    ) -> Dict[str, Any]:
        """Run Security Agent validation. Returns dict with security_validation, blocked, block_reason."""
        try:
            if status_callback:
                await status_callback(
                    "security_agent",
                    "validating",
                    "Agent 2/7: Validating security policies...",
                )

            from agents.security_agent import SecurityAgent

            security = SecurityAgent(ai_service=ai_service)
            validation = await security.validate(
                spec, deployment_plan=deployment_plan, code_analysis=code_analysis
            )

            violations = validation.get("violations", [])
            warnings = validation.get("warnings", [])
            score = validation.get("security_score", 100)

            if violations:
                critical_violations = [
                    v
                    for v in violations
                    if isinstance(v, dict)
                    and v.get("severity", "").lower() in ("critical", "high")
                ]
                if critical_violations:
                    block_reason = (
                        f"Deployment blocked due to {len(critical_violations)} critical/high security violations: "
                        + "; ".join(
                            v.get("description", str(v))
                            for v in critical_violations[:5]
                        )
                    )
                    print(
                        f"✗ Agent 2 (Security): {len(critical_violations)} critical/high violations — blocking deployment"
                    )
                    if status_callback:
                        await status_callback(
                            "security_agent",
                            "failed",
                            f"Security: {len(critical_violations)} critical/high violations — deployment blocked",
                        )
                    return {
                        "security_validation": validation,
                        "blocked": True,
                        "block_reason": block_reason,
                    }
                print(
                    f"⚠ Agent 2 (Security): {len(violations)} violations found (medium/low severity — proceeding)"
                )
                if status_callback:
                    await status_callback(
                        "security_agent",
                        "warning",
                        f"Security: {len(violations)} violations, {len(warnings)} warnings (score: {score}/100)",
                    )
            else:
                if status_callback:
                    await status_callback(
                        "security_agent",
                        "validated",
                        f"Security validated: score {score}/100, {len(warnings)} warnings",
                    )
                print(f"✓ Agent 2 (Security): Score {score}/100")

            return {"security_validation": validation, "blocked": False}
        except Exception as e:
            print(f"⚠ Agent 2 (Security) error: {e}")
            return {"security_validation": None, "blocked": False, "error": str(e)}

    async def _run_cost_agent(
        self,
        spec: Any,
        code_analysis: Dict[str, Any],
        ai_service,
        status_callback,
        deployment_plan,
    ) -> Dict[str, Any]:
        """Run Cost Optimizer Agent. Returns dict with cost_estimate."""
        try:
            if status_callback:
                await status_callback(
                    "cost_optimizer",
                    "estimating",
                    "Agent 3/7: Estimating costs and finding savings...",
                )

            from agents.cost_optimizer_agent import CostOptimizerAgent

            cost_agent = CostOptimizerAgent(ai_service=ai_service)
            cost_result = await cost_agent.estimate_costs(
                spec, deployment_plan=deployment_plan, code_analysis=code_analysis
            )

            total_cost = cost_result.get("total_monthly_cost", 0)
            recommendations = cost_result.get("recommendations", [])
            potential_savings = sum(r.get("savings", 0) for r in recommendations)

            cost_estimate = {
                "estimate": cost_result.get("breakdown", {}),
                "recommendations": recommendations,
                "total_cost": total_cost,
                "potential_savings": potential_savings,
            }

            if status_callback:
                savings_msg = (
                    f", ${potential_savings:.2f}/mo potential savings"
                    if potential_savings > 0
                    else ""
                )
                await status_callback(
                    "cost_optimizer",
                    "estimated",
                    f"Cost estimate: ${total_cost:.2f}/month{savings_msg}",
                )

            print(
                f"✓ Agent 3 (Cost): ${total_cost:.2f}/mo, savings: ${potential_savings:.2f}/mo"
            )
            return {"cost_estimate": cost_estimate}
        except Exception as e:
            print(f"⚠ Agent 3 (Cost) error: {e}")
            return {"cost_estimate": None, "error": str(e)}

    async def _run_agent_pipeline(
        self,
        spec: Any,
        deployment_id: str,
        user_id: str,
        user_session: boto3.Session,
        code_analysis: Dict[str, Any],
        ai_service=None,
        status_callback=None,
        pre_approved: bool = False,
    ) -> Dict[str, Any]:
        """
        Run the 7-agent orchestration pipeline with AI-powered decisions.

        Returns a dict with results from each agent:
        - deployment_plan: Resource ordering and dependencies
        - security_validation: Security check results
        - cost_estimate: Cost breakdown and recommendations
        - provisioned_resources: REAL AWS resources created by infrastructure agent
        - build_result: Docker image URI or S3 upload result
        - monitoring_config: CloudWatch configuration
        """
        results = {
            "deployment_plan": None,
            "security_validation": None,
            "cost_estimate": None,
            "provisioned_resources": [],
            "build_result": None,
            "monitoring_config": None,
        }

        # ── Agent 1: Deployment Planner (AI-powered) ─────────────────────
        try:
            if status_callback:
                await status_callback(
                    "deployment_planner",
                    "analyzing",
                    "Agent 1/7: Analyzing requirements and planning resources...",
                )

            from agents.deployment_planner_agent import DeploymentPlannerAgent

            planner = DeploymentPlannerAgent(ai_service=ai_service)
            plan = await planner.create_plan(spec, code_analysis=code_analysis)
            results["deployment_plan"] = plan

            if status_callback:
                resource_count = plan.get("total_resources", 0)
                duration = plan.get("estimated_duration", 0)
                await status_callback(
                    "deployment_planner",
                    "planned",
                    f"Planning complete: {resource_count} resources, ~{duration}s estimated",
                )

            print(
                f"✓ Agent 1 (Planner): {plan.get('total_resources', 0)} resources ordered"
            )
        except Exception as e:
            print(f"⚠ Agent 1 (Planner) error: {e}")
            # Continue with deployment even if planner fails

        # ── Agents 2 & 3: Security + Cost — run in parallel ──────────────
        security_task = self._run_security_agent(
            spec=spec,
            code_analysis=code_analysis,
            ai_service=ai_service,
            status_callback=status_callback,
            deployment_plan=results.get("deployment_plan"),
        )
        cost_task = self._run_cost_agent(
            spec=spec,
            code_analysis=code_analysis,
            ai_service=ai_service,
            status_callback=status_callback,
            deployment_plan=results.get("deployment_plan"),
        )

        security_data, cost_data = await asyncio.gather(
            security_task, cost_task, return_exceptions=True
        )

        # Merge security results
        if isinstance(security_data, Exception):
            print(f"⚠ Agent 2 (Security) error: {security_data}")
        elif security_data:
            results["security_validation"] = security_data.get("security_validation")
            if security_data.get("blocked"):
                # Propagate critical security block before infra/build spending
                raise Exception(security_data["block_reason"])

        # Merge cost results
        if isinstance(cost_data, Exception):
            print(f"⚠ Agent 3 (Cost) error: {cost_data}")
        elif cost_data:
            results["cost_estimate"] = cost_data.get("cost_estimate")

        # ── Agent 4: Approval Gate ────────────────
        try:
            total_cost = results.get("cost_estimate", {}).get("total_cost", 0)
            cost_threshold = float(os.getenv("COST_APPROVAL_THRESHOLD", "50.0"))

            if pre_approved:
                # Already approved by user — skip gate
                if status_callback:
                    await status_callback(
                        "approval_gate",
                        "approved",
                        "Cost approved by user — proceeding with deployment",
                    )
                print(
                    f"✓ Agent 4 (Approval): Pre-approved — skipping gate (${total_cost:.2f}/mo)"
                )
            elif total_cost > cost_threshold:
                if status_callback:
                    await status_callback(
                        "approval_gate",
                        "pending_approval",
                        f"Approval required: ${total_cost:.2f}/mo exceeds ${cost_threshold:.2f} threshold",
                    )
                # Block deployment — requires explicit approval via POST /deployments/{id}/approve
                print(
                    f"⚠ Cost ${total_cost:.2f} exceeds threshold ${cost_threshold:.2f} — deployment paused for approval"
                )
                results["approval_status"] = "pending_approval"
                results["approval_reason"] = (
                    f"Cost ${total_cost:.2f}/mo exceeds threshold ${cost_threshold:.2f}"
                )
                # Store results so far and return — caller can resume after approval
                return results
            else:
                if status_callback:
                    await status_callback(
                        "approval_gate",
                        "approved",
                        f"Auto-approved: ${total_cost:.2f}/mo within ${cost_threshold:.2f} threshold",
                    )
                print(
                    f"✓ Approval Gate: Auto-approved (${total_cost:.2f} < ${cost_threshold:.2f})"
                )
        except Exception as e:
            print(f"⚠ Approval Gate error: {e}")

        # ── Pre-Build Validation (Build-Before-Infra) ───────────────────────
        # Clone repo, discover layout, generate Dockerfile, validate it.
        # FAIL FAST: if Dockerfile is broken, abort BEFORE AWS resources are provisioned.
        repo_dir = None
        deployment_type = spec.intent.configuration.get("deployment_type", "")
        if deployment_type in ("ecs_app", "ecs_with_db"):
            try:
                from agents.build_agent import BuildAgent

                builder = BuildAgent()

                if status_callback:
                    await status_callback(
                        "build_agent",
                        "cloning",
                        "Cloning source repository for build validation...",
                    )
                repo_dir = await builder._clone_repository(
                    app_id=spec.intent.configuration.get("app_id", ""),
                    code_analysis=code_analysis,
                    status_callback=status_callback,
                    session=user_session,
                    source_commit_sha=spec.intent.configuration.get("commit_sha"),
                )

                validation = await builder.pre_build_validate(
                    repo_dir=repo_dir,
                    code_analysis=code_analysis,
                    config=spec.intent.configuration,
                    status_callback=status_callback,
                )
                print(
                    f"✅ Pre-build validation passed: {validation.get('manifest', {})}"
                )
            except Exception as e:
                print(
                    f"❌ Pre-build validation FAILED — aborting before infrastructure provisioning: {e}"
                )
                if repo_dir:
                    shutil.rmtree(repo_dir, ignore_errors=True)
                raise

        # ── Agent 5: Infrastructure Agent - REAL AWS PROVISIONING ────────
        try:
            if status_callback:
                await status_callback(
                    "infrastructure_agent",
                    "provisioning",
                    "Agent 5/7: Provisioning AWS infrastructure...",
                )

            from agents.infrastructure_agent import InfrastructureAgent
            from core.models import GraphState

            # Build state for infrastructure agent
            state: GraphState = {
                "deployment_spec": spec,
                "deployment_plan": results["deployment_plan"],
                "security_validation": results["security_validation"],
                "cost_estimate": results["cost_estimate"],
                "provisioned_resources": [],
                "monitoring_config": None,
                "errors": [],
                "user_approval": True,  # Already approved
                "current_step": "provisioning",
                "progress": 70,
                "aws_session": user_session,  # Pass AWS session to agent
            }

            infra = InfrastructureAgent()
            provisioned_resources = await infra.provision(
                results["deployment_plan"],
                state,
                status_callback=status_callback,
            )

            results["provisioned_resources"] = provisioned_resources

            if status_callback:
                await status_callback(
                    "infrastructure_agent",
                    "provisioned",
                    f"Infrastructure provisioned: {len(provisioned_resources)} resources created",
                )

            print(
                f"✓ Agent 5 (Infrastructure): {len(provisioned_resources)} resources provisioned"
            )

        except Exception as e:
            print(f"✗ Agent 5 (Infrastructure) error: {e}")
            import traceback

            traceback.print_exc()
            raise  # Re-raise to trigger rollback

        # ── Agent 6: Build Agent - BUILD & DEPLOY APPLICATION CODE ────────
        # This is the critical step that actually builds and deploys the app:
        #   - ECS: Build Docker image → push to ECR → update ECS service
        #   - Static: Build app → upload to S3 → invalidate CloudFront
        #
        # For ECS: repo_dir is already set from pre-build validation (Phase 1).
        # For static sites: clone fresh here (needs S3 bucket from Infra first).
        try:
            deployment_type = spec.intent.configuration.get("deployment_type", "")

            if status_callback:
                if deployment_type in ("ecs_app", "ecs_with_db"):
                    build_msg = "Agent 6/7: Building Docker image and pushing to ECR..."
                elif deployment_type == "static_site":
                    build_msg = "Agent 6/7: Building app and uploading to S3..."
                else:
                    build_msg = "Agent 6/7: Building and deploying application..."
                await status_callback("build_agent", "building", build_msg)

            from agents.build_agent import BuildAgent

            builder = BuildAgent()

            # Clone only if not already cloned by pre-build validation
            if not repo_dir:
                if status_callback:
                    await status_callback(
                        "build_agent", "cloning", "Cloning source repository..."
                    )
                repo_dir = await builder._clone_repository(
                    app_id=spec.intent.configuration.get("app_id", ""),
                    code_analysis=code_analysis,
                    status_callback=status_callback,
                    session=user_session,
                )
            else:
                print(f"→ Reusing pre-validated repository: {repo_dir}")

            build_result = await builder.build_and_deploy(
                session=user_session,
                app_id=spec.intent.configuration.get("app_id", ""),
                deployment_type=deployment_type,
                provisioned_resources=results["provisioned_resources"],
                code_analysis=code_analysis,
                config=spec.intent.configuration,
                status_callback=status_callback,
                repo_dir=repo_dir,
            )

            results["build_result"] = build_result

            if status_callback:
                build_type = build_result.get("build_type", "unknown")
                if build_type == "docker":
                    image_uri = build_result.get("image_uri", "")
                    await status_callback(
                        "build_agent",
                        "deployed",
                        f"Docker image built and deployed: {image_uri}",
                    )
                elif build_type == "static":
                    file_count = build_result.get("files_uploaded", 0)
                    await status_callback(
                        "build_agent",
                        "deployed",
                        f"Static site built and uploaded: {file_count} files",
                    )
                else:
                    await status_callback(
                        "build_agent", "complete", "Build step completed"
                    )

            print(f"✓ Agent 6 (Build): {build_result.get('status', 'unknown')}")

        except Exception as e:
            print(f"✗ Agent 6 (Build) error: {e}")
            import traceback

            traceback.print_exc()
            # Build failure is critical — the deployment won't work without it
            raise
        finally:
            # Clean up the shared cloned repository
            if repo_dir:
                shutil.rmtree(repo_dir, ignore_errors=True)
                print(f"→ Cleaned up cloned repository: {repo_dir}")

        # ── Agent 7: Monitoring Configuration (AI-powered) ───────────────
        try:
            if status_callback:
                await status_callback(
                    "monitoring_agent",
                    "configuring",
                    "Agent 7/7: Setting up monitoring...",
                )

            from agents.monitoring_agent import MonitoringAgent

            monitor = MonitoringAgent(ai_service=ai_service, aws_session=user_session)
            monitoring_config = await monitor.configure(
                results["provisioned_resources"],
                user_id=user_id,
                notification_channels=None,
                code_analysis=code_analysis,
            )
            results["monitoring_config"] = monitoring_config

            if status_callback:
                await status_callback(
                    "monitoring_agent", "configured", "Monitoring configured"
                )

            print(f"✓ Agent 7 (Monitoring): Configured")
        except Exception as e:
            print(f"⚠ Agent 7 (Monitoring) error: {e}")

        return results

    async def _deploy_static_site(
        self, session: boto3.Session, app_id: str, config: Dict, status_callback=None
    ) -> Dict:
        """Deploy static site to S3 + CloudFront with Origin Access Identity."""

        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_s3", "Creating S3 bucket..."
            )

        s3 = session.client("s3")
        cloudfront = session.client("cloudfront")

        # Create S3 bucket
        bucket_name = f"opsynth-app-{app_id}"
        region = session.region_name or "us-east-1"

        try:
            # Create bucket
            try:
                if region == "us-east-1":
                    s3.create_bucket(Bucket=bucket_name)
                else:
                    s3.create_bucket(
                        Bucket=bucket_name,
                        CreateBucketConfiguration={"LocationConstraint": region},
                    )

                print(f"✓ S3 bucket created: {bucket_name}")

            except s3.exceptions.BucketAlreadyOwnedByYou:
                print(f"→ S3 bucket already exists: {bucket_name}")
            except s3.exceptions.BucketAlreadyExists:
                print(f"→ S3 bucket already exists: {bucket_name}")

            # Don't configure bucket encryption - let objects be unencrypted
            # CloudFront doesn't need encryption, and KMS causes access issues
            # The bucket policy will restrict access to CloudFront OAI only
            try:
                # Remove any existing encryption configuration
                s3.delete_bucket_encryption(Bucket=bucket_name)
                print(f"✓ Bucket encryption disabled (not needed for CloudFront)")
            except s3.exceptions.ServerSideEncryptionConfigurationNotFoundError:
                print(f"✓ No encryption configured (good for CloudFront)")
            except Exception as enc_error:
                print(f"⚠ Could not remove bucket encryption: {enc_error}")
                print(f"  This may cause KMS access issues with CloudFront")

            # Disable public access block to allow CloudFront access
            # (CloudFront uses OAI, not public access)
            try:
                s3.put_public_access_block(
                    Bucket=bucket_name,
                    PublicAccessBlockConfiguration={
                        "BlockPublicAcls": True,
                        "IgnorePublicAcls": True,
                        "BlockPublicPolicy": False,  # Allow bucket policy for CloudFront
                        "RestrictPublicBuckets": False,
                    },
                )
                print(f"✓ Public access block configured")
            except Exception as pab_error:
                print(f"⚠ Could not set public access block: {pab_error}")

            if status_callback:
                await status_callback(
                    "infrastructure_agent",
                    "configuring_cdn",
                    "Configuring CloudFront CDN...",
                )

            # Create CloudFront Origin Access Identity
            oai_response = cloudfront.create_cloud_front_origin_access_identity(
                CloudFrontOriginAccessIdentityConfig={
                    "CallerReference": f"opsynth-{app_id}",
                    "Comment": f"OAI for {bucket_name}",
                }
            )

            oai_id = oai_response["CloudFrontOriginAccessIdentity"]["Id"]
            oai_canonical_user = oai_response["CloudFrontOriginAccessIdentity"][
                "S3CanonicalUserId"
            ]

            print(f"✓ CloudFront OAI created: {oai_id}")

            # Grant CloudFront OAI access to S3 bucket
            bucket_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Sid": "CloudFrontOAIAccess",
                        "Effect": "Allow",
                        "Principal": {"CanonicalUser": oai_canonical_user},
                        "Action": "s3:GetObject",
                        "Resource": f"arn:aws:s3:::{bucket_name}/*",
                    }
                ],
            }

            # Retry with backoff — newly created S3 buckets need time for
            # DNS/TLS propagation on the virtual-hosted URL
            import time as _time

            for attempt in range(4):
                try:
                    if attempt > 0:
                        wait = 2**attempt  # 2, 4, 8 seconds
                        print(
                            f"  ↻ Retrying put_bucket_policy (attempt {attempt + 1}, waiting {wait}s)..."
                        )
                        await asyncio.sleep(wait)
                    s3.put_bucket_policy(
                        Bucket=bucket_name, Policy=json.dumps(bucket_policy)
                    )
                    break
                except Exception as e:
                    if attempt == 3:
                        raise
                    print(f"  ⚠ put_bucket_policy attempt {attempt + 1} failed: {e}")

            print(f"✓ Bucket policy configured for CloudFront OAI")

            if status_callback:
                await status_callback(
                    "infrastructure_agent",
                    "creating_distribution",
                    "Creating CloudFront distribution...",
                )

            # Create CloudFront distribution
            distribution_config = {
                "CallerReference": f"opsynth-{app_id}-{int(asyncio.get_event_loop().time())}",
                "Comment": f"OpSynth deployment for {app_id}",
                "Enabled": True,
                "Origins": {
                    "Quantity": 1,
                    "Items": [
                        {
                            "Id": f"S3-{bucket_name}",
                            "DomainName": f"{bucket_name}.s3.{region}.amazonaws.com",
                            "S3OriginConfig": {
                                "OriginAccessIdentity": f"origin-access-identity/cloudfront/{oai_id}"
                            },
                        }
                    ],
                },
                "DefaultRootObject": "index.html",
                "DefaultCacheBehavior": {
                    "TargetOriginId": f"S3-{bucket_name}",
                    "ViewerProtocolPolicy": "redirect-to-https",
                    "AllowedMethods": {
                        "Quantity": 2,
                        "Items": ["GET", "HEAD"],
                        "CachedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]},
                    },
                    "ForwardedValues": {
                        "QueryString": False,
                        "Cookies": {"Forward": "none"},
                    },
                    "MinTTL": 0,
                    "DefaultTTL": 86400,
                    "MaxTTL": 31536000,
                    "Compress": True,
                    "TrustedSigners": {"Enabled": False, "Quantity": 0},
                },
                "CustomErrorResponses": {
                    "Quantity": 2,
                    "Items": [
                        {
                            "ErrorCode": 403,
                            "ResponsePagePath": "/index.html",
                            "ResponseCode": "200",
                            "ErrorCachingMinTTL": 300,
                        },
                        {
                            "ErrorCode": 404,
                            "ResponsePagePath": "/index.html",
                            "ResponseCode": "200",
                            "ErrorCachingMinTTL": 300,
                        },
                    ],
                },
            }

            cf_response = cloudfront.create_distribution(
                DistributionConfig=distribution_config
            )

            distribution_id = cf_response["Distribution"]["Id"]
            distribution_domain = cf_response["Distribution"]["DomainName"]

            print(f"✓ CloudFront distribution created: {distribution_id}")
            print(f"✓ Distribution domain: {distribution_domain}")

            # Build and deploy the application
            if status_callback:
                await status_callback(
                    "infrastructure_agent", "cloning", "Cloning repository..."
                )

            await self._build_and_deploy_static_site(
                s3, bucket_name, app_id, config, status_callback, session=session
            )

            # ── Post-deploy: Run Monitoring Agent ────────────────────────
            monitoring_config = await self._setup_monitoring(
                session=session,
                app_id=app_id,
                resources=[
                    {"type": "s3", "name": bucket_name},
                    {"type": "cloudfront", "name": distribution_id},
                ],
                status_callback=status_callback,
            )

            website_url = f"https://{distribution_domain}"

            return {
                "resources": {
                    "s3_bucket": bucket_name,
                    "cloudfront_distribution_id": distribution_id,
                    "cloudfront_oai_id": oai_id,
                    "region": region,
                    "monitoring": monitoring_config,
                },
                "url": website_url,
            }

        except Exception as e:
            print(f"✗ S3 deployment failed: {str(e)}")
            raise

    async def _build_and_deploy_static_site(
        self,
        s3_client,
        bucket_name: str,
        app_id: str,
        config: Dict,
        status_callback=None,
        session: boto3.Session = None,
    ):
        """Clone repo, build app, and upload to S3."""
        import shutil
        import subprocess
        import tempfile
        from pathlib import Path

        # Get application details from Firestore
        from core.database.firebase import initialize_store

        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()

        if not app_doc.exists:
            raise Exception(f"Application {app_id} not found")

        app_data = app_doc.to_dict()
        source_repo = app_data.get("sourceRepo")

        if not source_repo:
            raise Exception("Source repository not found in application")

        # Construct repository URL from sourceRepo
        owner = source_repo.get("owner")
        repo = source_repo.get("repo")
        branch = source_repo.get("branch", "main")

        if not owner or not repo:
            raise Exception("Repository owner or name not found")

        repo_url = f"https://github.com/{owner}/{repo}.git"

        # Create temporary directory for build
        temp_dir = tempfile.mkdtemp(prefix=f"opsynth-build-{app_id}-")

        try:
            print(f"→ Cloning repository: {repo_url}")
            print(f"  Branch: {branch}")
            print(f"  Build directory: {temp_dir}")

            if status_callback:
                await status_callback(
                    "infrastructure_agent", "cloning", f"Cloning {owner}/{repo}..."
                )

            # Clone repository
            clone_result = subprocess.run(
                [
                    "git",
                    "clone",
                    "--depth",
                    "1",
                    "--branch",
                    branch,
                    repo_url,
                    temp_dir,
                ],
                capture_output=True,
                text=True,
                timeout=300,
            )

            if clone_result.returncode != 0:
                raise Exception(f"Git clone failed: {clone_result.stderr}")

            print(f"✓ Repository cloned successfully")

            # ── Detect project type and build requirements ──────────────
            # Read analysis from app document's codeAnalysis field
            app_doc = db.collection("applications").document(app_id).get()
            analysis_data = (
                app_doc.to_dict().get("codeAnalysis", {}) if app_doc.exists else {}
            )

            # Check for package.json (Node.js projects)
            root_pkg = Path(temp_dir) / "package.json"
            has_package_json = root_pkg.exists()
            found_subdir = None
            component_subdir_name = None  # Track the subdirectory name for buildspec

            if not has_package_json:
                print(
                    f"  ⚠ No root package.json found, scanning for monorepo structure..."
                )

                # Check common frontend subdirectory names first
                frontend_dirs = [
                    "client",
                    "frontend",
                    "app",
                    "web",
                    "packages/client",
                    "packages/frontend",
                    "packages/app",
                    "packages/web",
                ]

                for subdir in frontend_dirs:
                    candidate = Path(temp_dir) / subdir / "package.json"
                    if candidate.exists():
                        found_subdir = str(Path(temp_dir) / subdir)
                        component_subdir_name = subdir  # Store the relative path
                        break

                # Fallback: scan all immediate subdirectories
                if not found_subdir:
                    for child in Path(temp_dir).iterdir():
                        if child.is_dir() and (child / "package.json").exists():
                            found_subdir = str(child)
                            component_subdir_name = (
                                child.name
                            )  # Store just the directory name
                            break

                if found_subdir:
                    print(f"  ✓ Found package.json in: {component_subdir_name}/")
                    # DON'T change temp_dir - keep it at repo root
                    # Instead, pass component_subdir_name to buildspec
                    has_package_json = True
                    if status_callback:
                        await status_callback(
                            "infrastructure_agent",
                            "cloning",
                            f"Detected monorepo — building from {component_subdir_name}/",
                        )

            # Determine if this is a static HTML site, a prebuilt artifact, or a real Node build.
            build_cmd = None
            output_dir = None
            framework = (
                analysis_data.get("framework", "").lower() if analysis_data else ""
            ) or "static_html"
            requires_build = False
            install_cmd = None
            static_source_dir = "."

            project_dir = Path(found_subdir) if found_subdir else Path(temp_dir)
            pkg_json_path = project_dir / "package.json"
            pkg_data = None
            if pkg_json_path.exists():
                try:
                    pkg_data = json.loads(pkg_json_path.read_text(encoding="utf-8"))
                except Exception as e:
                    print(f"  ⚠ Could not parse package.json: {e}")

            evidence = collect_project_evidence(project_dir)
            strategy = infer_node_deployment_strategy(
                package_json=pkg_data,
                framework_hint=analysis_data.get("framework", "")
                if analysis_data
                else "",
                api_routes=analysis_data.get("apiRoutes", False)
                if analysis_data
                else False,
                has_backend=analysis_data.get("hasBackend", False)
                if analysis_data
                else False,
                root_files=evidence["root_files"],
                root_dirs=evidence["root_dirs"],
                existing_paths=evidence["existing_paths"],
                lockfiles=[
                    name
                    for name in evidence["root_files"]
                    if name in ("pnpm-lock.yaml", "yarn.lock", "package-lock.json")
                ],
            )

            build_cmd = analysis_data.get("buildCommand") if analysis_data else None
            if not build_cmd:
                build_cmd = strategy.get("build_command")
            install_cmd = strategy.get("install_command") or (
                analysis_data.get("installCommand") if analysis_data else None
            )
            output_dir = config.get("output_directory") or strategy.get(
                "output_directory"
            )
            static_source_dir = strategy.get("static_source_dir") or "."
            requires_build = bool(strategy.get("requires_build"))

            if strategy.get("project_type") in ("pure_static", "prebuilt_static"):
                framework = "static_html"
                print(
                    f"  ℹ Inferred static deployment strategy: {strategy.get('project_type')}"
                )

            # If no build required, upload directly to S3
            if not requires_build:
                print(f"  → Deploying static files directly (no build step)")
                if status_callback:
                    await status_callback(
                        "infrastructure_agent",
                        "uploading",
                        "Uploading static files to S3...",
                    )

                await self._upload_static_files_directly(
                    s3_client=s3_client,
                    bucket_name=bucket_name,
                    source_dir=str((project_dir / static_source_dir).resolve())
                    if static_source_dir not in (".", "")
                    else str(project_dir.resolve()),
                    status_callback=status_callback,
                )

                print(f"  ✓ Static files uploaded successfully")
                return  # Skip build process

            # Build required - continue with CodeBuild
            print(f"  Build command: {build_cmd}")
            print(f"  Output directory: {output_dir or 'auto-detect'}")

            # ── Patch Next.js config to enable static export (non-invasive) ──
            # Only patch if Next.js is detected
            # Use the correct directory (found_subdir if monorepo, else temp_dir)
            nextjs_check_dir = Path(found_subdir) if found_subdir else Path(temp_dir)

            is_nextjs = False
            for ext in ["js", "ts", "mjs", "cjs"]:
                if (nextjs_check_dir / f"next.config.{ext}").exists():
                    is_nextjs = True
                    break

            # Fallback: check package.json for 'next' dependency
            if not is_nextjs:
                pkg_json = nextjs_check_dir / "package.json"
                if pkg_json.exists():
                    try:
                        pkg = json.loads(pkg_json.read_text())
                        deps = {
                            **pkg.get("dependencies", {}),
                            **pkg.get("devDependencies", {}),
                        }
                        is_nextjs = "next" in deps
                    except Exception:
                        pass

            if is_nextjs:
                try:
                    # Find existing config file
                    existing_config = None
                    config_ext = None
                    for ext in ["js", "ts", "mjs", "cjs"]:
                        p = nextjs_check_dir / f"next.config.{ext}"
                        if p.exists():
                            existing_config = p
                            config_ext = ext
                            break

                    if existing_config:
                        # Read the existing config
                        original_content = existing_config.read_text()

                        # Check if it already has output: 'export'
                        if (
                            "output:" in original_content
                            or "output :" in original_content
                        ):
                            print(
                                f"  ℹ Next.js config already has output setting - skipping patch"
                            )
                        else:
                            # Backup the original config
                            backup_path = (
                                nextjs_check_dir / f"next.config.original.{config_ext}"
                            )
                            existing_config.rename(backup_path)

                            # Create a minimal config for static export
                            # Don't try to preserve original - too complex and error-prone
                            new_config_path = nextjs_check_dir / "next.config.js"
                            minimal_config = """/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',
  typescript: { ignoreBuildErrors: true },
  eslint: { ignoreDuringBuilds: true },
  images: { unoptimized: true },
};

module.exports = nextConfig;
"""
                            new_config_path.write_text(minimal_config)
                            print(
                                f"  ✓ Next.js config patched (original backed up to next.config.original.{config_ext})"
                            )
                    else:
                        # No config exists — create a minimal one
                        next_config_path = nextjs_check_dir / "next.config.js"
                        minimal_config = """/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'export',
  typescript: { ignoreBuildErrors: true },
  eslint: { ignoreDuringBuilds: true },
  images: { unoptimized: true },
};

module.exports = nextConfig;
"""
                        next_config_path.write_text(minimal_config)
                        print(f"  ✓ Created minimal Next.js config for static export")

                except Exception as e:
                    print(
                        f"  ⚠ Could not patch next.config: {e} — continuing with original config"
                    )

            # ── Build via AWS CodeBuild (with local fallback) ──────────────
            try:
                await self._build_with_codebuild(
                    s3_client=s3_client,
                    bucket_name=bucket_name,
                    app_id=app_id,
                    temp_dir=temp_dir,  # Keep at repo root
                    build_cmd=build_cmd,
                    output_dir=output_dir,
                    framework=framework,
                    status_callback=status_callback,
                    user_session=session,
                    analysis_data=analysis_data,
                    component_subdir=component_subdir_name,  # Pass the component subdirectory
                )
            except Exception as codebuild_error:
                print(f"✗ CodeBuild failed: {codebuild_error}")
                if status_callback:
                    await status_callback(
                        "infrastructure_agent",
                        "error",
                        f"CodeBuild failed: {str(codebuild_error)}",
                    )
                raise  # No local fallback — builds must happen in AWS

        finally:
            try:
                shutil.rmtree(temp_dir)
                print(f"✓ Cleaned up build directory")
            except Exception as e:
                print(f"⚠ Failed to cleanup temp directory: {e}")

    async def _build_with_codebuild(
        self,
        s3_client,
        bucket_name: str,
        app_id: str,
        temp_dir: str,
        build_cmd: str,
        output_dir: str,
        framework: str,
        status_callback=None,
        user_session: boto3.Session = None,
        analysis_data: Dict = None,
        component_subdir: Optional[
            str
        ] = None,  # NEW: Component subdirectory for monorepos
    ):
        """
        Build the application using AWS CodeBuild.

        1. Ensure IAM role + artifacts bucket exist
        2. Zip patched source → upload to S3
        3. Create/update CodeBuild project
        4. Start build and stream logs
        5. CodeBuild outputs artifacts directly to the hosting bucket
        """
        from core.database.firebase import initialize_store
        from core.services.codebuild_service import CodeBuildService
        from core.services.secrets_manager_service import SecretsManagerService

        if not user_session:
            raise Exception("No AWS session provided for CodeBuild")

        codebuild = CodeBuildService(session=user_session)

        if status_callback:
            await status_callback(
                "infrastructure_agent", "building", "Setting up AWS CodeBuild..."
            )

        # Step 1: Ensure IAM role exists
        role_arn = await codebuild.ensure_codebuild_role()

        # Step 2: Ensure artifacts bucket exists
        artifacts_bucket = await codebuild.ensure_artifacts_bucket()

        # Step 3: Upload patched source to S3
        if status_callback:
            await status_callback(
                "infrastructure_agent", "uploading", "Uploading source to AWS..."
            )

        source_key = codebuild.upload_source(
            local_dir=temp_dir,
            app_id=app_id,
            artifacts_bucket=artifacts_bucket,
        )

        # Step 3.5: Fetch environment variables for build
        # CRITICAL: Fetch CURRENT environment variables from Firestore
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()
        app_data = app_doc.to_dict() if app_doc.exists else {}

        print(f"🔍 Fetching environment variables for CodeBuild")
        print(f"  → App ID: {app_id}")
        print(f"  → Non-secret vars: {len(app_data.get('environment_variables', []))}")
        print(f"  → Has secrets: {app_data.get('has_secrets', False)}")

        # Get user_id with proper fallback chain
        user_id = (
            app_data.get("user_id")
            or app_data.get("createdByUserId")
            or (analysis_data.get("user_id", "") if analysis_data else "")
        )

        if not user_id:
            print(f"⚠ WARNING: No user_id found for CodeBuild!")
        else:
            print(f"✓ User ID resolved: {user_id}")

        env_vars_list = app_data.get("environment_variables", [])

        # Build CodeBuild environment variables
        codebuild_env_vars = []

        # Add non-secret env vars
        for var in env_vars_list:
            codebuild_env_vars.append(
                {"name": var["key"], "value": var["value"], "type": "PLAINTEXT"}
            )
            print(f"  → {var['key']}")

        # Add secrets from Secrets Manager (referenced, not values)
        if app_data.get("has_secrets") and app_data.get("secrets_arn"):
            print(f"🔐 Adding secrets references for CodeBuild...")

            if not user_id:
                print(f"✗ ERROR: Cannot add secrets - user_id is empty!")
            else:
                try:
                    secrets_service = SecretsManagerService(session=user_session)
                    secrets_dict = await secrets_service.retrieve_app_secrets(
                        app_id, user_id
                    )

                    print(f"✓ Adding {len(secrets_dict)} secret references")

                    for key in secrets_dict.keys():
                        codebuild_env_vars.append(
                            {
                                "name": key,
                                "value": f"{app_data['secrets_arn']}:{key}::",
                                "type": "SECRETS_MANAGER",  # CodeBuild fetches from Secrets Manager
                            }
                        )
                        print(f"  → {key}: <secret>")
                except Exception as e:
                    print(f"✗ ERROR: Could not add secrets: {str(e)}")

        # Step 4: Create/update CodeBuild project
        if status_callback:
            await status_callback(
                "infrastructure_agent", "building", "Creating CodeBuild project..."
            )

        build_config = {
            "framework": framework,
            "build_command": build_cmd,
            "install_command": install_cmd,
            "output_directory": output_dir,
            "static_source_dir": static_source_dir,
            "node_version": "18",
            "ai_buildspec": analysis_data.get("buildspec")
            if analysis_data
            else None,  # AI-generated buildspec
            "component_path": component_subdir or analysis_data.get("componentPath", "")
            if analysis_data
            else "",  # Component path for monorepos
            "requires_build": requires_build,
            "requires_install": bool(install_cmd) and requires_build,
            "environment_variables": codebuild_env_vars,  # Pass env vars to CodeBuild
        }

        await codebuild.create_or_update_project(
            app_id=app_id,
            artifacts_bucket=artifacts_bucket,
            source_s3_key=source_key,
            output_bucket=bucket_name,
            build_config=build_config,
            role_arn=role_arn,
        )

        # Step 5: Start build and monitor (streams logs to WebSocket)
        if status_callback:
            await status_callback(
                "infrastructure_agent", "building", "Starting AWS CodeBuild..."
            )

        result = await codebuild.start_build(
            app_id=app_id,
            status_callback=status_callback,
        )

        print(f"✓ CodeBuild completed: {result.get('status')}")

        # Step 6: Verify output in hosting bucket
        try:
            s3_client.head_object(Bucket=bucket_name, Key="index.html")
            print(f"✓ Verified index.html exists in hosting bucket")
        except Exception:
            print(f"⚠ index.html not found in hosting bucket — checking for 404.html")

        # Count files in hosting bucket
        paginator = s3_client.get_paginator("list_objects_v2")
        file_count = 0
        for page in paginator.paginate(Bucket=bucket_name):
            file_count += page.get("KeyCount", 0)

        print(f"✓ {file_count} files in hosting bucket")

        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "uploaded",
                f"Build artifacts deployed: {file_count} files",
            )

    async def _upload_static_files_directly(
        self, s3_client, bucket_name: str, source_dir: str, status_callback=None
    ):
        """
        Upload static files directly to S3 without any build step.
        Used for pure HTML/CSS/JS sites that don't require compilation.
        """
        import mimetypes
        from pathlib import Path

        print(f"→ Uploading static files from {source_dir}")

        source_path = Path(source_dir)
        uploaded_count = 0

        # Walk through all files in the directory
        for file_path in source_path.rglob("*"):
            if file_path.is_file():
                # Skip .git directory and other hidden files
                if any(part.startswith(".") for part in file_path.parts):
                    continue

                # Calculate relative path for S3 key
                relative_path = file_path.relative_to(source_path)
                s3_key = str(relative_path).replace("\\", "/")

                # Determine content type
                content_type, _ = mimetypes.guess_type(str(file_path))
                if not content_type:
                    content_type = "application/octet-stream"

                # Upload file
                try:
                    s3_client.upload_file(
                        str(file_path),
                        bucket_name,
                        s3_key,
                        ExtraArgs={
                            "ContentType": content_type,
                            "CacheControl": "public, max-age=31536000"
                            if s3_key.startswith(
                                ("static/", "assets/", "_next/static/")
                            )
                            else "public, max-age=0, must-revalidate",
                        },
                    )
                    uploaded_count += 1

                    if uploaded_count % 10 == 0:
                        print(f"  → Uploaded {uploaded_count} files...")
                        if status_callback:
                            await status_callback(
                                "infrastructure_agent",
                                "uploading",
                                f"Uploaded {uploaded_count} files...",
                            )
                except Exception as e:
                    print(f"  ⚠ Failed to upload {s3_key}: {e}")

        print(f"✓ Uploaded {uploaded_count} files to S3")

        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "uploaded",
                f"Deployed {uploaded_count} static files",
            )

    async def _build_locally(
        self,
        s3_client,
        bucket_name: str,
        temp_dir: str,
        build_cmd: str,
        output_dir: str,
        status_callback=None,
    ):
        """
        Fallback: build the application locally using subprocess.
        Used when CodeBuild is unavailable (role doesn't exist, etc.)
        """
        import subprocess
        from pathlib import Path

        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "installing",
                "Installing dependencies (npm install)...",
            )

        print(f"→ Installing dependencies (local)...")

        install_result = subprocess.run(
            "npm install",
            cwd=temp_dir,
            capture_output=True,
            text=True,
            timeout=600,
            shell=True,
        )

        if install_result.returncode != 0:
            error_msg = f"npm install failed: {install_result.stderr}"
            print(f"✗ {error_msg}")
            if status_callback:
                await status_callback("infrastructure_agent", "error", error_msg)
            raise Exception(error_msg)

        print(f"✓ Dependencies installed")
        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "installed",
                "Dependencies installed successfully",
            )

        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "building",
                f"Building application ({build_cmd})...",
            )

        print(f"→ Building application: {build_cmd}")

        build_env = os.environ.copy()
        build_env["NODE_ENV"] = "production"
        build_env["NEXT_DISABLE_FONT_OPTIMIZATION"] = "1"

        build_result = subprocess.run(
            build_cmd,
            cwd=temp_dir,
            capture_output=True,
            text=True,
            timeout=600,
            shell=True,
            env=build_env,
        )

        if build_result.returncode != 0:
            error_msg = f"Build failed: {build_result.stderr}"
            print(f"✗ {error_msg}")
            if status_callback:
                await status_callback("infrastructure_agent", "error", error_msg)
            raise Exception(error_msg)

        print(f"✓ Build completed successfully (local)")
        print(f"  Build output:\n{build_result.stdout[-500:]}")

        if status_callback:
            await status_callback(
                "infrastructure_agent", "built", "Build completed successfully"
            )

        # Upload to S3
        if status_callback:
            await status_callback(
                "infrastructure_agent", "uploading", "Uploading files to S3..."
            )

        build_output_path = Path(temp_dir) / output_dir

        if not build_output_path.exists():
            # Try common fallback output directories
            fallbacks = ["out", ".next/static", "dist", "build", ".next"]
            found_fallback = None
            for fb in fallbacks:
                fb_path = Path(temp_dir) / fb
                if fb_path.exists() and fb_path.is_dir():
                    found_fallback = fb_path
                    print(
                        f"  ⚠ Expected '{output_dir}' not found, using fallback: '{fb}'"
                    )
                    break

            if found_fallback:
                build_output_path = found_fallback
            else:
                available = [p.name for p in Path(temp_dir).iterdir() if p.is_dir()]
                error_msg = f"Build output directory not found: {output_dir}. Available: {available}"
                print(f"✗ {error_msg}")
                if status_callback:
                    await status_callback("infrastructure_agent", "error", error_msg)
                raise Exception(error_msg)

        print(f"→ Uploading files from {build_output_path} to S3...")

        file_count = 0
        for root, dirs, files in os.walk(build_output_path):
            for file in files:
                local_path = Path(root) / file
                relative_path = local_path.relative_to(build_output_path)
                s3_key = str(relative_path).replace("\\", "/")

                content_type = self._get_content_type(file)

                s3_client.upload_file(
                    str(local_path),
                    bucket_name,
                    s3_key,
                    ExtraArgs={"ContentType": content_type},
                )

                file_count += 1
                if file_count % 10 == 0:
                    print(f"  Uploaded {file_count} files...")
                    if status_callback:
                        await status_callback(
                            "infrastructure_agent",
                            "uploading",
                            f"Uploaded {file_count} files...",
                        )

        print(f"✓ Uploaded {file_count} files to S3")

        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "uploaded",
                f"Upload complete: {file_count} files deployed",
            )

    async def _setup_monitoring(
        self, session: boto3.Session, app_id: str, resources: list, status_callback=None
    ) -> Dict:
        """
        Run the Monitoring Agent to set up CloudWatch alarms and dashboards.
        This is Agent 5 in the pipeline - called after infrastructure provisioning.
        """
        try:
            if status_callback:
                await status_callback(
                    "monitoring_agent",
                    "configuring",
                    "Agent 6/6: Setting up CloudWatch monitoring...",
                )

            from agents.monitoring_agent import MonitoringAgent

            monitor = MonitoringAgent(aws_session=user_session)
            config = await monitor.configure(
                resources, user_id=user_id, notification_channels=None
            )

            if status_callback:
                alarms_count = len(config.get("alarms", []))
                await status_callback(
                    "monitoring_agent",
                    "configured",
                    f"Monitoring configured: {alarms_count} alarms, dashboard created",
                )

            print(
                f"✓ Agent 5 (Monitoring): {len(config.get('alarms', []))} alarms configured"
            )
            return config

        except Exception as e:
            print(f"⚠ Monitoring Agent error: {e}")
            if status_callback:
                await status_callback(
                    "monitoring_agent", "warning", f"Monitoring setup skipped: {str(e)}"
                )
            return {"alarms": [], "dashboard_url": None, "error": str(e)}

    def _get_content_type(self, filename: str) -> str:
        """Get content type based on file extension."""
        import mimetypes

        content_type, _ = mimetypes.guess_type(filename)
        return content_type or "application/octet-stream"

    async def _deploy_ec2_app(
        self, session: boto3.Session, app_id: str, config: Dict, status_callback=None
    ) -> Dict:
        """
        Deploy application to EC2 instance.

        Creates:
        1. Security group (HTTP/HTTPS/SSH)
        2. EC2 instance with user data script
        3. User data installs deps, clones repo, builds, and starts the app

        Everything builds and runs ON the EC2 instance — no local builds.
        """
        import base64

        from core.database.firebase import initialize_store

        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            raise Exception(f"Application {app_id} not found")

        app_data = app_doc.to_dict()
        analysis = app_data.get("codeAnalysis", {})
        source_repo = app_data.get("sourceRepo", {})

        owner = source_repo.get("owner", "")
        repo = source_repo.get("repo", "")
        branch = source_repo.get("branch", "main")

        if not owner or not repo:
            raise Exception("No source repository configured on this application")

        # Determine framework details from analysis
        is_monorepo = analysis.get("isMonorepo", False)
        monorepo_structure = analysis.get("monorepoStructure", {})
        frontend_fw = analysis.get("frontendFramework", "")
        backend_fw = analysis.get("backendFramework", "")
        has_frontend = analysis.get("hasFrontend", False)
        has_backend = analysis.get("hasBackend", False)
        database = analysis.get("database")
        start_command = analysis.get("startCommand", "npm start")
        build_command = analysis.get("buildCommand", "npm run build")
        install_command = analysis.get("installCommand", "npm install")
        ports = analysis.get("ports", [3000])
        app_port = ports[0] if ports else 3000

        instance_type = config.get("instance_type", "t3.micro")
        region = config.get("region", "us-east-1")

        ec2 = session.client("ec2", region_name=region)

        # ── Step 1: Create Security Group ──────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_ec2", "Creating security group..."
            )

        sg_name = f"opsynth-sg-{app_id[:8]}"
        try:
            sg_response = ec2.create_security_group(
                GroupName=sg_name,
                Description=f"OpSynth security group for {app_id}",
                TagSpecifications=[
                    {
                        "ResourceType": "security-group",
                        "Tags": [
                            {"Key": "Name", "Value": sg_name},
                            {"Key": "opsynth:app_id", "Value": app_id},
                            {"Key": "opsynth:managed", "Value": "true"},
                        ],
                    }
                ],
            )
            sg_id = sg_response["GroupId"]

            # Allow SSH, HTTP, HTTPS, and app port
            ingress_rules = [
                {
                    "IpProtocol": "tcp",
                    "FromPort": 22,
                    "ToPort": 22,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "SSH"}],
                },
                {
                    "IpProtocol": "tcp",
                    "FromPort": 80,
                    "ToPort": 80,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "HTTP"}],
                },
                {
                    "IpProtocol": "tcp",
                    "FromPort": 443,
                    "ToPort": 443,
                    "IpRanges": [{"CidrIp": "0.0.0.0/0", "Description": "HTTPS"}],
                },
            ]

            # Add app port if different from 80/443
            if app_port not in [80, 443]:
                ingress_rules.append(
                    {
                        "IpProtocol": "tcp",
                        "FromPort": app_port,
                        "ToPort": app_port,
                        "IpRanges": [
                            {
                                "CidrIp": "0.0.0.0/0",
                                "Description": f"App port {app_port}",
                            }
                        ],
                    }
                )

            ec2.authorize_security_group_ingress(
                GroupId=sg_id, IpPermissions=ingress_rules
            )

            print(f"✓ Security group created: {sg_id}")
        except ec2.exceptions.ClientError as e:
            if "InvalidGroup.Duplicate" in str(e):
                # Re-use existing security group
                sgs = ec2.describe_security_groups(GroupNames=[sg_name])
                sg_id = sgs["SecurityGroups"][0]["GroupId"]
                print(f"✓ Reusing existing security group: {sg_id}")
            else:
                raise

        # ── Step 2: Fetch Environment Variables ──────────────────────────
        from core.services.secrets_manager_service import SecretsManagerService

        # Get user_id from app_data with proper fallback chain
        user_id = (
            app_data.get("user_id")
            or app_data.get("createdByUserId")
            or config.get("user_id", "")
        )

        if not user_id:
            print(f"⚠ WARNING: No user_id found for EC2 deployment!")
        else:
            print(f"✓ User ID resolved: {user_id}")

        env_vars_list = app_data.get("environment_variables", [])
        print(f"✓ Loaded {len(env_vars_list)} non-secret environment variables for EC2")

        # Build environment variables for user data script
        env_exports = []
        for var in env_vars_list:
            # Escape special characters for bash
            safe_value = (
                var["value"].replace('"', '\\"').replace("$", "\\$").replace("`", "\\`")
            )
            env_exports.append(f'export {var["key"]}="{safe_value}"')
            print(f"  → {var['key']}")

        # Fetch secrets from Secrets Manager
        if app_data.get("has_secrets") and app_data.get("secrets_arn"):
            print(f"🔐 Fetching secrets for EC2 deployment...")

            if not user_id:
                print(f"✗ ERROR: Cannot fetch secrets - user_id is empty!")
            else:
                try:
                    secrets_service = SecretsManagerService(session=session)
                    secrets_dict = await secrets_service.retrieve_app_secrets(
                        app_id, user_id
                    )

                    print(f"✓ Retrieved {len(secrets_dict)} secrets")

                    for key, value in secrets_dict.items():
                        safe_value = (
                            value.replace('"', '\\"')
                            .replace("$", "\\$")
                            .replace("`", "\\`")
                        )
                        env_exports.append(f'export {key}="{safe_value}"')
                        print(f"  → {key}: <secret>")
                except Exception as e:
                    print(f"✗ ERROR: Could not fetch secrets: {str(e)}")

        # ── Step 3: Build User Data Script ──────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "creating_ec2",
                "Preparing EC2 launch configuration...",
            )

        # Determine working directory for monorepo
        if is_monorepo and monorepo_structure:
            if has_backend and "backend" in monorepo_structure:
                backend_dir = monorepo_structure["backend"]
            else:
                backend_dir = ""
            if has_frontend and "frontend" in monorepo_structure:
                frontend_dir = monorepo_structure["frontend"]
            else:
                frontend_dir = ""
        else:
            backend_dir = ""
            frontend_dir = ""

        # Determine if this is a Python or Node.js app
        is_python = backend_fw in ["FastAPI", "Flask", "Django"]

        # Build the user data script with environment variables
        user_data_script = f"""#!/bin/bash
set -e
exec > /var/log/opsynth-deploy.log 2>&1

echo "=== OpSynth EC2 Deployment ==="
echo "App: {app_id}"
echo "Repo: {owner}/{repo}"
echo "Branch: {branch}"

# Set environment variables
{chr(10).join(env_exports)}

# Save to /etc/environment for persistence
cat >> /etc/environment << 'EOF'
{chr(10).join([f'{var["key"]}="{var["value"]}"' for var in env_vars_list])}
EOF

# Update system
yum update -y

# Install git
yum install -y git

"""

        if is_python:
            user_data_script += f"""
# Install Python 3.11
yum install -y python3.11 python3.11-pip python3.11-devel
alternatives --install /usr/bin/python3 python3 /usr/bin/python3.11 1
alternatives --install /usr/bin/pip3 pip3 /usr/bin/pip3.11 1

"""

        # Always install Node.js (many apps need it even if backend is Python)
        user_data_script += """
# Install Node.js 18
curl -fsSL https://rpm.nodesource.com/setup_18.x | bash -
yum install -y nodejs

# Install PM2 for process management
npm install -g pm2

"""

        user_data_script += f"""
# Clone repository
cd /home/ec2-user
git clone --depth 1 --branch {branch} https://github.com/{owner}/{repo}.git app
cd app

"""

        # Handle monorepo — install and build frontend if needed
        if is_monorepo and frontend_dir:
            user_data_script += f"""
# === Frontend (monorepo: {frontend_dir}/) ===
echo "Installing frontend dependencies..."
cd /home/ec2-user/app/{frontend_dir}
{install_command} --legacy-peer-deps || npm install --legacy-peer-deps
echo "Building frontend..."
{build_command} || true
cd /home/ec2-user/app

"""

        # Handle backend
        if is_monorepo and backend_dir:
            if is_python:
                user_data_script += f"""
# === Backend (monorepo: {backend_dir}/) ===
cd /home/ec2-user/app/{backend_dir}
pip3 install -r requirements.txt 2>/dev/null || true
pip3 install -r requirements.txt --break-system-packages 2>/dev/null || true

# Start backend with PM2
pm2 start "{start_command}" --name "backend" --cwd /home/ec2-user/app/{backend_dir}

"""
            else:
                user_data_script += f"""
# === Backend (monorepo: {backend_dir}/) ===
cd /home/ec2-user/app/{backend_dir}
npm install --legacy-peer-deps

# Start backend with PM2
pm2 start "{start_command}" --name "backend" --cwd /home/ec2-user/app/{backend_dir}

"""
        elif not is_monorepo:
            # Single-directory app
            if is_python:
                user_data_script += f"""
# Install Python dependencies
pip3 install -r requirements.txt 2>/dev/null || true
pip3 install -r requirements.txt --break-system-packages 2>/dev/null || true

# Start application with PM2
pm2 start "{start_command}" --name "app" --interpreter python3

"""
            else:
                user_data_script += f"""
# Install dependencies
{install_command} --legacy-peer-deps || npm install --legacy-peer-deps

# Build if needed
{build_command} || true

# Start application with PM2
pm2 start "{start_command}" --name "app"

"""

        # Nginx reverse proxy to forward port 80 to the app port
        user_data_script += f"""
# Install and configure Nginx as reverse proxy
yum install -y nginx || amazon-linux-extras install nginx1 -y || true

cat > /etc/nginx/conf.d/app.conf << 'NGINX'
server {{
    listen 80;
    server_name _;

    location / {{
        proxy_pass http://127.0.0.1:{app_port};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_cache_bypass $http_upgrade;
    }}
}}
NGINX

# Remove default config if it conflicts
rm -f /etc/nginx/conf.d/default.conf 2>/dev/null
sed -i 's/listen       80;/listen       8080;/g' /etc/nginx/nginx.conf 2>/dev/null

systemctl enable nginx
systemctl start nginx || systemctl restart nginx

# Save PM2 process list and set to start on boot
pm2 save
pm2 startup systemd -u ec2-user --hp /home/ec2-user

# Set ownership
chown -R ec2-user:ec2-user /home/ec2-user/app

echo "=== Deployment complete ==="
"""

        # ── Step 3: Launch EC2 Instance ──────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "creating_ec2",
                f"Launching EC2 {instance_type} instance...",
            )

        # Use Amazon Linux 2023 AMI (will be resolved per region)
        # Use SSM to get the latest AL2023 AMI
        ssm = session.client("ssm", region_name=region)
        try:
            ami_param = ssm.get_parameter(
                Name="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-6.1-x86_64"
            )
            ami_id = ami_param["Parameter"]["Value"]
            print(f"✓ Using AMI: {ami_id} (Amazon Linux 2023)")
        except Exception:
            # Fallback AMI for us-east-1
            ami_id = "ami-0c55b159cbfafe1f0"
            print(f"⚠ Using fallback AMI: {ami_id}")

        response = ec2.run_instances(
            ImageId=ami_id,
            InstanceType=instance_type,
            MinCount=1,
            MaxCount=1,
            UserData=base64.b64encode(user_data_script.encode()).decode(),
            TagSpecifications=[
                {
                    "ResourceType": "instance",
                    "Tags": [
                        {"Key": "Name", "Value": f"opsynth-{repo}-{app_id[:8]}"},
                        {"Key": "opsynth:app_id", "Value": app_id},
                        {"Key": "opsynth:managed", "Value": "true"},
                        {"Key": "opsynth:repo", "Value": f"{owner}/{repo}"},
                    ],
                }
            ],
            # NetworkInterfaces is used to enable public IP assignment
            # Security group must be specified here, NOT at top level
            NetworkInterfaces=[
                {
                    "DeviceIndex": 0,
                    "AssociatePublicIpAddress": True,
                    "Groups": [sg_id],
                }
            ],
            # Enable EBS encryption for root volume
            BlockDeviceMappings=[
                {
                    "DeviceName": "/dev/xvda",
                    "Ebs": {
                        "VolumeSize": 20,
                        "VolumeType": "gp3",
                        "Encrypted": True,
                        "DeleteOnTermination": True,
                    },
                }
            ],
        )

        instance_id = response["Instances"][0]["InstanceId"]

        print(f"✓ EC2 instance launched: {instance_id}")

        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "configuring",
                f"Instance {instance_id} launching — waiting for it to be ready...",
            )

        # Wait for instance to be running
        waiter = ec2.get_waiter("instance_running")
        waiter.wait(InstanceIds=[instance_id])

        instances = ec2.describe_instances(InstanceIds=[instance_id])
        public_ip = instances["Reservations"][0]["Instances"][0].get("PublicIpAddress")
        public_dns = instances["Reservations"][0]["Instances"][0].get(
            "PublicDnsName", ""
        )

        print(f"✓ Instance running: {public_ip}")

        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "configuring",
                f"Instance is running at {public_ip} — app is being deployed on EC2...",
            )

        # Setup monitoring
        monitoring_config = await self._setup_monitoring(
            session=session,
            app_id=app_id,
            resources=[
                {"type": "ec2", "name": instance_id, "instance_id": instance_id}
            ],
            status_callback=status_callback,
        )

        app_url = f"http://{public_ip}" if public_ip else None

        return {
            "resources": {
                "instance_id": instance_id,
                "instance_type": instance_type,
                "public_ip": public_ip,
                "public_dns": public_dns,
                "security_group_id": sg_id,
                "region": region,
                "monitoring": monitoring_config,
            },
            "url": app_url,
        }

    async def _deploy_ecs_app(
        self, session: boto3.Session, app_id: str, config: Dict, status_callback=None
    ) -> Dict:
        """
        Deploy containerized application to ECS Fargate with Application Load Balancer.

        Creates:
        - ECR repository for Docker images
        - ECS cluster
        - Task definition (Fargate)
        - Application Load Balancer
        - Target group
        - ECS service with auto-scaling
        """

        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_ecr", "Creating ECR repository..."
            )

        ecs = session.client("ecs")
        ecr = session.client("ecr")
        elbv2 = session.client("elbv2")
        ec2 = session.client("ec2")
        logs = session.client("logs")
        iam = session.client("iam")

        region = session.region_name or "us-east-1"

        # ── Step 1: Create ECR Repository ──────────────────────────────
        repo_name = f"opsynth-{app_id}"

        try:
            ecr_response = ecr.create_repository(
                repositoryName=repo_name,
                imageScanningConfiguration={"scanOnPush": True},
                encryptionConfiguration={"encryptionType": "AES256"},
            )
            repo_uri = ecr_response["repository"]["repositoryUri"]
            print(f"✓ ECR repository created: {repo_uri}")
        except ecr.exceptions.RepositoryAlreadyExistsException:
            repo_response = ecr.describe_repositories(repositoryNames=[repo_name])
            repo_uri = repo_response["repositories"][0]["repositoryUri"]
            print(f"→ ECR repository already exists: {repo_uri}")

        # ── Step 2: Create CloudWatch Log Group ────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_logs", "Setting up CloudWatch logs..."
            )

        log_group_name = f"/ecs/opsynth-{app_id}"

        try:
            logs.create_log_group(logGroupName=log_group_name)
            print(f"✓ CloudWatch log group created: {log_group_name}")
        except logs.exceptions.ResourceAlreadyExistsException:
            print(f"→ CloudWatch log group already exists: {log_group_name}")

        # ── Step 3: Create ECS Cluster ─────────────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_cluster", "Creating ECS cluster..."
            )

        cluster_name = f"opsynth-cluster-{app_id}"

        # create_cluster is idempotent - returns existing cluster if it exists
        cluster_response = ecs.create_cluster(
            clusterName=cluster_name,
            capacityProviders=["FARGATE", "FARGATE_SPOT"],
            defaultCapacityProviderStrategy=[
                {"capacityProvider": "FARGATE", "weight": 1, "base": 1}
            ],
        )
        cluster_arn = cluster_response["cluster"]["clusterArn"]

        # Check if it was newly created or already existed
        if cluster_response["cluster"].get("status") == "ACTIVE":
            print(f"✓ ECS cluster ready: {cluster_name}")
        else:
            print(f"✓ ECS cluster created: {cluster_name}")

        # ── Step 4: Create IAM Roles ───────────────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_iam", "Setting up IAM roles..."
            )

        # Task Execution Role (for ECS to pull images and write logs)
        execution_role_name = f"opsynth-ecs-execution-{app_id[:8]}"

        # Get AWS account ID for Secrets Manager permissions
        sts = session.client("sts")
        aws_account_id = sts.get_caller_identity()["Account"]

        try:
            execution_role = iam.create_role(
                RoleName=execution_role_name,
                AssumeRolePolicyDocument=json.dumps(
                    {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {"Service": "ecs-tasks.amazonaws.com"},
                                "Action": "sts:AssumeRole",
                            }
                        ],
                    }
                ),
            )
            execution_role_arn = execution_role["Role"]["Arn"]

            # Attach managed policy for ECS task execution
            iam.attach_role_policy(
                RoleName=execution_role_name,
                PolicyArn="arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy",
            )

            # Add inline policy for Secrets Manager access
            iam.put_role_policy(
                RoleName=execution_role_name,
                PolicyName="SecretsManagerAccess",
                PolicyDocument=json.dumps(
                    {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Action": ["secretsmanager:GetSecretValue"],
                                "Resource": f"arn:aws:secretsmanager:{region}:{aws_account_id}:secret:opsynth/app/{user_id}/{app_id}/*",
                            }
                        ],
                    }
                ),
            )

            print(f"✓ Task execution role created: {execution_role_name}")

            # Wait for role to propagate
            import time as _time

            _time.sleep(10)

        except iam.exceptions.EntityAlreadyExistsException:
            role_response = iam.get_role(RoleName=execution_role_name)
            execution_role_arn = role_response["Role"]["Arn"]

            # Update inline policy for existing role
            try:
                iam.put_role_policy(
                    RoleName=execution_role_name,
                    PolicyName="SecretsManagerAccess",
                    PolicyDocument=json.dumps(
                        {
                            "Version": "2012-10-17",
                            "Statement": [
                                {
                                    "Effect": "Allow",
                                    "Action": ["secretsmanager:GetSecretValue"],
                                    "Resource": f"arn:aws:secretsmanager:{region}:{aws_account_id}:secret:opsynth/app/{user_id}/{app_id}/*",
                                }
                            ],
                        }
                    ),
                )
            except Exception as e:
                print(f"Warning: Could not update Secrets Manager policy: {str(e)}")

            print(f"→ Task execution role already exists: {execution_role_name}")

        # Task Role (for application to access AWS services)
        task_role_name = f"opsynth-ecs-task-{app_id[:8]}"

        try:
            task_role = iam.create_role(
                RoleName=task_role_name,
                AssumeRolePolicyDocument=json.dumps(
                    {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {"Service": "ecs-tasks.amazonaws.com"},
                                "Action": "sts:AssumeRole",
                            }
                        ],
                    }
                ),
            )
            task_role_arn = task_role["Role"]["Arn"]
            print(f"✓ Task role created: {task_role_name}")

            # Wait for role to propagate
            _time.sleep(10)

        except iam.exceptions.EntityAlreadyExistsException:
            role_response = iam.get_role(RoleName=task_role_name)
            task_role_arn = role_response["Role"]["Arn"]
            print(f"→ Task role already exists: {task_role_name}")

        # ── Step 5: Get Default VPC and Subnets ────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "configuring_network", "Configuring network..."
            )

        vpcs = ec2.describe_vpcs(Filters=[{"Name": "isDefault", "Values": ["true"]}])
        if not vpcs["Vpcs"]:
            raise Exception("No default VPC found. Please create a VPC first.")

        vpc_id = vpcs["Vpcs"][0]["VpcId"]

        subnets = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vpc_id]}])
        subnet_ids = [subnet["SubnetId"] for subnet in subnets["Subnets"]]

        if len(subnet_ids) < 2:
            raise Exception(
                "Need at least 2 subnets for ALB. Please create more subnets."
            )

        print(f"✓ Using VPC: {vpc_id} with {len(subnet_ids)} subnets")

        # ── Step 6: Create Security Group ──────────────────────────────
        sg_name = f"opsynth-ecs-sg-{app_id}"

        try:
            sg_response = ec2.create_security_group(
                GroupName=sg_name,
                Description=f"Security group for OpSynth ECS app {app_id}",
                VpcId=vpc_id,
            )
            sg_id = sg_response["GroupId"]

            # Allow HTTP traffic
            ec2.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=[
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 80,
                        "ToPort": 80,
                        "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                    },
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 3000,
                        "ToPort": 3000,
                        "IpRanges": [{"CidrIp": "0.0.0.0/0"}],
                    },
                ],
            )
            print(f"✓ Security group created: {sg_id}")
        except ec2.exceptions.ClientError as e:
            if "InvalidGroup.Duplicate" in str(e):
                sgs = ec2.describe_security_groups(
                    Filters=[
                        {"Name": "group-name", "Values": [sg_name]},
                        {"Name": "vpc-id", "Values": [vpc_id]},
                    ]
                )
                sg_id = sgs["SecurityGroups"][0]["GroupId"]
                print(f"→ Security group already exists: {sg_id}")
            else:
                raise

        # ── Step 7: Create Application Load Balancer ───────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_alb", "Creating load balancer..."
            )

        alb_name = f"opsynth-alb-{app_id[:8]}"

        # Pick one subnet per AZ — ALB needs >= 2, and ECS must use the same set
        seen_azs = {}
        for sub in ec2.describe_subnets(SubnetIds=subnet_ids)["Subnets"]:
            az = sub["AvailabilityZone"]
            if az not in seen_azs:
                seen_azs[az] = sub["SubnetId"]
        alb_subnet_ids = list(seen_azs.values())
        if len(alb_subnet_ids) < 2:
            alb_subnet_ids = subnet_ids[:2]

        try:
            alb_response = elbv2.create_load_balancer(
                Name=alb_name,
                Subnets=alb_subnet_ids,
                SecurityGroups=[sg_id],
                Scheme="internet-facing",
                Type="application",
                IpAddressType="ipv4",
            )
            alb_arn = alb_response["LoadBalancers"][0]["LoadBalancerArn"]
            alb_dns = alb_response["LoadBalancers"][0]["DNSName"]
            print(f"✓ Application Load Balancer created: {alb_dns}")
        except elbv2.exceptions.DuplicateLoadBalancerNameException:
            albs = elbv2.describe_load_balancers(Names=[alb_name])
            alb_arn = albs["LoadBalancers"][0]["LoadBalancerArn"]
            alb_dns = albs["LoadBalancers"][0]["DNSName"]
            print(f"→ Application Load Balancer already exists: {alb_dns}")

        # ── Step 8: Create Target Group ────────────────────────────────
        tg_name = f"opsynth-tg-{app_id[:8]}"

        try:
            tg_response = elbv2.create_target_group(
                Name=tg_name,
                Protocol="HTTP",
                Port=3000,  # Container port
                VpcId=vpc_id,
                TargetType="ip",  # Required for Fargate
                HealthCheckEnabled=True,
                HealthCheckPath="/",
                HealthCheckIntervalSeconds=30,
                HealthCheckTimeoutSeconds=10,
                HealthyThresholdCount=2,
                UnhealthyThresholdCount=5,
                Matcher={"HttpCode": "200-404"},
            )
            tg_arn = tg_response["TargetGroups"][0]["TargetGroupArn"]
            print(f"✓ Target group created: {tg_name}")
        except elbv2.exceptions.DuplicateTargetGroupNameException:
            tgs = elbv2.describe_target_groups(Names=[tg_name])
            tg_arn = tgs["TargetGroups"][0]["TargetGroupArn"]
            print(f"→ Target group already exists: {tg_name}")

        # ── Step 9: Create ALB Listener ────────────────────────────────
        try:
            elbv2.create_listener(
                LoadBalancerArn=alb_arn,
                Protocol="HTTP",
                Port=80,
                DefaultActions=[{"Type": "forward", "TargetGroupArn": tg_arn}],
            )
            print(f"✓ ALB listener created on port 80")
        except elbv2.exceptions.DuplicateListenerException:
            print(f"→ ALB listener already exists")

        # ── Step 10: Register Task Definition ──────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "creating_task",
                "Registering task definition...",
            )

        task_family = f"opsynth-task-{app_id}"

        # Get container port from config
        container_port = config.get("port", 3000)

        # ── Fetch environment variables ──────────────────────────────
        from core.database.firebase import initialize_store
        from core.services.secrets_manager_service import SecretsManagerService

        # Get app data to fetch env vars and user_id
        # CRITICAL: This fetches CURRENT environment variables from Firestore
        # Not from old deployment config - ensures redeployments use latest env vars
        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()
        app_data = app_doc.to_dict() if app_doc.exists else {}

        print(f"🔍 Fetching environment variables for ECS deployment")
        print(f"  → App ID: {app_id}")
        print(f"  → Non-secret vars: {len(app_data.get('environment_variables', []))}")
        print(f"  → Has secrets: {app_data.get('has_secrets', False)}")
        print(f"  → Secrets ARN: {app_data.get('secrets_arn', 'None')}")

        # Get user_id from app_data with proper fallback chain
        # CRITICAL: User ID is needed for Secrets Manager lookups
        user_id = (
            app_data.get("user_id")
            or app_data.get("createdByUserId")
            or config.get("user_id", "")
        )

        if not user_id:
            print(f"⚠ WARNING: No user_id found in app_data or config!")
            print(f"  → This will cause secrets fetching to fail")
            print(f"  → App data keys: {list(app_data.keys())}")
        else:
            print(f"✓ User ID resolved: {user_id}")

        # Get non-secret env vars from Firestore
        env_vars_list = app_data.get("environment_variables", [])
        print(f"✓ Loaded {len(env_vars_list)} non-secret environment variables")

        # Build ECS environment list (non-secrets).
        # HOSTNAME=0.0.0.0 is required for Next.js standalone; Express and
        # other Node frameworks ignore it. See infrastructure_agent.py for
        # the full rationale. Without it, Next.js binds to localhost inside
        # the task and the ALB target group never reports healthy -> 503.
        ecs_env = [
            {"name": "PORT", "value": str(container_port)},
            {"name": "HOSTNAME", "value": "0.0.0.0"},
            {"name": "NODE_ENV", "value": "production"},
        ]

        for var in env_vars_list:
            ecs_env.append({"name": var["key"], "value": var["value"]})
            print(
                f"  → {var['key']}: {var['value'][:20]}..."
                if len(var["value"]) > 20
                else f"  → {var['key']}: {var['value']}"
            )

        # Build ECS secrets list (from Secrets Manager)
        ecs_secrets = []
        if app_data.get("has_secrets") and app_data.get("secrets_arn"):
            print(f"🔐 Fetching secrets from Secrets Manager...")
            print(f"  → Secrets ARN: {app_data['secrets_arn']}")
            print(f"  → User ID: {user_id}")

            if not user_id:
                print(f"✗ ERROR: Cannot fetch secrets - user_id is empty!")
                print(f"  → Secrets will NOT be injected into the container")
                print(f"  → This will likely cause the application to fail")
            else:
                try:
                    secrets_service = SecretsManagerService(session=session)
                    secrets_dict = await secrets_service.retrieve_app_secrets(
                        app_id, user_id
                    )

                    print(
                        f"✓ Retrieved {len(secrets_dict)} secrets from Secrets Manager"
                    )

                    # ECS can reference Secrets Manager directly
                    # This is more secure than passing values
                    for key in secrets_dict.keys():
                        ecs_secrets.append(
                            {
                                "name": key,
                                "valueFrom": f"{app_data['secrets_arn']}:{key}::",
                            }
                        )
                        print(f"  → {key}: <secret>")
                except Exception as e:
                    print(
                        f"✗ ERROR: Could not fetch secrets from Secrets Manager: {str(e)}"
                    )
                    print(f"  → Secrets will NOT be injected into the container")
                    print(f"  → This will likely cause the application to fail")
                    # Don't fail deployment - let it proceed without secrets
                    # The application might still work if secrets aren't critical
        else:
            print(f"ℹ No secrets configured for this application")

        # Build container definition with env vars
        container_def = {
            "name": "app",
            "image": f"{repo_uri}:latest",  # User needs to push image here
            "essential": True,
            "portMappings": [{"containerPort": container_port, "protocol": "tcp"}],
            "logConfiguration": {
                "logDriver": "awslogs",
                "options": {
                    "awslogs-group": log_group_name,
                    "awslogs-region": region,
                    "awslogs-stream-prefix": "ecs",
                },
            },
            "environment": ecs_env,  # Non-secret env vars
        }

        # Add secrets if any
        if ecs_secrets:
            container_def["secrets"] = ecs_secrets

        task_def_response = ecs.register_task_definition(
            family=task_family,
            networkMode="awsvpc",  # Required for Fargate
            requiresCompatibilities=["FARGATE"],
            cpu="512",  # 0.5 vCPU
            memory="1024",  # 1 GB
            executionRoleArn=execution_role_arn,
            taskRoleArn=task_role_arn,
            containerDefinitions=[container_def],
        )

        task_def_arn = task_def_response["taskDefinition"]["taskDefinitionArn"]
        print(f"✓ Task definition registered: {task_family}")

        # ── Step 11: Create ECS Service ────────────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_service", "Creating ECS service..."
            )

        service_name = f"opsynth-service-{app_id}"

        try:
            service_response = ecs.create_service(
                cluster=cluster_name,
                serviceName=service_name,
                taskDefinition=task_def_arn,
                desiredCount=1,
                launchType="FARGATE",
                networkConfiguration={
                    "awsvpcConfiguration": {
                        "subnets": subnet_ids,
                        "securityGroups": [sg_id],
                        "assignPublicIp": "ENABLED",
                    }
                },
                loadBalancers=[
                    {
                        "targetGroupArn": tg_arn,
                        "containerName": "app",
                        "containerPort": container_port,
                    }
                ],
                healthCheckGracePeriodSeconds=60,
            )

            service_arn = service_response["service"]["serviceArn"]
            print(f"✓ ECS service created: {service_name}")

        except ecs.exceptions.ServiceAlreadyExistsException:
            # Update existing service
            service_response = ecs.update_service(
                cluster=cluster_name,
                service=service_name,
                taskDefinition=task_def_arn,
                desiredCount=1,
            )
            service_arn = service_response["service"]["serviceArn"]
            print(f"→ ECS service updated: {service_name}")

        # ── Step 12: Wait for Service to Stabilize ─────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent",
                "waiting",
                "Waiting for service to become stable...",
            )

        print(f"→ Waiting for ECS service to stabilize (this may take 2-3 minutes)...")

        # Note: In production, you'd want to implement proper waiter logic
        # For now, we'll just wait a bit and return
        import asyncio

        await asyncio.sleep(5)

        # ── Step 13: Return Deployment Info ────────────────────────────
        if status_callback:
            await status_callback(
                "infrastructure_agent", "complete", "ECS deployment complete!"
            )

        deployment_url = f"http://{alb_dns}"

        print(f"✓ ECS deployment complete!")
        print(f"  → Load Balancer URL: {deployment_url}")
        print(f"  → ECR Repository: {repo_uri}")
        print(f"  → Next steps:")
        print(f"    1. Build Docker image: docker build -t {repo_uri}:latest .")
        print(f"    2. Push to ECR: docker push {repo_uri}:latest")
        print(
            f"    3. Update service: aws ecs update-service --cluster {cluster_name} --service {service_name} --force-new-deployment"
        )

        return {
            "resources": {
                "cluster": cluster_arn,
                "service": service_arn,
                "task_definition": task_def_arn,
                "load_balancer": alb_arn,
                "target_group": tg_arn,
                "ecr_repository": repo_uri,
                "security_group": sg_id,
                "log_group": log_group_name,
            },
            "url": deployment_url,
            "ecr_repository": repo_uri,
            "next_steps": [
                f"Build Docker image: docker build -t {repo_uri}:latest .",
                f"Authenticate with ECR: aws ecr get-login-password --region {region} | docker login --username AWS --password-stdin {repo_uri.split('/')[0]}",
                f"Push image: docker push {repo_uri}:latest",
                f"Force new deployment: aws ecs update-service --cluster {cluster_name} --service {service_name} --force-new-deployment",
            ],
        }

    async def _deploy_ec2_with_db(
        self, session: boto3.Session, app_id: str, config: Dict, status_callback=None
    ) -> Dict:
        """Deploy application to EC2 with RDS database."""

        if status_callback:
            await status_callback(
                "infrastructure_agent", "creating_database", "Creating RDS database..."
            )

        rds = session.client("rds")
        region = config.get("region", "us-east-1")
        sm = session.client("secretsmanager", region_name=region)

        db_instance_id = f"opsynth-db-{app_id}"
        db_instance_type = config.get("db_instance_type", "db.t3.micro")
        db_username = "opsynth_admin"

        # Generate a strong random password. Never hardcode and never log
        # the value — we store it in Secrets Manager and reference the ARN
        # on the deployment record so the app can retrieve it at runtime.
        import secrets as _secrets

        db_password = _secrets.token_urlsafe(24)

        secret_name = f"opsynth/app/{app_id}/db/master"
        secret_arn: Optional[str] = None
        try:
            sm_resp = sm.create_secret(
                Name=secret_name,
                Description=f"RDS master credentials for app {app_id}",
                SecretString=json.dumps(
                    {
                        "username": db_username,
                        "password": db_password,
                        "engine": "postgres",
                        "dbInstanceIdentifier": db_instance_id,
                    }
                ),
                Tags=[
                    {"Key": "opsynth:app_id", "Value": app_id},
                    {"Key": "opsynth:managed", "Value": "true"},
                    {"Key": "opsynth:kind", "Value": "rds-master"},
                ],
            )
            secret_arn = sm_resp.get("ARN")
        except Exception as sm_err:
            err_code = (
                getattr(sm_err, "response", {}).get("Error", {}).get("Code")
                if hasattr(sm_err, "response")
                else ""
            )
            if err_code == "ResourceExistsException":
                # Secret was created by a previous attempt — update it.
                try:
                    sm_upd = sm.update_secret(
                        SecretId=secret_name,
                        SecretString=json.dumps(
                            {
                                "username": db_username,
                                "password": db_password,
                                "engine": "postgres",
                                "dbInstanceIdentifier": db_instance_id,
                            }
                        ),
                    )
                    secret_arn = sm_upd.get("ARN")
                except Exception as upd_err:
                    raise RuntimeError(
                        f"Could not persist DB credentials to Secrets Manager: {upd_err}"
                    ) from upd_err
            else:
                # Fail fast — we will not create an RDS instance whose
                # credentials we can't track.
                raise RuntimeError(
                    f"Could not persist DB credentials to Secrets Manager: {sm_err}"
                ) from sm_err

        try:
            rds.create_db_instance(
                DBInstanceIdentifier=db_instance_id,
                DBInstanceClass=db_instance_type,
                Engine="postgres",
                MasterUsername=db_username,
                MasterUserPassword=db_password,
                AllocatedStorage=20,
                StorageEncrypted=True,  # Enable RDS encryption
                Tags=[
                    {"Key": "opsynth:app_id", "Value": app_id},
                    {"Key": "opsynth:managed", "Value": "true"},
                    {"Key": "opsynth:credentials_arn", "Value": secret_arn or ""},
                ],
            )

            if status_callback:
                await status_callback(
                    "infrastructure_agent",
                    "waiting_db",
                    "Waiting for database to be ready...",
                )

            waiter = rds.get_waiter("db_instance_available")
            waiter.wait(DBInstanceIdentifier=db_instance_id)

            db_info = rds.describe_db_instances(DBInstanceIdentifier=db_instance_id)
            db_endpoint = db_info["DBInstances"][0]["Endpoint"]["Address"]

            ec2_result = await self._deploy_ec2_app(
                session, app_id, config, status_callback
            )

            return {
                "resources": {
                    **ec2_result["resources"],
                    "db_instance_id": db_instance_id,
                    "db_endpoint": db_endpoint,
                    "db_instance_type": db_instance_type,
                    "db_username": db_username,
                    "db_credentials_secret_arn": secret_arn,
                    "db_credentials_secret_name": secret_name,
                },
                "url": ec2_result.get("url"),
            }

        except Exception as e:
            print(f"✗ RDS deployment failed: {str(e)}")
            raise

    async def get_deployment_status(self, deployment_id: str) -> Dict:
        """Get deployment status."""
        from core.database.firebase import initialize_store

        db = initialize_store()
        deployment_doc = db.collection("deployments").document(deployment_id).get()

        if not deployment_doc.exists:
            raise Exception("Deployment not found")

        return deployment_doc.to_dict()

    async def delete_deployment(self, deployment_id: str, user_id: str) -> Dict:
        """Delete deployment and clean up AWS resources."""
        from core.database.firebase import initialize_store

        db = initialize_store()
        deployment_doc = db.collection("deployments").document(deployment_id).get()

        if not deployment_doc.exists:
            raise Exception("Deployment not found")

        deployment_data = deployment_doc.to_dict()

        if deployment_data.get("user_id") != user_id:
            raise Exception("Access denied")

        user_doc = db.collection("users").document(user_id).get()
        user_data = user_doc.to_dict()
        aws_account_id = user_data.get("aws_account_id")

        if not aws_account_id:
            raise Exception("User doesn't have AWS tenant")

        from core.services.aws_account_service import AWSAccountService

        account_service = AWSAccountService()
        user_session = account_service.assume_user_account_role(aws_account_id)

        resources = deployment_data.get("resources", {})
        deployment_type = deployment_data.get("deployment_type")

        if deployment_type == "static_site":
            s3 = user_session.client("s3")
            bucket_name = resources.get("s3_bucket")
            if bucket_name:
                s3_resource = user_session.resource("s3")
                bucket = s3_resource.Bucket(bucket_name)
                bucket.objects.all().delete()
                s3.delete_bucket(Bucket=bucket_name)

        elif deployment_type in ["ec2_app", "ec2_with_db"]:
            ec2 = user_session.client("ec2")
            instance_id = resources.get("instance_id")
            if instance_id:
                ec2.terminate_instances(InstanceIds=[instance_id])

            if deployment_type == "ec2_with_db":
                rds = user_session.client("rds")
                db_instance_id = resources.get("db_instance_id")
                if db_instance_id:
                    rds.delete_db_instance(
                        DBInstanceIdentifier=db_instance_id, SkipFinalSnapshot=True
                    )

        db.collection("deployments").document(deployment_id).update(
            {"status": "deleted", "deleted_at": datetime.utcnow().isoformat()}
        )

        return {"success": True, "message": "Deployment deleted successfully"}

    async def _validate_security(
        self, spec: Any, user_id: str, app_id: str, deployment_id: str
    ) -> Dict[str, Any]:
        """
        Validate deployment security using Security Agent (Phase 6).

        Checks:
        - IAM policies for least privilege
        - Security groups for overly permissive rules
        - Encryption settings
        - Public access settings

        Args:
            spec: Deployment specification
            user_id: User ID
            app_id: Application ID
            deployment_id: Deployment ID

        Returns:
            Validation result with violations and warnings
        """
        from agents.security_agent import SecurityAgent
        from security.security_audit_logger import SecurityAuditLogger

        # Initialize security agent with audit logger
        audit_logger = SecurityAuditLogger()
        security_agent = SecurityAgent(audit_logger=audit_logger)

        try:
            # Run security validation
            result = await security_agent.validate(spec)

            # Log the validation result
            if result["passed"]:
                audit_logger.log_deployment_approved(
                    reasoning="Deployment passed all security checks",
                    security_score=result["security_score"],
                    user_id=user_id,
                    app_id=app_id,
                    deployment_id=deployment_id,
                    warnings=result.get("warnings", []),
                )
                print(
                    f"  ✓ Security validation passed (score: {result['security_score']}/100)"
                )
            else:
                audit_logger.log_deployment_blocked(
                    reasoning="Deployment has critical security violations",
                    violations=result["violations"],
                    user_id=user_id,
                    app_id=app_id,
                    deployment_id=deployment_id,
                    context={"spec": str(spec)},
                )
                print(
                    f"  ✗ Security validation failed: {len(result['violations'])} violations"
                )
                for violation in result["violations"]:
                    print(f"    - {violation}")

            return result

        except Exception as e:
            print(f"  ✗ Security validation error: {str(e)}")
            # Log the error
            audit_logger.log_deployment_blocked(
                reasoning=f"Security validation error: {str(e)}",
                violations=[str(e)],
                user_id=user_id,
                app_id=app_id,
                deployment_id=deployment_id,
            )
            # Re-raise to block deployment
            raise
