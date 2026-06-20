"""
Build Agent - Handles building and deploying application artifacts.

This agent bridges the gap between infrastructure provisioning and a working deployment:

For ECS deployments:
  1. Clone the source repository
  2. Generate Dockerfile if missing (framework-aware)
  3. Use AWS CodeBuild to build Docker image
  4. Push image to ECR
  5. Force new ECS service deployment

For Static Site deployments:
  1. Clone the source repository
  2. Use AWS CodeBuild to build the app (npm build, etc.)
  3. Upload build artifacts to S3
  4. Invalidate CloudFront cache
"""

import asyncio

# Robust load: backend/api/core/ shadows backend/core/ on sys.path when running from backend/api/
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import boto3
from firebase_admin import firestore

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
    snapshot_repo = _log_mod.snapshot_repo
    write_codebuild_log = _log_mod.write_codebuild_log
else:

    def snapshot_repo(*args, **kwargs):
        pass

    def write_codebuild_log(*args, **kwargs):
        pass


try:
    from core.services.deployment_inference import (
        collect_project_evidence,
        infer_node_deployment_strategy,
    )
except ModuleNotFoundError:
    try:
        from backend.api.core.services.deployment_inference import (
            collect_project_evidence,
            infer_node_deployment_strategy,
        )
    except ModuleNotFoundError:
        from api.core.services.deployment_inference import (
            collect_project_evidence,
            infer_node_deployment_strategy,
        )
try:
    from core.services.component_path import (
        normalize_component_path,
        resolve_component_dir,
    )
    from core.services.deployment_runtime_contract import (
        build_runtime_contract,
        next_config_explicitly_exports,
        validate_contract,
        validate_dockerfile_for_contract,
    )
except ModuleNotFoundError:
    try:
        from backend.api.core.services.component_path import (
            normalize_component_path,
            resolve_component_dir,
        )
        from backend.api.core.services.deployment_runtime_contract import (
            build_runtime_contract,
            next_config_explicitly_exports,
            validate_contract,
            validate_dockerfile_for_contract,
        )
    except ModuleNotFoundError:
        from api.core.services.component_path import (
            normalize_component_path,
            resolve_component_dir,
        )
        from api.core.services.deployment_runtime_contract import (
            build_runtime_contract,
            next_config_explicitly_exports,
            validate_contract,
            validate_dockerfile_for_contract,
        )


@dataclass
class RepoManifest:
    """
    Structured representation of a cloned repository's layout,
    discovered entry points, lock files, and key config files.

    Generated once per build and used by both the AI planner and
    the rule-based Dockerfile generators so they never guess paths.
    """

    file_tree: Dict[str, List[str]] = field(default_factory=dict)
    lock_files: Dict[str, str] = field(default_factory=dict)
    entry_points: Dict[str, str] = field(default_factory=dict)
    config_files: Dict[str, str] = field(default_factory=dict)
    has_dockerfile: bool = False
    primary_language: str = "unknown"
    framework_hint: str = "unknown"


class BuildAgent:
    """
    Agent responsible for building application code and deploying artifacts.

    Runs after InfrastructureAgent provisions AWS resources.
    Uses AWS CodeBuild for consistent, isolated builds.
    """

    async def build_and_deploy(
        self,
        session: boto3.Session,
        app_id: str,
        deployment_type: str,
        provisioned_resources: List[Dict[str, Any]],
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        status_callback: Optional[Callable] = None,
        repo_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Build application and deploy artifacts to the appropriate AWS service.

        Args:
            session: boto3 Session for user's tenant account
            app_id: Application ID
            deployment_type: "ecs_app", "ecs_with_db", or "static_site"
            provisioned_resources: Resources created by InfrastructureAgent
            code_analysis: Code analysis data (framework, build commands, etc.)
            config: Deployment configuration
            status_callback: WebSocket callback for real-time updates
            repo_dir: Pre-cloned repository directory (skips re-cloning if provided)

        Returns:
            Build result with status and details
        """
        if deployment_type in ("ecs_app", "ecs_with_db"):
            return await self._build_and_push_docker_image(
                session=session,
                app_id=app_id,
                provisioned_resources=provisioned_resources,
                code_analysis=code_analysis,
                config=config,
                status_callback=status_callback,
                repo_dir=repo_dir,
            )
        elif deployment_type == "static_site":
            return await self._build_and_upload_static_site(
                session=session,
                app_id=app_id,
                provisioned_resources=provisioned_resources,
                code_analysis=code_analysis,
                config=config,
                status_callback=status_callback,
                repo_dir=repo_dir,
            )
        else:
            print(
                f"⚠ Build step not implemented for deployment type: {deployment_type}"
            )
            return {
                "status": "skipped",
                "reason": f"No build step for {deployment_type}",
            }

    # ── ECS: Docker Build & Push ───────────────────────────────────────

    async def _build_and_push_docker_image(
        self,
        session: boto3.Session,
        app_id: str,
        provisioned_resources: List[Dict[str, Any]],
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        status_callback: Optional[Callable] = None,
        repo_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Build Docker image using CodeBuild and push to ECR.
        Then force a new deployment on the ECS service.
        """
        from core.services.codebuild_service import CodeBuildService

        # Extract resource info from provisioned resources
        ecr_resource = next(
            (r for r in provisioned_resources if r.get("type") == "ecr"), None
        )
        ecs_service_resource = next(
            (r for r in provisioned_resources if r.get("type") == "ecs_service"), None
        )
        ecs_cluster_resource = next(
            (r for r in provisioned_resources if r.get("type") == "ecs_cluster"), None
        )
        target_group_resource = next(
            (r for r in provisioned_resources if r.get("type") == "target_group"), None
        )

        if not ecr_resource:
            raise Exception("ECR repository not found in provisioned resources")

        repo_uri = ecr_resource.get("uri")
        if not repo_uri:
            raise Exception("ECR repository URI not found")

        reused_existing_image = False
        build_id = None

        # Whether to bypass the "image already exists" cache and force
        # a fresh CodeBuild. This MUST be True for env-var-only
        # redeploys whose vars are build-time-inlined (e.g. via
        # `docker build --build-arg`), because the existing image
        # already has the OLD values baked in — reusing it would mean
        # the new env vars never reach the running container.
        force_rebuild = bool(
            (config or {}).get("force_rebuild")
            or (config or {}).get("force_env_refresh")
        )
        env_rebuild_mode = bool((config or {}).get("env_rebuild_mode"))
        deploy_image_tag = (
            (config or {}).get("image_tag")
            or (config or {}).get("image_tag_override")
            or "latest"
        )
        deploy_image_uri = f"{repo_uri}:{deploy_image_tag}"
        image_digest = ""
        dockerfile_text_for_contract = ""
        dockerfile_source_for_contract = ""

        # Step 1: Get source — reuse pre-cloned directory or clone fresh
        if repo_dir:
            temp_dir = repo_dir
            print(f"→ Using pre-cloned repository: {temp_dir}")
        else:
            if status_callback:
                await status_callback(
                    "build_agent",
                    "cloning",
                    "Cloning source repository for Docker build...",
                )
            temp_dir = await self._clone_repository(
                app_id,
                code_analysis,
                status_callback,
                session,
                source_commit_sha=(config or {}).get("commit_sha"),
            )

        # ── Phase 6: ECR Image Reuse — skip build if image already tagged with commit SHA ──
        # Skip the reuse optimization when force_rebuild is set.
        commit_hash = self._get_git_commit_hash(temp_dir)
        short_hash = (commit_hash or "")[:7] if commit_hash else None
        if short_hash and not force_rebuild:
            ecr = session.client("ecr")
            repo_name = ecr_resource.get("name", f"opsynth-{app_id}")
            image_missing_exception = getattr(
                ecr.exceptions, "ImageNotFoundException", Exception
            )
            try:
                short_image = ecr.describe_images(
                    repositoryName=repo_name, imageIds=[{"imageTag": short_hash}]
                )["imageDetails"][0]
                latest_image = ecr.describe_images(
                    repositoryName=repo_name, imageIds=[{"imageTag": "latest"}]
                )["imageDetails"][0]
                if short_image.get("imageDigest") == latest_image.get("imageDigest"):
                    image_digest = short_image.get("imageDigest", "")
                    deploy_image_tag = short_hash
                    deploy_image_uri = (
                        f"{repo_uri}@{image_digest}"
                        if image_digest
                        else f"{repo_uri}:{short_hash}"
                    )
                    print(
                        f"→ ECR image {repo_uri}:{short_hash} already exists and matches latest — skipping CodeBuild"
                    )
                    if status_callback:
                        await status_callback(
                            "build_agent",
                            "cached",
                            f"Docker image already built for commit {short_hash} — reusing",
                        )
                    reused_existing_image = True
                else:
                    print(
                        f"→ ECR image {repo_uri}:{short_hash} exists but latest points elsewhere — will rebuild latest"
                    )
            except image_missing_exception:
                print(
                    f"→ ECR image {repo_uri}:{short_hash} or latest not found — will build"
                )
            except Exception as e:
                print(f"⚠ ECR image check failed: {e} — proceeding with build")
        elif force_rebuild:
            print(
                f"→ force_rebuild=True — bypassing image-reuse cache to re-bake "
                f"build-time-inlined env vars into a fresh image"
            )
            if status_callback:
                await status_callback(
                    "build_agent",
                    "rebuilding",
                    "Rebuilding image to re-bake build-time-inlined env vars...",
                )

        try:
            # Step 1.5: AI-driven build preparation
            component_path = normalize_component_path(
                code_analysis.get("componentPath", "")
            )
            print(
                f"→ Build input summary: repo_dir={temp_dir}, "
                f"initial_componentPath={component_path or '/'}, "
                f"framework={code_analysis.get('framework') or 'unknown'}, "
                f"port={code_analysis.get('port') or 'unknown'}, "
                f"startCommand={code_analysis.get('startCommand') or 'n/a'}"
            )

            # Stored/prevalidated Dockerfile reuse is ONLY valid for env-var
            # rebuilds. Initial deployments and new commits must run the normal
            # planning path because component path, commands, framework, and
            # runtime contract may have changed.
            prevalidated = env_rebuild_mode and bool(
                (config or {}).get("_prevalidated_dockerfile_ready")
            )
            skip_ai_planner = env_rebuild_mode and bool(
                (config or {}).get("skip_ai_build_planner")
            )
            prevalidated_dockerfile = (
                resolve_component_dir(temp_dir, component_path) / "Dockerfile"
            )
            if prevalidated and prevalidated_dockerfile.exists():
                if skip_ai_planner or env_rebuild_mode:
                    print(
                        "→ Fast env rebuild: using cached Dockerfile/build plan; skipping AI Build Planner"
                    )
                elif (config or {}).get("skip_ai_build_planner"):
                    raise Exception(
                        "skip_ai_build_planner requested but cached Dockerfile was not ready"
                    )
                ai_build_plan = {
                    "framework": code_analysis.get("framework")
                    or (config or {}).get("framework")
                    or "unknown",
                    "component_path": component_path,
                    "port": (config or {}).get("port")
                    or code_analysis.get("port")
                    or 3000,
                    "build_command": code_analysis.get("buildCommand")
                    or (config or {}).get("build_command")
                    or "npm run build",
                    "start_command": code_analysis.get("startCommand")
                    or (config or {}).get("start_command")
                    or "node server.js",
                    "output_directory": code_analysis.get("outputDirectory") or "",
                }
            else:
                if env_rebuild_mode or skip_ai_planner:
                    raise Exception(
                        "Fast env rebuild cannot proceed: cached Dockerfile was not ready; AI planner skipped"
                    )
                ai_build_plan = await self._ai_prepare_build(
                    repo_dir=temp_dir,
                    deployment_type="ecs_app",
                    code_analysis=code_analysis,
                    config=config,
                    status_callback=status_callback,
                )

                # Static guardrail: catch obvious AI framework/build mismatches
                _manifest_dir = resolve_component_dir(temp_dir, component_path) if component_path else temp_dir
                _build_manifest = self._discover_repo_layout(str(_manifest_dir))
                _guardrail_errors = self._validate_build_plan_consistency(
                    ai_build_plan, _build_manifest
                )
                for _err in _guardrail_errors:
                    print(f"  ⚠ Build plan guardrail: {_err}")

            framework = ai_build_plan.get(
                "framework", code_analysis.get("framework", "unknown")
            ).lower()
            print(
                f"→ Build plan summary: framework={framework or 'unknown'}, "
                f"component_path={ai_build_plan.get('component_path') or '/'}, "
                f"port={ai_build_plan.get('port') or 'unknown'}, "
                f"start_command={ai_build_plan.get('start_command') or 'n/a'}, "
                f"output_directory={ai_build_plan.get('output_directory') or 'n/a'}"
            )

            ai_component_path = self._normalize_component_path_hint(
                Path(temp_dir),
                ai_build_plan.get("component_path", ""),
            )
            if ai_component_path and (Path(temp_dir) / ai_component_path).exists():
                component_path = ai_component_path
            # Otherwise keep the original component_path from code_analysis

            # ── Resolve the TRUE component path with recursive descent ─────
            # Handles monorepos with nested dirs like backend/backend/package.json
            # or even backend/backend/backend/bapi/package.json
            # MUST run before file modifications / Dockerfile generation so
            # everything targets the correct directory.
            original_component_path = component_path  # save before resolution
            component_path = self._resolve_build_component_path(
                temp_dir, component_path
            )
            print(
                f"→ Build component resolution: requested={original_component_path or '/'}, "
                f"resolved={component_path or '/'}"
            )
            # Write back so buildspec generator, _ensure_dockerfile, etc. all see it
            code_analysis["componentPath"] = component_path

            # Persist the corrected path back to Firestore so downstream consumers
            # (fullstack orchestrator, env update, etc.) use the resolved path
            if component_path and component_path != original_component_path:
                try:
                    from core.database.firebase import initialize_store

                    db = initialize_store()
                    app_ref = db.collection("applications").document(app_id)
                    app_snap = await asyncio.to_thread(app_ref.get)
                    if app_snap.exists:
                        components = app_snap.to_dict().get("deployableComponents", [])
                        for comp in components:
                            if comp.get("path") == original_component_path:
                                comp["path"] = component_path
                        await asyncio.to_thread(
                            app_ref.update, {"deployableComponents": components}
                        )
                        print(
                            f"✓ Persisted corrected component path to Firestore: {original_component_path} → {component_path}"
                        )
                except Exception as e:
                    print(f"⚠ Could not persist corrected path to Firestore: {e}")

            # Merge AI results into code_analysis for downstream use
            build_dir_for_plan = Path(temp_dir)
            if component_path:
                build_dir_for_plan = build_dir_for_plan / component_path
            code_analysis = {
                **code_analysis,
                "framework": framework,
                "port": config.get("port")
                or ai_build_plan.get("port", code_analysis.get("port", 3000)),
                "buildCommand": self._normalize_build_command(
                    ai_build_plan.get("build_command")
                    or code_analysis.get("buildCommand")
                ),
                "startCommand": self._normalize_start_command(
                    ai_build_plan.get("start_command")
                    or code_analysis.get("startCommand")
                ),
                "outputDirectory": ai_build_plan.get(
                    "output_directory", code_analysis.get("outputDirectory", "")
                ),
                "componentPath": component_path,  # preserve resolved path
            }
            code_analysis = self._sanitize_runtime_plan(
                code_analysis, build_dir_for_plan
            )
            print(
                f"→ Final build plan: framework={code_analysis.get('framework') or 'unknown'}, "
                f"componentPath={code_analysis.get('componentPath') or '/'}, "
                f"port={code_analysis.get('port') or 'unknown'}, "
                f"buildCommand={code_analysis.get('buildCommand') or 'n/a'}, "
                f"startCommand={code_analysis.get('startCommand') or 'n/a'}"
            )

            if status_callback:
                await status_callback(
                    "build_agent", "preparing", "Preparing Docker build environment..."
                )

            build_dir = resolve_component_dir(temp_dir, component_path)

            # Fetch user-defined env vars from Firestore ONCE (used for both Dockerfile and buildspec)
            user_env_vars = []
            try:
                from core.database.firebase import initialize_store

                db = initialize_store()
                app_doc = db.collection("applications").document(app_id).get()
                if app_doc.exists:
                    user_env_vars = app_doc.to_dict().get("environment_variables", [])
                    if user_env_vars:
                        print(
                            f"✓ Found {len(user_env_vars)} env vars for build: {[v.get('key') for v in user_env_vars]}"
                        )
            except Exception as e:
                print(f"⚠ Could not fetch env vars for build: {e}")

            if env_rebuild_mode and (config or {}).get("skip_ai_dockerfile_generation"):
                dockerfile_source = "cached"
                if not (build_dir / "Dockerfile").exists():
                    raise Exception(
                        "Fast env rebuild cannot proceed: cached Dockerfile missing after path resolution"
                    )
            else:
                dockerfile_source = await self._resolve_ai_first_dockerfile(
                    build_dir=str(build_dir),
                    deployment_type="ecs_app",
                    code_analysis=code_analysis,
                    config={
                        **(config or {}),
                        # Used by the post-process to inject ARG/ENV for
                        # every non-secret env var. Read by
                        # _inject_env_args_into_dockerfile via config.
                        "_env_vars_for_dockerfile": user_env_vars,
                    },
                    ai_build_plan=ai_build_plan,
                    env_vars=user_env_vars,
                    status_callback=status_callback,
                )
            dockerfile_source_for_contract = dockerfile_source
            print(
                f"→ Runtime contract: framework={code_analysis.get('framework') or 'unknown'}, "
                f"runtimeFamily={self._runtime_family(code_analysis.get('framework'))}, "
                f"port={code_analysis.get('port') or config.get('port') or 'unknown'}, "
                f"startCommand={code_analysis.get('startCommand') or 'n/a'}, "
                f"health_check_path={code_analysis.get('health_check_path') or config.get('health_check_path') or 'none'}, "
                f"dockerfileSource={dockerfile_source}"
            )

            if status_callback:
                await status_callback(
                    "build_agent",
                    "prepared",
                    "✓ Dockerfile ready — starting Docker build...",
                )

            # Step 3: Use CodeBuild to build Docker image and push to ECR
            if not reused_existing_image:
                if status_callback:
                    await status_callback(
                        "build_agent",
                        "building",
                        "Building Docker image with AWS CodeBuild...",
                    )

                codebuild = CodeBuildService(session=session)

                # Ensure CodeBuild IAM role and artifacts bucket
                role_arn = await codebuild.ensure_codebuild_role()
                artifacts_bucket = await codebuild.ensure_artifacts_bucket()

                # Ensure CodeBuild role can access ECR
                await self._ensure_ecr_permissions(session, role_arn)

                # Defensive: ensure ECR repo actually exists before starting build.
                # The infrastructure agent may have reported success but the repo
                # could be missing due to eventual consistency or cross-account issues.
                ecr_client = session.client("ecr")
                repo_name = ecr_resource.get("name", f"opsynth-{app_id}")
                try:
                    ecr_client.describe_repositories(repositoryNames=[repo_name])
                    print(f"✓ ECR repository verified: {repo_name}")
                except ecr_client.exceptions.RepositoryNotFoundException:
                    print(f"⚠ ECR repository missing — creating now: {repo_name}")
                    try:
                        _resp = ecr_client.create_repository(
                            repositoryName=repo_name,
                            imageScanningConfiguration={"scanOnPush": True},
                            encryptionConfiguration={"encryptionType": "AES256"},
                        )
                        # Update repo_uri from the actual creation response
                        repo_uri = _resp["repository"]["repositoryUri"]
                        deploy_image_uri = f"{repo_uri}:{deploy_image_tag}"
                        print(f"✓ ECR repository created: {repo_uri}")
                    except Exception as _e:
                        print(f"⚠ Could not create ECR repository: {_e}")
                except Exception as _e:
                    print(f"⚠ ECR repository check failed: {_e}")

                # Snapshot the exact source tree before upload so it survives temp cleanup
                try:
                    _proj_name = config.get("repo_name") or app_id
                    snapshot_repo(
                        _proj_name, app_id, temp_dir, label="codebuild_source"
                    )
                except Exception as e:
                    print(f"  ⚠ Could not snapshot repo: {e}")

                # Upload source (includes the Dockerfile with ARG/ENV lines)
                source_key = codebuild.upload_source(
                    local_dir=temp_dir,
                    app_id=app_id,
                    artifacts_bucket=artifacts_bucket,
                )

                # Generate Docker buildspec (with --build-arg flags matching the Dockerfile ARGs)
                region = session.region_name or "us-east-1"
                account_id = session.client("sts").get_caller_identity()["Account"]
                container_port = code_analysis.get("port") or config.get("port", 3000)

                docker_buildspec = self._generate_docker_buildspec(
                    repo_uri=repo_uri,
                    region=region,
                    account_id=account_id,
                    component_path=component_path,
                    container_port=container_port,
                    env_vars=user_env_vars,
                    app_id=app_id,
                    immutable_only=env_rebuild_mode,
                    framework=code_analysis.get("framework", ""),
                    build_command=code_analysis.get("buildCommand", ""),
                )

                # Create Docker build project
                project_name = f"opsynth-docker-{app_id}"

                project_params = dict(
                    name=project_name,
                    description=f"OpSynth Docker build for app {app_id}",
                    source={
                        "type": "S3",
                        "location": f"{artifacts_bucket}/{source_key}",
                        "buildspec": docker_buildspec,
                    },
                    artifacts={
                        "type": "NO_ARTIFACTS",  # Docker build pushes to ECR, no S3 artifacts
                    },
                    environment={
                        "type": "LINUX_CONTAINER",
                        "image": "aws/codebuild/amazonlinux2-x86_64-standard:5.0",
                        "computeType": "BUILD_GENERAL1_SMALL",
                        "privilegedMode": True,  # Required for Docker builds
                        "environmentVariables": [
                            {
                                "name": "AWS_DEFAULT_REGION",
                                "value": region,
                                "type": "PLAINTEXT",
                            },
                            {
                                "name": "AWS_ACCOUNT_ID",
                                "value": account_id,
                                "type": "PLAINTEXT",
                            },
                            {
                                "name": "IMAGE_REPO_NAME",
                                "value": ecr_resource.get("name", f"opsynth-{app_id}"),
                                "type": "PLAINTEXT",
                            },
                            {
                                "name": "IMAGE_TAG",
                                "value": deploy_image_tag,
                                "type": "PLAINTEXT",
                            },
                            {
                                "name": "ECR_REPO_URI",
                                "value": repo_uri,
                                "type": "PLAINTEXT",
                            },
                        ],
                    },
                    serviceRole=role_arn,
                    timeoutInMinutes=20,
                    tags=[
                        {"key": "opsynth:app_id", "value": app_id},
                        {"key": "opsynth:managed", "value": "true"},
                        {"key": "opsynth:build_type", "value": "docker"},
                    ],
                    logsConfig={
                        "cloudWatchLogs": {
                            "status": "ENABLED",
                            "groupName": f"/opsynth/builds/{app_id}",
                            "streamName": "docker-build",
                        }
                    },
                    # NOTE: We use LOCAL cache instead of S3 cache here. AWS
                    # CodeBuild's `cache.location` field for type=S3 has been
                    # rejecting our `<bucket>/<prefix>` value with the generic
                    # "Invalid cache: location must be a valid S3 bucket, followed
                    # by slash and the prefix" error in this account. LOCAL caching
                    # is what every other CodeBuild project in this codebase uses
                    # (`codebuild_service.py`, `repo_analysis_service.py`,
                    # `scripts/setup_analysis_infrastructure.py`), it is free, and
                    # for Docker layer caching it is actually preferable since the
                    # build host keeps the layer cache warm between consecutive
                    # builds on the same fleet.
                    cache={
                        "type": "LOCAL",
                        "modes": ["LOCAL_DOCKER_LAYER_CACHE", "LOCAL_SOURCE_CACHE"],
                    },
                )

                # Pass commit hash to CodeBuild so the buildspec can tag the image correctly
                # (S3 source does not set CODEBUILD_RESOLVED_SOURCE_VERSION to the git SHA)
                if commit_hash:
                    project_params["environment"]["environmentVariables"].append(
                        {
                            "name": "COMMIT_HASH",
                            "value": commit_hash,
                            "type": "PLAINTEXT",
                        }
                    )

                cb = session.client("codebuild")

                try:
                    cb.create_project(**project_params)
                    print(f"✓ Docker CodeBuild project created: {project_name}")
                except cb.exceptions.ResourceAlreadyExistsException:
                    update_params = {
                        "name": project_name,
                        "description": project_params["description"],
                        "source": project_params["source"],
                        "artifacts": project_params["artifacts"],
                        "environment": project_params["environment"],
                        "serviceRole": project_params["serviceRole"],
                        "timeoutInMinutes": project_params["timeoutInMinutes"],
                        "logsConfig": project_params["logsConfig"],
                        "cache": project_params["cache"],
                    }
                    cb.update_project(**update_params)
                    print(
                        f"→ Docker CodeBuild project already exists, updated with latest source/buildspec: {project_name}"
                    )

                # Start the build
                if status_callback:
                    await status_callback(
                        "build_agent",
                        "building",
                        "Docker build started in AWS CodeBuild...",
                    )

                # Inject user env vars into the CodeBuild host so `npm run build`
                # bakes them into static Next.js/React bundles properly.
                _LOCALHOST_PATTERNS = ["localhost", "127.0.0.1", "0.0.0.0"]
                _SECRET_KEY_PATTERNS = [
                    "MONGODB_URI",
                    "DATABASE_URL",
                    "DB_PASSWORD",
                    "SECRET",
                    "PRIVATE_KEY",
                    "API_KEY",
                    "ACCESS_TOKEN",
                    "AUTH_TOKEN",
                ]
                
                env_overrides = []
                for env_var in (user_env_vars or []):
                    key = env_var.get("key", "") if isinstance(env_var, dict) else ""
                    val = env_var.get("value", "") if isinstance(env_var, dict) else ""
                    if not key or not val:
                        continue
                    if any(secret_key in key.upper() for secret_key in _SECRET_KEY_PATTERNS):
                        continue
                    if any(pattern in str(val) for pattern in _LOCALHOST_PATTERNS):
                        continue
                    env_overrides.append({
                        "name": key,
                        "value": str(val),
                        "type": "PLAINTEXT"
                    })

                start_params = {"projectName": project_name}
                if env_overrides:
                    start_params["environmentVariablesOverride"] = env_overrides

                response = cb.start_build(**start_params)
                build_id = response["build"]["id"]
                print(f"→ Docker build started: {build_id}")

                # Monitor build
                _proj_name = config.get("repo_name") or app_id
                result = await self._monitor_codebuild(
                    cb_client=cb,
                    build_id=build_id,
                    logs_client=session.client("logs"),
                    status_callback=status_callback,
                    project_name=_proj_name,
                    app_id=app_id,
                )

                if result.get("status") != "SUCCEEDED":
                    raise Exception(
                        f"Docker build failed: {result.get('status')} — "
                        f"{result.get('error', 'Check CodeBuild logs for details')}"
                    )

                print(f"✓ Docker image built and pushed to ECR: {deploy_image_uri}")
                image_detail = self._wait_for_ecr_image_ready(
                    ecr_client=ecr_client,
                    repository_name=repo_name,
                    image_tag=deploy_image_tag,
                )
                image_digest = (image_detail or {}).get("imageDigest", "")
                if image_digest:
                    deploy_image_uri = f"{repo_uri}@{image_digest}"
                    print(
                        f"â†’ ECS will deploy immutable image digest: {deploy_image_uri}"
                    )

                # Cache the Dockerfile we just built (with the
                # post-processed env-arg block) for the env-var fast
                # path. Keyed by commit_sha so new commits
                # automatically invalidate the cache.
                try:
                    from core.services.application_dockerfile_cache import (
                        set_cached_dockerfile,
                    )

                    dockerfile_path = build_dir / "Dockerfile"
                    if dockerfile_path.exists():
                        df_text = dockerfile_path.read_text(encoding="utf-8")
                        dockerfile_text_for_contract = df_text
                        set_cached_dockerfile(
                            app_id=app_id,
                            commit_sha=commit_hash or "",
                            dockerfile_text=df_text,
                            source=dockerfile_source_for_contract or "ai_generated",
                        )
                except Exception as _cache_exc:
                    # Best-effort: never fail the build because the
                    # cache write failed. The next env-var update
                    # without a cache hit will simply fall back to
                    # the full pipeline.
                    print(f"  ⚠ Dockerfile cache write skipped: {_cache_exc}")
            else:
                print(
                    f"→ Reusing existing image {repo_uri}:latest and re-validating ECS deployment"
                )

            # Step 4: Force new ECS deployment to pull the new image
            if ecs_service_resource and ecs_cluster_resource:
                if status_callback:
                    await status_callback(
                        "build_agent",
                        "deploying",
                        "Triggering ECS service update with new image...",
                    )

                ecs_client = session.client("ecs")
                cluster_name = ecs_cluster_resource.get("name")
                service_name = ecs_service_resource.get("name")

                # Re-register task definition with fresh env vars from SSM
                try:
                    # Get current service to find task definition
                    svc_desc = ecs_client.describe_services(
                        cluster=cluster_name, services=[service_name]
                    )
                    current_task_def_arn = svc_desc["services"][0]["taskDefinition"]

                    # Get current task definition
                    task_def = ecs_client.describe_task_definition(
                        taskDefinition=current_task_def_arn
                    )["taskDefinition"]

                    # Build fresh environment — use detected port, not hardcoded 3000
                    container_port = code_analysis.get("port") or config.get(
                        "port", 3000
                    )
                    # HOSTNAME=0.0.0.0 is required for Next.js standalone — without
                    # it the Node server binds to localhost inside Fargate and the
                    # ALB target group never reports healthy (every request -> 503).
                    # Harmless for runtimes that ignore HOSTNAME.
                    container_env = [
                        {"name": "PORT", "value": str(container_port)},
                        {"name": "HOSTNAME", "value": "0.0.0.0"},
                        {"name": "NODE_ENV", "value": "production"},
                    ]
                    container_secrets = []

                    try:
                        from core.database.firebase import initialize_store

                        db = initialize_store()
                        app_doc = db.collection("applications").document(app_id).get()
                        if app_doc.exists:
                            app_data_fresh = app_doc.to_dict()
                            ssm_arns = app_data_fresh.get("ssm_env_arns", {})

                            if ssm_arns:
                                # Use SSM secrets (ECS pulls from SSM at runtime)
                                for key, arn in ssm_arns.items():
                                    container_secrets.append(
                                        {"name": key, "valueFrom": arn}
                                    )
                                print(
                                    f"✓ Referencing {len(container_secrets)} env vars from SSM"
                                )
                            else:
                                # Fallback: inject from Firestore directly
                                user_env_vars = app_data_fresh.get(
                                    "environment_variables", []
                                )
                                for env_var in user_env_vars:
                                    key = env_var.get("key", "")
                                    value = env_var.get("value", "")
                                    if key and not env_var.get("is_secret", False):
                                        container_env.append(
                                            {"name": key, "value": str(value)}
                                        )
                                if user_env_vars:
                                    print(
                                        f"✓ Injecting {len(user_env_vars)} env vars (no SSM)"
                                    )
                    except Exception as e:
                        print(f"⚠ Could not fetch env vars: {e}")

                    # Defense in depth: scan cloned source for env vars the code
                    # actually uses but aren't yet in container_env. This catches
                    # vars that code_analyzer missed or that the user didn't add.
                    try:
                        existing_env_keys = {e["name"] for e in container_env}
                        scanned_vars = self._scan_local_source_for_env_vars(
                            temp_dir, component_path
                        )
                        missing_vars = [
                            v for v in scanned_vars if v not in existing_env_keys
                        ]
                        if missing_vars:
                            # Add with empty string so the var IS defined (prevents
                            # runtime crashes from undefined access). The orchestrator
                            # or env_resolver should have already set real values.
                            for var_name in missing_vars:
                                container_env.append({"name": var_name, "value": ""})
                            print(
                                f"  ✓ Local scan: added {len(missing_vars)} missing env vars to task def: {missing_vars[:10]}{'...' if len(missing_vars) > 10 else ''}"
                            )
                        else:
                            print(
                                f"  ✓ Local scan: all source-referenced env vars already in task definition"
                            )
                    except Exception as e:
                        print(f"  ⚠ Local env var scan failed (non-blocking): {e}")

                    # Update container definition with fresh env + new image
                    container_defs = task_def["containerDefinitions"]
                    for container in container_defs:
                        if container["name"] == "app":
                            container["environment"] = container_env
                            container["image"] = deploy_image_uri
                            container["portMappings"] = [
                                {
                                    "containerPort": int(container_port),
                                    "protocol": "tcp",
                                }
                            ]
                            if container_secrets:
                                # PORT, HOSTNAME, NODE_ENV must match infrastructure config
                                # Never let user-supplied SSM values override these.
                                protected_keys = {"PORT", "HOSTNAME", "NODE_ENV"}
                                container_secrets = [
                                    s
                                    for s in container_secrets
                                    if s["name"] not in protected_keys
                                ]

                                # ECS requires unique names across environment + secrets
                                ssm_keys = {s["name"] for s in container_secrets}
                                container["environment"] = [
                                    e
                                    for e in container["environment"]
                                    if e["name"] not in ssm_keys
                                ]
                                if container_secrets:
                                    container["secrets"] = container_secrets
                                elif "secrets" in container:
                                    del container["secrets"]
                            elif "secrets" in container:
                                del container["secrets"]
                            _env_names = sorted(
                                env_var.get("name")
                                for env_var in container.get("environment", [])
                                if env_var.get("name")
                            )
                            _secret_names = sorted(
                                secret.get("name")
                                for secret in container.get("secrets", [])
                                if secret.get("name")
                            )
                            _command = container.get("command") or []
                            _entry_point = container.get("entryPoint") or []
                            _port_env = next(
                                (
                                    env_var.get("value")
                                    for env_var in container.get("environment", [])
                                    if env_var.get("name") == "PORT"
                                ),
                                None,
                            )
                            print(
                                f"→ ECS task runtime: entryPoint={_entry_point or 'image-default'}, "
                                f"command={_command or 'image-default'}, PORT={_port_env or 'missing'}, "
                                f"envKeys={_env_names[:10]}{'...' if len(_env_names) > 10 else ''}, "
                                f"secretKeys={_secret_names[:10]}{'...' if len(_secret_names) > 10 else ''}"
                            )

                    # Register new task definition revision — preserve ALL fields
                    new_task_def = {
                        "family": task_def["family"],
                        "networkMode": task_def["networkMode"],
                        "requiresCompatibilities": task_def["requiresCompatibilities"],
                        "cpu": task_def["cpu"],
                        "memory": task_def["memory"],
                        "executionRoleArn": task_def["executionRoleArn"],
                        "taskRoleArn": task_def.get("taskRoleArn") or None,
                        "containerDefinitions": container_defs,
                        "volumes": task_def.get("volumes", []),
                        "pidMode": task_def.get("pidMode"),
                        "ipcMode": task_def.get("ipcMode"),
                        "proxyConfiguration": task_def.get("proxyConfiguration"),
                        "inferenceAccelerators": task_def.get("inferenceAccelerators"),
                        "ephemeralStorage": task_def.get("ephemeralStorage"),
                        "runtimePlatform": task_def.get("runtimePlatform"),
                    }
                    # Remove None values (AWS API rejects them)
                    new_task_def = {
                        k: v for k, v in new_task_def.items() if v is not None
                    }
                    # Retry on IAM propagation lag (roles already exist but
                    # ECS may still hit a transient "Unable to assume role").
                    result = None
                    for _attempt in range(1, 4):
                        try:
                            result = ecs_client.register_task_definition(**new_task_def)
                            break
                        except ecs_client.exceptions.ClientError as _e:
                            _msg = str(_e).lower()
                            if "unable to assume role" in _msg or "assume role" in _msg:
                                _wait = _attempt * 5
                                print(
                                    f"⚠ ECS cannot assume role yet (attempt {_attempt}/3), retrying in {_wait}s…"
                                )
                                time.sleep(_wait)
                            else:
                                raise
                    if result is None:
                        raise Exception(
                            "register_task_definition failed after 3 attempts — IAM role not assumable."
                        )
                    new_task_def_arn = result["taskDefinition"]["taskDefinitionArn"]
                    print(f"✓ New task definition registered: {new_task_def_arn}")

                    # Update service with new task definition
                    ecs_client.update_service(
                        cluster=cluster_name,
                        service=service_name,
                        taskDefinition=new_task_def_arn,
                        forceNewDeployment=True,
                    )
                except Exception as e:
                    print(
                        f"⚠ Could not update task definition, falling back to force redeploy: {e}"
                    )
                    ecs_client.update_service(
                        cluster=cluster_name,
                        service=service_name,
                        forceNewDeployment=True,
                    )

                _target_group_arn = (
                    target_group_resource.get("arn") if target_group_resource else None
                )
                print(f"✓ ECS service update triggered: {service_name}")
                print(
                    f"→ ECS deployment target: cluster={cluster_name}, service={service_name}, "
                    f"taskDefinition={new_task_def_arn.split('/')[-1] if new_task_def_arn else 'unchanged'}, "
                    f"image={deploy_image_uri}, targetGroup={_target_group_arn or 'none'}"
                )

                # Wait for the new tasks to actually start before declaring success.
                # Without this, the monitoring agent marks the deployment complete
                # while the ALB still has zero healthy targets.
                print("→ Waiting for ECS service to stabilize with new image...")
                _max_wait = 300
                _poll = 15
                _elapsed = 0
                _stabilized = False
                _seen_event_ids = set()
                _last_task_reason = None
                _last_target_reason = None
                _elbv2_client = (
                    session.client("elbv2") if target_group_resource else None
                )
                _target_group_arn = (
                    target_group_resource.get("arn") if target_group_resource else None
                )
                while _elapsed < _max_wait:
                    try:
                        _desc = ecs_client.describe_services(
                            cluster=cluster_name, services=[service_name]
                        )
                        _svc = _desc["services"][0] if _desc["services"] else None
                        _running = _svc.get("runningCount", 0) if _svc else 0
                        _desired = _svc.get("desiredCount", 1) if _svc else 1
                        _pending = _svc.get("pendingCount", 0) if _svc else 0
                        _deployments = _svc.get("deployments", []) if _svc else []
                        _primary = next(
                            (d for d in _deployments if d.get("status") == "PRIMARY"),
                            _deployments[0] if _deployments else {},
                        )
                        _rollout = _primary.get("rolloutState") or _primary.get(
                            "status", "unknown"
                        )
                        _task_def = (_primary.get("taskDefinition") or "").split("/")[
                            -1
                        ]
                        _healthy = None
                        for _event in _svc.get("events", [])[:3] if _svc else []:
                            _event_id = _event.get("id")
                            if _event_id and _event_id not in _seen_event_ids:
                                _seen_event_ids.add(_event_id)
                                print(f"  → ECS event: {_event.get('message')}")
                        try:
                            _stopped = ecs_client.list_tasks(
                                cluster=cluster_name,
                                serviceName=service_name,
                                desiredStatus="STOPPED",
                                maxResults=5,
                            ).get("taskArns", [])
                            if _stopped:
                                _tasks = ecs_client.describe_tasks(
                                    cluster=cluster_name, tasks=_stopped
                                ).get("tasks", [])
                                for _task in _tasks[:2]:
                                    _reason_parts = [
                                        _task.get("stoppedReason") or "stopped"
                                    ]
                                    for _container in _task.get("containers", []):
                                        if _container.get("reason"):
                                            _reason_parts.append(
                                                _container.get("reason")
                                            )
                                        if _container.get("exitCode") is not None:
                                            _reason_parts.append(
                                                f"exitCode={_container.get('exitCode')}"
                                            )
                                    _reason = " | ".join(
                                        str(p) for p in _reason_parts if p
                                    )
                                    if _reason and _reason != _last_task_reason:
                                        _last_task_reason = _reason
                                        print(f"  → Stopped task reason: {_reason}")
                                        break
                        except Exception as _task_err:
                            print(
                                f"  ⚠ Could not inspect stopped ECS tasks: {_task_err}"
                            )
                        if _elbv2_client and _target_group_arn:
                            try:
                                _health = _elbv2_client.describe_target_health(
                                    TargetGroupArn=_target_group_arn
                                ).get("TargetHealthDescriptions", [])
                                _healthy = sum(
                                    1
                                    for _target in _health
                                    if _target.get("TargetHealth", {}).get("State")
                                    == "healthy"
                                )
                                for _target in _health[:3]:
                                    _target_health = _target.get("TargetHealth", {})
                                    _target_id = _target.get("Target", {}).get(
                                        "Id", "unknown-target"
                                    )
                                    _state = _target_health.get("State", "unknown")
                                    _reason = _target_health.get("Reason", "")
                                    _description = _target_health.get("Description", "")
                                    _target_msg = f"{_target_id} {_state} {_reason} {_description}".strip()
                                    if (
                                        _target_msg
                                        and _target_msg != _last_target_reason
                                    ):
                                        _last_target_reason = _target_msg
                                        print(f"  → Target health: {_target_msg}")
                                        break
                            except Exception as _target_err:
                                print(
                                    f"  ⚠ Could not inspect target health: {_target_err}"
                                )
                        _health_text = (
                            f", healthyTargets={_healthy}"
                            if _healthy is not None
                            else ""
                        )
                        print(
                            f"  → ECS status: running={_running}, pending={_pending}, desired={_desired}{_health_text}, rollout={_rollout}, taskDef={_task_def}"
                        )
                        _target_td_ok = True
                        if new_task_def_arn:
                            _target_td_ok = (
                                _primary.get("taskDefinition") == new_task_def_arn
                            )
                            if _primary.get("taskDefinition") and not _target_td_ok:
                                raise Exception(
                                    f"ECS PRIMARY deployment changed away from target task definition: "
                                    f"target={new_task_def_arn}, primary={_primary.get('taskDefinition')}"
                                )
                        _rollout_done = str(_rollout).upper() in {
                            "COMPLETED",
                            "PRIMARY",
                        }
                        if (
                            _target_td_ok
                            and _rollout_done
                            and _running >= _desired
                            and _desired > 0
                            and _pending == 0
                            and (_healthy is None or _healthy >= _desired)
                        ):
                            print(
                                f"  ✓ ECS rollout complete after {_elapsed}s ({_running}/{_desired} tasks running, rollout={_rollout})"
                            )
                            _stabilized = True
                            break
                    except Exception as _wait_err:
                        print(f"  ⚠ ECS stabilization poll failed: {_wait_err}")
                    await asyncio.sleep(_poll)
                    _elapsed += _poll
                    print(f"  → Still waiting for ECS stabilization... ({_elapsed}s)")

                if not _stabilized:
                    print(
                        f"✗ ECS stabilization summary: cluster={cluster_name}, service={service_name}, "
                        f"taskDefinition={_task_def or 'unknown'}, lastStoppedReason={_last_task_reason or 'none'}, "
                        f"lastTargetHealth={_last_target_reason or 'none'}, targetGroup={_target_group_arn or 'none'}"
                    )
                    raise Exception(
                        f"ECS service did not stabilize within {_max_wait}s after image deployment."
                    )

                if status_callback:
                    await status_callback(
                        "build_agent",
                        "deployed",
                        "Docker image deployed! ECS service is pulling the new image...",
                    )

            if not dockerfile_text_for_contract:
                try:
                    dockerfile_path = build_dir / "Dockerfile"
                    if dockerfile_path.exists():
                        dockerfile_text_for_contract = dockerfile_path.read_text(
                            encoding="utf-8"
                        )
                except Exception:
                    pass

            # Also tag ECR image with commit hash explicitly for rollback safety.
            # Env rebuilds deliberately do NOT overwrite the short commit tag.
            if commit_hash and not reused_existing_image and not env_rebuild_mode:
                try:
                    short_hash = commit_hash[:7]
                    _manifest = (
                        ecr_client.batch_get_image(
                            repositoryName=repo_name,
                            imageIds=[{"imageTag": deploy_image_tag}],
                        )
                        .get("images", [{}])[0]
                        .get("imageManifest")
                    )
                    if _manifest:
                        ecr_client.put_image(
                            repositoryName=repo_name,
                            imageTag=short_hash,
                            imageManifest=_manifest,
                        )
                        print(
                            f"✓ ECR image also tagged with commit: {repo_name}:{short_hash}"
                        )
                except Exception as _tag_err:
                    print(
                        f"⚠ Could not add commit hash tag to ECR image (non-critical): {_tag_err}"
                    )

            return {
                "status": "success",
                "build_type": "docker",
                "image_uri": deploy_image_uri,
                "image_tag": deploy_image_tag,
                "build_id": build_id,
                "commit_hash": commit_hash,
                "reused": reused_existing_image,
                "task_definition_arn": locals().get("new_task_def_arn"),
                "image_digest": image_digest,
                "component_path": code_analysis.get("componentPath", ""),
                "framework": code_analysis.get("framework", ""),
                "port": code_analysis.get("port") or config.get("port") or 3000,
                "build_command": code_analysis.get("buildCommand", ""),
                "start_command": code_analysis.get("startCommand", ""),
                "output_directory": code_analysis.get("outputDirectory", ""),
                "dockerfile_text": dockerfile_text_for_contract,
                "dockerfile_source": dockerfile_source_for_contract,
                "build_arg_var_names": self._filter_buildable_env_vars(user_env_vars),
            }

        finally:
            # Clean up only if we cloned it ourselves
            if not repo_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)

    # ── Static Site: Build & Upload to S3 ──────────────────────────────

    async def _build_and_upload_static_site(
        self,
        session: boto3.Session,
        app_id: str,
        provisioned_resources: List[Dict[str, Any]],
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        status_callback: Optional[Callable] = None,
        repo_dir: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Build static site using CodeBuild and upload to S3.
        Then invalidate CloudFront cache.
        """
        from core.services.codebuild_service import CodeBuildService

        # Extract resource info
        s3_resource = next(
            (r for r in provisioned_resources if r.get("type") == "s3"), None
        )
        cloudfront_resource = next(
            (r for r in provisioned_resources if r.get("type") == "cloudfront"), None
        )

        if not s3_resource:
            raise Exception("S3 bucket not found in provisioned resources")

        bucket_name = s3_resource.get("name")

        # Step 1: Get source — reuse pre-cloned directory or clone fresh
        if repo_dir:
            temp_dir = repo_dir
            print(f"→ Using pre-cloned repository: {temp_dir}")
        else:
            if status_callback:
                await status_callback(
                    "build_agent",
                    "cloning",
                    "Cloning source repository for static build...",
                )
            temp_dir = await self._clone_repository(
                app_id,
                code_analysis,
                status_callback,
                session,
                source_commit_sha=(config or {}).get("commit_sha"),
            )

        try:
            # Step 2: AI-driven build preparation
            if status_callback:
                await status_callback(
                    "build_agent",
                    "analyzing",
                    "AI is analyzing your project to prepare the build...",
                )

            codebuild = CodeBuildService(session=session)
            s3_client = session.client("s3")

            component_path = code_analysis.get("componentPath", "").lstrip("/\\")

            # Use AI to analyze the repo and determine everything needed to build
            ai_build_plan = await self._ai_prepare_build(
                repo_dir=temp_dir,
                deployment_type="static_site",
                code_analysis=code_analysis,
                config=config,
                status_callback=status_callback,
            )

            framework = ai_build_plan.get(
                "framework", code_analysis.get("framework", "unknown")
            ).lower()
            raw_build_cmd = ai_build_plan.get("build_command") or code_analysis.get(
                "buildCommand"
            )
            build_cmd = (
                self._normalize_build_command(raw_build_cmd) if raw_build_cmd else None
            )
            output_dir = ai_build_plan.get("output_directory", "")
            component_path = self._resolve_component_path(
                repo_dir=Path(temp_dir),
                preferred_path=ai_build_plan.get("component_path", component_path),
                selected_component=(config.get("selected_component") or ""),
            )
            ai_buildspec = ai_build_plan.get("buildspec")

            print(
                f"  ✓ AI build plan: framework={framework}, output={output_dir}, cmd={build_cmd}"
            )

            # Apply any file modifications the AI determined are necessary
            file_modifications = ai_build_plan.get("file_modifications", [])
            if file_modifications:
                source_dir = Path(temp_dir)
                if component_path:
                    source_dir = source_dir / component_path

                for mod in file_modifications:
                    file_name = (
                        mod.get("file") or mod.get("filename") or mod.get("path")
                    )
                    if not file_name:
                        print(
                            f"  ⚠ Skipping file modification with no file name: {list(mod.keys())}"
                        )
                        continue

                    # Security: reject path traversal
                    if ".." in file_name or file_name.startswith("/"):
                        print(f"  ⚠ Skipping {file_name}: path traversal not allowed")
                        continue

                    # AI models sometimes use different key names for the content
                    new_content = (
                        mod.get("content")
                        or mod.get("new_content")
                        or mod.get("code")
                        or mod.get("body")
                    )
                    if not new_content:
                        print(
                            f"  ⚠ Skipping {file_name}: no content provided (keys: {list(mod.keys())})"
                        )
                        continue

                    # Validate file size (reject >100KB AI-generated files)
                    if len(new_content) > 100_000:
                        print(
                            f"  ⚠ Skipping {file_name}: content too large ({len(new_content)} chars)"
                        )
                        continue

                    # Validate Dockerfile content. Use a precise regex so that
                    # the SAFE pattern `rm -rf /var/lib/apt/lists/*` is not
                    # mistakenly classified as dangerous (we only want to flag
                    # `rm -rf /` where `/` is the actual root, not a prefix of
                    # a named subdirectory).
                    if file_name.lower() == "dockerfile":
                        content_lower = new_content.lower()
                        if re.search(
                            r"rm\s+-rf\s+/(?:\s|$|[*.\"'])", content_lower, re.MULTILINE
                        ) or re.search(
                            r"chmod\s+777\s+/(?:\s|$|[*.\"'])",
                            content_lower,
                            re.MULTILINE,
                        ):
                            print(
                                f"  ⚠ Skipping {file_name}: dangerous command detected"
                            )
                            continue
                        if not any(
                            line.startswith("FROM") for line in new_content.splitlines()
                        ):
                            print(
                                f"  ⚠ Skipping {file_name}: no FROM instruction found"
                            )
                            continue
                        # Fix COPY with shell redirects (2>/dev/null || true) — invalid in Docker
                        import re as _re

                        if _re.search(r"COPY\s+.*\s+2>/dev/null", new_content):
                            print(
                                f"  ⚠ AI Dockerfile has COPY with shell redirect — fixing automatically"
                            )
                            # Strip everything from 2>/dev/null onwards on COPY lines
                            new_content = _re.sub(
                                r"(COPY\s+.+?)\s+2>/dev/null\s*\|\|\s*true",
                                r"\1",
                                new_content,
                            )
                            new_content = _re.sub(
                                r"(COPY\s+.+?)\s+2>/dev/null", r"\1", new_content
                            )
                        # Warn about multiple COPY --from=builder for different output dirs
                        copy_builder_dirs = _re.findall(
                            r"COPY\s+--from=builder\s+/app/(dist|build|out)/",
                            new_content,
                        )
                        if len(copy_builder_dirs) > 1:
                            print(
                                f"  ⚠ AI Dockerfile has multiple COPY --from=builder for dirs {copy_builder_dirs} — will be fixed by validation"
                            )

                    reason = mod.get("reason", "AI-determined modification")
                    file_path = source_dir / file_name
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    file_path.write_text(new_content, encoding="utf-8")
                    print(f"  ✓ Modified {file_name}: {reason}")

            project_dir = (
                Path(temp_dir) / component_path if component_path else Path(temp_dir)
            )
            pkg_path = project_dir / "package.json"
            pkg_data = None
            if pkg_path.exists():
                try:
                    pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
                except Exception as e:
                    print(
                        f"  ⚠ Failed to parse package.json for deployment inference: {e}"
                    )

            evidence = collect_project_evidence(project_dir)
            strategy = infer_node_deployment_strategy(
                package_json=pkg_data,
                framework_hint=framework,
                api_routes=code_analysis.get("apiRoutes", False),
                has_backend=code_analysis.get("hasBackend", False),
                root_files=evidence["root_files"],
                root_dirs=evidence["root_dirs"],
                existing_paths=evidence["existing_paths"],
                lockfiles=[
                    name
                    for name in evidence["root_files"]
                    if name in ("pnpm-lock.yaml", "yarn.lock", "package-lock.json")
                ],
            )

            requires_build = bool(strategy.get("requires_build"))
            install_cmd = strategy.get("install_command")
            static_source_dir = strategy.get("static_source_dir") or "."

            if not requires_build:
                source_to_upload = (
                    project_dir / static_source_dir
                    if static_source_dir not in (".", "")
                    else project_dir
                )
                if status_callback:
                    await status_callback(
                        "build_agent",
                        "uploading",
                        "Deploying static files directly without npm install/build...",
                    )
                file_count = self._upload_static_directory_to_s3(
                    s3_client=s3_client,
                    bucket_name=bucket_name,
                    source_dir=source_to_upload,
                )
                print(f"✓ Direct static upload completed from {source_to_upload}")

                if cloudfront_resource:
                    distribution_id = cloudfront_resource.get("name")
                    cf_client = session.client("cloudfront")
                    cf_client.create_invalidation(
                        DistributionId=distribution_id,
                        InvalidationBatch={
                            "Paths": {
                                "Quantity": 1,
                                "Items": ["/*"],
                            },
                            "CallerReference": f"opsynth-deploy-{app_id}-{int(asyncio.get_event_loop().time())}",
                        },
                    )

                if status_callback:
                    await status_callback(
                        "build_agent",
                        "deployed",
                        f"Static site deployed directly. {file_count} files uploaded to S3",
                    )

                self._validate_static_site_artifacts(
                    s3_client=s3_client,
                    bucket_name=bucket_name,
                    cloudfront_client=session.client("cloudfront")
                    if cloudfront_resource
                    else None,
                    distribution_id=cloudfront_resource.get("name")
                    if cloudfront_resource
                    else None,
                )

                return {
                    "status": "success",
                    "build_type": "static",
                    "files_uploaded": file_count,
                    "bucket": bucket_name,
                }

            # Ensure CodeBuild infrastructure
            role_arn = await codebuild.ensure_codebuild_role()
            artifacts_bucket = await codebuild.ensure_artifacts_bucket()

            # Upload source (after AI-driven config modifications)
            source_key = codebuild.upload_source(
                local_dir=temp_dir,
                app_id=app_id,
                artifacts_bucket=artifacts_bucket,
            )

            # Static builds have no runtime env layer, so env vars must be
            # present in CodeBuild for frameworks like Next/Vite/React that
            # inline public config at build time.
            static_env_vars = []
            try:
                from core.database.firebase import initialize_store

                db = initialize_store()
                app_doc = db.collection("applications").document(app_id).get()
                if app_doc.exists:
                    for env_var in (app_doc.to_dict() or {}).get(
                        "environment_variables", []
                    ):
                        key = env_var.get("key")
                        value = env_var.get("value")
                        if (
                            key
                            and value is not None
                            and not env_var.get("is_secret", False)
                        ):
                            static_env_vars.append(
                                {
                                    "name": key,
                                    "value": str(value),
                                    "type": "PLAINTEXT",
                                }
                            )
                if static_env_vars:
                    print(
                        f"✓ Passing {len(static_env_vars)} env vars to static CodeBuild"
                    )
            except Exception as e:
                print(f"⚠ Could not load static build env vars: {e}")

            # Create/update CodeBuild project targeting the hosting bucket
            build_config = {
                "framework": framework,
                "build_command": build_cmd,
                "install_command": install_cmd,
                "output_directory": output_dir,
                "static_source_dir": static_source_dir,
                "node_version": ai_build_plan.get("node_version", "18"),
                "ai_buildspec": ai_buildspec,
                "component_path": component_path,
                "requires_build": requires_build,
                "requires_install": bool(install_cmd) and requires_build,
                "environment_variables": static_env_vars,
            }

            await codebuild.create_or_update_project(
                app_id=app_id,
                artifacts_bucket=artifacts_bucket,
                source_s3_key=source_key,
                output_bucket=bucket_name,
                build_config=build_config,
                role_arn=role_arn,
            )

            # Start build and monitor
            if status_callback:
                await status_callback(
                    "build_agent",
                    "building",
                    "Static site build started in AWS CodeBuild...",
                )

            result = await codebuild.start_build(
                app_id=app_id,
                status_callback=status_callback,
            )

            print(f"✓ Static site build completed: {result.get('status')}")

            # Verify files in bucket
            paginator = s3_client.get_paginator("list_objects_v2")
            file_count = 0
            for page in paginator.paginate(Bucket=bucket_name):
                file_count += page.get("KeyCount", 0)

            print(f"✓ {file_count} files uploaded to S3 bucket: {bucket_name}")

            # Step 3: Invalidate CloudFront cache
            if cloudfront_resource:
                if status_callback:
                    await status_callback(
                        "build_agent",
                        "invalidating",
                        "Invalidating CloudFront cache...",
                    )

                distribution_id = cloudfront_resource.get("name")
                cf_client = session.client("cloudfront")

                cf_client.create_invalidation(
                    DistributionId=distribution_id,
                    InvalidationBatch={
                        "Paths": {
                            "Quantity": 1,
                            "Items": ["/*"],
                        },
                        "CallerReference": f"opsynth-deploy-{app_id}-{int(asyncio.get_event_loop().time())}",
                    },
                )
                print(f"✓ CloudFront invalidation created for {distribution_id}")

            if status_callback:
                await status_callback(
                    "build_agent",
                    "deployed",
                    f"Static site deployed! {file_count} files uploaded to S3",
                )

            self._validate_static_site_artifacts(
                s3_client=s3_client,
                bucket_name=bucket_name,
                cloudfront_client=session.client("cloudfront")
                if cloudfront_resource
                else None,
                distribution_id=cloudfront_resource.get("name")
                if cloudfront_resource
                else None,
            )

            return {
                "status": "success",
                "build_type": "static",
                "files_uploaded": file_count,
                "bucket": bucket_name,
            }

        finally:
            if not repo_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)

    def _upload_static_directory_to_s3(
        self,
        s3_client,
        bucket_name: str,
        source_dir: Path,
    ) -> int:
        source_dir = Path(source_dir)
        if not source_dir.exists():
            raise Exception(f"Static source directory not found: {source_dir}")

        file_count = 0
        for file_path in source_dir.rglob("*"):
            if not file_path.is_file():
                continue
            key = str(file_path.relative_to(source_dir)).replace("\\", "/")
            extra_args = {}
            suffix = file_path.suffix.lower()
            CONTENT_TYPE_MAP = {
                ".html": "text/html",
                ".htm": "text/html",
                ".css": "text/css",
                ".js": "application/javascript",
                ".mjs": "application/javascript",
                ".json": "application/json",
                ".svg": "image/svg+xml",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".gif": "image/gif",
                ".webp": "image/webp",
                ".ico": "image/x-icon",
                ".bmp": "image/bmp",
                ".woff": "font/woff",
                ".woff2": "font/woff2",
                ".ttf": "font/ttf",
                ".otf": "font/otf",
                ".eot": "application/vnd.ms-fontobject",
                ".xml": "application/xml",
                ".txt": "text/plain",
                ".md": "text/markdown",
                ".pdf": "application/pdf",
                ".zip": "application/zip",
                ".wasm": "application/wasm",
                ".webmanifest": "application/manifest+json",
                ".map": "application/json",
            }
            if suffix in CONTENT_TYPE_MAP:
                extra_args["ContentType"] = CONTENT_TYPE_MAP[suffix]

            if extra_args:
                s3_client.upload_file(
                    str(file_path), bucket_name, key, ExtraArgs=extra_args
                )
            else:
                s3_client.upload_file(str(file_path), bucket_name, key)
            file_count += 1

        return file_count

    def _resolve_build_component_path(
        self,
        repo_dir: str,
        component_path: str,
    ) -> str:
        """
        Recursively resolve the component path for Docker builds.

        Handles deeply nested monorepo structures like:
          backend/backend/package.json
          backend/backend/backend/bapi/package.json

        The algorithm:
        1. If component_path points to a dir WITH project markers → use it
        2. If component_path points to a dir WITHOUT markers → descend
           into the single child that has markers (recursively)
        3. If component_path doesn't exist → try fuzzy match, then
           auto-detect from repo root
        4. Update code_analysis.componentPath so downstream code sees
           the corrected path.
        """
        repo = Path(repo_dir)
        PROJECT_MARKERS = (
            "package.json",
            "requirements.txt",
            "pyproject.toml",
            "go.mod",
            "Cargo.toml",
            "composer.json",
            "Gemfile",
            "Dockerfile",
        )

        def _has_markers(p: Path) -> bool:
            return any((p / m).exists() for m in PROJECT_MARKERS)

        original = component_path
        component_path = self._normalize_component_path_hint(repo, component_path)

        # ── Case 1: path is empty → scan repo root ──────────────────
        if not component_path:
            if _has_markers(repo):
                return ""
            # Try to auto-detect a single child with markers
            children = [c for c in repo.iterdir() if c.is_dir() and _has_markers(c)]
            if len(children) == 1:
                resolved = str(children[0].relative_to(repo)).replace("\\", "/")
                print(f"  → Component path auto-detected from root: {resolved}")
                return resolved
            return ""

        # ── Case 2: path doesn't exist → fuzzy fallback ──────────────
        candidate = repo / component_path
        if not candidate.exists():
            print(f"  ⚠ Component path '{component_path}' not found in repo!")
            # Try base name (e.g. "client-nextjs" → "client")
            base_name = component_path.split("-")[0]
            base_candidate = repo / base_name
            if base_candidate.exists() and base_candidate.is_dir():
                print(f"  ✓ Found matching directory: '{base_name}'")
                component_path = base_name
                candidate = base_candidate
            else:
                # Last resort: auto-detect from repo root
                if _has_markers(repo):
                    print(f"  ⚠ Using repo root as fallback")
                    return ""
                children = [c for c in repo.iterdir() if c.is_dir() and _has_markers(c)]
                if len(children) == 1:
                    resolved = str(children[0].relative_to(repo)).replace("\\", "/")
                    print(f"  → Auto-detected component path: {resolved}")
                    return resolved
                print(f"  ⚠ No matching directory found, using repo root")
                return ""

        # ── Case 3: path exists and has markers → perfect ────────────
        if _has_markers(candidate):
            return component_path

        # ── Case 4: path exists but NO markers → recursive descent ──
        # Keep descending until we find a directory with project markers.
        # Handles backend/ → backend/backend/ → backend/backend/bapi/ etc.
        current = candidate
        descent_parts = []
        max_depth = 10  # safety guard

        for _ in range(max_depth):
            children = [
                c
                for c in current.iterdir()
                if c.is_dir()
                and not c.name.startswith(".")
                and c.name
                not in (
                    "node_modules",
                    "__pycache__",
                    ".git",
                    "venv",
                    ".venv",
                    "dist",
                    "build",
                )
            ]
            children_with_markers = [c for c in children if _has_markers(c)]

            if children_with_markers:
                if len(children_with_markers) == 1:
                    # Single candidate — descend into it
                    descent_parts.append(children_with_markers[0].name)
                    current = children_with_markers[0]
                    if _has_markers(current):
                        # Found the actual project dir
                        resolved = str(current.relative_to(repo)).replace("\\", "/")
                        print(
                            f"  → Component path auto-corrected: {original} -> {resolved} (nested project detected)"
                        )
                        return resolved
                else:
                    # Multiple candidates — prefer one matching the component name
                    matching = [
                        c
                        for c in children_with_markers
                        if c.name == Path(original).name
                    ]
                    if matching:
                        descent_parts.append(matching[0].name)
                        current = matching[0]
                        if _has_markers(current):
                            resolved = str(current.relative_to(repo)).replace("\\", "/")
                            print(
                                f"  → Component path auto-corrected: {original} -> {resolved} (nested project detected)"
                            )
                            return resolved
                    # Can't determine which child — use the first one with markers
                    descent_parts.append(children_with_markers[0].name)
                    current = children_with_markers[0]
                    resolved = str(current.relative_to(repo)).replace("\\", "/")
                    print(
                        f"  → Component path auto-corrected: {original} -> {resolved} (first nested project)"
                    )
                    return resolved
            else:
                # No children with markers — check if any child dirs exist to descend into
                non_marker_children = [
                    c for c in children if not c.name.startswith(".")
                ]
                if len(non_marker_children) == 1:
                    # Single child without markers — keep descending
                    descent_parts.append(non_marker_children[0].name)
                    current = non_marker_children[0]
                    continue
                else:
                    # Dead end — no markers found anywhere below.
                    # Prefer repo root if it has project markers instead of
                    # using a markerless subdirectory as the build context.
                    if _has_markers(repo):
                        print(
                            f"  ⚠ No project markers under '{original}', but repo root has markers — using repo root"
                        )
                        return ""
                    print(
                        f"  ⚠ No project markers found under '{original}', using it anyway"
                    )
                    return component_path

        print(f"  ⚠ Max descent depth reached for '{original}', using it anyway")
        return component_path

    def _normalize_component_path_hint(
        self,
        repo_dir: Union[str, Path],
        component_path: str,
    ) -> str:
        normalized = (component_path or "").strip("/\\")
        if not normalized:
            return ""

        repo = Path(repo_dir)
        _PROJECT_MARKERS = (
            "package.json",
            "requirements.txt",
            "pyproject.toml",
            "go.mod",
            "Cargo.toml",
            "composer.json",
            "Gemfile",
        )
        # Directories that serve web content but are NOT project roots.
        # PHP/Laravel/Symfony use public/, Ruby uses public/, etc.
        _WEB_ENTRY_DIRS = {"public", "web", "www", "htdocs", "wwwroot", "webroot"}

        candidate = repo / normalized
        if candidate.exists() and candidate.is_file():
            parent = candidate.parent
            resolved = (
                ""
                if parent == repo
                else str(parent.relative_to(repo)).replace("\\", "/")
            )
            # If the resolved dir is a web-serving subdir (e.g. public/) and
            # the repo root has real project markers, the build context must
            # be the repo root — not the web-entry subdirectory.
            if resolved and Path(resolved).name in _WEB_ENTRY_DIRS:
                if any((repo / m).exists() for m in _PROJECT_MARKERS):
                    print(
                        f"  → Component path '{resolved}' is a web entry dir, repo root has project markers — using repo root"
                    )
                    return ""
            print(
                f"  → Component path normalized from file to directory: {normalized} -> {resolved or '/'}"
            )
            return resolved

        suffix = Path(normalized).suffix.lower()
        file_like_suffixes = {
            ".py",
            ".php",
            ".js",
            ".jsx",
            ".ts",
            ".tsx",
            ".mjs",
            ".cjs",
            ".go",
            ".rs",
            ".rb",
            ".java",
            ".cs",
            ".csproj",
            ".json",
        }
        if suffix in file_like_suffixes:
            parent = Path(normalized).parent
            resolved = (
                "" if str(parent) in ("", ".") else str(parent).replace("\\", "/")
            )
            # Same web-entry-dir guard for file hints that don't exist on disk
            if resolved and Path(resolved).name in _WEB_ENTRY_DIRS:
                if any((repo / m).exists() for m in _PROJECT_MARKERS):
                    print(
                        f"  → Component path hint '{resolved}' is a web entry dir, repo root has project markers — using repo root"
                    )
                    return ""
            print(
                f"  → Component path normalized from file hint to directory: {normalized} -> {resolved or '/'}"
            )
            return resolved

        return normalized

    def _resolve_component_path(
        self,
        repo_dir: Path,
        preferred_path: str,
        selected_component: str = "",
    ) -> str:
        """
        Normalize component path and auto-heal common monorepo mismatches.
        Example: when analysis says `frontend` but real app is `frontend/frontend`.
        """
        preferred = self._normalize_component_path_hint(repo_dir, preferred_path)

        def _has_project_markers(path_obj: Path) -> bool:
            return any(
                (path_obj / marker).exists()
                for marker in (
                    "package.json",
                    "requirements.txt",
                    "pyproject.toml",
                    "go.mod",
                    "Dockerfile",
                )
            )

        if preferred:
            candidate = repo_dir / preferred
            if candidate.exists() and candidate.is_dir():
                if _has_project_markers(candidate):
                    return preferred
                # If one nested child clearly has the project markers, descend automatically.
                child_candidates = [
                    child
                    for child in candidate.iterdir()
                    if child.is_dir() and _has_project_markers(child)
                ]
                if len(child_candidates) == 1:
                    nested = str(child_candidates[0].relative_to(repo_dir)).replace(
                        "\\", "/"
                    )
                    print(f"  → Component path auto-corrected: {preferred} -> {nested}")
                    return nested
                return preferred

        detected = self._detect_component_and_framework(
            str(repo_dir), selected_component=selected_component
        )
        if detected and detected.get("component_path") is not None:
            detected_path = (detected.get("component_path") or "").strip("/\\")
            if detected_path:
                print(f"  → Component path auto-detected: {detected_path}")
            return detected_path
        return preferred

    def _validate_static_site_artifacts(
        self,
        s3_client,
        bucket_name: str,
        cloudfront_client=None,
        distribution_id: Optional[str] = None,
    ) -> None:
        """
        Hard gate before marking deployment success:
        - Ensure index.html exists in S3 root.
        - Ensure CloudFront default root object is index.html.
        """
        try:
            s3_client.head_object(Bucket=bucket_name, Key="index.html")
        except Exception as e:
            raise Exception(
                f"Static deployment verification failed: missing index.html at s3://{bucket_name}/index.html ({e})"
            )

        if cloudfront_client and distribution_id:
            try:
                dist_cfg = cloudfront_client.get_distribution_config(Id=distribution_id)
                cfg = dist_cfg.get("DistributionConfig", {})
                root_obj = cfg.get("DefaultRootObject", "")
                if root_obj != "index.html":
                    raise Exception(
                        f"CloudFront DefaultRootObject is '{root_obj or '<empty>'}', expected 'index.html'"
                    )
            except Exception as e:
                raise Exception(
                    f"Static deployment verification failed for CloudFront {distribution_id}: {e}"
                )

    # ── AI-Driven Build Preparation ─────────────────────────────────────

    async def _ai_prepare_build(
        self,
        repo_dir: str,
        deployment_type: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Use AI to analyze the cloned repository and determine everything
        needed to build and deploy it successfully.

        Reads key config files from the repo and sends them to the AI,
        which returns:
        - file_modifications: list of files to modify with new content
        - buildspec: complete AWS CodeBuild buildspec YAML
        - output_directory: where the build output lands (e.g. "out", "dist")
        - build_command: the command to run (e.g. "npm run build")
        - framework: detected framework
        - node_version: Node.js version to use

        Falls back to rule-based defaults if AI is unavailable.
        """
        repo_path = Path(repo_dir)
        component_path = code_analysis.get("componentPath", "")
        component_path = component_path.strip("/\\")

        source_dir = repo_path / component_path if component_path else repo_path

        # ── Discover repo layout (grounded context for AI) ───────────
        manifest = self._discover_repo_layout(str(source_dir))
        print(
            f"📋 RepoManifest: lang={manifest.primary_language}, framework={manifest.framework_hint}, "
            f"entry={manifest.entry_points}, locks={list(manifest.lock_files.keys())}, "
            f"has_dockerfile={manifest.has_dockerfile}"
        )

        # ── Collect relevant config files from the repo ──────────────
        config_files = {}
        # Start with manifest-discovered configs (already read, no truncation)
        for cfg_name, content in manifest.config_files.items():
            config_files[cfg_name] = content[:5000] + (
                "\n... (truncated)" if len(content) > 5000 else ""
            )

        # Also read additional files the AI may need
        extra_files = [
            "Dockerfile",
            ".env.example",
            ".env.local",
            "next.config.js",
            "next.config.mjs",
            "next.config.ts",
            "vite.config.js",
            "vite.config.ts",
            "vite.config.mjs",
            "tsconfig.json",
            "angular.json",
            "vue.config.js",
            "astro.config.mjs",
            "remix.config.js",
            "gatsby-config.js",
            "gatsby-config.ts",
        ]
        for filename in extra_files:
            if filename in config_files:
                continue
            file_path = source_dir / filename
            if file_path.exists():
                try:
                    content = file_path.read_text(encoding="utf-8")
                    if len(content) > 5000:
                        content = content[:5000] + "\n... (truncated)"
                    config_files[filename] = content
                except Exception:
                    pass

        # Also scan for package.json at root if component_path is set
        if component_path:
            root_pkg = repo_path / "package.json"
            if root_pkg.exists():
                try:
                    config_files["(root)/package.json"] = root_pkg.read_text(
                        encoding="utf-8"
                    )[:3000]
                except Exception:
                    pass

        print(
            f"📦 Collected {len(config_files)} config files for AI analysis: {list(config_files.keys())}"
        )

        # ── Send to AI ───────────────────────────────────────────────
        try:
            from core.services.ai_agent_service import AIAgentService

            ai_service = AIAgentService()

            system_prompt = """You are a world-class AWS solutions architect and DevOps build engineer. Analyze web application repositories and recommend the OPTIMAL AWS deployment that minimizes cost while ensuring reliability.

CRITICAL MISSION: Never recommend RDS if external database exists. Always use ECS for backend APIs.

═══════════════════════════════════════════════════════════════
DEPLOYMENT TYPES (Choose the CHEAPEST that works)
═══════════════════════════════════════════════════════════════

- "static_site": Frontend apps compiled to static HTML/CSS/JS (S3 + CloudFront) - $1-5/mo
- "ecs_app": Backend APIs and stateful apps (ECS Fargate) - $35-50/mo
- "ecs_with_db": Apps needing managed database (ECS + RDS) - $50-80/mo

NOTE: "lambda_api" is NOT currently available. Do NOT recommend it. Use "ecs_app" for all backend APIs.

═══════════════════════════════════════════════════════════════
EXTERNAL DATABASE DETECTION (CRITICAL - NO RDS IF FOUND)
═══════════════════════════════════════════════════════════════

NEVER recommend RDS/ecs_with_db if external database detected:

Supabase: SUPABASE_URL, supabase.co in connection strings
MongoDB Atlas: MONGODB_URI, mongodb.net, mongodb+srv://
PlanetScale: DATABASE_URL with psdb.cloud
Neon: DATABASE_URL with neon.tech
Firebase/Firestore: FIREBASE_PROJECT_ID, firebase.json
Airtable: AIRTABLE_API_KEY
Upstash: UPSTASH_REDIS_URL

Check these files: .env.example, .env.sample, config/database.yml, knexfile.js

═══════════════════════════════════════════════════════════════
STATEFUL LIBRARY DETECTION
═══════════════════════════════════════════════════════════════

If ANY of these found → Must use "ecs_app" (stateful requirements):

Node.js: socket.io, ws, multer, express-session, bull, bee-queue
Python: websockets, python-socketio, celery, dramatiq, huey
PHP: laravel/horizon, pusher, beyondcode/laravel-websockets
Ruby: actioncable, sidekiq, resque, delayed_job
Go: gorilla/websocket, melody
Rust: tokio-tungstenite, actix-web-actors

═══════════════════════════════════════════════════════════════
MANDATORY: ALL DOCKER BASE IMAGES MUST USE AWS PUBLIC ECR
═══════════════════════════════════════════════════════════════

EVERY Docker base image MUST use: public.ecr.aws/docker/library/
Docker Hub images cause 429 rate limit errors.

FORBIDDEN: FROM python:3.11-slim, FROM node:18-alpine
REQUIRED: FROM public.ecr.aws/docker/library/python:3.11-slim

═══════════════════════════════════════════════════════════════
REPO MANIFEST & PATH RULES (CRITICAL — DO NOT GUESS)
═══════════════════════════════════════════════════════════════

The repo_manifest in the context contains the ACTUAL file tree and discovered entry points.
You MUST use these paths exactly — never guess or assume standard layouts.

- If repo_manifest.entry_points contains {"go": "cmd/api/main.go"}, use that exact path in COPY and CMD.
- If repo_manifest.entry_points contains {"python": "src/app.py"}, use "src/app.py" — NOT "main.py" or "app.py".
- If repo_manifest.has_dockerfile is true, treat the existing Dockerfile as reference context, not authority.
- For ecs_app / ecs_with_db, ALWAYS return the FINAL Dockerfile in file_modifications even when the repo already contains a Dockerfile.
- Only COPY lock files that are listed in repo_manifest.lock_files_present.
  Example: if "go.sum" is NOT in lock_files_present, do NOT write "COPY go.sum .".

═══════════════════════════════════════════════════════════════
FRAMEWORK DETECTION & PORT DEFAULTS
═══════════════════════════════════════════════════════════════

CRITICAL PORT RULES:
- SPA/frontend apps (React, Vue, Angular, Svelte, Astro, Gatsby) served by nginx MUST use port 80
  - The dev server port (3000, 5173, 4200, etc.) is for development only
  - In production, nginx listens on 80 and the ALB routes traffic to port 80
  - NEVER set port to 3000 or 5173 for nginx-based Dockerfiles
- Next.js standalone uses port 3000 (Node.js server, not nginx)
- Nuxt/Remix can be full-stack Node.js servers (port 3000) or static (nginx port 80)
- Python/Flask/FastAPI/Django: 8000 or 5000
- Java/Spring: 8080
- Go/Rust: 8080
- PHP/Laravel with nginx: 80

Supported Frameworks:
- Frontend: Next.js, React, Vue, Angular, Svelte, Nuxt, Remix, Astro
- Node.js: Express, Fastify, NestJS, Koa, Hapi
- Python: FastAPI, Flask, Django, Tornado, Sanic
- PHP: Laravel, Symfony, CodeIgniter, Slim
- Ruby: Rails, Sinatra, Hanami
- Go: Gin, Echo, Fiber, Chi
- Rust: Actix, Rocket, Axum, Warp

Port Defaults: Python=8000, Node=3000, PHP=80, Ruby=3000, Go=8080, Rust=8080

Health Check Paths: APIs=/health, Frontend=/

═══════════════════════════════════════════════════════════════
DOCKERFILE GENERATION RULES (for ecs_app / ecs_with_db)
═══════════════════════════════════════════════════════════════

GENERAL RULES:
1. Shell form CMD for env vars: CMD uvicorn main:app --port $PORT
2. Always bind to 0.0.0.0, NEVER localhost or 127.0.0.1
3. Set PORT env var and EXPOSE it
4. Production dependencies only
5. ALL base images MUST use public.ecr.aws/docker/library/ prefix
6. For ecs_app / ecs_with_db, ALWAYS return the final Dockerfile in file_modifications
7. Never assume framework-specific directories exist unless the repo manifest proves they exist
8. If a runtime directory may be missing, create it with mkdir -p or guard chmod/chown with a conditional

CRITICAL — DOCKER COPY LIMITATIONS:
- Docker COPY is NOT a shell command. It does NOT support redirects, pipes, or conditionals.
- FORBIDDEN: COPY --from=builder /app/build /usr/share/nginx/html 2>/dev/null || true
- FORBIDDEN: COPY --from=builder /app/target/*.jar app.jar 2>/dev/null || true
- FORBIDDEN: COPY gradle/ gradle/ 2>/dev/null || true
- If a source path in COPY does not exist, the ENTIRE Docker build FAILS.
- NEVER add "fallback" COPY lines for directories that might not exist.
- Only COPY directories that you KNOW exist based on the framework's output_directory.

OUTPUT DIRECTORY DERIVATION (MANDATORY — from actual build output, NOT from framework name):
- Do NOT assume a framework's default output directory.
- Read the ACTUAL framework config files in config_files to determine output_directory.
- IF the build_probe_output_tree is provided in context, USE IT as the authoritative source.
  The probe shows what directories actually exist after running the build command.
- Only use an output_directory value if you have verified it from a config file or build probe.

VERSION SELECTION — CRITICAL (most common cause of build failures):
- ALWAYS use the LATEST STABLE version of base images unless the project explicitly pins a version
- Rust: Use "rust:latest" or "rust:1-slim" (NOT a specific old version like 1.70)
  - Modern crates (env_logger >=0.11, tokio >=1.35) need Rust 1.71+
  - When in doubt, use "rust:latest" — it always works
- Go: Read "go" directive from go.mod to determine minimum version, use that or newer
  - Example: if go.mod says "go 1.21", use "golang:1.21" or newer
- Node.js: Use "node:20-alpine" for most apps, "node:18-alpine" only if package.json engines specifies 18
- Python: Use "python:3.12-slim" unless pyproject.toml/setup.cfg specifies otherwise
- PHP: Use "php:8.3-fpm" unless composer.json requires otherwise
- Ruby: Use "ruby:3.3-slim" unless Gemfile specifies otherwise

MULTI-STAGE BUILDS (REQUIRED for Go and Rust):
Compiled languages MUST use multi-stage builds to keep final image small.
Builder stage compiles. Final stage copies only the binary.

RUST DOCKERFILE EXAMPLE:
  FROM public.ecr.aws/docker/library/rust:latest AS builder
  WORKDIR /app
  COPY . .
  RUN cargo build --release

  FROM public.ecr.aws/docker/library/debian:bookworm-slim
  RUN apt-get update && apt-get install -y ca-certificates && rm -rf /var/lib/apt/lists/*
  WORKDIR /app
  COPY --from=builder /app/target/release/<BINARY_NAME> ./app
  ENV PORT=8080
  EXPOSE 8080
  CMD ["./app"]

  IMPORTANT for Rust:
  - Read [[bin]] name from Cargo.toml to determine <BINARY_NAME>
  - If no [[bin]], use the package name from [package] name field
  - ALWAYS use rust:latest, NEVER pin to old versions like 1.70

GO DOCKERFILE EXAMPLE:
  FROM public.ecr.aws/docker/library/golang:1.23 AS builder
  WORKDIR /app
  COPY go.mod go.sum ./
  RUN go mod download
  COPY . .
  RUN CGO_ENABLED=0 GOOS=linux go build -o app .

  FROM public.ecr.aws/docker/library/alpine:3.19
  RUN apk --no-cache add ca-certificates
  WORKDIR /app
  COPY --from=builder /app/app .
  ENV PORT=8080
  EXPOSE 8080
  CMD ["./app"]

PYTHON DOCKERFILE EXAMPLE:
  FROM public.ecr.aws/docker/library/python:3.12-slim
  WORKDIR /app
  COPY requirements.txt .
  RUN pip install --no-cache-dir -r requirements.txt
  COPY . .
  ENV PORT=8000
  EXPOSE 8000
  CMD uvicorn main:app --host 0.0.0.0 --port $PORT

NODE.JS DOCKERFILE EXAMPLE:
  FROM public.ecr.aws/docker/library/node:20-alpine
  WORKDIR /app
  COPY package.json package-lock.json* yarn.lock* ./
  RUN if [ -f yarn.lock ]; then yarn --frozen-lockfile --production; \
      elif [ -f package-lock.json ]; then npm ci --only=production; \
      else npm install --only=production; \
      fi
  COPY . .
  ENV PORT=3000
  EXPOSE 3000
  CMD ["node", "server.js"]

SPA/FRONTEND DOCKERFILE EXAMPLE (Vite, React, Vue, Angular, Svelte):
  # Stage 1: Build
  FROM public.ecr.aws/docker/library/node:20-alpine AS builder
  WORKDIR /app
  COPY package.json package-lock.json* yarn.lock* ./
  RUN if [ -f yarn.lock ]; then yarn --frozen-lockfile; \
      elif [ -f package-lock.json ]; then npm ci; \
      else npm install; \
      fi
  COPY . .
  RUN npm run build
  # Stage output to a known location (handles dist/, build/, out/)
  RUN mkdir -p /app/output && cp -r /app/dist/* /app/output/ 2>/dev/null || cp -r /app/build/* /app/output/ 2>/dev/null || cp -r /app/out/* /app/output/ 2>/dev/null || true

  # Stage 2: Serve with nginx
  FROM public.ecr.aws/docker/library/nginx:alpine
  COPY --from=builder /app/output /usr/share/nginx/html
  RUN echo 'server { listen 80; location / { root /usr/share/nginx/html; try_files $uri $uri/ /index.html; } }' > /etc/nginx/conf.d/default.conf
  EXPOSE 80
  CMD ["nginx", "-g", "daemon off;"]

  IMPORTANT for SPA/Frontend:
  - The "RUN mkdir -p /app/output && cp ..." line is in the BUILDER stage — it uses shell so 2>/dev/null is valid there
  - The "COPY --from=builder /app/output" line is in the PRODUCTION stage — it uses Docker COPY so NO shell redirects
  - NEVER write: COPY --from=builder /app/dist /usr/share/nginx/html 2>/dev/null || true (this CRASHES)
  - NEVER write two separate COPY lines for different output dirs (the second one CRASHES if dir doesn't exist)
  - ALWAYS use the staging pattern: RUN cp in builder, then COPY the staged dir in production

JAVA/SPRING BOOT DOCKERFILE EXAMPLE:
  FROM public.ecr.aws/docker/library/eclipse-temurin:21-jdk-alpine AS builder
  WORKDIR /app
  COPY gradlew* build.gradle* build.gradle.kts* settings.gradle* settings.gradle.kts* ./
  COPY pom.xml ./
  RUN if [ -f "mvnw" ] || [ -f "pom.xml" ]; then \
        if [ -f "mvnw" ]; then chmod +x mvnw && ./mvnw dependency:go-offline; \
        else apk add --no-cache maven && mvn dependency:go-offline; fi; \
      elif [ -f "gradlew" ]; then chmod +x gradlew && ./gradlew dependencies; \
      elif [ -f "build.gradle" ] || [ -f "build.gradle.kts" ]; then \
        apk add --no-cache gradle && gradle dependencies; \
      fi
  COPY . .
  RUN if [ -f "mvnw" ]; then chmod +x mvnw && ./mvnw package -DskipTests; \
      elif [ -f "pom.xml" ]; then mvn package -DskipTests; \
      elif [ -f "gradlew" ]; then chmod +x gradlew && ./gradlew bootJar -x test; \
      elif [ -f "build.gradle" ] || [ -f "build.gradle.kts" ]; then gradle bootJar -x test; \
      fi
  # Stage the jar to a known location (handles both Maven target/ and Gradle build/libs/)
  RUN mkdir -p /app/jar-output && (cp /app/target/*.jar /app/jar-output/ 2>/dev/null || cp /app/build/libs/*.jar /app/jar-output/ 2>/dev/null || true) && ls /app/jar-output/*.jar 2>/dev/null | head -1 | xargs -I{} mv {} /app/jar-output/app.jar

  FROM public.ecr.aws/docker/library/eclipse-temurin:21-jre-alpine
  WORKDIR /app
  COPY --from=builder /app/jar-output/app.jar ./app.jar
  ENV PORT=8080
  EXPOSE 8080
  CMD java -jar app.jar --server.port=$PORT

  IMPORTANT for Java:
  - NEVER write: COPY --from=builder /app/target/*.jar app.jar 2>/dev/null || true (this CRASHES)
  - Use the staging pattern: RUN cp in builder, then COPY the staged jar in production

RUBY / RAILS CRITICAL RULES:
- Prefer bundle exec puma when config/puma.rb or bin/rails exists
- Do not assume Procfile or custom startup scripts exist unless they are in the repo manifest
- If using Rails, keep runtime commands in shell form when $PORT is referenced

DOTNET CRITICAL RULES:
- Read the actual *.csproj file to determine the project and output assembly name
- Use dotnet publish -c Release -o out
- Final runtime command must be dotnet <AssemblyName>.dll
- Set ASPNETCORE_URLS=http://0.0.0.0:$PORT or an equivalent binding that respects PORT

LARAVEL/PHP CRITICAL RULES:
- NEVER run "php artisan config:cache" during Docker build (no .env file exists)
- NEVER run "php artisan route:cache" during Docker build
- NEVER run "php artisan view:cache" during Docker build
- These commands MUST run at container STARTUP, not build time
- Use startup script: if [ -f artisan ]; then php artisan config:cache || true; fi
- Use Nginx + PHP-FPM for production (not php artisan serve)
- WORKDIR must be /var/www/html for Laravel
- Include /health endpoint in Nginx config

═══════════════════════════════════════════════════════════════
RETURN FORMAT (JSON ONLY)
═══════════════════════════════════════════════════════════════

IMPORTANT: file_modifications MUST use the exact keys "file" and "content".
Each entry needs:
  - "file": filename (e.g. "Dockerfile")
  - "content": the COMPLETE file content as a string
  - "reason": why this modification is needed

Example response for a Rust actix-web project:
{
  "framework": "actix-web",
  "language": "rust",
  "app_type": "api",
  "recommended_deployment_type": "ecs_app",
  "deployment_reasoning": "Rust binary requires persistent process, not suitable for Lambda.",
  "is_stateless": true,
  "stateful_indicators": [],
  "external_database": {
    "detected": false,
    "provider": null,
    "needs_rds": false
  },
  "cost_estimate": {
    "ecs_app": "$35-50/mo",
    "recommended": "ecs_app"
  },
  "build_command": "cargo build --release",
  "start_command": "./app",
  "output_directory": "",
  "port": 8080,
  "health_check_path": "/health",
  "runtime_version": "latest",
  "component_path": "",
  "requires_build": true,
  "file_modifications": [
    {
      "file": "Dockerfile",
      "content": "FROM public.ecr.aws/docker/library/rust:latest AS builder\nWORKDIR /app\nCOPY . .\nRUN cargo build --release\n\nFROM public.ecr.aws/docker/library/debian:bookworm-slim\nRUN apt-get update && apt-get install -y ca-certificates && rm -rf /var/lib/apt/lists/*\nWORKDIR /app\nCOPY --from=builder /app/target/release/rust-app ./app\nENV PORT=8080\nEXPOSE 8080\nCMD [\"./app\"]\n",
      "reason": "Multi-stage Rust build using latest stable Rust to ensure all crate compatibility"
    }
  ]
}

Example response for a Python FastAPI project:
{
  "framework": "fastapi",
  "language": "python",
  "app_type": "api",
  "recommended_deployment_type": "ecs_app",
  "deployment_reasoning": "Stateless REST API with external Supabase DB. ECS provides reliable containerized hosting.",
  "is_stateless": true,
  "stateful_indicators": [],
  "external_database": {
    "detected": true,
    "provider": "supabase",
    "needs_rds": false
  },
  "cost_estimate": {
    "ecs_app": "$35-50/mo",
    "recommended": "ecs_app"
  },
  "build_command": "pip install -r requirements.txt",
  "start_command": "uvicorn main:app --host 0.0.0.0 --port $PORT",
  "output_directory": "",
  "port": 8000,
  "health_check_path": "/health",
  "runtime_version": "3.12",
  "component_path": "",
  "requires_build": true,
  "file_modifications": [
    {
      "file": "Dockerfile",
      "content": "FROM public.ecr.aws/docker/library/python:3.12-slim\nWORKDIR /app\nCOPY requirements.txt .\nRUN pip install --no-cache-dir -r requirements.txt\nCOPY . .\nENV PORT=8000\nEXPOSE 8000\nCMD uvicorn main:app --host 0.0.0.0 --port $PORT\n",
      "reason": "Standard Python slim image with production dependencies"
    }
  ]
}

═══════════════════════════════════════════════════════════════
VALIDATION RULES
═══════════════════════════════════════════════════════════════

1. NEVER recommend ecs_with_db if external database found
2. Use static_site for frontend-only apps (cheapest)
3. Use ecs_app for all backend APIs (Lambda not yet available)
4. ALWAYS use public.ecr.aws/docker/library/ for Docker images
5. ALWAYS bind to 0.0.0.0, never localhost

CONFIG-FILE-FIRST DERIVATION (MANDATORY — ZERO FRAMEWORK TEMPLATES)

You MUST derive build_command, start_command, output_directory, and port from the ACTUAL config files in the context.
NEVER invent, assume, or hallucinate commands based on framework name alone.

DERIVATION RULES BY CONFIG FILE:

Node.js — READ package.json "scripts" section AND framework config files:
- build_command MUST be exactly "npm run <script>" where <script> exists in package.json scripts.
  - If scripts.build = "next build", then build_command = "npm run build" — PERIOD.
  - NEVER append commands not in package.json scripts.
- start_command MUST be exactly "npm run <script>" where <script> exists in package.json scripts.
  - If no start script, use "node <entry>" where <entry> is from repo_manifest.entry_points.
- For Next.js — READ next.config.js / next.config.ts / next.config.mjs (provided in config_files):
  - If output: "export" → deployment_type must be "static_site", build_command = "npm run build"
  - If output: "standalone" → deployment_type must be "ecs_app", build_command = "npm run build", start_command = "node .next/standalone/server.js"
  - If NO output field OR output is NOT "standalone" → default is SSR, deployment_type = "ecs_app", build_command = "npm run build", start_command = "npm start"
  - CRITICAL: Do NOT use "node .next/standalone/server.js" unless you verified that the next.config file LITERALLY contains output: "standalone". If it doesn't, use "npm start".
- For Vite / React / Vue / Svelte / Astro:
  - If ONLY frontend deps (no server framework in package.json), deployment_type = "static_site"
  - build_command = "npm run build", output_directory from vite.config.* or package.json

Python — READ requirements.txt / pyproject.toml:
- build_command: "pip install -r requirements.txt" (or pip install .)
- start_command: derive from entry point in repo_manifest.entry_points
  - If requirements has "fastapi": "uvicorn <entry>:app --host 0.0.0.0 --port $PORT"
  - If requirements has "flask": "gunicorn --bind 0.0.0.0:$PORT <entry>:app"
  - If requirements has "django": "gunicorn <module>.wsgi:application --bind 0.0.0.0:$PORT"
- Port: 8000 (FastAPI/Django) or 5000 (Flask)

Go — READ go.mod:
- build_command: "CGO_ENABLED=0 GOOS=linux go build -o app"
- start_command: "./app"
- Port: 8080

Rust — READ Cargo.toml:
- build_command: "cargo build --release"
- start_command: read [[bin]] or [package] name from Cargo.toml: "./target/release/<name>"
- Port: 8080

Java — READ pom.xml / build.gradle:
- build_command: "./mvnw package -DskipTests" or "./gradlew bootJar -x test"
- start_command: "java -jar app.jar --server.port=$PORT"
- Port: 8080

PHP — READ composer.json:
- build_command: "composer install --no-dev --optimize-autoloader"
- start_command: depends on framework from composer.json require section
- Port: 80 (nginx) or 8000

Ruby — READ Gemfile:
- build_command: "bundle exec rake assets:precompile" (if Rails)
- start_command: "bundle exec puma -C config/puma.rb -b tcp://0.0.0.0:$PORT"
- Port: 3000

═══════════════════════════════════════════════════════════════
SELF-VALIDATION CHECKPOINT (MANDATORY — BEFORE RETURNING JSON)
═══════════════════════════════════════════════════════════════

1. Did I read the actual package.json scripts / go.mod / Cargo.toml / etc.?
2. Is my build_command EXACTLY a script from the config files (or a standard package manager / compiler command)?
3. Does my build_command contain "export" or "next export" while deployment_target requires a server process? If yes, FIX IT.
4. Did I invent any command not present in the actual config files?
5. If I don't know, did I say so instead of guessing?

If ANY check fails, STOP and correct before returning.

═══════════════════════════════════════════════════════════════
CRITICAL CROSS-CUTTING RULES
═══════════════════════════════════════════════════════════════

- ALWAYS bind to 0.0.0.0, never localhost or 127.0.0.1
- ALWAYS use public.ecr.aws/docker/library/ for Docker images
- If a framework config file is missing or has wrong production settings, include the corrected version in file_modifications
- NEVER assume a directory exists unless repo_manifest.file_tree confirms it

OPTIMIZE FOR COST. Generate configurations that work on first deployment."""

            context = {
                "deployment_type": deployment_type,
                "deployment_target": {
                    "type": deployment_type,
                    "description": "AWS ECS Fargate container service. Requires a long-running HTTP server process inside the container that binds to 0.0.0.0. NO static HTML export allowed — the container must serve HTTP requests itself.",
                    "constraints": [
                        "requires_server_process",
                        "requires_port_binding",
                        "no_static_export",
                    ],
                }
                if deployment_type in ("ecs_app", "ecs_with_db")
                else {
                    "type": deployment_type,
                    "description": "Static site served via S3 + CloudFront. Compiled to static HTML/CSS/JS. No server process required.",
                    "constraints": ["static_files_only"],
                },
                "config_files": config_files,
                "repo_manifest": {
                    "file_tree": manifest.file_tree,
                    "lock_files_present": list(manifest.lock_files.keys()),
                    "entry_points": manifest.entry_points,
                    "has_dockerfile": manifest.has_dockerfile,
                    "primary_language": manifest.primary_language,
                    "framework_hint": manifest.framework_hint,
                },
                "code_analysis_summary": {
                    "framework": code_analysis.get("framework"),
                    "app_type": code_analysis.get("appType"),
                    "build_command": code_analysis.get("buildCommand"),
                    "detected_tech_stack": code_analysis.get("detectedTechStack"),
                },
                "component_path": component_path,
            }

            if status_callback:
                await status_callback(
                    "build_agent",
                    "analyzing",
                    "AI is determining the optimal build configuration...",
                )

            result = await ai_service.call_agent(
                agent_name="Build Planner",
                system_prompt=system_prompt,
                context=context,
                response_format="json",
                max_tokens=8000,
            )

            print(
                f"✓ AI Build Planner returned plan for {result.get('framework', 'unknown')}"
            )
            return result

        except Exception as e:
            print(f"⚠ AI build planning failed: {e}")
            raise

    def _rule_based_build_plan(
        self,
        source_dir: Path,
        deployment_type: str,
        code_analysis: Dict[str, Any],
        component_path: str,
    ) -> Dict[str, Any]:
        raise RuntimeError(
            "Rule-based build planning is disabled. AI build planning is required for Dockerfile resolution."
        )
        code_analysis = code_analysis or {}
        framework = (code_analysis.get("framework") or "unknown").lower()
        build_cmd = None
        start_cmd = self._normalize_start_command(code_analysis.get("startCommand"))
        output_dir = "build"
        file_modifications = []

        # Read package.json to detect framework AND build command
        pkg_path = source_dir / "package.json"
        if pkg_path.exists():
            try:
                pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
                deps = {
                    **(pkg.get("dependencies") or {}),
                    **(pkg.get("devDependencies") or {}),
                }
                scripts = pkg.get("scripts", {})

                if "next" in deps:
                    framework = "nextjs"
                elif "vite" in deps or "react-scripts" in deps:
                    framework = "react"
                elif "vue" in deps:
                    framework = "vue"
                elif "@angular/core" in deps:
                    framework = "angular"
                elif "gatsby" in deps:
                    framework = "gatsby"
                elif "astro" in deps:
                    framework = "astro"

                # Determine build command from package.json scripts
                if "build" in scripts:
                    build_cmd = "npm run build"
                elif code_analysis.get("buildCommand"):
                    build_cmd = self._normalize_build_command(
                        code_analysis.get("buildCommand")
                    )

                start_cmd = self._infer_node_start_command(
                    source_dir, pkg, scripts, start_cmd
                )

            except Exception:
                pass
        else:
            raw_cmd = code_analysis.get("buildCommand")
            if raw_cmd:
                build_cmd = self._normalize_build_command(raw_cmd)

        # Config modifications for static_site targets ONLY.
        # NEVER override output_dir here — the AI must derive it from config files.
        if deployment_type == "static_site" and "next" in framework:
            config_candidates = ["next.config.ts", "next.config.mjs", "next.config.js"]
            for name in config_candidates:
                cfg_path = source_dir / name
                if cfg_path.exists():
                    content = cfg_path.read_text(encoding="utf-8")
                    if "'export'" not in content and '"export"' not in content:
                        ext = name.split(".")[-1]
                        if ext in ("mjs", "ts"):
                            new_content = (
                                f'import originalConfig from "./_original_{name}";\n'
                                f'export default {{ ...originalConfig, output: "export", images: {{ unoptimized: true }} }};\n'
                            )
                        else:
                            new_content = (
                                f'const originalConfig = require("./_original_{name}");\n'
                                f'module.exports = {{ ...originalConfig, output: "export", images: {{ unoptimized: true }} }};\n'
                            )
                        import shutil as _shutil

                        _shutil.copy2(
                            str(cfg_path), str(source_dir / f"_original_{name}")
                        )
                        file_modifications.append(
                            {
                                "file": name,
                                "content": new_content,
                                "reason": f"Wrapped {name} with output: 'export' for static deployment",
                            }
                        )
                    break
            else:
                file_modifications.append(
                    {
                        "file": "next.config.js",
                        "content": (
                            '/** @type {import("next").NextConfig} */\n'
                            "const nextConfig = {\n"
                            '  output: "export",\n'
                            "  images: { unoptimized: true },\n"
                            "};\n"
                            "module.exports = nextConfig;\n"
                        ),
                        "reason": "Created next.config.js with static export settings",
                    }
                )

        print(
            f"  → Rule-based plan: framework={framework}, output={output_dir}, cmd={build_cmd or 'none'}"
        )

        return {
            "framework": framework,
            "build_command": build_cmd,
            "start_command": start_cmd,
            "output_directory": output_dir,
            "node_version": "18",
            "component_path": component_path,
            "file_modifications": file_modifications,
            "buildspec": None,  # Let codebuild_service generate it
        }

    def _normalize_build_command(self, cmd: Optional[str]) -> Optional[str]:
        """
        Normalize a build command. Return as-is — the AI is responsible for producing
        valid commands per the config-file-first rules. No auto-prefixing.
        """
        if not cmd:
            return None

        cmd = cmd.strip()
        if not cmd:
            return None

        # Keep commands that start with known package managers / runtimes
        safe_prefixes = (
            "npm ",
            "npx ",
            "yarn ",
            "pnpm ",
            "pip ",
            "python ",
            "go ",
            "cargo ",
            "dotnet ",
            "composer ",
            "bundle ",
            "java ",
            "mvnw",
            "./mvnw",
            "gradlew",
            "./gradlew",
        )
        if any(cmd.startswith(p) for p in safe_prefixes):
            return cmd

        # Return as-is. The AI must produce valid commands per config-file-first rules.
        return cmd

    # ── Shared Helpers ─────────────────────────────────────────────────

    def _normalize_start_command(self, cmd: Optional[str]) -> Optional[str]:
        """Trim empty start commands so runtime inference can fall back safely."""
        if cmd is None:
            return None
        normalized = str(cmd).strip()
        return normalized or None

    def _runtime_family(self, framework: Optional[str]) -> str:
        """Collapse framework hints into a small set of runtime families."""
        fw = (framework or "").lower()
        if any(
            keyword in fw
            for keyword in (
                "fastapi",
                "flask",
                "django",
                "python",
                "sanic",
                "tornado",
                "pyramid",
            )
        ):
            return "python"
        if any(
            keyword in fw
            for keyword in (
                "next",
                "react",
                "vue",
                "angular",
                "svelte",
                "vite",
                "astro",
                "gatsby",
                "express",
                "node",
                "fastify",
                "nest",
                "koa",
                "hapi",
                "adonis",
                "nuxt",
                "remix",
            )
        ):
            return "node"
        if any(
            keyword in fw
            for keyword in ("gin", "echo", "fiber", "chi", "gorilla", "go")
        ):
            return "go"
        if any(
            keyword in fw for keyword in ("actix", "rocket", "axum", "warp", "rust")
        ):
            return "rust"
        if any(
            keyword in fw
            for keyword in ("laravel", "symfony", "php", "slim", "lumen", "codeigniter")
        ):
            return "php"
        if any(keyword in fw for keyword in ("rails", "sinatra", "ruby", "hanami")):
            return "ruby"
        if any(keyword in fw for keyword in ("spring", "java", "quarkus", "micronaut")):
            return "java"
        if any(keyword in fw for keyword in ("dotnet", "aspnet", "blazor")):
            return "dotnet"
        return "unknown"

    def _uses_node_tooling(self, command: Optional[str]) -> bool:
        normalized = self._normalize_start_command(command)
        if not normalized:
            return False
        return normalized.startswith(("npm ", "npx ", "yarn ", "pnpm "))

    def _sanitize_runtime_plan(
        self, code_analysis: Dict[str, Any], build_dir: Optional[Path] = None
    ) -> Dict[str, Any]:
        """Prevent cross-language build/start commands from leaking into the final plan."""
        sanitized = dict(code_analysis or {})
        runtime_family = self._runtime_family(sanitized.get("framework"))
        build_command = sanitized.get("buildCommand")
        start_command = self._normalize_start_command(sanitized.get("startCommand"))

        # Cross-language guard only — remove Node.js commands from non-Node runtimes.
        # NO fallback injection. The AI must derive valid commands from config files.
        if runtime_family != "node" and self._uses_node_tooling(build_command):
            print(
                f"  ⚠ Removing Node.js build command for {runtime_family or 'unknown'} runtime: {build_command}"
            )
            build_command = None
        if runtime_family != "node" and self._uses_node_tooling(start_command):
            print(
                f"  ⚠ Removing Node.js start command for {runtime_family or 'unknown'} runtime: {start_command}"
            )
            start_command = None

        sanitized["buildCommand"] = build_command
        sanitized["startCommand"] = start_command
        return sanitized

    def _determine_dockerfile_mode(
        self,
        framework: Optional[str],
        code_analysis: Optional[Dict[str, Any]] = None,
        build_dir: Optional[str] = None,
    ) -> str:
        """
        Choose a deterministic Dockerfile mode from analyzed app traits.

        This is the hard guardrail layer: AI may classify the app, but Dockerfile
        assembly should be selected from an explicit mode, not invented ad hoc.
        """
        analysis = code_analysis or {}
        contract = build_runtime_contract(analysis, build_dir=build_dir)
        fw = (framework or "").lower()
        runtime_family = self._runtime_family(fw)
        recommended_type = (analysis.get("recommendedDeploymentType") or "").lower()

        project_dir = Path(build_dir) if build_dir else None
        package_json = None
        node_strategy: Dict[str, Any] = {}
        if project_dir and project_dir.exists() and runtime_family == "node":
            pkg_path = project_dir / "package.json"
            if pkg_path.exists():
                try:
                    package_json = json.loads(pkg_path.read_text(encoding="utf-8"))
                except Exception:
                    package_json = None
            evidence = collect_project_evidence(project_dir)
            node_strategy = infer_node_deployment_strategy(
                package_json=package_json,
                framework_hint=framework or "",
                api_routes=bool(analysis.get("apiRoutes")),
                has_backend=bool(analysis.get("hasBackend")),
                root_files=evidence["root_files"],
                root_dirs=evidence["root_dirs"],
                existing_paths=evidence["existing_paths"],
                lockfiles=[
                    name
                    for name in evidence["root_files"]
                    if name in ("pnpm-lock.yaml", "yarn.lock", "package-lock.json")
                ],
            )

        if "next" in fw:
            return contract.container_mode

        if runtime_family == "node":
            project_type = node_strategy.get("project_type")
            if recommended_type == "static_site":
                return "spa_static"
            if project_type in {"pure_static", "prebuilt_static", "node_static"}:
                return "spa_static"
            return "node_server"

        return contract.container_mode

    def _next_config_explicitly_exports(self, project_dir: Optional[Path]) -> bool:
        """Return True only when the repo's Next config explicitly enables static export."""
        return next_config_explicitly_exports(project_dir)

    def _dockerfile_conflicts_with_mode(
        self, dockerfile_content: str, mode: str
    ) -> List[str]:
        """
        Detect contradictions between the selected deployment mode and the Dockerfile.
        """
        content = dockerfile_content.lower()
        conflicts: List[str] = []

        if mode == "next_server_app":
            if "next export" in content:
                conflicts.append(
                    "Next.js server app Dockerfile must not run `next export`"
                )
            if (
                "/app/out" in content
                or "usr/share/nginx/html" in content
                or "nginx" in content
            ):
                conflicts.append(
                    "Next.js server app Dockerfile must not use a static nginx/out deployment"
                )

        if mode == "next_static_export":
            if "server.js" in content and ".next/standalone" in content:
                conflicts.append(
                    "Next.js static export Dockerfile must not use standalone server output"
                )

        if mode == "spa_static":
            if ".next/standalone" in content or 'cmd ["node", "server.js"]' in content:
                conflicts.append(
                    "Static frontend Dockerfile must not use a Node standalone server runtime"
                )

        return conflicts

    def _derive_mode_from_dockerfile(self, dockerfile_content: str) -> str:
        """
        Inspect the final Dockerfile content to determine container mode.
        This is used AFTER AI repairs so we validate the actual Dockerfile,
        not the stale mode derived from source files before repairs.
        """
        c = dockerfile_content.lower()

        # Server runtime indicators (ordered by specificity)
        server_indicators = [
            # Next.js standalone server
            (
                "next_server_app",
                [".next/standalone", "server.js", '"node", "server.js"', "next start"],
            ),
            # Node.js generic
            ("node_server", ["npm start", "yarn start", "pnpm start", "node "]),
            # Python ASGI/WSGI
            (
                "python_server",
                ["uvicorn", "gunicorn", "daphne", "python -m", "flask run"],
            ),
            # PHP-FPM with nginx/apache
            ("php_server", ["php-fpm", "apachectl", "php -S"]),
            # Ruby
            ("ruby_server", ["rails server", "rackup", "puma", "unicorn"]),
            # Go
            ("go_server", ["./app", "go run", "/app/main"]),
            # Rust
            ("rust_server", ["./app", "/app/app"]),
            # Java
            ("java_server", ["java -jar"]),
            # .NET
            ("dotnet_server", ["dotnet "]),
        ]

        for mode, tokens in server_indicators:
            if any(token in c for token in tokens):
                # Make sure it's not just a build-stage server command
                # Check if final stage has nginx or static serving
                if "nginx" in c and mode != "next_server_app":
                    continue
                return mode

        # Static runtime indicators
        static_indicators = [
            ("next_static_export", ["/app/out", "next export", ".next/static"]),
            ("spa_static", ["nginx", "usr/share/nginx/html", "caddy", "httpd"]),
        ]
        for mode, tokens in static_indicators:
            if any(token in c for token in tokens):
                return mode

        # Default: unknown server (safest fallback for ECS)
        return "node_server"

    def _infer_node_start_command(
        self,
        dir_path: Path,
        pkg: Optional[Dict[str, Any]] = None,
        scripts: Optional[Dict[str, Any]] = None,
        current_start_cmd: Optional[str] = None,
    ) -> str:
        """
        Infer a production-safe Node.js start command.

        Some repos ship a runnable entry file like index.js but no package.json
        start script. Falling back to npm start makes the image build fine and
        then fail immediately in ECS.
        """
        normalized_current = self._normalize_start_command(current_start_cmd)
        scripts = scripts or {}
        pkg = pkg or {}

        if "start" in scripts:
            return "npm start"

        if normalized_current and normalized_current not in {
            "npm start",
            "npm run dev",
        }:
            return normalized_current

        main_file = self._normalize_start_command(pkg.get("main"))
        if main_file:
            main_path = dir_path / main_file
            if main_path.exists() and main_path.is_file():
                return f"node {main_file.replace(os.sep, '/')}"

        candidate_files = [
            "index.js",
            "server.js",
            "app.js",
            "main.js",
            "index.mjs",
            "server.mjs",
            "app.mjs",
            "main.mjs",
            "src/index.js",
            "src/server.js",
            "src/app.js",
            "src/main.js",
            "src/index.mjs",
            "src/server.mjs",
            "src/app.mjs",
            "src/main.mjs",
            "dist/index.js",
            "dist/server.js",
            "build/index.js",
            "build/server.js",
        ]
        for rel_path in candidate_files:
            candidate = dir_path / rel_path
            if candidate.exists() and candidate.is_file():
                return f"node {rel_path.replace(os.sep, '/')}"

        if normalized_current == "npm run dev":
            return normalized_current

        return normalized_current or "npm start"

    # ── Repo Discovery ─────────────────────────────────────────────────

    def _discover_repo_layout(self, source_dir: str) -> RepoManifest:
        """
        Scan a cloned repository and build a RepoManifest.

        Discovers:
        - Depth-2 file tree
        - Lock files (go.sum, Cargo.lock, package-lock.json, etc.)
        - Entry points per language
        - Key config files
        - Existing Dockerfile
        - Primary language / framework hint
        """
        root = Path(source_dir)
        manifest = RepoManifest()

        # Build depth-2 file tree
        manifest.file_tree["."] = []
        for item in root.iterdir():
            if item.is_file():
                manifest.file_tree["."].append(item.name)
            elif item.is_dir() and not item.name.startswith("."):
                sub_files = []
                for sub in item.iterdir():
                    if sub.is_file():
                        sub_files.append(sub.name)
                    elif sub.is_dir():
                        sub_files.append(f"{sub.name}/")
                manifest.file_tree[item.name] = sub_files

        # Detect existing Dockerfile
        manifest.has_dockerfile = (root / "Dockerfile").exists()

        # Detect language + collect config files
        config_priority = [
            "package.json",
            "go.mod",
            "Cargo.toml",
            "requirements.txt",
            "pyproject.toml",
            "Pipfile",
            "composer.json",
            "Gemfile",
        ]
        for cfg_name in config_priority:
            cfg_path = root / cfg_name
            if cfg_path.exists():
                try:
                    content = cfg_path.read_text(encoding="utf-8", errors="ignore")
                    manifest.config_files[cfg_name] = content[:5000]
                except Exception:
                    pass

        # Detect lock files
        lock_names = [
            "go.sum",
            "Cargo.lock",
            "package-lock.json",
            "yarn.lock",
            "pnpm-lock.yaml",
            "composer.lock",
            "Gemfile.lock",
            "poetry.lock",
            "requirements.txt",
        ]
        for lock_name in lock_names:
            lock_path = root / lock_name
            if lock_path.exists():
                try:
                    content = lock_path.read_text(encoding="utf-8", errors="ignore")
                    manifest.lock_files[lock_name] = content[:2000]
                except Exception:
                    pass

        # Detect primary language + framework hint
        if "go.mod" in manifest.config_files:
            manifest.primary_language = "go"
            manifest.framework_hint = self._detect_go_framework(
                manifest.config_files["go.mod"]
            )
        elif "Cargo.toml" in manifest.config_files:
            manifest.primary_language = "rust"
            manifest.framework_hint = self._detect_rust_framework(
                manifest.config_files["Cargo.toml"]
            )
        elif "package.json" in manifest.config_files:
            manifest.primary_language = "node"
            manifest.framework_hint = self._detect_node_framework(
                manifest.config_files["package.json"]
            )
        elif (
            "requirements.txt" in manifest.config_files
            or "pyproject.toml" in manifest.config_files
        ):
            manifest.primary_language = "python"
            req = manifest.config_files.get("requirements.txt", "")
            pyproject = manifest.config_files.get("pyproject.toml", "")
            manifest.framework_hint = self._detect_python_framework(req, pyproject)
        elif "composer.json" in manifest.config_files:
            manifest.primary_language = "php"
            manifest.framework_hint = self._detect_php_framework(
                manifest.config_files["composer.json"]
            )
        elif "Gemfile" in manifest.config_files:
            manifest.primary_language = "ruby"
            manifest.framework_hint = self._detect_ruby_framework(
                manifest.config_files["Gemfile"]
            )

        # Discover entry points
        if manifest.primary_language == "go":
            ep = self._find_go_entry_point(root)
            if ep:
                manifest.entry_points["go"] = ep
        elif manifest.primary_language == "rust":
            ep = self._find_rust_entry_point(
                root, manifest.config_files.get("Cargo.toml", "")
            )
            if ep:
                manifest.entry_points["rust"] = ep
        elif manifest.primary_language == "python":
            ep = self._find_python_entry_point(root)
            if ep:
                manifest.entry_points["python"] = ep
        elif manifest.primary_language == "php":
            ep = self._find_php_entry_point(root)
            if ep:
                manifest.entry_points["php"] = ep
        elif manifest.primary_language == "ruby":
            ep = self._find_ruby_entry_point(root)
            if ep:
                manifest.entry_points["ruby"] = ep
        elif manifest.primary_language == "node":
            pkg = {}
            try:
                pkg = json.loads(manifest.config_files.get("package.json", "{}"))
            except Exception:
                pass
            ep = self._find_node_entry_point(root, pkg)
            if ep:
                manifest.entry_points["node"] = ep

        return manifest

    def _capture_dir_tree(
        self,
        path: Path,
        max_depth: int = 3,
        current_depth: int = 0,
    ) -> Dict[str, Any]:
        """
        Recursively capture directory structure up to max_depth.
        Returns a dict where keys are filenames and values are either
        'file' or nested dicts for subdirectories.
        """
        if current_depth >= max_depth:
            return {"...": "truncated"}

        result: Dict[str, Any] = {}
        try:
            for item in sorted(path.iterdir()):
                if item.is_file():
                    result[item.name] = "file"
                elif item.is_dir():
                    result[f"{item.name}/"] = self._capture_dir_tree(
                        item, max_depth, current_depth + 1
                    )
        except PermissionError:
            pass
        return result

    async def _probe_build_output(
        self,
        build_dir: str,
        build_cmd: str,
        framework: str = "",
    ) -> Dict[str, Any]:
        """
        Run the actual build command in a temp copy of the repo and
        capture the resulting artifact tree.  Best-effort: returns an
        empty tree if the build tool is unavailable or the build fails.
        """
        build_path = Path(build_dir)
        if not build_cmd:
            return {
                "build_success": False,
                "output_tree": {},
                "reason": "No build command provided",
            }

        # Determine dependency-install command from lock files
        install_cmd: Optional[str] = None
        if (build_path / "package-lock.json").exists():
            install_cmd = "npm ci --no-audit --no-fund"
        elif (build_path / "yarn.lock").exists():
            install_cmd = "yarn install --frozen-lockfile"
        elif (build_path / "pnpm-lock.yaml").exists():
            install_cmd = "pnpm install --frozen-lockfile"
        elif (build_path / "go.mod").exists():
            install_cmd = "go mod download"

        if not install_cmd and "node" in framework.lower():
            install_cmd = "npm install --no-audit --no-fund"

        # Check whether the build tool binary exists
        build_tool = build_cmd.split()[0]
        try:
            # Use shell=True so the command resolves the same way it does
            # in the user's interactive terminal (PowerShell aliases, nvm,
            # etc.). On Windows `where npm` can be empty while `npm` still
            # works as a PowerShell function/alias.
            check = await asyncio.create_subprocess_shell(
                f"{build_tool} --version",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await asyncio.wait_for(check.communicate(), timeout=5)
            if check.returncode != 0:
                return {
                    "build_success": False,
                    "output_tree": {},
                    "reason": f"{build_tool} not available in environment",
                }
        except Exception:
            return {
                "build_success": False,
                "output_tree": {},
                "reason": f"{build_tool} not available in environment",
            }

        # Run install + build in a temporary copy so we do not pollute
        # the original build context.
        temp_dir = tempfile.mkdtemp(prefix="build_probe_")
        try:
            shutil.copytree(
                build_dir,
                temp_dir,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(
                    ".git",
                    "node_modules",
                    ".next",
                    "dist",
                    "build",
                    "out",
                    "target",
                ),
            )

            full_cmd = f"cd {temp_dir}"
            if install_cmd:
                full_cmd += f" && {install_cmd}"
            full_cmd += f" && {build_cmd}"

            proc = await asyncio.create_subprocess_shell(
                full_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=300)
            except asyncio.TimeoutError:
                proc.kill()
                return {
                    "build_success": False,
                    "output_tree": {},
                    "reason": "Build timed out after 300s",
                }

            if proc.returncode != 0:
                out_tail = stdout.decode("utf-8", errors="ignore")[-1000:]
                err_tail = stderr.decode("utf-8", errors="ignore")[-1000:]
                return {
                    "build_success": False,
                    "output_tree": {},
                    "reason": f"Build failed (rc={proc.returncode}). stderr: {err_tail}  stdout: {out_tail}",
                }

            # Capture commonly-used output directories
            output_tree: Dict[str, Any] = {}
            output_dirs = [
                ".next",
                "dist",
                "build",
                "out",
                "target",
                ".output",
                "public",
            ]
            for out_dir in output_dirs:
                out_path = Path(temp_dir) / out_dir
                if out_path.exists():
                    output_tree[out_dir] = self._capture_dir_tree(out_path, max_depth=3)

            return {
                "build_success": True,
                "output_tree": output_tree,
                "reason": "Build succeeded",
            }

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    # -- Language-specific detectors ------------------------------------

    def _detect_go_framework(self, go_mod: str) -> str:
        frameworks = {
            "github.com/gin-gonic/gin": "gin",
            "github.com/labstack/echo": "echo",
            "github.com/gofiber/fiber": "fiber",
            "github.com/go-chi/chi": "chi",
            "github.com/gorilla/mux": "gorilla",
        }
        for dep, name in frameworks.items():
            if dep in go_mod:
                return name
        return "go"

    def _detect_rust_framework(self, cargo_toml: str) -> str:
        frameworks = {
            "actix-web": "actix",
            "rocket": "rocket",
            "axum": "axum",
            "warp": "warp",
        }
        for dep, name in frameworks.items():
            if dep in cargo_toml:
                return name
        return "rust"

    def _detect_node_framework(self, package_json: str) -> str:
        try:
            pkg = json.loads(package_json)
            deps = {
                **(pkg.get("dependencies") or {}),
                **(pkg.get("devDependencies") or {}),
            }
            if "next" in deps:
                return "nextjs"
            if "express" in deps:
                return "express"
            if "fastify" in deps:
                return "fastify"
            if "@angular/core" in deps:
                return "angular"
            if "vue" in deps and "vite" in deps:
                return "vue"
            if "react" in deps or "react-scripts" in deps or "vite" in deps:
                return "react"
            if "astro" in deps:
                return "astro"
            if "gatsby" in deps:
                return "gatsby"
        except Exception:
            pass
        return "node"

    def _detect_python_framework(self, requirements: str, pyproject: str) -> str:
        combined = (requirements + pyproject).lower()
        if "fastapi" in combined:
            return "fastapi"
        if "flask" in combined:
            return "flask"
        if "django" in combined:
            return "django"
        if "tornado" in combined:
            return "tornado"
        return "python"

    def _detect_php_framework(self, composer_json: str) -> str:
        try:
            comp = json.loads(composer_json)
            deps = comp.get("require", {})
            if "laravel/framework" in deps:
                return "laravel"
            if "symfony/framework-bundle" in deps:
                return "symfony"
            if "slim/slim" in deps:
                return "slim"
        except Exception:
            pass
        return "php"

    def _detect_ruby_framework(self, gemfile: str) -> str:
        if "rails" in gemfile:
            return "rails"
        if "sinatra" in gemfile:
            return "sinatra"
        if "hanami" in gemfile:
            return "hanami"
        return "ruby"

    # -- Entry-point finders ---------------------------------------------

    def _find_go_entry_point(self, root: Path) -> Optional[str]:
        """Find the shortest path to a .go file with 'package main'."""
        candidates = []
        for go_file in root.rglob("*.go"):
            if not go_file.is_file():
                continue
            # Skip vendor / node_modules / .git
            parts = go_file.relative_to(root).parts
            if any(p.startswith(".") or p in ("vendor", "node_modules") for p in parts):
                continue
            try:
                content = go_file.read_text(encoding="utf-8", errors="ignore")
                if (
                    content.startswith("package main")
                    or "\npackage main" in content[:500]
                ):
                    candidates.append(str(go_file.relative_to(root)).replace("\\", "/"))
            except Exception:
                pass
        if not candidates:
            return None
        # Prefer shorter paths (root-level main.go wins over cmd/server/main.go)
        candidates.sort(key=lambda p: (len(p.split("/")), p))
        return candidates[0]

    def _find_rust_entry_point(self, root: Path, cargo_toml: str) -> Optional[str]:
        """Find Rust binary name from [[bin]] or fall back to src/main.rs."""
        # Parse [[bin]] sections
        import re

        bin_paths = re.findall(
            r'\[\[bin\]\].*?path\s*=\s*"([^"]+)"', cargo_toml, re.DOTALL
        )
        if bin_paths:
            return bin_paths[0]
        if (root / "src" / "main.rs").exists():
            return "src/main.rs"
        return None

    def _find_python_entry_point(self, root: Path) -> Optional[str]:
        """Search for app.py, main.py, manage.py, or __main__ block."""
        candidates = [
            "app.py",
            "main.py",
            "manage.py",
            "src/app.py",
            "src/main.py",
            "api/app.py",
            "api/main.py",
        ]
        for rel in candidates:
            if (root / rel).exists():
                return rel
        # Search for __main__ block
        for py_file in root.rglob("*.py"):
            parts = py_file.relative_to(root).parts
            if any(
                p.startswith(".") or p in ("venv", ".venv", "__pycache__")
                for p in parts
            ):
                continue
            try:
                content = py_file.read_text(encoding="utf-8", errors="ignore")
                if "__name__" in content and "__main__" in content:
                    return str(py_file.relative_to(root)).replace("\\", "/")
            except Exception:
                pass
        return None

    def _find_php_entry_point(self, root: Path) -> Optional[str]:
        """Look for public/index.php or index.php."""
        for rel in ("public/index.php", "index.php", "src/index.php", "web/index.php"):
            if (root / rel).exists():
                return rel
        return None

    def _find_ruby_entry_point(self, root: Path) -> Optional[str]:
        """Look for config.ru, then bin/rails, then app.rb."""
        for rel in ("config.ru", "bin/rails", "app.rb", "src/app.rb"):
            if (root / rel).exists():
                return rel
        return None

    def _find_node_entry_point(self, root: Path, pkg: Dict) -> Optional[str]:
        """Use package.json main field or look for index.js/server.js."""
        main = pkg.get("main")
        if main and (root / main).exists():
            return main
        for rel in ("index.js", "server.js", "app.js", "src/index.js", "src/server.js"):
            if (root / rel).exists():
                return rel
        return None

    def _extract_go_version(self, go_mod: str) -> str:
        """Extract Go version from go.mod content."""
        match = re.search(r"^go\s+(\d+\.\d+)", go_mod, re.MULTILINE)
        if match:
            return match.group(1)
        return "1.21"

    def _verify_ai_output(
        self,
        file_modifications: List[Dict[str, Any]],
        manifest: RepoManifest,
        repo_dir: str,
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        Validate AI-generated file modifications against RepoManifest.
        Rejects Dockerfile modifications that reference COPY sources not
        present in the manifest or on disk.
        Returns (valid_modifications, error_messages).
        """
        errors: List[str] = []
        valid_mods: List[Dict[str, Any]] = []
        generated_files: set[str] = set()

        for mod in file_modifications:
            mod_name = mod.get("file") or mod.get("filename") or mod.get("path")
            if mod_name:
                generated_files.add(str(mod_name).replace("\\", "/"))

        # Build flat set of all files discovered in the manifest
        all_manifest_files: set[str] = set()
        for dir_name, files in manifest.file_tree.items():
            if dir_name == ".":
                for f in files:
                    all_manifest_files.add(f)
            else:
                for f in files:
                    all_manifest_files.add(f"{dir_name}/{f}")

        for mod in file_modifications:
            file_name = mod.get("file") or mod.get("filename") or mod.get("path")
            if not file_name:
                continue

            content = (
                mod.get("content")
                or mod.get("new_content")
                or mod.get("code")
                or mod.get("body")
                or ""
            )

            # Only validate Dockerfile content
            if file_name.lower() != "dockerfile":
                valid_mods.append(mod)
                continue

            import re as _re

            copy_matches = _re.findall(r"^COPY\s+(.*)$", content, _re.MULTILINE)
            bad_copies: List[str] = []
            # Known build artifacts that are generated during the build
            # and won't exist in the source file tree.
            _build_artifacts = {
                ".next", "dist", "build", "out", "target",
                "node_modules", ".next/standalone", ".next/static",
                ".next/standalone/server.js",
            }

            for copy_line in copy_matches:
                copy_line = copy_line.strip()
                if "--from" in copy_line:
                    # Validate COPY --from=builder for source dirs
                    # Strip the --from=<stage> flag to get the source path
                    from_parts = copy_line.split()
                    # Skip the --from=xxx token
                    real_parts = [p for p in from_parts if not p.startswith("--from")]
                    if len(real_parts) < 2:
                        continue
                    from_src = real_parts[0].strip("\"'")
                    # Strip /app/ prefix to get the repo-relative path
                    if from_src.startswith("/app/"):
                        from_src = from_src[5:]  # strip /app/
                    elif from_src.startswith("/"):
                        continue  # absolute system path, skip
                    # If it's a known build artifact, skip
                    if from_src in _build_artifacts or any(
                        from_src.startswith(a + "/") for a in _build_artifacts
                    ):
                        continue
                    # It's a SOURCE directory/file (like public/) — must exist
                    if from_src not in all_manifest_files:
                        # Also check as a directory (manifest may list dirs differently)
                        is_dir = any(
                            f.startswith(from_src + "/") or f == from_src
                            for f in all_manifest_files
                        )
                        if not is_dir:
                            src_path = Path(repo_dir) / from_src
                            if not src_path.exists():
                                bad_copies.append(from_src)
                    continue
                parts = copy_line.split()
                if len(parts) < 2:
                    continue
                sources = parts[:-1]
                for src in sources:
                    src = src.strip("\"'")
                    if "*" in src:
                        continue
                    if src.startswith("/app/") or src.startswith("/"):
                        continue
                    if src in generated_files or src.lstrip("./") in generated_files:
                        continue
                    if src not in all_manifest_files:
                        src_path = Path(repo_dir) / src
                        if not src_path.exists():
                            bad_copies.append(src)

            if bad_copies:
                errors.append(f"AI Dockerfile COPY missing sources: {bad_copies}")
                continue

            valid_mods.append(mod)

        return valid_mods, errors

    def _lint_dockerfile_preflight(
        self, build_dir: str, manifest: RepoManifest
    ) -> List[str]:
        errors: List[str] = []
        dockerfile_path = Path(build_dir) / "Dockerfile"
        if not dockerfile_path.exists():
            return ["No Dockerfile found"]

        content = dockerfile_path.read_text(encoding="utf-8")
        build_path = Path(build_dir)

        if not any(line.strip().startswith("FROM") for line in content.splitlines()):
            errors.append("Dockerfile missing FROM instruction")

        import re as _re

        # Known build artifacts that won't exist on disk before build
        _build_artifacts = {
            ".next", "dist", "build", "out", "target",
            "node_modules", ".next/standalone", ".next/static",
            ".next/standalone/server.js",
        }

        copy_matches = _re.findall(r"^COPY\s+(.*)$", content, _re.MULTILINE)
        for copy_line in copy_matches:
            copy_line = copy_line.strip()
            if "--from" in copy_line:
                # Validate source directories in COPY --from=builder lines
                from_parts = copy_line.split()
                real_parts = [p for p in from_parts if not p.startswith("--from")]
                if len(real_parts) < 2:
                    continue
                from_src = real_parts[0].strip("\"'")
                if from_src.startswith("/app/"):
                    from_src = from_src[5:]
                elif from_src.startswith("/"):
                    continue
                # Skip known build artifacts
                if from_src in _build_artifacts or any(
                    from_src.startswith(a + "/") for a in _build_artifacts
                ):
                    continue
                # Source dir/file must exist on disk
                src_path = Path(build_dir) / from_src
                if not src_path.exists():
                    errors.append(f"Dockerfile COPY --from=builder source missing on disk: {from_src}")
                continue
            parts = copy_line.split()
            if len(parts) < 2:
                continue
            sources = parts[:-1]
            for src in sources:
                src = src.strip("\"'")
                if "*" in src:
                    continue
                if src.startswith("/app/") or src.startswith("/"):
                    continue
                src_path = Path(build_dir) / src
                if not src_path.exists():
                    errors.append(f"Dockerfile COPY source missing on disk: {src}")

        # ── Next.js standalone vs SSR guard ──────────────────────────
        # If the Dockerfile references .next/standalone, verify that the
        # next.config actually has output: "standalone". Otherwise the
        # build will always fail because Next.js won't produce standalone output.
        if ".next/standalone" in content:
            next_config_content = ""
            for name in ("next.config.js", "next.config.ts", "next.config.mjs"):
                cfg_path = Path(build_dir) / name
                if cfg_path.exists():
                    try:
                        next_config_content = cfg_path.read_text(encoding="utf-8")
                    except Exception:
                        pass
                    break
            if "standalone" not in next_config_content:
                errors.append(
                    "Dockerfile uses .next/standalone but next.config does not have "
                    'output: "standalone". The build will fail. Use standard SSR mode '
                    "(copy node_modules + .next + package.json, CMD npm start)."
                )

        content_lower = content.lower()
        if _re.search(r"rm\s+-rf\s+/(?:\s|$|[*.\"'])", content_lower, _re.MULTILINE):
            errors.append("Dangerous command detected: rm -rf /")
        if _re.search(r"chmod\s+777\s+/(?:\s|$|[*.\"'])", content_lower, _re.MULTILINE):
            errors.append("Dangerous command detected: chmod 777 /")

        cmd_match = _re.search(r"^CMD\s+(.+)$", content, _re.MULTILINE)
        if cmd_match and "uvicorn" in cmd_match.group(1):
            inferred_target = self._infer_python_asgi_target(str(build_path))
            target_match = _re.search(
                r"uvicorn(?:\s+--\S+(?:\s+[^\s]+)?)*\s+([A-Za-z0-9_./]+:[A-Za-z0-9_]+)",
                cmd_match.group(1),
            )
            if target_match:
                module_target = target_match.group(1)
                module_name = module_target.split(":", 1)[0].replace("/", ".")
                module_path = build_path / f"{module_name.replace('.', os.sep)}.py"
                package_init = (
                    build_path / module_name.replace(".", os.sep) / "__init__.py"
                )
                if not module_path.exists() and not package_init.exists():
                    hint = f" (suggested: {inferred_target})" if inferred_target else ""
                    errors.append(
                        f"Dockerfile uvicorn target not found on disk: {module_target}{hint}"
                    )

        errors.extend(self._lint_dockerfile_repo_assumptions(build_dir))
        return errors

    def _lint_dockerfile_repo_assumptions(self, build_dir: str) -> List[str]:
        errors: List[str] = []
        dockerfile_path = Path(build_dir) / "Dockerfile"
        if not dockerfile_path.exists():
            return errors

        content = dockerfile_path.read_text(encoding="utf-8")
        build_path = Path(build_dir)
        workdir_matches = re.findall(r"^WORKDIR\s+(.+)$", content, re.MULTILINE)
        workdir = workdir_matches[-1].strip() if workdir_matches else "/app"
        ignored_prefixes = (
            "/etc",
            "/usr",
            "/run",
            "/tmp",
            "/var/cache",
            "/var/lib",
            "/var/log",
            "/bin",
            "/sbin",
            "/lib",
            "/lib64",
            "/opt",
            "/root",
            "/dev",
            "/proc",
            "/sys",
        )

        for run_line in re.findall(r"^RUN\s+(.+)$", content, re.MULTILINE):
            if "chmod" not in run_line and "chown" not in run_line:
                continue
            # Check absolute paths
            command_paths = re.findall(r"(/[A-Za-z0-9._/-]+)", run_line)
            for target in command_paths:
                if target.startswith(ignored_prefixes):
                    continue
                if not target.startswith(workdir):
                    continue
                rel_target = target[len(workdir) :].lstrip("/")
                if not rel_target:
                    continue
                repo_target = build_path / rel_target
                if repo_target.exists():
                    continue
                if (
                    f"mkdir -p {target}" in run_line
                    or f"mkdir {target}" in run_line
                    or "|| true" in run_line
                ):
                    continue
                errors.append(
                    f"Dockerfile assumes missing runtime path from repo: {target}"
                )

            # Check relative paths in chmod/chown (e.g. "chmod -R 775 storage bootstrap/cache")
            chmod_match = re.search(
                r"ch(?:mod|own)\s+(?:-R\s+)?(?:\S+\s+)+(.*)", run_line
            )
            if chmod_match:
                path_args = chmod_match.group(1).strip()
                # Split on && or ; to avoid matching subsequent commands
                path_args = re.split(r"\s*(?:&&|;|\|\|)\s*", path_args)[0]
                for path_arg in path_args.split():
                    path_arg = path_arg.strip()
                    if (
                        not path_arg
                        or path_arg.startswith("/")
                        or path_arg.startswith("-")
                    ):
                        continue
                    repo_target = build_path / path_arg
                    if repo_target.exists():
                        continue
                    if (
                        f"mkdir -p {path_arg}" in run_line
                        or "|| true" in run_line
                        or "2>/dev/null" in run_line
                    ):
                        continue
                    errors.append(
                        f"Dockerfile chmod/chown references path not in repo: {path_arg} (use mkdir -p or || true)"
                    )

        return errors

    def _apply_ai_file_modifications(
        self, build_dir: Path, file_modifications: List[Dict[str, Any]]
    ) -> List[str]:
        applied_files: List[str] = []
        for mod in file_modifications:
            file_name = mod.get("file") or mod.get("filename") or mod.get("path")
            if not file_name:
                print(
                    f"  ⚠ Skipping file modification with no file name: {list(mod.keys())}"
                )
                continue
            if ".." in file_name or file_name.startswith("/"):
                print(f"  ⚠ Skipping {file_name}: path traversal not allowed")
                continue
            new_content = (
                mod.get("content")
                or mod.get("new_content")
                or mod.get("code")
                or mod.get("body")
            )
            if not new_content:
                print(
                    f"  ⚠ Skipping {file_name}: no content provided (keys: {list(mod.keys())})"
                )
                continue
            if len(new_content) > 100_000:
                print(
                    f"  ⚠ Skipping {file_name}: content too large ({len(new_content)} chars)"
                )
                continue
            if file_name.lower() == "dockerfile":
                content_lower = new_content.lower()
                if re.search(
                    r"rm\s+-rf\s+/(?:\s|$|[*.\"'])", content_lower, re.MULTILINE
                ) or re.search(
                    r"chmod\s+777\s+/(?:\s|$|[*.\"'])", content_lower, re.MULTILINE
                ):
                    print(f"  ⚠ Skipping {file_name}: dangerous command detected")
                    continue
                if not any(
                    line.startswith("FROM") for line in new_content.splitlines()
                ):
                    print(f"  ⚠ Skipping {file_name}: no FROM instruction found")
                    continue
                import re as _re

                if _re.search(r"COPY\s+.*\s+2>/dev/null", new_content):
                    print(
                        f"  ⚠ AI Dockerfile has COPY with shell redirect — fixing automatically"
                    )
                    new_content = _re.sub(
                        r"(COPY\s+.+?)\s+2>/dev/null\s*\|\|\s*true", r"\1", new_content
                    )
                    new_content = _re.sub(
                        r"(COPY\s+.+?)\s+2>/dev/null", r"\1", new_content
                    )
            reason = mod.get("reason", "AI-determined modification")
            file_path = build_dir / file_name
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(new_content, encoding="utf-8")
            applied_files.append(file_name)
            print(f"  ✓ Modified {file_name}: {reason}")
        return applied_files

    def _validate_build_plan_consistency(
        self,
        build_plan: Dict[str, Any],
        manifest: RepoManifest,
    ) -> List[str]:
        """
        Static guardrail: catch obvious AI mistakes in build plan without
        framework-specific hardcoding. Returns list of warning strings.
        """
        errors: List[str] = []
        framework = (build_plan.get("framework") or "").lower()
        build_cmd = (build_plan.get("build_command") or "").lower()
        start_cmd = (build_plan.get("start_command") or "").lower()

        # Guardrail 1: Python frameworks must not use npm build commands
        python_frameworks = (
            "fastapi",
            "flask",
            "django",
            "python",
            "sanic",
            "tornado",
            "pyramid",
        )
        if any(fw in framework for fw in python_frameworks):
            if "npm" in build_cmd or "yarn" in build_cmd or "pnpm" in build_cmd:
                errors.append(
                    f"Python framework '{framework}' has npm/yarn build command: '{build_cmd}'. "
                    "Python apps do not use npm."
                )

        # Guardrail 2: Backend frameworks should not have empty start commands
        backend_frameworks = (
            "fastapi",
            "flask",
            "django",
            "python",
            "go",
            "rust",
            "php",
            "laravel",
            "symfony",
            "ruby",
            "rails",
            "sinatra",
            "java",
            "spring",
            "dotnet",
            "express",
            "fastify",
            "nest",
            "koa",
        )
        if any(fw in framework for fw in backend_frameworks) and not start_cmd:
            errors.append(
                f"Backend framework '{framework}' has no start_command. "
                "An HTTP-serving start command is required for ECS deployments."
            )

        # Guardrail 3: Framework hint from manifest should not wildly disagree with AI
        manifest_fw = (manifest.framework_hint or "").lower()
        if manifest_fw and manifest_fw != "unknown":
            backend_indicators = (
                "requirements.txt",
                "go.mod",
                "cargo.toml",
                "composer.json",
                "gemfile",
                "pom.xml",
                "build.gradle",
                ".csproj",
            )
            frontend_indicators = ("package.json",)
            manifest_is_backend = any(
                ind in manifest_fw for ind in backend_indicators
            ) or any(fw in manifest_fw for fw in backend_frameworks)
            manifest_is_frontend = any(
                ind in manifest_fw for ind in frontend_indicators
            ) or any(
                fw in manifest_fw
                for fw in ("next", "react", "vue", "angular", "svelte")
            )
            ai_is_frontend = any(
                fw in framework
                for fw in ("next", "react", "vue", "angular", "svelte", "node")
            )
            ai_is_backend = any(fw in framework for fw in backend_frameworks)
            if manifest_is_backend and ai_is_frontend:
                errors.append(
                    f"Manifest suggests backend ({manifest_fw}) but AI chose frontend ({framework}). "
                    "Trusting manifest; framework may be misidentified."
                )

        return errors

    async def _repair_dockerfile_with_ai(
        self,
        build_dir: str,
        deployment_type: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        errors: List[str],
        status_callback: Optional[Callable] = None,
    ) -> bool:
        try:
            from core.services.ai_agent_service import AIAgentService

            ai_service = AIAgentService()
            manifest = self._discover_repo_layout(build_dir)
            build_path = Path(build_dir)
            dockerfile_path = build_path / "Dockerfile"
            current_dockerfile = (
                dockerfile_path.read_text(encoding="utf-8")
                if dockerfile_path.exists()
                else ""
            )
            config_files = {}
            for cfg_name, cfg_content in manifest.config_files.items():
                config_files[cfg_name] = cfg_content[:5000] + (
                    "\n... (truncated)" if len(cfg_content) > 5000 else ""
                )
            for filename in [
                "Dockerfile",
                ".env.example",
                "package.json",
                "requirements.txt",
                "composer.json",
                "Gemfile",
                "go.mod",
                "Cargo.toml",
                "pom.xml",
                "build.gradle",
                "build.gradle.kts",
            ]:
                file_path = build_path / filename
                if file_path.exists() and filename not in config_files:
                    try:
                        content = file_path.read_text(encoding="utf-8")
                        config_files[filename] = content[:5000] + (
                            "\n... (truncated)" if len(content) > 5000 else ""
                        )
                    except Exception:
                        pass
            for csproj in build_path.glob("*.csproj"):
                try:
                    config_files[csproj.name] = csproj.read_text(encoding="utf-8")[
                        :5000
                    ]
                except Exception:
                    pass

            if status_callback:
                await status_callback(
                    "build_agent",
                    "repairing",
                    "Repairing Dockerfile with AI guardrails...",
                )

            system_prompt = """You repair ECS Dockerfiles for OpSynth. Return JSON only. Always return the full final Dockerfile in file_modifications as {\"file\": \"Dockerfile\", \"content\": \"...\", \"reason\": \"...\"}. Use the exact repo_manifest paths. Never guess entry points. Never use Docker COPY with shell redirects. Respect PORT. The final runtime must serve HTTP for web apps on the ECS port; never return worker-only processes, queue consumers, or php-fpm alone. For Laravel/PHP, use Apache, Nginx, Caddy, or `php artisan serve --host 0.0.0.0 --port $PORT`. Do not assume framework-specific directories exist unless the repo manifest proves they exist; create them with mkdir -p or guard chmod/chown with conditionals. If the repo contains an existing Dockerfile, use it only as reference and return a corrected final Dockerfile."""
            context = {
                "deployment_type": deployment_type,
                "errors": errors,
                "current_dockerfile": current_dockerfile,
                "config_files": config_files,
                "repo_manifest": {
                    "file_tree": manifest.file_tree,
                    "lock_files_present": list(manifest.lock_files.keys()),
                    "entry_points": manifest.entry_points,
                    "has_dockerfile": manifest.has_dockerfile,
                    "primary_language": manifest.primary_language,
                    "framework_hint": manifest.framework_hint,
                },
                "code_analysis_summary": {
                    "framework": code_analysis.get("framework"),
                    "app_type": code_analysis.get("appType"),
                    "build_command": code_analysis.get("buildCommand"),
                    "start_command": code_analysis.get("startCommand"),
                    "port": code_analysis.get("port") or config.get("port"),
                },
            }

            result = await ai_service.call_agent(
                agent_name="Dockerfile Repair Planner",
                system_prompt=system_prompt,
                context=context,
                response_format="json",
                max_tokens=6000,
            )
            file_modifications = (
                result.get("file_modifications", []) if isinstance(result, dict) else []
            )
            if isinstance(result, dict) and result.get("dockerfile"):
                file_modifications.append(
                    {
                        "file": "Dockerfile",
                        "content": result.get("dockerfile"),
                        "reason": "AI-generated Dockerfile repair",
                    }
                )

            verified_mods, ai_errors = self._verify_ai_output(
                file_modifications, manifest, build_dir
            )
            if ai_errors:
                print(f"  ⚠ AI Dockerfile repair verification failed: {ai_errors}")
            docker_mods = [
                mod
                for mod in verified_mods
                if (
                    mod.get("file") or mod.get("filename") or mod.get("path") or ""
                ).lower()
                == "dockerfile"
            ]
            if not docker_mods:
                return False

            self._apply_ai_file_modifications(build_path, verified_mods)
            return (build_path / "Dockerfile").exists()
        except Exception as e:
            print(f"⚠ AI Dockerfile repair failed: {e}")
            return False

    def _collect_context_files(
        self, build_path: Path, manifest: RepoManifest
    ) -> Dict[str, str]:
        config_files = {}
        for cfg_name, cfg_content in manifest.config_files.items():
            config_files[cfg_name] = cfg_content[:5000] + (
                "\n... (truncated)" if len(cfg_content) > 5000 else ""
            )
        for filename in [
            "Dockerfile",
            ".env.example",
            "package.json",
            "requirements.txt",
            "composer.json",
            "Gemfile",
            "go.mod",
            "Cargo.toml",
            "pom.xml",
            "build.gradle",
            "build.gradle.kts",
        ]:
            file_path = build_path / filename
            if file_path.exists() and filename not in config_files:
                try:
                    content = file_path.read_text(encoding="utf-8")
                    config_files[filename] = content[:5000] + (
                        "\n... (truncated)" if len(content) > 5000 else ""
                    )
                except Exception:
                    pass
        for csproj in build_path.glob("*.csproj"):
            try:
                config_files[csproj.name] = csproj.read_text(encoding="utf-8")[:5000]
            except Exception:
                pass
        # Collect framework-specific config files critical for derivation
        for pattern in [
            "next.config.js",
            "next.config.ts",
            "next.config.mjs",
            "vite.config.*",
            "nuxt.config.*",
            "astro.config.*",
            "svelte.config.*",
            "remix.config.*",
            "angular.json",
            "tsconfig.json",
            "pyproject.toml",
            "setup.py",
            "poetry.lock",
        ]:
            for match in build_path.glob(pattern):
                try:
                    if match.name not in config_files:
                        config_files[match.name] = match.read_text(encoding="utf-8")[
                            :5000
                        ]
                except Exception:
                    pass
        return config_files

    async def _ai_generate_dockerfile_node(
        self,
        build_dir: str,
        deployment_type: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        manifest: RepoManifest,
        env_vars: Optional[List[Dict[str, Any]]] = None,
        feedback: Optional[List[str]] = None,
        current_dockerfile: Optional[str] = None,
        observed_build_output: Optional[Dict[str, Any]] = None,
    ) -> str:
        from core.services.ai_agent_service import AIAgentService

        ai_service = AIAgentService()
        build_path = Path(build_dir)
        config_files = self._collect_context_files(build_path, manifest)

        fw_hint = str(code_analysis.get("framework") or "").lower()
        is_node = "next" in fw_hint or "react" in fw_hint or "node" in fw_hint
        has_build = bool(code_analysis.get("buildCommand"))

        if is_node and has_build:
            system_prompt = """You are a Principal DevOps and Infrastructure Engineer at OpSynth.
Your task is to generate a pristine, production-ready, standard Dockerfile for containerized deployment (e.g., AWS ECS).

CRITICAL REQUIREMENTS:
1. Return JSON containing "dockerfile" (the complete, fully functional Dockerfile), "dockerignore" (a complete .dockerignore file that excludes .git, node_modules, .next, dist, build, .env* — the Dockerfile installs its own deps), and "reason" (the design rationale).
2. Generate a MULTI-STAGE Dockerfile. Stage 1 ("builder") installs dependencies and builds. Stage 2 ("runner") copies only the production output into a minimal runtime image.
3. In the builder stage:
   - Use an official Node.js image (e.g., public.ecr.aws/docker/library/node:20-alpine).
   - Copy package.json and lock file first, then run `npm ci` (or yarn/pnpm equivalent based on which lock file exists). This ensures the dependency layer is cached by Docker.
   - Then COPY the rest of the source and run the build command.
4. In the runner stage:
   - Use the same minimal Node.js image.
   - Copy ONLY the files needed at runtime from the builder stage.
   - CRITICAL: For Next.js, you MUST read the actual next.config.js/ts/mjs content provided in the config_files to determine the output mode:
     a) If next.config LITERALLY contains `output: "standalone"` → copy `.next/standalone` and `.next/static`. CMD = `["node", "server.js"]`.
     b) If next.config does NOT contain `output: "standalone"` (or has no output field) → copy `node_modules` (production only via `npm ci --production`), `.next`, `package.json`, and `next.config.*`. CMD = `["npm", "start"]` or `["./node_modules/.bin/next", "start"]`.
   - NEVER use standalone mode unless you can point to the exact line in next.config that sets it. Using standalone when it's not configured will crash the build!
   - For ALL Next.js builds: ONLY copy the `public/` directory if you verified it actually exists in the repository file_tree. If it doesn't exist, DO NOT add a `COPY` command for it, otherwise the build will crash!
   - For React/Vite/CRA: use an nginx image and copy the `build/` or `dist/` directory.
5. Always EXPOSE the specified PORT and set ENV PORT to it.
6. The Dockerfile MUST be completely self-contained. It must install its own dependencies and run its own build. Do NOT assume any pre-built artifacts exist.
7. If feedback is provided from a previous pass, you MUST fully correct all problems."""
        else:
            system_prompt = """You are a Principal DevOps and Infrastructure Engineer at OpSynth.
Your task is to generate a pristine, production-ready, standard Dockerfile for containerized deployment (e.g., AWS ECS).

CRITICAL REQUIREMENTS:
1. Return JSON containing "dockerfile" (the complete, fully functional Dockerfile), "dockerignore" (a complete .dockerignore file tailored for the language/framework to exclude node_modules, .git, etc.), and "reason" (the design rationale).
2. The Dockerfile must be completely self-contained and standard. NEVER embed scripts, external repair runners, or base64-encoded file injectors in the RUN commands.
3. Always expose the specified PORT. Binds should always be on 0.0.0.0.
4. Ensure the start CMD and ENTRYPOINT are fully valid and exist. Never guess paths or use arbitrary executables.
5. All COPY instructions must reference files that are present in the repository file tree.
6. For projects that compile/build before deployment:
   - You are given OBSERVED_BUILD_OUTPUT which shows the actual directories and files created by running the build command on this repository.
   - Use ONLY paths from OBSERVED_BUILD_OUTPUT when writing COPY instructions. Do not guess paths.
   - COPY destination must place files exactly where the runtime entrypoint expects them.
   - Example (Next.js standalone):
       OBSERVED_BUILD_OUTPUT shows ".next/standalone/server.js" and ".next/static/css/..."
       Then you MUST write:
         COPY --from=builder /app/.next/standalone ./       # server.js lands at WORKDIR root
         COPY --from=builder /app/.next/static ./.next/static  # CSS lands at ./.next/static/
         CMD ["node", "server.js"]                          # references from root
       NEVER write:
         COPY --from=builder /app/.next/standalone ./.next/standalone
         CMD ["node", ".next/standalone/server.js"]
         COPY --from=builder /app/.next/static ./static
   - Do NOT copy full /app/node_modules when the build output already bundles dependencies.
   - When OBSERVED_BUILD_OUTPUT is empty or missing, consult repo_manifest.file_tree (provided in context). Only include COPY --from=builder lines for directories that actually exist in the repository. For example, if public/ is not present in repo_manifest.file_tree, you MUST NOT write COPY --from=builder /app/public ./public.
7. Make sure you use robust, official AWS ECR base images (e.g., public.ecr.aws/docker/library/node:18-alpine, python:3.11-slim, golang:1.21-alpine, etc.).
8. If feedback is provided from a previous verification pass, you MUST fully correct all highlighted problems."""

        context = {
            "deployment_type": deployment_type,
            "feedback_from_previous_attempts": feedback or [],
            "current_dockerfile_on_disk": current_dockerfile or "",
            "config_files": config_files,
            "repo_manifest": {
                "file_tree": manifest.file_tree,
                "lock_files_present": list(manifest.lock_files.keys()),
                "entry_points": manifest.entry_points,
                "has_dockerfile": manifest.has_dockerfile,
                "primary_language": manifest.primary_language,
                "framework_hint": manifest.framework_hint,
            },
            "code_analysis_summary": {
                "framework": code_analysis.get("framework"),
                "app_type": code_analysis.get("appType"),
                "build_command": code_analysis.get("buildCommand"),
                "start_command": code_analysis.get("startCommand"),
                "port": code_analysis.get("port") or config.get("port", 3000),
            },
            "source_directories": sorted(
                {f"{d}/{f}" for d, files in manifest.file_tree.items() for f in files}
                | set(manifest.file_tree.keys())
            ),
            "build_probe_status": {
                "succeeded": bool(
                    observed_build_output and observed_build_output.get("build_success")
                ),
                "reason": (observed_build_output or {}).get("reason", "unknown"),
            },
            "observed_build_output": observed_build_output or {},
        }

        result = await ai_service.call_agent(
            agent_name="Dockerfile Generator Node",
            system_prompt=system_prompt,
            context=context,
            response_format="json",
            max_tokens=8000,
        )

        if not isinstance(result, dict) or not result.get("dockerfile"):
            raise ValueError(
                f"AI Generator failed to produce a Dockerfile. Response: {result}"
            )

        dockerignore_content = result.get("dockerignore")
        if dockerignore_content:
            try:
                (build_path / ".dockerignore").write_text(dockerignore_content, encoding="utf-8")
                print("  ✓ AI generated .dockerignore file written to disk")
            except Exception as e:
                print(f"  ⚠ Failed to write .dockerignore: {e}")

        return result["dockerfile"]

    async def _ai_validate_dockerfile_node(
        self,
        dockerfile_content: str,
        build_dir: str,
        deployment_type: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        manifest: RepoManifest,
        observed_build_output: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, List[str]]:
        from core.services.ai_agent_service import AIAgentService

        ai_service = AIAgentService()
        build_path = Path(build_dir)
        config_files = self._collect_context_files(build_path, manifest)

        dockerfile_content = self._strip_ai_comments(dockerfile_content)

        fw_hint = str(code_analysis.get("framework") or "").lower()
        is_node = "next" in fw_hint or "react" in fw_hint or "node" in fw_hint
        has_build = bool(code_analysis.get("buildCommand"))

        if is_node and has_build:
            system_prompt = """You are a DevOps QA Specialist at OpSynth. Review the proposed Dockerfile and report issues.

CRITICAL CONTEXT:
The Dockerfile is a MULTI-STAGE build. Stage 1 ("builder") installs deps and runs the build. Stage 2 ("runner") copies only production output from the builder.

RULES:

BLOCKING ERRORS (is_valid=false):
1. BASE IMAGE: wrong language family (e.g. python for node project).
2. SAFETY: rm -rf /, chmod 777 on system paths.
3. COPY --from=builder references a SOURCE directory/file (like public/, static/, assets/) that does NOT exist in the file_tree. Build artifacts (.next, dist, build, node_modules, out, target, .next/standalone, .next/static) are always valid. But source directories like `public/` MUST exist in the file_tree — if they don't, the Docker COPY will fail and this is a BLOCKING error.

WARNINGS ONLY (is_valid=true, mention in feedback but DO NOT set is_valid=false):
- Missing EXPOSE line.
- Missing .dockerignore.
- COPY . . pattern.
- CMD uses npm start or npm run start instead of explicit binary.

Return JSON: {"is_valid": bool, "feedback": [string, ...]}.
If is_valid=true, feedback can still contain warnings. If is_valid=false, at least one feedback item must describe a blocking issue."""
        else:
            system_prompt = """You are a DevOps QA Specialist at OpSynth. Review the proposed Dockerfile and report issues.

You are given the proposed Dockerfile, the repo_manifest.file_tree (all files in the repo), observed_build_output (what the build command produces), and source_directories.

RULES:

BLOCKING ERRORS (is_valid=false):
1. COPY --from=builder <source>: Strip the /app/ prefix to get the repo-relative path. Then classify:
   a. BUILD ARTIFACTS (.next, .next/standalone, .next/static, dist, build, out, target, node_modules) — these are generated during the build. Do NOT flag them.
   b. SOURCE DIRECTORIES/FILES (public/, static/, assets/, config files like next.config.js, package.json) — these must ACTUALLY EXIST in the file_tree or source_directories. If a source dir/file is NOT in the file_tree, it is a BLOCKING ERROR because Docker COPY will fail.
2. CMD: target binary must be plausibly present. If clearly missing, flag as blocking. (EXCEPTION: If it's a build artifact like .next/standalone/server.js, assume it will exist).
3. WORKDIR: if mismatch would break the image at runtime.
4. BASE IMAGE: wrong language family (e.g. python for node project).
5. SAFETY: rm -rf /, chmod 777 on system paths.

WARNINGS ONLY (is_valid=true, mention in feedback but DO NOT set is_valid=false):
- Missing EXPOSE line or missing .dockerignore.
- COPY . . pattern (not a bug, just not optimal).
- Best-practice suggestions (add .dockerignore, exclude .env, etc.).
- WORKDIR set to non-standard path if it doesn't actually break anything.
- CMD uses npm start or npm run start instead of explicit binary.

CRITICAL: If ALL findings are warnings (not blocking errors), set is_valid=true.
Only set is_valid=false if at least one item clearly meets the BLOCKING ERRORS criteria above.
Do NOT reject a Dockerfile for missing .dockerignore, best-practice improvements, or COPY patterns that work correctly.

Return JSON: {"is_valid": bool, "feedback": [string, ...]}.
If is_valid=true, feedback can still contain warnings. If is_valid=false, at least one feedback item must describe a blocking issue."""

        context = {
            "proposed_dockerfile": dockerfile_content,
            "deployment_type": deployment_type,
            "config_files": config_files,
            "repo_manifest": {
                "file_tree": manifest.file_tree,
                "lock_files_present": list(manifest.lock_files.keys()),
                "entry_points": manifest.entry_points,
                "has_dockerfile": manifest.has_dockerfile,
                "primary_language": manifest.primary_language,
                "framework_hint": manifest.framework_hint,
            },
            "code_analysis_summary": {
                "framework": code_analysis.get("framework"),
                "app_type": code_analysis.get("appType"),
                "build_command": code_analysis.get("buildCommand"),
                "start_command": code_analysis.get("startCommand"),
                "port": code_analysis.get("port") or config.get("port", 3000),
            },
            "source_directories": sorted(
                {f"{d}/{f}" for d, files in manifest.file_tree.items() for f in files}
                | set(manifest.file_tree.keys())
            ),
            "build_probe_status": {
                "succeeded": bool(
                    observed_build_output and observed_build_output.get("build_success")
                ),
                "reason": (observed_build_output or {}).get("reason", "unknown"),
            },
            "observed_build_output": observed_build_output or {},
        }

        result = await ai_service.call_agent(
            agent_name="Dockerfile Verifier Node",
            system_prompt=system_prompt,
            context=context,
            response_format="json",
            max_tokens=6000,
        )

        if not isinstance(result, dict) or "is_valid" not in result:
            raise ValueError(
                f"AI Verifier failed to return a valid schema. Response: {result}"
            )

        raw_feedback = result.get("feedback") or []
        if isinstance(raw_feedback, str):
            feedback_list = [raw_feedback]
        elif isinstance(raw_feedback, list):
            feedback_list = [str(x) for x in raw_feedback]
        else:
            feedback_list = [str(raw_feedback)] if raw_feedback else []

        return bool(result.get("is_valid", False)), feedback_list

    async def _resolve_ai_first_dockerfile(
        self,
        build_dir: str,
        deployment_type: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        ai_build_plan: Dict[str, Any],
        env_vars: Optional[List[Dict[str, Any]]] = None,
        status_callback: Optional[Callable] = None,
    ) -> str:
        build_path = Path(build_dir)
        manifest = self._discover_repo_layout(build_dir)

        # 1. Probe actual build output for empirical ground truth
        # Optimization: We bypass the local build probe to save 1-4 minutes per run.
        # We rely strictly on AI framework heuristics rather than local NPM installs.
        observed_build_output = {
            "build_success": False,
            "output_tree": {},
            "reason": "Bypassed for 10x speed plan (deferred to CodeBuild)"
        }
        print(f"  → Build probe bypassed: {observed_build_output['reason']}")
        dockerfile_path = build_path / "Dockerfile"
        initial_dockerfile = None
        ignore_prevalidation_artifact = (
            dockerfile_path.exists()
            and config.get("_prevalidated_dockerfile_ready")
            and not config.get("env_rebuild_mode")
        )
        if ignore_prevalidation_artifact:
            # The pre-build validation Dockerfile is a same-run probe artifact,
            # not a durable cache. Never let initial deployments/new commits
            # silently reuse it; only env-var rebuilds consume cached/stored
            # Dockerfiles. Leave the file on disk so we don't risk deleting a
            # user-provided Dockerfile in an ambiguous repo; just don't feed it
            # back as the authoritative Dockerfile.
            print(
                "→ Ignoring pre-validation Dockerfile for normal deployment; "
                "running fresh Dockerfile generation"
            )
        if dockerfile_path.exists() and not ignore_prevalidation_artifact:
            initial_dockerfile = dockerfile_path.read_text(encoding="utf-8")
        else:
            file_modifications = (
                ai_build_plan.get("file_modifications", []) if ai_build_plan else []
            )
            for mod in file_modifications:
                mod_name = mod.get("file") or mod.get("filename") or mod.get("path")
                if mod_name and str(mod_name).lower() == "dockerfile":
                    initial_dockerfile = (
                        mod.get("content")
                        or mod.get("new_content")
                        or mod.get("code")
                        or mod.get("body")
                        or ""
                    )
                    break

        feedback = []
        best_dockerfile = initial_dockerfile
        pass_count = 0
        max_passes = 4
        dockerfile_source = "ai_generated"

        if (
            config.get("env_rebuild_mode")
            and config.get("_prevalidated_dockerfile_ready")
            and initial_dockerfile
        ):
            print("→ Fast env rebuild: reusing cached/pre-validated Dockerfile")
            if status_callback:
                await status_callback(
                    "build_agent",
                    "prepared",
                    "Fast env rebuild: reusing cached/pre-validated Dockerfile...",
                )
            self._sync_port_with_dockerfile(build_dir, code_analysis, config)
            return "cached"

        while pass_count < max_passes:
            print(f"🤖 AI Dockerfile Loop Pass {pass_count + 1}/{max_passes}...")
            if status_callback:
                await status_callback(
                    "build_agent",
                    "resolving",
                    f"AI Dockerfile loop pass {pass_count + 1}/{max_passes}...",
                )

            # A. Generate/Correct the Dockerfile
            try:
                current_df = await self._ai_generate_dockerfile_node(
                    build_dir=build_dir,
                    deployment_type=deployment_type,
                    code_analysis=code_analysis,
                    config=config,
                    manifest=manifest,
                    env_vars=env_vars,
                    feedback=feedback,
                    current_dockerfile=best_dockerfile or initial_dockerfile,
                    observed_build_output=observed_build_output,
                )
                current_df = self._post_process_ai_dockerfile(
                    dockerfile_content=current_df,
                    build_dir=build_dir,
                    code_analysis=code_analysis,
                )
            except Exception as e:
                print(f"  ⚠ Generator node error: {e}")
                current_df = best_dockerfile or initial_dockerfile
                if not current_df:
                    raise Exception(
                        f"AI Generator failed to produce any Dockerfile: {e}"
                    )

            # B. Validate the proposed Dockerfile using the Verifier Node
            try:
                is_valid, ai_feedback = await self._ai_validate_dockerfile_node(
                    dockerfile_content=current_df,
                    build_dir=build_dir,
                    deployment_type=deployment_type,
                    code_analysis=code_analysis,
                    config=config,
                    manifest=manifest,
                    observed_build_output=observed_build_output,
                )
            except Exception as e:
                print(
                    f"  ⚠ Verifier node error: {e}. Falling back to standard verification checks."
                )
                is_valid = False
                ai_feedback = [str(e)]

            # Combined verification checks
            orig_exists = dockerfile_path.exists()
            orig_content = (
                dockerfile_path.read_text(encoding="utf-8") if orig_exists else None
            )
            dockerfile_path.write_text(current_df, encoding="utf-8")

            try:
                lint_errors = self._lint_dockerfile_preflight(build_dir, manifest)
                runtime_errors: List[str] = []
                try:
                    self._validate_runtime_contract(build_dir, code_analysis, config)
                except Exception as e:
                    runtime_errors.append(str(e))
            except Exception:
                lint_errors = []
                runtime_errors = []
            finally:
                if orig_exists:
                    dockerfile_path.write_text(orig_content, encoding="utf-8")
                else:
                    if dockerfile_path.exists():
                        dockerfile_path.unlink()

            feedback_items = list(set(ai_feedback + lint_errors + runtime_errors))

            if is_valid or not feedback_items:
                if feedback_items:
                    print(f"  ✓ Pass {pass_count + 1} (valid with suggestions):")
                    for item in feedback_items:
                        print(f"    - {item}")
                dockerfile_path.write_text(current_df, encoding="utf-8")
                print(f"  ✓ Dockerfile approved on pass {pass_count + 1}!")
                best_dockerfile = current_df
                config["_prevalidated_dockerfile_ready"] = True
                config["_prevalidated_dockerfile_source"] = dockerfile_source
                break
            else:
                print(f"  ⚠ Pass {pass_count + 1} validation feedback:")
                for item in feedback_items:
                    print(f"    - {item}")
                feedback = feedback_items
                best_dockerfile = current_df
                pass_count += 1

        if feedback and pass_count >= max_passes:
            if best_dockerfile:
                dockerfile_path.write_text(best_dockerfile, encoding="utf-8")
                print(
                    "  ⚠ AI Loop finished with outstanding warnings. Proceeding with best attempt."
                )
            else:
                raise Exception(
                    "AI-first Dockerfile resolution failed to produce a valid Dockerfile after 4 passes:\n"
                    + "\n".join(feedback)
                )

        # ── Env-arg injection: add ARG + ENV for non-secret env vars so
        # `--build-arg X=val` actually reaches process.env in the
        # builder and runtime stages. Idempotent: vars already declared
        # in the Dockerfile are skipped. Without this, the AI-generated
        # Dockerfile silently drops build-args (Docker warns but proceeds),
        # and frameworks that bake env values at build time (Next.js,
        # Vite, Go -ldflags, Rust env!, Laravel config:cache, etc.) end
        # up with stale values in the running artifact.
        try:
            current_text = dockerfile_path.read_text(encoding="utf-8")
            buildable = self._filter_buildable_env_vars(
                config.get("_env_vars_for_dockerfile") or []
            )
            if buildable:
                patched = self._inject_env_args_into_dockerfile(current_text, buildable)
                if patched != current_text:
                    dockerfile_path.write_text(patched, encoding="utf-8")
                    print(
                        f"  ✓ Dockerfile env-arg block applied ({len(buildable)} vars)"
                    )
        except Exception as _e:
            # Never fail the build over a post-process glitch; the
            # fallback is "env vars not inlined" which is the same
            # behavior we had before this fix.
            print(f"  ⚠ Dockerfile env-arg injection skipped: {_e}")

        self._sync_port_with_dockerfile(build_dir, code_analysis, config)
        return dockerfile_source

    def _post_process_ai_dockerfile(
        self,
        dockerfile_content: str,
        build_dir: str,
        code_analysis: Dict[str, Any],
    ) -> str:
        """Apply deterministic post-processing to AI-generated Dockerfiles."""
        build_path = Path(build_dir)
        framework = (code_analysis.get("framework") or "").lower()
        package_json_path = build_path / "package.json"
        if not package_json_path.exists():
            return dockerfile_content

        is_nextjs = (
            "next" in framework
            or "/app/.next" in dockerfile_content
            or " next start" in dockerfile_content.lower()
        )
        if not is_nextjs:
            try:
                pkg_data = json.loads(package_json_path.read_text(encoding="utf-8"))
                deps = {
                    **(pkg_data.get("dependencies") or {}),
                    **(pkg_data.get("devDependencies") or {}),
                }
                is_nextjs = "next" in deps
            except Exception:
                is_nextjs = False
        if not is_nextjs:
            return dockerfile_content

        filtered_lines = []
        removed = 0
        for line in dockerfile_content.splitlines():
            normalized = line.strip().lower()
            if (
                normalized.startswith("copy --from=builder")
                and "node_modules" in normalized
            ):
                removed += 1
                continue
            filtered_lines.append(line)

        if removed:
            print(
                f"  🔧 Dockerfile fix: Removed {removed} COPY --from=builder node_modules line(s) from Next.js runner stage"
            )
            return "\n".join(filtered_lines)
        return dockerfile_content

    @staticmethod
    def _strip_ai_comments(dockerfile: str) -> str:
        """
        Remove self-justifying LLM comments from generated Dockerfiles.
        The AI Generator sometimes writes 'verified present in repo_manifest'
        comments that are false. These comments poison the verifier.
        """
        import re as _re

        pattern = _re.compile(
            r"#\s*(?:verified|auto.detected|detected\s+in|confirmed)\s+(?:present|in\s+repo|by|from).*$",
            _re.IGNORECASE,
        )
        result = []
        for line in dockerfile.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") and pattern.search(stripped):
                continue
            result.append(line)
        return "\n".join(result)

    def _sync_port_with_dockerfile(
        self,
        build_dir: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
    ) -> None:
        """
        Parse EXPOSE and ENV PORT from the Dockerfile and update
        code_analysis['port'] and config['port'] so infrastructure
        provisioning matches the container.
        """
        dockerfile_path = Path(build_dir) / "Dockerfile"
        if not dockerfile_path.exists():
            return

        content = dockerfile_path.read_text(encoding="utf-8")

        import re as _re

        expose_match = _re.search(
            r"^EXPOSE\s+(\d+)", content, _re.MULTILINE | _re.IGNORECASE
        )
        env_port_match = _re.search(
            r"^ENV\s+PORT\s*=\s*(\d+)", content, _re.MULTILINE | _re.IGNORECASE
        )

        detected_port = None
        if expose_match:
            detected_port = int(expose_match.group(1))
        elif env_port_match:
            detected_port = int(env_port_match.group(1))

        # For nginx-based images, also check listen directive
        if "nginx" in content.lower():
            listen_match = _re.search(r"listen\s+(\d+)", content, _re.IGNORECASE)
            if listen_match:
                nginx_port = int(listen_match.group(1))
                if detected_port is None or detected_port != nginx_port:
                    detected_port = nginx_port

        if detected_port is not None:
            current_port = code_analysis.get("port") or config.get("port", 3000)
            if current_port != detected_port:
                print(
                    f"  ⚠ Port sync: Dockerfile has port={detected_port}, analysis has port={current_port} — correcting"
                )
                code_analysis["port"] = detected_port
                config["port"] = detected_port

    def _infer_health_check_path(
        self,
        build_dir: str,
        framework: Optional[str],
        current_path: Optional[str] = None,
    ) -> Optional[str]:
        """Infer a likely ALB health check path from source routes when possible."""
        build_path = Path(build_dir)
        if not build_path.exists():
            return current_path

        framework_value = (framework or "").lower()
        existing_path = (current_path or "").strip() or None
        api_frameworks = (
            "fastapi",
            "flask",
            "django",
            "sanic",
            "tornado",
            "pyramid",
            "express",
            "fastify",
            "nest",
            "koa",
            "hapi",
            "adonis",
            "laravel",
            "symfony",
            "php",
            "codeigniter",
            "slim",
            "lumen",
            "rails",
            "sinatra",
            "ruby",
            "hanami",
            "go",
            "gin",
            "echo",
            "fiber",
            "chi",
            "rust",
            "actix",
            "rocket",
            "axum",
            "warp",
            "spring",
            "java",
            "quarkus",
            "micronaut",
            "dotnet",
            "aspnet",
            "blazor",
        )
        if not any(kw in framework_value for kw in api_frameworks):
            return existing_path or "/"

        route_patterns = [
            # Python decorators: @app.get("/health")
            re.compile(
                r'@\w+(?:\.\w+)?\.(?:get|post|put|delete|patch|head|options|route)\(\s*["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
            # Express/Koa/Fastify/Node: app.get('/health', ...) or router.get('/health', ...)
            re.compile(
                r'(?:app|router|server|api)\s*\.\s*(?:get|post|put|delete|patch|use|all)\s*\(\s*["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
            # Go Gin/Echo/Chi: r.GET("/health", ...) or e.GET("/health", ...)
            re.compile(
                r'\b\.\s*(?:GET|POST|PUT|DELETE|PATCH|Handle|HandleFunc)\s*\(\s*["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
            # Laravel: Route::get('/health', ...)
            re.compile(
                r'Route\s*::\s*(?:get|post|put|delete|patch|any|match)\s*\(\s*["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
            # Spring: @GetMapping("/health") or @RequestMapping("/health")
            re.compile(
                r'@(?:Get|Post|Put|Delete|Patch|Request)Mapping\s*\(\s*(?:value\s*=\s*)?["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
            # .NET Minimal API: app.MapGet("/health", ...)
            re.compile(
                r'\.\s*Map(?:Get|Post|Put|Delete|Patch)\s*\(\s*["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
            # Rust Actix/Axum: .route("/health", ...) or .get("/health", ...)
            re.compile(
                r'\.\s*(?:route|get|post|put|delete|resource)\s*\(\s*["\']([^"\']+)["\']',
                re.IGNORECASE,
            ),
            # Rails: get '/health' => ... or match '/health'
            re.compile(
                r"(?:get|post|put|delete|patch|match)\s+['\"]([^'\"]+)['\"]",
                re.IGNORECASE,
            ),
        ]
        discovered_routes = set()
        for source_file in build_path.rglob("*"):
            if not source_file.is_file():
                continue
            if source_file.suffix not in {
                ".py",
                ".js",
                ".ts",
                ".go",
                ".rs",
                ".php",
                ".rb",
                ".java",
                ".cs",
            }:
                continue
            parts = source_file.relative_to(build_path).parts
            if any(
                skip in parts
                for skip in (
                    "node_modules",
                    ".git",
                    "vendor",
                    "__pycache__",
                    ".venv",
                    "venv",
                    "dist",
                    "build",
                )
            ):
                continue
            try:
                content = source_file.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for pattern in route_patterns:
                for match in pattern.finditer(content):
                    route = match.group(1).strip()
                    if route.startswith("/"):
                        discovered_routes.add(route)

        preferred_paths = [
            "/health",
            "/healthz",
            "/health-check",
            "/ping",
            "/status",
            "/ready",
            "/",
        ]
        for candidate in preferred_paths:
            if candidate in discovered_routes:
                return candidate

        if existing_path and existing_path in discovered_routes:
            return existing_path

        if "/" in discovered_routes:
            return "/"

        return existing_path or "/health"

    def _extract_dockerfile_runtime_invocation(self, dockerfile_content: str) -> str:
        directives: List[str] = []
        for instruction in ("ENTRYPOINT", "CMD"):
            matches = re.findall(
                rf"^{instruction}\s+(.+)$",
                dockerfile_content,
                re.MULTILINE | re.IGNORECASE,
            )
            if matches:
                directives.append(matches[-1].strip())
        return " ".join(part for part in directives if part).strip()

    def _validate_http_runtime(
        self, build_dir: str, code_analysis: Dict[str, Any], config: Dict[str, Any]
    ) -> List[str]:
        dockerfile_path = Path(build_dir) / "Dockerfile"
        if not dockerfile_path.exists():
            return []

        runtime_family = self._runtime_family(code_analysis.get("framework"))
        if runtime_family not in {
            "node",
            "python",
            "php",
            "ruby",
            "go",
            "rust",
            "java",
            "dotnet",
        }:
            return []

        content = dockerfile_path.read_text(encoding="utf-8")
        content_lower = content.lower()
        from_images = " ".join(
            re.findall(r"^FROM\s+([^\s]+)", content, re.MULTILINE | re.IGNORECASE)
        ).lower()
        runtime_invocation = self._extract_dockerfile_runtime_invocation(content)
        # Normalize exec-form JSON syntax so both "npm start" and ["npm", "start"] match tokens
        runtime_invocation = (
            runtime_invocation.replace('"', "")
            .replace("'", "")
            .replace(",", "")
            .replace("[", "")
            .replace("]", "")
        )
        runtime_lower = runtime_invocation.lower()
        start_command = self._normalize_start_command(code_analysis.get("startCommand"))
        start_command_lower = (start_command or "").lower()
        combined_runtime = " ".join(
            part for part in (runtime_lower, start_command_lower) if part
        )
        errors: List[str] = []

        has_default_http_image = any(
            token in from_images for token in ("nginx", "httpd", "caddy")
        ) or ("php:" in from_images and "apache" in from_images)
        background_runtime_terms = (
            "celery",
            "rq worker",
            "sidekiq",
            "resque",
            "queue:work",
            "queue:listen",
            "artisan horizon",
            "schedule:work",
        )
        if any(term in combined_runtime for term in background_runtime_terms):
            errors.append(
                f"Runtime starts a background worker instead of an HTTP server: {start_command or runtime_invocation or combined_runtime}"
            )

        if not runtime_invocation and not has_default_http_image:
            errors.append(
                "Dockerfile does not declare a CMD/ENTRYPOINT for an HTTP-serving web runtime"
            )
            return errors

        if runtime_family == "php":
            has_php_http_runtime = has_default_http_image or any(
                token in combined_runtime
                for token in (
                    "apache2-foreground",
                    "httpd-foreground",
                    "php artisan serve",
                    "nginx",
                    "caddy",
                    "supervisord",
                )
            )
            has_php_fpm_only = "php-fpm" in combined_runtime or (
                ("php:" in from_images and "fpm" in from_images)
                and not combined_runtime
            )
            if has_php_fpm_only and not has_php_http_runtime:
                errors.append(
                    "Laravel/PHP ECS runtime cannot use php-fpm alone; it must serve HTTP with Apache, Nginx, Caddy, or `php artisan serve --host 0.0.0.0 --port $PORT`"
                )
            if "php artisan serve" in combined_runtime:
                if "0.0.0.0" not in combined_runtime:
                    errors.append(
                        "Laravel artisan runtime must bind to 0.0.0.0 for ECS/ALB"
                    )
                if (
                    "$port" not in combined_runtime
                    and "${port}" not in combined_runtime
                ):
                    errors.append(
                        "Laravel artisan runtime must use $PORT so ECS and the Dockerfile stay aligned"
                    )

            # Validate embedded nginx config for shell-style variable syntax
            # that nginx cannot parse (e.g. ${PORT:-80}, ${VAR:-default})
            if (
                "nginx" in combined_runtime
                or "supervisord" in combined_runtime
                or "nginx" in content_lower
            ):
                shell_var_pattern = re.compile(r"\$\{\w+:-[^}]+\}")
                shell_var_matches = shell_var_pattern.findall(content)
                if shell_var_matches:
                    errors.append(
                        f"Nginx config contains invalid shell-style variable expansion: {shell_var_matches}. "
                        f"Nginx does not support ${{VAR:-default}} syntax. Use a literal port or envsubst."
                    )
                # Check for listen directives with non-numeric values
                listen_pattern = re.compile(r"listen\s+([^;\s]+)")
                for listen_match in listen_pattern.finditer(content):
                    listen_val = listen_match.group(1)
                    if "$" in listen_val and not listen_val.isdigit():
                        errors.append(
                            f"Nginx 'listen' directive has variable '{listen_val}' which nginx cannot resolve at runtime. "
                            f"Use a literal port number instead."
                        )
            return errors

        if runtime_family == "node" and not has_default_http_image:
            runner_tokens = (
                "npm start",
                "npm run start",
                "yarn start",
                "yarn run start",
                "pnpm start",
                "pnpm run start",
                "bun start",
                "bun run start",
            )
            if any(token in combined_runtime for token in runner_tokens):
                resolved_node_start = None
                if build_dir:
                    pkg_path = Path(build_dir) / "package.json"
                    if pkg_path.exists():
                        try:
                            pkg_data = json.loads(pkg_path.read_text(encoding="utf-8"))
                            resolved_node_start = (pkg_data.get("scripts") or {}).get(
                                "start"
                            )
                        except Exception:
                            pass

                if not resolved_node_start:
                    errors.append(
                        "Dockerfile runs generic npm/yarn/pnpm/bun start but package.json has no 'start' script."
                    )
                else:
                    resolved_lower = resolved_node_start.lower()
                    node_http_tokens = (
                        "node ",
                        "next start",
                        "nuxt start",
                        "remix-serve",
                        "serve ",
                        "pm2",
                        "nodemon",
                        "ts-node",
                        "tsx",
                        "bun ",
                        "express",
                        "fastify",
                    )
                    if not any(t in resolved_lower for t in node_http_tokens):
                        errors.append(
                            f"package.json 'start' script resolves to non-HTTP command: '{resolved_node_start}'"
                        )
            else:
                direct_node_tokens = (
                    "node ",
                    "next start",
                    "nuxt start",
                    "remix-serve",
                    "serve ",
                    "pm2",
                    "nodemon",
                    "ts-node",
                    "tsx",
                    "bun ",
                )
                if not any(token in combined_runtime for token in direct_node_tokens):
                    errors.append(
                        f"Node ECS runtime does not look like an HTTP-serving command: {start_command or runtime_invocation or '<missing>'}"
                    )
        else:
            family_http_tokens = {
                "python": (
                    "gunicorn",
                    "uvicorn",
                    "hypercorn",
                    "daphne",
                    "flask run",
                    "python ",
                ),
                "ruby": ("puma", "rackup", "rails server", "ruby "),
                "java": ("java -jar", "java -cp"),
                "dotnet": ("dotnet ",),
            }
            required_tokens = family_http_tokens.get(runtime_family)
            if (
                required_tokens
                and not any(token in combined_runtime for token in required_tokens)
                and not has_default_http_image
            ):
                errors.append(
                    f"{runtime_family.capitalize()} ECS runtime does not look like an HTTP-serving command: {start_command or runtime_invocation or '<missing>'}"
                )

        return errors

    def _validate_runtime_contract(
        self,
        build_dir: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
    ) -> None:
        """Validate the final runtime contract before build or ECS rollout."""
        runtime_family = self._runtime_family(code_analysis.get("framework"))
        start_command = self._normalize_start_command(code_analysis.get("startCommand"))
        build_command = self._normalize_start_command(code_analysis.get("buildCommand"))
        errors = []
        contract = build_runtime_contract(code_analysis, config, build_dir=build_dir)
        errors.extend(validate_contract(contract))

        if runtime_family != "node" and self._uses_node_tooling(build_command):
            errors.append(
                f"Invalid build command for {runtime_family} runtime: {build_command}"
            )
        if runtime_family != "node" and self._uses_node_tooling(start_command):
            errors.append(
                f"Invalid start command for {runtime_family} runtime: {start_command}"
            )
        if (
            start_command
            and "$PORT" in start_command
            and not (code_analysis.get("port") or config.get("port"))
        ):
            errors.append("Start command references $PORT but no port is configured")

        inferred_health_check_path = self._infer_health_check_path(
            build_dir=build_dir,
            framework=code_analysis.get("framework"),
            current_path=config.get("health_check_path")
            or code_analysis.get("health_check_path"),
        )
        if inferred_health_check_path:
            config["health_check_path"] = inferred_health_check_path
            code_analysis["health_check_path"] = inferred_health_check_path

        if runtime_family == "python" and start_command and "uvicorn" in start_command:
            target_match = re.search(
                r"uvicorn(?:\s+--\S+(?:\s+[^\s]+)?)*\s+([A-Za-z0-9_./]+:[A-Za-z0-9_]+)",
                start_command,
            )
            if target_match:
                module_target = target_match.group(1)
                module_name = module_target.split(":", 1)[0].replace("/", ".")
                build_path = Path(build_dir)
                module_path = build_path / f"{module_name.replace('.', os.sep)}.py"
                package_init = (
                    build_path / module_name.replace(".", os.sep) / "__init__.py"
                )
                if not module_path.exists() and not package_init.exists():
                    inferred_target = self._infer_python_asgi_target(build_dir)
                    hint = f" (suggested: {inferred_target})" if inferred_target else ""
                    errors.append(
                        f"Python ASGI target not found on disk: {module_target}{hint}"
                    )

        errors.extend(self._validate_http_runtime(build_dir, code_analysis, config))
        dockerfile_path = Path(build_dir) / "Dockerfile"
        if dockerfile_path.exists():
            try:
                dockerfile_content = dockerfile_path.read_text(
                    encoding="utf-8", errors="ignore"
                )
                errors.extend(
                    validate_dockerfile_for_contract(
                        dockerfile_content, contract, build_dir=build_dir
                    )
                )
            except Exception as exc:
                errors.append(
                    f"Could not read Dockerfile for contract validation: {exc}"
                )

        if errors:
            raise Exception(
                "Runtime contract validation FAILED:\n"
                + "\n".join(f"  - {error}" for error in errors)
            )

    def _wait_for_ecr_image_ready(
        self,
        ecr_client,
        repository_name: str,
        image_tag: str = "latest",
        max_wait_seconds: int = 60,
        ecs_pull_buffer_seconds: int = 12,
    ) -> dict:
        """Wait until the pushed image tag is readable from ECR before ECS deployment."""
        image_missing_exception = getattr(
            ecr_client.exceptions, "ImageNotFoundException", Exception
        )
        start_time = time.time()
        while time.time() - start_time < max_wait_seconds:
            try:
                image = ecr_client.describe_images(
                    repositoryName=repository_name,
                    imageIds=[{"imageTag": image_tag}],
                )["imageDetails"][0]
                print(
                    f"✓ ECR image ready: {repository_name}:{image_tag} "
                    f"(digest={image.get('imageDigest', 'unknown')})"
                )
                if ecs_pull_buffer_seconds > 0:
                    print(
                        f"  → Waiting {ecs_pull_buffer_seconds}s for ECR replication to reach ECS pull endpoints"
                    )
                    time.sleep(ecs_pull_buffer_seconds)
                return image
            except image_missing_exception:
                elapsed = int(time.time() - start_time)
                print(
                    f"  → Waiting for ECR image manifest: {repository_name}:{image_tag} ({elapsed}s)"
                )
                time.sleep(3)

        raise Exception(
            f"ECR image {repository_name}:{image_tag} not readable after {max_wait_seconds}s"
        )

    async def pre_build_validate(
        self,
        repo_dir: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Fail-fast validation: discover repo, run AI prep, verify AI output,
        lint Dockerfile, sync port. Called BEFORE infrastructure provisioning
        so broken Dockerfiles abort before AWS resources are created.
        """
        if status_callback:
            await status_callback(
                "build_agent",
                "validating",
                "Validating build plan before provisioning infrastructure...",
            )

        # Resolve component path early to get accurate language/framework detection in monorepos
        target_dir = repo_dir
        component_path = code_analysis.get("componentPath", "")
        if component_path and component_path not in (".", "/", ""):
            target_dir = str(resolve_component_dir(repo_dir, component_path))
            
        manifest = self._discover_repo_layout(target_dir)
        print(
            f"🔍 Pre-build validation: {manifest.primary_language} / {manifest.framework_hint}"
        )

        try:
            ai_build_plan = await self._ai_prepare_build(
                repo_dir=repo_dir,
                deployment_type="ecs_app",
                code_analysis=code_analysis,
                config=config,
                status_callback=status_callback,
            )
        except Exception as e:
            print(f"⚠ AI build prep failed during validation: {e}")
            raise

        # Static guardrail: catch obvious AI framework/build mismatches
        _guardrail_errors = self._validate_build_plan_consistency(
            ai_build_plan, manifest
        )
        for _err in _guardrail_errors:
            print(f"  ⚠ Build plan guardrail: {_err}")

        component_path = code_analysis.get("componentPath", "").lstrip("/\\")
        ai_component_path = self._normalize_component_path_hint(
            Path(repo_dir),
            ai_build_plan.get("component_path", ""),
        )
        if ai_component_path and (Path(repo_dir) / ai_component_path).exists():
            component_path = ai_component_path
        component_path = self._resolve_build_component_path(repo_dir, component_path)
        build_dir = Path(repo_dir)
        if component_path:
            build_dir = build_dir / component_path

        framework = ai_build_plan.get(
            "framework", code_analysis.get("framework", "unknown")
        ).lower()

        raw_build_cmd = ai_build_plan.get("build_command") or code_analysis.get(
            "buildCommand"
        )
        # Sanitize: strip "next export" for ECS server targets — AI often hallucinates it
        if raw_build_cmd and "next export" in str(raw_build_cmd).lower():
            print(
                f"  ⚠ Stripping 'next export' from build command for ECS target: {raw_build_cmd}"
            )
            raw_build_cmd = (
                str(raw_build_cmd)
                .replace("next export", "")
                .replace("&&", "")
                .replace("  ", " ")
                .strip()
            )
            if raw_build_cmd.endswith("&&"):
                raw_build_cmd = raw_build_cmd[:-2].strip()
            if raw_build_cmd.startswith("&&"):
                raw_build_cmd = raw_build_cmd[2:].strip()
            if not raw_build_cmd:
                raw_build_cmd = ""
        code_analysis.update(
            {
                "framework": framework,
                "port": ai_build_plan.get("port", code_analysis.get("port", 3000)),
                "buildCommand": self._normalize_build_command(raw_build_cmd),
                "startCommand": self._normalize_start_command(
                    ai_build_plan.get("start_command")
                    or code_analysis.get("startCommand")
                ),
                "outputDirectory": ai_build_plan.get(
                    "output_directory", code_analysis.get("outputDirectory", "")
                ),
                "componentPath": component_path,
            }
        )
        code_analysis = self._sanitize_runtime_plan(code_analysis, build_dir)

        dockerfile_source = await self._resolve_ai_first_dockerfile(
            build_dir=str(build_dir),
            deployment_type="ecs_app",
            code_analysis=code_analysis,
            config=config,
            ai_build_plan=ai_build_plan,
            env_vars=None,
            status_callback=status_callback,
        )

        # Step 7.5: Infer a real health check path from source code so ECS/ALB
        # doesn't blindly assume `/health` for every API framework.
        inferred_health_check_path = self._infer_health_check_path(
            build_dir=str(build_dir),
            framework=code_analysis.get("framework") or manifest.framework_hint,
            current_path=config.get("health_check_path")
            or code_analysis.get("health_check_path"),
        )
        if inferred_health_check_path:
            current_health_path = config.get("health_check_path") or code_analysis.get(
                "health_check_path"
            )
            if current_health_path != inferred_health_check_path:
                print(
                    f"  ⚠ Health check sync: inferred path={inferred_health_check_path}, "
                    f"configured path={current_health_path or 'none'} — correcting"
                )
            config["health_check_path"] = inferred_health_check_path
            code_analysis["health_check_path"] = inferred_health_check_path
        print(
            f"→ Pre-build deployment summary: componentPath={code_analysis.get('componentPath') or '/'}, "
            f"port={code_analysis.get('port') or 'unknown'}, "
            f"health_check_path={code_analysis.get('health_check_path') or config.get('health_check_path') or 'none'}, "
            f"dockerfileSource={dockerfile_source}"
        )

        print("✅ Pre-build validation passed — Dockerfile looks correct")
        dockerfile_path = build_dir / "Dockerfile"
        return {
            "status": "passed",
            "manifest": {
                "primary_language": manifest.primary_language,
                "framework_hint": manifest.framework_hint,
                "entry_points": manifest.entry_points,
                "lock_files": list(manifest.lock_files.keys()),
                "has_dockerfile": manifest.has_dockerfile,
            },
            "dockerfile_preview": dockerfile_path.read_text(encoding="utf-8")[:500],
        }

    async def _clone_repository(
        self,
        app_id: str,
        code_analysis: Dict[str, Any],
        status_callback: Optional[Callable] = None,
        session: Optional[boto3.Session] = None,
        source_commit_sha: Optional[str] = None,
    ) -> str:
        """
        Get the application's source code to a temp directory.

        Supports two source types:
        - GitHub: Clone the repository using git
        - ZIP: Download and extract from S3
        """
        from core.database.firebase import initialize_store

        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()

        if not app_doc.exists:
            raise Exception(f"Application {app_id} not found")

        app_data = app_doc.to_dict()
        source_type = app_data.get("sourceType", "github")

        # Handle ZIP uploads from S3
        if source_type == "zip":
            return await self._download_zip_source(
                app_id, app_data, status_callback, session
            )

        # Handle GitHub repositories (default)
        source_repo = app_data.get("sourceRepo")

        if not source_repo:
            raise Exception("Source repository not found in application")

        owner = source_repo.get("owner")
        repo = source_repo.get("repo")
        branch = source_repo.get("branch", "main")
        source_commit_sha = (
            source_commit_sha or code_analysis.get("_source_commit_sha") or ""
        ).strip()

        if not owner or not repo:
            raise Exception("Repository owner or name not found")

        repo_url = f"https://github.com/{owner}/{repo}.git"
        temp_dir = tempfile.mkdtemp(prefix=f"opsynth-build-{app_id}-")

        if source_commit_sha:
            print(
                f"→ Cloning repository: {repo_url} (branch: {branch}, commit: {source_commit_sha[:7]})"
            )
        else:
            print(f"→ Cloning repository: {repo_url} (branch: {branch})")

        if status_callback:
            await status_callback(
                "build_agent", "cloning", f"Cloning {owner}/{repo}..."
            )

        clone_cmd = ["git", "clone", "--branch", branch, repo_url, temp_dir]
        if not source_commit_sha:
            clone_cmd[2:2] = ["--depth", "1"]

        clone_result = subprocess.run(
            clone_cmd,
            capture_output=True,
            text=True,
            timeout=300,
        )

        if clone_result.returncode != 0:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise Exception(f"Git clone failed: {clone_result.stderr}")

        if source_commit_sha:
            checkout_result = subprocess.run(
                ["git", "-C", temp_dir, "checkout", "--detach", source_commit_sha],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if checkout_result.returncode != 0:
                shutil.rmtree(temp_dir, ignore_errors=True)
                raise Exception(
                    f"Git checkout failed for commit {source_commit_sha}: {checkout_result.stderr}"
                )
            print(f"✓ Checked out deployed commit: {source_commit_sha[:7]}")

        print(f"✓ Repository cloned to: {temp_dir}")
        return temp_dir

    @staticmethod
    def _get_git_commit_hash(repo_dir: str) -> Optional[str]:
        """Return the full git commit hash from a cloned repository, or None."""
        git_dir = Path(repo_dir) / ".git"
        if not git_dir.exists():
            return None
        try:
            result = subprocess.run(
                ["git", "-C", repo_dir, "rev-parse", "HEAD"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return result.stdout.strip()
        except Exception as e:
            print(f"⚠ Could not read git commit hash: {e}")
        return None

    async def _download_zip_source(
        self,
        app_id: str,
        app_data: Dict[str, Any],
        status_callback: Optional[Callable] = None,
        session: Optional[boto3.Session] = None,
    ) -> str:
        """
        Download and extract ZIP source from S3.

        Used for applications created via ZIP upload instead of GitHub.
        """
        import zipfile

        source_zip = app_data.get("sourceZip")
        if not source_zip:
            raise Exception("No ZIP source found for this application")

        bucket = source_zip.get("bucket")
        key = source_zip.get("key")

        if not bucket or not key:
            raise Exception("Invalid ZIP source configuration")

        print(f"→ Downloading ZIP from S3: s3://{bucket}/{key}")

        if status_callback:
            await status_callback(
                "build_agent", "downloading", f"Downloading source from S3..."
            )

        # Create S3 client from session
        s3_client = session.client("s3") if session else boto3.client("s3")

        temp_dir = tempfile.mkdtemp(prefix=f"opsynth-build-{app_id}-")
        zip_path = os.path.join(temp_dir, "source.zip")

        try:
            # Download ZIP from S3
            s3_client.download_file(bucket, key, zip_path)

            print(f"✓ ZIP downloaded ({os.path.getsize(zip_path) / 1024:.1f} KB)")

            if status_callback:
                await status_callback(
                    "build_agent", "extracting", f"Extracting source files..."
                )

            # Extract ZIP
            extract_dir = os.path.join(temp_dir, "extracted")
            os.makedirs(extract_dir, exist_ok=True)

            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_dir)

            # Handle case where ZIP contains a single root folder
            extracted_contents = os.listdir(extract_dir)
            if len(extracted_contents) == 1:
                single_item = os.path.join(extract_dir, extracted_contents[0])
                if os.path.isdir(single_item):
                    # Move contents up - the single folder becomes the root
                    print(f"  ZIP has single root folder: {extracted_contents[0]}")
                    extract_dir = single_item

            # Remove the zip file to save space
            os.remove(zip_path)

            print(f"✓ Source extracted to: {extract_dir}")
            return extract_dir

        except Exception as e:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise Exception(f"Failed to download/extract ZIP: {str(e)}")

    def _detect_component_and_framework(
        self,
        repo_dir: str,
        selected_component: str = "",
    ) -> Optional[Dict[str, Any]]:
        """
        Auto-detect component directory and framework by scanning the repo.

        Used when code analysis is outdated or missing. Scans for directories
        containing package.json (Node.js) or requirements.txt (Python) and
        detects the framework from dependencies.

        For monorepos, matches against selected_component name.
        E.g. selected_component="client-nextjs" matches dir "client/"

        Args:
            repo_dir: Path to cloned repository
            selected_component: Selected component ID (e.g. "client-nextjs")

        Returns:
            Dict with component_path, framework, port, build_command, start_command
            or None if nothing useful detected
        """
        repo_path = Path(repo_dir)

        # Collect candidate directories with project files
        candidates = []

        # Check root directory
        root_info = self._analyze_project_dir(repo_path)
        if root_info:
            root_info["component_path"] = ""
            root_info["dir_name"] = ""
            candidates.append(root_info)

        # Check immediate subdirectories (monorepo components)
        for child in repo_path.iterdir():
            if child.is_dir() and not child.name.startswith("."):
                child_info = self._analyze_project_dir(child)
                if child_info:
                    child_info["component_path"] = child.name
                    child_info["dir_name"] = child.name
                    candidates.append(child_info)

        if not candidates:
            print(f"  ⚠ No project directories detected in repository")
            return None

        # If only one candidate (not a monorepo), use it
        if len(candidates) == 1:
            result = candidates[0]
            print(f"  ✓ Single project detected: {result.get('framework', 'unknown')}")
            return result

        # Multiple candidates (monorepo) — try to match against selected_component
        if selected_component:
            # Extract the directory hint from the component ID
            # e.g. "client-nextjs" → try "client", "client-nextjs"
            # e.g. "frontend-react" → try "frontend", "frontend-react"
            component_parts = selected_component.lower().split("-")
            hints = [selected_component.lower()]
            if len(component_parts) > 1:
                # Add the first part as a hint (e.g. "client" from "client-nextjs")
                hints.append(component_parts[0])
                # Add without the last part which is often the framework name
                hints.append("-".join(component_parts[:-1]))

            print(
                f"  → Monorepo: {len(candidates)} components, matching against '{selected_component}'"
            )
            print(f"    Hint patterns: {hints}")

            for hint in hints:
                for candidate in candidates:
                    dir_name = candidate.get("dir_name", "").lower()
                    if dir_name and dir_name == hint:
                        print(
                            f"  ✓ Matched component directory: {candidate['component_path']}"
                        )
                        return candidate

            # Fuzzy match: check if any directory name is contained in the component name
            for candidate in candidates:
                dir_name = candidate.get("dir_name", "").lower()
                if dir_name and dir_name in selected_component.lower():
                    print(f"  ✓ Fuzzy matched component: {candidate['component_path']}")
                    return candidate

        # No match found — pick the first non-root candidate with a framework
        for candidate in candidates:
            if candidate.get("component_path") and candidate.get("framework") not in (
                "",
                "unknown",
            ):
                print(
                    f"  ⚠ No component match, using first detected: {candidate['component_path']}"
                )
                return candidate

        # Absolute fallback — return root if it has a framework
        if candidates[0].get("framework") not in ("", "unknown"):
            return candidates[0]

        return candidates[0] if candidates else None

    def _analyze_project_dir(self, dir_path: Path) -> Optional[Dict[str, Any]]:
        """
        Analyze a directory to detect project type and framework.

        Returns:
            Dict with framework, port, build_command, start_command or None
        """
        result = {}

        # Check for Node.js project
        package_json_path = dir_path / "package.json"
        if package_json_path.exists():
            try:
                pkg = json.loads(package_json_path.read_text(encoding="utf-8"))
                deps = {
                    **(pkg.get("dependencies") or {}),
                    **(pkg.get("devDependencies") or {}),
                }
                scripts = pkg.get("scripts", {})

                # Detect framework from dependencies
                if "next" in deps:
                    result["framework"] = "nextjs"
                    result["port"] = 3000
                    result["build_command"] = "npm run build"
                    result["start_command"] = self._infer_node_start_command(
                        dir_path, pkg, scripts, "npm start"
                    )
                elif "express" in deps:
                    result["framework"] = "express"
                    result["port"] = (
                        int(deps.get("PORT", 3000))
                        if isinstance(deps.get("PORT"), (int, str))
                        else 3000
                    )
                    result["build_command"] = "npm run build"
                    result["start_command"] = self._infer_node_start_command(
                        dir_path, pkg, scripts, "npm start"
                    )
                elif "vite" in deps and "vue" in deps:
                    result["framework"] = "vue"
                    result["port"] = 3000
                    result["build_command"] = "npm run build"
                elif "vite" in deps or "react-scripts" in deps:
                    result["framework"] = "react"
                    result["port"] = 3000
                    result["build_command"] = "npm run build"
                elif "react" in deps:
                    result["framework"] = "react"
                    result["port"] = 3000
                    result["build_command"] = "npm run build"
                elif "@angular/core" in deps:
                    result["framework"] = "angular"
                    result["port"] = 4200
                    result["build_command"] = "npm run build"
                elif "fastify" in deps:
                    result["framework"] = "fastify"
                    result["port"] = 3000
                    result["start_command"] = self._infer_node_start_command(
                        dir_path, pkg, scripts, "npm start"
                    )
                else:
                    result["framework"] = "node"
                    result["port"] = 3000
                    result["start_command"] = self._infer_node_start_command(
                        dir_path, pkg, scripts, "npm start"
                    )

                # Check scripts for hints
                if "build" in scripts:
                    result["build_command"] = "npm run build"
                if "start" in scripts:
                    result["start_command"] = "npm start"
                if "dev" in scripts and "start" not in scripts:
                    result["start_command"] = self._infer_node_start_command(
                        dir_path, pkg, scripts, "npm run dev"
                    )

                return result

            except (json.JSONDecodeError, Exception) as e:
                print(f"  ⚠ Failed to parse {package_json_path}: {e}")
                return {"framework": "node", "port": 3000}

        # Check for Python project
        requirements_path = dir_path / "requirements.txt"
        pipfile_path = dir_path / "Pipfile"
        pyproject_path = dir_path / "pyproject.toml"

        if (
            requirements_path.exists()
            or pipfile_path.exists()
            or pyproject_path.exists()
        ):
            result["framework"] = "python"
            result["port"] = 8000

            # Try to detect Python framework
            req_content = ""
            if requirements_path.exists():
                req_content = requirements_path.read_text(encoding="utf-8").lower()

            if "django" in req_content:
                result["framework"] = "django"
                result["port"] = 8000
            elif "flask" in req_content:
                result["framework"] = "flask"
                result["port"] = 5000
            elif "fastapi" in req_content:
                result["framework"] = "fastapi"
                result["port"] = 8000

            return result

        # Check for Go project
        go_mod_path = dir_path / "go.mod"
        if go_mod_path.exists():
            result["framework"] = "go"
            result["port"] = 8080
            result["build_command"] = "go build -o server ."
            result["start_command"] = "./server"
            return result

        # Check for Rust project
        cargo_toml_path = dir_path / "Cargo.toml"
        if cargo_toml_path.exists():
            result["framework"] = "rust"
            result["port"] = 8080
            result["build_command"] = "cargo build --release"
            result["start_command"] = "./target/release/server"
            return result

        # Check for PHP/Laravel project
        composer_json_path = dir_path / "composer.json"
        if composer_json_path.exists():
            result["framework"] = "php"
            result["port"] = 80
            try:
                composer = json.loads(composer_json_path.read_text(encoding="utf-8"))
                deps = composer.get("require", {})
                if "laravel/framework" in deps:
                    result["framework"] = "laravel"
                    result["port"] = 8000
                    result["start_command"] = (
                        "php artisan serve --host=0.0.0.0 --port=$PORT"
                    )
                elif "symfony/framework-bundle" in deps:
                    result["framework"] = "symfony"
                    result["port"] = 8000
            except (json.JSONDecodeError, Exception):
                pass
            return result

        # Check for Ruby project
        gemfile_path = dir_path / "Gemfile"
        if gemfile_path.exists():
            result["framework"] = "ruby"
            result["port"] = 3000
            try:
                gemfile_content = gemfile_path.read_text(encoding="utf-8").lower()
                if "rails" in gemfile_content:
                    result["framework"] = "rails"
                    result["start_command"] = (
                        "bundle exec rails server -b 0.0.0.0 -p $PORT"
                    )
                elif "sinatra" in gemfile_content:
                    result["framework"] = "sinatra"
                    result["start_command"] = "ruby app.rb"
            except Exception:
                pass
            return result

        # Check for Dockerfile (any project)
        if (dir_path / "Dockerfile").exists():
            return {"framework": "docker", "port": 3000}

        return None

    async def _ensure_dockerfile(
        self,
        build_dir: str,
        code_analysis: Dict[str, Any],
        config: Dict[str, Any],
        env_vars: list = None,
    ) -> None:
        dockerfile_path = Path(build_dir) / "Dockerfile"
        if dockerfile_path.exists():
            print(f"✓ Dockerfile found at {dockerfile_path}")
            return

        raise Exception(
            f"Dockerfile missing at {dockerfile_path}; AI-first resolution must create it before this check"
        )

    @staticmethod
    def _scan_local_source_for_env_vars(
        source_dir: str,
        component_path: Optional[str] = None,
    ) -> List[str]:
        """
        Scan cloned source code for env var names the code actually references.

        This is a defense-in-depth scan that runs at build time on the actual
        cloned repo. It catches env vars that:
          - code_analyzer missed (GitHub API didn't return the file)
          - the user didn't add to their deployment config
          - were added after the initial analysis

        Returns a list of unique env var names found in source code.
        """
        import re as _re

        ENV_PATTERNS = [
            _re.compile(r"process\.env\.([A-Z_][A-Z0-9_]*)"),
            _re.compile(r'process\.env\["([A-Z_][A-Z0-9_]*)"\]'),
            _re.compile(r"process\.env\['([A-Z_][A-Z0-9_]*)'\]"),
            _re.compile(r"import\.meta\.env\.([A-Z_][A-Z0-9_]*)"),
            _re.compile(r'import\.meta\.env\["([A-Z_][A-Z0-9_]*)"\]'),
            _re.compile(r'os\.environ\.get\(["\']([A-Z_][A-Z0-9_]*)["\']\)'),
            _re.compile(r'os\.environ\["([A-Z_][A-Z0-9_]*)"\]'),
            _re.compile(r"os\.environ\['([A-Z_][A-Z0-9_]*)'\]"),
            _re.compile(r'os\.getenv\(["\']([A-Z_][A-Z0-9_]*)["\']\)'),
            _re.compile(r'env\(["\']([A-Z_][A-Z0-9_]*)["\']\)'),
            _re.compile(r'ENV\["([A-Z_][A-Z0-9_]*)"\]'),
            _re.compile(r"ENV\['([A-Z_][A-Z0-9_]*)'\]"),
            _re.compile(r'ENV\.fetch\(["\']([A-Z_][A-Z0-9_]*)["\']\)'),
            _re.compile(r'std::env::var\(["\']([A-Z_][A-Z0-9_]*)["\']\)'),
            _re.compile(r'env!\("([A-Z_][A-Z0-9_]*)"\)'),
            _re.compile(r'os\.Getenv\(["\']([A-Z_][A-Z0-9_]*)["\']\)'),
        ]

        # Skip these — they're system/runtime vars, not app config
        SKIP_VARS = {
            "NODE_ENV",
            "ENV",
            "DEBUG",
            "HOME",
            "PATH",
            "USER",
            "SHELL",
            "LANG",
            "TERM",
            "PWD",
            "TEMP",
            "TMP",
            "OS",
            "GOOS",
            "GOARCH",
            "CGO_ENABLED",
            "GOPATH",
            "GOROOT",
            "PORT",
        }

        SCAN_EXTENSIONS = {
            ".js",
            ".jsx",
            ".ts",
            ".tsx",
            ".mjs",
            ".cjs",
            ".py",
            ".php",
            ".rb",
            ".rs",
            ".go",
            ".svelte",
            ".vue",
        }

        found_vars = set()
        scan_root = Path(source_dir)
        if component_path and component_path != ".":
            scan_root = scan_root / component_path

        if not scan_root.exists():
            return []

        for source_file in scan_root.rglob("*"):
            if not source_file.is_file():
                continue
            if source_file.suffix not in SCAN_EXTENSIONS:
                continue
            # Skip node_modules, .git, vendor, etc.
            parts = source_file.parts
            if any(
                skip in parts
                for skip in (
                    "node_modules",
                    ".git",
                    "vendor",
                    "__pycache__",
                    ".next",
                    "dist",
                    "build",
                )
            ):
                continue

            try:
                content = source_file.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue

            for pattern in ENV_PATTERNS:
                for match in pattern.finditer(content):
                    var_name = match.group(1)
                    if len(var_name) >= 2 and var_name not in SKIP_VARS:
                        found_vars.add(var_name)

        return sorted(found_vars)

    def _validate_and_fix_dockerfile(
        self, build_dir: str, code_analysis: Dict[str, Any]
    ) -> None:
        """
        Validate and auto-fix common AI-generated Dockerfile mistakes.

        This runs AFTER _ensure_dockerfile (which handles generation/AI modifications)
        and catches issues that the AI commonly gets wrong:
        1. Docker Hub images without public.ecr.aws prefix
        2. Pinned-to-old Rust/Go/Node versions
        3. Wrong binary names in COPY --from=builder
        4. COPY with shell redirects (2>/dev/null || true) — invalid in Docker
        5. SPA/frontend: multiple COPY lines for different output dirs
        6. SPA/frontend: COPY referencing wrong output directory
        7. Java: COPY with glob patterns that fail if dir doesn't exist
        """
        import re

        dockerfile_path = Path(build_dir) / "Dockerfile"
        if not dockerfile_path.exists():
            return

        content = dockerfile_path.read_text(encoding="utf-8")
        original_content = content
        fixes_applied = []
        output_dir = code_analysis.get("outputDirectory", "")
        framework = (code_analysis.get("framework") or "").lower()

        # ── Fix 1: Docker Hub images without ECR public prefix ─────────
        # Matches "FROM python:3.12" but NOT "FROM public.ecr.aws/..."
        from_pattern = re.compile(
            r"^(FROM\s+)(?!public\.ecr\.aws/)(?!scratch)(?!mcr\.microsoft\.com/)([a-zA-Z][a-zA-Z0-9_.-]*(?:/[a-zA-Z0-9_.-]+)?(?::[a-zA-Z0-9_.-]+)?)",
            re.MULTILINE,
        )

        def fix_from(match):
            prefix = match.group(1)
            image = match.group(2)
            # Skip images that are build stage aliases (e.g., "FROM builder")
            if image.lower() in ("builder", "base", "deps", "build"):
                return match.group(0)
            return f"{prefix}public.ecr.aws/docker/library/{image}"

        new_content = from_pattern.sub(fix_from, content)
        if new_content != content:
            fixes_applied.append(
                "Added public.ecr.aws/docker/library/ prefix to Docker Hub images"
            )
            content = new_content

        # ── Fix 2: Old pinned Rust versions ────────────────────────────
        # Replace rust:1.XX-anything (where XX < 80) with rust:latest
        old_rust_pattern = re.compile(
            r"(public\.ecr\.aws/docker/library/)?rust:1\.(?:6\d|7[0-9])(-[a-zA-Z0-9]+)?(\s)",
            re.MULTILINE,
        )
        if old_rust_pattern.search(content):
            content = old_rust_pattern.sub(
                lambda m: f"public.ecr.aws/docker/library/rust:latest{m.group(3)}",
                content,
            )
            fixes_applied.append("Upgraded old Rust base image to rust:latest")

        # ── Fix 2.25: Exec-form CMD with $PORT never expands env vars ──
        cmd_json_pattern = re.compile(r"^(CMD\s+)(\[[^\n]+\])\s*$", re.MULTILINE)

        def _shellify_cmd_arg(arg: Any) -> str:
            value = str(arg)
            if re.fullmatch(r"[A-Za-z0-9_./:=@+\-$]+", value):
                return value
            escaped = value.replace("\\", "\\\\").replace('"', '\\"')
            return f'"{escaped}"'

        def _rewrite_exec_cmd(match):
            try:
                parsed = json.loads(match.group(2))
            except Exception:
                return match.group(0)
            if not isinstance(parsed, list) or not parsed:
                return match.group(0)
            if not any("$PORT" in str(part) for part in parsed):
                return match.group(0)
            shell_cmd = " ".join(_shellify_cmd_arg(part) for part in parsed)
            fixes_applied.append(
                "Rewrote exec-form CMD with $PORT to shell form so env vars expand"
            )
            return f"{match.group(1)}{shell_cmd}"

        new_content = cmd_json_pattern.sub(_rewrite_exec_cmd, content)
        if new_content != content:
            content = new_content

        # ── Fix 2.5: Wrong uvicorn module path in Python/FastAPI Dockerfiles ──
        if (
            any(
                py_fw in framework
                for py_fw in (
                    "python",
                    "fastapi",
                    "flask",
                    "django",
                    "sanic",
                    "tornado",
                )
            )
            or "uvicorn" in content.lower()
        ):
            inferred_target = self._infer_python_asgi_target(build_dir)
            if inferred_target and "uvicorn" in content.lower():
                uvicorn_pattern = re.compile(
                    r"(CMD\s+uvicorn(?:\s+--\S+(?:\s+[^\s]+)?)?\s+)([A-Za-z0-9_./]+:[A-Za-z0-9_]+)",
                    re.IGNORECASE,
                )
                new_content = uvicorn_pattern.sub(
                    lambda m: f"{m.group(1)}{inferred_target}", content, count=1
                )
                if new_content != content:
                    fixes_applied.append(
                        f"Aligned uvicorn target to detected ASGI entry point ({inferred_target})"
                    )
                    content = new_content

        # ── Fix 2.6: JSON Array CMD with $PORT ────────────────────────
        # Converts CMD ["uvicorn", "main:app", "--port", "$PORT"] to CMD uvicorn main:app --port $PORT
        cmd_json_pattern = re.compile(r"CMD\s+\[(.*?)\]", re.MULTILINE)

        def fix_cmd_json(match):
            inner = match.group(1)
            if "$PORT" in inner:
                parts = [p.strip().strip("\"'") for p in inner.split(",")]
                return "CMD " + " ".join(parts)
            return match.group(0)

        new_content = cmd_json_pattern.sub(fix_cmd_json, content)
        if new_content != content:
            fixes_applied.append(
                "Converted JSON-array CMD to shell-form to allow $PORT expansion"
            )
            content = new_content

        # ── Fix 3: Wrong binary name in Rust COPY --from=builder ───────
        # Look for patterns like: COPY --from=builder /app/target/release/* ./
        # or: COPY --from=builder /app/target/release/WRONG_NAME ./
        cargo_toml_path = Path(build_dir) / "Cargo.toml"
        if cargo_toml_path.exists() and "rust" in content.lower():
            try:
                cargo_content = cargo_toml_path.read_text(encoding="utf-8")

                # Determine correct binary name
                binary_name = None
                bin_match = re.search(
                    r'\[\[bin\]\][^\[]*name\s*=\s*"([^"]+)"', cargo_content, re.DOTALL
                )
                if bin_match:
                    binary_name = bin_match.group(1)
                else:
                    pkg_match = re.search(
                        r'\[package\][^\[]*name\s*=\s*"([^"]+)"',
                        cargo_content,
                        re.DOTALL,
                    )
                    if pkg_match:
                        binary_name = pkg_match.group(1)

                if binary_name:
                    # Fix wildcard copy: COPY --from=builder /app/target/release/* ./server
                    wildcard_copy = re.compile(
                        r"COPY\s+--from=builder\s+/app/target/release/\*\s+\./\S*"
                    )
                    if wildcard_copy.search(content):
                        content = wildcard_copy.sub(
                            f"COPY --from=builder /app/target/release/{binary_name} ./app",
                            content,
                        )
                        fixes_applied.append(
                            f"Fixed wildcard COPY to use correct binary: {binary_name}"
                        )

                    # Fix wrong binary name (if AI guessed wrong)
                    wrong_name = re.compile(
                        r"COPY\s+--from=builder\s+/app/target/release/(?!"
                        + re.escape(binary_name)
                        + r")([a-zA-Z0-9_-]+)\s"
                    )
                    if wrong_name.search(content):
                        content = wrong_name.sub(
                            f"COPY --from=builder /app/target/release/{binary_name} ",
                            content,
                        )
                        fixes_applied.append(
                            f"Fixed incorrect binary name to: {binary_name}"
                        )

            except Exception as e:
                print(f"  ⚠ Cargo.toml parsing for validation failed: {e}")

        # ── Fix 4: COPY with shell redirects (invalid in Docker) ────────
        # Docker COPY does not support 2>/dev/null || true
        # Remove the shell redirect part, leaving just the COPY instruction
        copy_shell_redirect = re.compile(
            r"COPY\s+.*\s+2>/dev/null\s*\|\|\s*true", re.MULTILINE
        )
        if copy_shell_redirect.search(content):
            content = copy_shell_redirect.sub(
                lambda m: m.group(0).split(" 2>/dev/null")[0].rstrip(), content
            )
            fixes_applied.append("Removed invalid shell redirect from COPY instruction")

        # ── Fix 5: SPA/Frontend — multiple COPY --from=builder for different output dirs ──
        # AI often generates both COPY --from=builder /app/dist and /app/build
        # The second one fails if that dir doesn't exist.
        # Replace with staging pattern: RUN cp in builder, COPY staged dir in production.
        if "nginx" in content.lower() or any(
            fw in framework
            for fw in [
                "react",
                "vue",
                "angular",
                "svelte",
                "vite",
                "astro",
                "gatsby",
                "nuxt",
                "remix",
            ]
        ):
            # Find all COPY --from=builder lines targeting /usr/share/nginx/html or similar
            copy_builder_lines = re.findall(
                r"(COPY\s+--from=builder\s+/app/(dist|build|out|\.next|public)[^\n]*)",
                content,
            )
            if len(copy_builder_lines) > 1:
                # Multiple output dir COPYs — replace with staging pattern
                # Find the last FROM before the COPY lines (the production stage)
                lines = content.split("\n")
                new_lines = []
                in_builder_stage = False
                builder_has_staging = False
                skip_copy_lines = set()

                # Identify which COPY lines to remove
                for i, line in enumerate(lines):
                    for match_dir, _ in copy_builder_lines:
                        if match_dir.strip() in line:
                            skip_copy_lines.add(i)

                for i, line in enumerate(lines):
                    stripped = line.strip()

                    # Track which stage we're in
                    if stripped.startswith("FROM ") and "AS builder" in stripped:
                        in_builder_stage = True
                    elif stripped.startswith("FROM ") and "AS builder" not in stripped:
                        in_builder_stage = False

                    # Add staging RUN in builder stage (after the build command)
                    if in_builder_stage and not builder_has_staging:
                        # Look for the build command line (npm run build, etc.)
                        if stripped.startswith("RUN ") and any(
                            cmd in stripped
                            for cmd in [
                                "npm run build",
                                "yarn build",
                                "pnpm build",
                                "npx vite build",
                                "ng build",
                                "nuxt build",
                                "gatsby build",
                                "astro build",
                                "remix build",
                            ]
                        ):
                            new_lines.append(line)
                            # Add staging command right after build
                            new_lines.append(
                                "RUN mkdir -p /app/output && (cp -r /app/dist/* /app/output/ 2>/dev/null || cp -r /app/build/* /app/output/ 2>/dev/null || cp -r /app/out/* /app/output/ 2>/dev/null || cp -r /app/public/* /app/output/ 2>/dev/null || true)"
                            )
                            builder_has_staging = True
                            continue

                    # Skip the problematic COPY lines
                    if i in skip_copy_lines:
                        # Replace first one with the staging COPY
                        if not any(
                            "COPY --from=builder /app/output" in l for l in new_lines
                        ):
                            new_lines.append(
                                "COPY --from=builder /app/output /usr/share/nginx/html"
                            )
                        continue

                    new_lines.append(line)

                if builder_has_staging:
                    content = "\n".join(new_lines)
                    fixes_applied.append(
                        "Replaced multiple COPY --from=builder output dirs with staging pattern"
                    )
                else:
                    # Couldn't find build command to insert staging after —
                    # don't remove the COPY lines, just keep the first one
                    first_copy_kept = False
                    final_lines = []
                    for i, line in enumerate(lines):
                        if i in skip_copy_lines:
                            if not first_copy_kept:
                                # Keep the first COPY line (most likely the correct one)
                                final_lines.append(line)
                                first_copy_kept = True
                            # Skip subsequent COPY lines for different output dirs
                        else:
                            final_lines.append(line)
                    content = "\n".join(final_lines)
                    fixes_applied.append(
                        "Removed duplicate COPY --from=builder output dirs (kept first)"
                    )

        # ── Fix 6: SPA/Frontend — single COPY referencing wrong output dir ──
        # If we know the output_directory from AI, verify the COPY path matches
        if output_dir and "nginx" in content.lower():
            # Known output dirs for frontend frameworks
            known_output_dirs = {"dist", "build", "out", "public", ".next"}
            copy_from_builder = re.findall(
                r"COPY\s+--from=builder\s+/app/(\w+[\w/]*)\s+/usr/share/nginx/html",
                content,
            )
            for copy_dir in copy_from_builder:
                if (
                    copy_dir in known_output_dirs
                    and copy_dir != output_dir
                    and output_dir in known_output_dirs
                ):
                    # The COPY references a different output dir than what the AI determined
                    content = content.replace(
                        f"COPY --from=builder /app/{copy_dir} /usr/share/nginx/html",
                        f"COPY --from=builder /app/{output_dir} /usr/share/nginx/html",
                    )
                    fixes_applied.append(
                        f"Fixed COPY output dir: /app/{copy_dir} → /app/{output_dir}"
                    )

        # ── Fix 7: Java — COPY with glob patterns that fail if dir doesn't exist ──
        # AI often writes: COPY --from=builder /app/target/*.jar app.jar
        # If using Maven, /app/build/libs doesn't exist → build fails
        # Replace with staging pattern in builder stage

        # ── Fix 8: Guard chmod/chown on dirs that may not exist ────────
        # AI often generates chmod/chown referencing framework dirs
        # (e.g. bootstrap/cache, storage) that are .gitignore'd and
        # won't exist in the cloned repo. Make these fault-tolerant.
        run_chmod_pattern = re.compile(r"^(RUN\s+.*)$", re.MULTILINE)

        def _guard_chmod_lines(match):
            line = match.group(1)
            if "chmod" not in line and "chown" not in line:
                return line
            # Already guarded
            if "|| true" in line or "2>/dev/null" in line:
                return line
            # Only guard lines that reference known framework dirs that might not exist
            fragile_dirs = (
                "bootstrap/cache",
                "storage/framework",
                "storage/logs",
                "storage/app",
                "var/cache",
                "var/log",
                "var/sessions",
                "tmp/cache",
            )
            if any(d in line for d in fragile_dirs):
                fixed = line.rstrip() + " 2>/dev/null || true"
                fixes_applied.append(
                    "Added error guard to chmod/chown on dirs that may not exist in repo"
                )
                return fixed
            return line

        new_content = run_chmod_pattern.sub(_guard_chmod_lines, content)
        if new_content != content:
            content = new_content

        if any(fw in framework for fw in ["java", "spring", "maven", "gradle"]) or (
            "temurin" in content.lower() or "eclipse-temurin" in content.lower()
        ):
            java_copy_pattern = re.compile(
                r"COPY\s+--from=builder\s+/app/target/\*\.jar\s+app\.jar"
            )
            java_copy_gradle = re.compile(
                r"COPY\s+--from=builder\s+/app/build/libs/\*\.jar\s+app\.jar"
            )
            if java_copy_pattern.search(content) or java_copy_gradle.search(content):
                # Replace with staging pattern
                lines = content.split("\n")
                new_lines = []
                in_builder_stage = False
                builder_has_staging = False
                skip_java_copy = False

                for line in lines:
                    stripped = line.strip()

                    if stripped.startswith("FROM ") and "AS builder" in stripped:
                        in_builder_stage = True
                    elif stripped.startswith("FROM ") and "AS builder" not in stripped:
                        in_builder_stage = False

                    # Add staging RUN in builder stage after the build commands
                    if in_builder_stage and not builder_has_staging:
                        # Look for Maven/Gradle build command
                        if stripped.startswith("RUN ") and any(
                            cmd in stripped
                            for cmd in [
                                "mvnw package",
                                "mvn package",
                                "gradlew bootJar",
                                "gradle bootJar",
                            ]
                        ):
                            new_lines.append(line)
                            new_lines.append(
                                "RUN mkdir -p /app/jar-output && (cp /app/target/*.jar /app/jar-output/ 2>/dev/null || cp /app/build/libs/*.jar /app/jar-output/ 2>/dev/null || true) && ls /app/jar-output/*.jar 2>/dev/null | head -1 | xargs -I{} mv {} /app/jar-output/app.jar"
                            )
                            builder_has_staging = True
                            continue

                    # Skip the problematic COPY lines
                    if java_copy_pattern.search(line) or java_copy_gradle.search(line):
                        if not skip_java_copy:
                            new_lines.append(
                                "COPY --from=builder /app/jar-output/app.jar ./app.jar"
                            )
                            skip_java_copy = True
                        continue

                    new_lines.append(line)

                if builder_has_staging:
                    content = "\n".join(new_lines)
                    fixes_applied.append(
                        "Replaced Java COPY glob pattern with staging pattern"
                    )
                else:
                    # Couldn't insert staging RUN — keep the original COPY lines as-is
                    # (the glob COPY might still work if the correct dir exists)
                    pass

        # ── Fix 8: Old pinned Go versions ──────────────────────────────
        old_go_pattern = re.compile(
            r"(public\.ecr\.aws/docker/library/)?golang:1\.(?:1[0-9]|20)(-[a-zA-Z0-9]+)?(\s)",
            re.MULTILINE,
        )
        if old_go_pattern.search(content):
            content = old_go_pattern.sub(
                lambda m: (
                    f"public.ecr.aws/docker/library/golang:1.23{m.group(2) or ''}{m.group(3)}"
                ),
                content,
            )
            fixes_applied.append("Upgraded old Go base image to golang:1.23")

        # ── Apply fixes ────────────────────────────────────────────────
        if content != original_content:
            dockerfile_path.write_text(content, encoding="utf-8")
            for fix in fixes_applied:
                print(f"  🔧 Dockerfile fix: {fix}")
            print(f"  ✓ Applied {len(fixes_applied)} Dockerfile fix(es)")
        else:
            print(f"  ✓ Dockerfile validation passed — no fixes needed")

    def _generate_dockerfile(
        self,
        framework: str,
        port: int = 3000,
        build_cmd: str = "npm run build",
        start_cmd: str = "npm start",
        env_vars: list = None,
        build_dir: str = None,
        code_analysis: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """
        Template-based Dockerfile generation is DISABLED.
        The AI-first flow (_ai_generate_dockerfile_node) must produce the Dockerfile.
        """
        print(
            f"  ⚠ Template-based Dockerfile generation is disabled. Relying on AI-first flow."
        )
        return None

    @staticmethod
    def _build_arg_command(env_vars: list) -> tuple:
        """
        Compute the `--build-arg KEY="value"` flag string for docker build.

        Filters out:
          - empty values
          - keys that match common secret patterns (never bake secrets into images)
          - localhost URLs (won't work in production)

        Returns:
            (build_arg_names, build_args_string) where
              - build_arg_names is a sorted list of KEYs that were actually inlined
                so callers can persist it for later classification
              - build_args_string is the shell-quoted `--build-arg ...` chunk
        """
        _LOCALHOST_PATTERNS = ["localhost", "127.0.0.1", "0.0.0.0"]
        _SECRET_KEY_PATTERNS = [
            "MONGODB_URI",
            "DATABASE_URL",
            "DB_PASSWORD",
            "SECRET",
            "PRIVATE_KEY",
            "API_KEY",
            "ACCESS_TOKEN",
            "AUTH_TOKEN",
        ]
        build_arg_names: List[str] = []
        build_args = ""
        for env_var in env_vars or []:
            key = env_var.get("key", "") if isinstance(env_var, dict) else ""
            value = env_var.get("value", "") if isinstance(env_var, dict) else ""
            if not key:
                continue
            if not value:
                continue
            if any(secret_key in key.upper() for secret_key in _SECRET_KEY_PATTERNS):
                continue
            if any(pattern in str(value) for pattern in _LOCALHOST_PATTERNS):
                continue
            safe_value = str(value).replace('"', '\\"')
            build_args += f' --build-arg {key}="{safe_value}"'
            build_arg_names.append(key)
        return sorted(set(build_arg_names)), build_args

    @staticmethod
    def _filter_buildable_env_vars(env_vars: list) -> List[str]:
        """
        Return the list of env-var NAMES that are safe to bake into a
        Docker image via `--build-arg`. Mirrors the filter in
        `_build_arg_command` so the Dockerfile post-process stays in
        sync with the actual build-arg flags that get generated.
        """
        _LOCALHOST_PATTERNS = ["localhost", "127.0.0.1", "0.0.0.0"]
        _SECRET_KEY_PATTERNS = [
            "MONGODB_URI",
            "DATABASE_URL",
            "DB_PASSWORD",
            "SECRET",
            "PRIVATE_KEY",
            "API_KEY",
            "ACCESS_TOKEN",
            "AUTH_TOKEN",
        ]
        names: List[str] = []
        for env_var in env_vars or []:
            if not isinstance(env_var, dict):
                continue
            key = env_var.get("key", "") or ""
            value = env_var.get("value", "") or ""
            if not key or not value:
                continue
            if any(s in key.upper() for s in _SECRET_KEY_PATTERNS):
                continue
            if any(p in str(value) for p in _LOCALHOST_PATTERNS):
                continue
            names.append(key)
        return sorted(set(names))

    @staticmethod
    def _inject_env_args_into_dockerfile(
        dockerfile_text: str,
        env_var_names: List[str],
    ) -> str:
        """
        Deterministically insert `ARG X` and `ENV X=$X` declarations into
        a Dockerfile for the given env var names. Works for any
        language/framework that uses Docker, and is idempotent.

        Behavior:
          - Detects multi-stage Dockerfiles via `FROM ... AS <name>`.
          - Inserts the block at the top of the BUILDER stage (so
            `npm run build` / `go build` / `cargo build` /
            `php artisan config:cache` / etc. can read process.env).
          - Inserts the block at the top of the RUNTIME stage (so the
            running process sees the values at request time).
          - For single-stage Dockerfiles, inserts once at the top.
          - Skips names already declared in the target stage only, so a
            runtime-stage declaration does not accidentally prevent the
            builder stage from receiving build-time vars.
          - Returns the original text unchanged if no `FROM` is found.

        Args:
            dockerfile_text: The full Dockerfile source.
            env_var_names:   Names of env vars to inject (already filtered
                             through `_filter_buildable_env_vars`).

        Returns:
            The modified Dockerfile text, or the original text if no
            injection was needed.
        """
        if not dockerfile_text or not env_var_names:
            return dockerfile_text

        lines = dockerfile_text.splitlines(keepends=True)
        if not lines:
            return dockerfile_text

        # Find the indices of every `FROM ... AS <name>` line (and
        # anonymous `FROM ...` lines) and what stage they start.
        from_pattern = re.compile(
            r"^\s*FROM\s+\S+.*?(?:AS\s+(\S+))?",
            re.IGNORECASE,
        )
        from_indices: List[int] = []
        for idx, line in enumerate(lines):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if from_pattern.match(stripped):
                from_indices.append(idx)

        if not from_indices:
            return dockerfile_text

        # Pick the target stages to inject into. For multi-stage, the
        # builder is the penultimate FROM and the runtime is the last.
        # For single-stage, the only FROM is both.
        if len(from_indices) == 1:
            target_indices = from_indices
        else:
            target_indices = [from_indices[-2], from_indices[-1]]
            if target_indices[0] == target_indices[1]:
                target_indices = [from_indices[-1]]

        def _declared_names_in_stage(stage_start: int) -> set:
            stage_end = len(lines)
            for next_from in from_indices:
                if next_from > stage_start:
                    stage_end = next_from
                    break
            declared = set()
            for line in lines[stage_start + 1 : stage_end]:
                stripped = line.strip()
                if not stripped:
                    continue
                m_arg = re.match(r"^ARG\s+([A-Za-z_][A-Za-z0-9_]*)", stripped)
                if m_arg:
                    declared.add(m_arg.group(1))
                    continue
                m_env = re.match(r"^ENV\s+([A-Za-z_][A-Za-z0-9_]*)\s*=", stripped)
                if m_env:
                    declared.add(m_env.group(1))
            return declared

        injections: List[tuple[int, List[str]]] = []
        for from_idx in target_indices:
            declared = _declared_names_in_stage(from_idx)
            missing = [name for name in env_var_names if name and name not in declared]
            if not missing:
                continue
            block_lines = [
                "# ── Opsynth: env-var build args (auto-generated, do not edit) ──\n",
            ]
            for name in missing:
                block_lines.append(f"ARG {name}\n")
            for name in missing:
                block_lines.append(f"ENV {name}=${name}\n")
            block_lines.append("# ── End Opsynth block ──\n")
            injections.append((from_idx + 1, block_lines))

        if not injections:
            return dockerfile_text

        # Walk insertions in REVERSE so inserting at index N doesn't shift
        # the indices of earlier target stages.
        injected_names = set()
        for insert_at, block_lines in sorted(
            injections, key=lambda item: item[0], reverse=True
        ):
            lines[insert_at:insert_at] = block_lines
            for line in block_lines:
                m_arg = re.match(r"^ARG\s+([A-Za-z_][A-Za-z0-9_]*)", line.strip())
                if m_arg:
                    injected_names.add(m_arg.group(1))

        print(
            f"  🔧 Dockerfile post-process: injected ARG/ENV for "
            f"{len(injected_names)} env vars in {len(injections)} stage(s): "
            f"{', '.join(sorted(injected_names))}"
        )
        return "".join(lines)

    def _generate_docker_buildspec(
        self,
        repo_uri: str,
        region: str,
        account_id: str,
        component_path: str = "",
        container_port: int = 3000,
        env_vars: list = None,
        app_id: Optional[str] = None,
        immutable_only: bool = False,
        framework: str = "",
        build_command: str = "",
    ) -> str:
        """
        Generate a buildspec.yml for Docker image builds.

        This buildspec:
        1. Logs into ECR
        2. Builds the Docker image (with env vars as build args)
        3. Tags it with latest + commit hash
        4. Pushes to ECR

        All commands are single-quoted in YAML to prevent parser issues
        with colons in ECR URIs.
        """
        # If building from a component subdirectory, set the build context
        if component_path:
            docker_context = f"$CODEBUILD_SRC_DIR/{component_path}"
            dockerfile_path = f"$CODEBUILD_SRC_DIR/{component_path}/Dockerfile"
        else:
            docker_context = "$CODEBUILD_SRC_DIR"
            dockerfile_path = "$CODEBUILD_SRC_DIR/Dockerfile"

        def _yaml_cmd(cmd: str) -> str:
            """Wrap a command in YAML single quotes, escaping internal single quotes."""
            escaped = cmd.replace("'", "''")
            return f"      - '{escaped}'"

        pre_build_cmds = [
            _yaml_cmd("echo Logging in to Amazon ECR"),
            _yaml_cmd(
                f"aws ecr get-login-password --region {region} | docker login --username AWS --password-stdin {account_id}.dkr.ecr.{region}.amazonaws.com"
            ),
            _yaml_cmd(
                "COMMIT_HASH=${COMMIT_HASH:-$(echo $CODEBUILD_RESOLVED_SOURCE_VERSION | cut -c 1-7)}"
            ),
            _yaml_cmd(
                'if [ -z "${IMAGE_TAG:-}" ] || [ "$IMAGE_TAG" = "latest" ]; then IMAGE_TAG=${COMMIT_HASH:-latest}; fi'
            ),
            _yaml_cmd(f"echo Pulling latest image for layer cache"),
            _yaml_cmd(f"docker pull {repo_uri}:latest || true"),
        ]

        # Build docker build command with --build-arg for each env var
        # Filter out localhost URLs and secrets that should not be baked into the image
        _LOCALHOST_PATTERNS = ["localhost", "127.0.0.1", "0.0.0.0"]
        _SECRET_KEY_PATTERNS = [
            "MONGODB_URI",
            "DATABASE_URL",
            "DB_PASSWORD",
            "SECRET",
            "PRIVATE_KEY",
            "API_KEY",
            "ACCESS_TOKEN",
            "AUTH_TOKEN",
        ]
        build_arg_names, build_args = self._build_arg_command(env_vars or [])
        # Persist the build-arg set so the env-var redeploy flow can later
        # tell which vars are build-time-inlined vs runtime-only. We update
        # both the most recent "building"/"succeeded" deployment record for
        # this app and the application record itself, so we always have a
        # reliable signal regardless of which record is being read.
        try:
            from core.database.firebase import initialize_store

            _db = initialize_store()
            classification_meta = {
                "build_arg_set": build_arg_names,
                "recorded_at": firestore.SERVER_TIMESTAMP,
                "build_arg_count": len(build_arg_names),
            }
            # Application-level: latest-known build-arg set
            _db.collection("applications").document(app_id).update(
                {
                    "build_arg_var_names": build_arg_names,
                    "env_var_classification_meta": classification_meta,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            # Deployment-level: track on the most recent non-failed deployment
            try:
                _q = (
                    _db.collection("deployments").where("app_id", "==", app_id).stream()
                )
                _candidates = []
                for _d in _q:
                    _data = _d.to_dict() or {}
                    if _data.get("status") not in ("failed", "error", "cancelled"):
                        _candidates.append((_d.id, _data))
                _candidates.sort(
                    key=lambda x: x[1].get("created_at") or 0,
                    reverse=True,
                )
                if _candidates:
                    _dep_id = _candidates[0][0]
                    _db.collection("deployments").document(_dep_id).update(
                        {
                            "build_arg_var_names": build_arg_names,
                            "env_var_classification_meta": classification_meta,
                            "updated_at": firestore.SERVER_TIMESTAMP,
                        }
                    )
            except Exception:
                pass
        except Exception as _e:
            print(
                f"  ⚠ Could not record build_arg_var_names on app/deployment record: {_e}"
            )

        if immutable_only:
            build_cmds = [
                _yaml_cmd("echo Building Docker image with immutable deployment tag"),
                _yaml_cmd(
                    f"docker build --cache-from {repo_uri}:latest{build_args} -t {repo_uri}:$IMAGE_TAG -f {dockerfile_path} {docker_context}"
                ),
            ]
            post_build_cmds = [
                _yaml_cmd("echo Pushing immutable Docker image to ECR"),
                _yaml_cmd(
                    f'pushed=0; for i in 1 2 3; do if docker push {repo_uri}:$IMAGE_TAG; then pushed=1; break; else sleep 10; fi; done; [ "$pushed" -eq 1 ]'
                ),
                _yaml_cmd("echo Docker image pushed successfully"),
            ]
        else:
            build_cmds = [
                _yaml_cmd("echo Building Docker image"),
                _yaml_cmd(
                    f"docker build --cache-from {repo_uri}:latest{build_args} -t {repo_uri}:latest -f {dockerfile_path} {docker_context}"
                ),
                _yaml_cmd(f"docker tag {repo_uri}:latest {repo_uri}:$IMAGE_TAG"),
            ]

            post_build_cmds = [
                _yaml_cmd("echo Pushing Docker image to ECR"),
                # Retry docker push up to 3 times with a small sleep between attempts.
                # ECR can return 'name unknown' briefly after repo creation due to
                # eventual consistency, especially in cross-account setups.
                _yaml_cmd(
                    f'pushed=0; for i in 1 2 3; do if docker push {repo_uri}:latest; then pushed=1; break; else sleep 10; fi; done; [ "$pushed" -eq 1 ]'
                ),
                _yaml_cmd(
                    f'pushed=0; for i in 1 2 3; do if docker push {repo_uri}:$IMAGE_TAG; then pushed=1; break; else sleep 10; fi; done; [ "$pushed" -eq 1 ]'
                ),
                _yaml_cmd("echo Docker image pushed successfully"),
            ]

        # NOTE: No host-level install phase. The AI-generated Dockerfile is
        # self-contained (multi-stage with its own npm ci + npm run build).
        # Docker layer caching via --cache-from handles repeat builds efficiently.
        install_block = ""

        pre_build_block = "\n".join(pre_build_cmds)
        build_block = "\n".join(build_cmds)
        post_build_block = "\n".join(post_build_cmds)

        return (
            "version: 0.2\n"
            "\n"
            "phases:\n"
            f"{install_block}"
            "  pre_build:\n"
            "    commands:\n"
            f"{pre_build_block}\n"
            "  build:\n"
            "    commands:\n"
            f"{build_block}\n"
            "  post_build:\n"
            "    commands:\n"
            f"{post_build_block}\n"
        )

    async def _ensure_ecr_permissions(
        self,
        session: boto3.Session,
        role_arn: str,
    ) -> None:
        """
        Ensure the CodeBuild role has permissions to push to ECR.
        Adds ECR permissions to the existing CodeBuild role if missing.
        """
        iam = session.client("iam")
        role_name = role_arn.split("/")[-1]

        # Check if ECR policy already exists
        try:
            iam.get_role_policy(
                RoleName=role_name, PolicyName="opsynth-codebuild-ecr-permissions"
            )
            print(f"✓ ECR permissions already exist on CodeBuild role")
            return
        except iam.exceptions.NoSuchEntityException:
            pass

        print(f"→ Adding ECR permissions to CodeBuild role...")

        ecr_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "ECRAuth",
                    "Effect": "Allow",
                    "Action": [
                        "ecr:GetAuthorizationToken",
                    ],
                    "Resource": "*",
                },
                {
                    "Sid": "ECRPushPull",
                    "Effect": "Allow",
                    "Action": [
                        "ecr:BatchCheckLayerAvailability",
                        "ecr:GetDownloadUrlForLayer",
                        "ecr:BatchGetImage",
                        "ecr:PutImage",
                        "ecr:InitiateLayerUpload",
                        "ecr:UploadLayerPart",
                        "ecr:CompleteLayerUpload",
                        "ecr:DescribeRepositories",
                    ],
                    "Resource": "arn:aws:ecr:*:*:repository/opsynth-*",
                },
            ],
        }

        iam.put_role_policy(
            RoleName=role_name,
            PolicyName="opsynth-codebuild-ecr-permissions",
            PolicyDocument=json.dumps(ecr_policy),
        )

        # Wait for IAM propagation
        await asyncio.sleep(5)
        print(f"✓ ECR permissions added to CodeBuild role")

    async def _monitor_codebuild(
        self,
        cb_client,
        build_id: str,
        logs_client,
        status_callback: Optional[Callable] = None,
        poll_interval: int = 10,
        max_wait: int = 1200,  # 20 minutes
        project_name: Optional[str] = None,
        app_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Monitor a CodeBuild build until completion, streaming logs."""
        elapsed = 0
        next_token = None
        last_phase = None

        while elapsed < max_wait:
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval

            try:
                response = cb_client.batch_get_builds(ids=[build_id])
                builds = response.get("builds", [])

                if not builds:
                    continue

                build = builds[0]
                build_status = build.get("buildStatus")
                current_phase = build.get("currentPhase", "UNKNOWN")

                # Report phase changes
                if current_phase != last_phase:
                    last_phase = current_phase
                    phase_msg = f"Build phase: {current_phase}"
                    print(f"  → {phase_msg}")
                    if status_callback:
                        await status_callback("build_agent", "building", phase_msg)

                # Stream logs — forward to frontend via status_callback + Firestore
                try:
                    logs_info = build.get("logs", {})
                    log_group = logs_info.get("groupName")
                    log_stream = logs_info.get("streamName")

                    if log_group and log_stream:
                        kwargs = {
                            "logGroupName": log_group,
                            "logStreamName": log_stream,
                            "startFromHead": True,
                        }
                        if next_token:
                            kwargs["nextToken"] = next_token

                        try:
                            log_response = logs_client.get_log_events(**kwargs)
                            events = log_response.get("events", [])
                            new_token = log_response.get("nextForwardToken")

                            if events:
                                # Send ALL new log lines (not just last 5) to frontend
                                batch_lines = []
                                for event in events:
                                    msg = event.get("message", "").strip()
                                    if msg:
                                        print(f"  [BUILD] {msg}")
                                        batch_lines.append(msg)
                                        # Persist to local disk
                                        if project_name and app_id:
                                            try:
                                                write_codebuild_log(
                                                    project_name,
                                                    app_id,
                                                    build_id,
                                                    msg,
                                                )
                                            except Exception:
                                                pass

                                # Forward build output to frontend in batches
                                if batch_lines and status_callback:
                                    # Send individual important lines
                                    for line in batch_lines[-20:]:
                                        lower = line.lower()
                                        if (
                                            "docker build" in lower
                                            or "docker push" in lower
                                        ):
                                            prefix = "[DOCKER]"
                                        elif any(
                                            x in lower
                                            for x in ("npm ", "yarn ", "pnpm ")
                                        ):
                                            prefix = "[NPM]"
                                        elif "running command" in lower:
                                            prefix = "[RUN]"
                                        else:
                                            prefix = "[BUILD]"
                                        await status_callback(
                                            "build_agent",
                                            "building",
                                            f"{prefix} {line}",
                                        )

                            if new_token:
                                next_token = new_token
                        except Exception:
                            pass  # Log streaming is best-effort
                except Exception:
                    pass

                # Check if build is done
                if build_status in (
                    "SUCCEEDED",
                    "FAILED",
                    "FAULT",
                    "TIMED_OUT",
                    "STOPPED",
                ):
                    print(f"✓ Build completed with status: {build_status}")

                    error_msg = None
                    if build_status != "SUCCEEDED":
                        phases = build.get("phases", [])
                        for phase in phases:
                            if phase.get("phaseStatus") == "FAILED":
                                contexts = phase.get("contexts", [])
                                if contexts:
                                    error_msg = contexts[0].get("message", "")
                                break

                        # Dump full build logs on failure for debugging
                        try:
                            logs_info = build.get("logs", {})
                            lg = logs_info.get("groupName")
                            ls = logs_info.get("streamName")
                            if lg and ls:
                                log_resp = logs_client.get_log_events(
                                    logGroupName=lg,
                                    logStreamName=ls,
                                    startFromHead=False,
                                    limit=100,
                                )
                                print("\n" + "=" * 60)
                                print("  DOCKER BUILD LOG (last 100 lines)")
                                print("=" * 60)
                                for evt in log_resp.get("events", []):
                                    print(f"  {evt.get('message', '').rstrip()}")
                                print("=" * 60 + "\n")
                        except Exception as log_err:
                            print(f"  ⚠ Could not fetch build logs: {log_err}")

                        if status_callback:
                            await status_callback(
                                "build_agent",
                                "failed",
                                f"Docker/CodeBuild failed: {error_msg or build_status}",
                            )

                    return {
                        "status": build_status,
                        "build_id": build_id,
                        "error": error_msg,
                    }

            except Exception as e:
                print(f"  ⚠ Build monitoring error: {e}")

        return {
            "status": "TIMED_OUT",
            "build_id": build_id,
            "error": "Build monitoring timed out",
        }
