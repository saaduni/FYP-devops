"""Unit tests for the OrchestrationEngine."""

import pytest
from core.models import (
    AppType,
    Intent,
    DeploymentSpecification,
)
from core.orchestration_engine import OrchestrationEngine


@pytest.fixture
def sample_deployment_spec():
    """Create a sample deployment specification for testing."""
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2", "rds", "s3"],
        configuration={
            "environment": "production",
            "cost_threshold": 100.0
        }
    )

    return DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "ec2",
                "name": "web-server",
                "instance_type": "t2.micro"
            },
            {
                "type": "rds",
                "name": "database",
                "instance_class": "db.t2.micro",
                "allocated_storage": 20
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
            "alarm_count": 5,
            "dashboard_count": 1
        }
    )


@pytest.mark.asyncio
async def test_orchestration_engine_initialization():
    """Test that OrchestrationEngine initializes correctly."""
    engine = OrchestrationEngine()
    
    assert engine is not None
    assert engine.graph is not None
    assert engine.memory is not None


@pytest.mark.asyncio
async def test_execute_deployment(sample_deployment_spec):
    """Test deployment execution through the graph."""
    engine = OrchestrationEngine()
    
    # Track status updates
    status_updates = []
    
    def on_status_update(message: str, progress: int):
        status_updates.append({"message": message, "progress": progress})
    
    # Execute deployment
    result = await engine.execute_deployment(
        sample_deployment_spec,
        on_status_update
    )
    
    # Verify result structure
    assert result is not None
    assert "deployment_spec" in result
    assert "deployment_plan" in result
    assert "security_validation" in result
    assert "cost_estimate" in result
    assert "provisioned_resources" in result
    assert "monitoring_config" in result
    
    # Verify deployment plan was created
    assert result["deployment_plan"] is not None
    assert "resource_order" in result["deployment_plan"]
    
    # Verify security validation passed
    assert result["security_validation"] is not None
    assert result["security_validation"]["passed"] is True
    
    # Verify cost estimate was calculated
    assert result["cost_estimate"] is not None
    assert "estimate" in result["cost_estimate"]
    assert "total_cost" in result["cost_estimate"]
    
    # Verify resources were provisioned
    assert len(result["provisioned_resources"]) > 0
    
    # Verify monitoring was configured
    assert result["monitoring_config"] is not None
    assert "dashboard_url" in result["monitoring_config"]
    
    # Verify status updates were received
    assert len(status_updates) > 0


@pytest.mark.asyncio
async def test_deployment_planner_node(sample_deployment_spec):
    """Test the deployment planner node."""
    engine = OrchestrationEngine()
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": None,
        "security_validation": None,
        "cost_estimate": None,
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._planner_node(initial_state)
    
    assert result["deployment_plan"] is not None
    assert "resource_order" in result["deployment_plan"]
    assert "dependencies" in result["deployment_plan"]
    assert "estimated_duration" in result["deployment_plan"]
    assert result["progress"] == 20


@pytest.mark.asyncio
async def test_security_node(sample_deployment_spec):
    """Test the security validation node."""
    engine = OrchestrationEngine()
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": None,
        "security_validation": None,
        "cost_estimate": None,
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._security_node(initial_state)
    
    assert result["security_validation"] is not None
    assert "passed" in result["security_validation"]
    assert "violations" in result["security_validation"]
    assert result["progress"] == 40


@pytest.mark.asyncio
async def test_cost_optimizer_node(sample_deployment_spec):
    """Test the cost optimizer node."""
    engine = OrchestrationEngine()
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": None,
        "security_validation": None,
        "cost_estimate": None,
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._cost_optimizer_node(initial_state)
    
    assert result["cost_estimate"] is not None
    assert "estimate" in result["cost_estimate"]
    assert "recommendations" in result["cost_estimate"]
    assert "total_cost" in result["cost_estimate"]
    assert result["progress"] == 60


@pytest.mark.asyncio
async def test_approval_gate_auto_approve(sample_deployment_spec):
    """Test approval gate with cost under threshold."""
    engine = OrchestrationEngine()
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": None,
        "security_validation": None,
        "cost_estimate": {
            "estimate": {"ec2": 10.0, "rds": 15.0},
            "total_cost": 25.0
        },
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._approval_gate_node(initial_state)
    
    assert result["user_approval"] is True


@pytest.mark.asyncio
async def test_approval_gate_requires_approval(sample_deployment_spec):
    """Test approval gate with cost exceeding threshold."""
    engine = OrchestrationEngine()
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": None,
        "security_validation": None,
        "cost_estimate": {
            "estimate": {"ec2": 100.0, "rds": 150.0},
            "total_cost": 250.0
        },
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._approval_gate_node(initial_state)
    
    assert result["user_approval"] is None  # Pending approval
    assert "Awaiting user approval" in result["current_step"]


@pytest.mark.asyncio
async def test_infrastructure_node(sample_deployment_spec):
    """Test the infrastructure provisioning node."""
    engine = OrchestrationEngine()
    
    deployment_plan = {
        "resource_order": ["web-server", "database", "storage-bucket"],
        "dependencies": {},
        "estimated_duration": 180
    }
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": deployment_plan,
        "security_validation": None,
        "cost_estimate": None,
        "provisioned_resources": [],
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._infrastructure_node(initial_state)
    
    assert len(result["provisioned_resources"]) > 0
    assert result["progress"] == 80


@pytest.mark.asyncio
async def test_monitoring_node(sample_deployment_spec):
    """Test the monitoring configuration node."""
    engine = OrchestrationEngine()
    
    provisioned_resources = [
        {
            "name": "web-server",
            "type": "ec2",
            "status": "provisioned"
        }
    ]
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": None,
        "security_validation": None,
        "cost_estimate": None,
        "provisioned_resources": provisioned_resources,
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._monitoring_node(initial_state)
    
    assert result["monitoring_config"] is not None
    assert "dashboard_url" in result["monitoring_config"]
    assert "alarms" in result["monitoring_config"]
    assert result["progress"] == 100


@pytest.mark.asyncio
async def test_rollback_node(sample_deployment_spec):
    """Test the rollback node."""
    engine = OrchestrationEngine()
    
    provisioned_resources = [
        {"name": "web-server", "type": "ec2"},
        {"name": "database", "type": "rds"}
    ]
    
    initial_state = {
        "deployment_spec": sample_deployment_spec,
        "deployment_plan": None,
        "security_validation": None,
        "cost_estimate": None,
        "provisioned_resources": provisioned_resources,
        "monitoring_config": None,
        "errors": [],
        "user_approval": None,
        "current_step": "initializing",
        "progress": 0
    }
    
    result = await engine._rollback_node(initial_state)
    
    assert len(result["provisioned_resources"]) == 0
    assert "deleted_resources" in result
    assert len(result["deleted_resources"]) == 2
    assert result["progress"] == 0
