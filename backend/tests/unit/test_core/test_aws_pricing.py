"""Unit tests for core.aws_pricing — unified AWS pricing module."""

import pytest
import os
from core.aws_pricing import AWSPricing, get_pricing


class TestAWSPricing:
    """Test suite for the AWSPricing class."""

    def test_default_region_is_us_east_1(self):
        pricing = AWSPricing()
        assert pricing.region == "us-east-1"

    def test_explicit_region(self):
        pricing = AWSPricing("eu-west-1")
        assert pricing.region == "eu-west-1"

    def test_unknown_region_falls_back_to_us_east_1(self):
        pricing = AWSPricing("ap-south-99")
        assert pricing.region == "ap-south-99"
        # Should still have prices because it falls back
        assert pricing.get("fargate_vcpu_per_hour") > 0

    def test_ec2_monthly_t3_micro(self):
        pricing = AWSPricing()
        expected = round(0.0104 * 730, 2)
        assert pricing.ec2_monthly("t3.micro") == expected

    def test_ec2_monthly_unknown_defaults(self):
        pricing = AWSPricing()
        # Unknown instance type should use default rate (0.0104)
        cost = pricing.ec2_monthly("x1.unknown")
        assert cost == round(0.0104 * 730, 2)

    def test_rds_monthly_with_storage(self):
        pricing = AWSPricing()
        instance_cost = round(0.017 * 730, 2)
        storage_cost = 20 * 0.096
        expected = round(instance_cost + storage_cost, 2)
        assert pricing.rds_monthly("db.t3.micro", 20) == expected

    def test_fargate_monthly_x86(self):
        pricing = AWSPricing()
        # 0.5 vCPU, 1 GB, 1 task
        vcpu = 0.5
        memory_gb = 1.0
        expected = round((vcpu * 0.04448 + memory_gb * 0.00489) * 730, 2)
        assert pricing.fargate_monthly(512, 1024, 1) == expected

    def test_fargate_monthly_spot(self):
        pricing = AWSPricing()
        on_demand = pricing.fargate_monthly(512, 1024, 1)
        spot = pricing.fargate_monthly(512, 1024, 1, spot=True)
        assert spot < on_demand

    def test_fargate_monthly_graviton(self):
        pricing = AWSPricing()
        x86 = pricing.fargate_monthly(512, 1024, 1)
        graviton = pricing.fargate_monthly(512, 1024, 1, graviton=True)
        assert graviton < x86

    def test_fargate_monthly_multiple_tasks(self):
        pricing = AWSPricing()
        single = pricing.fargate_monthly(512, 1024, 1)
        triple = pricing.fargate_monthly(512, 1024, 3)
        assert triple == round(single * 3, 2)

    def test_alb_monthly(self):
        pricing = AWSPricing()
        expected = round((0.0225 + 0.008) * 730, 2)
        assert pricing.alb_monthly() == expected

    def test_nat_gateway_monthly_no_data(self):
        pricing = AWSPricing()
        expected = round(0.045 * 730, 2)
        assert pricing.nat_gateway_monthly(0.0) == expected

    def test_nat_gateway_monthly_with_data(self):
        pricing = AWSPricing()
        base = round(0.045 * 730, 2)
        data = 100 * 0.045
        assert pricing.nat_gateway_monthly(100) == round(base + data, 2)

    def test_lambda_monthly(self):
        pricing = AWSPricing()
        invocations = 1_000_000
        duration_ms = 100
        memory_mb = 128
        request_cost = (invocations / 1_000_000) * 0.20
        gb_seconds = (invocations * duration_ms / 1000) * (memory_mb / 1024)
        compute_cost = gb_seconds * 0.0000166667
        expected = round(request_cost + compute_cost, 2)
        assert pricing.lambda_monthly(invocations, duration_ms, memory_mb) == expected

    def test_s3_monthly(self):
        pricing = AWSPricing()
        storage_cost = 100 * 0.023
        expected = round(storage_cost, 2)
        assert pricing.s3_monthly(100) == expected

    def test_cloudfront_monthly(self):
        pricing = AWSPricing()
        transfer_cost = 500 * 0.085
        request_cost = (1_000_000 / 10_000) * 0.0100
        expected = round(transfer_cost + request_cost, 2)
        assert pricing.cloudfront_monthly(500, 1_000_000) == expected

    def test_cloudwatch_monthly(self):
        pricing = AWSPricing()
        alarms = 5 * 0.10
        dashboards = 1 * 3.00
        logs = 10 * 0.50
        expected = round(alarms + dashboards + logs, 2)
        assert pricing.cloudwatch_monthly(5, 1, 10) == expected

    def test_ebs_gp3_monthly(self):
        pricing = AWSPricing()
        storage = 100 * 0.08
        expected = round(storage, 2)
        assert pricing.ebs_gp3_monthly(100) == expected

    def test_ebs_gp3_monthly_with_extra_iops(self):
        pricing = AWSPricing()
        storage = 100 * 0.08
        extra_iops = (5000 - 3000) * 0.005
        expected = round(storage + extra_iops, 2)
        assert pricing.ebs_gp3_monthly(100, iops=5000) == expected

    def test_elasticache_monthly(self):
        pricing = AWSPricing()
        hourly = 0.0126
        expected = round(hourly * 730, 2)
        assert pricing.elasticache_monthly("cache.t3.micro", 1) == expected

    def test_secrets_manager_monthly(self):
        pricing = AWSPricing()
        secrets = 5 * 0.40
        expected = round(secrets, 2)
        assert pricing.secrets_manager_monthly(5) == expected

    def test_aurora_serverless_v2_monthly(self):
        pricing = AWSPricing()
        expected = round(2 * 0.12 * 730, 2)
        assert pricing.aurora_serverless_v2_monthly(2) == expected

    def test_fargate_flat_monthly_back_compat(self):
        pricing = AWSPricing()
        # Legacy flat-tier keys should map to per-vCPU+GB math
        flat = pricing.fargate_flat_monthly("fargate_05")
        computed = pricing.fargate_monthly(512, 1024)
        assert flat == computed

    def test_graviton_savings_pct(self):
        pricing = AWSPricing()
        assert pricing.graviton_savings_pct() == 0.20

    def test_spot_savings_pct(self):
        pricing = AWSPricing()
        assert pricing.spot_savings_pct() == 0.70

    def test_to_dict(self):
        pricing = AWSPricing()
        d = pricing.to_dict()
        assert "ec2" in d
        assert "fargate_vcpu_per_hour" in d
        assert isinstance(d, dict)


class TestGetPricing:
    """Tests for the get_pricing singleton accessor."""

    def test_returns_singleton(self):
        p1 = get_pricing()
        p2 = get_pricing()
        assert p1 is p2

    def test_respects_env_var(self, monkeypatch):
        monkeypatch.setenv("AWS_PRICING_REGION", "eu-west-1")
        # Reset singleton to force re-creation
        import core.aws_pricing as ap
        ap._pricing_instance = None
        p = get_pricing()
        assert p.region == "eu-west-1"
        # Reset back for other tests
        ap._pricing_instance = None
