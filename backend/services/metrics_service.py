"""Optional metrics aggregation service."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from core.feature_flags import get_feature_flags
from core.models import MetricsCostSummary
from services.cloudwatch_service import CloudWatchService


class MetricsService:
    """Enhanced metrics and cost aggregation with graceful fallback."""

    def __init__(
        self,
        firestore_db: Optional[Any] = None,
        cloudwatch_service: Optional[CloudWatchService] = None,
    ) -> None:
        self.firestore_db = firestore_db
        self.cloudwatch_service = cloudwatch_service or CloudWatchService()
        self.flags = get_feature_flags()

    async def get_environment_metrics(
        self,
        *,
        account_id: Optional[str],
        app_id: str,
        env_id: str,
        time_range: str = "24h",
        region_name: str = "us-east-1",
        resources: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Return enhanced metrics or a safe fallback payload."""
        metrics = await self.cloudwatch_service.get_ecs_service_metrics(
            account_id=account_id,
            app_id=app_id,
            env_id=env_id,
            time_range=time_range,
            region_name=region_name,
            resources=resources,
        )

        if not self.flags.enable_enhanced_monitoring:
            return metrics

        if self.firestore_db:
            try:
                summary = MetricsCostSummary(
                    summary_id=f"{app_id}-{env_id}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                    tenant_id=self.flags.default_tenant_id,
                    app_id=app_id,
                    env_id=env_id,
                    period_start=datetime.utcnow(),
                    period_end=datetime.utcnow(),
                    cpu_avg=metrics["cpuAvg"],
                    memory_avg=metrics["memoryAvg"],
                    requests=metrics["requests"],
                    error_rate=metrics["errorRate"],
                    cost_usd=metrics["costUsd"],
                )
                self.firestore_db.collection("metrics_cost_summaries").document(summary.summary_id).set(
                    summary.to_firestore()
                )
            except Exception:
                pass

        return metrics
