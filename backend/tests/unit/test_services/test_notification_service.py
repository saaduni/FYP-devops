"""Unit tests for notification service."""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from services.notification_service import (
    NotificationService,
    NotificationType,
    NotificationChannel
)


@pytest.fixture
def mock_websocket_manager():
    """Mock WebSocket manager."""
    manager = MagicMock()
    manager.broadcast_status = AsyncMock()
    return manager


@pytest.fixture
def notification_service(mock_websocket_manager):
    """Create notification service with mocked dependencies."""
    return NotificationService(
        websocket_manager=mock_websocket_manager,
        email_service=None,
        slack_service=None
    )


@pytest.mark.asyncio
async def test_notify_deployment_failure(notification_service, mock_websocket_manager):
    """Test deployment failure notification."""
    deployment_id = "deploy-123"
    user_id = "user-456"
    error_details = {
        "error_type": "SecurityViolation",
        "error_message": "IAM policy too permissive",
        "failed_step": "security_validation"
    }

    await notification_service.notify_deployment_failure(
        deployment_id=deployment_id,
        user_id=user_id,
        error_details=error_details,
        channels=[NotificationChannel.WEBSOCKET]
    )

    # Verify WebSocket notification was sent
    mock_websocket_manager.broadcast_status.assert_called_once()


@pytest.mark.asyncio
async def test_notify_rollback_success(notification_service, mock_websocket_manager):
    """Test rollback success notification."""
    deployment_id = "deploy-123"
    user_id = "user-456"
    rollback_details = {
        "resources_deleted": 5,
        "duration_seconds": 45.2
    }

    await notification_service.notify_rollback_success(
        deployment_id=deployment_id,
        user_id=user_id,
        rollback_details=rollback_details,
        channels=[NotificationChannel.WEBSOCKET]
    )

    # Verify WebSocket notification was sent
    mock_websocket_manager.broadcast_status.assert_called_once()


@pytest.mark.asyncio
async def test_notify_rollback_failure(notification_service, mock_websocket_manager):
    """Test rollback failure notification."""
    deployment_id = "deploy-123"
    user_id = "user-456"
    failure_details = {
        "failed_resources": [
            {"type": "ec2", "id": "i-123", "error": "Access denied"}
        ]
    }

    await notification_service.notify_rollback_failure(
        deployment_id=deployment_id,
        user_id=user_id,
        failure_details=failure_details,
        channels=[NotificationChannel.WEBSOCKET]
    )

    # Verify WebSocket notification was sent
    mock_websocket_manager.broadcast_status.assert_called_once()


@pytest.mark.asyncio
async def test_notify_cloudwatch_alarm(notification_service, mock_websocket_manager):
    """Test CloudWatch alarm notification."""
    alarm_name = "high-cpu-alarm"
    user_id = "user-456"
    alarm_details = {
        "metric_name": "CPUUtilization",
        "current_value": 95.5,
        "threshold": 80.0,
        "severity": "high"
    }

    await notification_service.notify_cloudwatch_alarm(
        alarm_name=alarm_name,
        alarm_details=alarm_details,
        user_id=user_id,
        channels=[NotificationChannel.WEBSOCKET]
    )

    # Verify WebSocket notification was sent
    mock_websocket_manager.broadcast_status.assert_called_once()


def test_format_failure_message(notification_service):
    """Test failure message formatting."""
    error_details = {
        "error_type": "NetworkError",
        "error_message": "Connection timeout",
        "failed_step": "infrastructure_provisioning"
    }

    message = notification_service._format_failure_message(error_details)

    assert "infrastructure_provisioning" in message
    assert "NetworkError" in message
    assert "Connection timeout" in message


def test_generate_remediation_suggestions_security(notification_service):
    """Test remediation suggestions for security errors."""
    error_details = {
        "error_type": "SecurityViolation",
        "error_message": "IAM policy too permissive"
    }

    suggestions = notification_service._generate_remediation_suggestions(error_details)

    assert len(suggestions) > 0
    assert any("IAM" in s or "security" in s.lower() for s in suggestions)


def test_generate_remediation_suggestions_cost(notification_service):
    """Test remediation suggestions for cost errors."""
    error_details = {
        "error_type": "CostExceeded",
        "error_message": "Budget limit exceeded"
    }

    suggestions = notification_service._generate_remediation_suggestions(error_details)

    assert len(suggestions) > 0
    assert any("cost" in s.lower() for s in suggestions)


def test_generate_cleanup_instructions(notification_service):
    """Test manual cleanup instructions generation."""
    failure_details = {
        "failed_resources": [
            {"type": "ec2", "id": "i-123", "error": "Access denied"},
            {"type": "rds", "id": "db-456", "error": "Deletion protection enabled"}
        ]
    }

    instructions = notification_service._generate_cleanup_instructions(failure_details)

    assert len(instructions) > 0
    assert any("i-123" in i for i in instructions)
    assert any("db-456" in i for i in instructions)
    assert any("AWS Console" in i for i in instructions)
