"""
Webhook Build Service — Build-only pipeline triggered by GitHub webhooks.

This service handles the automated build pipeline that runs when a GitHub
push event is received. It skips all AI planning agents and directly:

1. Creates a versioned deployment record
2. Retrieves existing infrastructure from the last successful deployment
3. Runs BuildAgent to build and deploy the new code
4. On failure, automatically rolls back to the last working version
"""

import asyncio
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional


class WebhookBuildService:
    """
    Service for running build-only deployments triggered by GitHub webhooks.

    Unlike DeploymentService (which runs 7 AI agents), this service only
    runs the BuildAgent step, reusing existing infrastructure.
    """

    async def run_build_pipeline(
        self,
        app_id: str,
        app_data: dict,
        commit_sha: str,
        commit_message: str,
        branch: str,
        pusher: str,
    ) -> Dict[str, Any]:
        """
        Execute the build-only pipeline for a webhook push.

        Args:
            app_id: Application ID in Firestore
            app_data: Application document data
            commit_sha: Git commit hash that triggered the build
            commit_message: First line of commit message
            branch: Branch name
            pusher: GitHub username who pushed

        Returns:
            Deployment record dict
        """
        from core.database.firebase import initialize_store

        db = initialize_store()
        deployment_id = str(uuid.uuid4())

        print(f"\n{'=' * 60}")
        print(f"  Webhook Build Pipeline")
        print(f"  App: {app_id}")
        print(f"  Commit: {commit_sha[:8]}")
        print(f"  Branch: {branch}")
        print(f"  Deployment: {deployment_id}")
        print(f"{'=' * 60}\n")

        try:
            # ── Step 1: Get the last successful deployment ────────────────
            last_deployment = await self._get_last_successful_deployment(db, app_id)

            if not last_deployment:
                print(f"  ✗ No previous successful deployment found for app {app_id}")
                raise Exception("No previous successful deployment to build against")

            last_deployment_id = last_deployment.get("deployment_id", "")
            last_version = last_deployment.get("version", 0)
            deployment_type = last_deployment.get("deployment_type", "ecs_app")
            resources = last_deployment.get("resources", [])

            print(
                f"  → Last successful deployment: {last_deployment_id[:8]}... (v{last_version})"
            )
            print(f"  → Deployment type: {deployment_type}")
            print(f"  → Resources: {len(resources)}")

            # ── Step 2: Create versioned deployment record ───────────────
            new_version = last_version + 1

            deployment_record = {
                "deployment_id": deployment_id,
                "app_id": app_id,
                "user_id": app_data.get("createdByUserId")
                or app_data.get("userId")
                or app_data.get("user_id", ""),
                "aws_account_id": app_data.get("aws_account_id")
                or last_deployment.get("aws_account_id", ""),
                "deployment_type": deployment_type,
                "status": "building",
                "version": new_version,
                "commit_sha": commit_sha,
                "commitSha": commit_sha,
                "commit_message": commit_message,
                "branch": branch,
                "trigger": "webhook",
                "pusher": pusher,
                "previous_version_id": last_deployment_id,
                "resources": resources,  # Reuse existing infrastructure
                "created_at": datetime.utcnow().isoformat(),
            }

            db.collection("deployments").document(deployment_id).set(deployment_record)
            print(f"  ✓ Deployment record created: v{new_version}")

            # ── Step 3: Assume role into tenant's AWS account ────────────
            aws_account_id = deployment_record["aws_account_id"]

            if not aws_account_id:
                # Try to get it from the user record
                user_id = deployment_record["user_id"]
                user_doc = db.collection("users").document(user_id).get()
                if user_doc.exists:
                    aws_account_id = user_doc.to_dict().get("aws_account_id", "")

                if not aws_account_id:
                    raise Exception("No AWS account ID found for this app's user")

            from core.services.aws_account_service import AWSAccountService

            account_service = AWSAccountService()
            user_session = account_service.assume_user_account_role(aws_account_id)

            print(f"  ✓ Assumed role in AWS account: {aws_account_id}")

            # ── Step 4: Get code analysis from the app ───────────────────
            code_analysis = app_data.get("codeAnalysis", {})

            # Find selected_component - check top-level, config, and app data
            last_config = last_deployment.get("config", {}) or {}
            selected_component = (
                last_deployment.get("selected_component")
                or last_config.get("selected_component")
                or app_data.get("selected_component")
                or ""
            )

            # Also get the stored component_path (filesystem path, most reliable)
            stored_component_path = (
                last_deployment.get("component_path")
                or last_config.get("component_path")
                or ""
            )

            if selected_component:
                print(f"  → Selected component: {selected_component}")
            if stored_component_path:
                print(f"  → Stored component path: {stored_component_path}")

            # Use component-specific analysis if available
            if selected_component and code_analysis.get("deployableComponents"):
                components = code_analysis.get("deployableComponents", [])
                component_analysis = next(
                    (c for c in components if c.get("id") == selected_component),
                    None,
                )

                # Fuzzy match if exact ID doesn't match
                if not component_analysis:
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
                        ):
                            component_analysis = c
                            print(f"  ✓ Fuzzy matched by type (backend): {c.get('id')}")
                            break

                if component_analysis:
                    code_analysis = {
                        "detectedTechStack": component_analysis.get(
                            "framework", "Unknown"
                        ),
                        "appType": component_analysis.get("type", "unknown"),
                        "framework": component_analysis.get("framework", ""),
                        "buildCommand": component_analysis.get("buildCommand"),
                        "startCommand": component_analysis.get("startCommand"),
                        "port": component_analysis.get("port"),
                        "componentPath": (component_analysis.get("path") or "").rstrip(
                            "/"
                        ),
                    }
                    print(
                        f"  ✓ Using component analysis: {component_analysis.get('id')}"
                    )
                else:
                    print(f"  ⚠ Component '{selected_component}' not found in analysis")
                    # Last resort: use stored component_path directly
                    if stored_component_path:
                        code_analysis["componentPath"] = stored_component_path
                        print(
                            f"  → Using stored component_path: {stored_component_path}"
                        )

            # ── Step 5: Run BuildAgent ───────────────────────────────────
            print(f"\n📦 Starting build for {commit_sha[:8]}...")

            # Update status
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "building",
                    "build_started_at": datetime.utcnow().isoformat(),
                }
            )

            from core.websocket_manager import websocket_manager

            # Broadcast initial webhook started event to app websocket
            try:
                await websocket_manager.emit_app_message(
                    tenant_id="default",
                    app_id=app_id,
                    message={
                        "type": "app_deployment_started",
                        "app_id": app_id,
                        "deployment_id": deployment_id,
                        "status": "building",
                        "progress": 0,
                        "current_step": "GitHub webhook build starting...",
                        "trigger": "webhook",
                        "timestamp": datetime.utcnow().isoformat(),
                    },
                )
            except Exception as exc:
                print(f"Warning: app websocket message failed: {exc}")

            async def status_callback(agent: str, status: str, message: str):
                progress = {
                    "queued": 5,
                    "cloning": 15,
                    "building": 40,
                    "deploying": 70,
                    "stabilizing": 90,
                    "succeeded": 100,
                    "failed": 0,
                }.get(status, 50)
                timestamp = datetime.utcnow().isoformat()

                # Update deployment record
                try:
                    db.collection("deployments").document(deployment_id).update(
                        {
                            "status": status,
                            "progress": progress,
                            "current_step": message,
                            "updated_at": timestamp,
                        }
                    )
                except Exception:
                    pass

                # Broadcast deployment-scoped WebSocket message
                try:
                    await websocket_manager.broadcast_status(
                        deployment_id=deployment_id,
                        status=status,
                        progress=progress,
                        current_step=message,
                    )
                except Exception:
                    pass

                # Broadcast application-scoped WebSocket message
                try:
                    await websocket_manager.emit_app_message(
                        tenant_id="default",
                        app_id=app_id,
                        message={
                            "type": "app_status_update",
                            "app_id": app_id,
                            "deployment_id": deployment_id,
                            "status": status,
                            "progress": progress,
                            "current_step": message,
                            "timestamp": timestamp,
                        },
                    )
                except Exception:
                    pass

            from agents.build_agent import BuildAgent

            builder = BuildAgent()

            config = {
                **(last_config or {}),
                "selected_component": selected_component,
                "commit_sha": commit_sha,
                "repo_branch": branch,
                "deployment_id": deployment_id,
            }

            build_result = await builder.build_and_deploy(
                session=user_session,
                app_id=app_id,
                deployment_type=deployment_type,
                provisioned_resources=resources,
                code_analysis=code_analysis,
                config=config,
                status_callback=status_callback,
            )

            # ── Step 6: Build succeeded ──────────────────────────────────
            print(f"\n✓ Build succeeded for v{new_version} ({commit_sha[:8]})")

            # Determine URL from resources
            url = self._get_url_from_resources(resources)

            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "succeeded",
                    "url": url,
                    "build_result": build_result,
                    "commit_sha": build_result.get("commit_hash") or commit_sha,
                    "commitSha": build_result.get("commit_hash") or commit_sha,
                    "image_uri": build_result.get("image_uri", ""),
                    "image_tag": build_result.get("image_tag", ""),
                    "image_digest": build_result.get("image_digest", ""),
                    "task_definition_arn": build_result.get("task_definition_arn", ""),
                    "completed_at": datetime.utcnow().isoformat(),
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
                    deployment={**deployment_record, "url": url},
                    app_data=app_data,
                    build_result=build_result,
                    code_analysis=code_analysis,
                    config=config,
                    url=url,
                )
                persist_contract(
                    db, app_id=app_id, deployment_id=deployment_id, contract=contract
                )
            except Exception as _contract_exc:
                print(f"  ⚠ Could not persist artifact contract: {_contract_exc}")

            # Update application
            db.collection("applications").document(app_id).update(
                {
                    "last_deployment_id": deployment_id,
                    "deployment_status": "deployed",
                    "deployment_url": url,
                    "deployed_at": datetime.utcnow().isoformat(),
                    "last_commit_sha": build_result.get("commit_hash") or commit_sha,
                    "lastCommitSha": build_result.get("commit_hash") or commit_sha,
                    "last_image_uri": build_result.get("image_uri", ""),
                    "last_image_tag": build_result.get("image_tag", ""),
                }
            )

            # Send WebSocket notification
            await self._notify_user(
                app_data.get("createdByUserId")
                or app_data.get("userId")
                or app_data.get("user_id", ""),
                {
                    "type": "deployment_update",
                    "deployment_id": deployment_id,
                    "app_id": app_id,
                    "status": "succeeded",
                    "version": new_version,
                    "commit_sha": commit_sha[:8],
                    "message": f"Build v{new_version} deployed successfully ({commit_sha[:8]})",
                },
            )

            try:
                await websocket_manager.emit_app_message(
                    tenant_id="default",
                    app_id=app_id,
                    message={
                        "type": "app_deployment_completed",
                        "app_id": app_id,
                        "deployment_id": deployment_id,
                        "status": "succeeded",
                        "progress": 100,
                        "current_step": "Deployment completed successfully",
                        "success": True,
                        "timestamp": datetime.utcnow().isoformat(),
                    },
                )
            except Exception as exc:
                print(f"Warning: app websocket message failed: {exc}")

            deployment_record.update(
                {
                    "status": "succeeded",
                    "url": url,
                    "build_result": build_result,
                }
            )
            return deployment_record

        except Exception as e:
            print(f"\n✗ Build failed for {commit_sha[:8]}: {str(e)}")

            # Update deployment status to failed
            try:
                db.collection("deployments").document(deployment_id).update(
                    {
                        "status": "failed",
                        "error": str(e),
                        "failed_at": datetime.utcnow().isoformat(),
                    }
                )
            except Exception:
                pass

            try:
                from core.websocket_manager import websocket_manager

                await websocket_manager.emit_app_message(
                    tenant_id="default",
                    app_id=app_id,
                    message={
                        "type": "app_deployment_completed",
                        "app_id": app_id,
                        "deployment_id": deployment_id,
                        "status": "failed",
                        "progress": 0,
                        "current_step": f"Build failed: {str(e)}",
                        "success": False,
                        "timestamp": datetime.utcnow().isoformat(),
                    },
                )
            except Exception as exc:
                print(f"Warning: app websocket message failed: {exc}")

            # ── Automatic Rollback ───────────────────────────────────────
            await self._auto_rollback(
                db=db,
                app_id=app_id,
                app_data=app_data,
                failed_deployment_id=deployment_id,
                failed_commit=commit_sha,
                error=str(e),
            )

            return {
                "deployment_id": deployment_id,
                "status": "failed",
                "error": str(e),
                "rollback_triggered": True,
            }

    async def _auto_rollback(
        self,
        db,
        app_id: str,
        app_data: dict,
        failed_deployment_id: str,
        failed_commit: str,
        error: str,
    ):
        """
        Automatically roll back to the last successful deployment when a build fails.

        For ECS: update ECS service to use the previous task definition / image
        For Static: the previous S3 content is still live (no action needed for static)
        """
        print(f"\n🔄 Triggering automatic rollback...")

        rollback_deployment_id = str(uuid.uuid4())

        try:
            # Find the last successful deployment
            last_good = await self._get_last_successful_deployment(db, app_id)

            if not last_good:
                print(f"  ✗ No previous successful deployment to roll back to")
                return

            last_good_id = last_good.get("deployment_id", "")
            last_good_version = last_good.get("version", 0)
            deployment_type = last_good.get("deployment_type", "ecs_app")
            resources = last_good.get("resources", [])

            print(f"  → Rolling back to v{last_good_version} ({last_good_id[:8]}...)")

            # Create rollback deployment record
            rollback_record = {
                "deployment_id": rollback_deployment_id,
                "app_id": app_id,
                "user_id": app_data.get("createdByUserId")
                or app_data.get("userId")
                or app_data.get("user_id", ""),
                "aws_account_id": last_good.get("aws_account_id", ""),
                "deployment_type": deployment_type,
                "status": "rolling_back",
                "version": last_good_version,
                "trigger": "auto_rollback",
                "rollback_reason": f"Build failed for commit {failed_commit[:8]}: {error[:200]}",
                "rollback_target_id": last_good_id,
                "rollback_from_id": failed_deployment_id,
                "resources": resources,
                "created_at": datetime.utcnow().isoformat(),
            }

            db.collection("deployments").document(rollback_deployment_id).set(
                rollback_record
            )

            # Perform the actual rollback based on deployment type
            if deployment_type in ("ecs_app", "ecs_with_db"):
                await self._rollback_ecs(db, app_id, last_good, rollback_deployment_id)
            elif deployment_type == "static_site":
                # For static sites, the previous files are still in S3
                # unless they were overwritten. In most cases, the build failed
                # before uploading, so the old content is still live.
                print(f"  → Static site: previous content still live in S3")

            # Update rollback deployment status
            url = self._get_url_from_resources(resources) or last_good.get("url")

            db.collection("deployments").document(rollback_deployment_id).update(
                {
                    "status": "rolled_back",
                    "url": url,
                    "completed_at": datetime.utcnow().isoformat(),
                }
            )

            # Update the failed deployment with rollback info
            db.collection("deployments").document(failed_deployment_id).update(
                {
                    "rollback_deployment_id": rollback_deployment_id,
                    "rollback_target_version": last_good_version,
                }
            )

            # Update application to point back to last good deployment
            db.collection("applications").document(app_id).update(
                {
                    "last_deployment_id": rollback_deployment_id,
                    "deployment_status": "rolled_back",
                    "deployment_url": url,
                    "deployed_at": datetime.utcnow().isoformat(),
                }
            )

            print(f"  ✓ Rolled back to v{last_good_version}")

            # Notify user
            user_id = (
                app_data.get("createdByUserId")
                or app_data.get("userId")
                or app_data.get("user_id", "")
            )
            await self._notify_user(
                user_id,
                {
                    "type": "deployment_update",
                    "deployment_id": rollback_deployment_id,
                    "app_id": app_id,
                    "status": "rolled_back",
                    "version": last_good_version,
                    "message": (
                        f"Build failed for commit {failed_commit[:8]}. "
                        f"Automatically rolled back to v{last_good_version}."
                    ),
                },
            )

        except Exception as rollback_error:
            print(f"  ✗ Rollback failed: {str(rollback_error)}")
            import traceback

            traceback.print_exc()

            # Update rollback deployment status
            try:
                db.collection("deployments").document(rollback_deployment_id).update(
                    {
                        "status": "rollback_failed",
                        "error": str(rollback_error),
                        "failed_at": datetime.utcnow().isoformat(),
                    }
                )
            except Exception:
                pass

    async def _rollback_ecs(
        self,
        db,
        app_id: str,
        last_good_deployment: dict,
        rollback_deployment_id: str,
    ):
        """
        Roll back an ECS deployment by reverting to the previous task definition
        or commit-tagged image. This is more reliable than forceNewDeployment
        which may pull a broken :latest if the failed build overwrote it.
        """
        resources = last_good_deployment.get("resources", [])
        aws_account_id = last_good_deployment.get("aws_account_id", "")

        ecs_service = next(
            (r for r in resources if r.get("type") == "ecs_service"), None
        )
        ecs_cluster = next(
            (r for r in resources if r.get("type") == "ecs_cluster"), None
        )

        if not ecs_service or not ecs_cluster:
            print(
                f"  ⚠ ECS service/cluster not found in resources, skipping ECS rollback"
            )
            return

        from core.services.aws_account_service import AWSAccountService

        account_service = AWSAccountService()
        session = account_service.assume_user_account_role(aws_account_id)

        ecs_client = session.client("ecs")
        cluster_name = ecs_cluster.get("name")
        service_name = ecs_service.get("name")
        region = last_good_deployment.get("region", "us-east-1")

        # ── Strategy 1: Reuse immutable task definition from artifact contract ─
        artifact_contract = last_good_deployment.get("artifact_contract") or {}
        build_result = last_good_deployment.get("build_result", {})
        previous_task_def_arn = (
            artifact_contract.get("task_definition_arn")
            or last_good_deployment.get("task_definition_arn")
            or build_result.get("task_definition_arn")
        )

        if previous_task_def_arn:
            try:
                # Verify the task definition is still active
                td_desc = ecs_client.describe_task_definition(
                    taskDefinition=previous_task_def_arn,
                    include=["TAGS"],
                )
                if td_desc.get("taskDefinition", {}).get("status") != "INACTIVE":
                    print(
                        f"  → Rolling back to previous task definition: {previous_task_def_arn}"
                    )
                    ecs_client.update_service(
                        cluster=cluster_name,
                        service=service_name,
                        taskDefinition=previous_task_def_arn,
                        forceNewDeployment=True,
                    )
                    print(f"  ✓ ECS rollback using previous task definition")
                    return
                else:
                    print(
                        f"  ⚠ Previous task definition is INACTIVE, falling back to image rollback"
                    )
            except Exception as _e:
                print(f"  ⚠ Could not use previous task definition: {_e}")

        # ── Strategy 2: Rebuild task definition with immutable artifact image ─
        commit_sha = last_good_deployment.get("commit_sha", "")
        ecr_repo = next((r for r in resources if r.get("type") == "ecr"), None)
        contract_image_uri = artifact_contract.get(
            "image_uri"
        ) or last_good_deployment.get("image_uri", "")
        contract_image_tag = artifact_contract.get(
            "image_tag"
        ) or last_good_deployment.get("image_tag", "")
        contract_image_digest = artifact_contract.get(
            "image_digest"
        ) or last_good_deployment.get("image_digest", "")

        if ecr_repo and (contract_image_uri or contract_image_digest or commit_sha):
            short_hash = commit_sha[:7]
            repo_uri = ecr_repo.get("uri", "")
            rollback_image = contract_image_uri
            if contract_image_digest and repo_uri:
                rollback_image = f"{repo_uri}@{contract_image_digest}"
            elif not rollback_image and contract_image_tag and repo_uri:
                rollback_image = f"{repo_uri}:{contract_image_tag}"
            elif not rollback_image and short_hash and repo_uri:
                rollback_image = f"{repo_uri}:{short_hash}"
            ecr_client = session.client("ecr", region_name=region)
            image_missing = getattr(
                ecr_client.exceptions, "ImageNotFoundException", Exception
            )

            try:
                if contract_image_digest:
                    ecr_client.describe_images(
                        repositoryName=ecr_repo.get("name", f"opsynth-{app_id}"),
                        imageIds=[{"imageDigest": contract_image_digest}],
                    )
                else:
                    verify_tag = (contract_image_tag or short_hash or "").strip()
                    ecr_client.describe_images(
                        repositoryName=ecr_repo.get("name", f"opsynth-{app_id}"),
                        imageIds=[{"imageTag": verify_tag}],
                    )
                print(f"  → Rolling back to artifact image: {rollback_image}")

                # Get current task definition and swap image
                svc_desc = ecs_client.describe_services(
                    cluster=cluster_name, services=[service_name]
                )
                current_td_arn = svc_desc["services"][0]["taskDefinition"]
                task_def = ecs_client.describe_task_definition(
                    taskDefinition=current_td_arn
                )["taskDefinition"]

                container_defs = task_def["containerDefinitions"]
                for container in container_defs:
                    if container.get("name") == "app":
                        container["image"] = rollback_image

                new_td = {
                    "family": task_def["family"],
                    "networkMode": task_def.get("networkMode", "awsvpc"),
                    "requiresCompatibilities": task_def.get(
                        "requiresCompatibilities", ["FARGATE"]
                    ),
                    "cpu": task_def.get("cpu", "256"),
                    "memory": task_def.get("memory", "512"),
                    "executionRoleArn": task_def.get("executionRoleArn"),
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
                new_td = {k: v for k, v in new_td.items() if v is not None}

                result = ecs_client.register_task_definition(**new_td)
                rollback_td_arn = result["taskDefinition"]["taskDefinitionArn"]

                ecs_client.update_service(
                    cluster=cluster_name,
                    service=service_name,
                    taskDefinition=rollback_td_arn,
                    forceNewDeployment=True,
                )
                print(f"  ✓ ECS rollback using stored artifact image")
                return
            except image_missing:
                print(f"  ⚠ Stored rollback image not found in ECR")
            except Exception as _e:
                print(f"  ⚠ Image rollback failed: {_e}")

        # ── Strategy 3: Fallback to forceNewDeployment ──────────────────────
        print(f"  → Fallback: forcing ECS redeployment with current :latest")
        ecs_client.update_service(
            cluster=cluster_name,
            service=service_name,
            forceNewDeployment=True,
        )
        print(f"  ✓ ECS service rollback triggered (fallback)")

    async def _get_last_successful_deployment(self, db, app_id: str) -> Optional[dict]:
        """
        Find the most recent successful deployment for an application.
        Uses in-memory filtering to avoid requiring composite Firestore indexes.
        """
        deployments_ref = db.collection("deployments")

        # Simple query: get all deployments for this app
        # Then filter and sort in memory (avoids needing composite index)
        try:
            query = deployments_ref.where("app_id", "==", app_id)
            all_deps = []
            for doc in query.stream():
                d = doc.to_dict()
                if d.get("status") in ("succeeded", "success", "completed"):
                    all_deps.append({"deployment_id": doc.id, **d})

            if not all_deps:
                print(f"  ⚠ No successful deployments found for app {app_id}")
                return None

            # Sort by created_at descending
            all_deps.sort(key=lambda x: x.get("created_at", ""), reverse=True)
            print(f"  ✓ Found {len(all_deps)} successful deployment(s), using latest")
            return all_deps[0]
        except Exception as e:
            print(f"  ✗ Error querying deployments: {e}")
            import traceback

            traceback.print_exc()
            return None

    def _get_url_from_resources(self, resources: List[Dict[str, Any]]) -> Optional[str]:
        """Extract the deployment URL from provisioned resources."""
        alb = next((r for r in resources if r.get("type") == "alb"), None)
        cloudfront = next((r for r in resources if r.get("type") == "cloudfront"), None)

        if alb:
            return f"http://{alb.get('dns_name', '')}"
        elif cloudfront:
            return f"https://{cloudfront.get('dns_name', '')}"
        return None

    async def _notify_user(self, user_id: str, message: dict):
        """
        Send a WebSocket notification to the user about deployment status.
        Uses broadcast_status which sends to all connected clients for this deployment.
        """
        try:
            from core.websocket_manager import websocket_manager

            deployment_id = message.get("deployment_id", "")
            status = message.get("status", "")

            # broadcast_status sends to all tenants if no tenant_id
            await websocket_manager.broadcast_status(
                deployment_id=deployment_id,
                status=status,
                progress=100 if status in ("succeeded", "rolled_back") else 0,
                current_step=message.get("message", ""),
                additional_data=message,
            )
        except Exception as e:
            print(f"  ⚠ WebSocket notification failed: {e}")
