"""
Firestore-side adapter for canonical contracts.

Reads deployment documents tolerant of the mixed snake_case / camelCase
write-style in the codebase (single-app pipeline writes ``app_id``/``user_id``,
fullstack orchestrator writes ``appId``/``userId``). Without this adapter,
fullstack deployments disappear from application summaries because
``where("app_id", "==", app_id)`` never matches their ``appId`` field.

Everything in here is safe to import at module load — no Firestore client is
opened until a function is called.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Iterator, List, Optional


def _doc_to_dict(doc: Any) -> Dict[str, Any]:
    """Convert a Firestore DocumentSnapshot to a plain dict, preserving id."""
    data = doc.to_dict() or {}
    # Firestore doc id is the most reliable identity fallback
    data.setdefault("id", getattr(doc, "id", ""))
    return data


def iter_deployments_for_app(db: Any, app_id: str) -> Iterator[Dict[str, Any]]:
    """Yield every deployment doc for this app regardless of field casing.

    We issue two separate queries (``app_id`` and ``appId``) and deduplicate
    on document id. This avoids relying on a compound index we don't have
    while still picking up both write styles.
    """
    seen_ids: set[str] = set()
    for field in ("app_id", "appId"):
        try:
            query = db.collection("deployments").where(field, "==", app_id)
            for doc in query.stream():
                data = _doc_to_dict(doc)
                doc_id = (
                    data.get("deployment_id")
                    or data.get("deploymentId")
                    or data.get("id")
                )
                if doc_id in seen_ids:
                    continue
                if doc_id:
                    seen_ids.add(doc_id)
                yield data
        except Exception:
            # A missing index or permission blip on one field should never
            # cascade into a 500 on the application list. Fall through to
            # the other field.
            continue


def iter_deployments_for_user(db: Any, user_id: str) -> Iterator[Dict[str, Any]]:
    """Yield every deployment doc owned by this user regardless of casing."""
    seen_ids: set[str] = set()
    for field in ("user_id", "userId"):
        try:
            query = db.collection("deployments").where(field, "==", user_id)
            for doc in query.stream():
                data = _doc_to_dict(doc)
                doc_id = (
                    data.get("deployment_id")
                    or data.get("deploymentId")
                    or data.get("id")
                )
                if doc_id in seen_ids:
                    continue
                if doc_id:
                    seen_ids.add(doc_id)
                yield data
        except Exception:
            continue


def list_deployments_for_app(db: Any, app_id: str) -> List[Dict[str, Any]]:
    """Eager variant of :func:`iter_deployments_for_app`."""
    return list(iter_deployments_for_app(db, app_id))


def list_deployments_for_user(db: Any, user_id: str) -> List[Dict[str, Any]]:
    """Eager variant of :func:`iter_deployments_for_user`."""
    return list(iter_deployments_for_user(db, user_id))


def get_deployment_owner(doc: Dict[str, Any]) -> Optional[str]:
    """Return the owning user id regardless of which field style was used."""
    for key in ("user_id", "userId", "triggeredByUserId"):
        v = doc.get(key)
        if v:
            return v
    return None


def deployment_belongs_to_user(doc: Dict[str, Any], user_id: str) -> bool:
    """Ownership check that tolerates legacy field casings."""
    owner = get_deployment_owner(doc)
    return owner == user_id


def fetch_deployment_logs(
    db: Any,
    deployment_id: str,
    *,
    component_id: Optional[str] = None,
    stage: Optional[str] = None,
    limit: int = 0,
) -> List[Dict[str, Any]]:
    """Read raw log docs from the deployment's ``logs`` sub-collection.

    Some deployment paths only persist progress/events in the ``events``
    sub-collection while others write fully structured ``logs`` rows. To keep
    the frontend live-log experience working across both shapes, we merge both
    collections into one normalized list and let the caller sort/filter.
    """
    deployment_ref = db.collection("deployments").document(deployment_id)

    def _query_collection(collection_name: str) -> List[Dict[str, Any]]:
        query = deployment_ref.collection(collection_name)
        if component_id and collection_name == "logs":
            query = query.where("component_id", "==", component_id)
        if stage:
            query = query.where("stage", "==", stage)
        query = query.order_by("timestamp", direction="DESCENDING")
        if limit > 0:
            query = query.limit(limit)

        items: List[Dict[str, Any]] = []
        for doc in query.stream():
            items.append(_doc_to_dict(doc))
        return items

    out: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for raw in _query_collection("logs"):
        log_id = str(
            raw.get("id")
            or raw.get("log_id")
            or f"log:{raw.get('timestamp')}:{raw.get('message')}"
        )
        if log_id in seen_ids:
            continue
        seen_ids.add(log_id)
        out.append(raw)

    for raw in _query_collection("events"):
        normalized = {
            **raw,
            "deployment_id": deployment_id,
            "stage": raw.get("agent") or raw.get("stage") or "deployment",
            "level": str(raw.get("level") or "info").lower(),
            "message": raw.get("message") or raw.get("current_step") or "",
            "status": raw.get("agent_status") or raw.get("status"),
            "component_id": raw.get("component_id") or raw.get("componentId"),
        }
        event_id = str(
            normalized.get("id")
            or normalized.get("log_id")
            or f"event:{normalized.get('timestamp')}:{normalized.get('message')}"
        )
        if event_id in seen_ids:
            continue
        seen_ids.add(event_id)
        out.append(normalized)

    out.sort(key=lambda entry: str(entry.get("timestamp") or ""), reverse=True)
    if limit > 0:
        return out[:limit]
    return out


def fetch_latest_deployment_event(db: Any, deployment_id: str) -> Optional[Dict[str, Any]]:
    """Return the newest event row for a deployment, if one exists."""
    events_ref = (
        db.collection("deployments")
        .document(deployment_id)
        .collection("events")
        .order_by("timestamp", direction="DESCENDING")
        .limit(1)
    )
    for doc in events_ref.stream():
        return _doc_to_dict(doc)
    return None
