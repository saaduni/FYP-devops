"""
Property-based tests for LangGraph node execution ordering.

This module uses Hypothesis to verify that the orchestration engine
executes nodes in the correct order for all deployment specifications.

Property 3: Graph Node Execution Ordering
Validates: Requirements 3.2, 3.3, 3.4, 3.5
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
    cost_threshold = draw(st.floats(min_value=0.0, max_value=1000.0))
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


class NodeExecutionTracker:
    """Tracks the order of node executions during deployment."""
    
    def __init__(self):
        self.execution_order: List[str] = []
        self.node_states: Dict[str, GraphState] = {}
    
    def record_node(self, node_name: str, state: GraphState):
        """Record that a node was executed."""
        self.execution_order.append(node_name)
        self.node_states[node_name] = state.copy()
    
    def get_execution_order(self) -> List[str]:
        """Get the list of nodes in execution order."""
        return self.execution_order
    
    def verify_ordering(self, expected_order: List[str]) -> bool:
        """Verify that nodes executed in the expected order."""
        # Filter out nodes that weren't executed (e.g., if approval was rejected)
        actual_order = [node for node in self.execution_order if node in expected_order]
        
        # Check if the actual order matches the expected order up to the point executed
        for i, node in enumerate(actual_order):
            expected_index = expected_order.index(node)
            if i != expected_index:
                return False
        
        return True
    
    def verify_no_premature_execution(self) -> bool:
        """Verify that no node executed before its predecessors."""
        expected_order = ["planner", "security", "cost_optimizer", "approval_gate", "infrastructure", "monitoring"]
        
        for i, node in enumerate(self.execution_order):
            if node not in expected_order:
                continue
            
            expected_index = expected_order.index(node)
            
            # Check that all predecessors have executed
            for j in range(expected_index):
                predecessor = expected_order[j]
                if predecessor not in self.execution_order[:i]:
                    return False
        
        return True


# Monkey-patch the orchestration engine to track node execution
def create_tracked_engine():
    """Create an orchestration engine with execution tracking."""
    engine = OrchestrationEngine()
    tracker = NodeExecutionTracker()
    
    # Store original node methods
    original_planner = engine._planner_node
    original_security = engine._security_node
    original_cost_optimizer = engine._cost_optimizer_node
    original_approval_gate = engine._approval_gate_node
    original_infrastructure = engine._infrastructure_node
    original_monitoring = engine._monitoring_node
    
    # Wrap node methods to track execution
    async def tracked_planner(state):
        result = await original_planner(state)
        tracker.record_node("planner", result)
        return result
    
    async def tracked_security(state):
        result = await original_security(state)
        tracker.record_node("security", result)
        return result
    
    async def tracked_cost_optimizer(state):
        result = await original_cost_optimizer(state)
        tracker.record_node("cost_optimizer", result)
        return result
    
    async def tracked_approval_gate(state):
        result = await original_approval_gate(state)
        tracker.record_node("approval_gate", result)
        return result
    
    async def tracked_infrastructure(state):
        result = await original_infrastructure(state)
        tracker.record_node("infrastructure", result)
        return result
    
    async def tracked_monitoring(state):
        result = await original_monitoring(state)
        tracker.record_node("monitoring", result)
        return result
    
    # Replace node methods with tracked versions
    engine._planner_node = tracked_planner
    engine._security_node = tracked_security
    engine._cost_optimizer_node = tracked_cost_optimizer
    engine._approval_gate_node = tracked_approval_gate
    engine._infrastructure_node = tracked_infrastructure
    engine._monitoring_node = tracked_monitoring
    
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
async def test_property_graph_node_execution_ordering(spec: DeploymentSpecification):
    """
    Property 3: Graph Node Execution Ordering
    
    For any deployment execution through the LangGraph workflow,
    the nodes SHALL execute in the following order:
    Planner → Security → Cost Optimizer → Approval Gate → Infrastructure → Monitoring
    
    No node SHALL execute before its predecessor nodes complete successfully.
    
    Validates: Requirements 3.2, 3.3, 3.4, 3.5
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
        # Even if deployment fails, we should verify ordering up to the failure point
        pass
    
    # Get execution order
    execution_order = tracker.get_execution_order()
    
    # Property assertion 1: Nodes execute in the correct order
    expected_order = ["planner", "security", "cost_optimizer", "approval_gate", "infrastructure", "monitoring"]
    
    # Verify that the execution order matches the expected order
    # (accounting for early termination if approval is rejected)
    assert tracker.verify_ordering(expected_order), \
        f"Nodes did not execute in expected order. Expected: {expected_order}, Got: {execution_order}"
    
    # Property assertion 2: No node executes before its predecessors
    assert tracker.verify_no_premature_execution(), \
        f"A node executed before its predecessors completed. Execution order: {execution_order}"
    
    # Property assertion 3: Planner always executes first (if any nodes execute)
    if len(execution_order) > 0:
        assert execution_order[0] == "planner", \
            f"Planner must execute first. Got: {execution_order[0]}"
    
    # Property assertion 4: Security executes after Planner
    if "security" in execution_order:
        planner_index = execution_order.index("planner")
        security_index = execution_order.index("security")
        assert security_index > planner_index, \
            "Security must execute after Planner"
    
    # Property assertion 5: Cost Optimizer executes after Security
    if "cost_optimizer" in execution_order:
        security_index = execution_order.index("security")
        cost_index = execution_order.index("cost_optimizer")
        assert cost_index > security_index, \
            "Cost Optimizer must execute after Security"
    
    # Property assertion 6: Approval Gate executes after Cost Optimizer
    if "approval_gate" in execution_order:
        cost_index = execution_order.index("cost_optimizer")
        approval_index = execution_order.index("approval_gate")
        assert approval_index > cost_index, \
            "Approval Gate must execute after Cost Optimizer"
    
    # Property assertion 7: Infrastructure executes after Approval Gate (if approved)
    if "infrastructure" in execution_order:
        approval_index = execution_order.index("approval_gate")
        infra_index = execution_order.index("infrastructure")
        assert infra_index > approval_index, \
            "Infrastructure must execute after Approval Gate"
        
        # Verify approval was granted
        approval_state = tracker.node_states.get("approval_gate", {})
        assert approval_state.get("user_approval") is True, \
            "Infrastructure should only execute if approval was granted"
    
    # Property assertion 8: Monitoring executes after Infrastructure
    if "monitoring" in execution_order:
        infra_index = execution_order.index("infrastructure")
        monitoring_index = execution_order.index("monitoring")
        assert monitoring_index > infra_index, \
            "Monitoring must execute after Infrastructure"
    
    # Property assertion 9: If approval is rejected, Infrastructure and Monitoring don't execute
    if "approval_gate" in execution_order:
        approval_state = tracker.node_states.get("approval_gate", {})
        if approval_state.get("user_approval") is not True:
            assert "infrastructure" not in execution_order, \
                "Infrastructure should not execute if approval was rejected"
            assert "monitoring" not in execution_order, \
                "Monitoring should not execute if approval was rejected"


@pytest.mark.asyncio
async def test_graph_node_ordering_with_low_cost():
    """Test that all nodes execute when cost is below threshold."""
    # Create a spec with low cost (should auto-approve)
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2"],
        configuration={
            "environment": "development",
            "cost_threshold": 1000.0  # High threshold
        }
    )
    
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
    
    execution_order = tracker.get_execution_order()
    
    # All nodes should execute
    expected_nodes = ["planner", "security", "cost_optimizer", "approval_gate", "infrastructure", "monitoring"]
    assert all(node in execution_order for node in expected_nodes), \
        f"Not all nodes executed. Expected: {expected_nodes}, Got: {execution_order}"
    
    # Verify correct order
    assert execution_order == expected_nodes, \
        f"Nodes executed in wrong order. Expected: {expected_nodes}, Got: {execution_order}"


@pytest.mark.asyncio
async def test_graph_node_ordering_with_high_cost():
    """Test that Infrastructure and Monitoring don't execute when cost exceeds threshold."""
    # Create a spec with high cost (should require approval)
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2", "rds"],
        configuration={
            "environment": "production",
            "cost_threshold": 10.0  # Low threshold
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
    
    execution_order = tracker.get_execution_order()
    
    # Planner, Security, Cost Optimizer, and Approval Gate should execute
    expected_nodes = ["planner", "security", "cost_optimizer", "approval_gate"]
    assert all(node in execution_order for node in expected_nodes), \
        f"Expected nodes did not execute. Expected: {expected_nodes}, Got: {execution_order}"
    
    # Infrastructure and Monitoring should NOT execute (approval pending)
    assert "infrastructure" not in execution_order, \
        "Infrastructure should not execute when approval is pending"
    assert "monitoring" not in execution_order, \
        "Monitoring should not execute when approval is pending"
