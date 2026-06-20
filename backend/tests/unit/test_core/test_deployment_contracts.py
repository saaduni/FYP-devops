"""
Unit tests for the canonical deployment contracts (B1).

These tests exercise the pure-Python assemblers without touching Firestore,
verifying the shapes the frontend consumes are stable and that mixed-case
legacy documents are handled correctly.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure `backend/api` is importable (conftest puts backend/ on path, but the
# canonical contracts live under backend/api/core so we need to go one level
# deeper for direct module imports).
_BACKEND = Path(__file__).resolve().parents[3]
_API = _BACKEND / "api"
for p in (_BACKEND, _API):
    sp = str(p)
    if sp not in sys.path:
        sys.path.insert(0, sp)

import pytest

from core.deployment_contracts import (  # noqa: E402
    ApplicationDeploymentSummary,
    CanonicalStatus,
    CostAvailability,
    DeploymentHealth,
    DeploymentLogsResponse,
    DeploymentSummary,
    DeploymentTimeline,
    MonitoringAvailability,
    MonitoringTarget,
    build_application_summary,
    build_deployment_summary,
    build_deployment_timeline,
    build_logs_response,
    is_active_status,
    is_terminal_status,
    normalize_deployment_doc,
    normalize_status,
    resolve_monitoring_target,
)


# ---------------------------------------------------------------------------
# Status normalization
# ---------------------------------------------------------------------------


class TestNormalizeStatus:
    @pytest.mark.parametrize(
        "raw, expected",
        [
            ("pending", CanonicalStatus.PENDING),
            ("queued", CanonicalStatus.PENDING),
            ("running", CanonicalStatus.RUNNING),
            ("in_progress", CanonicalStatus.RUNNING),
            ("deploying", CanonicalStatus.RUNNING),
            ("starting", CanonicalStatus.RUNNING),
            ("applying", CanonicalStatus.RUNNING),
            ("approved", CanonicalStatus.RUNNING),
            ("pending_approval", CanonicalStatus.AWAITING_APPROVAL),
            ("awaiting_approval", CanonicalStatus.AWAITING_APPROVAL),
            ("success", CanonicalStatus.SUCCEEDED),
            ("succeeded", CanonicalStatus.SUCCEEDED),
            ("completed", CanonicalStatus.SUCCEEDED),
            ("failed", CanonicalStatus.FAILED),
            ("rejected", CanonicalStatus.FAILED),
            ("cancelled", CanonicalStatus.FAILED),
            ("canceled", CanonicalStatus.FAILED),
            ("timeout", CanonicalStatus.FAILED),
            ("partial", CanonicalStatus.PARTIAL),
            ("rolled_back", CanonicalStatus.ROLLED_BACK),
            ("rollback", CanonicalStatus.ROLLED_BACK),
        ],
    )
    def test_maps_known(self, raw, expected):
        assert normalize_status(raw) is expected

    def test_unknown_collapses_to_pending(self):
        assert normalize_status("wat") is CanonicalStatus.PENDING

    def test_none_collapses_to_pending(self):
        assert normalize_status(None) is CanonicalStatus.PENDING

    def test_empty_collapses_to_pending(self):
        assert normalize_status("") is CanonicalStatus.PENDING

    def test_case_insensitive(self):
        assert normalize_status("SUCCEEDED") is CanonicalStatus.SUCCEEDED
        assert normalize_status("Running") is CanonicalStatus.RUNNING

    def test_is_active(self):
        assert is_active_status("pending")
        assert is_active_status("running")
        assert is_active_status("awaiting_approval")
        assert not is_active_status("succeeded")
        assert not is_active_status("failed")

    def test_is_terminal(self):
        assert is_terminal_status("succeeded")
        assert is_terminal_status("failed")
        assert is_terminal_status("partial")
        assert is_terminal_status("rolled_back")
        assert not is_terminal_status("running")


# ---------------------------------------------------------------------------
# Doc normalization (mixed snake_case / camelCase)
# ---------------------------------------------------------------------------


class TestNormalizeDeploymentDoc:
    def test_snake_case_input(self):
        raw = {
            "deployment_id": "d1",
            "app_id": "a1",
            "user_id": "u1",
            "status": "success",
            "created_at": "2024-01-01T00:00:00",
        }
        n = normalize_deployment_doc(raw)
        assert n["deploymentId"] == "d1"
        assert n["appId"] == "a1"
        assert n["userId"] == "u1"
        assert n["canonicalStatus"] == "succeeded"
        assert n["rawStatus"] == "success"
        # snake_case shadows preserved
        assert n["deployment_id"] == "d1"
        assert n["app_id"] == "a1"

    def test_camel_case_input(self):
        raw = {
            "deploymentId": "d2",
            "appId": "a2",
            "userId": "u2",
            "status": "deploying",
            "createdAt": "2024-01-02T00:00:00",
        }
        n = normalize_deployment_doc(raw)
        assert n["deploymentId"] == "d2"
        assert n["appId"] == "a2"
        assert n["userId"] == "u2"
        assert n["canonicalStatus"] == "running"
        # snake shadows back-filled
        assert n["deployment_id"] == "d2"
        assert n["app_id"] == "a2"

    def test_missing_fields_dont_explode(self):
        n = normalize_deployment_doc({})
        assert n["deploymentId"] == ""
        assert n["appId"] == ""
        assert n["canonicalStatus"] == "pending"


# ---------------------------------------------------------------------------
# DeploymentSummary
# ---------------------------------------------------------------------------


class TestBuildDeploymentSummary:
    def test_succeeded_with_url(self):
        s = build_deployment_summary(
            {
                "deployment_id": "d1",
                "app_id": "a1",
                "user_id": "u1",
                "status": "success",
                "progress": 100,
                "url": "https://example.com",
                "created_at": "2024-01-01T00:00:00",
                "completed_at": "2024-01-01T00:05:00",
            }
        )
        assert isinstance(s, DeploymentSummary)
        assert s.status == CanonicalStatus.SUCCEEDED.value
        assert s.url == "https://example.com"
        assert s.is_active is False
        assert s.is_production is False  # only the app summary marks this
        assert s.progress == 100

    def test_awaiting_approval_is_active(self):
        s = build_deployment_summary(
            {"deployment_id": "d1", "app_id": "a1", "status": "pending_approval"}
        )
        assert s.status == CanonicalStatus.AWAITING_APPROVAL.value
        assert s.is_active is True

    def test_rollback_flag(self):
        s = build_deployment_summary(
            {
                "deployment_id": "d1",
                "app_id": "a1",
                "status": "succeeded",
                "rollback_target_id": "d0",
            }
        )
        assert s.is_rollback is True


# ---------------------------------------------------------------------------
# ApplicationDeploymentSummary
# ---------------------------------------------------------------------------


class TestBuildApplicationSummary:
    def test_no_deployments(self):
        summary = build_application_summary("a1", [])
        assert isinstance(summary, ApplicationDeploymentSummary)
        assert summary.active_deployment is None
        assert summary.current_production_deployment is None
        assert summary.latest_failed_deployment is None
        assert summary.resume_deployment_id is None
        assert summary.production_url is None
        assert summary.deployment_health == DeploymentHealth.UNKNOWN.value
        assert summary.monitoring_status == MonitoringAvailability.UNAVAILABLE.value
        assert summary.cost_status == CostAvailability.UNAVAILABLE.value
        assert summary.total_deployments == 0
        assert summary.display_status == CanonicalStatus.PENDING.value

    def test_active_deployment_running(self):
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "status": "deploying",
                    "created_at": "2024-01-01T00:00:00",
                    "progress": 40,
                }
            ],
        )
        assert summary.active_deployment is not None
        assert summary.active_deployment.deployment_id == "d1"
        assert summary.active_deployment_count == 1
        assert summary.current_production_deployment is None
        assert summary.resume_deployment_id == "d1"
        assert summary.display_status == CanonicalStatus.RUNNING.value
        assert summary.monitoring_status == MonitoringAvailability.PENDING.value
        assert summary.cost_status == CostAvailability.PENDING.value

    def test_successful_production_deployment(self):
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "status": "success",
                    "url": "https://prod.example.com",
                    "created_at": "2024-01-01T00:00:00",
                    "completed_at": "2024-01-01T00:05:00",
                    "region": "us-west-2",
                }
            ],
        )
        assert summary.current_production_deployment is not None
        assert summary.current_production_deployment.is_production is True
        assert summary.production_url == "https://prod.example.com"
        assert summary.deployment_health == DeploymentHealth.HEALTHY.value
        assert summary.monitoring_status == MonitoringAvailability.AVAILABLE.value
        assert summary.cost_status == CostAvailability.AVAILABLE.value
        assert summary.display_status == CanonicalStatus.SUCCEEDED.value
        assert summary.monitoring_target is not None
        assert summary.monitoring_target.deployment_id == "d1"
        assert summary.monitoring_target.region == "us-west-2"

    def test_failed_latest_keeps_prior_production(self):
        """Latest deployment failed, but there's an older successful one with
        a URL. Card should show BOTH: failed badge AND production URL."""
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "status": "success",
                    "url": "https://prod.example.com",
                    "created_at": "2024-01-01T00:00:00",
                },
                {
                    "deployment_id": "d2",
                    "app_id": "a1",
                    "status": "failed",
                    "created_at": "2024-01-02T00:00:00",
                    "error": "build failed",
                },
            ],
        )
        assert summary.latest_deployment is not None
        assert summary.latest_deployment.deployment_id == "d2"
        assert summary.latest_failed_deployment is not None
        assert summary.latest_failed_deployment.deployment_id == "d2"
        assert summary.current_production_deployment is not None
        assert summary.current_production_deployment.deployment_id == "d1"
        assert summary.production_url == "https://prod.example.com"
        # Resume prefers active > latest_failed; here there's no active, so failed
        assert summary.resume_deployment_id == "d2"
        # Display status reflects latest (failed) — card shows failure badge
        assert summary.display_status == CanonicalStatus.FAILED.value

    def test_fullstack_camelcase_doc(self):
        """The critical regression: fullstack writes ``appId``/``userId`` but
        previously list_deployments queried ``app_id`` and those records
        vanished. The assembler must accept the camelCase form."""
        summary = build_application_summary(
            "a1",
            [
                {
                    "id": "d-full",
                    "appId": "a1",
                    "userId": "u1",
                    "deploymentMode": "fullstack_bundle",
                    "status": "running",
                    "createdAt": "2024-01-03T00:00:00",
                    "componentRuns": [
                        {"componentId": "fe", "type": "frontend", "status": "pending"},
                        {"componentId": "be", "type": "backend", "status": "running"},
                    ],
                }
            ],
        )
        assert summary.active_deployment is not None
        assert summary.active_deployment.deployment_id == "d-full"
        assert summary.active_deployment.deployment_mode == "fullstack_bundle"
        assert summary.total_deployments == 1

    def test_awaiting_approval_wins_over_plain_running(self):
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "status": "running",
                    "created_at": "2024-01-01T00:00:00",
                },
                {
                    "deployment_id": "d2",
                    "app_id": "a1",
                    "status": "pending_approval",
                    "created_at": "2024-01-02T00:00:00",
                },
            ],
        )
        assert summary.active_deployment is not None
        assert summary.active_deployment.deployment_id == "d2"
        assert summary.active_deployment.status == CanonicalStatus.AWAITING_APPROVAL.value
        assert summary.active_deployment_count == 2

    def test_rolled_back_is_not_production(self):
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "status": "rolled_back",
                    "url": "https://example.com",
                    "created_at": "2024-01-01T00:00:00",
                }
            ],
        )
        assert summary.current_production_deployment is None
        assert summary.production_url is None
        assert summary.display_status == CanonicalStatus.ROLLED_BACK.value


# ---------------------------------------------------------------------------
# Timeline
# ---------------------------------------------------------------------------


class TestBuildDeploymentTimeline:
    def test_basic(self):
        t = build_deployment_timeline(
            {
                "deployment_id": "d1",
                "app_id": "a1",
                "status": "deploying",
                "progress": 50,
                "current_step": "Building container",
                "created_at": "2024-01-01T00:00:00",
                "url": "https://example.com",
            },
            log_entries=[
                {
                    "timestamp": "2024-01-01T00:00:10",
                    "stage": "build",
                    "message": "Pulling base image",
                    "level": "info",
                },
                {
                    "timestamp": "2024-01-01T00:00:05",
                    "stage": "plan",
                    "message": "Planning infrastructure",
                    "level": "info",
                },
            ],
        )
        assert isinstance(t, DeploymentTimeline)
        assert t.status == CanonicalStatus.RUNNING.value
        assert t.progress == 50
        assert t.is_finalized is False
        # Events sorted ascending
        assert [e.stage for e in t.events] == ["plan", "build"]
        assert t.monitoring_status == MonitoringAvailability.PENDING.value

    def test_fullstack_extracts_component_urls(self):
        t = build_deployment_timeline(
            {
                "id": "d1",
                "appId": "a1",
                "status": "succeeded",
                "url": "https://frontend.example.com",
                "componentRuns": [
                    {
                        "componentId": "fe",
                        "type": "frontend",
                        "status": "succeeded",
                        "url": "https://frontend.example.com",
                    },
                    {
                        "componentId": "be",
                        "type": "backend",
                        "status": "succeeded",
                        "url": "https://api.example.com",
                    },
                ],
            }
        )
        assert t.frontend_url == "https://frontend.example.com"
        assert t.backend_url == "https://api.example.com"
        assert t.is_finalized is True
        assert t.monitoring_status == MonitoringAvailability.AVAILABLE.value


# ---------------------------------------------------------------------------
# Monitoring target resolver
# ---------------------------------------------------------------------------


class TestResolveMonitoringTarget:
    def test_surfaces_resource_hints(self):
        target = resolve_monitoring_target(
            {
                "deployment_id": "d1",
                "app_id": "a1",
                "region": "eu-west-1",
                "resources": {
                    "ecs_cluster": "cluster-x",
                    "ecs_service": "svc-x",
                    "alb_arn": "arn:...:alb/x",
                    "irrelevant": "ignored",
                },
            }
        )
        assert isinstance(target, MonitoringTarget)
        assert target.deployment_id == "d1"
        assert target.app_id == "a1"
        assert target.region == "eu-west-1"
        assert target.resource_hints == {
            "ecs_cluster": "cluster-x",
            "ecs_service": "svc-x",
            "alb_arn": "arn:...:alb/x",
        }

    def test_missing_resources_degrades_gracefully(self):
        target = resolve_monitoring_target(
            {"deployment_id": "d1", "app_id": "a1"}
        )
        assert target.resource_hints == {}
        assert target.region == "us-east-1"


# ---------------------------------------------------------------------------
# Logs response
# ---------------------------------------------------------------------------


class TestBuildLogsResponse:
    def test_sorts_ascending(self):
        resp = build_logs_response(
            "d1",
            raw_logs=[
                {
                    "id": "l2",
                    "timestamp": "2024-01-01T00:00:10",
                    "stage": "build",
                    "message": "step 2",
                },
                {
                    "id": "l1",
                    "timestamp": "2024-01-01T00:00:05",
                    "stage": "plan",
                    "message": "step 1",
                },
            ],
        )
        assert isinstance(resp, DeploymentLogsResponse)
        assert resp.count == 2
        assert [e.id for e in resp.logs] == ["l1", "l2"]
        assert resp.deployment_id == "d1"

    def test_accepts_snake_and_camel_fields(self):
        resp = build_logs_response(
            "d1",
            raw_logs=[
                {
                    "id": "l1",
                    "timestamp": "2024-01-01T00:00:05",
                    "stage": "build",
                    "message": "m",
                    "component_id": "fe",
                },
                {
                    "id": "l2",
                    "timestamp": "2024-01-01T00:00:10",
                    "stage": "build",
                    "message": "m2",
                    "componentId": "be",
                },
            ],
        )
        assert resp.logs[0].component_id == "fe"
        assert resp.logs[1].component_id == "be"

    def test_malformed_entries_dont_break_response(self):
        resp = build_logs_response(
            "d1",
            raw_logs=[{"id": None, "timestamp": None}],
        )
        assert resp.count == 1
        assert resp.logs[0].timestamp == ""
        assert resp.logs[0].deployment_id == "d1"
