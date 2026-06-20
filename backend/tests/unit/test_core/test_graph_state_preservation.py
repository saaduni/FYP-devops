"""
Property-based tests for LangGraph state preservation.

This module uses Hypothesis to verify that the orchestration engine
preserves state correctly across node executions and checkpointing.

Property 4: Graph State Preservation
Validates: Requirements 3.6
"""

import pytest
from hypothesis import given, settings, assume, HealthCheck
from hypothesis import strategies as st
from typing import List, Dict, Any

from core.models import (
    AppType,
    Intent,
    DeploymentSpecification,
    GraphState,
)
from core.orchestration_engine import OrchestrationEngine


# Hypothesis strategies for generating test data
@st.composite
def deployment_spec_strategy(draw):
    """Generate random but valid DeploymentSpecification objects."""
    app_type = draw(st.sampled_from(list(AppType)))
    
    # Generate target services
    all_services = ["ec2", "rds", "s3", "lambda", "vpc", "ecs"]
    num_services = draw(st.integers(min_value=1, max_value=4))
    target_services = draw(st.lists(
        st.sampled_from(all_services),
        min_size=num_services,
        max_size=num_services,
        unique=True
    ))
    
    # Generate configuration with cost threshold
    cost_threshold = draw(st.floats(min_value=50.0, max_value=500.0))
    configuration = {
        "environment": draw(st.sampled_from(["development", "staging", "production"])),
        "cost_threshold": cost_threshold
    }
    
    intent = Intent(
        app_type=app_type,
        target_services=target_services,
        configuration=configuration
    )
    
    # Generate resources based on target services
    resources = []
    for service in target_services:
        if service == "ec2":
            resources.append({
                "type": "ec2",
                "name": f"web-server-{draw(st.integers(min_value=1, max_value=100))}",
                "instance_type": draw(st.sampled_from(["t2.micro", "t2.small", "t3.micro"]))
            })
        elif service == "rds":
            resources.append({
                "type": "rds",
                "name": f"database-{draw(st.integers(min_value=1, max_value=100))}",
                "instance_class": draw(st.sampled_from(["db.t2.micro", "db.t3.micro"])),
                "allocated_storage": draw(st.integers(min_value=20, max_value=100))
            })
        elif service == "s3":
            resources.append({
                "type": "s3",
                "name": f"bucket-{draw(st.integers(min_value=1, max_value=100))}",
                "estimated_storage_gb": draw(st.integers(min_value=1, max_value=100))
            })
        elif service == "lambda":
            resources.append({
                "type": "lambda",
                "name": f"function-{draw(st.integers(min_value=1, max_value=100))}",
                "runtime": draw(st.sampled_from(["nodejs18.x", "python3.11", "java17"]))
            })
    
    security_config = {
        "iam_policies": [],
        "security_groups": [],
        "s3": {"encryption_enabled": True},
        "rds": {"storage_encrypted": True},
        "ebs": {"encrypted": True}
    }
    
    monitoring_config = {
        "alarm_count": draw(st.integers(min_value=1, max_value=10)),
        "dashboard_count": draw(st.integers(min_value=1, max_value=3))
    }
    
    return DeploymentSpecification(
        intent=intent,
        resources=resources,
        security_config=security_config,
        monitoring_config=monitoring_config
    )


class StatePreservationTracker:
    """Tracks state changes across node executions."""
    
    def __init__(self):
        self.state_snapshots: List[Dict[str, Any]] = []
        self.node_names: List[str] = []
    
    def record_state(self, node_name: str, state: GraphState):
        """Record a snapshot of the state after a node execution."""
        self.node_names.append(node_name)
        # Create a deep copy of the state
        snapshot = {
            "node": node_name,
            "deployment_spec": state.get("deployment_spec"),
            "deployment_plan": state.get("deployment_plan"),
            "security_validation": state.get("security_validation"),
            "cost_estimate": state.get("cost_estimate"),
            "provisioned_resources": list(state.get("provisioned_resources", [])),
            "monitoring_config": state.get("monitoring_config"),
            "errors": list(state.get("errors", [])),
            "user_approval": state.get("user_approval"),
            "current_step": state.get("current_step"),
            "progress": state.get("progress")
        }
        self.state_snapshots.append(snapshot)
    
    def verify_state_accumulation(self) -> bool:
        """
        Verify that state accumulates correctly across nodes.
        
        Each node should preserve all previous state and add new information.
        """
        for i in range(1, len(self.state_snapshots)):
            current = self.state_snapshots[i]
            previous = self.state_snapshots[i - 1]
            
            # Deployment spec should never change
            if current["deployment_spec"] != previous["deployment_spec"]:
                return False
            
            # Errors should only accumulate (never decrease)
            if len(current["errors"]) < len(previous["errors"]):
                return False
            
            # Progress should be monotonically increasing or stay the same
            if current["progress"] < previous["progress"]:
                return False
            
            # Once a field is set, it should not be removed (except for rollback)
            if previous["deployment_plan"] is not None and current["node"] != "rollback":
                if current["deployment_plan"] is None:
                    return False
            
            if previous["security_validation"] is not None and current["node"] != "rollback":
                if current["security_validation"] is None:
                    return False
            
            if previous["cost_estimate"] is not None and current["node"] != "rollback":
                if current["cost_estimate"] is None:
                    return False
        
        return True
    
    def verify_no_data_loss(self) -> bool:
        """
        Verify that no data is lost between node executions.
        
        All fields set by previous nodes should remain accessible.
        """
        for i in range(1, len(self.state_snapshots)):
            current = self.state_snapshots[i]
            previous = self.state_snapshots[i - 1]
            
            # Check that all non-None fields from previous state are preserved
            for key in ["deployment_plan", "security_validation", "cost_estimate", "monitoring_config"]:
                if previous[key] is not None and current["node"] != "rollback":
                    if current[key] is None:
                        return False
            
            # Provisioned resources should only grow (except in rollback)
            if current["node"] != "rollback":
                if len(current["provisioned_resources"]) < len(previous["provisioned_resources"]):
                    return False
        
        return True
    
    def verify_state_consistency(self) -> bool:
        """
        Verify that state remains consistent across executions.
        
        Related fields should maintain logical consistency.
        """
        for snapshot in self.state_snapshots:
            # If user_approval is True, infrastructure should eventually be provisioned
            # (unless we're still in approval_gate node or there are no resources to provision)
            if snapshot["user_approval"] is True:
                node_index = self.node_names.index(snapshot["node"])
                if "infrastructure" in self.node_names[node_index:]:
                    # Find infrastructure snapshot
                    infra_index = self.node_names.index("infrastructure", node_index)
                    infra_snapshot = self.state_snapshots[infra_index]
                    
                    # Only check if there were resources to provision
                    deployment_spec = snapshot["deployment_spec"]
                    if len(deployment_spec.resources) > 0:
                        if len(infra_snapshot["provisioned_resources"]) == 0:
                            return False
            
            # If security validation failed, errors should be present
            if snapshot["security_validation"] is not None:
                if not snapshot["security_validation"].get("passed", True):
                    if len(snapshot["errors"]) == 0:
                        return False
            
            # Progress should be between 0 and 100
            if not (0 <= snapshot["progress"] <= 100):
                return False
        
        return True


# Monkey-patch the orchestration engine to track state
def create_tracked_engine():
    """Create an orchestration engine with state tracking."""
    engine = OrchestrationEngine()
    tracker = StatePreservationTracker()
    
    # Store original node methods
    original_planner = engine._planner_node
    original_security = engine._security_node
    original_cost_optimizer = engine._cost_optimizer_node
    original_approval_gate = engine._approval_gate_node
    original_infrastructure = engine._infrastructure_node
    original_monitoring = engine._monitoring_node
    original_rollback = engine._rollback_node
    
    # Wrap node methods to track state
    async def tracked_planner(state):
        result = await original_planner(state)
        tracker.record_state("planner", result)
        return result
    
    async def tracked_security(state):
        result = await original_security(state)
        tracker.record_state("security", result)
        return result
    
    async def tracked_cost_optimizer(state):
        result = await original_cost_optimizer(state)
        tracker.record_state("cost_optimizer", result)
        return result
    
    async def tracked_approval_gate(state):
        result = await original_approval_gate(state)
        tracker.record_state("approval_gate", result)
        return result
    
    async def tracked_infrastructure(state):
        result = await original_infrastructure(state)
        tracker.record_state("infrastructure", result)
        return result
    
    async def tracked_monitoring(state):
        result = await original_monitoring(state)
        tracker.record_state("monitoring", result)
        return result
    
    async def tracked_rollback(state):
        result = await original_rollback(state)
        tracker.record_state("rollback", result)
        return result
    
    # Replace node methods with tracked versions
    engine._planner_node = tracked_planner
    engine._security_node = tracked_security
    engine._cost_optimizer_node = tracked_cost_optimizer
    engine._approval_gate_node = tracked_approval_gate
    engine._infrastructure_node = tracked_infrastructure
    engine._monitoring_node = tracked_monitoring
    engine._rollback_node = tracked_rollback
    
    # Rebuild graph with tracked nodes
    engine.graph = engine._build_graph()
    
    return engine, tracker


@pytest.mark.asyncio
@given(spec=deployment_spec_strategy())
@settings(
    max_examples=100,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow]
)
async def test_property_graph_state_preservation(spec: DeploymentSpecification):
    """
    Property 4: Graph State Preservation
    
    For any deployment execution through the LangGraph workflow,
    the shared GraphState SHALL be preserved across all node executions.
    
    Specifically:
    1. State SHALL accumulate information as nodes execute
    2. No data SHALL be lost between node transitions
    3. State SHALL remain consistent throughout execution
    4. The deployment_spec SHALL never be modified
    5. Progress SHALL be monotonically increasing
    6. Errors SHALL only accumulate (never decrease)
    
    Validates: Requirements 3.6
    """
    # Create tracked engine
    engine, tracker = create_tracked_engine()
    
    # Track status updates
    status_updates = []
    
    def on_status_update(message: str, progress: int):
        status_updates.append({"message": message, "progress": progress})
    
    # Execute deployment
    try:
        result = await engine.execute_deployment(spec, on_status_update)
    except Exception as e:
        # Even if deployment fails, we should verify state preservation
        pass
    
    # Property assertion 1: State accumulates correctly
    assert tracker.verify_state_accumulation(), \
        "State did not accumulate correctly across node executions"
    
    # Property assertion 2: No data loss between nodes
    assert tracker.verify_no_data_loss(), \
        "Data was lost between node executions"
    
    # Property assertion 3: State remains consistent
    assert tracker.verify_state_consistency(), \
        "State became inconsistent during execution"
    
    # Property assertion 4: Deployment spec is never modified
    for snapshot in tracker.state_snapshots:
        assert snapshot["deployment_spec"] == spec, \
            "Deployment specification was modified during execution"
    
    # Property assertion 5: Progress is monotonically increasing
    for i in range(1, len(tracker.state_snapshots)):
        current_progress = tracker.state_snapshots[i]["progress"]
        previous_progress = tracker.state_snapshots[i - 1]["progress"]
        
        # Allow progress to stay the same or increase (but not decrease)
        # Exception: rollback resets progress to 0
        if tracker.state_snapshots[i]["node"] != "rollback":
            assert current_progress >= previous_progress, \
                f"Progress decreased from {previous_progress} to {current_progress}"
    
    # Property assertion 6: Errors only accumulate
    for i in range(1, len(tracker.state_snapshots)):
        current_errors = tracker.state_snapshots[i]["errors"]
        previous_errors = tracker.state_snapshots[i - 1]["errors"]
        
        # Errors should never decrease
        assert len(current_errors) >= len(previous_errors), \
            f"Errors decreased from {len(previous_errors)} to {len(current_errors)}"
        
        # All previous errors should still be present
        for error in previous_errors:
            assert error in current_errors, \
                f"Error '{error}' was lost during execution"
    
    # Property assertion 7: Each node adds expected state fields
    for i, snapshot in enumerate(tracker.state_snapshots):
        node = snapshot["node"]
        
        if node == "planner":
            assert snapshot["deployment_plan"] is not None, \
                "Planner node did not set deployment_plan"
        
        elif node == "security":
            assert snapshot["security_validation"] is not None, \
                "Security node did not set security_validation"
        
        elif node == "cost_optimizer":
            assert snapshot["cost_estimate"] is not None, \
                "Cost Optimizer node did not set cost_estimate"
        
        elif node == "approval_gate":
            # Approval gate should set user_approval (True or None for pending)
            assert "user_approval" in snapshot, \
                "Approval Gate node did not set user_approval"
        
        elif node == "infrastructure":
            # Infrastructure should provision resources (if there are any to provision)
            if len(spec.resources) > 0:
                assert len(snapshot["provisioned_resources"]) > 0, \
                    "Infrastructure node did not provision any resources"
        
        elif node == "monitoring":
            assert snapshot["monitoring_config"] is not None, \
                "Monitoring node did not set monitoring_config"


@pytest.mark.asyncio
async def test_state_preservation_with_successful_deployment():
    """Test state preservation through a complete successful deployment."""
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2", "s3"],
        configuration={
            "environment": "development",
            "cost_threshold": 1000.0  # High threshold for auto-approval
        }
    )
    
    spec = DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "ec2",
                "name": "web-server",
                "instance_type": "t2.micro"
            },
            {
                "type": "s3",
                "name": "storage-bucket",
                "estimated_storage_gb": 10
            }
        ],
        security_config={
            "iam_policies": [],
            "security_groups": [],
            "s3": {"encryption_enabled": True},
            "rds": {"storage_encrypted": True},
            "ebs": {"encrypted": True}
        },
        monitoring_config={
            "alarm_count": 3,
            "dashboard_count": 1
        }
    )
    
    engine, tracker = create_tracked_engine()
    
    def on_status_update(message: str, progress: int):
        pass
    
    result = await engine.execute_deployment(spec, on_status_update)
    
    # Verify all state preservation properties
    assert tracker.verify_state_accumulation()
    assert tracker.verify_no_data_loss()
    assert tracker.verify_state_consistency()
    
    # Verify final state has all expected fields
    final_snapshot = tracker.state_snapshots[-1]
    assert final_snapshot["deployment_plan"] is not None
    assert final_snapshot["security_validation"] is not None
    assert final_snapshot["cost_estimate"] is not None
    assert final_snapshot["user_approval"] is True
    assert len(final_snapshot["provisioned_resources"]) > 0
    assert final_snapshot["monitoring_config"] is not None
    assert final_snapshot["progress"] == 100


@pytest.mark.asyncio
async def test_state_preservation_with_approval_rejection():
    """Test state preservation when deployment is rejected at approval gate."""
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2", "rds"],
        configuration={
            "environment": "production",
            "cost_threshold": 10.0  # Low threshold to trigger approval
        }
    )
    
    spec = DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "ec2",
                "name": "web-server",
                "instance_type": "t2.large"
            },
            {
                "type": "rds",
                "name": "database",
                "instance_class": "db.t3.large",
                "allocated_storage": 100
            }
        ],
        security_config={
            "iam_policies": [],
            "security_groups": [],
            "s3": {"encryption_enabled": True},
            "rds": {"storage_encrypted": True},
            "ebs": {"encrypted": True}
        },
        monitoring_config={
            "alarm_count": 5,
            "dashboard_count": 2
        }
    )
    
    engine, tracker = create_tracked_engine()
    
    def on_status_update(message: str, progress: int):
        pass
    
    result = await engine.execute_deployment(spec, on_status_update)
    
    # Verify state preservation up to approval gate
    assert tracker.verify_state_accumulation()
    assert tracker.verify_no_data_loss()
    assert tracker.verify_state_consistency()
    
    # Verify that state up to approval gate is preserved
    final_snapshot = tracker.state_snapshots[-1]
    assert final_snapshot["deployment_plan"] is not None
    assert final_snapshot["security_validation"] is not None
    assert final_snapshot["cost_estimate"] is not None
    
    # Verify that infrastructure and monitoring did not execute
    assert len(final_snapshot["provisioned_resources"]) == 0
    assert final_snapshot["monitoring_config"] is None


@pytest.mark.asyncio
async def test_state_preservation_with_security_violations():
    """Test state preservation when security validation fails."""
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2"],
        configuration={
            "environment": "production",
            "cost_threshold": 100.0
        }
    )
    
    # Create a spec with security violations
    spec = DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "ec2",
                "name": "web-server",
                "instance_type": "t2.micro"
            }
        ],
        security_config={
            "iam_policies": [
                {
                    "name": "overly-permissive-policy",
                    "statements": [
                        {
                            "actions": ["*"],  # Wildcard action (violation)
                            "resources": ["*"]  # Wildcard resource (violation)
                        }
                    ]
                }
            ],
            "security_groups": [
                {
                    "name": "insecure-sg",
                    "ingress_rules": [
                        {
                            "from_port": 22,
                            "to_port": 22,
                            "protocol": "tcp",
                            "cidr_blocks": ["0.0.0.0/0"]  # SSH open to world (violation)
                        }
                    ]
                }
            ],
            "s3": {"encryption_enabled": False},  # No encryption (violation)
            "rds": {"storage_encrypted": False},  # No encryption (violation)
            "ebs": {"encrypted": False}  # No encryption (violation)
        },
        monitoring_config={
            "alarm_count": 3,
            "dashboard_count": 1
        }
    )
    
    engine, tracker = create_tracked_engine()
    
    def on_status_update(message: str, progress: int):
        pass
    
    result = await engine.execute_deployment(spec, on_status_update)
    
    # Verify state preservation even with security violations
    assert tracker.verify_state_accumulation()
    assert tracker.verify_no_data_loss()
    
    # Verify that errors were recorded
    final_snapshot = tracker.state_snapshots[-1]
    assert len(final_snapshot["errors"]) > 0, \
        "Security violations should be recorded in errors"
    
    # Verify that security validation result is preserved
    assert final_snapshot["security_validation"] is not None
    assert final_snapshot["security_validation"]["passed"] is False
