"""
Unified AWS Pricing module — single source of truth for cost estimation.

Provides on-demand pricing for US East (N. Virginia) region by default.
Set AWS_PRICING_REGION env var to override.

All prices are in USD.  Monthly estimates use 730 hours/month.
"""

import os
from typing import Dict, Optional


class AWSPricing:
    """Centralized AWS on-demand pricing with optional region awareness."""

    HOURS_PER_MONTH = 730

    # ------------------------------------------------------------------
    # Region mapping — add new regions here as needed.
    # Keys are pricing-region identifiers used by AWS (e.g. 'us-east-1').
    # ------------------------------------------------------------------
    _REGIONAL: Dict[str, Dict] = {
        "us-east-1": {
            # EC2 (Linux, on-demand, per hour)
            "ec2": {
                "t2.micro": 0.0116,
                "t2.small": 0.023,
                "t2.medium": 0.0464,
                "t3.micro": 0.0104,
                "t3.small": 0.0208,
                "t3.medium": 0.0416,
                "t3.large": 0.0832,
                "t3.xlarge": 0.1664,
                "t3.2xlarge": 0.3328,
                "t4g.micro": 0.0084,
                "t4g.small": 0.0168,
                "t4g.medium": 0.0336,
                "t4g.large": 0.0672,
                "c6g.medium": 0.034,
                "c6g.large": 0.068,
                "m6g.medium": 0.0385,
                "m6g.large": 0.077,
            },
            # RDS (on-demand, per hour)
            "rds": {
                "db.t2.micro": 0.018,
                "db.t2.small": 0.036,
                "db.t3.micro": 0.017,
                "db.t3.small": 0.034,
                "db.t3.medium": 0.068,
                "db.t4g.micro": 0.014,
                "db.t4g.small": 0.028,
                "db.t4g.medium": 0.056,
            },
            # RDS / Aurora Storage
            "rds_storage_gp2_per_gb": 0.115,   # legacy
            "rds_storage_gp3_per_gb": 0.096,  # current default
            # S3
            "s3_storage_standard_per_gb": 0.023,      # first 50 TB
            "s3_storage_ia_per_gb": 0.0125,            # Infrequent Access
            "s3_storage_glacier_per_gb": 0.004,        # Glacier Flexible
            "s3_requests_put_per_1000": 0.005,
            "s3_requests_get_per_1000": 0.0004,
            # CloudFront
            "cloudfront_transfer_first_10tb_per_gb": 0.085,
            "cloudfront_requests_https_per_10000": 0.0100,
            # Route 53
            "route53_hosted_zone_per_month": 0.50,
            "route53_queries_per_million": 0.40,
            # ECS Fargate (Linux / x86)
            "fargate_vcpu_per_hour": 0.04448,
            "fargate_gb_per_hour": 0.00489,
            # ECS Fargate Spot (Linux / x86) — ~70 % off
            "fargate_spot_vcpu_per_hour": 0.01335,
            "fargate_spot_gb_per_hour": 0.00147,
            # ECS Fargate (Linux / ARM — Graviton)
            "fargate_graviton_vcpu_per_hour": 0.0336,
            "fargate_graviton_gb_per_hour": 0.003675,
            # ECR
            "ecr_storage_per_gb": 0.10,
            "ecr_push_per_1000": 0.0,  # free
            # NAT Gateway
            "nat_gateway_per_hour": 0.045,
            "nat_gateway_data_processing_per_gb": 0.045,
            # Lambda
            "lambda_requests_per_million": 0.20,
            "lambda_compute_per_gb_second": 0.0000166667,
            # ELB / ALB
            "elb_alb_per_hour": 0.0225,
            "elb_alb_lcu_per_hour": 0.008,
            "elb_nlb_per_hour": 0.0225,
            # CloudWatch
            "cloudwatch_alarm_per_month": 0.10,
            "cloudwatch_dashboard_per_month": 3.00,
            "cloudwatch_logs_ingestion_per_gb": 0.50,
            # EBS
            "ebs_gp3_per_gb_month": 0.08,
            "ebs_gp3_iops_over_3000_per_iops_month": 0.005,  # per IOPS over 3,000
            "ebs_gp3_throughput_over_125_per_mbps_month": 0.04,
            "ebs_io2_per_gb_month": 0.125,
            # ElastiCache (on-demand, per hour)
            "elasticache_t3_micro": 0.0126,
            "elasticache_t3_small": 0.0252,
            "elasticache_t4g_micro": 0.0102,
            "elasticache_t4g_small": 0.0204,
            # SQS
            "sqs_requests_per_million": 0.40,
            # SNS
            "sns_publishes_per_million": 0.50,
            "sns_deliveries_per_million": 0.50,
            # Secrets Manager
            "secrets_manager_secret_per_month": 0.40,
            "secrets_manager_api_calls_per_10000": 0.05,
            # Aurora Serverless v2 (ACU = 2 vCPU + 4 GB)
            "aurora_serverless_v2_acu_per_hour": 0.12,
            # Graviton discount heuristic (for recommendations)
            "graviton_savings_vs_x86": 0.20,  # ~20 % cheaper
            # Reserved Instance / Savings Plan heuristic
            "reserved_1_year_savings": 0.30,
            "savings_plan_1_year_compute_savings": 0.20,
            # Spot instance heuristic
            "spot_savings_vs_on_demand": 0.70,
        },
    }

    def __init__(self, region: Optional[str] = None):
        self.region = (region or os.getenv("AWS_PRICING_REGION", "us-east-1")).lower()
        self._prices = self._REGIONAL.get(self.region, self._REGIONAL["us-east-1"])

    # ------------------------------------------------------------------
    # Convenience accessors
    # ------------------------------------------------------------------
    def get(self, key: str, default: float = 0.0) -> float:
        return self._prices.get(key, default)

    def ec2_hourly(self, instance_type: str) -> float:
        return self._prices["ec2"].get(instance_type, 0.0104)

    def ec2_monthly(self, instance_type: str) -> float:
        return round(self.ec2_hourly(instance_type) * self.HOURS_PER_MONTH, 2)

    def rds_hourly(self, instance_class: str) -> float:
        return self._prices["rds"].get(instance_class, 0.017)

    def rds_monthly(self, instance_class: str, storage_gb: int = 20, storage_type: str = "gp3") -> float:
        instance_cost = self.rds_hourly(instance_class) * self.HOURS_PER_MONTH
        storage_rate = self._prices.get(f"rds_storage_{storage_type}_per_gb", self._prices["rds_storage_gp3_per_gb"])
        storage_cost = storage_gb * storage_rate
        return round(instance_cost + storage_cost, 2)

    def fargate_monthly(self, cpu_units: int, memory_mb: int, task_count: int = 1, spot: bool = False, graviton: bool = False) -> float:
        """
        Compute monthly Fargate cost from CPU units and memory MB.

        Args:
            cpu_units: CPU in milli-CPU (e.g. 256 = 0.25 vCPU, 512 = 0.5 vCPU)
            memory_mb: Memory in MB (e.g. 512, 1024)
            task_count: Number of tasks running 24/7
            spot: Use Fargate Spot pricing
            graviton: Use Graviton (ARM) pricing
        """
        vcpu = cpu_units / 1024
        memory_gb = memory_mb / 1024

        if spot:
            vcpu_rate = self._prices["fargate_spot_vcpu_per_hour"]
            mem_rate = self._prices["fargate_spot_gb_per_hour"]
        elif graviton:
            vcpu_rate = self._prices["fargate_graviton_vcpu_per_hour"]
            mem_rate = self._prices["fargate_graviton_gb_per_hour"]
        else:
            vcpu_rate = self._prices["fargate_vcpu_per_hour"]
            mem_rate = self._prices["fargate_gb_per_hour"]

        monthly = (vcpu * vcpu_rate + memory_gb * mem_rate) * self.HOURS_PER_MONTH * task_count
        return round(monthly, 2)

    def alb_monthly(self, alb_count: int = 1, estimated_lcus: int = 1) -> float:
        base = alb_count * self._prices["elb_alb_per_hour"] * self.HOURS_PER_MONTH
        lcu = alb_count * estimated_lcus * self._prices["elb_alb_lcu_per_hour"] * self.HOURS_PER_MONTH
        return round(base + lcu, 2)

    def nat_gateway_monthly(self, data_gb: float = 0.0) -> float:
        base = self._prices["nat_gateway_per_hour"] * self.HOURS_PER_MONTH
        data = data_gb * self._prices["nat_gateway_data_processing_per_gb"]
        return round(base + data, 2)

    def lambda_monthly(self, invocations: int, avg_duration_ms: float = 100, memory_mb: int = 128) -> float:
        request_cost = (invocations / 1_000_000) * self._prices["lambda_requests_per_million"]
        gb_seconds = (invocations * avg_duration_ms / 1000) * (memory_mb / 1024)
        compute_cost = gb_seconds * self._prices["lambda_compute_per_gb_second"]
        return round(request_cost + compute_cost, 2)

    def s3_monthly(self, storage_gb: float, get_requests: int = 0, put_requests: int = 0) -> float:
        storage_cost = storage_gb * self._prices["s3_storage_standard_per_gb"]
        get_cost = (get_requests / 1000) * self._prices["s3_requests_get_per_1000"]
        put_cost = (put_requests / 1000) * self._prices["s3_requests_put_per_1000"]
        return round(storage_cost + get_cost + put_cost, 2)

    def cloudfront_monthly(self, transfer_gb: float, https_requests: int = 0) -> float:
        # Simplified first-tier pricing; expand for tiered if needed
        transfer_cost = transfer_gb * self._prices["cloudfront_transfer_first_10tb_per_gb"]
        request_cost = (https_requests / 10_000) * self._prices["cloudfront_requests_https_per_10000"]
        return round(transfer_cost + request_cost, 2)

    def cloudwatch_monthly(self, alarm_count: int = 0, dashboard_count: int = 0, logs_ingestion_gb: float = 0.0) -> float:
        alarms = alarm_count * self._prices["cloudwatch_alarm_per_month"]
        dashboards = dashboard_count * self._prices["cloudwatch_dashboard_per_month"]
        logs = logs_ingestion_gb * self._prices["cloudwatch_logs_ingestion_per_gb"]
        return round(alarms + dashboards + logs, 2)

    def ebs_gp3_monthly(self, size_gb: int, iops: int = 3000, throughput_mbps: int = 125) -> float:
        storage = size_gb * self._prices["ebs_gp3_per_gb_month"]
        extra_iops = max(0, iops - 3000) * self._prices["ebs_gp3_iops_over_3000_per_iops_month"]
        extra_throughput = max(0, throughput_mbps - 125) * self._prices["ebs_gp3_throughput_over_125_per_mbps_month"]
        return round(storage + extra_iops + extra_throughput, 2)

    def elasticache_monthly(self, node_type: str, node_count: int = 1) -> float:
        hourly = self._prices.get(f"elasticache_{node_type.replace('.', '_').lower()}", 0.0126)
        return round(hourly * self.HOURS_PER_MONTH * node_count, 2)

    def secrets_manager_monthly(self, secret_count: int, api_calls: int = 0) -> float:
        secrets = secret_count * self._prices["secrets_manager_secret_per_month"]
        calls = (api_calls / 10_000) * self._prices["secrets_manager_api_calls_per_10000"]
        return round(secrets + calls, 2)

    def aurora_serverless_v2_monthly(self, acu: float) -> float:
        """ACU = Aurora Capacity Unit (2 vCPU + 4 GB)."""
        return round(acu * self._prices["aurora_serverless_v2_acu_per_hour"] * self.HOURS_PER_MONTH, 2)

    # ------------------------------------------------------------------
    # Recommendation heuristics
    # ------------------------------------------------------------------
    def graviton_savings_pct(self) -> float:
        return self._prices["graviton_savings_vs_x86"]

    def spot_savings_pct(self) -> float:
        return self._prices["spot_savings_vs_on_demand"]

    def reserved_savings_pct(self) -> float:
        return self._prices["reserved_1_year_savings"]

    def savings_plan_savings_pct(self) -> float:
        return self._prices["savings_plan_1_year_compute_savings"]

    # ------------------------------------------------------------------
    # Back-compat helpers (mimic old flat-tier keys used by cost_optimizer_agent)
    # ------------------------------------------------------------------
    def fargate_flat_monthly(self, size_key: str) -> float:
        """
        Legacy helper that maps old flat-tier keys to per-vCPU+GB math.
        """
        mapping = {
            "fargate_025": (256, 512),
            "fargate_05": (512, 1024),
            "fargate_1": (1024, 2048),
            "fargate_small": (512, 1024),   # alias
            "fargate_medium": (1024, 2048),  # alias
        }
        cpu, mem = mapping.get(size_key, (512, 1024))
        return self.fargate_monthly(cpu, mem)

    # ------------------------------------------------------------------
    # Expose raw dict for consumers that still need it during migration
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict:
        return self._prices.copy()


# Singleton accessor — most consumers should use this.
_pricing_instance: Optional[AWSPricing] = None


def get_pricing(region: Optional[str] = None) -> AWSPricing:
    """Return a (cached) AWSPricing instance for the given region."""
    global _pricing_instance
    target = (region or os.getenv("AWS_PRICING_REGION", "us-east-1")).lower()
    if _pricing_instance is None or _pricing_instance.region != target:
        _pricing_instance = AWSPricing(target)
    return _pricing_instance
