"""
Unit tests for B2 write-side correctness.

Covers:
  - Health check classification (2xx/3xx vs. 4xx/5xx, auth gates, missing
    routes) — pure decision helpers lifted out of the fullstack orchestrator
  - Template generator refuses to emit hardcoded DB passwords
  - Canonical persisted fields (deploymentHealth, monitoringStatus,
    costStatus) are consumed by the B1 assembler when present, overriding
    heuristics
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[3]
_API = _BACKEND / "api"
for p in (_BACKEND, _API):
    sp = str(p)
    if sp not in sys.path:
        sys.path.insert(0, sp)

from core.deployment_contracts import (  # noqa: E402
    CostAvailability,
    DeploymentHealth,
    MonitoringAvailability,
    build_application_summary,
    build_deployment_timeline,
)
from core.services.health_check_rules import (  # noqa: E402
    HealthDecision,
    classify_backend_health_probe,
    classify_backend_root_probe,
    classify_frontend_probe,
    is_auth_gated,
    is_overall_healthy,
    is_success,
    looks_like_missing_route,
)


# ---------------------------------------------------------------------------
# Health check rules
# ---------------------------------------------------------------------------


class TestHealthCheckPrimitives:
    @pytest.mark.parametrize("code", [200, 201, 204, 301, 302, 307, 308, 399])
    def test_is_success_true(self, code):
        assert is_success(code)

    @pytest.mark.parametrize("code", [199, 400, 401, 403, 404, 500, 502, 503])
    def test_is_success_false(self, code):
        assert not is_success(code)

    def test_is_auth_gated(self):
        assert is_auth_gated(401)
        assert is_auth_gated(403)
        assert not is_auth_gated(200)
        assert not is_auth_gated(404)

    def test_looks_like_missing_route(self):
        assert looks_like_missing_route(404)
        assert looks_like_missing_route(405)
        assert not looks_like_missing_route(500)
        assert not looks_like_missing_route(401)


class TestClassifyBackendHealthProbe:
    def test_200_is_healthy_no_fallback(self):
        d = classify_backend_health_probe(200)
        assert d == HealthDecision(healthy=True, should_fallback=False, reason="health path returned 200")

    def test_404_missing_route_triggers_fallback(self):
        d = classify_backend_health_probe(404)
        assert d.healthy is False
        assert d.should_fallback is True

    def test_500_no_fallback_retryable(self):
        """5xx is a real failure on the health path — do NOT fall back to
        root. Fallback exists for missing routes, not for broken services."""
        d = classify_backend_health_probe(503)
        assert d.healthy is False
        assert d.should_fallback is False

    def test_401_on_health_path_is_unhealthy(self):
        """The health route is opted-in public. 401 there means the service
        owner misconfigured it; still a false readiness signal."""
        d = classify_backend_health_probe(401)
        assert d.healthy is False
        assert d.should_fallback is False


class TestClassifyBackendRootProbe:
    def test_200_is_healthy(self):
        assert classify_backend_root_probe(200).healthy

    def test_302_redirect_is_healthy(self):
        assert classify_backend_root_probe(302).healthy

    def test_401_root_is_healthy_auth_gated(self):
        d = classify_backend_root_probe(401)
        assert d.healthy is True
        assert "auth-gated" in d.reason.lower()

    def test_404_root_is_unhealthy(self):
        assert not classify_backend_root_probe(404).healthy

    def test_500_root_is_unhealthy(self):
        assert not classify_backend_root_probe(500).healthy


class TestClassifyFrontendProbe:
    def test_200_is_healthy(self):
        assert classify_frontend_probe(200).healthy

    def test_401_frontend_is_unhealthy(self):
        """Critical regression: a frontend that 401s at the root is NOT
        usable by the end user. Old code marked this healthy."""
        assert not classify_frontend_probe(401).healthy

    def test_404_is_unhealthy(self):
        assert not classify_frontend_probe(404).healthy


class TestOverallHealthy:
    def test_both_2xx(self):
        assert is_overall_healthy(200, 200)

    def test_backend_auth_frontend_2xx(self):
        assert is_overall_healthy(401, 200)  # backend auth-gated, frontend public

    def test_frontend_401_is_unhealthy(self):
        assert not is_overall_healthy(200, 401)

    def test_none_means_unhealthy(self):
        assert not is_overall_healthy(None, 200)
        assert not is_overall_healthy(200, None)


# ---------------------------------------------------------------------------
# Template generator password hardening
# ---------------------------------------------------------------------------


def test_template_generator_refuses_hardcoded_default():
    """Regression for the CloudFormation MasterUserPassword leak: the
    generator used to emit ``ChangeMe123!`` when the caller forgot to
    supply one. It must now raise instead."""
    from services.template_generator import _require_master_password

    with pytest.raises(ValueError):
        _require_master_password({}, "AppDb")
    with pytest.raises(ValueError):
        _require_master_password({"master_password": ""}, "AppDb")


def test_template_generator_accepts_supplied_value():
    from services.template_generator import _require_master_password

    assert _require_master_password(
        {"master_password": "a-strong-random-value"}, "AppDb"
    ) == "a-strong-random-value"


def test_template_generator_accepts_cfn_dynamic_reference():
    from services.template_generator import _require_master_password

    ref = "{{resolve:secretsmanager:MyDbSecret:SecretString:password}}"
    assert _require_master_password({"master_password": ref}, "AppDb") == ref


# ---------------------------------------------------------------------------
# Canonical persisted fields flowing through the B1 assembler
# ---------------------------------------------------------------------------


class TestPersistedFieldsOverrideHeuristics:
    def test_persisted_degraded_health_overrides_succeeded_default(self):
        """A succeeded deployment ordinarily assembles to HEALTHY. If the
        write-side recorded ``deploymentHealth='degraded'`` (e.g. the
        backend was healthy but the frontend flaked), the summary must
        reflect that, not the naïve status-based default."""
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "user_id": "u1",
                    "status": "succeeded",
                    "url": "https://prod.example.com",
                    "created_at": "2024-01-01T00:00:00",
                    # Persisted finalization fields (B2)
                    "deploymentHealth": "degraded",
                    "monitoringStatus": "available",
                    "costStatus": "pending",
                }
            ],
        )
        assert summary.deployment_health == DeploymentHealth.DEGRADED.value
        assert summary.monitoring_status == MonitoringAvailability.AVAILABLE.value
        assert summary.cost_status == CostAvailability.PENDING.value

    def test_persisted_pending_cost_when_monitoring_available(self):
        """Monitoring data lands faster than AWS cost. The assembler must
        accept this asymmetric state rather than collapsing one to the
        other."""
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "user_id": "u1",
                    "status": "succeeded",
                    "url": "https://prod.example.com",
                    "created_at": "2024-01-01T00:00:00",
                    "deploymentHealth": "healthy",
                    "monitoringStatus": "available",
                    "costStatus": "pending",
                }
            ],
        )
        assert summary.monitoring_status == MonitoringAvailability.AVAILABLE.value
        assert summary.cost_status == CostAvailability.PENDING.value

    def test_invalid_persisted_values_fall_back_to_heuristics(self):
        """A bad value written by a past bad build shouldn't crash the
        summary; we silently fall back to the status-based heuristic."""
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "user_id": "u1",
                    "status": "succeeded",
                    "url": "https://prod.example.com",
                    "created_at": "2024-01-01T00:00:00",
                    "deploymentHealth": "wat",
                    "monitoringStatus": "on-fire",
                    "costStatus": "???",
                }
            ],
        )
        # Fell back cleanly rather than raising
        assert summary.deployment_health == DeploymentHealth.HEALTHY.value
        assert summary.monitoring_status == MonitoringAvailability.AVAILABLE.value
        assert summary.cost_status == CostAvailability.AVAILABLE.value

    def test_failed_with_persisted_unavailable_monitoring(self):
        summary = build_application_summary(
            "a1",
            [
                {
                    "deployment_id": "d1",
                    "app_id": "a1",
                    "user_id": "u1",
                    "status": "failed",
                    "created_at": "2024-01-01T00:00:00",
                    "deploymentHealth": "unhealthy",
                    "monitoringStatus": "unavailable",
                    "costStatus": "unavailable",
                }
            ],
        )
        assert summary.deployment_health == DeploymentHealth.UNHEALTHY.value
        assert summary.monitoring_status == MonitoringAvailability.UNAVAILABLE.value
        assert summary.cost_status == CostAvailability.UNAVAILABLE.value


class TestTimelinePersistedFields:
    def test_timeline_reflects_persisted_health(self):
        t = build_deployment_timeline(
            {
                "deployment_id": "d1",
                "app_id": "a1",
                "status": "succeeded",
                "url": "https://prod.example.com",
                "created_at": "2024-01-01T00:00:00",
                "deploymentHealth": "degraded",
                "monitoringStatus": "available",
                "costStatus": "pending",
            }
        )
        assert t.health == DeploymentHealth.DEGRADED.value
        assert t.monitoring_status == MonitoringAvailability.AVAILABLE.value
        assert t.cost_status == CostAvailability.PENDING.value
        assert t.is_finalized is True

    def test_timeline_uses_persisted_frontend_backend_urls(self):
        """B2 finalization promotes component URLs onto the top-level
        ``frontendUrl`` / ``backendUrl`` fields. The timeline assembler
        should pick them up even when componentRuns[] is empty (because
        the record was re-read from a sparse query projection)."""
        t = build_deployment_timeline(
            {
                "deployment_id": "d1",
                "app_id": "a1",
                "status": "succeeded",
                "frontendUrl": "https://frontend.example.com",
                "backendUrl": "https://api.example.com",
            }
        )
        assert t.frontend_url == "https://frontend.example.com"
        assert t.backend_url == "https://api.example.com"
