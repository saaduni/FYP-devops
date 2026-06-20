"""Cost Optimizer Agent for recommending cost-effective configurations."""

import os
from typing import Any, Dict, List, Optional
from core.models import DeploymentSpecification, AppType
from core.aws_pricing import get_pricing
try:
    from core.log_streamer import FirestoreLogStreamer
except ImportError:
    try:
        from backend.core.log_streamer import FirestoreLogStreamer
    except ImportError:
        class FirestoreLogStreamer:
            @staticmethod
            def log(*args, **kwargs): pass


class CostOptimizerAgent:
    """Recommends cost-effective configurations using AI."""

    def __init__(self, ai_service=None):
        """
        Initialize Cost Optimizer Agent.

        Args:
            ai_service: Optional AI service for intelligent cost optimization
        """
        self.ai_service = ai_service
        self.pricing = get_pricing()

    def _compute_cost_floor(self, spec: DeploymentSpecification) -> float:
        """
        Return the minimum realistic monthly cost for a deployment with the
        given resource types.  This prevents LLM hallucination of $0 or $5
        estimates for deployments that necessarily include billable AWS
        resources (ALB, Fargate, NAT Gateway, RDS, etc.).
        """
        floor = 0.0
        resource_types = {r.get("type", "").lower() for r in spec.resources}

        # Base: any ECS deployment needs Fargate + ALB
        if "ecs" in resource_types:
            floor += self.pricing.fargate_monthly(512, 1024)  # 0.5 vCPU, 1 GB
            floor += self.pricing.alb_monthly()                # ~$22.28

        # RDS is never free
        if "rds" in resource_types:
            floor += self.pricing.rds_monthly("db.t3.micro", storage_gb=20)

        # NAT Gateway
        if "nat_gateway" in resource_types:
            floor += self.pricing.nat_gateway_monthly()

        # EC2 (minimum t3.micro)
        if "ec2" in resource_types:
            floor += self.pricing.ec2_monthly("t3.micro")

        # CloudWatch (at least 1 dashboard + a few alarms)
        if spec.monitoring_config:
            floor += self.pricing.cloudwatch_monthly(alarm_count=3, dashboard_count=1)

        # Route53 hosted zone
        if "route53" in resource_types:
            floor += self.pricing.get("route53_hosted_zone_per_month")

        return round(floor, 2)

    async def estimate_costs(
        self,
        spec: DeploymentSpecification,
        deployment_plan: Optional[Dict[str, Any]] = None,
        code_analysis: Optional[Dict[str, Any]] = None,
        deployment_id: str = ""
    ) -> Dict[str, Any]:
        """
        Calculate estimated monthly costs by service using AI.

        Returns:
            Dict with cost estimate and recommendations

        Args:
            spec: Deployment specification to analyze
            deployment_plan: Optional deployment plan from planner
            code_analysis: Optional code analysis for context
            deployment_id: ID of the deployment for log streaming
        """
        # AI cost optimization enabled by default
        use_ai_costs = os.getenv("USE_AI_COST_OPTIMIZER", "true").lower() in ("1", "true", "yes")

        if use_ai_costs and self.ai_service and deployment_plan and code_analysis:
            FirestoreLogStreamer.log(deployment_id, "cost_estimation", "Analyzing architectural layout and traffic profiles to estimate monthly AWS cost projections...")
            try:
                ai_cost_analysis = await self.ai_service.cost_optimization_decision(
                    deployment_plan=deployment_plan,
                    code_analysis=code_analysis
                )

                # Guard against LLM hallucinating unrealistically low costs.
                # A real ECS+ALB deployment cannot be cheaper than the minimum
                # AWS pricing for those resources.
                floor = self._compute_cost_floor(spec)
                ai_total = ai_cost_analysis.get("total_monthly_cost", 0)
                if ai_total < floor:
                    FirestoreLogStreamer.log(deployment_id, "cost_estimation", f"AI estimate (${ai_total:.2f}) below realistic floor (${floor:.2f}) — applying floor adjustment", level="warning")
                    ai_cost_analysis["total_monthly_cost"] = floor
                    ai_cost_analysis["_cost_floor_applied"] = floor

                savings = sum(r.get('savings', 0) for r in ai_cost_analysis.get('recommendations', []))
                FirestoreLogStreamer.log(deployment_id, "cost_estimation", f"Total estimated AWS cost: ${ai_cost_analysis.get('total_monthly_cost', 0):.2f}/month. Identified ${savings:.2f}/month in potential savings.")

                return ai_cost_analysis

            except Exception as e:
                FirestoreLogStreamer.log(deployment_id, "cost_estimation", f"AI cost optimization failed, falling back to rule-based estimation: {e}", level="warning")

        else:
            FirestoreLogStreamer.log(deployment_id, "cost_estimation", "AI Engine unavailable or disabled, executing standard rule-based heuristic cost estimation.")

        # Fallback to rule-based cost estimation
        costs = {}

        # Estimate costs for each resource
        for resource in spec.resources:
            resource_type = resource.get("type", "").lower()
            resource_name = resource.get("name", resource_type)

            if resource_type == "ec2":
                instance_type = resource.get("instance_type", "t3.micro")
                costs[f"ec2_{resource_name}"] = self.pricing.ec2_monthly(instance_type)

            elif resource_type == "rds":
                instance_class = resource.get("instance_class", "db.t3.micro")
                storage_gb = resource.get("allocated_storage", 20)
                costs[f"rds_{resource_name}"] = self.pricing.rds_monthly(instance_class, storage_gb)

            elif resource_type == "s3":
                storage_gb = resource.get("estimated_storage_gb", 10)
                costs[f"s3_{resource_name}"] = self.pricing.s3_monthly(storage_gb)

            elif resource_type == "cloudfront":
                transfer_gb = resource.get("estimated_transfer_gb", 100)
                costs[f"cloudfront_{resource_name}"] = self.pricing.cloudfront_monthly(transfer_gb)

            elif resource_type == "route53":
                costs[f"route53_{resource_name}"] = self.pricing.get("route53_hosted_zone_per_month")

            elif resource_type == "ecs":
                cpu = resource.get("task_cpu", resource.get("cpu", 512))
                memory = resource.get("task_memory", resource.get("memory", 1024))
                task_count = resource.get("desired_count", 1)
                costs[f"ecs_{resource_name}"] = self.pricing.fargate_monthly(cpu, memory, task_count)

            elif resource_type == "lambda":
                monthly_invocations = resource.get("estimated_invocations", 1000000)
                avg_duration_ms = resource.get("avg_duration_ms", 100)
                memory_mb = resource.get("memory_mb", 128)
                costs[f"lambda_{resource_name}"] = self.pricing.lambda_monthly(
                    monthly_invocations, avg_duration_ms, memory_mb
                )

            elif resource_type in ["alb", "nlb", "elb"]:
                costs[f"elb_{resource_name}"] = self.pricing.alb_monthly()

            elif resource_type == "ecr":
                storage_gb = resource.get("estimated_storage_gb", 1)
                costs[f"ecr_{resource_name}"] = storage_gb * self.pricing.get("ecr_storage_per_gb")

            elif resource_type == "iam_role":
                costs[f"iam_{resource_name}"] = 0.0

            elif resource_type == "nat_gateway":
                data_gb = resource.get("estimated_data_gb", 0.0)
                costs[f"nat_gateway_{resource_name}"] = self.pricing.nat_gateway_monthly(data_gb)

            elif resource_type == "ebs":
                size_gb = resource.get("size_gb", 20)
                costs[f"ebs_{resource_name}"] = self.pricing.ebs_gp3_monthly(size_gb)

            elif resource_type == "elasticache":
                node_type = resource.get("node_type", "cache.t3.micro")
                node_count = resource.get("node_count", 1)
                costs[f"elasticache_{resource_name}"] = self.pricing.elasticache_monthly(node_type, node_count)

            elif resource_type == "secrets_manager":
                secret_count = resource.get("secret_count", 1)
                api_calls = resource.get("api_calls", 0)
                costs[f"secrets_manager_{resource_name}"] = self.pricing.secrets_manager_monthly(secret_count, api_calls)

        # Add CloudWatch monitoring costs
        monitoring_config = spec.monitoring_config
        if monitoring_config:
            alarm_count = monitoring_config.get("alarm_count", 5)
            dashboard_count = monitoring_config.get("dashboard_count", 1)
            logs_gb = monitoring_config.get("logs_ingestion_gb", 0.0)
            costs["cloudwatch"] = self.pricing.cloudwatch_monthly(alarm_count, dashboard_count, logs_gb)

        total_cost = sum(costs.values())
        
        return {
            "total_monthly_cost": total_cost,
            "breakdown": costs,
            "recommendations": [],
            "reasoning": "Rule-based deterministic estimation"
        }

    async def recommend_optimizations(
        self,
        spec: DeploymentSpecification
    ) -> List[Dict[str, Any]]:
        """
        Suggest cost-saving alternatives.

        Returns list of recommendations, each containing:
        - current_config: Current resource configuration
        - suggested_config: Optimized configuration
        - estimated_savings: Monthly cost savings in USD
        - trade_offs: Performance or feature trade-offs

        Args:
            spec: Deployment specification to analyze
        """
        recommendations = []

        for resource in spec.resources:
            resource_type = resource.get("type", "").lower()
            resource_name = resource.get("name", resource_type)

            if resource_type == "ec2":
                instance_type = resource.get("instance_type", "t3.micro")
                current_cost = self.pricing.ec2_monthly(instance_type)

                # Recommend t3 over t2 for better price/performance
                if instance_type.startswith("t2."):
                    t3_equivalent = instance_type.replace("t2.", "t3.")
                    new_cost = self.pricing.ec2_monthly(t3_equivalent)
                    if new_cost < current_cost:
                        recommendations.append({
                            "resource": resource_name,
                            "current_config": {"instance_type": instance_type},
                            "suggested_config": {"instance_type": t3_equivalent},
                            "estimated_savings": round(current_cost - new_cost, 2),
                            "trade_offs": "None - T3 instances offer better performance at lower cost"
                        })

                # Recommend Graviton (t4g) for compatible workloads
                if instance_type.startswith("t3."):
                    t4g_equivalent = instance_type.replace("t3.", "t4g.")
                    graviton_cost = self.pricing.ec2_monthly(t4g_equivalent)
                    if graviton_cost < current_cost:
                        savings = current_cost * self.pricing.graviton_savings_pct()
                        recommendations.append({
                            "resource": resource_name,
                            "current_config": {"instance_type": instance_type},
                            "suggested_config": {"instance_type": t4g_equivalent},
                            "estimated_savings": round(savings, 2),
                            "trade_offs": "ARM-based Graviton offers ~20% better price/performance; verify app compatibility"
                        })

                # Recommend spot instances for non-critical workloads
                if not resource.get("spot_instance", False):
                    spot_savings = current_cost * self.pricing.spot_savings_pct()
                    recommendations.append({
                        "resource": resource_name,
                        "current_config": {"pricing_model": "on-demand"},
                        "suggested_config": {"pricing_model": "spot"},
                        "estimated_savings": round(spot_savings, 2),
                        "trade_offs": "Spot instances can be interrupted with 2-minute notice"
                    })

            elif resource_type == "rds":
                instance_class = resource.get("instance_class", "db.t3.micro")
                environment = spec.intent.configuration.get("environment", "production")
                current_cost = self.pricing.rds_monthly(instance_class)

                # Recommend smaller instance for dev/test environments
                if environment in ["dev", "test", "staging"] and not instance_class.endswith(".micro"):
                    suggested_class = instance_class.rsplit(".", 1)[0] + ".micro"
                    new_cost = self.pricing.rds_monthly(suggested_class)
                    if new_cost < current_cost:
                        recommendations.append({
                            "resource": resource_name,
                            "current_config": {"instance_class": instance_class},
                            "suggested_config": {"instance_class": suggested_class},
                            "estimated_savings": round(current_cost - new_cost, 2),
                            "trade_offs": f"Suitable for {environment} environment with lower traffic"
                        })

                # Recommend Aurora Serverless v2 for variable workloads
                if environment == "production" and not resource.get("serverless", False):
                    # Approximate: 1 ACU ~= db.t3.micro-ish capacity
                    acu_estimate = max(1, resource.get("min_acu", 1))
                    aurora_cost = self.pricing.aurora_serverless_v2_monthly(acu_estimate)
                    if aurora_cost < current_cost:
                        recommendations.append({
                            "resource": resource_name,
                            "current_config": {"engine": "RDS", "instance_class": instance_class},
                            "suggested_config": {"engine": "Aurora Serverless v2", "min_acu": acu_estimate},
                            "estimated_savings": round(current_cost - aurora_cost, 2),
                            "trade_offs": "Auto-scaling capacity; ideal for variable workloads; slight cold-start latency"
                        })

                # Recommend Graviton RDS where applicable
                if instance_class.startswith("db.t3."):
                    t4g_equivalent = instance_class.replace("db.t3.", "db.t4g.")
                    graviton_cost = self.pricing.rds_monthly(t4g_equivalent)
                    if graviton_cost < current_cost:
                        recommendations.append({
                            "resource": resource_name,
                            "current_config": {"instance_class": instance_class},
                            "suggested_config": {"instance_class": t4g_equivalent},
                            "estimated_savings": round(current_cost - graviton_cost, 2),
                            "trade_offs": "ARM-based Graviton offers ~20% better price/performance; verify engine compatibility"
                        })

            elif resource_type == "ecs":
                cpu = resource.get("task_cpu", resource.get("cpu", 512))
                memory = resource.get("task_memory", resource.get("memory", 1024))
                task_count = resource.get("desired_count", 1)
                current_cost = self.pricing.fargate_monthly(cpu, memory, task_count)

                # Recommend Fargate Spot
                if not resource.get("fargate_spot", False):
                    spot_cost = self.pricing.fargate_monthly(cpu, memory, task_count, spot=True)
                    recommendations.append({
                        "resource": resource_name,
                        "current_config": {"capacity_provider": "FARGATE"},
                        "suggested_config": {"capacity_provider": "FARGATE_SPOT"},
                        "estimated_savings": round(current_cost - spot_cost, 2),
                        "trade_offs": "Tasks can be interrupted; ideal for stateless workloads with retry logic"
                    })

                # Recommend Graviton (ARM) Fargate
                if not resource.get("graviton", False):
                    graviton_cost = self.pricing.fargate_monthly(cpu, memory, task_count, graviton=True)
                    if graviton_cost < current_cost:
                        recommendations.append({
                            "resource": resource_name,
                            "current_config": {"cpu_architecture": "X86_64"},
                            "suggested_config": {"cpu_architecture": "ARM64"},
                            "estimated_savings": round(current_cost - graviton_cost, 2),
                            "trade_offs": "ARM-based Graviton ~20% cheaper; verify container image is multi-arch"
                        })

            elif resource_type == "s3":
                storage_gb = resource.get("estimated_storage_gb", 10)
                if not resource.get("lifecycle_policy"):
                    # Rough savings: move 70% to Glacier after 90 days
                    glacier_rate = self.pricing.get("s3_storage_glacier_per_gb")
                    standard_rate = self.pricing.get("s3_storage_standard_per_gb")
                    estimated_savings = round(storage_gb * 0.7 * (standard_rate - glacier_rate), 2)
                    recommendations.append({
                        "resource": resource_name,
                        "current_config": {"storage_class": "STANDARD"},
                        "suggested_config": {
                            "storage_class": "STANDARD",
                            "lifecycle_policy": "Transition to GLACIER after 90 days"
                        },
                        "estimated_savings": estimated_savings,
                        "trade_offs": "Archived data takes hours to retrieve"
                    })

        # Recommend Reserved Instances / Savings Plans for production workloads
        environment = spec.intent.configuration.get("environment", "production")
        if environment == "production":
            ri_savings = self.pricing.reserved_savings_pct()
            sp_savings = self.pricing.savings_plan_savings_pct()
            recommendations.append({
                "resource": "all_ec2_instances",
                "current_config": {"pricing_model": "on-demand"},
                "suggested_config": {"pricing_model": "savings_plan_1_year_compute"},
                "estimated_savings": round(50.0 * sp_savings, 2),  # rough placeholder
                "trade_offs": f"1-year commitment; Savings Plans ({sp_savings*100:.0f}% savings) are more flexible than RIs ({ri_savings*100:.0f}% savings)"
            })

        return recommendations

    def calculate_total_cost(
        self,
        cost_estimate: Dict[str, float]
    ) -> float:
        """
        Calculate total monthly cost from cost breakdown.

        Args:
            cost_estimate: Dict mapping services to costs

        Returns:
            Total monthly cost in USD
        """
        return sum(cost_estimate.values())

    def calculate_savings(
        self,
        recommendations: List[Dict[str, Any]]
    ) -> float:
        """
        Calculate total potential savings from recommendations.

        Args:
            recommendations: List of cost optimization recommendations

        Returns:
            Total potential monthly savings in USD
        """
        return sum(rec.get("estimated_savings", 0.0) for rec in recommendations)
