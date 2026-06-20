"""Integration tests: verify cost_optimizer_agent and cost_calculator agree on pricing."""

import pytest
from unittest.mock import Mock

from core.aws_pricing import get_pricing
from agents.cost_optimizer_agent import CostOptimizerAgent
from api.core.services.cost_calculator import CostCalculator


class TestPricingIntegration:
    """Ensure both consumers derive values from the same unified pricing source."""

    @pytest.fixture
    def pricing(self):
        return get_pricing()

    @pytest.fixture
    def agent(self):
        return CostOptimizerAgent()

    @pytest.fixture
    def calculator(self):
        return CostCalculator()

    def test_ec2_t3_micro_agreement(self, pricing, agent, calculator):
        """Both modules should compute identical EC2 monthly costs."""
        agent_cost = agent.pricing.ec2_monthly("t3.micro")
        calc_cost = calculator.pricing.ec2_monthly("t3.micro")
        raw = round(pricing.ec2_hourly("t3.micro") * 730, 2)
        assert agent_cost == calc_cost == raw

    def test_rds_t3_micro_agreement(self, pricing, agent, calculator):
        """Both modules should compute identical RDS monthly costs."""
        agent_cost = agent.pricing.rds_monthly("db.t3.micro", 20)
        # calculator exposes per-hour then adds storage manually
        calc_instance = calculator.pricing.rds_hourly("db.t3.micro") * 730
        calc_storage = 20 * calculator.pricing.get("rds_storage_gp3_per_gb")
        calc_cost = round(calc_instance + calc_storage, 2)
        assert agent_cost == calc_cost

    def test_fargate_per_vcpu_gb_agreement(self, agent, calculator):
        """Both should use the same Fargate per-vCPU and per-GB rates."""
        assert agent.pricing.get("fargate_vcpu_per_hour") == calculator.pricing.get("fargate_vcpu_per_hour")
        assert agent.pricing.get("fargate_gb_per_hour") == calculator.pricing.get("fargate_gb_per_hour")

    def test_alb_monthly_agreement(self, agent, calculator):
        """ALB base + LCU pricing should match."""
        agent_alb = agent.pricing.alb_monthly()
        calc_alb = calculator.pricing.alb_monthly()
        assert agent_alb == calc_alb

    def test_lambda_rates_agreement(self, agent, calculator):
        """Lambda request and compute rates should match."""
        assert agent.pricing.get("lambda_requests_per_million") == calculator.pricing.get("lambda_requests_per_million")
        assert agent.pricing.get("lambda_compute_per_gb_second") == calculator.pricing.get("lambda_compute_per_gb_second")

    def test_s3_storage_rate_agreement(self, agent, calculator):
        assert agent.pricing.get("s3_storage_standard_per_gb") == calculator.pricing.get("s3_storage_standard_per_gb")

    def test_cloudfront_rate_agreement(self, agent, calculator):
        assert agent.pricing.get("cloudfront_transfer_first_10tb_per_gb") == calculator.pricing.get("cloudfront_transfer_first_10tb_per_gb")

    def test_no_local_pricing_dict_in_agent(self, agent):
        """Agent should no longer have its own PRICING class attribute."""
        assert not hasattr(CostOptimizerAgent, "PRICING")

    def test_no_local_constants_in_calculator(self, calculator):
        """Calculator should no longer have local pricing constants."""
        assert not hasattr(CostCalculator, "EC2_PRICING")
        assert not hasattr(CostCalculator, "RDS_PRICING")
        assert not hasattr(CostCalculator, "FARGATE_VCPU_PER_HOUR")

    def test_fargate_flat_back_compat_matches_computed(self, agent):
        """Legacy flat-tier keys should produce same result as per-vCPU+GB math."""
        for key in ["fargate_025", "fargate_05", "fargate_1"]:
            flat = agent.pricing.fargate_flat_monthly(key)
            mapping = {"fargate_025": (256, 512), "fargate_05": (512, 1024), "fargate_1": (1024, 2048)}
            cpu, mem = mapping[key]
            computed = agent.pricing.fargate_monthly(cpu, mem)
            assert flat == computed, f"Mismatch for {key}: flat={flat}, computed={computed}"
