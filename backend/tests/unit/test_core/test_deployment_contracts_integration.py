"""
Integration-style tests for the canonical contracts + firestore adapter +
assemblers working together.

Uses a minimal fake Firestore so we can exercise the code paths the routes
call without booting FastAPI or Firebase. The key regression we're
protecting against: fullstack deployments write ``appId``/``userId`` while
single-app writes ``app_id``/``user_id``, and the app summary has to find
both.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

_BACKEND = Path(__file__).resolve().parents[3]
_API = _BACKEND / "api"
for p in (_BACKEND, _API):
    sp = str(p)
    if sp not in sys.path:
        sys.path.insert(0, sp)

from core.deployment_contracts import (  # noqa: E402
    CanonicalStatus,
    build_application_summary,
    iter_deployments_for_app,
    iter_deployments_for_user,
    list_deployments_for_app,
)


# ---------------------------------------------------------------------------
# Minimal fake Firestore
# ---------------------------------------------------------------------------


class _FakeDoc:
    def __init__(self, doc_id: str, data: Dict[str, Any]):
        self.id = doc_id
        self._data = dict(data)

    def to_dict(self) -> Dict[str, Any]:
        return dict(self._data)


class _FakeQuery:
    def __init__(self, docs: List[_FakeDoc], filters: List[tuple]):
        self._docs = docs
        self._filters = filters

    def where(self, field: str, op: str, value: Any) -> "_FakeQuery":
        return _FakeQuery(self._docs, self._filters + [(field, op, value)])

    def stream(self) -> Iterable[_FakeDoc]:
        for doc in self._docs:
            match = True
            for field, op, value in self._filters:
                if op != "==":
                    match = False
                    break
                if doc.to_dict().get(field) != value:
                    match = False
                    break
            if match:
                yield doc


class _FakeCollection:
    def __init__(self, docs: List[_FakeDoc]):
        self._docs = docs

    def where(self, field: str, op: str, value: Any) -> _FakeQuery:
        return _FakeQuery(self._docs, [(field, op, value)]).where  # type: ignore[return-value]


class _FakeCollectionRef:
    """A collection handle that supports ``where`` → ``_FakeQuery``."""

    def __init__(self, docs: List[_FakeDoc]):
        self._docs = docs

    def where(self, field: str, op: str, value: Any) -> _FakeQuery:
        return _FakeQuery(self._docs, [(field, op, value)])


class _FakeDB:
    def __init__(self, deployment_docs: List[_FakeDoc]):
        self._deployments = deployment_docs

    def collection(self, name: str) -> _FakeCollectionRef:
        if name == "deployments":
            return _FakeCollectionRef(self._deployments)
        return _FakeCollectionRef([])


def _make_db(rows: List[Dict[str, Any]]) -> _FakeDB:
    docs = [
        _FakeDoc(
            r.get("deployment_id") or r.get("deploymentId") or r.get("id") or f"d{i}",
            r,
        )
        for i, r in enumerate(rows)
    ]
    return _FakeDB(docs)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestFirestoreAdapter:
    def test_finds_snake_and_camel_records_for_app(self):
        """The core fullstack-disappearance bug regression."""
        db = _make_db(
            [
                {
                    "deployment_id": "d-single",
                    "app_id": "a1",
                    "user_id": "u1",
                    "status": "success",
                },
                {
                    "id": "d-fullstack",
                    "appId": "a1",
                    "userId": "u1",
                    "deploymentMode": "fullstack_bundle",
                    "status": "running",
                },
            ]
        )
        found = list_deployments_for_app(db, "a1")
        ids = {d.get("deployment_id") or d.get("deploymentId") or d.get("id") for d in found}
        assert ids == {"d-single", "d-fullstack"}

    def test_dedupes_if_both_snake_and_camel_keys_present(self):
        db = _make_db(
            [
                {
                    "deployment_id": "d1",
                    "deploymentId": "d1",
                    "app_id": "a1",
                    "appId": "a1",
                    "user_id": "u1",
                    "userId": "u1",
                    "status": "succeeded",
                }
            ]
        )
        found = list_deployments_for_app(db, "a1")
        assert len(found) == 1

    def test_user_scoped_read_tolerates_both_casings(self):
        db = _make_db(
            [
                {"deployment_id": "d1", "app_id": "a1", "user_id": "u1", "status": "succeeded"},
                {"id": "d2", "appId": "a2", "userId": "u1", "status": "running"},
                {"deployment_id": "d3", "user_id": "someone-else", "app_id": "a3", "status": "failed"},
            ]
        )
        ids = {
            d.get("deployment_id") or d.get("deploymentId") or d.get("id")
            for d in iter_deployments_for_user(db, "u1")
        }
        assert ids == {"d1", "d2"}


class TestApplicationSummaryFromAdapter:
    def test_fullstack_shows_up_in_app_summary(self):
        """End-to-end: the adapter picks up the camelCase fullstack record
        and the assembler surfaces it as the active deployment on the
        app card. Without the adapter the card was rendering as 'no
        deployments' even while the fullstack run was in flight."""
        db = _make_db(
            [
                {
                    "id": "d-fullstack",
                    "appId": "a1",
                    "userId": "u1",
                    "deploymentMode": "fullstack_bundle",
                    "status": "running",
                    "createdAt": "2024-02-01T00:00:00",
                    "progress": 30,
                }
            ]
        )
        deployments = list_deployments_for_app(db, "a1")
        summary = build_application_summary("a1", deployments)
        assert summary.total_deployments == 1
        assert summary.active_deployment is not None
        assert summary.active_deployment.deployment_id == "d-fullstack"
        assert summary.active_deployment.deployment_mode == "fullstack_bundle"
        assert summary.display_status == CanonicalStatus.RUNNING.value
        assert summary.resume_deployment_id == "d-fullstack"

    def test_mixed_single_and_fullstack_history(self):
        db = _make_db(
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "user_id": "u1",
                    "status": "success",
                    "url": "https://prod.example.com",
                    "created_at": "2024-01-01T00:00:00",
                },
                {
                    "id": "d-fs",
                    "appId": "a1",
                    "userId": "u1",
                    "deploymentMode": "fullstack_bundle",
                    "status": "pending_approval",
                    "createdAt": "2024-02-10T00:00:00",
                },
            ]
        )
        summary = build_application_summary("a1", list_deployments_for_app(db, "a1"))
        assert summary.total_deployments == 2
        # Production stays bound to the earlier successful single-app run
        assert summary.current_production_deployment is not None
        assert summary.current_production_deployment.deployment_id == "d1"
        assert summary.production_url == "https://prod.example.com"
        # But the active slot surfaces the fullstack approval pause
        assert summary.active_deployment is not None
        assert summary.active_deployment.deployment_id == "d-fs"
        assert summary.active_deployment.status == CanonicalStatus.AWAITING_APPROVAL.value
        # Resume prefers the active awaiting-approval run
        assert summary.resume_deployment_id == "d-fs"
        assert summary.display_status == CanonicalStatus.AWAITING_APPROVAL.value
