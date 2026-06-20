"""Deployment Planner Agent for analyzing requirements and creating deployment plans."""

import os
from typing import Any, Dict, List, Optional
from core.models import DeploymentSpecification, AppType
try:
    from core.log_streamer import FirestoreLogStreamer
except ImportError:
    try:
        from backend.core.log_streamer import FirestoreLogStreamer
    except ImportError:
        class FirestoreLogStreamer:
            @staticmethod
            def log(*args, **kwargs): pass


class DeploymentPlannerAgent:
    """Analyzes requirements and creates deployment plan using AI."""

    def __init__(self, ai_service=None):
        """
        Initialize Deployment Planner Agent.
        
        Args:
            ai_service: Optional AI service for intelligent planning
        """
        self.ai_service = ai_service

    async def create_plan(
        self,
        spec: DeploymentSpecification,
        code_analysis: Optional[Dict[str, Any]] = None,
        deployment_id: str = ""
    ) -> Dict[str, Any]:
        """
        Create deployment plan with resource ordering and dependencies.
        
        Uses AI to intelligently determine resource order based on code analysis.

        Returns a plan dict containing:
        - resource_order: List of resources in dependency order
        - dependencies: Dict mapping resources to their dependencies
        - estimated_duration: Expected deployment time in seconds

        Args:
            spec: Deployment specification to analyze
            code_analysis: Optional code analysis results for AI context
            deployment_id: ID of the deployment for log streaming

        Returns:
            Deployment plan with resource ordering and dependencies
        """
        # AI Planner enabled by default for maximum transparency
        use_ai_planner = os.getenv("USE_AI_DEPLOYMENT_PLANNER", "true").lower() in ("1", "true", "yes")

        if use_ai_planner and self.ai_service and code_analysis:
            FirestoreLogStreamer.log(deployment_id, "planner", "Analyzing repository architecture and component dependencies to determine optimal deployment strategy...")
            try:
                deployment_config = {
                    "app_type": spec.intent.app_type.value if hasattr(spec.intent.app_type, 'value') else str(spec.intent.app_type),
                    "target_services": spec.intent.target_services,
                    "configuration": spec.intent.configuration,
                    "resources": [
                        {
                            "type": r.get("type"),
                            "name": r.get("name"),
                            "config": r
                        }
                        for r in spec.resources
                    ]
                }
                
                ai_plan = await self.ai_service.deployment_planner_decision(
                    code_analysis=code_analysis,
                    deployment_config=deployment_config
                )
                
                # Add metadata from spec
                ai_plan["app_type"] = spec.intent.app_type.value if hasattr(spec.intent.app_type, 'value') else str(spec.intent.app_type)
                ai_plan["target_services"] = spec.intent.target_services
                ai_plan["total_resources"] = len(ai_plan.get("resource_order", []))
                
                FirestoreLogStreamer.log(deployment_id, "planner", f"Determined {ai_plan['total_resources']} resources required. Strategy: {ai_plan.get('reasoning', 'Standard architecture pattern')}")
                return ai_plan
                
            except Exception as e:
                FirestoreLogStreamer.log(deployment_id, "planner", f"AI planning encountered an error, falling back to rule-based engine: {e}", level="warning")
        else:
            FirestoreLogStreamer.log(deployment_id, "planner", "AI Engine unavailable or disabled, executing standard rule-based heuristic fallback.")
        
        # Fallback to rule-based planning
        resources = spec.resources
        app_type = spec.intent.app_type
        target_services = spec.intent.target_services

        # Define resource ordering based on dependencies
        resource_order = self._determine_resource_order(
            resources,
            target_services,
            app_type
        )

        # Build dependency graph
        dependencies = self._build_dependency_graph(resource_order)

        # Estimate deployment duration
        estimated_duration = self._estimate_duration(resource_order, app_type)

        return {
            "resource_order": resource_order,
            "dependencies": dependencies,
            "estimated_duration": estimated_duration,
            "app_type": app_type.value if hasattr(app_type, 'value') else str(app_type),
            "target_services": target_services,
            "total_resources": len(resource_order),
            "reasoning": "Rule-based deterministic planning"
        }

    def _determine_resource_order(
        self,
        resources: List[Dict[str, Any]],
        target_services: List[str],
        app_type: AppType
    ) -> List[str]:
        """
        Determine the correct order for resource provisioning based on dependencies.

        Standard AWS resource dependency order:
        1. VPC and networking (VPC, Subnets, Internet Gateway)
        2. Security Groups
        3. IAM Roles and Policies
        4. Storage (S3, EBS)
        5. Databases (RDS)
        6. Compute (EC2, Lambda, ECS)
        7. Load Balancers
        8. Monitoring (CloudWatch)

        Args:
            resources: List of resource configurations
            target_services: Target AWS services
            app_type: Application type

        Returns:
            Ordered list of resource identifiers
        """
        # Define dependency tiers
        tier_order = {
            "vpc": 1,
            "subnet": 1,
            "internet_gateway": 1,
            "security_group": 2,
            "iam_role": 3,
            "iam_policy": 3,
            "ecr": 4,
            "s3": 4,
            "ebs": 4,
            "rds": 5,
            "ec2": 6,
            "lambda": 6,
            "ecs": 6,
            "target_group": 7,
            "elb": 7,
            "alb": 7,
            "cloudfront": 7,
            "nat_gateway": 7,
            "cloudwatch": 8,
        }

        # Extract resource types and sort by tier
        resource_list = []
        for resource in resources:
            resource_type = resource.get("type", "").lower()
            resource_name = resource.get("name", resource_type)
            tier = tier_order.get(resource_type, 5)  # Default to middle tier
            resource_list.append((tier, resource_name, resource_type))

        # Sort by tier, then by name for consistency
        resource_list.sort(key=lambda x: (x[0], x[1]))

        # Return ordered resource names
        return [name for _, name, _ in resource_list]

    def _build_dependency_graph(
        self,
        resource_order: List[str]
    ) -> Dict[str, List[str]]:
        """
        Build dependency graph showing which resources depend on others.

        Args:
            resource_order: Ordered list of resource names

        Returns:
            Dict mapping resource names to their dependencies
        """
        dependencies = {}

        # For simplicity, each resource depends on all previous resources in the order
        for i, resource in enumerate(resource_order):
            if i == 0:
                dependencies[resource] = []
            else:
                # Depend on the immediately previous resource
                dependencies[resource] = [resource_order[i - 1]]

        return dependencies

    def _estimate_duration(
        self,
        resource_order: List[str],
        app_type: AppType
    ) -> int:
        """
        Estimate deployment duration in seconds.

        Args:
            resource_order: Ordered list of resources
            app_type: Application type

        Returns:
            Estimated duration in seconds
        """
        base_time_per_resource = 30  # seconds per resource

        app_type_multipliers = {
            AppType.NODEJS: 1.0,
            AppType.PYTHON: 1.0,
            AppType.JAVA: 1.5,
            AppType.DOCKER: 1.3,
            AppType.STATIC: 0.5,
            AppType.SERVERLESS: 0.8,
            AppType.GO: 1.2,
            AppType.RUST: 1.5,
            AppType.PHP: 1.0,
            AppType.RUBY: 1.0,
            AppType.DOTNET: 1.3,
        }

        multiplier = app_type_multipliers.get(app_type, 1.0)
        estimated_seconds = int(len(resource_order) * base_time_per_resource * multiplier)

        # Add buffer time (20%)
        estimated_seconds = int(estimated_seconds * 1.2)

        return estimated_seconds
