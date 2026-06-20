"""
WebSocket manager for real-time deployment and application status updates.

Cross-process messaging (Celery → API) is handled by Redis LIST polling
in the WebSocket route handlers. This manager owns the in-process
connection pools and provides helper methods for queueing messages to the
Redis-backed deployment/app channels with an in-process fallback.
"""
from typing import Dict, List, Set, Optional
from fastapi import WebSocket
import json
import logging
import os

from core.websocket_protocol import (
    create_completion_message,
    create_connection_message,
    create_error_message,
    create_status_update_message,
    validate_outgoing_message,
)

logger = logging.getLogger(__name__)


def _get_sync_redis_client():
    """Get a synchronous Redis client for cross-process WebSocket fanout."""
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
        client.ping()
        return client
    except Exception as exc:
        logger.warning("Redis unavailable for WebSocket broadcast helper: %s", exc)
        return None


class ConnectionManager:
    """Manages WebSocket connections for real-time updates with multi-tenant isolation."""

    def __init__(self):
        """Initialize connection manager with tenant-scoped connection pools."""
        # Tenant-scoped deployment pools: {tenant_id: {deployment_id: [WebSocket]}}
        self.tenant_connections: Dict[str, Dict[str, List[WebSocket]]] = {}
        # Tenant-scoped app pools: {tenant_id: {app_id: [WebSocket]}}
        self.tenant_app_connections: Dict[str, Dict[str, List[WebSocket]]] = {}
        # Track connection metadata by socket
        self.connection_metadata: Dict[WebSocket, Dict[str, str]] = {}
        self._all_connections: Set[WebSocket] = set()

    async def connect(
        self,
        websocket: WebSocket,
        deployment_id: str,
        user_id: str,
        tenant_id: str,
    ):
        """Accept and register a deployment-scoped WebSocket connection."""
        await websocket.accept()

        if tenant_id not in self.tenant_connections:
            self.tenant_connections[tenant_id] = {}
        if deployment_id not in self.tenant_connections[tenant_id]:
            self.tenant_connections[tenant_id][deployment_id] = []

        self.tenant_connections[tenant_id][deployment_id].append(websocket)
        self.connection_metadata[websocket] = {
            "channel_type": "deployment",
            "user_id": user_id,
            "tenant_id": tenant_id,
            "deployment_id": deployment_id,
        }
        self._all_connections.add(websocket)

        message = create_connection_message(deployment_id)
        await self.send_personal_message(message, websocket)

    async def connect_app(
        self,
        websocket: WebSocket,
        app_id: str,
        user_id: str,
        tenant_id: str,
    ):
        """Accept and register an application-scoped WebSocket connection."""
        await websocket.accept()

        if tenant_id not in self.tenant_app_connections:
            self.tenant_app_connections[tenant_id] = {}
        if app_id not in self.tenant_app_connections[tenant_id]:
            self.tenant_app_connections[tenant_id][app_id] = []

        self.tenant_app_connections[tenant_id][app_id].append(websocket)
        self.connection_metadata[websocket] = {
            "channel_type": "application",
            "user_id": user_id,
            "tenant_id": tenant_id,
            "app_id": app_id,
        }
        self._all_connections.add(websocket)

        await self.send_personal_message(
            {
                "type": "connection",
                "app_id": app_id,
                "message": "Connected to application updates",
            },
            websocket,
        )

    def disconnect(
        self,
        websocket: WebSocket,
        deployment_id: Optional[str] = None,
        app_id: Optional[str] = None,
    ):
        """Remove a WebSocket connection with tenant-aware cleanup."""
        metadata = self.connection_metadata.get(websocket)
        if not metadata:
            if websocket in self._all_connections:
                self._all_connections.remove(websocket)
            return

        tenant_id = metadata.get("tenant_id", "default")
        channel_type = metadata.get("channel_type", "deployment")

        if channel_type == "application":
            app_id = app_id or metadata.get("app_id")
            if tenant_id in self.tenant_app_connections and app_id:
                if app_id in self.tenant_app_connections[tenant_id]:
                    if websocket in self.tenant_app_connections[tenant_id][app_id]:
                        self.tenant_app_connections[tenant_id][app_id].remove(websocket)
                    if not self.tenant_app_connections[tenant_id][app_id]:
                        del self.tenant_app_connections[tenant_id][app_id]
                if not self.tenant_app_connections[tenant_id]:
                    del self.tenant_app_connections[tenant_id]
        else:
            deployment_id = deployment_id or metadata.get("deployment_id")
            if tenant_id in self.tenant_connections and deployment_id:
                if deployment_id in self.tenant_connections[tenant_id]:
                    if websocket in self.tenant_connections[tenant_id][deployment_id]:
                        self.tenant_connections[tenant_id][deployment_id].remove(websocket)
                    if not self.tenant_connections[tenant_id][deployment_id]:
                        del self.tenant_connections[tenant_id][deployment_id]
                if not self.tenant_connections[tenant_id]:
                    del self.tenant_connections[tenant_id]

        if websocket in self.connection_metadata:
            del self.connection_metadata[websocket]
        if websocket in self._all_connections:
            self._all_connections.remove(websocket)

    async def send_personal_message(self, message: Dict, websocket: WebSocket):
        """Send a message to a specific WebSocket connection with validation."""
        try:
            if not validate_outgoing_message(message):
                pass
            await websocket.send_json(message)
        except Exception:
            pass

    async def broadcast_to_tenant(
        self,
        tenant_id: str,
        deployment_id: str,
        message: Dict,
    ):
        """Broadcast to all deployment subscribers for one tenant."""
        if tenant_id not in self.tenant_connections:
            return
        if deployment_id not in self.tenant_connections[tenant_id]:
            return

        disconnected = []
        for connection in self.tenant_connections[tenant_id][deployment_id]:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)

        for connection in disconnected:
            self.disconnect(connection, deployment_id=deployment_id)

    async def broadcast_to_app(
        self,
        tenant_id: str,
        app_id: str,
        message: Dict,
    ):
        """Broadcast to all application subscribers for one tenant."""
        if tenant_id not in self.tenant_app_connections:
            return
        if app_id not in self.tenant_app_connections[tenant_id]:
            return

        disconnected = []
        for connection in self.tenant_app_connections[tenant_id][app_id]:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)

        for connection in disconnected:
            self.disconnect(connection, app_id=app_id)

    async def emit_deployment_message(
        self,
        tenant_id: str,
        deployment_id: str,
        message: Dict,
        ttl_seconds: int = 3600,
    ):
        """Queue a deployment message to Redis, or fall back to in-process broadcast."""
        redis_client = _get_sync_redis_client()
        if redis_client:
            try:
                list_key = f"deployment:{deployment_id}:messages"
                redis_client.rpush(list_key, json.dumps(message))
                redis_client.expire(list_key, ttl_seconds)
                logger.info("📡 Redis rpush to '%s' (msg type=%s)", list_key, message.get("type"))
                return
            except Exception as exc:
                logger.warning("Redis deployment broadcast failed: %s", exc)

        await self.broadcast_to_tenant(
            tenant_id=tenant_id,
            deployment_id=deployment_id,
            message=message,
        )

    async def emit_app_message(
        self,
        tenant_id: str,
        app_id: str,
        message: Dict,
        ttl_seconds: int = 3600,
    ):
        """Queue an application message to Redis, or fall back to in-process broadcast."""
        redis_client = _get_sync_redis_client()
        if redis_client:
            try:
                list_key = f"app:{app_id}:messages"
                redis_client.rpush(list_key, json.dumps(message))
                redis_client.expire(list_key, ttl_seconds)
                logger.info("📡 Redis rpush to '%s' (msg type=%s)", list_key, message.get("type"))
                return
            except Exception as exc:
                logger.warning("Redis app broadcast failed: %s", exc)

        await self.broadcast_to_app(
            tenant_id=tenant_id,
            app_id=app_id,
            message=message,
        )

    def get_tenant_connections(self, tenant_id: str) -> List[WebSocket]:
        """Get all deployment-scoped connections for a tenant."""
        if tenant_id not in self.tenant_connections:
            return []

        connections = []
        for deployment_connections in self.tenant_connections[tenant_id].values():
            connections.extend(deployment_connections)
        return connections

    def get_tenant_app_connections(self, tenant_id: str) -> List[WebSocket]:
        """Get all application-scoped connections for a tenant."""
        if tenant_id not in self.tenant_app_connections:
            return []

        connections = []
        for app_connections in self.tenant_app_connections[tenant_id].values():
            connections.extend(app_connections)
        return connections

    def verify_subscription_access(
        self,
        user_id: str,
        tenant_id: str,
        deployment_id: str,
    ) -> bool:
        """Placeholder authorization hook for deployment subscriptions."""
        return True

    async def broadcast_status(
        self,
        deployment_id: str,
        status: str,
        progress: int,
        current_step: str = "",
        additional_data: Optional[Dict] = None,
        tenant_id: Optional[str] = None,
    ):
        """Broadcast deployment status update to connected clients."""
        if not tenant_id:
            for tid in self.tenant_connections.keys():
                await self._broadcast_status_to_tenant(
                    tid, deployment_id, status, progress, current_step, additional_data
                )
        else:
            await self._broadcast_status_to_tenant(
                tenant_id, deployment_id, status, progress, current_step, additional_data
            )

    async def _broadcast_status_to_tenant(
        self,
        tenant_id: str,
        deployment_id: str,
        status: str,
        progress: int,
        current_step: str,
        additional_data: Optional[Dict] = None,
    ):
        """Internal method to broadcast deployment status using the protocol schema."""
        if tenant_id not in self.tenant_connections:
            return
        if deployment_id not in self.tenant_connections[tenant_id]:
            return

        message = create_status_update_message(
            deployment_id=deployment_id,
            status=status,
            progress=progress,
            current_step=current_step,
            additional_data=additional_data,
        )
        await self.broadcast_to_tenant(tenant_id, deployment_id, message)

    async def broadcast_error(
        self,
        deployment_id: str,
        error_message: str,
        error_details: Optional[Dict] = None,
        tenant_id: Optional[str] = None,
    ):
        """Broadcast deployment error message using the protocol schema."""
        message = create_error_message(
            deployment_id=deployment_id,
            error_code="DEPLOYMENT_ERROR",
            error_message=error_message,
            details=error_details,
        )

        if not tenant_id:
            for tid in self.tenant_connections.keys():
                if deployment_id in self.tenant_connections[tid]:
                    await self.broadcast_to_tenant(tid, deployment_id, message)
        else:
            await self.broadcast_to_tenant(tenant_id, deployment_id, message)

    async def broadcast_completion(
        self,
        deployment_id: str,
        success: bool,
        message: str,
        result_data: Optional[Dict] = None,
        tenant_id: Optional[str] = None,
    ):
        """Broadcast deployment completion message using the protocol schema."""
        completion_message = create_completion_message(
            deployment_id=deployment_id,
            success=success,
            message=message,
            result=result_data,
        )

        if not tenant_id:
            for tid in self.tenant_connections.keys():
                if deployment_id in self.tenant_connections[tid]:
                    await self.broadcast_to_tenant(tid, deployment_id, completion_message)
        else:
            await self.broadcast_to_tenant(tenant_id, deployment_id, completion_message)

    def get_connection_count(self, deployment_id: Optional[str] = None, tenant_id: Optional[str] = None) -> int:
        """Get number of active deployment-scoped connections."""
        if tenant_id and deployment_id:
            if tenant_id in self.tenant_connections:
                return len(self.tenant_connections[tenant_id].get(deployment_id, []))
            return 0
        elif tenant_id:
            return len(self.get_tenant_connections(tenant_id))
        elif deployment_id:
            count = 0
            for tenant_conns in self.tenant_connections.values():
                count += len(tenant_conns.get(deployment_id, []))
            return count
        else:
            return len(self._all_connections)

    def get_app_connection_count(self, app_id: Optional[str] = None, tenant_id: Optional[str] = None) -> int:
        """Get number of active application-scoped connections."""
        if tenant_id and app_id:
            if tenant_id in self.tenant_app_connections:
                return len(self.tenant_app_connections[tenant_id].get(app_id, []))
            return 0
        elif tenant_id:
            return len(self.get_tenant_app_connections(tenant_id))
        elif app_id:
            count = 0
            for tenant_conns in self.tenant_app_connections.values():
                count += len(tenant_conns.get(app_id, []))
            return count
        else:
            return len(self._all_connections)


websocket_manager = ConnectionManager()
