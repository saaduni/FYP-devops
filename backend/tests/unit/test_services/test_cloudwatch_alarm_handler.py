"""Unit tests for CloudWatch alarm handler."""

import pytest
import json
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from services.cloudwatch_alarm_handler import CloudWatchAlarmHandler
from services.notification_service import NotificationService, NotificationChannel


@pytest.fixture
def mock_notification_service():
    """Mock notification service."""
    service = MagicMock(spec=NotificationService)
    service.notify_cloudwatch_alarm = AsyncMock()
    return service


@pytest.fixture
def alarm_handler(mock_notification_service):
    """Create CloudWatch alarm handler with mocked dependencies."""
    return CloudWatchAlarmHandler(
        notification_service=mock_notification_service
    )


@pytest.fixture
def sns_alarm_event():
    """Sample SNS alarm event."""
    return {
        "Type": "Notification",
        "Message": json.dumps({
            "AlarmName": "high-cpu-alarm",
            "AlarmDescription": "CPU utilization is too high",
            "AlarmArn": "arn:aws:cloudwatch:us-east-1:123456789012:alarm:high-cpu-alarm",
            "NewStateValue": "ALARM",
            "OldStateValue": "OK",
            "NewStateReason": "Threshold Crossed: 1 datapoint [95.5] was greater than the threshold (80.0)",
            "StateChangeTime": "2024-01-15T10:30:00.000Z",
            "Trigger": {
                "MetricName": "CPUUtilization",
                "Namespace": "AWS/EC2",
                "Threshold": 80.0,
                "ComparisonOperator": "GreaterThanThreshold",
                "EvaluationPeriods": 2,
                "DatapointsToAlarm": 1
            }
        })
    }


@pytest.fixture
def direct_alarm_event():
    """Sample direct alarm event."""
    return {
        "alarm_name": "high-memory-alarm",
        "alarm_description": "Memory utilization is too high",
        "alarm_arn": "arn:aws:cloudwatch:us-east-1:123456789012:alarm:high-memory-alarm",
        "state": "ALARM",
        "previous_state": "OK",
        "reason": "Memory usage exceeded threshold",
        "metric_name": "MemoryUtilization",
        "namespace": "AWS/EC2",
        "threshold": 85.0,
        "current_value": 92.5,
        "comparison_operator": "GreaterThanThreshold",
        "evaluation_periods": 2,
        "datapoints_to_alarm": 1,
        "timestamp": "2024-01-15T10:30:00.000Z",
        "region": "us-east-1",
        "account_id": "123456789012"
    }


@pytest.mark.asyncio
async def test_handle_sns_alarm_event(
    alarm_handler,
    mock_notification_service,
    sns_alarm_event
):
    """Test handling SNS alarm event."""
    user_id = "user-123"

    await alarm_handler.handle_alarm_event(
        alarm_event=sns_alarm_event,
        user_id=user_id,
        notification_channels=[NotificationChannel.WEBSOCKET]
    )

    # Verify notification was sent
    mock_notification_service.notify_cloudwatch_alarm.assert_called_once()
    call_args = mock_notification_service.notify_cloudwatch_alarm.call_args

    assert call_args.kwargs["alarm_name"] == "high-cpu-alarm"
    assert call_args.kwargs["user_id"] == user_id
    assert NotificationChannel.WEBSOCKET in call_args.kwargs["channels"]


@pytest.mark.asyncio
async def test_handle_direct_alarm_event(
    alarm_handler,
    mock_notification_service,
    direct_alarm_event
):
    """Test handling direct alarm event."""
    user_id = "user-123"

    await alarm_handler.handle_alarm_event(
        alarm_event=direct_alarm_event,
        user_id=user_id,
        notification_channels=[NotificationChannel.WEBSOCKET, NotificationChannel.EMAIL]
    )

    # Verify notification was sent
    mock_notification_service.notify_cloudwatch_alarm.assert_called_once()
    call_args = mock_notification_service.notify_cloudwatch_alarm.call_args

    assert call_args.kwargs["alarm_name"] == "high-memory-alarm"
    assert call_args.kwargs["user_id"] == user_id
    assert len(call_args.kwargs["channels"]) == 2


def test_parse_sns_alarm(alarm_handler, sns_alarm_event):
    """Test parsing SNS alarm message."""
    alarm_details = alarm_handler._parse_alarm_event(sns_alarm_event)

    assert alarm_details["alarm_name"] == "high-cpu-alarm"
    assert alarm_details["state"] == "ALARM"
    assert alarm_details["previous_state"] == "OK"
    assert alarm_details["metric_name"] == "CPUUtilization"
    assert alarm_details["threshold"] == 80.0
    assert alarm_details["region"] == "us-east-1"


def test_parse_direct_alarm(alarm_handler, direct_alarm_event):
    """Test parsing direct alarm event."""
    alarm_details = alarm_handler._parse_alarm_event(direct_alarm_event)

    assert alarm_details["alarm_name"] == "high-memory-alarm"
    assert alarm_details["state"] == "ALARM"
    assert alarm_details["metric_name"] == "MemoryUtilization"
    assert alarm_details["current_value"] == 92.5
    assert alarm_details["threshold"] == 85.0


def test_determine_severity_critical(alarm_handler):
    """Test severity determination for critical alarms."""
    alarm_details = {
        "alarm_name": "status_check_failed_alarm",
        "metric_name": "StatusCheckFailed",
        "state": "ALARM"
    }

    severity = alarm_handler._determine_severity(alarm_details)
    assert severity == "critical"


def test_determine_severity_high(alarm_handler):
    """Test severity determination for high severity alarms."""
    alarm_details = {
        "alarm_name": "high_error_rate",
        "metric_name": "Errors",
        "state": "ALARM"
    }

    severity = alarm_handler._determine_severity(alarm_details)
    assert severity == "high"


def test_determine_severity_medium(alarm_handler):
    """Test severity determination for medium severity alarms."""
    alarm_details = {
        "alarm_name": "high_cpu_utilization",
        "metric_name": "CPUUtilization",
        "state": "ALARM"
    }

    severity = alarm_handler._determine_severity(alarm_details)
    assert severity == "medium"


def test_determine_severity_ok_state(alarm_handler):
    """Test severity determination for OK state."""
    alarm_details = {
        "alarm_name": "high_cpu_utilization",
        "metric_name": "CPUUtilization",
        "state": "OK"
    }

    severity = alarm_handler._determine_severity(alarm_details)
    assert severity == "info"


@pytest.mark.asyncio
async def test_configure_alarm_notifications(alarm_handler):
    """Test configuring alarm notifications."""
    alarm_arns = [
        "arn:aws:cloudwatch:us-east-1:123456789012:alarm:alarm1",
        "arn:aws:cloudwatch:us-east-1:123456789012:alarm:alarm2"
    ]
    notification_channels = [NotificationChannel.WEBSOCKET, NotificationChannel.EMAIL]
    user_id = "user-123"

    result = await alarm_handler.configure_alarm_notifications(
        alarm_arns=alarm_arns,
        notification_channels=notification_channels,
        user_id=user_id
    )

    assert result["status"] == "configured"
    assert result["alarm_count"] == 2
    assert len(result["configured_alarms"]) == 2
    assert len(result["notification_channels"]) == 2


@pytest.mark.asyncio
async def test_test_alarm_notification(
    alarm_handler,
    mock_notification_service
):
    """Test sending test alarm notification."""
    alarm_name = "test-alarm"
    user_id = "user-123"
    notification_channels = [NotificationChannel.WEBSOCKET]

    await alarm_handler.test_alarm_notification(
        alarm_name=alarm_name,
        user_id=user_id,
        notification_channels=notification_channels
    )

    # Verify test notification was sent
    mock_notification_service.notify_cloudwatch_alarm.assert_called_once()
    call_args = mock_notification_service.notify_cloudwatch_alarm.call_args

    assert call_args.kwargs["alarm_name"] == alarm_name
    assert call_args.kwargs["alarm_details"]["severity"] == "low"


def test_extract_region_from_arn(alarm_handler):
    """Test extracting region from ARN."""
    arn = "arn:aws:cloudwatch:us-west-2:123456789012:alarm:test-alarm"
    region = alarm_handler._extract_region_from_arn(arn)
    assert region == "us-west-2"


def test_extract_account_from_arn(alarm_handler):
    """Test extracting account ID from ARN."""
    arn = "arn:aws:cloudwatch:us-east-1:987654321098:alarm:test-alarm"
    account_id = alarm_handler._extract_account_from_arn(arn)
    assert account_id == "987654321098"


def test_extract_alarm_name_from_arn(alarm_handler):
    """Test extracting alarm name from ARN."""
    arn = "arn:aws:cloudwatch:us-east-1:123456789012:alarm:my-test-alarm"
    alarm_name = alarm_handler._extract_alarm_name_from_arn(arn)
    assert alarm_name == "my-test-alarm"
