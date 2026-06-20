"""Unit tests for rollback service."""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from services.rollback_service import RollbackService, RollbackError
from services.notification_service import NotificationService, NotificationChannel
from services.logging_service import LoggingService
from aws.integration_layer import AWSIntegrationLayer, ProvisioningResult


@pytest.fixture
def mock_aws_layer():
    """Mock AWS integration layer."""
    aws_layer = MagicMock(spec=AWSIntegrationLayer)
    
    # Mock resource deletion manager
    deletion_manager = MagicMock()
    deletion_manager.delete_resources = AsyncMock(return_value={
        'total': 3,
        'successful': 3,
        'failed': 0,
        'errors': [],
        'log': []
    })
    aws_layer.resource_deletion_manager = deletion_manager
    
    return aws_layer


@pytest.fixture
def mock_notification_service():
    """Mock notification service."""
    service = MagicMock(spec=NotificationService)
    service.notify_deployment_failure = AsyncMock()
    service.notify_rollback_success = AsyncMock()
    service.notify_rollback_failure = AsyncMock()
    return service


@pytest.fixture
def mock_logging_service():
    """Mock logging service."""
    service = MagicMock(spec=LoggingService)
    service.log_error = AsyncMock()
    service.log_command = AsyncMock()
    return service


@pytest.fixture
def rollback_service(mock_aws_layer, mock_notification_service, mock_logging_service):
    """Create rollback service with mocked dependencies."""
    return RollbackService(
        aws_layer=mock_aws_layer,
        notification_service=mock_notification_service,
        logging_service=mock_logging_service
    )


@pytest.fixture
def sample_resources():
    """Sample provisioned resources."""
    return [
        ProvisioningResult(
            resource_id="i-123",
            resource_type="ec2",
            resource_arn="arn:aws:ec2:us-east-1:123456789012:instance/i-123",
            status="provisioned",
            details={"name": "web-server"}
        ),
        ProvisioningResult(
            resource_id="db-456",
            resource_type="rds",
            resource_arn="arn:aws:rds:us-east-1:123456789012:db:db-456",
            status="provisioned",
            details={"name": "app-database"}
        ),
        ProvisioningResult(
            resource_id="bucket-789",
            resource_type="s3",
            resource_arn="arn:aws:s3:::bucket-789",
            status="provisioned",
            details={"name": "app-storage"}
        )
    ]


@pytest.mark.asyncio
async def test_detect_and_trigger_rollback_success(
    rollback_service,
    mock_notification_service,
    mock_logging_service,
    sample_resources
):
    """Test successful rollback after deployment failure."""
    deployment_id = "deploy-123"
    user_id = "user-456"
    error = Exception("Deployment failed")
    deployment_context = {
        "current_step": "infrastructure_provisioning",
        "progress": 60
    }

    result = await rollback_service.detect_and_trigger_rollback(
        deployment_id=deployment_id,
        user_id=user_id,
        error=error,
        provisioned_resources=sample_resources,
        deployment_context=deployment_context
    )

    # Verify result
    assert result["status"] == "rolled_back"
    assert result["deployment_id"] == deployment_id
    assert "rollback_result" in result

    # Verify notifications were sent
    mock_notification_service.notify_deployment_failure.assert_called_once()
    mock_notification_service.notify_rollback_success.assert_called_once()

    # Verify logging
    mock_logging_service.log_error.assert_called_once()
    mock_logging_service.log_command.assert_called_once()


@pytest.mark.asyncio
async def test_detect_and_trigger_rollback_failure(
    rollback_service,
    mock_aws_layer,
    mock_notification_service,
    sample_resources
):
    """Test rollback failure handling."""
    # Configure mock to simulate rollback failure
    mock_aws_layer.resource_deletion_manager.delete_resources = AsyncMock(return_value={
        'total': 3,
        'successful': 1,
        'failed': 2,
        'errors': [
            {'resource_id': 'i-123', 'resource_type': 'ec2', 'error': 'Access denied'},
            {'resource_id': 'db-456', 'resource_type': 'rds', 'error': 'Deletion protection'}
        ],
        'log': []
    })

    deployment_id = "deploy-123"
    user_id = "user-456"
    error = Exception("Deployment failed")
    deployment_context = {"current_step": "infrastructure_provisioning"}

    result = await rollback_service.detect_and_trigger_rollback(
        deployment_id=deployment_id,
        user_id=user_id,
        error=error,
        provisioned_resources=sample_resources,
        deployment_context=deployment_context
    )

    # Verify result indicates rollback failure
    assert result["status"] == "rollback_failed"
    assert "rollback_failure" in result

    # Verify failure notification was sent
    mock_notification_service.notify_rollback_failure.assert_called_once()


@pytest.mark.asyncio
async def test_execute_rollback_success(
    rollback_service,
    mock_aws_layer,
    mock_logging_service,
    sample_resources
):
    """Test successful rollback execution."""
    deployment_id = "deploy-123"
    user_id = "user-456"

    result = await rollback_service.execute_rollback(
        deployment_id=deployment_id,
        user_id=user_id,
        provisioned_resources=sample_resources
    )

    # Verify result
    assert result["status"] == "success"
    assert result["resources_deleted"] == 3
    assert result["duration_seconds"] >= 0

    # Verify AWS layer was called with reverse order
    mock_aws_layer.resource_deletion_manager.delete_resources.assert_called_once_with(
        resources=sample_resources,
        reverse_order=True
    )

    # Verify logging
    mock_logging_service.log_command.assert_called_once()


@pytest.mark.asyncio
async def test_execute_rollback_no_resources(
    rollback_service,
    mock_aws_layer
):
    """Test rollback with no resources to delete."""
    deployment_id = "deploy-123"
    user_id = "user-456"

    result = await rollback_service.execute_rollback(
        deployment_id=deployment_id,
        user_id=user_id,
        provisioned_resources=[]
    )

    # Verify result
    assert result["status"] == "no_resources"
    assert result["resources_deleted"] == 0

    # Verify AWS layer was not called
    mock_aws_layer.resource_deletion_manager.delete_resources.assert_not_called()


@pytest.mark.asyncio
async def test_execute_rollback_partial_failure(
    rollback_service,
    mock_aws_layer,
    sample_resources
):
    """Test rollback with partial deletion failure."""
    # Configure mock to simulate partial failure
    mock_aws_layer.resource_deletion_manager.delete_resources = AsyncMock(return_value={
        'total': 3,
        'successful': 2,
        'failed': 1,
        'errors': [
            {'resource_id': 'i-123', 'resource_type': 'ec2', 'error': 'Access denied'}
        ],
        'log': []
    })

    deployment_id = "deploy-123"
    user_id = "user-456"

    with pytest.raises(RollbackError) as exc_info:
        await rollback_service.execute_rollback(
            deployment_id=deployment_id,
            user_id=user_id,
            provisioned_resources=sample_resources
        )

    # Verify error contains failed resources
    assert hasattr(exc_info.value, 'failed_resources')
    assert len(exc_info.value.failed_resources) == 1


@pytest.mark.asyncio
async def test_handle_rollback_failure(
    rollback_service,
    mock_notification_service,
    mock_logging_service
):
    """Test rollback failure handling."""
    deployment_id = "deploy-123"
    user_id = "user-456"
    failed_resources = [
        {"resource_type": "ec2", "resource_id": "i-123", "error": "Access denied"},
        {"resource_type": "rds", "resource_id": "db-456", "error": "Deletion protection"}
    ]

    result = await rollback_service.handle_rollback_failure(
        deployment_id=deployment_id,
        user_id=user_id,
        failed_resources=failed_resources
    )

    # Verify result
    assert result["status"] == "manual_intervention_required"
    assert result["deployment_id"] == deployment_id
    assert len(result["failed_resources"]) == 2
    assert len(result["cleanup_instructions"]) > 0

    # Verify notifications and logging
    mock_notification_service.notify_rollback_failure.assert_called_once()
    mock_logging_service.log_error.assert_called_once()


def test_generate_cleanup_instructions(rollback_service):
    """Test cleanup instructions generation."""
    failed_resources = [
        {"resource_type": "ec2", "resource_id": "i-123", "error": "Access denied"},
        {"resource_type": "rds", "resource_id": "db-456", "error": "Deletion protection"}
    ]

    instructions = rollback_service._generate_cleanup_instructions(failed_resources)

    # Verify instructions contain resource details
    assert len(instructions) > 0
    assert any("i-123" in i for i in instructions)
    assert any("db-456" in i for i in instructions)
    assert any("AWS Console" in i for i in instructions)
    assert any("EC2" in i for i in instructions)
    assert any("RDS" in i for i in instructions)
