"""Notification service for deployment events and alerts."""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class NotificationType(Enum):
    """Types of notifications."""
    DEPLOYMENT_FAILURE = "deployment_failure"
    DEPLOYMENT_SUCCESS = "deployment_success"
    ROLLBACK_SUCCESS = "rollback_success"
    ROLLBACK_FAILURE = "rollback_failure"
    CLOUDWATCH_ALARM = "cloudwatch_alarm"
    COST_THRESHOLD = "cost_threshold"
    SECURITY_VIOLATION = "security_violation"


class NotificationChannel(Enum):
    """Notification delivery channels."""
    WEBSOCKET = "websocket"
    EMAIL = "email"
    SLACK = "slack"
    SMS = "sms"


class NotificationService:
    """Service for sending notifications about deployment events."""

    def __init__(
        self,
        websocket_manager=None,
        email_service=None,
        slack_service=None
    ):
        """
        Initialize notification service.

        Args:
            websocket_manager: WebSocket manager for real-time notifications
            email_service: Email service for email notifications
            slack_service: Slack service for Slack notifications
        """
        self.websocket_manager = websocket_manager
        self.email_service = email_service
        self.slack_service = slack_service

    async def notify_deployment_failure(
        self,
        deployment_id: str,
        user_id: str,
        error_details: Dict[str, Any],
        channels: Optional[List[NotificationChannel]] = None
    ) -> None:
        """
        Notify user about deployment failure.

        Args:
            deployment_id: ID of the failed deployment
            user_id: ID of the user to notify
            error_details: Details about the failure
            channels: List of channels to use (defaults to WebSocket)
        """
        if channels is None:
            channels = [NotificationChannel.WEBSOCKET]

        notification = {
            "type": NotificationType.DEPLOYMENT_FAILURE.value,
            "deployment_id": deployment_id,
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat(),
            "title": "Deployment Failed",
            "message": self._format_failure_message(error_details),
            "error_details": error_details,
            "remediation_suggestions": self._generate_remediation_suggestions(error_details)
        }

        await self._send_notification(notification, channels)
        logger.info(f"Sent deployment failure notification for deployment {deployment_id}")

    async def send_deployment_success(
        self,
        user_id: str,
        deployment_id: str,
        cloudwatch_dashboard_url: Optional[str] = None,
        channels: Optional[List[NotificationChannel]] = None
    ) -> None:
        """
        Send deployment success notification.

        Args:
            user_id: ID of the user to notify
            deployment_id: ID of the successful deployment
            cloudwatch_dashboard_url: Optional URL to CloudWatch dashboard
            channels: List of channels to use
        """
        if channels is None:
            channels = [NotificationChannel.WEBSOCKET]

        message = f"Deployment {deployment_id} completed successfully."
        if cloudwatch_dashboard_url:
            message += f" Monitor your application at: {cloudwatch_dashboard_url}"

        notification = {
            "type": NotificationType.DEPLOYMENT_SUCCESS.value,
            "deployment_id": deployment_id,
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat(),
            "title": "Deployment Succeeded",
            "message": message,
            "cloudwatch_dashboard_url": cloudwatch_dashboard_url,
        }

        await self._send_notification(notification, channels)
        logger.info(f"Sent deployment success notification for deployment {deployment_id}")

    async def notify_rollback_success(
        self,
        deployment_id: str,
        user_id: str,
        rollback_details: Dict[str, Any],
        channels: Optional[List[NotificationChannel]] = None
    ) -> None:
        """
        Notify user about successful rollback.

        Args:
            deployment_id: ID of the deployment that was rolled back
            user_id: ID of the user to notify
            rollback_details: Details about the rollback operation
            channels: List of channels to use
        """
        if channels is None:
            channels = [NotificationChannel.WEBSOCKET]

        notification = {
            "type": NotificationType.ROLLBACK_SUCCESS.value,
            "deployment_id": deployment_id,
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat(),
            "title": "Rollback Successful",
            "message": self._format_rollback_success_message(rollback_details),
            "rollback_details": rollback_details
        }

        await self._send_notification(notification, channels)
        logger.info(f"Sent rollback success notification for deployment {deployment_id}")

    async def notify_rollback_failure(
        self,
        deployment_id: str,
        user_id: str,
        failure_details: Dict[str, Any],
        channels: Optional[List[NotificationChannel]] = None
    ) -> None:
        """
        Alert user when rollback fails.

        Args:
            deployment_id: ID of the deployment
            user_id: ID of the user to notify
            failure_details: Details about the rollback failure
            channels: List of channels to use
        """
        if channels is None:
            channels = [NotificationChannel.WEBSOCKET, NotificationChannel.EMAIL]

        notification = {
            "type": NotificationType.ROLLBACK_FAILURE.value,
            "deployment_id": deployment_id,
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat(),
            "title": "Rollback Failed - Manual Intervention Required",
            "message": self._format_rollback_failure_message(failure_details),
            "failure_details": failure_details,
            "manual_cleanup_instructions": self._generate_cleanup_instructions(failure_details),
            "severity": "critical"
        }

        await self._send_notification(notification, channels)
        logger.error(f"Sent rollback failure notification for deployment {deployment_id}")

    async def notify_cloudwatch_alarm(
        self,
        alarm_name: str,
        alarm_details: Dict[str, Any],
        user_id: str,
        channels: Optional[List[NotificationChannel]] = None
    ) -> None:
        """
        Send notification when CloudWatch alarm triggers.

        Args:
            alarm_name: Name of the triggered alarm
            alarm_details: Details about the alarm
            user_id: ID of the user to notify
            channels: List of channels to use
        """
        if channels is None:
            channels = [NotificationChannel.WEBSOCKET]

        notification = {
            "type": NotificationType.CLOUDWATCH_ALARM.value,
            "alarm_name": alarm_name,
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat(),
            "title": f"CloudWatch Alarm: {alarm_name}",
            "message": self._format_alarm_message(alarm_details),
            "alarm_details": alarm_details,
            "severity": alarm_details.get("severity", "warning")
        }

        await self._send_notification(notification, channels)
        logger.warning(f"Sent CloudWatch alarm notification for {alarm_name}")

    async def send_approval_request(
        self,
        user_id: str,
        deployment_id: str,
        estimated_cost: float,
        threshold: float,
        cost_breakdown: Dict[str, float],
        recommendations: List[Dict[str, Any]],
        channels: Optional[List[NotificationChannel]] = None
    ) -> None:
        """
        Send approval request to user for high-cost deployment.

        Args:
            user_id: ID of the user to notify
            deployment_id: ID of the deployment awaiting approval
            estimated_cost: Total estimated monthly cost
            threshold: User's cost threshold
            cost_breakdown: Cost breakdown by service
            recommendations: Cost optimization recommendations
            channels: List of channels to use
        """
        if channels is None:
            channels = [NotificationChannel.WEBSOCKET]

        notification = {
            "type": NotificationType.COST_THRESHOLD.value,
            "deployment_id": deployment_id,
            "user_id": user_id,
            "timestamp": datetime.utcnow().isoformat(),
            "title": "Deployment Approval Required",
            "message": self._format_approval_request_message(
                estimated_cost, threshold, cost_breakdown
            ),
            "estimated_cost": estimated_cost,
            "threshold": threshold,
            "cost_breakdown": cost_breakdown,
            "recommendations": recommendations,
            "requires_action": True,
            "actions": [
                {"id": "approve", "label": "Approve Deployment", "style": "primary"},
                {"id": "reject", "label": "Reject Deployment", "style": "danger"},
                {"id": "view_recommendations", "label": "View Cost Optimizations", "style": "secondary"}
            ]
        }

        await self._send_notification(notification, channels)
        logger.info(f"Sent approval request for deployment {deployment_id} (cost: ${estimated_cost:.2f})")

    def _format_approval_request_message(
        self,
        estimated_cost: float,
        threshold: float,
        cost_breakdown: Dict[str, float]
    ) -> str:
        """
        Format approval request message.

        Args:
            estimated_cost: Total estimated cost
            threshold: User's cost threshold
            cost_breakdown: Cost breakdown by service

        Returns:
            Formatted message string
        """
        message = f"The estimated monthly cost of ${estimated_cost:.2f} exceeds your threshold of ${threshold:.2f}.\n\n"
        message += "Cost Breakdown:\n"
        
        for service, cost in sorted(cost_breakdown.items(), key=lambda x: x[1], reverse=True):
            percentage = (cost / estimated_cost * 100) if estimated_cost > 0 else 0
            message += f"  • {service}: ${cost:.2f} ({percentage:.1f}%)\n"
        
        message += "\nPlease review and approve or reject this deployment."
        return message

    def _format_failure_message(self, error_details: Dict[str, Any]) -> str:
        """Format deployment failure message."""
        error_type = error_details.get("error_type", "Unknown error")
        error_message = error_details.get("error_message", "No details available")
        failed_step = error_details.get("failed_step", "Unknown step")

        return (
            f"Deployment failed during {failed_step}. "
            f"Error: {error_type} - {error_message}"
        )

    def _format_rollback_success_message(self, rollback_details: Dict[str, Any]) -> str:
        """Format rollback success message."""
        resources_deleted = rollback_details.get("resources_deleted", 0)
        duration = rollback_details.get("duration_seconds", 0)

        return (
            f"Rollback completed successfully. "
            f"Cleaned up {resources_deleted} resources in {duration:.1f} seconds."
        )

    def _format_rollback_failure_message(self, failure_details: Dict[str, Any]) -> str:
        """Format rollback failure message."""
        failed_resources = failure_details.get("failed_resources", [])
        error_count = len(failed_resources)

        return (
            f"Rollback failed to clean up {error_count} resource(s). "
            f"Manual intervention is required to complete cleanup."
        )

    def _format_alarm_message(self, alarm_details: Dict[str, Any]) -> str:
        """Format CloudWatch alarm message."""
        metric_name = alarm_details.get("metric_name", "Unknown metric")
        current_value = alarm_details.get("current_value", "N/A")
        threshold = alarm_details.get("threshold", "N/A")

        return (
            f"Alarm triggered: {metric_name} is {current_value} "
            f"(threshold: {threshold})"
        )

    def _generate_remediation_suggestions(self, error_details: Dict[str, Any]) -> List[str]:
        """
        Generate remediation suggestions based on error details.

        Args:
            error_details: Details about the failure

        Returns:
            List of suggested remediation steps
        """
        suggestions = []
        error_type = error_details.get("error_type", "")
        error_message = error_details.get("error_message", "")

        # Security-related errors
        if "security" in error_type.lower() or "iam" in error_type.lower():
            suggestions.append("Review IAM policies and ensure proper permissions are configured")
            suggestions.append("Check security group rules for minimal required access")

        # Resource limit errors
        if "limit" in error_message.lower() or "quota" in error_message.lower():
            suggestions.append("Check AWS service quotas and request limit increases if needed")
            suggestions.append("Consider using smaller instance types or fewer resources")

        # Network/connectivity errors
        if "network" in error_type.lower() or "timeout" in error_message.lower():
            suggestions.append("Verify VPC and subnet configurations")
            suggestions.append("Check security group and network ACL rules")

        # Cost-related errors
        if "cost" in error_type.lower() or "budget" in error_message.lower():
            suggestions.append("Review cost estimates and adjust resource configurations")
            suggestions.append("Consider cost optimization recommendations")

        # Generic suggestions if no specific match
        if not suggestions:
            suggestions.append("Review deployment logs for detailed error information")
            suggestions.append("Verify AWS credentials and permissions")
            suggestions.append("Check resource configurations in deployment specification")

        return suggestions

    def _generate_cleanup_instructions(self, failure_details: Dict[str, Any]) -> List[str]:
        """
        Generate manual cleanup instructions for failed rollback.

        Args:
            failure_details: Details about the rollback failure

        Returns:
            List of manual cleanup steps
        """
        instructions = []
        failed_resources = failure_details.get("failed_resources", [])

        instructions.append("Manual cleanup required for the following resources:")

        for resource in failed_resources:
            resource_type = resource.get("type", "unknown")
            resource_id = resource.get("id", "unknown")
            error = resource.get("error", "unknown error")

            instructions.append(
                f"- {resource_type} ({resource_id}): {error}"
            )

        instructions.append("\nCleanup steps:")
        instructions.append("1. Log into AWS Console")
        instructions.append("2. Navigate to the appropriate service for each resource")
        instructions.append("3. Manually delete the resources listed above")
        instructions.append("4. Verify all resources are deleted to avoid ongoing charges")
        instructions.append("5. Update deployment status in the dashboard")

        return instructions

    async def _send_notification(
        self,
        notification: Dict[str, Any],
        channels: List[NotificationChannel]
    ) -> None:
        """
        Send notification through specified channels.

        Args:
            notification: Notification data
            channels: List of channels to use
        """
        for channel in channels:
            try:
                if channel == NotificationChannel.WEBSOCKET and self.websocket_manager:
                    await self._send_websocket_notification(notification)
                elif channel == NotificationChannel.EMAIL and self.email_service:
                    await self._send_email_notification(notification)
                elif channel == NotificationChannel.SLACK and self.slack_service:
                    await self._send_slack_notification(notification)
                else:
                    logger.warning(f"Channel {channel.value} not configured or not supported")
            except Exception as e:
                logger.error(f"Failed to send notification via {channel.value}: {str(e)}")

    async def _send_websocket_notification(self, notification: Dict[str, Any]) -> None:
        """Send notification via WebSocket."""
        if self.websocket_manager:
            deployment_id = notification.get("deployment_id")
            if deployment_id:
                await self.websocket_manager.broadcast_status(
                    deployment_id,
                    notification.get("message", ""),
                    0  # Progress is 0 for failure notifications
                )

    async def _send_email_notification(self, notification: Dict[str, Any]) -> None:
        """Send notification via email."""
        if self.email_service:
            # Email service implementation would go here
            pass

    async def _send_slack_notification(self, notification: Dict[str, Any]) -> None:
        """Send notification via Slack."""
        if self.slack_service:
            # Slack service implementation would go here
            pass
