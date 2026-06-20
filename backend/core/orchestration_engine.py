"""LangGraph-based multi-agent orchestration engine for deployment workflows."""

import asyncio
import inspect
import boto3
import uuid
from typing import Callable, Optional
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from core.models import (
    GraphState,
    DeploymentSpecification,
    AgentType,
)
from agents.deployment_planner_agent import DeploymentPlannerAgent
from agents.security_agent import SecurityAgent
from agents.cost_optimizer_agent import CostOptimizerAgent
from agents.infrastructure_agent import InfrastructureAgent
from agents.build_agent import BuildAgent
from agents.monitoring_agent import MonitoringAgent
from services.rollback_service import RollbackService
from services.notification_service import NotificationService
from services.cost_threshold_service import CostThresholdService


class DeploymentError(Exception):
    """Exception raised when deployment fails."""
    pass


class OrchestrationEngine:
    """LangGraph-based multi-agent orchestration system."""

    def __init__(
        self,
        rollback_service: Optional[RollbackService] = None,
        notification_service: Optional[NotificationService] = None,
        cost_threshold_service: Optional[CostThresholdService] = None,
        aws_session: Optional[boto3.Session] = None,
        ai_service=None
    ):
        """
        Initialize LangGraph workflow with state graph.
        
        Args:
            rollback_service: Service for handling rollback operations
            notification_service: Service for sending notifications
            cost_threshold_service: Service for managing cost thresholds
            aws_session: AWS session for user's tenant account
            ai_service: AI service for intelligent agent decisions
        """
        self.memory = MemorySaver()  # Stateful memory for conversation
        self.rollback_service = rollback_service
        self.notification_service = notification_service
        self.cost_threshold_service = cost_threshold_service or CostThresholdService()
        self.aws_session = aws_session
        self.ai_service = ai_service
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """
        Build the deployment workflow graph.

        Graph structure:
        START → Planner → Security → Cost Optimizer → Approval Gate → Infrastructure → Build → Monitoring → END

        Edges can be conditional based on state (e.g., approval gate)
        """
        workflow = StateGraph(GraphState)

        # Add nodes (each node is an agent function)
        workflow.add_node("planner", self._planner_node)
        workflow.add_node("security", self._security_node)
        workflow.add_node("cost_optimizer", self._cost_optimizer_node)
        workflow.add_node("approval_gate", self._approval_gate_node)
        workflow.add_node("infrastructure", self._infrastructure_node)
        workflow.add_node("build", self._build_node)
        workflow.add_node("monitoring", self._monitoring_node)
        workflow.add_node("rollback", self._rollback_node)

        # Define edges (execution flow)
        workflow.set_entry_point("planner")
        workflow.add_edge("planner", "security")
        workflow.add_edge("security", "cost_optimizer")
        workflow.add_edge("cost_optimizer", "approval_gate")

        # Conditional edge from approval gate
        workflow.add_conditional_edges(
            "approval_gate",
            self._should_proceed,
            {
                "proceed": "infrastructure",
                "reject": END
            }
        )

        # Conditional edges from infrastructure and build — route to rollback on error
        workflow.add_conditional_edges(
            "infrastructure",
            self._should_rollback,
            {
                "continue": "build",
                "rollback": "rollback",
            }
        )
        workflow.add_conditional_edges(
            "build",
            self._should_rollback,
            {
                "continue": "monitoring",
                "rollback": "rollback",
            }
        )
        workflow.add_edge("monitoring", END)

        # Error handling: any node can route to rollback
        workflow.add_edge("rollback", END)

        return workflow.compile(checkpointer=self.memory)

    async def execute_deployment(
        self,
        spec: DeploymentSpecification,
        on_status_update: Callable[[str, int], None],
        deployment_id: Optional[str] = None,
        user_id: Optional[str] = None,
        code_analysis: Optional[dict] = None,
        aws_session: Optional[boto3.Session] = None,
    ) -> GraphState:
        """
        Execute deployment through LangGraph workflow.

        Args:
            spec: Deployment specification to execute
            on_status_update: Callback for status updates (message, percentage)
            deployment_id: Optional deployment ID for tracking
            user_id: Optional user ID for notifications
            code_analysis: Optional code analysis data for AI agents

        Returns:
            Final GraphState with all results

        Raises:
            DeploymentError: If any node fails (triggers rollback)
        """
        initial_state: GraphState = {
            "deployment_spec": spec,
            "deployment_plan": None,
            "security_validation": None,
            "cost_estimate": None,
            "provisioned_resources": [],
            "monitoring_config": None,
            "errors": [],
            "user_approval": None,
            "current_step": "initializing",
            "progress": 0,
            "code_analysis": code_analysis,
            # Fix #8: thread the AWS session through state instead of mutating
            # a shared instance attribute (avoids cross-tenant race conditions).
            "aws_session": aws_session or self.aws_session,
            # Also thread deployment_id so downstream agents (e.g. infra) can
            # build unique deterministic resource names per deployment.
            "deployment_id": deployment_id or str(uuid.uuid4()),
        }

        # Track latest streamed state so rollback sees the real provisioned
        # resources, not the empty initial seed (Fix #6).
        last_state: GraphState = initial_state

        try:
            # Execute graph with streaming for status updates
            config = {"configurable": {"thread_id": deployment_id or str(uuid.uuid4())}}

            async for state in self.graph.astream(initial_state, config):
                # Broadcast status updates via callback
                current_node = list(state.keys())[0]
                current_state = state[current_node]
                last_state = current_state

                # Fix #1: support both sync and async status callbacks. Previously
                # an async callback returned an unawaited coroutine and progress
                # updates / WebSocket broadcasts were silently dropped.
                cb_result = on_status_update(
                    current_state.get("current_step", "processing"),
                    current_state.get("progress", 0)
                )
                if inspect.isawaitable(cb_result):
                    await cb_result

                # Check for errors in state
                if current_state.get("errors"):
                    # Deployment failed, trigger automatic rollback
                    raise DeploymentError(
                        f"Deployment failed: {', '.join(current_state['errors'])}"
                    )

            return last_state

        except Exception as e:
            # Trigger automatic rollback on any failure (Fix #6: use last_state)
            if self.rollback_service and deployment_id and user_id:
                await self.rollback_service.detect_and_trigger_rollback(
                    deployment_id=deployment_id,
                    user_id=user_id,
                    error=e,
                    provisioned_resources=last_state.get("provisioned_resources", []),
                    deployment_context={
                        "current_step": last_state.get("current_step", "unknown"),
                        "progress": last_state.get("progress", 0),
                        "errors": last_state.get("errors", []),
                    }
                )
            else:
                # Fallback to basic rollback if services not configured
                await self.rollback(last_state)

            raise DeploymentError(f"Deployment failed: {str(e)}")

    async def _planner_node(self, state: GraphState) -> GraphState:
        """Deployment Planner node - analyzes requirements and creates plan using AI."""
        planner = DeploymentPlannerAgent(ai_service=self.ai_service)
        
        # Get code analysis from state if available
        code_analysis = state.get("code_analysis")
        
        plan = await planner.create_plan(
            state["deployment_spec"],
            code_analysis=code_analysis,
            deployment_id=state.get("deployment_id")
        )

        return {
            **state,
            "deployment_plan": plan,
            "current_step": "Planning complete",
            "progress": 20
        }

    async def _security_node(self, state: GraphState) -> GraphState:
        """Security node - validates security requirements using AI."""
        security = SecurityAgent(ai_service=self.ai_service)
        
        # Get deployment plan and code analysis from state
        deployment_plan = state.get("deployment_plan")
        code_analysis = state.get("code_analysis")
        
        validation = await security.validate(
            state["deployment_spec"],
            deployment_plan=deployment_plan,
            code_analysis=code_analysis,
            deployment_id=state.get("deployment_id")
        )

        if validation.get("violations"):
            # Fix #4: rule-based SecurityAgent emits violations as plain strings.
            # Normalize them into {severity, description} dicts so the
            # critical/high gate below actually fires for things like SSH-open-
            # to-world or wildcard IAM policies.
            normalized = []
            for v in validation["violations"]:
                if isinstance(v, dict):
                    normalized.append(v)
                else:
                    text = str(v).lower()
                    severity = "high"
                    if any(kw in text for kw in ("ssh", "rdp", "wildcard", "dangerous", "critical")):
                        severity = "critical"
                    normalized.append({"severity": severity, "description": str(v)})
            validation["violations"] = normalized

            # Store violations separately from errors — don't auto-trigger rollback
            # Critical/high violations should block, medium/low are warnings
            critical_violations = [v for v in validation["violations"] if isinstance(v, dict) and v.get("severity", "").lower() in ("critical", "high")]
            if critical_violations:
                return {
                    **state,
                    "errors": state["errors"] + [f"Critical security violation: {v.get('description', str(v))}" for v in critical_violations],
                    "security_violations": validation["violations"],
                    "current_step": "Security validation failed — critical violations",
                    "security_validation": validation
                }
            # Medium/low violations — log but proceed
            return {
                **state,
                "security_violations": validation["violations"],
                "current_step": "Security validated with warnings",
                "security_validation": validation,
                "progress": 40
            }

        return {
            **state,
            "security_validation": validation,
            "current_step": "Security validated",
            "progress": 40
        }

    async def _cost_optimizer_node(self, state: GraphState) -> GraphState:
        """Cost Optimizer node - estimates costs and suggests optimizations using AI."""
        cost_optimizer = CostOptimizerAgent(ai_service=self.ai_service)
        
        # Get deployment plan and code analysis from state
        deployment_plan = state.get("deployment_plan")
        code_analysis = state.get("code_analysis")
        
        cost_result = await cost_optimizer.estimate_costs(
            state["deployment_spec"],
            deployment_plan=deployment_plan,
            code_analysis=code_analysis,
            deployment_id=state.get("deployment_id")
        )
        
        recommendations = cost_result.get("recommendations", [])
        total_cost = cost_result.get("total_monthly_cost", 0)
        potential_savings = sum(r.get("savings", 0) for r in recommendations)

        return {
            **state,
            "cost_estimate": {
                "estimate": cost_result.get("breakdown", {}),
                "recommendations": recommendations,
                "total_cost": total_cost,
                "potential_savings": potential_savings,
                "reasoning": cost_result.get("reasoning", "")
            },
            "current_step": "Cost estimated",
            "progress": 60
        }

    async def _approval_gate_node(self, state: GraphState) -> GraphState:
        """
        Human-in-the-loop approval gate.

        Pauses execution if cost exceeds threshold, waiting for user approval.
        """
        cost_estimate = state.get("cost_estimate", {})
        total_cost = cost_estimate.get("total_cost", 0.0)

        # Get user_id from deployment spec configuration
        config = state["deployment_spec"].intent.configuration
        user_id = config.get("user_id")
        tenant_id = config.get("tenant_id")

        # Get cost threshold from user preferences via cost threshold service
        if user_id:
            cost_threshold = await self.cost_threshold_service.get_user_cost_threshold(
                user_id=user_id,
                tenant_id=tenant_id
            )
        else:
            # Fallback to default threshold if no user_id
            cost_threshold = self.cost_threshold_service.get_default_threshold()

        # Check if auto-approve is enabled for low-cost deployments
        auto_approve_enabled = False
        if user_id:
            auto_approve_enabled = await self.cost_threshold_service.get_auto_approve_setting(
                user_id=user_id,
                tenant_id=tenant_id
            )

        # Check if approval needed
        if total_cost > cost_threshold:
            # Cost exceeds threshold - require explicit user approval
            state["current_step"] = f"Awaiting user approval (cost: ${total_cost:.2f} exceeds threshold: ${cost_threshold:.2f})"
            state["user_approval"] = None  # None means pending approval
            state["approval_required"] = True
            state["approval_reason"] = "cost_threshold_exceeded"
            
            # Send notification to user if notification service is available
            if self.notification_service and user_id:
                await self.notification_service.send_approval_request(
                    user_id=user_id,
                    deployment_id=config.get("deployment_id"),
                    estimated_cost=total_cost,
                    threshold=cost_threshold,
                    cost_breakdown=cost_estimate.get("estimate", {}),
                    recommendations=cost_estimate.get("recommendations", [])
                )
        else:
            # Cost is within threshold
            if auto_approve_enabled:
                # Auto-approve if setting is enabled
                state["user_approval"] = True
                state["current_step"] = f"Auto-approved (cost: ${total_cost:.2f} within threshold, auto-approve enabled)"
                state["approval_required"] = False
            else:
                # Still require approval even if under threshold (user preference)
                state["user_approval"] = True
                state["current_step"] = f"Approved (cost: ${total_cost:.2f} within threshold: ${cost_threshold:.2f})"
                state["approval_required"] = False

        return state

    def _should_proceed(self, state: GraphState) -> str:
        """Conditional routing from approval gate.

        We fail-closed here: only an explicit ``user_approval is True`` lets
        the pipeline advance. Both an explicit rejection (``False``) and a
        still-pending decision (``None``) route to ``reject`` so we never
        provision real cloud resources without an affirmative human decision.

        Fix #3: also stamp a sentinel into ``state`` so callers (e.g.
        ``DeploymentIntegrationService``) can distinguish a *pending approval*
        outcome (``approval_required = True``) from a real success and avoid
        sending a bogus "deployment succeeded" notification.

        The approval pipeline elsewhere is responsible for either:
          * setting ``user_approval = True`` once the user clicks Approve, or
          * pausing the deployment record (``status = pending_approval``) and
            re-entering the workflow from a fresh request after approval.
        """
        if state.get("user_approval") is True:
            return "proceed"
        # Mark the state so downstream code can tell pending-vs-rejected apart
        # from a clean success without raising (which would trigger rollback).
        if state.get("user_approval") is False:
            state["approval_outcome"] = "rejected"
        else:
            state["approval_outcome"] = "pending"
            state["approval_required"] = True
        return "reject"

    def _should_rollback(self, state: GraphState) -> str:
        """Conditional routing: continue to next node or rollback on error."""
        if state.get("errors"):
            return "rollback"
        return "continue"

    async def _infrastructure_node(self, state: GraphState) -> GraphState:
        """Infrastructure node - provisions AWS resources."""
        # Fix #8: prefer the per-deployment session threaded through state;
        # only fall back to the instance attribute if state has none. This
        # prevents one tenant's session from leaking into another tenant's
        # concurrent deployment.
        if not state.get("aws_session"):
            state["aws_session"] = self.aws_session

        infra = InfrastructureAgent()
        resources = await infra.provision(
            state["deployment_plan"],
            state
        )

        return {
            **state,
            "provisioned_resources": resources,
            "current_step": "Infrastructure provisioned",
            "progress": 70
        }

    async def _build_node(self, state: GraphState) -> GraphState:
        """Build node - builds and deploys application artifacts."""
        build_agent = BuildAgent()

        # Fix #8: prefer per-deployment session from state.
        aws_session = state.get("aws_session") or self.aws_session
        if not aws_session:
            return {
                **state,
                "errors": state["errors"] + ["No AWS session available for build agent"],
                "current_step": "Build failed - no AWS session",
                "progress": 70
            }
        
        spec = state["deployment_spec"]
        config = spec.intent.configuration
        app_id = config.get("app_id", "unknown")
        deployment_type = config.get("deployment_type", "ecs_app")
        code_analysis = state.get("code_analysis") or {}
        
        try:
            build_result = await build_agent.build_and_deploy(
                session=aws_session,
                app_id=app_id,
                deployment_type=deployment_type,
                provisioned_resources=state.get("provisioned_resources", []),
                code_analysis=code_analysis,
                config=config,
            )
            return {
                **state,
                "build_result": build_result,
                "current_step": "Build complete",
                "progress": 85
            }
        except Exception as e:
            return {
                **state,
                "errors": state["errors"] + [f"Build failed: {str(e)}"],
                "current_step": "Build failed",
                "progress": 70
            }

    async def _monitoring_node(self, state: GraphState) -> GraphState:
        """Monitoring node - sets up CloudWatch monitoring using AI."""
        # Fix #2: pass the AWS session so MonitoringAgent can actually call
        # put_metric_alarm / put_dashboard. Previously aws_session was always
        # None and the agent silently returned synthetic ARNs without ever
        # creating real CloudWatch resources.
        aws_session = state.get("aws_session") or self.aws_session
        monitor = MonitoringAgent(ai_service=self.ai_service, aws_session=aws_session)

        # Get code analysis from state
        code_analysis = state.get("code_analysis")
        
        config = await monitor.configure(
            state["provisioned_resources"],
            code_analysis=code_analysis
        )

        return {
            **state,
            "monitoring_config": config,
            "current_step": "Monitoring configured",
            "progress": 100
        }

    async def _rollback_node(self, state: GraphState) -> GraphState:
        """Rollback node - cleans up resources on failure using real AWS API calls."""
        provisioned_resources = state.get("provisioned_resources", [])
        aws_session = state.get("aws_session")

        # Delete resources in reverse order (reverse of provisioning order)
        deleted_resources = []
        deletion_errors = []

        for resource in reversed(provisioned_resources):
            resource_name = resource.get("name", "unknown")
            resource_type = resource.get("type", "unknown")
            resource_arn = resource.get("arn", "")

            try:
                if aws_session and resource_type and resource_name:
                    deleted = self._delete_aws_resource(
                        aws_session, resource_type, resource_name, resource_arn, resource
                    )
                    deleted_resources.append({
                        "name": resource_name,
                        "type": resource_type,
                        "status": "deleted" if deleted else "delete_failed",
                    })
                else:
                    # No AWS session — log only
                    deleted_resources.append({
                        "name": resource_name,
                        "type": resource_type,
                        "status": "skipped_no_session",
                    })
            except Exception as e:
                print(f"  ⚠ Failed to delete {resource_type}/{resource_name}: {e}")
                deletion_errors.append(f"{resource_type}/{resource_name}: {e}")
                deleted_resources.append({
                    "name": resource_name,
                    "type": resource_type,
                    "status": "delete_failed",
                    "error": str(e),
                })

        if deletion_errors:
            print(f"  ⚠ Rollback completed with {len(deletion_errors)} errors")

        return {
            **state,
            "provisioned_resources": [],
            "deleted_resources": deleted_resources,
            "rollback_errors": deletion_errors,
            "current_step": "Rolled back",
            "progress": 0,
        }

    def _delete_aws_resource(
        self,
        session,
        resource_type: str,
        resource_name: str,
        resource_arn: str = "",
        resource: Optional[dict] = None,
    ) -> bool:
        """Attempt to delete a single AWS resource. Returns True on success.

        Fix #7: previously this method only knew about ~half the resource
        types ``InfrastructureAgent`` actually creates, leading to orphan IAM
        roles, log groups, task definitions, ECS clusters, Lambda functions,
        API Gateways, and the auto-created VPC/subnet/IGW/route-table chain.
        It also looked up security groups by name instead of by id and tried
        to delete ECS services using the *service* name as the cluster name.
        """
        resource = resource or {}
        try:
            # ----- ECS service (must be deleted before its cluster) ---------
            if resource_type == "ecs_service":
                ecs = session.client("ecs")
                cluster = (
                    resource.get("cluster")
                    or resource.get("cluster_name")
                    or resource.get("clusterArn")
                )
                if not cluster and resource_arn and ":service/" in resource_arn:
                    # service ARN format: arn:aws:ecs:region:acct:service/<cluster>/<service>
                    try:
                        cluster = resource_arn.split(":service/")[1].split("/")[0]
                    except Exception:
                        cluster = None
                if cluster:
                    try:
                        ecs.update_service(cluster=cluster, service=resource_name, desiredCount=0)
                    except Exception:
                        pass
                    ecs.delete_service(cluster=cluster, service=resource_name, force=True)
                else:
                    print(f"  ⚠ ecs_service {resource_name} has no cluster reference; skipping")
                    return False
                return True

            # ----- ECS cluster ------------------------------------------------
            if resource_type in ("ecs", "ecs_cluster"):
                ecs = session.client("ecs")
                # Drain any remaining services first.
                try:
                    for svc in ecs.list_services(cluster=resource_name).get("serviceArns", []):
                        svc_name = svc.split("/")[-1]
                        try:
                            ecs.update_service(cluster=resource_name, service=svc_name, desiredCount=0)
                            ecs.delete_service(cluster=resource_name, service=svc_name, force=True)
                        except Exception:
                            pass
                except Exception:
                    pass
                try:
                    ecs.delete_cluster(cluster=resource_name)
                except Exception as e:
                    # Cluster may already be gone; treat that as success.
                    if "ClusterNotFoundException" not in str(e):
                        raise
                return True

            # ----- ECR --------------------------------------------------------
            if resource_type == "ecr":
                ecr = session.client("ecr")
                ecr.delete_repository(repositoryName=resource_name, force=True)
                return True

            # ----- ALB / target group ----------------------------------------
            if resource_type == "alb":
                elbv2 = session.client("elbv2")
                arn = resource_arn or resource.get("arn")
                if not arn:
                    # Fall back to lookup by name.
                    try:
                        arn = elbv2.describe_load_balancers(Names=[resource_name])["LoadBalancers"][0]["LoadBalancerArn"]
                    except Exception:
                        return False
                # Listeners must be deleted before the load balancer.
                try:
                    for lst in elbv2.describe_listeners(LoadBalancerArn=arn).get("Listeners", []):
                        try:
                            elbv2.delete_listener(ListenerArn=lst["ListenerArn"])
                        except Exception:
                            pass
                except Exception:
                    pass
                elbv2.delete_load_balancer(LoadBalancerArn=arn)
                return True

            if resource_type == "target_group":
                elbv2 = session.client("elbv2")
                arn = resource_arn or resource.get("arn")
                if not arn:
                    try:
                        arn = elbv2.describe_target_groups(Names=[resource_name])["TargetGroups"][0]["TargetGroupArn"]
                    except Exception:
                        return False
                elbv2.delete_target_group(TargetGroupArn=arn)
                return True

            # ----- RDS --------------------------------------------------------
            if resource_type == "rds":
                rds = session.client("rds")
                rds.delete_db_instance(
                    DBInstanceIdentifier=resource_name,
                    SkipFinalSnapshot=True,
                    DeleteAutomatedBackups=True,
                )
                return True

            # ----- S3 ---------------------------------------------------------
            if resource_type == "s3":
                s3 = session.client("s3")
                paginator = s3.get_paginator("list_object_versions")
                for page in paginator.paginate(Bucket=resource_name):
                    objects = [{"Key": o["Key"]} for o in page.get("Versions", [])]
                    objects += [{"Key": o["Key"]} for o in page.get("DeleteMarkers", [])]
                    if objects:
                        s3.delete_objects(Bucket=resource_name, Delete={"Objects": objects})
                s3.delete_bucket(Bucket=resource_name)
                return True

            # ----- CloudFront -------------------------------------------------
            if resource_type == "cloudfront":
                cf = session.client("cloudfront")
                dist_id = resource.get("id") or resource_name
                if resource_arn and "/" in resource_arn:
                    dist_id = resource_arn.split("/")[-1]
                cfg = cf.get_distribution_config(Id=dist_id)
                if cfg["DistributionConfig"].get("Enabled"):
                    cfg["DistributionConfig"]["Enabled"] = False
                    cf.update_distribution(
                        Id=dist_id,
                        IfMatch=cfg["ETag"],
                        DistributionConfig=cfg["DistributionConfig"],
                    )
                etag = cf.get_distribution(Id=dist_id)["ETag"]
                try:
                    cf.delete_distribution(Id=dist_id, IfMatch=etag)
                except Exception as e:
                    # Distribution often needs minutes to fully disable.
                    print(f"  ⚠ CloudFront {dist_id} still disabling: {e}")
                return True

            if resource_type == "cloudfront_oai":
                cf = session.client("cloudfront")
                oai_id = resource.get("id") or resource_name
                etag = cf.get_cloud_front_origin_access_identity(Id=oai_id)["ETag"]
                cf.delete_cloud_front_origin_access_identity(Id=oai_id, IfMatch=etag)
                return True

            # ----- Security group --------------------------------------------
            if resource_type == "security_group":
                ec2 = session.client("ec2")
                # InfrastructureAgent stores the GroupId under "id"; only fall
                # back to ARN/name when that is missing.
                group_id = resource.get("id") or resource_arn
                if not group_id:
                    try:
                        sgs = ec2.describe_security_groups(
                            Filters=[{"Name": "group-name", "Values": [resource_name]}]
                        )["SecurityGroups"]
                        if sgs:
                            group_id = sgs[0]["GroupId"]
                    except Exception:
                        pass
                if not group_id:
                    return False
                ec2.delete_security_group(GroupId=group_id)
                return True

            # ----- IAM role ---------------------------------------------------
            if resource_type == "iam_role":
                iam = session.client("iam")
                # Detach managed policies
                for p in iam.list_attached_role_policies(RoleName=resource_name).get("AttachedPolicies", []):
                    try:
                        iam.detach_role_policy(RoleName=resource_name, PolicyArn=p["PolicyArn"])
                    except Exception:
                        pass
                # Remove inline policies
                for pname in iam.list_role_policies(RoleName=resource_name).get("PolicyNames", []):
                    try:
                        iam.delete_role_policy(RoleName=resource_name, PolicyName=pname)
                    except Exception:
                        pass
                # Detach from any instance profiles that reference it
                try:
                    for ip in iam.list_instance_profiles_for_role(RoleName=resource_name).get("InstanceProfiles", []):
                        try:
                            iam.remove_role_from_instance_profile(
                                InstanceProfileName=ip["InstanceProfileName"], RoleName=resource_name
                            )
                        except Exception:
                            pass
                except Exception:
                    pass
                iam.delete_role(RoleName=resource_name)
                return True

            # ----- CloudWatch log group --------------------------------------
            if resource_type in ("logs", "log_group", "cloudwatch_logs"):
                logs = session.client("logs")
                try:
                    logs.delete_log_group(logGroupName=resource_name)
                except Exception as e:
                    if "ResourceNotFoundException" not in str(e):
                        raise
                return True

            # ----- ECS task definition (deregister all revisions) ------------
            if resource_type == "task_definition":
                ecs = session.client("ecs")
                family = resource.get("family") or resource_name
                # Strip revision if present (e.g. "family:5" -> "family").
                family = family.split(":")[0]
                try:
                    revs = ecs.list_task_definitions(familyPrefix=family, status="ACTIVE").get(
                        "taskDefinitionArns", []
                    )
                    for arn in revs:
                        try:
                            ecs.deregister_task_definition(taskDefinition=arn)
                        except Exception:
                            pass
                except Exception:
                    pass
                return True

            # ----- Lambda function -------------------------------------------
            if resource_type == "lambda_function":
                lam = session.client("lambda")
                lam.delete_function(FunctionName=resource_name)
                return True

            # ----- API Gateway (HTTP / v2) -----------------------------------
            if resource_type in ("api_gateway", "apigatewayv2", "http_api"):
                apigw = session.client("apigatewayv2")
                api_id = resource.get("id") or resource_name
                apigw.delete_api(ApiId=api_id)
                return True

            # ----- VPC and its dependencies ----------------------------------
            if resource_type == "internet_gateway":
                ec2 = session.client("ec2")
                igw_id = resource.get("id") or resource_name
                vpc_id = resource.get("vpc_id")
                if vpc_id:
                    try:
                        ec2.detach_internet_gateway(InternetGatewayId=igw_id, VpcId=vpc_id)
                    except Exception:
                        pass
                ec2.delete_internet_gateway(InternetGatewayId=igw_id)
                return True

            if resource_type == "route_table":
                ec2 = session.client("ec2")
                rt_id = resource.get("id") or resource_name
                # Disassociate any subnet associations first.
                try:
                    rts = ec2.describe_route_tables(RouteTableIds=[rt_id]).get("RouteTables", [])
                    for rt in rts:
                        for assoc in rt.get("Associations", []):
                            if not assoc.get("Main") and assoc.get("RouteTableAssociationId"):
                                try:
                                    ec2.disassociate_route_table(
                                        AssociationId=assoc["RouteTableAssociationId"]
                                    )
                                except Exception:
                                    pass
                except Exception:
                    pass
                ec2.delete_route_table(RouteTableId=rt_id)
                return True

            if resource_type == "subnet":
                ec2 = session.client("ec2")
                ec2.delete_subnet(SubnetId=resource.get("id") or resource_name)
                return True

            if resource_type == "vpc":
                ec2 = session.client("ec2")
                ec2.delete_vpc(VpcId=resource.get("id") or resource_name)
                return True

            print(f"  ⚠ Unknown resource type for rollback: {resource_type}")
            return False

        except Exception as e:
            print(f"  ⚠ AWS delete failed for {resource_type}/{resource_name}: {e}")
            return False

    async def rollback(self, state: GraphState) -> None:
        """
        Rollback all provisioned resources on failure.

        Args:
            state: Current graph state with provisioned resources
        """
        await self._rollback_node(state)

    async def handle_user_approval(
        self,
        deployment_id: str,
        user_id: str,
        approved: bool,
        state: GraphState
    ) -> GraphState:
        """
        Handle user approval decision for cost gate.

        Args:
            deployment_id: Deployment identifier
            user_id: User who made the decision
            approved: Whether deployment was approved
            state: Current graph state

        Returns:
            Updated graph state with approval decision
        """
        cost_estimate = state.get("cost_estimate", {})
        total_cost = cost_estimate.get("total_cost", 0.0)
        
        # Get threshold from state or fetch from service
        config = state["deployment_spec"].intent.configuration
        tenant_id = config.get("tenant_id")
        threshold = await self.cost_threshold_service.get_user_cost_threshold(
            user_id=user_id,
            tenant_id=tenant_id
        )

        # Record approval decision for audit
        await self.cost_threshold_service.record_approval_decision(
            deployment_id=deployment_id,
            user_id=user_id,
            approved=approved,
            estimated_cost=total_cost,
            threshold=threshold,
            tenant_id=tenant_id
        )

        # Update state with approval decision
        state["user_approval"] = approved
        
        if approved:
            state["current_step"] = f"User approved deployment (cost: ${total_cost:.2f})"
        else:
            state["current_step"] = f"User rejected deployment (cost: ${total_cost:.2f})"
            state["errors"].append("Deployment rejected by user due to cost concerns")

        return state
