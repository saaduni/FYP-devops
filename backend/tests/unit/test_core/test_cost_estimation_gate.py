"""Property-based tests for cost estimation gate.

Property 10: Cost Estimation Gate
For any deployment where the estimated cost exceeds the user-defined threshold,
the system SHALL pause execution and require explicit user approval before
provisioning any resources.

Validates: Requirements 8.1, 8.4
"""

import pytest
from hypothesis import given, strategies as st, assume, settings, HealthCheck
from unittest.mock import Mock, AsyncMock, patch

from core.orchestration_engine import OrchestrationEngine
from core.models import (
    GraphState,
    DeploymentSpecification,
    Intent,
    AppType,
)
from services.cost_threshold_service import CostThresholdService


# Strategy for generating valid cost values (0 to 10000 USD)
cost_strategy = st.floats(min_value=0.0, max_value=10000.0, allow_nan=False, allow_infinity=False)

# Strategy for generating valid threshold values (0 to 10000 USD)
threshold_strategy = st.floats(min_value=0.0, max_value=10000.0, allow_nan=False, allow_infinity=False)


def create_mock_services():
    """Create mock services for testing."""
    mock_cost_threshold_service = Mock(spec=CostThresholdService)
    mock_cost_threshold_service.get_user_cost_threshold = AsyncMock()
    mock_cost_threshold_service.get_auto_approve_setting = AsyncMock(return_value=False)
    mock_cost_threshold_service.get_default_threshold = Mock(return_value=100.0)
    
    mock_notification_service = Mock()
    mock_notification_service.send_approval_request = AsyncMock()
    
    return mock_cost_threshold_service, mock_notification_service


def create_test_state(estimated_cost: float, user_id: str = "test_user") -> GraphState:
    """
    Create a test GraphState with specified cost.

    Args:
        estimated_cost: Total estimated cost
        user_id: User identifier

    Returns:
        GraphState for testing
    """
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2", "rds"],
        configuration={"user_id": user_id, "tenant_id": "test_tenant"},
        is_ambiguous=False
    )

    spec = DeploymentSpecification(
        intent=intent,
        resources=[
            {"type": "ec2", "name": "web-server", "instance_type": "t2.micro"},
            {"type": "rds", "name": "database", "instance_class": "db.t2.micro"}
        ],
        security_config={},
        monitoring_config={}
    )

    return {
        "deployment_spec": spec,
        "deployment_plan": {"resources": []},
        "security_validation": {"violations": []},
        "cost_estimate": {
            "estimate": {"ec2": estimated_cost * 0.6, "rds": estimated_cost * 0.4},
            "total_cost": estimated_cost,
            "recommendations": []
        },
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "cost_estimated",
        "progress": 60
    }


@pytest.mark.asyncio
@given(
    estimated_cost=cost_strategy,
    threshold=threshold_strategy
)
@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
async def test_cost_gate_approval_required_property(
    estimated_cost,
    threshold
):
    """
    Property 10: Cost Estimation Gate

    For ANY deployment where estimated_cost > threshold,
    the system SHALL require user approval (user_approval = None)
    and SHALL NOT auto-approve (approval_required = True).

    For ANY deployment where estimated_cost <= threshold,
    the system SHALL auto-approve (user_approval = True)
    and SHALL NOT require approval (approval_required = False).
    """
    # Create fresh mocks for each test run
    mock_cost_threshold_service, mock_notification_service = create_mock_services()
    orchestration_engine = OrchestrationEngine(
        cost_threshold_service=mock_cost_threshold_service,
        notification_service=mock_notification_service
    )
    
    # Setup mock to return the test threshold
    mock_cost_threshold_service.get_user_cost_threshold.return_value = threshold

    # Create test state
    state = create_test_state(estimated_cost)

    # Execute approval gate node
    result_state = await orchestration_engine._approval_gate_node(state)

    # Property verification
    if estimated_cost > threshold:
        # Cost exceeds threshold - MUST require approval
        assert result_state["user_approval"] is None, \
            f"Expected user_approval=None when cost ({estimated_cost:.2f}) > threshold ({threshold:.2f}), got {result_state['user_approval']}"
        
        assert result_state.get("approval_required") is True, \
            f"Expected approval_required=True when cost ({estimated_cost:.2f}) > threshold ({threshold:.2f})"
        
        assert "Awaiting user approval" in result_state["current_step"], \
            f"Expected 'Awaiting user approval' in current_step when cost exceeds threshold"
        
        # Verify notification was sent
        mock_notification_service.send_approval_request.assert_called_once()
        
    else:
        # Cost is within threshold - MUST auto-approve
        assert result_state["user_approval"] is True, \
            f"Expected user_approval=True when cost ({estimated_cost:.2f}) <= threshold ({threshold:.2f}), got {result_state['user_approval']}"
        
        assert result_state.get("approval_required") is False, \
            f"Expected approval_required=False when cost ({estimated_cost:.2f}) <= threshold ({threshold:.2f})"
        
        # Notification should NOT be sent for auto-approved deployments
        mock_notification_service.send_approval_request.assert_not_called()


@pytest.mark.asyncio
@given(
    estimated_cost=cost_strategy,
    threshold=threshold_strategy
)
@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
async def test_cost_gate_no_resources_provisioned_before_approval(
    estimated_cost,
    threshold
):
    """
    Property 10 (Part 2): No Resources Provisioned Before Approval

    For ANY deployment where estimated_cost > threshold,
    the system SHALL NOT provision any resources until user approval is granted.
    The provisioned_resources list MUST remain empty.
    """
    # Create fresh mocks for each test run
    mock_cost_threshold_service, mock_notification_service = create_mock_services()
    orchestration_engine = OrchestrationEngine(
        cost_threshold_service=mock_cost_threshold_service,
        notification_service=mock_notification_service
    )
    
    # Setup mock to return the test threshold
    mock_cost_threshold_service.get_user_cost_threshold.return_value = threshold

    # Create test state
    state = create_test_state(estimated_cost)

    # Execute approval gate node
    result_state = await orchestration_engine._approval_gate_node(state)

    # Property verification: No resources should be provisioned at approval gate
    assert result_state["provisioned_resources"] == [], \
        f"Expected no resources provisioned at approval gate, found {len(result_state['provisioned_resources'])} resources"

    # If approval is required, verify the workflow would pause
    if estimated_cost > threshold:
        # The _should_proceed routing function should return "reject" when approval is None
        routing_decision = orchestration_engine._should_proceed(result_state)
        assert routing_decision == "reject", \
            f"Expected workflow to pause (reject) when approval required, got {routing_decision}"


@pytest.mark.asyncio
@given(estimated_cost=cost_strategy)
@settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
async def test_cost_gate_with_auto_approve_enabled(
    estimated_cost
):
    """
    Test cost gate behavior when auto-approve is enabled.

    When auto_approve_low_cost is enabled and cost is within threshold,
    the deployment should be auto-approved.
    """
    # Create fresh mocks for each test run
    mock_cost_threshold_service, mock_notification_service = create_mock_services()
    orchestration_engine = OrchestrationEngine(
        cost_threshold_service=mock_cost_threshold_service,
        notification_service=mock_notification_service
    )
    
    # Set threshold higher than cost to ensure we're within limits
    threshold = estimated_cost + 100.0
    
    # Setup mocks
    mock_cost_threshold_service.get_user_cost_threshold.return_value = threshold
    mock_cost_threshold_service.get_auto_approve_setting.return_value = True

    # Create test state
    state = create_test_state(estimated_cost)

    # Execute approval gate node
    result_state = await orchestration_engine._approval_gate_node(state)

    # Verify auto-approval
    assert result_state["user_approval"] is True, \
        f"Expected auto-approval when cost ({estimated_cost:.2f}) <= threshold ({threshold:.2f}) with auto-approve enabled"
    
    assert "auto-approve enabled" in result_state["current_step"].lower(), \
        "Expected 'auto-approve enabled' message in current_step"


@pytest.mark.asyncio
async def test_cost_gate_exact_threshold_boundary():
    """
    Test cost gate behavior at exact threshold boundary.

    When cost exactly equals threshold, it should NOT require approval
    (cost <= threshold means auto-approve).
    """
    # Create fresh mocks
    mock_cost_threshold_service, mock_notification_service = create_mock_services()
    orchestration_engine = OrchestrationEngine(
        cost_threshold_service=mock_cost_threshold_service,
        notification_service=mock_notification_service
    )
    
    threshold = 100.0
    estimated_cost = 100.0  # Exactly at threshold

    # Setup mock
    mock_cost_threshold_service.get_user_cost_threshold.return_value = threshold

    # Create test state
    state = create_test_state(estimated_cost)

    # Execute approval gate node
    result_state = await orchestration_engine._approval_gate_node(state)

    # Verify auto-approval at boundary
    assert result_state["user_approval"] is True, \
        f"Expected auto-approval when cost equals threshold (both {threshold:.2f})"
    
    assert result_state.get("approval_required") is False, \
        "Expected no approval required when cost equals threshold"


@pytest.mark.asyncio
async def test_cost_gate_zero_cost():
    """
    Test cost gate behavior with zero cost.

    Zero cost deployments should always be auto-approved.
    """
    # Create fresh mocks
    mock_cost_threshold_service, mock_notification_service = create_mock_services()
    orchestration_engine = OrchestrationEngine(
        cost_threshold_service=mock_cost_threshold_service,
        notification_service=mock_notification_service
    )
    
    threshold = 100.0
    estimated_cost = 0.0

    # Setup mock
    mock_cost_threshold_service.get_user_cost_threshold.return_value = threshold

    # Create test state
    state = create_test_state(estimated_cost)

    # Execute approval gate node
    result_state = await orchestration_engine._approval_gate_node(state)

    # Verify auto-approval for zero cost
    assert result_state["user_approval"] is True, \
        "Expected auto-approval for zero cost deployment"
    
    assert result_state.get("approval_required") is False, \
        "Expected no approval required for zero cost deployment"


@pytest.mark.asyncio
async def test_cost_gate_no_user_id_uses_default_threshold():
    """
    Test cost gate behavior when no user_id is provided.

    Should fall back to default threshold.
    """
    # Create fresh mocks
    mock_cost_threshold_service, mock_notification_service = create_mock_services()
    orchestration_engine = OrchestrationEngine(
        cost_threshold_service=mock_cost_threshold_service,
        notification_service=mock_notification_service
    )
    
    estimated_cost = 150.0
    default_threshold = 100.0

    # Setup mock
    mock_cost_threshold_service.get_default_threshold.return_value = default_threshold

    # Create state without user_id
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2"],
        configuration={},  # No user_id
        is_ambiguous=False
    )

    spec = DeploymentSpecification(
        intent=intent,
        resources=[{"type": "ec2", "name": "web-server"}],
        security_config={},
        monitoring_config={}
    )

    state = {
        "deployment_spec": spec,
        "deployment_plan": {},
        "security_validation": {},
        "cost_estimate": {"total_cost": estimated_cost, "estimate": {}},
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "cost_estimated",
        "progress": 60
    }

    # Execute approval gate node
    result_state = await orchestration_engine._approval_gate_node(state)

    # Verify default threshold was used
    mock_cost_threshold_service.get_default_threshold.assert_called_once()
    
    # Since cost (150) > default threshold (100), should require approval
    assert result_state["user_approval"] is None, \
        "Expected approval required when cost exceeds default threshold"


@pytest.mark.asyncio
@given(
    estimated_cost=cost_strategy,
    threshold=threshold_strategy
)
@settings(max_examples=50, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
async def test_cost_gate_preserves_other_state_fields(
    estimated_cost,
    threshold
):
    """
    Test that approval gate preserves all other state fields.

    The approval gate should only modify approval-related fields
    and should not affect other parts of the state.
    """
    # Create fresh mocks
    mock_cost_threshold_service, mock_notification_service = create_mock_services()
    orchestration_engine = OrchestrationEngine(
        cost_threshold_service=mock_cost_threshold_service,
        notification_service=mock_notification_service
    )
    
    # Setup mock
    mock_cost_threshold_service.get_user_cost_threshold.return_value = threshold

    # Create test state with various fields
    state = create_test_state(estimated_cost)
    original_spec = state["deployment_spec"]
    original_plan = state["deployment_plan"]
    original_security = state["security_validation"]
    original_cost_estimate = state["cost_estimate"]

    # Execute approval gate node
    result_state = await orchestration_engine._approval_gate_node(state)

    # Verify other fields are preserved
    assert result_state["deployment_spec"] == original_spec, \
        "Approval gate should not modify deployment_spec"
    
    assert result_state["deployment_plan"] == original_plan, \
        "Approval gate should not modify deployment_plan"
    
    assert result_state["security_validation"] == original_security, \
        "Approval gate should not modify security_validation"
    
    assert result_state["cost_estimate"] == original_cost_estimate, \
        "Approval gate should not modify cost_estimate"
    
    assert result_state["provisioned_resources"] == [], \
        "Approval gate should not provision resources"
    
    assert result_state["errors"] == [], \
        "Approval gate should not add errors for cost threshold checks"
