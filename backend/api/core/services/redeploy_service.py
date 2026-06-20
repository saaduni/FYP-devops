"""
RedeployService — Optimized redeployment paths for already-deployed applications.

Unlike DeploymentService (which runs the full 7-agent pipeline) or even
WebhookBuildService (which always runs a build), this service provides
three fast redeploy paths depending on what changed:

1. Env-var-only redeploy  →  patch ECS task definition (~10–30 s)
2. Code-change redeploy    →  build-only pipeline, reuse infrastructure (~1–3 min)
3. Static site redeploy    →  rebuild + S3 upload + CloudFront invalidation (~30–90 s)

All paths preserve existing deployment records instead of creating duplicates.
"""

import asyncio
import logging
import re
import time
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from fastapi import HTTPException
from firebase_admin import firestore

try:
    from core.log_streamer import FirestoreLogStreamer
except ImportError:
    try:
        from backend.core.log_streamer import FirestoreLogStreamer
    except ImportError:
        class FirestoreLogStreamer:
            @staticmethod
            def log(*args, **kwargs): pass

logger = logging.getLogger(__name__)


class _InplaceNotApplicable(Exception):
    """Raised when an in-place env-var redeploy is not possible for the
    given deployment type. The route layer should catch this and fall
    back to the full pipeline.
    """


class _RebuildFallbackRequired(Exception):
    """Raised when the env-var fast-rebuild path cannot proceed — e.g.
    the cached Dockerfile is missing, the commit SHA changed, or the
    deployment type is unsupported by the fast path. The route layer
    should catch this and fall back to the full pipeline.
    """


class RedeployService:
    """
    Service for fast, optimized redeployments of already-deployed apps.
    """

    # ── Public Entry Points ────────────────────────────────────────────

    async def redeploy_env_vars_only(
        self,
        user_id: str,
        app_id: str,
        app_data: dict,
        deployment_id: str,
        last_deployment: dict,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Fast, in-place env-var redeploy. Dispatches by deployment type:

          - ECS (ecs_app / ecs_with_db):
              Patch the running task definition with new env vars (SSM
              references for secrets) and force a rolling update on the
              same service. Same URL (load balancer DNS / target group).
              Old tasks drain naturally, no dead resources.

          - Lambda (lambda_api):
              update-function-configuration on $LATEST → publish new
              version → update-alias to point prod alias at the new
              version. Same alias URL. Old versions are free to keep for
              rollback; the previous one is preserved on a "previous"
              alias.

          - EC2 (ec2_app / ec2_with_db):
              Write new env vars to SSM, then SSM Send-Command to restart
              the app process on the same instance. Same EC2 instance,
              same URL. No new instances, no DNS change.

          - S3 + CloudFront (static_site):
              Always requires a rebuild — the build spec still runs end
              to end. Same CloudFront URL is preserved.

        All paths preserve existing URL. No dead resources. No full
        pipeline (no AI agents, no clone, no approval gates).
        """
        from core.database.firebase import initialize_store
        from core.services.aws_account_service import AWSAccountService
        from core.services.env_var_validator import validate_env_var_list

        db = initialize_store()
        deployment_type = last_deployment.get("deployment_type", "ecs_app")
        region = last_deployment.get("region", "us-east-1")
        aws_account_id = app_data.get("aws_account_id") or last_deployment.get(
            "aws_account_id"
        )

        if not aws_account_id:
            raise Exception("No AWS account ID found for this application")

        # ── Safety: validate env vars BEFORE any AWS calls ────────────
        # This catches bad names, empty values, NUL bytes, duplicates,
        # reserved names, etc. with a clear 400. Without this, a bad
        # var would either silently fail at AWS, get into a task def
        # and break startup, or leak into a log line.
        raw_vars = app_data.get("environment_variables") or []
        try:
            cleaned_vars = validate_env_var_list(raw_vars)
        except HTTPException:
            # Mark the deployment as failed for clean UX, then re-raise.
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "failed",
                    "error": "Invalid env var name or value",
                    "failed_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            raise
        # Write the cleaned list back so downstream code sees sanitized
        # values (no NULs, no newlines, no reserved names).
        app_data["environment_variables"] = cleaned_vars

        # Update record to "redeploying_env"
        db.collection("deployments").document(deployment_id).update(
            {
                "status": "redeploying_env",
                "started_at": firestore.SERVER_TIMESTAMP,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
        )

        if status_callback:
            await status_callback(
                "redeploy_service",
                "redeploying_env",
                f"Updating {deployment_type} configuration with new environment variables...",
            )
        FirestoreLogStreamer.log(deployment_id, "redeploy", f"Fast-path env-var redeploy started for {deployment_type}. Bypassing AI planner — reusing existing infrastructure.")

        try:
            account_service = AWSAccountService()
            session = account_service.assume_user_account_role(aws_account_id)

            dt = (deployment_type or "").lower()
            if dt in ("ecs_app", "ecs_with_db"):
                result = await self._patch_ecs_task_definition_env(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    status_callback=status_callback,
                )
            elif dt == "lambda_api":
                result = await self._patch_lambda_function_env_inplace(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    status_callback=status_callback,
                )
            elif dt in ("ec2_app", "ec2_with_db"):
                result = await self._patch_ec2_app_env_inplace(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    status_callback=status_callback,
                )
            elif dt in ("static_site", "s3_static", "cloudfront_static"):
                # Static sites always need a rebuild — no runtime env layer.
                # The rebuild is done in-place: same S3 bucket, same
                # CloudFront distribution, same URL.
                result = await self.rebuild_static_site_with_env(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    status_callback=status_callback,
                )
            else:
                raise Exception(
                    f"Env-var-only redeploy not supported for type: {deployment_type}"
                )

            # Update deployment record to succeeded
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "succeeded",
                    "url": result.get("url"),
                    "task_definition_arn": result.get("task_definition_arn"),
                    "function_arn": result.get("function_arn"),
                    "alias_arn": result.get("alias_arn"),
                    "ec2_instance_id": result.get("ec2_instance_id"),
                    "completed_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            try:
                from core.services.deployment_artifact_contract import (
                    build_contract_from_success,
                    load_latest_contract,
                    persist_contract,
                )

                previous_contract = (
                    load_latest_contract(db, app_id, app_data)
                    or last_deployment.get("artifact_contract")
                    or {}
                )
                contract = dict(previous_contract)
                if contract:
                    contract.update(
                        {
                            "deployment_id": deployment_id,
                            "app_id": app_id,
                            "task_definition_arn": result.get("task_definition_arn")
                            or contract.get("task_definition_arn", ""),
                            "url": result.get("url")
                            or last_deployment.get("url")
                            or contract.get("url", ""),
                            "runtime_env_var_names": [
                                v.get("key")
                                for v in app_data.get("environment_variables", [])
                                if v.get("key")
                            ],
                        }
                    )
                else:
                    contract = build_contract_from_success(
                        deployment_id=deployment_id,
                        app_id=app_id,
                        deployment={**last_deployment, "deployment_id": deployment_id},
                        app_data=app_data,
                        build_result=result,
                        code_analysis=self._reconstruct_code_analysis(
                            app_data, last_deployment
                        ),
                        config=last_deployment.get("config", {}) or {},
                        url=result.get("url") or last_deployment.get("url", ""),
                    )
                persist_contract(
                    db, app_id=app_id, deployment_id=deployment_id, contract=contract
                )
            except Exception as _contract_exc:
                print(f"  ⚠ Could not persist artifact contract: {_contract_exc}")

            # Update application record
            db.collection("applications").document(app_id).update(
                {
                    "last_deployment_id": deployment_id,
                    "deployment_status": "deployed",
                    "deployment_url": result.get("url") or last_deployment.get("url"),
                    "deployed_at": firestore.SERVER_TIMESTAMP,
                }
            )

            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "succeeded",
                    f"Environment variables updated and {deployment_type} redeployed in-place",
                )
            FirestoreLogStreamer.log(deployment_id, "redeploy", f"In-place env-var redeploy completed successfully for {deployment_type}. Same URL preserved, no dead resources.")

            return {
                "status": "succeeded",
                "deployment_id": deployment_id,
                "url": result.get("url") or last_deployment.get("url"),
            }

        except _InplaceNotApplicable as _e:
            # Re-raise so the route can fall back to the full pipeline.
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "skipped",
                    "reason": str(_e),
                    "skipped_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            raise
        except Exception as e:
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "failed",
                    "error": str(e),
                    "failed_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "failed",
                    f"Environment-variable redeploy failed: {str(e)}",
                )
            raise

    async def redeploy_code_change(
        self,
        user_id: str,
        app_id: str,
        app_data: dict,
        deployment_id: str,
        last_deployment: dict,
        commit_sha: str,
        commit_message: str = "",
        branch: str = "main",
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Build-only redeploy for code changes on ECS or static sites.
        Reuses existing infrastructure (resources from last_deployment) and
        runs only the BuildAgent step — no AI planning, no approval gates.
        """
        from core.database.firebase import initialize_store
        from core.services.aws_account_service import AWSAccountService

        from agents.build_agent import BuildAgent

        db = initialize_store()
        deployment_type = last_deployment.get("deployment_type", "ecs_app")
        region = last_deployment.get("region", "us-east-1")
        resources = self._normalize_resource_list(
            last_deployment.get("resources") or app_data.get("resources") or []
        )
        aws_account_id = app_data.get("aws_account_id") or last_deployment.get(
            "aws_account_id"
        )

        if not aws_account_id:
            raise Exception("No AWS account ID found for this application")

        if not resources:
            raise Exception(
                "No provisioned resources found in last deployment. "
                "Cannot perform build-only redeploy without existing infrastructure."
            )

        # Update record to "building"
        db.collection("deployments").document(deployment_id).update(
            {
                "status": "building",
                "build_started_at": datetime.utcnow().isoformat(),
            }
        )

        if status_callback:
            await status_callback(
                "redeploy_service", "building", "Building and deploying updated code..."
            )
        FirestoreLogStreamer.log(deployment_id, "redeploy", f"Code-change redeploy started. Reusing existing infrastructure, running BuildAgent only.")

        try:
            account_service = AWSAccountService()
            session = account_service.assume_user_account_role(aws_account_id)

            # Reconstruct code_analysis from app data
            code_analysis = self._reconstruct_code_analysis(app_data, last_deployment)

            # Reconstruct config
            last_config = last_deployment.get("config", {}) or {}
            selected_component = (
                last_deployment.get("selected_component")
                or last_config.get("selected_component")
                or app_data.get("selected_component")
                or ""
            )
            config = {
                **last_config,
                "selected_component": selected_component,
                # Code redeploy/webhook intentionally deploys the requested
                # latest/new commit, unlike env-var redeploy which pins the
                # currently deployed commit.
                "commit_sha": commit_sha or None,
                "repo_branch": branch,
            }

            # Run BuildAgent only — no infrastructure provisioning
            builder = BuildAgent()
            build_result = await builder.build_and_deploy(
                session=session,
                app_id=app_id,
                deployment_type=deployment_type,
                provisioned_resources=resources,
                code_analysis=code_analysis,
                config=config,
                status_callback=status_callback,
            )

            url = self._get_url_from_resources(resources) or last_deployment.get("url")

            # Update deployment record
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "succeeded",
                    "url": url,
                    "build_result": build_result,
                    "commit_sha": build_result.get("commit_hash") or commit_sha or "",
                    "commitSha": build_result.get("commit_hash") or commit_sha or "",
                    "image_uri": build_result.get("image_uri", ""),
                    "image_tag": build_result.get("image_tag", ""),
                    "completed_at": datetime.utcnow().isoformat(),
                }
            )

            # Update application
            db.collection("applications").document(app_id).update(
                {
                    "last_deployment_id": deployment_id,
                    "deployment_status": "deployed",
                    "deployment_url": url,
                    "deployed_at": datetime.utcnow().isoformat(),
                    "last_commit_sha": build_result.get("commit_hash")
                    or commit_sha
                    or "",
                    "lastCommitSha": build_result.get("commit_hash")
                    or commit_sha
                    or "",
                    "last_image_uri": build_result.get("image_uri", ""),
                    "last_image_tag": build_result.get("image_tag", ""),
                }
            )

            if status_callback:
                await status_callback(
                    "redeploy_service", "succeeded", "Code redeployed successfully"
                )

            return {
                "status": "succeeded",
                "deployment_id": deployment_id,
                "url": url,
                "build_result": build_result,
            }

        except Exception as e:
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "failed",
                    "error": str(e),
                    "failed_at": datetime.utcnow().isoformat(),
                }
            )
            raise

    async def create_redeploy_record(
        self,
        app_id: str,
        user_id: str,
        aws_account_id: str,
        last_deployment: dict,
        trigger: str,
        commit_sha: Optional[str] = None,
        commit_message: str = "",
        branch: str = "",
        tenant_id: Optional[str] = None,
    ) -> str:
        """
        Create a single deployment record for a redeploy.
        Returns the deployment_id so the caller can pass it to the redeploy method.
        """
        import google.cloud.firestore as g_firestore
        from core.database.firebase import initialize_store

        db = initialize_store()
        deployment_id = str(uuid.uuid4())
        last_version = last_deployment.get("version", 0)
        new_version = last_version + 1

        record = {
            "deployment_id": deployment_id,
            "app_id": app_id,
            "user_id": user_id,
            "aws_account_id": aws_account_id,
            "status": "pending",
            "trigger": trigger,
            "version": new_version,
            "previous_version_id": last_deployment.get("deployment_id", ""),
            "branch": branch or last_deployment.get("branch", "main"),
            "commit_sha": commit_sha or last_deployment.get("commit_sha", ""),
            "commit_message": commit_message,
            "region": last_deployment.get("region", "us-east-1"),
            "deployment_type": last_deployment.get("deployment_type", "ecs_app"),
            "selected_component": (
                last_deployment.get("selected_component")
                or last_deployment.get("config", {}).get("selected_component", "")
            ),
            "resources": last_deployment.get("resources", []),
            "config": last_deployment.get("config", {}),
            "url": last_deployment.get("url"),
            "created_at": g_firestore.SERVER_TIMESTAMP,
            "updated_at": g_firestore.SERVER_TIMESTAMP,
        }

        db.collection("deployments").document(deployment_id).set(record)

        if tenant_id:
            try:
                from core.websocket_manager import websocket_manager

                await websocket_manager.emit_app_message(
                    tenant_id=tenant_id,
                    app_id=app_id,
                    message={
                        "type": "app_deployment_started",
                        "app_id": app_id,
                        "deployment_id": deployment_id,
                        "status": "pending",
                        "progress": 0,
                        "current_step": "Redeployment queued",
                        "trigger": trigger,
                        "version": new_version,
                        "timestamp": datetime.utcnow().isoformat(),
                    },
                )
            except Exception as exc:
                print(f"⚠ Could not broadcast app redeploy start: {exc}")

        print(
            f"✓ Created redeploy record: {deployment_id} (v{new_version}, trigger={trigger})"
        )
        return deployment_id

    # ── Internal: ECS Env-Var Patch ────────────────────────────────────

    async def _patch_ecs_task_definition_env(
        self,
        session,
        app_id: str,
        app_data: dict,
        region: str,
        last_deployment: dict,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Fetch current ECS task definition, inject latest env vars from Firestore/SSM,
        register new revision, and force new deployment.
        """
        resources = last_deployment.get("resources", [])
        ecs_service_resource = next(
            (r for r in resources if r.get("type") == "ecs_service"), None
        )
        ecs_cluster_resource = next(
            (r for r in resources if r.get("type") == "ecs_cluster"), None
        )

        if not ecs_service_resource or not ecs_cluster_resource:
            raise Exception(
                "ECS service or cluster resource not found in last deployment"
            )

        ecs_client = session.client("ecs", region_name=region)
        cluster_name = ecs_cluster_resource.get("name")
        service_name = ecs_service_resource.get("name")

        # Describe service to get current task definition
        svc_desc = ecs_client.describe_services(
            cluster=cluster_name, services=[service_name]
        )
        services = svc_desc.get("services", [])
        if not services or not services[0].get("taskDefinition"):
            raise Exception(
                f"ECS service {service_name} not found or has no task definition"
            )

        task_def_arn = services[0]["taskDefinition"]
        task_def = ecs_client.describe_task_definition(taskDefinition=task_def_arn)[
            "taskDefinition"
        ]

        # Build fresh environment from Firestore / SSM
        container_env, container_secrets = self._build_fresh_env_from_app_data(app_data)

        # Inject into container definition
        container = task_def["containerDefinitions"][0]
        existing_env = {e["name"]: e for e in container.get("environment", [])}
        for env_item in container_env:
            existing_env[env_item["name"]] = env_item
        container["environment"] = list(existing_env.values())

        # Handle secrets (SSM references) — MERGE with existing, never delete all
        # Start with existing secrets so infra secrets (DB creds, etc.) are preserved
        merged_secrets = {s["name"]: s for s in container.get("secrets", [])}
        for s in container_secrets:
            if s["name"] not in {"PORT", "HOSTNAME", "NODE_ENV"}:
                merged_secrets[s["name"]] = s

        # Remove any env vars that have been promoted to secrets
        secret_names = set(merged_secrets.keys())
        container["environment"] = [
            e for e in container.get("environment", []) if e["name"] not in secret_names
        ]

        if merged_secrets:
            container["secrets"] = list(merged_secrets.values())
            print(
                f"  ✓ Container secrets: {len(merged_secrets)} entries ({list(merged_secrets.keys())})"
            )

            # Ensure execution role has permission to read SSM parameters if secrets are used
            execution_role_arn = task_def.get("executionRoleArn")
            if execution_role_arn:
                execution_role_name = execution_role_arn.split("/")[-1]
                try:
                    import json

                    iam_client = session.client("iam", region_name=region)
                    account_id = session.client("sts").get_caller_identity()["Account"]
                    iam_client.put_role_policy(
                        RoleName=execution_role_name,
                        PolicyName="opsynth-ssm-read",
                        PolicyDocument=json.dumps(
                            {
                                "Version": "2012-10-17",
                                "Statement": [
                                    {
                                        "Effect": "Allow",
                                        "Action": [
                                            "ssm:GetParameters",
                                            "ssm:GetParameter",
                                        ],
                                        "Resource": f"arn:aws:ssm:{region}:{account_id}:parameter/opsynth/{app_id}/*",
                                    }
                                ],
                            }
                        ),
                    )
                    print(
                        f"  ✓ SSM read permission added to execution role: {execution_role_name}"
                    )
                except Exception as e:
                    print(
                        f"  ⚠ Could not add SSM policy to execution role {execution_role_name}: {e}"
                    )
        elif "secrets" in container:
            del container["secrets"]

        # Preserve image (don't rebuild)
        # container["image"] stays as-is from the current task def

        # Register new task definition — preserve ALL fields
        new_task_def = {
            "family": task_def["family"],
            "taskRoleArn": task_def.get("taskRoleArn"),
            "executionRoleArn": task_def.get("executionRoleArn"),
            "networkMode": task_def.get("networkMode", "awsvpc"),
            "containerDefinitions": task_def["containerDefinitions"],
            "volumes": task_def.get("volumes", []),
            "requiresCompatibilities": task_def.get(
                "requiresCompatibilities", ["FARGATE"]
            ),
            "cpu": task_def.get("cpu", "256"),
            "memory": task_def.get("memory", "512"),
            "pidMode": task_def.get("pidMode"),
            "ipcMode": task_def.get("ipcMode"),
            "proxyConfiguration": task_def.get("proxyConfiguration"),
            "inferenceAccelerators": task_def.get("inferenceAccelerators"),
            "ephemeralStorage": task_def.get("ephemeralStorage"),
            "runtimePlatform": task_def.get("runtimePlatform"),
        }
        new_task_def = {k: v for k, v in new_task_def.items() if v is not None}

        # Retry on IAM propagation lag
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
                        f"⚠ ECS cannot assume role yet (attempt {_attempt}/3), retrying in {_wait}s..."
                    )
                    await asyncio.sleep(_wait)
                else:
                    raise
        if result is None:
            raise Exception("register_task_definition failed after 3 attempts")

        new_task_arn = result["taskDefinition"]["taskDefinitionArn"]
        print(f"✓ New task definition registered: {new_task_arn}")

        # Update service
        ecs_client.update_service(
            cluster=cluster_name,
            service=service_name,
            taskDefinition=new_task_arn,
            forceNewDeployment=True,
        )
        print(f"✓ ECS service update triggered: {service_name}")

        # Wait briefly for stabilization (non-blocking, short timeout)
        stabilized = await self._wait_for_ecs_stabilization(
            ecs_client=ecs_client,
            cluster_name=cluster_name,
            service_name=service_name,
            new_task_def_arn=new_task_arn,
            max_wait=300,
            status_callback=status_callback,
        )
        if not stabilized:
            raise Exception(
                "ECS service did not stabilize with the new task definition revision within 5 minutes."
            )

        # Get URL from resources
        url = self._get_url_from_resources(resources)
        return {
            "task_definition_arn": new_task_arn,
            "url": url,
        }

    # ── Lambda: in-place env-only update via alias → new version ───────

    async def _patch_lambda_function_env_inplace(
        self,
        session,
        app_id: str,
        app_data: dict,
        region: str,
        last_deployment: dict,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Update a Lambda function's env vars WITHOUT changing its code.

        Flow:
          1. update-function-configuration on $LATEST with the new env vars
             (merging over existing non-secrets, NEVER touching code)
          2. Publish a new immutable version
          3. Point the "live" alias at the new version (and the
             "previous" alias at the version that "live" used to point
             at, for one-click rollback)

        Same alias URL. The previous version stays as a free reference
        (no cost when not invoked). No new function, no API swap, no
        DNS change.
        """
        from core.services.secret_redactor import safe_log_vars
        from core.services.ssm_service import SSMService

        # Find the function name in the deployment's resources
        resources = last_deployment.get("resources", []) or []
        lambda_resource = next(
            (r for r in resources if r.get("type") == "lambda_function"), None
        )
        if not lambda_resource or not lambda_resource.get("name"):
            raise Exception("Lambda function name not found in last deployment")

        function_name = lambda_resource["name"]
        lambda_client = session.client("lambda", region_name=region)

        # Snapshot the current alias state so we can preserve "previous"
        try:
            current_alias = lambda_client.get_alias(
                FunctionName=function_name, Name="live"
            )
            current_version = current_alias.get("FunctionVersion")
        except lambda_client.exceptions.ResourceNotFoundException:
            current_alias = None
            current_version = "$LATEST"

        # Safety: snapshot the existing env vars on $LATEST so we can
        # restore them if anything in the multi-step apply fails partway.
        # Without this, a failed publish_version would leave $LATEST
        # with new env vars but the alias still on the old version —
        # so the next publish (or an explicit repoint) would ship
        # the half-applied state to production.
        try:
            pre_update = lambda_client.get_function_configuration(
                FunctionName=function_name
            )
            original_env = dict(
                (pre_update.get("Environment") or {}).get("Variables") or {}
            )
        except Exception:
            original_env = {}

        # Build new env: merge platform vars, Firestore non-secrets, and
        # SSM-backed secrets. Lambda has no ECS `secrets` field, so secret
        # values must be resolved into the Lambda environment before the
        # version is published.
        container_env, container_secrets = self._build_fresh_env_from_app_data(app_data)
        env_vars = {e["name"]: str(e["value"]) for e in container_env if e.get("name")}
        for var in app_data.get("environment_variables") or []:
            k = var.get("key", "")
            v = var.get("value", "")
            if k and v and not var.get("is_secret", False):
                env_vars[k] = str(v)

        if container_secrets:
            ssm_client = session.client("ssm", region_name=region)
            for secret in container_secrets:
                name = secret.get("name")
                value_from = secret.get("valueFrom")
                if not name or not value_from:
                    continue
                try:
                    param_name = (
                        value_from.split(":parameter", 1)[1]
                        if ":parameter" in value_from
                        else value_from
                    )
                    resp = ssm_client.get_parameter(
                        Name=param_name, WithDecryption=True
                    )
                    env_vars[name] = str(resp.get("Parameter", {}).get("Value", ""))
                except Exception as exc:
                    raise Exception(
                        f"Could not resolve Lambda SSM env var {name}: {exc}"
                    )

        # Safely log what we're about to apply (no secret values)
        if status_callback:
            try:
                preview = safe_log_vars(
                    [
                        {"key": k, "value": v, "is_secret": False}
                        for k, v in env_vars.items()
                    ],
                    also_redact=True,
                )
                print(
                    f"  → Lambda env update: {len(env_vars)} vars "
                    f"({[p['key'] for p in preview[:5]]}{'...' if len(preview) > 5 else ''})"
                )
            except Exception:
                pass

        if status_callback:
            await status_callback(
                "redeploy_service",
                "redeploying_env",
                f"Updating Lambda function {function_name} environment in-place...",
            )

        # 1. update-function-configuration on $LATEST — code untouched
        # 2. Publish new version (immutable, free when not invoked)
        # 3. Point the "live" alias at the new version, preserve "previous"
        # All three steps are wrapped: if any step fails after a
        # mutation, restore the env vars on $LATEST to the pre-update
        # snapshot so the function is left in a known state. This is
        # best-effort: even if restore fails, the alias is still on the
        # previous version, so production traffic is unaffected.
        new_version: Optional[str] = None
        try:
            lambda_client.update_function_configuration(
                FunctionName=function_name,
                Environment={"Variables": env_vars},
            )
            try:
                lambda_client.get_waiter("function_updated").wait(
                    FunctionName=function_name,
                    WaiterConfig={"Delay": 2, "MaxAttempts": 60},
                )
            except Exception as wait_exc:
                print(f"  ⚠ Lambda config update waiter skipped/failed: {wait_exc}")

            publish_resp = lambda_client.publish_version(
                FunctionName=function_name,
                Description=f"env-vars update for {app_id}",
            )
            new_version = str(publish_resp["Version"])

            live_exists = True
            try:
                lambda_client.get_alias(FunctionName=function_name, Name="live")
            except lambda_client.exceptions.ResourceNotFoundException:
                live_exists = False

            if live_exists:
                lambda_client.update_alias(
                    FunctionName=function_name,
                    Name="live",
                    FunctionVersion=new_version,
                )
            else:
                lambda_client.create_alias(
                    FunctionName=function_name,
                    Name="live",
                    FunctionVersion=new_version,
                )

            # Preserve old version on "previous" for instant rollback
            if current_version and current_version not in ("$LATEST", new_version):
                try:
                    lambda_client.get_alias(FunctionName=function_name, Name="previous")
                    lambda_client.update_alias(
                        FunctionName=function_name,
                        Name="previous",
                        FunctionVersion=current_version,
                    )
                except lambda_client.exceptions.ResourceNotFoundException:
                    try:
                        lambda_client.create_alias(
                            FunctionName=function_name,
                            Name="previous",
                            FunctionVersion=current_version,
                        )
                    except Exception:
                        pass
        except Exception as _e:
            # Best-effort rollback: restore $LATEST env vars to what they
            # were before we touched anything. If this also fails we
            # log and re-raise the original error so the deployment
            # record gets marked failed.
            if original_env:
                try:
                    lambda_client.update_function_configuration(
                        FunctionName=function_name,
                        Environment={"Variables": original_env},
                    )
                except Exception as _restore_err:
                    print(
                        f"  ⚠ Lambda env rollback also failed for {function_name}: "
                        f"{_restore_err}"
                    )
            raise Exception(f"Lambda env update failed (rolled back): {_e}")

        # Build the canonical URL (alias-qualified invoke URL)
        try:
            fn = lambda_client.get_function(FunctionName=function_name)
            fn_arn = fn["Configuration"]["FunctionArn"]
        except Exception:
            fn_arn = f"arn:aws:lambda:{region}:{app_id}:function:{function_name}"

        alias_arn = f"{fn_arn}:live"
        # If there's an API Gateway URL recorded, prefer that as the user URL
        api_gw = next((r for r in resources if r.get("type") == "api_gateway"), None)
        url = api_gw.get("url") if api_gw and api_gw.get("url") else alias_arn

        if status_callback:
            await status_callback(
                "redeploy_service",
                "succeeded",
                f"Lambda function updated in-place (alias live → v{new_version})",
            )

        return {
            "function_arn": fn_arn,
            "alias_arn": alias_arn,
            "url": url,
        }

    # ── EC2: in-place env-only update via SSM + send-command ───────────

    async def _patch_ec2_app_env_inplace(
        self,
        session,
        app_id: str,
        app_data: dict,
        region: str,
        last_deployment: dict,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Update env vars on an EC2-deployed app WITHOUT changing the instance.

        Flow:
          1. Write all env vars to SSM Parameter Store under
             /opsynth/{app_id}/{KEY} (idempotent — same path used by
             initial deploy).
          2. Discover the EC2 instance ID from the deployment's
             resources.
          3. SSM Send-Command runs a small shell snippet on the
             instance that:
               - re-renders /etc/opsynth/{app_id}.env from SSM values
                 (decrypting SecureString via the instance profile)
               - restarts the app process (systemd unit
                 opsynth-{app_id}.service, or pm2, or nohup fallback)
          4. Same instance, same public DNS, same URL. No new instance,
             no DNS change, no ASG churn.
        """
        from core.services.secret_redactor import safe_log_vars
        from core.services.ssm_service import SSMService

        resources = last_deployment.get("resources", []) or []
        ec2_resource = next((r for r in resources if r.get("type") == "ec2"), None)
        if not ec2_resource or not ec2_resource.get("id"):
            raise Exception("EC2 instance ID not found in last deployment")

        instance_id = ec2_resource["id"]

        # Build the env dict (non-secrets + secret ARNs as references)
        container_env, container_secrets = self._build_fresh_env_from_app_data(app_data)
        env_vars: Dict[str, str] = {}
        for e in container_env:
            if e.get("name") in {"HOSTNAME"}:
                continue
            env_vars[e["name"]] = str(e.get("value", ""))

        if status_callback:
            try:
                preview = safe_log_vars(
                    [
                        {"key": k, "value": v, "is_secret": False}
                        for k, v in env_vars.items()
                    ],
                    also_redact=True,
                )
                print(
                    f"  → EC2 env update: instance={instance_id} {len(env_vars)} vars"
                )
            except Exception:
                pass

        if status_callback:
            await status_callback(
                "redeploy_service",
                "redeploying_env",
                f"Writing {len(env_vars)} env vars to SSM and restarting app on {instance_id}...",
            )

        # 1. SSM is already updated via the /env-vars PUT endpoint, so we
        #    just re-render the env file on the instance and restart.
        # 2. SSM Send-Command to apply the new env file and restart the app.
        ssm = session.client("ssm", region_name=region)

        # Build a self-contained shell snippet that:
        #  - Backs up the existing env file (atomic, /etc/opsynth/<id>.env.bak)
        #  - Re-creates /etc/opsynth/{app_id}.env with current SSM values
        #  - Decrypts SecureString via `aws ssm get-parameter --with-decryption`
        #  - Restarts the app process (systemd unit, pm2, or kill+start)
        #  - On restart failure, restores the .bak file so the next
        #    manual restart still has the last known good env.
        # The instance must have an instance profile with ssm:GetParameter
        # permission (provisioned at initial deploy time).
        env_file_path = f"/etc/opsynth/{app_id}.env"
        env_file_bak = f"/etc/opsynth/{app_id}.env.bak"
        service_name = f"opsynth-{app_id}.service"

        shell_script = f"""
set -euo pipefail
ENV_DIR=/etc/opsynth
ENV_FILE={env_file_path}
ENV_BAK={env_file_bak}
APP_ID={app_id}
mkdir -p "$ENV_DIR"
chmod 700 "$ENV_DIR"
# Back up the existing env file so we can recover if anything below fails.
# This is an atomic copy (cp then mv) so a partial write can't leave
# a half-baked .env file as the only copy.
if [ -f "$ENV_FILE" ]; then
  cp -f "$ENV_FILE" "$ENV_BAK.tmp"
  mv -f "$ENV_BAK.tmp" "$ENV_BAK"
  chmod 600 "$ENV_BAK"
fi
TMP="$(mktemp "${{ENV_FILE}}.XXXXXX")"
trap 'rm -f "$TMP"' EXIT
: > "$TMP"
chmod 600 "$TMP"
# Walk all parameters for this app and write KEY=VALUE to the env file
PARAMS=$(aws ssm get-parameters-by-path \\
  --path "/opsynth/$APP_ID" \\
  --recursive \\
  --with-decryption \\
  --query 'Parameters[].[Name,Value]' \\
  --output text 2>/dev/null || true)
if [ -n "$PARAMS" ]; then
  while IFS=$'\\t' read -r name value; do
    key=$(basename "$name")
    # Skip empty values
    [ -z "$value" ] && continue
    # Skip if value contains newline (not safe in env file)
    case "$value" in
      *$'\\n'*) continue ;;
    esac
    printf '%s=%s\\n' "$key" "$value" >> "$TMP"
  done <<< "$PARAMS"
fi
mv -f "$TMP" "$ENV_FILE"
chmod 600 "$ENV_FILE"

# Reload app process — try systemd first, then pm2, then nohup fallback.
# If a restart is invoked and it fails, restore the backup env file so
# the next restart attempt has the previous known-good env.
if systemctl list-unit-files "$SERVICE_NAME" >/dev/null 2>&1; then
  if systemctl restart "$SERVICE_NAME"; then
    echo "systemd restart OK"
  else
    echo "systemd restart FAILED, rolling back env file"
    if [ -f "$ENV_BAK" ]; then mv -f "$ENV_BAK" "$ENV_FILE"; fi
    exit 1
  fi
elif command -v pm2 >/dev/null 2>&1 && pm2 restart "opsynth-$APP_ID" 2>/dev/null; then
  echo "pm2 restart OK"
else
  # Last-resort: send SIGHUP to the app process if pidfile exists
  if [ -f "/var/run/opsynth-$APP_ID.pid" ]; then
    kill -HUP "$(cat "/var/run/opsynth-$APP_ID.pid")" 2>/dev/null || true
    echo "SIGHUP sent"
  else
    echo "No process supervisor detected; env file updated but process not restarted"
    exit 0
  fi
fi
echo "OK"
""".format(env_file=env_file_path, app_id=app_id, SERVICE_NAME=service_name)

        try:
            resp = ssm.send_command(
                InstanceIds=[instance_id],
                DocumentName="AWS-RunShellScript",
                Parameters={
                    "commands": [shell_script],
                    "executionTimeout": ["120"],
                },
                Comment=f"env-vars update for {app_id}",
                TimeoutSeconds=180,
            )
            command_id = resp["Command"]["CommandId"]

            # Wait briefly for the command to complete (max ~60s)
            waiter = ssm.get_waiter("command_executed")
            try:
                waiter.wait(
                    CommandId=command_id,
                    InstanceId=instance_id,
                    WaiterConfig={"Delay": 3, "MaxAttempts": 20},
                )
            except Exception as _w:
                # Don't fail the whole update on waiter timeout; poll once
                pass

            inv = ssm.get_command_invocation(
                CommandId=command_id, InstanceId=instance_id
            )
            if inv.get("Status") not in ("Success",):
                stderr = inv.get("CommandPlugins", [{}])[0].get("Output", "")
                # Treat a successful env-file-write as success even if the
                # restart step couldn't find a process supervisor.
                if "env file updated" not in stderr and "OK" not in stderr:
                    raise Exception(
                        f"EC2 env update failed: status={inv.get('Status')} "
                        f"stderr={stderr[:300]}"
                    )
        except Exception as _e:
            raise Exception(f"SSM Send-Command failed: {_e}")

        return {
            "ec2_instance_id": instance_id,
            "url": last_deployment.get("url")
            or self._get_url_from_resources(resources),
        }

    # ── Static site: rebuild + S3 upload + CloudFront invalidation ────

    async def rebuild_static_site_with_env(
        self,
        session,
        app_id: str,
        app_data: dict,
        region: str,
        last_deployment: dict,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Rebuild a static site with the latest env vars, upload to S3,
        and create a CloudFront invalidation. The CloudFront domain
        is preserved — no URL change.

        S3 versioning is enabled so old bundles stay recoverable. The
        invalidation is targeted (only HTML / index files), not a
        blanket `/*` blast, so the cost is minimal.
        """
        from core.services.secret_redactor import safe_log_vars

        resources = last_deployment.get("resources", []) or []
        s3_resource = next((r for r in resources if r.get("type") == "s3_bucket"), None)
        cf_resource = next(
            (r for r in resources if r.get("type") == "cloudfront"), None
        )
        if not s3_resource or not cf_resource:
            raise Exception(
                "S3 bucket or CloudFront distribution not found in last deployment"
            )

        bucket = s3_resource.get("name")
        distribution_id = cf_resource.get("name") or cf_resource.get("distribution_id")
        if not bucket or not distribution_id:
            raise Exception("S3 bucket name or CloudFront distribution ID missing")

        if status_callback:
            await status_callback(
                "redeploy_service",
                "redeploying_env",
                f"Rebuilding static site and uploading to s3://{bucket}...",
            )

        # Reuse the BuildAgent to rebuild the static bundle with fresh env.
        from agents.build_agent import BuildAgent

        builder = BuildAgent()
        # Build only — the bucket is reused (no re-provisioning)
        code_analysis = self._reconstruct_code_analysis(app_data, last_deployment)
        resources_normalized = self._normalize_resource_list(resources)

        await builder._build_and_upload_static_site(
            session=session,
            app_id=app_id,
            provisioned_resources=resources_normalized,
            code_analysis=code_analysis,
            config={
                **(last_deployment.get("config") or {}),
                "force_env_refresh": True,
                "selected_component": (
                    last_deployment.get("selected_component")
                    or (last_deployment.get("config") or {}).get(
                        "selected_component", ""
                    )
                ),
            },
            status_callback=status_callback,
        )

        # Targeted invalidation: HTML + index files only (asset filenames
        # are content-hashed by modern bundlers, so a blanket /* would be
        # wasteful).
        cf = session.client("cloudfront", region_name=region)
        invalidation_paths = [
            "/",
            "/index.html",
            "/404.html",
            "/404",
            "/_next/*",
            "/static/*",
        ]
        cf.create_invalidation(
            DistributionId=distribution_id,
            InvalidationBatch={
                "Paths": {
                    "Quantity": len(invalidation_paths),
                    "Items": invalidation_paths,
                },
                "CallerReference": f"env-update-{app_id}-{int(time.time())}",
            },
        )
        print(
            f"  ✓ CloudFront invalidation created: {distribution_id} ({len(invalidation_paths)} paths)"
        )

        url = cf_resource.get("dns_name")
        if url and not url.startswith("http"):
            url = f"https://{url}"

        if status_callback:
            await status_callback(
                "redeploy_service",
                "succeeded",
                f"Static site rebuilt and CloudFront cache invalidated (same URL preserved)",
            )

        return {
            "url": url,
            "s3_bucket": bucket,
            "cloudfront_distribution_id": distribution_id,
        }

    # ── Fast env-var rebuild paths (build-time-inlined vars) ───────────
    # These skip the full 7-agent orchestrator and re-run only the
    # build + deploy step for the given deployment type. The cached
    # Dockerfile is reused (no AI call). Same URL is preserved.

    async def rebuild_for_env_vars(
        self,
        *,
        user_id: str,
        app_id: str,
        last_deployment: dict,
        app_data: Optional[dict] = None,
        deployment_id: Optional[str] = None,
        env_var_changes: Optional[dict] = None,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Fast env-var rebuild dispatcher. Dispatches by deployment
        type to the cheapest re-deploy mechanism that updates build-
        time-inlined env vars in the running artifact.

        All paths:
          - Reuse the cached Dockerfile (no AI call).
          - Apply the env-arg post-process to inject new ARG/ENV.
          - Run CodeBuild (or equivalent) with the new env vars.
          - Update only the deploy step for the type (ECS service,
            Lambda function, EC2 SSM, or S3+CloudFront).
          - Preserve the same URL, no dead resources, no DNS change.
          - Mark the deployment record as `mode="rebuild_only"`.

        Args:
            user_id: Owner of the application (for logging / audit).
            app_id: Application ID.
            last_deployment: Dict of the previous successful deployment.
            app_data: Optional. Firestore application doc. If None,
                loaded from Firestore using app_id.
            deployment_id: Optional. The new deployment record ID. If
                None, loaded from Firestore by finding the most recent
                `env_vars_update_rebuild` deployment for this app.
            env_var_changes: Optional dict of {added, modified, removed}
                var names. Currently logged only — the rebuild bakes
                in the *current* env-var set from app_data.
            status_callback: Optional progress callback.

        Raises:
            _RebuildFallbackRequired: if the fast path can't proceed
                (cache miss, new commit, unsupported type, etc.).
                The route layer catches this and falls back to the
                full pipeline.
        """
        from core.database.firebase import initialize_store
        from core.services.aws_account_service import AWSAccountService
        from core.services.env_var_validator import validate_env_var_list

        db = initialize_store()

        # Load app_data if not provided
        if not app_data:
            app_doc = db.collection("applications").document(app_id).get()
            if not app_doc.exists:
                raise _RebuildFallbackRequired(f"Application not found: {app_id}")
            app_data = app_doc.to_dict() or {}
            app_data.setdefault("app_id", app_id)

        # Load deployment_id if not provided — pick the most recent
        # pending/running rebuild record we should update.
        if not deployment_id:
            try:
                query = (
                    db.collection("deployments")
                    .where("app_id", "==", app_id)
                    .where("trigger", "==", "env_vars_update_rebuild")
                    .order_by("created_at", direction="DESCENDING")
                    .limit(1)
                )
                docs = list(query.stream())
                if docs:
                    deployment_id = docs[0].id
            except Exception:
                pass
            if not deployment_id:
                raise _RebuildFallbackRequired(
                    f"No rebuild deployment record found for app: {app_id}"
                )

        logger.info(
            "Rebuild for env vars: app=%s user=%s deployment=%s type=%s changes=%s",
            app_id,
            user_id,
            deployment_id,
            last_deployment.get("deployment_type"),
            env_var_changes or {},
        )

        deployment_type = (last_deployment.get("deployment_type") or "ecs_app").lower()
        region = last_deployment.get("region", "us-east-1")
        aws_account_id = app_data.get("aws_account_id") or last_deployment.get(
            "aws_account_id"
        )
        if not aws_account_id:
            raise _RebuildFallbackRequired("No AWS account ID for this application")

        # Validate env vars before any AWS calls.
        raw_vars = app_data.get("environment_variables") or []
        try:
            cleaned_vars = validate_env_var_list(raw_vars)
        except HTTPException as _e:
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "failed",
                    "error": f"Invalid env var: {_e.detail}",
                    "failed_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            raise
        app_data["environment_variables"] = cleaned_vars

        # Update record to "rebuilding_env".
        db.collection("deployments").document(deployment_id).update(
            {
                "status": "rebuilding_env",
                "started_at": firestore.SERVER_TIMESTAMP,
                "updated_at": firestore.SERVER_TIMESTAMP,
            }
        )

        if status_callback:
            await status_callback(
                "redeploy_service",
                "rebuilding_env",
                f"Fast rebuild for {deployment_type} with new environment variables...",
            )

        try:
            account_service = AWSAccountService()
            session = account_service.assume_user_account_role(aws_account_id)

            if deployment_type in ("ecs_app", "ecs_with_db"):
                result = await self._rebuild_docker_for_ecs(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    deployment_id=deployment_id,
                    status_callback=status_callback,
                )
            elif deployment_type == "lambda_api":
                result = await self._rebuild_for_lambda(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    deployment_id=deployment_id,
                    status_callback=status_callback,
                )
            elif deployment_type in ("ec2_app", "ec2_with_db"):
                result = await self._rebuild_for_ec2(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    deployment_id=deployment_id,
                    status_callback=status_callback,
                )
            elif deployment_type in ("static_site", "s3_static", "cloudfront_static"):
                result = await self.rebuild_static_site_with_env(
                    session=session,
                    app_id=app_id,
                    app_data=app_data,
                    region=region,
                    last_deployment=last_deployment,
                    status_callback=status_callback,
                )
            else:
                raise _RebuildFallbackRequired(
                    f"Rebuild fast-path not implemented for type: {deployment_type}"
                )

            # Mark deployment record as succeeded.
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "succeeded",
                    "url": result.get("url"),
                    "task_definition_arn": result.get("task_definition_arn"),
                    "function_arn": result.get("function_arn"),
                    "alias_arn": result.get("alias_arn"),
                    "ec2_instance_id": result.get("ec2_instance_id"),
                    "image_uri": result.get("image_uri", ""),
                    "image_tag": result.get("image_tag", ""),
                    "image_digest": result.get("image_digest", ""),
                    "build_arg_var_names": result.get("build_arg_var_names", []),
                    "mode": "rebuild_only",
                    "completed_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            try:
                from core.services.deployment_artifact_contract import (
                    build_contract_from_success,
                    persist_contract,
                )

                contract = build_contract_from_success(
                    deployment_id=deployment_id,
                    app_id=app_id,
                    deployment={**last_deployment, "deployment_id": deployment_id},
                    app_data=app_data,
                    build_result=result,
                    code_analysis=self._reconstruct_code_analysis(
                        app_data, last_deployment
                    ),
                    config=last_deployment.get("config", {}) or {},
                    url=result.get("url") or last_deployment.get("url", ""),
                )
                persist_contract(
                    db, app_id=app_id, deployment_id=deployment_id, contract=contract
                )
            except Exception as _contract_exc:
                print(f"  ⚠ Could not persist artifact contract: {_contract_exc}")

            db.collection("applications").document(app_id).update(
                {
                    "last_deployment_id": deployment_id,
                    "deployment_status": "deployed",
                    "deployment_url": result.get("url") or last_deployment.get("url"),
                    "deployed_at": firestore.SERVER_TIMESTAMP,
                }
            )

            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "succeeded",
                    f"Fast rebuild complete for {deployment_type} (same URL preserved)",
                )
            return {
                "status": "succeeded",
                "deployment_id": deployment_id,
                "url": result.get("url") or last_deployment.get("url"),
                "mode": "rebuild_only",
            }
        except _RebuildFallbackRequired as _e:
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "skipped",
                    "reason": str(_e),
                    "skipped_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            raise
        except Exception as e:
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "failed",
                    "error": str(e),
                    "failed_at": firestore.SERVER_TIMESTAMP,
                    "updated_at": firestore.SERVER_TIMESTAMP,
                }
            )
            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "failed",
                    f"Fast env-var rebuild failed: {str(e)}",
                )
            raise

    async def _rebuild_docker_for_ecs(
        self,
        *,
        session,
        app_id: str,
        app_data: dict,
        region: str,
        last_deployment: dict,
        deployment_id: Optional[str] = None,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        ECS fast path: CodeBuild (new env args) → ECR push → ECS service
        update. Same task-def family, new revision, same ALB URL.

        Falls back to the full pipeline (`_RebuildFallbackRequired`) on
        cache miss or new commit.
        """
        from core.services.application_dockerfile_cache import get_cached_dockerfile
        from core.services.component_path import (
            choose_existing_component_path,
            normalize_component_path,
        )
        from core.services.deployment_artifact_contract import load_latest_contract
        from core.services.env_var_validator import validate_env_var_list

        artifact_contract = None
        try:
            from core.database.firebase import initialize_store

            artifact_contract = load_latest_contract(
                initialize_store(), app_id, app_data
            )
        except Exception as _contract_exc:
            print(
                f"  ⚠ Could not load artifact contract, using legacy metadata: {_contract_exc}"
            )
            artifact_contract = None

        if artifact_contract:
            print(
                f"Fast env rebuild: loaded artifact contract from deployment "
                f"{str(artifact_contract.get('deployment_id', ''))[:8]}"
            )

        # Load the cached Dockerfile (same commit SHA only).
        last_branch = (
            last_deployment.get("branch")
            or last_deployment.get("config", {}).get("repo_branch")
            or "main"
        )
        commit_sha = (
            (artifact_contract or {}).get("commit_sha")
            or last_deployment.get("commit_sha")
            or last_deployment.get("commitSha")
            or last_deployment.get("build_result", {}).get("commit_hash")
            or last_deployment.get("config", {}).get("commit_sha")
            or app_data.get("last_commit_sha")
            or app_data.get("lastCommitSha")
            or (app_data.get("last_successful_dockerfile") or {}).get("commit_sha")
            or ""
        )
        if not commit_sha:
            raise _RebuildFallbackRequired(
                "No commit_sha on the last deployment; cannot use cached Dockerfile"
            )
        cached_df = (artifact_contract or {}).get(
            "dockerfile_text"
        ) or get_cached_dockerfile(app_id, commit_sha)
        if not cached_df:
            raise _RebuildFallbackRequired(
                f"No cached Dockerfile/artifact contract for app {app_id} at commit {commit_sha[:7]}; "
                "fall back to full pipeline to regenerate."
            )

        # Re-clone the repo (we still need the source tree for the build).
        from agents.build_agent import BuildAgent

        builder = BuildAgent()
        if status_callback:
            await status_callback(
                "redeploy_service",
                "rebuilding_env",
                f"Re-cloning {app_id} at commit {commit_sha[:7]}...",
            )
        temp_dir = await builder._clone_repository(
            app_id=app_id,
            code_analysis={
                **self._reconstruct_code_analysis(app_data, last_deployment),
                "_source_commit_sha": commit_sha,
            },
            status_callback=status_callback,
            session=session,
            source_commit_sha=commit_sha,
        )
        try:
            from pathlib import Path

            code_analysis = self._reconstruct_code_analysis(app_data, last_deployment)
            selected_component = last_deployment.get(
                "selected_component"
            ) or last_deployment.get("config", {}).get("selected_component", "")
            stored_component_path = (
                code_analysis.get("componentPath") or selected_component or ""
            )
            contract_component_path = (artifact_contract or {}).get(
                "component_path", ""
            )
            normalized_stored = normalize_component_path(stored_component_path)
            normalized_contract = normalize_component_path(contract_component_path)
            resolved_component, component_source = choose_existing_component_path(
                temp_dir,
                stored_path=normalized_stored,
                contract_path=normalized_contract,
            )
            if (
                component_source != "stored"
                and normalized_stored
                and normalized_stored != resolved_component
            ):
                print(
                    f"Stored component path '{normalized_stored}' not found; using "
                    f"{component_source} component path '{resolved_component or '/'}'"
                )
            print(
                f"Fast env rebuild: normalized component path: {resolved_component or '/'}"
            )
            build_dir = (
                Path(temp_dir) / resolved_component
                if resolved_component
                else Path(temp_dir)
            )
            build_dir.mkdir(parents=True, exist_ok=True)
            dockerfile_path = build_dir / "Dockerfile"
            dockerfile_path.write_text(cached_df, encoding="utf-8")
            if build_dir != Path(temp_dir):
                # Harmless fallback for repos whose later AI/component resolution
                # still targets root; the actual build uses the resolved path.
                (Path(temp_dir) / "Dockerfile").write_text(cached_df, encoding="utf-8")
            print(
                f"  ✓ Loaded cached Dockerfile at {dockerfile_path} ({len(cached_df)} bytes)"
            )

            # Post-process: inject new ARG/ENV for the current env vars.
            user_env_vars = app_data.get("environment_variables") or []
            buildable = builder._filter_buildable_env_vars(user_env_vars)
            if buildable:
                current_text = dockerfile_path.read_text(encoding="utf-8")
                patched = builder._inject_env_args_into_dockerfile(
                    current_text, buildable
                )
                if patched != current_text:
                    dockerfile_path.write_text(patched, encoding="utf-8")
                    print(
                        f"  ✓ Injected {len(buildable)} env args into cached Dockerfile"
                    )
            if build_dir != Path(temp_dir):
                (Path(temp_dir) / "Dockerfile").write_text(
                    dockerfile_path.read_text(encoding="utf-8"), encoding="utf-8"
                )

            # Reuse the existing ECS / ECR / CodeBuild pipeline from
            # the build agent. force_rebuild=True ensures the build is
            # not short-circuited by the "image already exists" cache.
            resources_normalized = self._normalize_resource_list(
                last_deployment.get("resources") or []
            )
            code_analysis["componentPath"] = resolved_component
            env_port = None
            for env_var in app_data.get("environment_variables", []) or []:
                if env_var.get("key") == "PORT":
                    try:
                        parsed_port = int(str(env_var.get("value", "")).strip())
                        if 1 <= parsed_port <= 65535:
                            env_port = parsed_port
                    except (TypeError, ValueError):
                        print(
                            f"  ⚠ Ignoring invalid PORT env var: {env_var.get('value')!r}"
                        )
                    break
            previous_port = (
                last_deployment.get("config", {}).get("port")
                or last_deployment.get("port")
                or code_analysis.get("port")
            )
            if env_port and previous_port:
                try:
                    if int(previous_port) != env_port:
                        raise _RebuildFallbackRequired(
                            "PORT changed; full pipeline required to update ECS target group"
                        )
                except ValueError:
                    raise _RebuildFallbackRequired(
                        "Previous deployment port is invalid; full pipeline required"
                    )
            code_analysis["port"] = env_port or code_analysis.get("port") or 3000
            image_tag = self._env_redeploy_image_tag(commit_sha, deployment_id)

            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "rebuilding_env",
                    "Building Docker image with new env vars (CodeBuild)...",
                )
            build_result = await builder._build_and_push_docker_image(
                session=session,
                app_id=app_id,
                provisioned_resources=resources_normalized,
                code_analysis=code_analysis,
                config={
                    "force_rebuild": True,
                    "force_env_refresh": True,
                    "env_rebuild_mode": True,
                    "skip_ai_build_planner": True,
                    "skip_ai_dockerfile_generation": True,
                    "selected_component": selected_component,
                    "repo_branch": last_branch,
                    "repo_name": app_data.get("sourceRepo", {}).get("repo", ""),
                    "repo_owner": app_data.get("sourceRepo", {}).get("owner", ""),
                    "port": code_analysis.get("port", 3000),
                    "region": region,
                    "image_tag": image_tag,
                    "_prevalidated_dockerfile_ready": True,
                    "_env_vars_for_dockerfile": user_env_vars,
                },
                status_callback=status_callback,
                repo_dir=temp_dir,
            )
            return build_result
        finally:
            import shutil

            try:
                shutil.rmtree(temp_dir, ignore_errors=True)
            except Exception:
                pass

    async def _rebuild_for_lambda(
        self,
        *,
        session,
        app_id: str,
        app_data: dict,
        region: str,
        last_deployment: dict,
        deployment_id: Optional[str] = None,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        Lambda fast path.

        - If the function is a CONTAINER image: same as ECS (CodeBuild
          + ECR push + Lambda update-function-configuration +
          publish-version + update-alias "live"). Old version kept
          on "previous" alias for rollback.
        - If the function is a ZIP: re-zip the source and update the
          function code, then publish a new version and repoint the
          "live" alias. Most zip Lambdas read env at runtime, so
          the zip is usually unchanged; the env-var update is
          applied to the function's runtime configuration.
        """
        from core.services.application_dockerfile_cache import get_cached_dockerfile

        resources = last_deployment.get("resources") or []
        lambda_resource = next(
            (r for r in resources if r.get("type") == "lambda_function"),
            None,
        )
        if not lambda_resource or not lambda_resource.get("name"):
            raise _RebuildFallbackRequired(
                "Lambda function name not found in last deployment"
            )
        function_name = lambda_resource["name"]
        lambda_client = session.client("lambda", region_name=region)

        # Detect packaging type by reading the function's PackageType.
        try:
            fn_cfg = lambda_client.get_function(FunctionName=function_name)
            package_type = (fn_cfg.get("Configuration") or {}).get("PackageType", "Zip")
        except Exception as _e:
            raise _RebuildFallbackRequired(
                f"Could not read Lambda function config: {_e}"
            )

        if package_type == "Image":
            # Container-based: same Docker fast path as ECS, then a
            # Lambda-specific update step.
            from agents.build_agent import BuildAgent

            commit_sha = (
                last_deployment.get("commit_sha")
                or last_deployment.get("config", {}).get("commit_sha")
                or ""
            )
            if not commit_sha:
                raise _RebuildFallbackRequired("No commit_sha on the last deployment")
            cached_df = get_cached_dockerfile(app_id, commit_sha)
            if not cached_df:
                raise _RebuildFallbackRequired(
                    f"No cached Dockerfile for app {app_id} at commit {commit_sha[:7]}"
                )

            builder = BuildAgent()
            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "rebuilding_env",
                    f"Re-cloning {app_id} at commit {commit_sha[:7]}...",
                )
            temp_dir = await builder._clone_repository(
                app_id=app_id,
                code_analysis=self._reconstruct_code_analysis(
                    app_data, last_deployment
                ),
                status_callback=status_callback,
                session=session,
            )
            try:
                from pathlib import Path

                code_analysis = self._reconstruct_code_analysis(
                    app_data, last_deployment
                )
                selected_component = last_deployment.get(
                    "selected_component"
                ) or last_deployment.get("config", {}).get("selected_component", "")
                component_hint = (
                    code_analysis.get("componentPath") or selected_component or ""
                ).strip("/\\")
                resolved_component = builder._resolve_build_component_path(
                    temp_dir, component_hint
                )
                build_dir = (
                    Path(temp_dir) / resolved_component
                    if resolved_component
                    else Path(temp_dir)
                )
                build_dir.mkdir(parents=True, exist_ok=True)
                dockerfile_path = build_dir / "Dockerfile"
                dockerfile_path.write_text(cached_df, encoding="utf-8")
                if build_dir != Path(temp_dir):
                    (Path(temp_dir) / "Dockerfile").write_text(
                        cached_df, encoding="utf-8"
                    )
                user_env_vars = app_data.get("environment_variables") or []
                buildable = builder._filter_buildable_env_vars(user_env_vars)
                if buildable:
                    current_text = dockerfile_path.read_text(encoding="utf-8")
                    patched = builder._inject_env_args_into_dockerfile(
                        current_text, buildable
                    )
                    if patched != current_text:
                        dockerfile_path.write_text(patched, encoding="utf-8")
                if build_dir != Path(temp_dir):
                    (Path(temp_dir) / "Dockerfile").write_text(
                        dockerfile_path.read_text(encoding="utf-8"), encoding="utf-8"
                    )

                code_analysis["componentPath"] = resolved_component
                code_analysis["port"] = code_analysis.get("port") or 3000
                image_tag = self._env_redeploy_image_tag(commit_sha, deployment_id)
                if status_callback:
                    await status_callback(
                        "redeploy_service",
                        "rebuilding_env",
                        "Building Lambda container image (CodeBuild)...",
                    )
                await builder._build_and_push_docker_image(
                    session=session,
                    app_id=app_id,
                    provisioned_resources=self._normalize_resource_list(resources),
                    code_analysis=code_analysis,
                    config={
                        "force_rebuild": True,
                        "force_env_refresh": True,
                        "port": code_analysis.get("port", 3000),
                        "region": region,
                        "image_tag": image_tag,
                        "_prevalidated_dockerfile_ready": True,
                        "_env_vars_for_dockerfile": user_env_vars,
                    },
                    status_callback=status_callback,
                    repo_dir=temp_dir,
                )

                # Now update the Lambda function to point to the new image.
                ecr_resource = next(
                    (r for r in resources if r.get("type") == "ecr"),
                    None,
                )
                if not ecr_resource or not ecr_resource.get("uri"):
                    raise _RebuildFallbackRequired("ECR repo URI not found for Lambda")
                image_uri = f"{ecr_resource['uri']}:{image_tag}"

                if status_callback:
                    await status_callback(
                        "redeploy_service",
                        "rebuilding_env",
                        f"Updating Lambda function {function_name} to new image...",
                    )
                lambda_client.update_function_code(
                    FunctionName=function_name,
                    ImageUri=image_uri,
                )
                try:
                    lambda_client.get_waiter("function_updated").wait(
                        FunctionName=function_name,
                        WaiterConfig={"Delay": 2, "MaxAttempts": 90},
                    )
                except Exception as wait_exc:
                    print(f"  ⚠ Lambda image update waiter skipped/failed: {wait_exc}")
                # Publish new version and repoint the "live" alias.
                new_version = str(
                    lambda_client.publish_version(
                        FunctionName=function_name,
                        Description=f"env-vars rebuild for {app_id}",
                    )["Version"]
                )
                try:
                    current_alias = lambda_client.get_alias(
                        FunctionName=function_name, Name="live"
                    )
                    current_version = current_alias.get("FunctionVersion")
                    lambda_client.update_alias(
                        FunctionName=function_name,
                        Name="live",
                        FunctionVersion=new_version,
                    )
                    if current_version and current_version not in (
                        "$LATEST",
                        new_version,
                    ):
                        try:
                            lambda_client.update_alias(
                                FunctionName=function_name,
                                Name="previous",
                                FunctionVersion=current_version,
                            )
                        except lambda_client.exceptions.ResourceNotFoundException:
                            try:
                                lambda_client.create_alias(
                                    FunctionName=function_name,
                                    Name="previous",
                                    FunctionVersion=current_version,
                                )
                            except Exception:
                                pass
                except lambda_client.exceptions.ResourceNotFoundException:
                    lambda_client.create_alias(
                        FunctionName=function_name,
                        Name="live",
                        FunctionVersion=new_version,
                    )
                fn_arn = fn_cfg["Configuration"]["FunctionArn"]
                alias_arn = f"{fn_arn}:live"
                api_gw = next(
                    (r for r in resources if r.get("type") == "api_gateway"), None
                )
                url = api_gw.get("url") if api_gw and api_gw.get("url") else alias_arn
                return {
                    "function_arn": fn_arn,
                    "alias_arn": alias_arn,
                    "url": url,
                }
            finally:
                import shutil

                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                except Exception:
                    pass
        else:
            # Zip-based Lambda: re-zip and update.
            from core.services.lambda_env_helper import _zip_lambda_source

            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "rebuilding_env",
                    f"Re-packaging zip for Lambda {function_name}...",
                )
            new_zip_bytes = await _zip_lambda_source(
                app_id=app_id,
                last_deployment=last_deployment,
                app_data=app_data,
                status_callback=status_callback,
            )
            lambda_client.update_function_code(
                FunctionName=function_name,
                ZipFile=new_zip_bytes,
            )
            try:
                lambda_client.get_waiter("function_updated").wait(
                    FunctionName=function_name,
                    WaiterConfig={"Delay": 2, "MaxAttempts": 90},
                )
            except Exception as wait_exc:
                print(f"  ⚠ Lambda zip update waiter skipped/failed: {wait_exc}")
            new_version = str(
                lambda_client.publish_version(
                    FunctionName=function_name,
                    Description=f"env-vars rebuild for {app_id}",
                )["Version"]
            )
            try:
                current_alias = lambda_client.get_alias(
                    FunctionName=function_name, Name="live"
                )
                current_version = current_alias.get("FunctionVersion")
                lambda_client.update_alias(
                    FunctionName=function_name,
                    Name="live",
                    FunctionVersion=new_version,
                )
                if current_version and current_version not in ("$LATEST", new_version):
                    try:
                        lambda_client.update_alias(
                            FunctionName=function_name,
                            Name="previous",
                            FunctionVersion=current_version,
                        )
                    except lambda_client.exceptions.ResourceNotFoundException:
                        try:
                            lambda_client.create_alias(
                                FunctionName=function_name,
                                Name="previous",
                                FunctionVersion=current_version,
                            )
                        except Exception:
                            pass
            except lambda_client.exceptions.ResourceNotFoundException:
                lambda_client.create_alias(
                    FunctionName=function_name,
                    Name="live",
                    FunctionVersion=new_version,
                )
            fn_arn = fn_cfg["Configuration"]["FunctionArn"]
            alias_arn = f"{fn_arn}:live"
            api_gw = next(
                (r for r in resources if r.get("type") == "api_gateway"), None
            )
            url = api_gw.get("url") if api_gw and api_gw.get("url") else alias_arn
            return {
                "function_arn": fn_arn,
                "alias_arn": alias_arn,
                "url": url,
            }

    async def _rebuild_for_ec2(
        self,
        *,
        session,
        app_id: str,
        app_data: dict,
        region: str,
        last_deployment: dict,
        deployment_id: Optional[str] = None,
        status_callback: Optional[Callable] = None,
    ) -> Dict[str, Any]:
        """
        ECS fast path:

        - If the EC2 app runs in Docker: same CodeBuild + ECR fast path
          as ECS, then an SSM Send-Command on the instance to pull the
          new image and restart the container. Same instance, same URL.
        - If the EC2 app runs directly (no Docker): SSM Send-Command
          to re-run the build and restart the process. Falls back to
          the full pipeline if no `on_instance_build_command` is
          recorded on the last deployment.
        """
        resources = last_deployment.get("resources") or []
        ec2_resource = next(
            (r for r in resources if r.get("type") == "ec2"),
            None,
        )
        if not ec2_resource or not ec2_resource.get("id"):
            raise _RebuildFallbackRequired(
                "EC2 instance ID not found in last deployment"
            )
        instance_id = ec2_resource["id"]
        uses_docker = bool(
            ec2_resource.get("docker") or last_deployment.get("uses_docker")
        )

        if uses_docker:
            # Docker-on-EC2: same build as ECS, then SSM to pull + restart.
            from core.services.application_dockerfile_cache import get_cached_dockerfile

            from agents.build_agent import BuildAgent

            commit_sha = (
                last_deployment.get("commit_sha")
                or last_deployment.get("config", {}).get("commit_sha")
                or ""
            )
            if not commit_sha:
                raise _RebuildFallbackRequired("No commit_sha on the last deployment")
            cached_df = get_cached_dockerfile(app_id, commit_sha)
            if not cached_df:
                raise _RebuildFallbackRequired(
                    f"No cached Dockerfile for app {app_id} at commit {commit_sha[:7]}"
                )

            builder = BuildAgent()
            temp_dir = await builder._clone_repository(
                app_id=app_id,
                code_analysis=self._reconstruct_code_analysis(
                    app_data, last_deployment
                ),
                status_callback=status_callback,
                session=session,
            )
            try:
                from pathlib import Path

                code_analysis = self._reconstruct_code_analysis(
                    app_data, last_deployment
                )
                selected_component = last_deployment.get(
                    "selected_component"
                ) or last_deployment.get("config", {}).get("selected_component", "")
                component_hint = (
                    code_analysis.get("componentPath") or selected_component or ""
                ).strip("/\\")
                resolved_component = builder._resolve_build_component_path(
                    temp_dir, component_hint
                )
                build_dir = (
                    Path(temp_dir) / resolved_component
                    if resolved_component
                    else Path(temp_dir)
                )
                build_dir.mkdir(parents=True, exist_ok=True)
                dockerfile_path = build_dir / "Dockerfile"
                dockerfile_path.write_text(cached_df, encoding="utf-8")
                if build_dir != Path(temp_dir):
                    (Path(temp_dir) / "Dockerfile").write_text(
                        cached_df, encoding="utf-8"
                    )
                user_env_vars = app_data.get("environment_variables") or []
                buildable = builder._filter_buildable_env_vars(user_env_vars)
                if buildable:
                    current_text = dockerfile_path.read_text(encoding="utf-8")
                    patched = builder._inject_env_args_into_dockerfile(
                        current_text, buildable
                    )
                    if patched != current_text:
                        dockerfile_path.write_text(patched, encoding="utf-8")
                if build_dir != Path(temp_dir):
                    (Path(temp_dir) / "Dockerfile").write_text(
                        dockerfile_path.read_text(encoding="utf-8"), encoding="utf-8"
                    )

                code_analysis["componentPath"] = resolved_component
                code_analysis["port"] = code_analysis.get("port") or 3000
                image_tag = self._env_redeploy_image_tag(commit_sha, deployment_id)
                if status_callback:
                    await status_callback(
                        "redeploy_service",
                        "rebuilding_env",
                        "Building EC2 Docker image (CodeBuild)...",
                    )
                await builder._build_and_push_docker_image(
                    session=session,
                    app_id=app_id,
                    provisioned_resources=self._normalize_resource_list(resources),
                    code_analysis=code_analysis,
                    config={
                        "force_rebuild": True,
                        "force_env_refresh": True,
                        "port": code_analysis.get("port", 3000),
                        "region": region,
                        "image_tag": image_tag,
                        "_prevalidated_dockerfile_ready": True,
                        "_env_vars_for_dockerfile": user_env_vars,
                    },
                    status_callback=status_callback,
                    repo_dir=temp_dir,
                )

                # SSM: pull new image and restart the container.
                ecr_resource = next(
                    (r for r in resources if r.get("type") == "ecr"),
                    None,
                )
                image_uri = ecr_resource.get("uri") if ecr_resource else None
                if not image_uri:
                    raise _RebuildFallbackRequired("ECR repo URI not found for EC2 app")
                container_name = (
                    ec2_resource.get("container_name") or f"opsynth-{app_id}"
                )

                if status_callback:
                    await status_callback(
                        "redeploy_service",
                        "rebuilding_env",
                        f"SSM: pull new image and restart container on {instance_id}...",
                    )
                ssm = session.client("ssm", region_name=region)
                account_id = session.client("sts").get_caller_identity()["Account"]
                full_image_uri = f"{image_uri}:{image_tag}"
                script = f"""#!/bin/bash
set -euo pipefail
aws ecr get-login-password --region {region} | docker login --username AWS --password-stdin {account_id}.dkr.ecr.{region}.amazonaws.com
docker pull {full_image_uri}
docker stop {container_name} 2>/dev/null || true
docker rm {container_name} 2>/dev/null || true
docker run -d --name {container_name} --restart=unless-stopped -p 80:3000 {full_image_uri}
"""
                ssm.send_command(
                    InstanceIds=[instance_id],
                    DocumentName="AWS-RunShellScript",
                    Parameters={"commands": [script]},
                    Comment=f"env-vars rebuild for {app_id}",
                    TimeoutSeconds=300,
                )
                return {
                    "ec2_instance_id": instance_id,
                    "url": last_deployment.get("url"),
                }
            finally:
                import shutil

                try:
                    shutil.rmtree(temp_dir, ignore_errors=True)
                except Exception:
                    pass
        else:
            # No-Docker EC2: SSM to re-run the build on the instance.
            build_command = last_deployment.get(
                "on_instance_build_command"
            ) or last_deployment.get("config", {}).get("on_instance_build_command")
            restart_command = last_deployment.get(
                "on_instance_restart_command"
            ) or last_deployment.get("config", {}).get("on_instance_restart_command")
            if not build_command or not restart_command:
                raise _RebuildFallbackRequired(
                    "EC2 (no Docker) rebuild needs on_instance_build_command "
                    "and on_instance_restart_command recorded on the last "
                    "deployment; not found. Falling back to full pipeline."
                )

            if status_callback:
                await status_callback(
                    "redeploy_service",
                    "rebuilding_env",
                    f"SSM: re-running build on {instance_id} and restarting...",
                )
            ssm = session.client("ssm", region_name=region)
            env_file_path = f"/etc/opsynth/{app_id}.env"
            script = f"""#!/bin/bash
set -euo pipefail
{build_command}
{restart_command}
"""
            resp = ssm.send_command(
                InstanceIds=[instance_id],
                DocumentName="AWS-RunShellScript",
                Parameters={"commands": [script]},
                Comment=f"env-vars rebuild for {app_id}",
                TimeoutSeconds=600,
            )
            command_id = resp["Command"]["CommandId"]
            try:
                ssm.get_waiter("command_executed").wait(
                    CommandId=command_id,
                    InstanceId=instance_id,
                    WaiterConfig={"Delay": 3, "MaxAttempts": 200},
                )
            except Exception:
                pass
            inv = ssm.get_command_invocation(
                CommandId=command_id, InstanceId=instance_id
            )
            if inv.get("Status") != "Success":
                raise Exception(
                    f"EC2 no-Docker rebuild failed: status={inv.get('Status')}"
                )
            return {
                "ec2_instance_id": instance_id,
                "url": last_deployment.get("url"),
            }

    # ── Helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _env_redeploy_image_tag(
        commit_sha: str, deployment_id: Optional[str] = None
    ) -> str:
        """Immutable, Docker/ECR-safe tag for env-var rebuild images."""
        deploy_part = (deployment_id or str(int(time.time())))[:12]
        raw = f"deploy-{deploy_part}"
        return re.sub(r"[^A-Za-z0-9_.-]", "-", raw)[:128]

    def _build_fresh_env_from_app_data(
        self, app_data: dict
    ) -> tuple[List[Dict], List[Dict]]:
        """
        Build fresh container_env and container_secrets lists from app_data.
        Returns (container_env, container_secrets).
        """
        container_env = [
            {"name": "PORT", "value": str(app_data.get("port", 3000))},
            {"name": "HOSTNAME", "value": "0.0.0.0"},
            {"name": "NODE_ENV", "value": "production"},
        ]
        container_secrets = []

        ssm_arns = app_data.get("ssm_env_arns", {})
        protected_keys = {"PORT", "HOSTNAME", "NODE_ENV"}
        if ssm_arns:
            for key, arn in ssm_arns.items():
                if key not in protected_keys:
                    container_secrets.append({"name": key, "valueFrom": arn})
            print(f"✓ Referencing {len(container_secrets)} env vars from SSM")
        else:
            user_env_vars = app_data.get("environment_variables", [])
            for env_var in user_env_vars:
                key = env_var.get("key", "")
                value = env_var.get("value", "")
                if (
                    key
                    and key not in protected_keys
                    and not env_var.get("is_secret", False)
                ):
                    container_env.append({"name": key, "value": str(value)})
            if user_env_vars:
                print(f"✓ Injecting {len(user_env_vars)} env vars from Firestore")

        secret_names = {s["name"] for s in container_secrets}
        container_env = [e for e in container_env if e.get("name") not in secret_names]
        return container_env, container_secrets

    async def _wait_for_ecs_stabilization(
        self,
        ecs_client,
        cluster_name: str,
        service_name: str,
        new_task_def_arn: Optional[str] = None,
        max_wait: int = 300,
        status_callback: Optional[Callable] = None,
    ) -> bool:
        """Stabilization wait for ECS deployments with diagnostics and fast-fail on crash loops."""
        _poll = 10
        _elapsed = 0
        _failed_tasks_seen = 0
        _last_failed_reason = None

        while _elapsed < max_wait:
            try:
                desc = ecs_client.describe_services(
                    cluster=cluster_name, services=[service_name]
                )
                svc = desc["services"][0] if desc.get("services") else None
                if svc:
                    deployments = svc.get("deployments", [])
                    primary_deployment = next(
                        (d for d in deployments if d.get("status") == "PRIMARY"), None
                    )

                    if primary_deployment:
                        pd_arn = primary_deployment.get("taskDefinition")
                        running = primary_deployment.get("runningCount", 0)
                        desired = primary_deployment.get("desiredCount", 0)
                        pending = primary_deployment.get("pendingCount", 0)
                        failed = primary_deployment.get("failedTasks", 0)

                        # Compute whether the primary deployment is on our new task def
                        is_target_td = True
                        if new_task_def_arn and pd_arn:
                            is_target_td = (pd_arn == new_task_def_arn) or (
                                new_task_def_arn in pd_arn
                            )

                        # Log state every poll so we can see what's happening
                        print(
                            f"  → ECS check [{_elapsed}s] td={pd_arn} running={running} "
                            f"desired={desired} pending={pending} failed={failed} target={is_target_td}"
                        )

                        # Detect rollback: PRIMARY reverted to old task def
                        if (
                            new_task_def_arn
                            and pd_arn
                            and not is_target_td
                            and _elapsed > 60
                        ):
                            rollback_msg = self._extract_rollback_reason(svc)
                            raise Exception(
                                f"ECS rolled back to old task definition ({pd_arn}). "
                                f"Rollback reason: {rollback_msg}"
                            )

                        # Detect crash loop: failed tasks keep increasing
                        if failed > _failed_tasks_seen:
                            _failed_tasks_seen = failed
                            stopped_reason = await self._get_stopped_task_reason(
                                ecs_client, cluster_name, service_name
                            )
                            if stopped_reason:
                                _last_failed_reason = stopped_reason
                                print(
                                    f"  ⚠ ECS task failure detected: {stopped_reason}"
                                )
                                if _failed_tasks_seen >= 3:
                                    raise Exception(
                                        f"ECS tasks keep failing ({_failed_tasks_seen} failures). "
                                        f"Last stopped reason: {stopped_reason}"
                                    )

                        # If we have a pending task but no running, inspect individual task status
                        if is_target_td and running == 0 and pending > 0:
                            task_status = await self._get_active_task_status(
                                ecs_client, cluster_name, service_name
                            )
                            if task_status:
                                print(f"  → Active task status: {task_status}")

                        rollout_state = str(
                            primary_deployment.get("rolloutState") or ""
                        ).upper()
                        rollout_completed = rollout_state in {"COMPLETED"} or (
                            not rollout_state
                            and primary_deployment.get("status") == "PRIMARY"
                        )

                        # Success: target task def is PRIMARY, rollout completed, and counts are stable.
                        if (
                            is_target_td
                            and rollout_completed
                            and running >= desired
                            and desired > 0
                            and pending == 0
                        ):
                            print(
                                f"  ✓ ECS rollout complete on task definition {pd_arn} ({running}/{desired}) after {_elapsed}s"
                            )
                            if status_callback:
                                await status_callback(
                                    "redeploy_service",
                                    "stabilized",
                                    f"ECS service stabilized with new task definition revision ({running}/{desired})!",
                                )
                            return True
            except Exception as e:
                # Re-raise our own diagnostics; ignore transient AWS API errors
                if (
                    "ECS" in str(e)
                    or "failure" in str(e).lower()
                    or "rollback" in str(e).lower()
                ):
                    raise
                print(f"  ⚠ ECS stabilization check error: {e}")

            await asyncio.sleep(_poll)
            _elapsed += _poll
            if status_callback and _elapsed % 20 == 0:
                await status_callback(
                    "redeploy_service",
                    "stabilizing",
                    f"Waiting for ECS service to stabilize with new environment variables ({_elapsed}s)...",
                )

        # Timeout reached — provide the best diagnostic we have
        timeout_msg = "ECS service did not stabilize within 5 minutes"
        if _last_failed_reason:
            timeout_msg += f". Task failure reason: {_last_failed_reason}"
        else:
            timeout_msg += ". Tasks may be stuck in PENDING or crash-looping. Check ECS service events and stopped tasks in the AWS console."
        print(f"  ⚠ {timeout_msg}")
        raise Exception(timeout_msg)

    def _extract_rollback_reason(self, svc: dict) -> str:
        """Scan service events for rollback or deployment failure messages."""
        try:
            events = svc.get("events", [])
            for evt in events[:10]:
                msg = evt.get("message", "")
                if any(
                    k in msg.lower()
                    for k in ["rollback", "unable", "failed", "stopped", "unhealthy"]
                ):
                    return msg
        except Exception:
            pass
        return "No specific rollback reason found in service events"

    async def _get_stopped_task_reason(
        self, ecs_client, cluster_name: str, service_name: str
    ) -> Optional[str]:
        """Fetch the stopped reason from the most recently stopped task."""
        try:
            tasks_resp = ecs_client.list_tasks(
                cluster=cluster_name,
                serviceName=service_name,
                desiredStatus="STOPPED",
                maxResults=1,
            )
            stopped_ids = tasks_resp.get("taskArns", [])
            if stopped_ids:
                task_desc = ecs_client.describe_tasks(
                    cluster=cluster_name, tasks=stopped_ids
                )
                for t in task_desc.get("tasks", []):
                    reason = t.get("stoppedReason", "")
                    containers = t.get("containers", [])
                    for c in containers:
                        if c.get("exitCode") is not None:
                            reason += f" | container {c.get('name')} exitCode={c.get('exitCode')}"
                        if c.get("reason"):
                            reason += f" | container reason={c.get('reason')}"
                    return reason.strip(" |") if reason else None
        except Exception as e:
            print(f"  ⚠ Could not inspect stopped tasks: {e}")
        return None

    async def _get_active_task_status(
        self, ecs_client, cluster_name: str, service_name: str
    ) -> Optional[str]:
        """Fetch the status details of the currently active (running or pending) tasks."""
        try:
            tasks_resp = ecs_client.list_tasks(
                cluster=cluster_name,
                serviceName=service_name,
                desiredStatus="RUNNING",
                maxResults=5,
            )
            task_ids = tasks_resp.get("taskArns", [])
            if not task_ids:
                return None
            task_desc = ecs_client.describe_tasks(cluster=cluster_name, tasks=task_ids)
            status_reports = []
            for t in task_desc.get("tasks", []):
                last_status = t.get("lastStatus", "UNKNOWN")
                task_id_short = t.get("taskArn", "").split("/")[-1][:8]
                msg = f"task {task_id_short} lastStatus={last_status}"
                containers = t.get("containers", [])
                container_statuses = []
                for c in containers:
                    c_name = c.get("name", "container")
                    c_status = c.get("lastStatus", "UNKNOWN")
                    c_reason = c.get("reason")
                    c_msg = f"{c_name}:{c_status}"
                    if c_reason:
                        c_msg += f" (reason: {c_reason})"
                    container_statuses.append(c_msg)
                if container_statuses:
                    msg += f" | containers: [{', '.join(container_statuses)}]"
                status_reports.append(msg)
            return " | ".join(status_reports) if status_reports else None
        except Exception as e:
            print(f"  ⚠ Could not inspect active tasks: {e}")
        return None

    def _reconstruct_code_analysis(
        self, app_data: dict, last_deployment: dict
    ) -> Dict[str, Any]:
        """Reconstruct code_analysis dict from app data and last deployment."""
        code_analysis = app_data.get("codeAnalysis", {})
        last_config = last_deployment.get("config", {}) or {}
        selected_component = (
            last_deployment.get("selected_component")
            or last_config.get("selected_component")
            or app_data.get("selected_component")
            or ""
        )

        if selected_component and code_analysis.get("deployableComponents"):
            components = code_analysis.get("deployableComponents", [])
            component_analysis = next(
                (c for c in components if c.get("id") == selected_component), None
            )
            if component_analysis:
                return {
                    "detectedTechStack": component_analysis.get("framework", "Unknown"),
                    "appType": component_analysis.get("type", "unknown"),
                    "framework": component_analysis.get("framework", ""),
                    "buildCommand": component_analysis.get("buildCommand"),
                    "startCommand": component_analysis.get("startCommand"),
                    "port": component_analysis.get("port"),
                    "componentPath": (component_analysis.get("path") or "").rstrip("/"),
                }

        # Fallback: use top-level analysis
        return {
            "detectedTechStack": code_analysis.get("detectedTechStack", "Unknown"),
            "appType": code_analysis.get("appType", "unknown"),
            "framework": code_analysis.get("framework", ""),
            "buildCommand": code_analysis.get("buildCommand"),
            "startCommand": code_analysis.get("startCommand"),
            "port": code_analysis.get("port"),
            "componentPath": code_analysis.get("componentPath", ""),
        }

    def _normalize_resource_list(self, resources: Any) -> List[Dict[str, Any]]:
        """Accept both provisioned resource lists and legacy app resource dicts."""
        if isinstance(resources, list):
            return resources
        if not isinstance(resources, dict):
            return []

        normalized = []
        if resources.get("ecs_cluster_name"):
            normalized.append(
                {
                    "type": "ecs_cluster",
                    "name": resources.get("ecs_cluster_name"),
                    "arn": resources.get("ecs_cluster_arn", ""),
                }
            )
        if resources.get("ecs_service_name"):
            normalized.append(
                {
                    "type": "ecs_service",
                    "name": resources.get("ecs_service_name"),
                    "arn": resources.get("ecs_service_arn", ""),
                }
            )
        if resources.get("load_balancer_arn") or resources.get("alb_dns_name"):
            normalized.append(
                {
                    "type": "alb",
                    "arn": resources.get("load_balancer_arn", ""),
                    "dns_name": resources.get("alb_dns_name")
                    or resources.get("load_balancer_dns_name", ""),
                }
            )
        if resources.get("cloudfront_distribution_id") or resources.get(
            "cloudfront_domain"
        ):
            normalized.append(
                {
                    "type": "cloudfront",
                    "name": resources.get("cloudfront_distribution_id", ""),
                    "dns_name": resources.get("cloudfront_domain", ""),
                }
            )
        return normalized

    def _get_url_from_resources(self, resources: Any) -> Optional[str]:
        """Extract deployment URL from provisioned resources."""
        resources = self._normalize_resource_list(resources)
        alb = next((r for r in resources if r.get("type") == "alb"), None)
        cloudfront = next((r for r in resources if r.get("type") == "cloudfront"), None)
        if alb:
            return f"http://{alb.get('dns_name', '')}"
        elif cloudfront:
            return f"https://{cloudfront.get('dns_name', '')}"
        return None

    async def _get_last_successful_deployment(
        self, db, app_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Find the most recent successful deployment for an application.
        """
        try:
            query = db.collection("deployments").where("app_id", "==", app_id)
            all_deps = []
            for doc in query.stream():
                d = doc.to_dict()
                if d.get("status") in ("succeeded", "success", "completed"):
                    all_deps.append({"deployment_id": doc.id, **d})
            if not all_deps:
                return None
            all_deps.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            return all_deps[0]
        except Exception as e:
            print(f"  ✗ Error querying deployments: {e}")
            return None
