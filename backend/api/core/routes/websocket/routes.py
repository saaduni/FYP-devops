"""
WebSocket routes for real-time deployment and application updates.
Polls Redis LISTs for messages from workers and relays them to clients.
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import json
import asyncio
import os
import logging
from datetime import datetime
from urllib.parse import parse_qs

from core.websocket_manager import websocket_manager

logger = logging.getLogger(__name__)

websocket_router = APIRouter()


def _get_redis_client():
    """Get an async Redis client for polling queued WebSocket messages."""
    try:
        import redis.asyncio as aioredis

        redis_url = os.getenv("REDIS_URL")
        if redis_url:
            return aioredis.from_url(redis_url, decode_responses=True)
        return aioredis.Redis(
            host=os.getenv("REDIS_HOST", "localhost"),
            port=int(os.getenv("REDIS_PORT", "6379")),
            db=int(os.getenv("REDIS_DB", "0")),
            password=os.getenv("REDIS_PASSWORD"),
            decode_responses=True,
        )
    except Exception:
        return None


def _extract_query_token(websocket: WebSocket):
    query_string = websocket.scope.get("query_string", b"").decode()
    query_params = parse_qs(query_string) if query_string else {}
    return query_params.get("token", [None])[0]


def _extract_user_identity(websocket: WebSocket):
    """Extract user/tenant identity from the websocket token if present."""
    token = _extract_query_token(websocket)
    user_id = "anonymous"
    tenant_id = "default"

    if token:
        try:
            from core.security.jwt_auth import JWTAuthService

            jwt_service = JWTAuthService()
            user_id, tenant_id = jwt_service.extract_user_info(token)
            logger.info("✓ WebSocket authenticated user=%s tenant=%s", user_id, tenant_id)
        except Exception as exc:
            logger.warning("WebSocket token validation failed (%s), using defaults", exc)

    return user_id, tenant_id


async def _verify_app_access(app_id: str, user_id: str) -> bool:
    if not user_id or user_id == "anonymous":
        return False

    try:
        from core.database.firebase import initialize_store

        db = initialize_store()
        app_doc = db.collection("applications").document(app_id).get()
        if not app_doc.exists:
            return False

        app_data = app_doc.to_dict() or {}
        owner_ids = {
            app_data.get("user_id"),
            app_data.get("userId"),
            app_data.get("createdByUserId"),
        }
        return user_id in owner_ids
    except Exception as exc:
        logger.warning("App access check failed for app=%s user=%s: %s", app_id, user_id, exc)
        return False


async def _relay_redis_messages(websocket: WebSocket, list_key: str, entity_label: str):
    """Shared Redis LIST polling loop for deployment/app websocket channels.

    Use a per-connection LRANGE cursor instead of LPOP so logs are not
    destructively consumed. This lets refreshes/reconnects and multiple browser
    tabs see the same deployment log stream while the Redis list TTL bounds
    storage lifetime.
    """
    redis_client = _get_redis_client()
    redis_ok = False
    redis_cursor = 0
    if redis_client:
        try:
            await redis_client.ping()
            redis_ok = True
            logger.info("✓ WebSocket handler: Redis connected for %s", entity_label)
        except Exception as exc:
            logger.warning("WebSocket handler: Redis unavailable for %s: %s", entity_label, exc)
            redis_ok = False

    try:
        while True:
            if redis_ok and redis_client:
                try:
                    raw_messages = await redis_client.lrange(list_key, redis_cursor, -1)
                    if raw_messages:
                        redis_cursor += len(raw_messages)
                    for raw in raw_messages:
                        try:
                            msg = json.loads(raw)
                            await websocket.send_json(msg)
                            logger.info("📡 Redis→WS: %s msg_type=%s", entity_label, msg.get("type"))
                        except json.JSONDecodeError:
                            pass
                except Exception as exc:
                    logger.warning("Redis poll error for %s: %s", entity_label, exc)
                    redis_ok = False

            try:
                data = await asyncio.wait_for(websocket.receive_text(), timeout=0.5)
                try:
                    message = json.loads(data)
                    if message.get("type") == "ping":
                        await websocket.send_json(
                            {
                                "type": "pong",
                                "timestamp": datetime.utcnow().isoformat(),
                            }
                        )
                except json.JSONDecodeError:
                    pass
            except asyncio.TimeoutError:
                pass
    finally:
        if redis_client:
            try:
                await redis_client.aclose()
            except Exception:
                pass


@websocket_router.websocket("/ws/deployments/{deployment_id}")
async def deployment_websocket(websocket: WebSocket, deployment_id: str):
    """
    WebSocket endpoint for real-time deployment status updates.

    Message sources:
    1. In-process: websocket_manager.broadcast_to_tenant fallback
    2. Cross-process: Redis LIST polling for worker messages
    """
    print(f"🔌 Deployment WebSocket: connection attempt for {deployment_id}")

    user_id, tenant_id = _extract_user_identity(websocket)
    await websocket_manager.connect(websocket, deployment_id, user_id, tenant_id)
    print(f"🔌 Deployment WebSocket: accepted for {deployment_id}")

    try:
        await _relay_redis_messages(
            websocket,
            list_key=f"deployment:{deployment_id}:messages",
            entity_label=f"deployment {deployment_id}",
        )
    except WebSocketDisconnect:
        print(f"🔌 Deployment WebSocket: client disconnected from {deployment_id}")
    except Exception as exc:
        print(f"🔌 Deployment WebSocket: error for {deployment_id}: {exc}")
    finally:
        websocket_manager.disconnect(websocket, deployment_id=deployment_id)


@websocket_router.websocket("/ws/applications/{app_id}")
async def application_websocket(websocket: WebSocket, app_id: str):
    """WebSocket endpoint for real-time application-level updates."""
    print(f"🔌 Application WebSocket: connection attempt for {app_id}")

    user_id, tenant_id = _extract_user_identity(websocket)
    if not await _verify_app_access(app_id, user_id):
        await websocket.close(code=1008)
        print(f"🔌 Application WebSocket: access denied for app {app_id}")
        return

    await websocket_manager.connect_app(websocket, app_id, user_id, tenant_id)
    print(f"🔌 Application WebSocket: accepted for {app_id}")

    try:
        await _relay_redis_messages(
            websocket,
            list_key=f"app:{app_id}:messages",
            entity_label=f"app {app_id}",
        )
    except WebSocketDisconnect:
        print(f"🔌 Application WebSocket: client disconnected from {app_id}")
    except Exception as exc:
        print(f"🔌 Application WebSocket: error for {app_id}: {exc}")
    finally:
        websocket_manager.disconnect(websocket, app_id=app_id)


@websocket_router.get("/ws/deployments/{deployment_id}/connections")
async def get_connection_count(deployment_id: str, tenant_id: str | None = None):
    """Get number of active WebSocket connections for a deployment."""
    count = websocket_manager.get_connection_count(deployment_id, tenant_id)
    return {
        "deployment_id": deployment_id,
        "tenant_id": tenant_id,
        "active_connections": count,
    }


@websocket_router.get("/ws/applications/{app_id}/connections")
async def get_app_connection_count(app_id: str, tenant_id: str | None = None):
    """Get number of active WebSocket connections for an application."""
    count = websocket_manager.get_app_connection_count(app_id, tenant_id)
    return {
        "app_id": app_id,
        "tenant_id": tenant_id,
        "active_connections": count,
    }
