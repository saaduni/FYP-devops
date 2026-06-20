"""Shared deployment background job runner."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

# Progress milestones per agent so the bar advances meaningfully
_AGENT_PROGRESS: dict[str, int] = {
    "deployment_planner": 5,
    "security_agent": 15,
    "cost_optimizer": 25,
    "approval_gate": 30,
    "infrastructure_agent": 45,
    "build_agent": 70,
    "monitoring_agent": 90,
}


def _get_redis_client():
    """Get a synchronous Redis client for publishing from Celery workers."""
    try:
        import redis

        redis_url = os.getenv("REDIS_URL")
        client = (
            redis.from_url(redis_url, decode_responses=True)
            if redis_url
            else redis.Redis(
                host=os.getenv("REDIS_HOST", "localhost"),
                port=int(os.getenv("REDIS_PORT", "6379")),
                db=int(os.getenv("REDIS_DB", "0")),
                password=os.getenv("REDIS_PASSWORD"),
                decode_responses=True,
            )
        )
        # Verify connection
        client.ping()
        logger.info("✓ Redis client ready for deployment broadcasts")
        return client
    except Exception as e:
        logger.warning("Redis unavailable for deployment broadcast: %s", e)
        return None


async def run_deployment_pipeline_job(
    *,
    user_id: str,
    deployment_id: str,
    app_id: str,
    deployment_type: str,
    instance_type: str,
    db_instance_type: str,
    region: str,
    selected_component: Optional[str] = None,
    pre_approved: bool = False,
    build_command: Optional[str] = None,
    start_command: Optional[str] = None,
    port: Optional[int] = None,
    health_check_path: Optional[str] = None,
    base_path: Optional[str] = None,
    env_vars: Optional[dict] = None,
    resources: Optional[dict] = None,
) -> None:
    """Run the deployment pipeline and emit progress through existing channels."""
    from core.database.firebase import initialize_store
    from core.services.deployment_service import DeploymentService

    db = initialize_store()
    user_doc = db.collection("users").document(user_id).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}
    tenant_id = user_data.get("tenant_id") or user_id
    deployment_service = DeploymentService()
    deployment_config = {
        "type": deployment_type,
        "instance_type": instance_type,
        "db_instance_type": db_instance_type,
        "region": region,
        "build_command": build_command,
        "start_command": start_command,
        "port": port,
        "health_check_path": health_check_path,
        "base_path": base_path,
        "env_vars": env_vars,
        "resources": resources,
    }

    # Track progress so it only moves forward
    _progress_state = {"value": 0}

    def _advance_progress(agent: str, agent_status: str) -> int:
        base = _AGENT_PROGRESS.get(agent, _progress_state["value"])
        # On error/complete statuses bump slightly so bar reflects activity
        if agent_status in ("error", "failed"):
            pct = _progress_state["value"]
        elif agent_status == "complete":
            pct = min(base + 10, 95)
        else:
            pct = max(base, _progress_state["value"])
        _progress_state["value"] = pct
        return pct

    # Try Redis LIST for cross-process messaging, fall back to in-process
    _redis_client = _get_redis_client()

    async def _broadcast(message: dict):
        """Fire-and-forget broadcast via Redis LIST (cross-process) or in-process fallback."""
        # Try Redis LIST (works from Celery worker → API server WebSocket handler)
        if _redis_client:
            try:
                list_key = f"deployment:{deployment_id}:messages"
                _redis_client.rpush(list_key, json.dumps(message))
                # Set TTL so stale lists auto-expire (1 hour)
                _redis_client.expire(list_key, 3600)
                logger.info(
                    "📡 Redis rpush to '%s' (msg type=%s)",
                    list_key,
                    message.get("type"),
                )
                return
            except Exception as e:
                logger.warning("Redis rpush failed: %s — falling back to in-process", e)
        # Fallback: in-process broadcast (only works if running in same process as API)
        try:
            from core.websocket_manager import websocket_manager

            await websocket_manager.broadcast_to_tenant(
                tenant_id=tenant_id,
                deployment_id=deployment_id,
                message=message,
            )
            logger.info(
                "📡 In-process broadcast sent (msg type=%s)", message.get("type")
            )
        except Exception as e:
            logger.warning("In-process broadcast also failed: %s", e)

    async def _broadcast_app(message: dict):
        if _redis_client:
            try:
                list_key = f"app:{app_id}:messages"
                _redis_client.rpush(list_key, json.dumps(message))
                _redis_client.expire(list_key, 3600)
                logger.info(
                    "📡 Redis rpush to '%s' (msg type=%s)",
                    list_key,
                    message.get("type"),
                )
                return
            except Exception as e:
                logger.warning(
                    "Redis app rpush failed: %s — falling back to in-process", e
                )
        try:
            from core.websocket_manager import websocket_manager

            await websocket_manager.broadcast_to_app(
                tenant_id=tenant_id,
                app_id=app_id,
                message=message,
            )
        except Exception as e:
            logger.warning("In-process app broadcast also failed: %s", e)

    async def status_callback(agent: str, agent_status: str, message: str):
        valid_status = {
            "error": "failed",
            "failed": "failed",
            "complete": "completed",
        }.get(agent_status, "in_progress")

        progress = _advance_progress(agent, agent_status)

        # Persist event to Firestore
        try:
            db.collection("deployments").document(deployment_id).collection(
                "events"
            ).add(
                {
                    "timestamp": datetime.utcnow().isoformat(),
                    "agent": agent,
                    "agent_status": agent_status,
                    "level": "ERROR" if agent_status in ("error", "failed") else "INFO",
                    "message": f"[{agent}] {message}",
                    "progress": progress,
                }
            )
        except Exception:
            pass

        timestamp = datetime.utcnow().isoformat()
        additional_data = {"agent": agent, "agent_status": agent_status}

        # Broadcast status_update so the progress bar and current_step update
        await _broadcast(
            {
                "type": "status_update",
                "deployment_id": deployment_id,
                "status": valid_status,
                "progress": progress,
                "current_step": message,
                "timestamp": timestamp,
                "additional_data": additional_data,
            }
        )
        await _broadcast_app(
            {
                "type": "app_status_update",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": valid_status,
                "progress": progress,
                "current_step": message,
                "timestamp": timestamp,
                "additional_data": additional_data,
            }
        )

        # If the message looks like a raw shell/build log line, also emit it as a
        # dedicated "log" message so the LogViewer renders it verbatim.
        is_build_line = (
            message.startswith("[BUILD]")
            or message.startswith("[DOCKER]")
            or message.startswith("[NPM]")
            or message.startswith("[AWS]")
            or message.startswith("[RUN]")
            or message.startswith("CodeBuild:")
            or "npm " in message.lower()
            or "docker " in message.lower()
            or "\n" in message  # multi-line shell output
        )
        if is_build_line:
            for line in message.splitlines():
                line = line.strip()
                if line:
                    await _broadcast(
                        {
                            "type": "log",
                            "deployment_id": deployment_id,
                            "message": line,
                            "timestamp": datetime.utcnow().isoformat(),
                        }
                    )

    try:
        await _broadcast_app(
            {
                "type": "app_deployment_started",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "pending",
                "progress": 0,
                "current_step": "Deployment queued",
                "timestamp": datetime.utcnow().isoformat(),
            }
        )
        await asyncio.sleep(2)
        deployment_record = await deployment_service.deploy_application(
            user_id=user_id,
            app_id=app_id,
            deployment_config=deployment_config,
            status_callback=status_callback,
            selected_component=selected_component,
            deployment_id=deployment_id,
            pre_approved=pre_approved,
        )

        # Check if deployment was paused for approval or failed
        result_status = deployment_record.get("status", "succeeded")
        result_approval = deployment_record.get("approval_status")

        if result_approval == "pending_approval" or result_status == "pending_approval":
            # Deployment paused — do NOT broadcast completed
            pending_message = {
                "type": "status_update",
                "deployment_id": deployment_id,
                "status": "pending_approval",
                "agent": "approval_gate",
                "agent_status": "pending_approval",
                "progress": 40,
                "current_step": deployment_record.get(
                    "approval_reason", "Cost threshold exceeded — approval required"
                ),
                "timestamp": datetime.utcnow().isoformat(),
                "additional_data": {
                    "agent": "approval_gate",
                    "agent_status": "pending_approval",
                    "cost_estimate": deployment_record.get("cost_estimate"),
                },
            }
            await _broadcast(pending_message)
            await _broadcast_app(
                {
                    "type": "app_status_update",
                    "app_id": app_id,
                    "deployment_id": deployment_id,
                    "status": "pending_approval",
                    "progress": 40,
                    "current_step": pending_message["current_step"],
                    "timestamp": pending_message["timestamp"],
                    "additional_data": pending_message["additional_data"],
                }
            )
            return deployment_record  # Don't raise, don't broadcast completed

        if result_status == "failed":
            # Deployment failed — broadcast error
            error_message = deployment_record.get("errorDetails", "Deployment failed")
            timestamp = datetime.utcnow().isoformat()
            await _broadcast(
                {
                    "type": "error",
                    "deployment_id": deployment_id,
                    "error_code": "DEPLOYMENT_FAILED",
                    "error_message": error_message,
                    "timestamp": timestamp,
                }
            )
            await _broadcast_app(
                {
                    "type": "app_deployment_completed",
                    "app_id": app_id,
                    "deployment_id": deployment_id,
                    "status": "failed",
                    "success": False,
                    "progress": 100,
                    "current_step": error_message,
                    "timestamp": timestamp,
                }
            )
            return deployment_record

        url = deployment_record.get("url", "")
        try:
            from core.services.github_webhook_installer import auto_install_webhook

            await auto_install_webhook(app_id=app_id, user_id=user_id)
        except Exception:
            pass

        completion_timestamp = datetime.utcnow().isoformat()
        completion_message = f"Deployment completed! URL: {url}"
        await _broadcast(
            {
                "type": "status_update",
                "deployment_id": deployment_id,
                "status": "completed",
                "progress": 100,
                "current_step": completion_message,
                "timestamp": completion_timestamp,
                "additional_data": {"url": url},
            }
        )
        await _broadcast_app(
            {
                "type": "app_deployment_completed",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "completed",
                "success": True,
                "progress": 100,
                "current_step": completion_message,
                "timestamp": completion_timestamp,
                "additional_data": {"url": url},
            }
        )
    except Exception as exc:
        error_message = f"Deployment failed: {str(exc)[:200]}"
        timestamp = datetime.utcnow().isoformat()
        await _broadcast(
            {
                "type": "error",
                "deployment_id": deployment_id,
                "error_code": "DEPLOYMENT_FAILED",
                "error_message": error_message,
                "timestamp": timestamp,
            }
        )
        await _broadcast_app(
            {
                "type": "app_deployment_completed",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "failed",
                "success": False,
                "progress": 100,
                "current_step": error_message,
                "timestamp": timestamp,
            }
        )
        raise


async def run_fullstack_deployment_job(
    *,
    user_id: str,
    deployment_id: str,
    app_id: str,
    component_ids: list[str],
    deployment_type: str,
    instance_type: str,
    db_instance_type: str,
    region: str,
    pre_approved: bool = False,
    build_command: Optional[str] = None,
    start_command: Optional[str] = None,
    port: Optional[int] = None,
    health_check_path: Optional[str] = None,
    base_path: Optional[str] = None,
    env_vars: Optional[dict] = None,
    resources: Optional[dict] = None,
) -> None:
    """Run the full-stack deployment pipeline in a worker-friendly context."""
    from core.database.firebase import initialize_store
    from core.services.deployment_service import DeploymentService

    db = initialize_store()
    user_doc = db.collection("users").document(user_id).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}
    tenant_id = user_data.get("tenant_id") or user_id
    deployment_service = DeploymentService()
    deployment_config = {
        "type": deployment_type,
        "instance_type": instance_type,
        "db_instance_type": db_instance_type,
        "region": region,
        "build_command": build_command,
        "start_command": start_command,
        "port": port,
        "health_check_path": health_check_path,
        "base_path": base_path,
        "env_vars": env_vars,
        "resources": resources,
    }

    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise ValueError(f"Application not found: {app_id}")

    app_data = app_doc.to_dict()
    components = app_data.get("components", [])
    if not components and app_data.get("codeAnalysis"):
        from core.services.repo_classifier import RepoClassifier

        classification = RepoClassifier.classify_from_analysis(app_data["codeAnalysis"])
        components = [c.to_dict() for c in classification.components]
        db.collection("applications").document(app_id).update(
            {
                "components": components,
                "repo_mode": classification.repo_mode.value,
            }
        )

    if component_ids:
        components = [c for c in components if c.get("id") in component_ids]

    if not components:
        raise ValueError("No components found for full-stack deployment.")

    _progress_state = {"value": 0}
    _redis_client = _get_redis_client()

    async def _broadcast(message: dict):
        if _redis_client:
            try:
                list_key = f"deployment:{deployment_id}:messages"
                _redis_client.rpush(list_key, json.dumps(message))
                _redis_client.expire(list_key, 3600)
                logger.info(
                    "📡 Redis rpush to '%s' (msg type=%s)",
                    list_key,
                    message.get("type"),
                )
                return
            except Exception as e:
                logger.warning("Redis rpush failed: %s — falling back to in-process", e)
        try:
            from core.websocket_manager import websocket_manager

            await websocket_manager.broadcast_to_tenant(
                tenant_id=tenant_id,
                deployment_id=deployment_id,
                message=message,
            )
        except Exception as e:
            logger.warning("Fullstack in-process broadcast failed: %s", e)

    async def _broadcast_app(message: dict):
        if _redis_client:
            try:
                list_key = f"app:{app_id}:messages"
                _redis_client.rpush(list_key, json.dumps(message))
                _redis_client.expire(list_key, 3600)
                logger.info(
                    "📡 Redis rpush to '%s' (msg type=%s)",
                    list_key,
                    message.get("type"),
                )
                return
            except Exception as e:
                logger.warning(
                    "Redis app rpush failed: %s — falling back to in-process", e
                )
        try:
            from core.websocket_manager import websocket_manager

            await websocket_manager.broadcast_to_app(
                tenant_id=tenant_id,
                app_id=app_id,
                message=message,
            )
        except Exception as e:
            logger.warning("Fullstack in-process app broadcast failed: %s", e)

    async def status_callback(agent: str, agent_status: str, message: str):
        progress_map = {
            "deployment_planner": 15,
            "security_agent": 25,
            "cost_optimizer": 35,
            "approval_gate": 40,
            "infrastructure_agent": 60,
            "build_agent": 80,
            "monitoring_agent": 90,
            "fullstack_orchestrator": _progress_state["value"],
        }
        if agent_status in ("failed", "error"):
            progress = _progress_state["value"]
        elif agent_status in ("complete", "completed"):
            progress = 100
        else:
            progress = max(
                progress_map.get(agent, _progress_state["value"]),
                _progress_state["value"],
            )
        _progress_state["value"] = progress

        timestamp = datetime.utcnow().isoformat()
        additional_data = {"agent": agent, "agent_status": agent_status}

        await _broadcast(
            {
                "type": "status_update",
                "agent": agent,
                "agent_status": agent_status,
                "stage": agent_status,
                "message": message,
                "current_step": message,
                "progress": progress,
                "timestamp": timestamp,
                "deployment_mode": "fullstack_bundle",
                "additional_data": additional_data,
            }
        )
        await _broadcast_app(
            {
                "type": "app_status_update",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": agent_status,
                "progress": progress,
                "current_step": message,
                "timestamp": timestamp,
                "deployment_mode": "fullstack_bundle",
                "additional_data": additional_data,
            }
        )

    try:
        await _broadcast_app(
            {
                "type": "app_deployment_started",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "pending",
                "progress": 0,
                "current_step": "Deployment queued",
                "timestamp": datetime.utcnow().isoformat(),
                "deployment_mode": "fullstack_bundle",
            }
        )
        result = await deployment_service.deploy_fullstack(
            user_id=user_id,
            app_id=app_id,
            components=components,
            deployment_config=deployment_config,
            status_callback=status_callback,
            deployment_id=deployment_id,
            pre_approved=pre_approved,
        )

        result_status = result.get("status", "")
        if result_status in ("already_in_progress", "pending_approval"):
            wait_message = {
                "type": "status_update",
                "agent": "fullstack_orchestrator",
                "agent_status": result_status,
                "stage": result_status,
                "message": result.get("message", "Full-stack deployment is waiting."),
                "current_step": result.get(
                    "message", "Full-stack deployment is waiting."
                ),
                "progress": _progress_state["value"],
                "timestamp": datetime.utcnow().isoformat(),
                "deployment_mode": "fullstack_bundle",
                "additional_data": result,
            }
            await _broadcast(wait_message)
            await _broadcast_app(
                {
                    "type": "app_status_update",
                    "app_id": app_id,
                    "deployment_id": deployment_id,
                    "status": result_status,
                    "progress": _progress_state["value"],
                    "current_step": wait_message["current_step"],
                    "timestamp": wait_message["timestamp"],
                    "deployment_mode": "fullstack_bundle",
                    "additional_data": result,
                }
            )
            return

        if result_status in ("failed", "partial"):
            terminal_message = result.get(
                "error", "Full-stack deployment did not fully succeed."
            )
            terminal_timestamp = datetime.utcnow().isoformat()
            await _broadcast(
                {
                    "type": "error" if result_status == "failed" else "status_update",
                    "deployment_id": deployment_id,
                    "status": "failed" if result_status == "failed" else "partial",
                    "agent": "fullstack_orchestrator",
                    "agent_status": result_status,
                    "current_step": terminal_message,
                    "message": terminal_message,
                    "progress": _progress_state["value"],
                    "timestamp": terminal_timestamp,
                    "deployment_mode": "fullstack_bundle",
                    "additional_data": result,
                }
            )
            await _broadcast_app(
                {
                    "type": "app_deployment_completed",
                    "app_id": app_id,
                    "deployment_id": deployment_id,
                    "status": "failed" if result_status == "failed" else "partial",
                    "success": False,
                    "progress": 100,
                    "current_step": terminal_message,
                    "timestamp": terminal_timestamp,
                    "deployment_mode": "fullstack_bundle",
                    "additional_data": result,
                }
            )
            return

        completion_timestamp = datetime.utcnow().isoformat()
        await _broadcast(
            {
                "type": "status_update",
                "deployment_id": deployment_id,
                "status": "completed",
                "agent": "fullstack_orchestrator",
                "agent_status": "completed",
                "progress": 100,
                "current_step": "Full-stack deployment completed successfully.",
                "message": "Full-stack deployment completed successfully.",
                "timestamp": completion_timestamp,
                "deployment_mode": "fullstack_bundle",
                "additional_data": result,
            }
        )
        await _broadcast_app(
            {
                "type": "app_deployment_completed",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "completed",
                "success": True,
                "progress": 100,
                "current_step": "Full-stack deployment completed successfully.",
                "timestamp": completion_timestamp,
                "deployment_mode": "fullstack_bundle",
                "additional_data": result,
            }
        )
    except Exception as exc:
        error_message = f"Full-stack deployment failed: {str(exc)[:200]}"
        timestamp = datetime.utcnow().isoformat()
        await _broadcast(
            {
                "type": "error",
                "deployment_id": deployment_id,
                "error_code": "FULLSTACK_DEPLOYMENT_FAILED",
                "error_message": error_message,
                "timestamp": timestamp,
                "deployment_mode": "fullstack_bundle",
            }
        )
        await _broadcast_app(
            {
                "type": "app_deployment_completed",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "failed",
                "success": False,
                "progress": 100,
                "current_step": error_message,
                "timestamp": timestamp,
                "deployment_mode": "fullstack_bundle",
            }
        )
        raise


async def run_env_vars_redeploy_job(
    *,
    user_id: str,
    app_id: str,
    deployment_id: str,
    last_deployment_id: str,
) -> None:
    """Run the fast env-var-only redeploy in a worker-friendly context."""
    from core.database.firebase import initialize_store
    from core.services.redeploy_service import RedeployService

    db = initialize_store()
    user_doc = db.collection("users").document(user_id).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}
    tenant_id = user_data.get("tenant_id") or user_id
    _redis_client = _get_redis_client()

    async def _broadcast(list_key: str, message: dict):
        if _redis_client:
            try:
                _redis_client.rpush(list_key, json.dumps(message))
                _redis_client.expire(list_key, 3600)
                return
            except Exception as exc:
                logger.warning("Redis rpush failed for env redeploy: %s", exc)

        try:
            from core.websocket_manager import websocket_manager

            if list_key.startswith("app:"):
                await websocket_manager.broadcast_to_app(
                    tenant_id=tenant_id,
                    app_id=app_id,
                    message=message,
                )
            else:
                await websocket_manager.broadcast_to_tenant(
                    tenant_id=tenant_id,
                    deployment_id=deployment_id,
                    message=message,
                )
        except Exception as exc:
            logger.warning("In-process env redeploy broadcast failed: %s", exc)

    async def _broadcast_deployment(message: dict):
        await _broadcast(f"deployment:{deployment_id}:messages", message)

    async def _broadcast_app(message: dict):
        await _broadcast(f"app:{app_id}:messages", message)

    async def status_callback(agent: str, agent_status: str, message: str):
        deployment_status = {
            "error": "failed",
            "failed": "failed",
            "complete": "completed",
            "completed": "completed",
            "succeeded": "succeeded",
            "stabilized": "redeploying_env",
            "redeploying_env": "redeploying_env",
            "stabilizing": "redeploying_env",
        }.get(agent_status, "in_progress")
        progress = {
            "redeploying_env": 20,
            "stabilizing": 80,
            "stabilized": 90,
            "succeeded": 100,
            "completed": 100,
            "failed": 100,
            "error": 100,
        }.get(agent_status, 50)
        timestamp = datetime.utcnow().isoformat()
        additional_data = {
            "agent": agent,
            "agent_status": agent_status,
            "trigger": "env_vars_update",
        }

        try:
            db.collection("deployments").document(deployment_id).collection(
                "events"
            ).add(
                {
                    "timestamp": timestamp,
                    "agent": agent,
                    "agent_status": agent_status,
                    "level": "ERROR" if deployment_status == "failed" else "INFO",
                    "message": f"[{agent}] {message}",
                    "progress": progress,
                }
            )
        except Exception:
            pass

        await _broadcast_deployment(
            {
                "type": "status_update",
                "deployment_id": deployment_id,
                "status": deployment_status,
                "progress": progress,
                "current_step": message,
                "timestamp": timestamp,
                "additional_data": additional_data,
            }
        )
        await _broadcast_app(
            {
                "type": "app_status_update",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": deployment_status,
                "progress": progress,
                "current_step": message,
                "timestamp": timestamp,
                "additional_data": additional_data,
            }
        )

        if deployment_status in ("succeeded", "completed", "failed"):
            await _broadcast_app(
                {
                    "type": "app_deployment_completed",
                    "app_id": app_id,
                    "deployment_id": deployment_id,
                    "status": deployment_status,
                    "progress": 100 if deployment_status != "failed" else 0,
                    "current_step": message,
                    "success": deployment_status != "failed",
                    "timestamp": timestamp,
                    "additional_data": additional_data,
                }
            )

    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise ValueError(f"Application not found: {app_id}")

    last_deployment_doc = (
        db.collection("deployments").document(last_deployment_id).get()
    )
    if not last_deployment_doc.exists:
        raise ValueError(f"Previous deployment not found: {last_deployment_id}")

    app_data = app_doc.to_dict() or {}
    last_deployment = last_deployment_doc.to_dict() or {}
    last_deployment.setdefault("deployment_id", last_deployment_id)

    start_timestamp = datetime.utcnow().isoformat()
    await _broadcast_app(
        {
            "type": "app_deployment_started",
            "app_id": app_id,
            "deployment_id": deployment_id,
            "status": "pending",
            "progress": 0,
            "current_step": "Environment-variable redeployment queued",
            "trigger": "env_vars_update",
            "timestamp": start_timestamp,
        }
    )

    redeploy_service = RedeployService()
    try:
        await redeploy_service.redeploy_env_vars_only(
            user_id=user_id,
            app_id=app_id,
            app_data=app_data,
            deployment_id=deployment_id,
            last_deployment=last_deployment,
            status_callback=status_callback,
        )
    except Exception as exc:
        error_message = f"Environment-variable redeploy failed: {str(exc)[:200]}"
        timestamp = datetime.utcnow().isoformat()
        await _broadcast_deployment(
            {
                "type": "error",
                "deployment_id": deployment_id,
                "error_code": "ENV_REDEPLOY_FAILED",
                "error_message": error_message,
                "timestamp": timestamp,
            }
        )
        await _broadcast_app(
            {
                "type": "app_deployment_completed",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "failed",
                "success": False,
                "progress": 0,
                "current_step": error_message,
                "timestamp": timestamp,
                "additional_data": {"trigger": "env_vars_update"},
            }
        )
        raise


async def run_env_vars_full_redeploy_job(
    *,
    user_id: str,
    app_id: str,
    deployment_id: str,
    last_deployment_id: str,
    selected_component: Optional[str] = None,
) -> None:
    """
    Full-pipeline env-var redeploy dispatched through Celery.

    Used when an env-var change touched a build-time-inlined var, so
    the running artifact must be rebuilt with the new values baked in.
    This runs the same `deployment_service.deploy_application` as a
    fresh deploy — but it picks up the current env vars from Firestore
    and reuses the last deployment's branch / commit / region / type.
    """
    from core.database.firebase import initialize_store
    from core.services.deployment_service import DeploymentService

    db = initialize_store()
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise ValueError(f"Application not found: {app_id}")
    app_data = app_doc.to_dict() or {}

    last_deployment_doc = (
        db.collection("deployments").document(last_deployment_id).get()
    )
    if not last_deployment_doc.exists:
        raise ValueError(f"Previous deployment not found: {last_deployment_id}")
    last_deployment = last_deployment_doc.to_dict() or {}
    last_deployment.setdefault("deployment_id", last_deployment_id)

    user_doc = db.collection("users").document(user_id).get()
    user_data = user_doc.to_dict() if user_doc.exists else {}
    tenant_id = user_data.get("tenant_id") or user_id

    component = (
        selected_component
        or last_deployment.get("selected_component")
        or last_deployment.get("config", {}).get("selected_component")
        or app_data.get("selected_component")
        or ""
    )

    deployment_type = app_data.get("deployment_type") or last_deployment.get(
        "deployment_type", "ecs_app"
    )

    env_port = None
    for env_var in app_data.get("environment_variables", []) or []:
        if env_var.get("key") == "PORT":
            try:
                parsed_port = int(str(env_var.get("value", "")).strip())
                if 1 <= parsed_port <= 65535:
                    env_port = parsed_port
            except (TypeError, ValueError):
                logger.warning(
                    "Ignoring invalid PORT env var for app %s: %r",
                    app_id,
                    env_var.get("value"),
                )
            break

    deployed_commit_sha = (
        last_deployment.get("commit_sha")
        or last_deployment.get("commitSha")
        or last_deployment.get("build_result", {}).get("commit_hash")
        or app_data.get("last_commit_sha")
        or app_data.get("lastCommitSha")
        or (app_data.get("last_successful_dockerfile") or {}).get("commit_sha")
        or ""
    )
    if app_data.get("sourceType", "github") == "github" and not deployed_commit_sha:
        raise ValueError(
            "Cannot env-redeploy the current deployment because its source commit is unknown. "
            "Run a code/full deployment once so the deployed commit can be recorded."
        )

    deployment_config = {
        "branch": last_deployment.get("branch", "main"),
        "commit_sha": deployed_commit_sha,
        "trigger": "env_vars_update_full",
        "deployment_type": deployment_type,
        "region": last_deployment.get("region", "us-east-1"),
        "force_env_refresh": True,
        # Critical: bypass the "ECR image already exists" cache so the
        # build agent actually re-bakes the new env vars into a fresh
        # Docker image. Without this, the build is skipped and the
        # running container keeps the OLD build-time-inlined env values.
        "force_rebuild": True,
    }
    if env_port:
        deployment_config["port"] = env_port
    if component:
        deployment_config["selected_component"] = component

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
                "current_step": "Full-pipeline redeploy (build-time vars changed)...",
                "trigger": "env_vars_update_full",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
    except Exception as exc:
        print(f"⚠ Could not broadcast full-redeploy start: {exc}")

    deployment_service = DeploymentService()
    await deployment_service.deploy_application(
        user_id=user_id,
        app_id=app_id,
        deployment_config=deployment_config,
        selected_component=component or None,
        deployment_id=deployment_id,
    )


async def run_env_vars_rebuild_job(
    *,
    user_id: str,
    app_id: str,
    deployment_id: str,
    last_deployment_id: str,
    env_var_changes: Optional[dict] = None,
) -> None:
    """
    Per-type fast env-var rebuild dispatched through Celery.

    Used when build-time-inlined env vars changed and we have a
    cached Dockerfile at the same commit SHA — the build agent can
    be skipped, the cached Dockerfile is post-processed in-place to
    inject the new ARG/ENV values, and only the affected deployment
    target is rebuilt (ECS service, Lambda version, EC2 image, etc.).

    Same URL is preserved; no dead resources. Same in-place rollback
    guarantees as `run_env_vars_full_redeploy_job`.

    Falls back to `run_env_vars_full_redeploy_job` if the fast path
    cannot proceed (Dockerfile cache miss, new commit SHA, unsupported
    deployment type).
    """
    from core.database.firebase import initialize_store
    from core.services.redeploy_service import (
        RedeployService,
        _RebuildFallbackRequired,
    )

    db = initialize_store()
    app_doc = db.collection("applications").document(app_id).get()
    if not app_doc.exists:
        raise ValueError(f"Application not found: {app_id}")
    app_data = app_doc.to_dict() or {}

    last_deployment_doc = (
        db.collection("deployments").document(last_deployment_id).get()
    )
    if not last_deployment_doc.exists:
        raise ValueError(f"Previous deployment not found: {last_deployment_id}")
    last_deployment = last_deployment_doc.to_dict() or {}
    last_deployment.setdefault("deployment_id", last_deployment_id)

    deployment_type = app_data.get("deployment_type") or last_deployment.get(
        "deployment_type", "ecs_app"
    )

    logger.info(
        "Env-var rebuild starting: app=%s type=%s deployment=%s",
        app_id,
        deployment_type,
        deployment_id,
    )

    try:
        from core.websocket_manager import websocket_manager

        await websocket_manager.emit_app_message(
            tenant_id=app_data.get("tenant_id") or user_id,
            app_id=app_id,
            message={
                "type": "app_deployment_started",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "pending",
                "progress": 0,
                "current_step": f"Rebuilding ({deployment_type}) with new env vars...",
                "trigger": "env_vars_update_rebuild",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
    except Exception as exc:
        logger.warning("Could not broadcast rebuild start: %s", exc)

    _redis_client = _get_redis_client()
    tenant_id = app_data.get("tenant_id") or user_id
    _progress_state = {"value": 0}

    async def _broadcast(message: dict):
        if _redis_client:
            try:
                list_key = f"deployment:{deployment_id}:messages"
                _redis_client.rpush(list_key, json.dumps(message))
                _redis_client.expire(list_key, 3600)
                return
            except Exception:
                pass
        try:
            from core.websocket_manager import websocket_manager
            await websocket_manager.broadcast_to_tenant(
                tenant_id=tenant_id,
                deployment_id=deployment_id,
                message=message,
            )
        except Exception:
            pass

    async def _broadcast_app(message: dict):
        if _redis_client:
            try:
                list_key = f"app:{app_id}:messages"
                _redis_client.rpush(list_key, json.dumps(message))
                _redis_client.expire(list_key, 3600)
                return
            except Exception:
                pass
        try:
            from core.websocket_manager import websocket_manager
            await websocket_manager.broadcast_to_app(
                tenant_id=tenant_id,
                app_id=app_id,
                message=message,
            )
        except Exception:
            pass

    async def status_callback(agent: str, agent_status: str, message: str):
        valid_status = {
            "error": "failed",
            "failed": "failed",
            "complete": "completed",
        }.get(agent_status, "in_progress")

        base = _progress_state["value"]
        if agent_status in ("error", "failed"):
            pct = base
        elif agent_status == "complete":
            pct = min(base + 10, 95)
        else:
            pct = min(base + 2, 95)
        _progress_state["value"] = pct

        try:
            db.collection("deployments").document(deployment_id).collection(
                "events"
            ).add(
                {
                    "timestamp": datetime.utcnow().isoformat(),
                    "agent": agent,
                    "agent_status": agent_status,
                    "level": "ERROR" if agent_status in ("error", "failed") else "INFO",
                    "message": f"[{agent}] {message}",
                    "progress": pct,
                }
            )
        except Exception:
            pass

        timestamp = datetime.utcnow().isoformat()
        additional_data = {"agent": agent, "agent_status": agent_status}

        await _broadcast({
            "type": "status_update",
            "deployment_id": deployment_id,
            "status": valid_status,
            "progress": pct,
            "current_step": message,
            "timestamp": timestamp,
            "additional_data": additional_data,
        })
        await _broadcast_app({
            "type": "app_status_update",
            "app_id": app_id,
            "deployment_id": deployment_id,
            "status": valid_status,
            "progress": pct,
            "current_step": message,
            "timestamp": timestamp,
            "additional_data": additional_data,
        })

        is_build_line = (
            message.startswith("[BUILD]")
            or message.startswith("[DOCKER]")
            or message.startswith("[NPM]")
            or message.startswith("[AWS]")
            or message.startswith("[RUN]")
            or message.startswith("CodeBuild:")
            or "npm " in message.lower()
            or "docker " in message.lower()
            or "\n" in message
        )
        if is_build_line:
            for line in message.splitlines():
                line = line.strip()
                if line:
                    await _broadcast({
                        "type": "log",
                        "deployment_id": deployment_id,
                        "message": line,
                        "timestamp": datetime.utcnow().isoformat(),
                    })

    redeploy = RedeployService()
    try:
        await redeploy.rebuild_for_env_vars(
            app_id=app_id,
            user_id=user_id,
            app_data=app_data,
            deployment_id=deployment_id,
            last_deployment=last_deployment,
            env_var_changes=env_var_changes or {},
            status_callback=status_callback,
        )
    except _RebuildFallbackRequired as fallback:
        logger.info(
            "Fast rebuild cannot proceed for %s (commit=%s) — falling back to full pipeline",
            app_id,
            last_deployment.get("commit_sha"),
        )
        # Re-dispatch through the full-pipeline job (this reuses the
        # same deployment_id so the UI shows a single deployment record).
        await run_env_vars_full_redeploy_job(
            user_id=user_id,
            app_id=app_id,
            deployment_id=deployment_id,
            last_deployment_id=last_deployment_id,
            selected_component=last_deployment.get("selected_component"),
        )
        return
    except Exception as exc:
        logger.exception("Env-var rebuild failed for %s", app_id)
        try:
            db.collection("deployments").document(deployment_id).update(
                {
                    "status": "failed",
                    "error": str(exc),
                    "failed_at": datetime.utcnow(),
                }
            )
        except Exception:
            pass
        try:
            from core.websocket_manager import websocket_manager

            await websocket_manager.emit_app_message(
                tenant_id=app_data.get("tenant_id") or user_id,
                app_id=app_id,
                message={
                    "type": "app_deployment_failed",
                    "app_id": app_id,
                    "deployment_id": deployment_id,
                    "status": "failed",
                    "error": str(exc),
                    "timestamp": datetime.utcnow().isoformat(),
                },
            )
        except Exception:
            pass
        raise

    try:
        db.collection("deployments").document(deployment_id).update(
            {
                "status": "succeeded",
                "completed_at": datetime.utcnow(),
            }
        )
    except Exception:
        pass

    try:
        from core.websocket_manager import websocket_manager

        await websocket_manager.emit_app_message(
            tenant_id=app_data.get("tenant_id") or user_id,
            app_id=app_id,
            message={
                "type": "app_deployment_completed",
                "app_id": app_id,
                "deployment_id": deployment_id,
                "status": "succeeded",
                "trigger": "env_vars_update_rebuild",
                "timestamp": datetime.utcnow().isoformat(),
            },
        )
    except Exception:
        pass
