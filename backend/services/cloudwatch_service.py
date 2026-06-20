"""Optional CloudWatch metrics wrapper with safe fallbacks."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging
from typing import Any, Optional

from aws.session_manager import SessionManager, get_session_manager
from core.feature_flags import get_feature_flags

logger = logging.getLogger(__name__)

_METRICS_CACHE_TTL_SECONDS = 30
_metrics_cache: dict[str, tuple[datetime, dict[str, Any]]] = {}
_metrics_inflight: dict[str, asyncio.Task[dict[str, Any]]] = {}
_metrics_semaphore = asyncio.Semaphore(4)


class CloudWatchService:
    """Fetch CloudWatch metrics when enhanced monitoring is enabled."""

    def __init__(self, session_manager: Optional[SessionManager] = None) -> None:
        self.flags = get_feature_flags()
        self.session_manager = session_manager or get_session_manager()

    async def get_ecs_service_metrics(
        self,
        *,
        account_id: Optional[str],
        app_id: str,
        env_id: str,
        time_range: str = "24h",
        region_name: str = "us-east-1",
        resources: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Get summarized ECS service metrics or a safe zeroed response."""
        if not self.flags.enable_enhanced_monitoring:
            return self._empty_metrics(env_id)

        cache_key = "|".join([
            account_id or "",
            app_id,
            env_id,
            time_range,
            region_name,
        ])
        cached = _metrics_cache.get(cache_key)
        now = datetime.utcnow()
        if cached and (now - cached[0]).total_seconds() < _METRICS_CACHE_TTL_SECONDS:
            return cached[1]

        if cached:
            self._ensure_background_refresh(
                cache_key=cache_key,
                account_id=account_id,
                app_id=app_id,
                env_id=env_id,
                time_range=time_range,
                region_name=region_name,
                resources=resources,
            )
            return cached[1]

        task = _metrics_inflight.get(cache_key)
        if task:
            return await asyncio.shield(task)

        task = asyncio.create_task(
            self._refresh_metrics(
                cache_key=cache_key,
                account_id=account_id,
                app_id=app_id,
                env_id=env_id,
                time_range=time_range,
                region_name=region_name,
                resources=resources,
            )
        )
        _metrics_inflight[cache_key] = task
        try:
            return await asyncio.shield(task)
        finally:
            _metrics_inflight.pop(cache_key, None)

    def _ensure_background_refresh(
        self,
        *,
        cache_key: str,
        account_id: Optional[str],
        app_id: str,
        env_id: str,
        time_range: str,
        region_name: str,
        resources: Optional[dict[str, Any]],
    ) -> None:
        if cache_key in _metrics_inflight:
            return
        task = asyncio.create_task(
            self._refresh_metrics(
                cache_key=cache_key,
                account_id=account_id,
                app_id=app_id,
                env_id=env_id,
                time_range=time_range,
                region_name=region_name,
                resources=resources,
            )
        )
        _metrics_inflight[cache_key] = task

        def _cleanup(done_task: asyncio.Task[dict[str, Any]]) -> None:
            _metrics_inflight.pop(cache_key, None)
            try:
                done_task.result()
            except Exception as exc:
                logger.warning("Background CloudWatch refresh failed: %s", exc)

        task.add_done_callback(_cleanup)

    async def _refresh_metrics(
        self,
        *,
        cache_key: str,
        account_id: Optional[str],
        app_id: str,
        env_id: str,
        time_range: str,
        region_name: str,
        resources: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        async with _metrics_semaphore:
            payload = await asyncio.to_thread(
                self._fetch_ecs_service_metrics_sync,
                account_id,
                app_id,
                env_id,
                time_range,
                region_name,
                resources,
            )
        _metrics_cache[cache_key] = (datetime.utcnow(), payload)
        return payload

    def _fetch_ecs_service_metrics_sync(
        self,
        account_id: Optional[str],
        app_id: str,
        env_id: str,
        time_range: str,
        region_name: str,
        resources: Optional[dict[str, Any]],
    ) -> dict[str, Any]:
        try:
            session = self.session_manager.get_session(
                account_id=account_id,
                session_name="monitoring-metrics",
                region_name=region_name,
            )
            cw = session.client("cloudwatch", region_name=region_name)

            hours = {"1h": 1, "6h": 6, "24h": 24, "7d": 168, "30d": 720}
            total_hours = hours.get(time_range, 24)
            end_time = datetime.utcnow()
            start_time = end_time - timedelta(hours=total_hours)
            period = 300 if total_hours <= 24 else 3600

            dims = [
                {"Name": "ClusterName", "Value": f"opsynth-cluster-{app_id}"},
                {"Name": "ServiceName", "Value": f"opsynth-service-{app_id}"},
            ]

            cpu = self._get_metric_statistics(
                cw,
                namespace="AWS/ECS",
                metric_name="CPUUtilization",
                dimensions=dims,
                start_time=start_time,
                end_time=end_time,
                period=period,
                statistics=["Average", "Maximum"],
            )
            memory = self._get_metric_statistics(
                cw,
                namespace="AWS/ECS",
                metric_name="MemoryUtilization",
                dimensions=dims,
                start_time=start_time,
                end_time=end_time,
                period=period,
                statistics=["Average", "Maximum"],
            )

            normalized_resources = self._normalize_resources(resources)
            alb_dims = self._extract_alb_dimensions(normalized_resources)
            cloudfront_dims = self._extract_cloudfront_dimensions(normalized_resources)
            requests: list[dict[str, Any]] = []
            errors: list[dict[str, Any]] = []
            response_time: list[dict[str, Any]] = []
            direct_error_rate_points: list[dict[str, Any]] = []
            request_source = "none"
            error_source = "none"
            response_source = "none"
            if alb_dims:
                requests = self._get_metric_statistics(
                    cw,
                    namespace="AWS/ApplicationELB",
                    metric_name="RequestCount",
                    dimensions=alb_dims["request_dimensions"],
                    start_time=start_time,
                    end_time=end_time,
                    period=period,
                    statistics=["Sum"],
                ).get("Datapoints", [])
                if requests:
                    request_source = "alb"
                errors = self._get_metric_statistics(
                    cw,
                    namespace="AWS/ApplicationELB",
                    metric_name="HTTPCode_Target_5XX_Count",
                    dimensions=alb_dims["target_dimensions"],
                    start_time=start_time,
                    end_time=end_time,
                    period=period,
                    statistics=["Sum"],
                ).get("Datapoints", [])
                if errors:
                    error_source = "alb"
                response_time = self._get_metric_statistics(
                    cw,
                    namespace="AWS/ApplicationELB",
                    metric_name="TargetResponseTime",
                    dimensions=alb_dims["target_dimensions"],
                    start_time=start_time,
                    end_time=end_time,
                    period=period,
                    statistics=["Average", "Maximum"],
                ).get("Datapoints", [])
                if response_time:
                    response_source = "alb"
            if cloudfront_dims and not any(float(point.get("Sum", 0)) > 0 for point in requests):
                requests = self._get_metric_statistics(
                    cw,
                    namespace="AWS/CloudFront",
                    metric_name="Requests",
                    dimensions=cloudfront_dims,
                    start_time=start_time,
                    end_time=end_time,
                    period=period,
                    statistics=["Sum"],
                ).get("Datapoints", [])
                if requests:
                    request_source = "cloudfront"
            if cloudfront_dims and not response_time:
                response_time = self._get_metric_statistics(
                    cw,
                    namespace="AWS/CloudFront",
                    metric_name="OriginLatency",
                    dimensions=cloudfront_dims,
                    start_time=start_time,
                    end_time=end_time,
                    period=period,
                    statistics=["Average"],
                ).get("Datapoints", [])
                if response_time:
                    response_source = "cloudfront"
            if cloudfront_dims and not errors:
                direct_error_rate_points = self._get_metric_statistics(
                    cw,
                    namespace="AWS/CloudFront",
                    metric_name="TotalErrorRate",
                    dimensions=cloudfront_dims,
                    start_time=start_time,
                    end_time=end_time,
                    period=period,
                    statistics=["Average"],
                ).get("Datapoints", [])
                if direct_error_rate_points:
                    error_source = "cloudfront"

            return self._format_metrics(
                env_id,
                start_time,
                end_time,
                cpu.get("Datapoints", []),
                memory.get("Datapoints", []),
                requests,
                errors,
                response_time,
                direct_error_rate_points=direct_error_rate_points,
                metric_sources={
                    "requestCount": request_source,
                    "errorRate": error_source,
                    "responseTime": response_source,
                },
            )
        except Exception as exc:
            logger.warning("CloudWatch metrics unavailable; returning fallback data: %s", exc)
            return self._empty_metrics(env_id)

    def _get_metric_statistics(
        self,
        client: Any,
        *,
        namespace: str,
        metric_name: str,
        dimensions: list[dict[str, str]],
        start_time: datetime,
        end_time: datetime,
        period: int,
        statistics: list[str],
    ) -> dict[str, Any]:
        return client.get_metric_statistics(
            Namespace=namespace,
            MetricName=metric_name,
            Dimensions=dimensions,
            StartTime=start_time,
            EndTime=end_time,
            Period=period,
            Statistics=statistics,
        )

    def _format_metrics(
        self,
        env_id: str,
        start_time: datetime,
        end_time: datetime,
        cpu_points: list[dict[str, Any]],
        mem_points: list[dict[str, Any]],
        request_points: list[dict[str, Any]],
        error_points: list[dict[str, Any]],
        response_points: list[dict[str, Any]],
        *,
        direct_error_rate_points: Optional[list[dict[str, Any]]] = None,
        metric_sources: Optional[dict[str, str]] = None,
    ) -> dict[str, Any]:
        """Normalize CloudWatch datapoints to dashboard payload."""
        cpu_avg = round(sum(p["Average"] for p in cpu_points) / max(len(cpu_points), 1), 1) if cpu_points else 0
        cpu_p95 = round(max((p["Maximum"] for p in cpu_points), default=0), 1)
        mem_avg = round(sum(p["Average"] for p in mem_points) / max(len(mem_points), 1), 1) if mem_points else 0
        request_points = self._coalesce_zero_series(request_points)
        requests = round(sum(p.get("Sum", 0) for p in request_points))
        errors = round(sum(p.get("Sum", 0) for p in error_points))
        if direct_error_rate_points:
            error_rate = round(
                sum(float(point.get("Average", 0)) for point in direct_error_rate_points) / max(len(direct_error_rate_points), 1),
                2,
            )
            error_rate_series = self._to_series("Error Rate", "%", direct_error_rate_points, "Average")
        else:
            error_rate = round((errors / requests) * 100, 2) if requests else 0
            error_rate_series = self._to_series(
                "Error Rate",
                "%",
                self._to_error_rate_points(request_points, error_points),
                "value",
            )
        return {
            "envId": env_id,
            "periodStart": start_time.isoformat(),
            "periodEnd": end_time.isoformat(),
            "cpuAvg": cpu_avg,
            "cpuP95": cpu_p95,
            "memoryAvg": mem_avg,
            "requests": requests,
            "errorRate": error_rate,
            "costUsd": 0,
            "metricSources": metric_sources or {
                "requestCount": "none",
                "errorRate": "none",
                "responseTime": "none",
            },
            "series": [
                self._to_series("CPU Utilization", "%", cpu_points, "Average"),
                self._to_series("Memory Utilization", "%", mem_points, "Average"),
                self._to_series("Request Count", "requests", request_points, "Sum"),
                error_rate_series,
                self._to_series("Response Time", "ms", response_points, "Average", multiplier=1000),
            ],
        }

    def _coalesce_zero_series(
        self,
        datapoints: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """CloudWatch omits datapoints instead of reporting zeros for some ALB metrics.

        Returning an empty list keeps the summary at zero, but a non-empty list with only
        zero values is still useful to the chart layer and avoids treating the whole
        series as absent.
        """
        if not datapoints:
            return []
        if any(float(point.get("Sum", 0)) > 0 for point in datapoints):
            return datapoints
        return [
            {
                **point,
                "Sum": float(point.get("Sum", 0)),
            }
            for point in datapoints
        ]

    def _to_series(
        self,
        name: str,
        unit: str,
        datapoints: list[dict[str, Any]],
        value_key: str,
        *,
        multiplier: float = 1,
    ) -> dict[str, Any]:
        ordered = sorted(datapoints, key=lambda point: point.get("Timestamp", datetime.min))
        return {
            "name": name,
            "unit": unit,
            "dataPoints": [
                {
                    "timestamp": point["Timestamp"].isoformat(),
                    "value": round(float(point.get(value_key, 0)) * multiplier, 2),
                }
                for point in ordered
            ],
        }

    def _to_error_rate_points(
        self,
        request_points: list[dict[str, Any]],
        error_points: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        requests_by_ts = {
            point["Timestamp"]: float(point.get("Sum", 0))
            for point in request_points
        }
        errors_by_ts = {
            point["Timestamp"]: float(point.get("Sum", 0))
            for point in error_points
        }
        points = []
        for timestamp in sorted(set(requests_by_ts) | set(errors_by_ts)):
            requests = requests_by_ts.get(timestamp, 0)
            errors = errors_by_ts.get(timestamp, 0)
            points.append({
                "Timestamp": timestamp,
                "value": round((errors / requests) * 100, 2) if requests else 0,
            })
        return points

    def _normalize_resources(self, resources: Any) -> dict[str, Any]:
        """Accept either a dict of hints or a provisioned-resource list."""
        if isinstance(resources, dict):
            return resources
        if not isinstance(resources, list):
            return {}

        normalized: dict[str, Any] = {}
        for raw in resources:
            if not isinstance(raw, dict):
                continue
            resource_type = raw.get("type")
            if resource_type == "s3":
                normalized["s3_bucket_name"] = raw.get("name", "")
            elif resource_type == "cloudfront":
                normalized["cloudfront_distribution_id"] = raw.get("name", "")
                normalized["cloudfront_domain"] = raw.get("dns_name", "")
            elif resource_type == "ecr":
                normalized["ecr_repository_uri"] = raw.get("uri", "")
            elif resource_type == "ecs_cluster":
                normalized["ecs_cluster_name"] = raw.get("name", "")
            elif resource_type == "ecs_service":
                normalized["ecs_service_name"] = raw.get("name", "")
            elif resource_type == "alb":
                normalized["load_balancer_arn"] = raw.get("arn", "")
            elif resource_type == "target_group":
                normalized["target_group_arn"] = raw.get("arn", "")
            elif resource_type == "logs":
                normalized["log_group_name"] = raw.get("name", "")
            elif resource_type == "task_definition":
                normalized["task_definition_arn"] = raw.get("arn", "")
        return normalized

    def _extract_alb_dimensions(self, resources: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
        load_balancer_arn = resources.get("load_balancer_arn") or resources.get("load_balancer")
        target_group_arn = resources.get("target_group_arn") or resources.get("target_group")
        if not load_balancer_arn:
            return {}

        load_balancer_suffix = self._extract_arn_suffix(load_balancer_arn, "loadbalancer/")
        if not load_balancer_suffix:
            return {}

        request_dimensions = [{"Name": "LoadBalancer", "Value": load_balancer_suffix}]

        target_dimensions = list(request_dimensions)
        target_group_suffix = self._extract_arn_suffix(target_group_arn, "targetgroup/")
        if target_group_suffix:
            target_dimensions = [
                *request_dimensions,
                {"Name": "TargetGroup", "Value": target_group_suffix},
            ]

        return {
            "request_dimensions": request_dimensions,
            "target_dimensions": target_dimensions,
        }

    def _extract_cloudfront_dimensions(self, resources: dict[str, Any]) -> list[dict[str, str]]:
        distribution_id = resources.get("cloudfront_distribution_id") or resources.get("distribution_id")
        if not distribution_id:
            return []
        return [
            {"Name": "DistributionId", "Value": str(distribution_id)},
            {"Name": "Region", "Value": "Global"},
        ]

    def _extract_arn_suffix(self, arn: str, marker: str) -> str:
        if marker not in arn:
            return ""
        return arn.split(marker, 1)[1]

    def _empty_metrics(self, env_id: str) -> dict[str, Any]:
        """Return a zeroed monitoring payload."""
        return {
            "envId": env_id,
            "periodStart": "",
            "periodEnd": "",
            "cpuAvg": 0,
            "cpuP95": 0,
            "memoryAvg": 0,
            "requests": 0,
            "errorRate": 0,
            "costUsd": 0,
            "series": [
                {"name": "CPU Utilization", "unit": "%", "dataPoints": []},
                {"name": "Memory Utilization", "unit": "%", "dataPoints": []},
                {"name": "Request Count", "unit": "requests", "dataPoints": []},
                {"name": "Error Rate", "unit": "%", "dataPoints": []},
                {"name": "Response Time", "unit": "ms", "dataPoints": []},
            ],
        }
