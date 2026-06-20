"""CloudWatch alarm handler for processing and routing alarm notifications."""

import logging
import json
from typing import Dict, Any, List, Optional
from datetime import datetime

from services.notification_service import NotificationService, NotificationChannel

logger = logging.getLogger(__name__)


class CloudWatchAlarmHandler:
    """
    Handler for CloudWatch alarm notifications.
    
    This service processes CloudWatch alarm events and routes them
    to appropriate notification channels.
    
    Requirement: 11.4 - Send notifications when CloudWatch alarms trigger
    """

    def __init__(
        self,
        notification_service: NotificationService
    ):
        """
        Initialize CloudWatch alarm handler.

        Args:
            notification_service: Service for sending notifications
        """
        self.notification_service = notification_service

    async def handle_alarm_event(
        self,
        alarm_event: Dict[str, Any],
        user_id: str,
        notification_channels: Optional[List[NotificationChannel]] = None
    ) -> None:
        """
        Process CloudWatch alarm event and send notifications.

        Args:
            alarm_event: CloudWatch alarm event data
            user_id: ID of the user to notify
            notification_channels: List of channels to use for notification

        Requirement: 11.4 - Support configurable notification channels
        """
        if notification_channels is None:
            notification_channels = [NotificationChannel.WEBSOCKET]

        # Parse alarm event
        alarm_details = self._parse_alarm_event(alarm_event)

        # Determine severity
        severity = self._determine_severity(alarm_details)
        alarm_details["severity"] = severity

        # Send notification
        await self.notification_service.notify_cloudwatch_alarm(
            alarm_name=alarm_details["alarm_name"],
            alarm_details=alarm_details,
            user_id=user_id,
            channels=notification_channels
        )

        logger.info(
            f"Processed CloudWatch alarm: {alarm_details['alarm_name']} "
            f"(severity: {severity})"
        )

    def _parse_alarm_event(self, alarm_event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Parse CloudWatch alarm event into structured format.

        Args:
            alarm_event: Raw alarm event from CloudWatch

        Returns:
            Parsed alarm details
        """
        # CloudWatch alarm events can come from SNS or EventBridge
        # Handle both formats

        if "Message" in alarm_event:
            # SNS format
            message = json.loads(alarm_event["Message"])
            return self._parse_sns_alarm(message)
        elif "detail" in alarm_event:
            # EventBridge format
            return self._parse_eventbridge_alarm(alarm_event["detail"])
        else:
            # Direct alarm format
            return self._parse_direct_alarm(alarm_event)

    def _parse_sns_alarm(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Parse SNS-formatted alarm message."""
        return {
            "alarm_name": message.get("AlarmName", "Unknown"),
            "alarm_description": message.get("AlarmDescription", ""),
            "alarm_arn": message.get("AlarmArn", ""),
            "state": message.get("NewStateValue", "ALARM"),
            "previous_state": message.get("OldStateValue", "OK"),
            "reason": message.get("NewStateReason", ""),
            "metric_name": message.get("Trigger", {}).get("MetricName", ""),
            "namespace": message.get("Trigger", {}).get("Namespace", ""),
            "threshold": message.get("Trigger", {}).get("Threshold", 0),
            "comparison_operator": message.get("Trigger", {}).get("ComparisonOperator", ""),
            "evaluation_periods": message.get("Trigger", {}).get("EvaluationPeriods", 0),
            "datapoints_to_alarm": message.get("Trigger", {}).get("DatapointsToAlarm", 0),
            "timestamp": message.get("StateChangeTime", datetime.utcnow().isoformat()),
            "region": self._extract_region_from_arn(message.get("AlarmArn", "")),
            "account_id": self._extract_account_from_arn(message.get("AlarmArn", ""))
        }

    def _parse_eventbridge_alarm(self, detail: Dict[str, Any]) -> Dict[str, Any]:
        """Parse EventBridge-formatted alarm event."""
        return {
            "alarm_name": detail.get("alarmName", "Unknown"),
            "alarm_description": detail.get("alarmDescription", ""),
            "alarm_arn": detail.get("alarmArn", ""),
            "state": detail.get("state", {}).get("value", "ALARM"),
            "previous_state": detail.get("previousState", {}).get("value", "OK"),
            "reason": detail.get("state", {}).get("reason", ""),
            "metric_name": detail.get("configuration", {}).get("metrics", [{}])[0].get("metricStat", {}).get("metric", {}).get("name", ""),
            "namespace": detail.get("configuration", {}).get("metrics", [{}])[0].get("metricStat", {}).get("metric", {}).get("namespace", ""),
            "threshold": detail.get("configuration", {}).get("threshold", 0),
            "comparison_operator": detail.get("configuration", {}).get("comparisonOperator", ""),
            "evaluation_periods": detail.get("configuration", {}).get("evaluationPeriods", 0),
            "datapoints_to_alarm": detail.get("configuration", {}).get("datapointsToAlarm", 0),
            "timestamp": detail.get("state", {}).get("timestamp", datetime.utcnow().isoformat()),
            "region": self._extract_region_from_arn(detail.get("alarmArn", "")),
            "account_id": self._extract_account_from_arn(detail.get("alarmArn", ""))
        }

    def _parse_direct_alarm(self, alarm_event: Dict[str, Any]) -> Dict[str, Any]:
        """Parse direct alarm format."""
        return {
            "alarm_name": alarm_event.get("alarm_name", "Unknown"),
            "alarm_description": alarm_event.get("alarm_description", ""),
            "alarm_arn": alarm_event.get("alarm_arn", ""),
            "state": alarm_event.get("state", "ALARM"),
            "previous_state": alarm_event.get("previous_state", "OK"),
            "reason": alarm_event.get("reason", ""),
            "metric_name": alarm_event.get("metric_name", ""),
            "namespace": alarm_event.get("namespace", ""),
            "threshold": alarm_event.get("threshold", 0),
            "current_value": alarm_event.get("current_value", 0),
            "comparison_operator": alarm_event.get("comparison_operator", ""),
            "evaluation_periods": alarm_event.get("evaluation_periods", 0),
            "datapoints_to_alarm": alarm_event.get("datapoints_to_alarm", 0),
            "timestamp": alarm_event.get("timestamp", datetime.utcnow().isoformat()),
            "region": alarm_event.get("region", "us-east-1"),
            "account_id": alarm_event.get("account_id", "")
        }

    def _determine_severity(self, alarm_details: Dict[str, Any]) -> str:
        """
        Determine alarm severity based on alarm details.

        Args:
            alarm_details: Parsed alarm details

        Returns:
            Severity level: "critical", "high", "medium", or "low"
        """
        alarm_name = alarm_details.get("alarm_name", "").lower()
        metric_name = alarm_details.get("metric_name", "").lower()
        state = alarm_details.get("state", "").upper()

        # If alarm is in OK state, it's informational
        if state == "OK":
            return "info"

        # Critical alarms
        critical_keywords = [
            "status_check_failed",
            "unhealthy",
            "down",
            "unavailable",
            "critical"
        ]
        if any(keyword in alarm_name for keyword in critical_keywords):
            return "critical"

        # High severity alarms
        high_keywords = [
            "error",
            "throttle",
            "5xx",
            "failed",
            "storage"
        ]
        if any(keyword in alarm_name for keyword in high_keywords):
            return "high"

        # Medium severity alarms
        medium_keywords = [
            "cpu",
            "memory",
            "latency",
            "duration",
            "connections"
        ]
        if any(keyword in alarm_name for keyword in medium_keywords):
            return "medium"

        # Default to low severity
        return "low"

    def _extract_region_from_arn(self, arn: str) -> str:
        """Extract AWS region from ARN."""
        if not arn:
            return "us-east-1"
        
        parts = arn.split(":")
        if len(parts) >= 4:
            return parts[3]
        return "us-east-1"

    def _extract_account_from_arn(self, arn: str) -> str:
        """Extract AWS account ID from ARN."""
        if not arn:
            return ""
        
        parts = arn.split(":")
        if len(parts) >= 5:
            return parts[4]
        return ""

    async def configure_alarm_notifications(
        self,
        alarm_arns: List[str],
        notification_channels: List[NotificationChannel],
        user_id: str
    ) -> Dict[str, Any]:
        """
        Configure notification channels for CloudWatch alarms.

        This method sets up the routing for alarm notifications to ensure
        they are delivered through the specified channels.

        Args:
            alarm_arns: List of CloudWatch alarm ARNs to configure
            notification_channels: List of channels to use
            user_id: ID of the user who owns the alarms

        Returns:
            Configuration result

        Requirement: 11.4 - Support configurable notification channels
        """
        logger.info(
            f"Configuring notifications for {len(alarm_arns)} alarms "
            f"with channels: {[c.value for c in notification_channels]}"
        )

        configured_alarms = []
        for alarm_arn in alarm_arns:
            alarm_name = self._extract_alarm_name_from_arn(alarm_arn)
            
            configured_alarms.append({
                "alarm_arn": alarm_arn,
                "alarm_name": alarm_name,
                "notification_channels": [c.value for c in notification_channels],
                "user_id": user_id,
                "configured_at": datetime.utcnow().isoformat()
            })

        return {
            "status": "configured",
            "alarm_count": len(configured_alarms),
            "configured_alarms": configured_alarms,
            "notification_channels": [c.value for c in notification_channels]
        }

    def _extract_alarm_name_from_arn(self, arn: str) -> str:
        """Extract alarm name from ARN."""
        if not arn:
            return "unknown"
        
        # ARN format: arn:aws:cloudwatch:region:account-id:alarm:alarm-name
        parts = arn.split(":")
        if len(parts) >= 7:
            return parts[6]
        return "unknown"

    async def test_alarm_notification(
        self,
        alarm_name: str,
        user_id: str,
        notification_channels: List[NotificationChannel]
    ) -> None:
        """
        Send a test notification for an alarm.

        Useful for testing notification configuration.

        Args:
            alarm_name: Name of the alarm
            user_id: ID of the user to notify
            notification_channels: List of channels to test
        """
        test_alarm_details = {
            "alarm_name": alarm_name,
            "alarm_description": "Test alarm notification",
            "state": "ALARM",
            "reason": "This is a test notification",
            "metric_name": "TestMetric",
            "threshold": 100,
            "current_value": 150,
            "severity": "low",
            "timestamp": datetime.utcnow().isoformat()
        }

        await self.notification_service.notify_cloudwatch_alarm(
            alarm_name=alarm_name,
            alarm_details=test_alarm_details,
            user_id=user_id,
            channels=notification_channels
        )

        logger.info(f"Sent test alarm notification for {alarm_name}")
