"""Rollback service for handling deployment failures and resource cleanup."""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from aws.integration_layer import AWSIntegrationLayer, ProvisioningResult
from services.notification_service import NotificationService, NotificationChannel
from services.logging_service import LoggingService

logger = logging.getLogger(__name__)


class RollbackError(Exception):
    """Exception raised when rollback fails."""
    pass


class RollbackService:
    """Service for handling automatic rollback on deployment failures."""

    def __init__(
        self,
        aws_layer: Optional[AWSIntegrationLayer] = None,
        notification_service: Optional[NotificationService] = None,
        logging_service: Optional[LoggingService] = None
    ):
        """
        Initialize rollback service.

        Args:
            aws_layer: AWS integration layer for resource operations
            notification_service: Service for sending notifications
            logging_service: Service for logging operations

        All parameters are optional. When None, the service operates in
        degraded mode (can log and notify but cannot delete AWS resources).
        """
        self.aws_layer = aws_layer
        self.notification_service = notification_service or NotificationService()
        self.logging_service = logging_service or LoggingService()

    async def detect_and_trigger_rollback(
        self,
        deployment_id: str,
        user_id: str,
        error: Exception,
        provisioned_resources: List[ProvisioningResult],
        deployment_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Detect deployment failure and automatically trigger rollback.

        This method is called when a deployment fails at any stage.
        It initiates the rollback procedure and notifies the user.

        Args:
            deployment_id: ID of the failed deployment
            user_id: ID of the user who initiated the deployment
            error: The exception that caused the failure
            provisioned_resources: List of resources that were provisioned
            deployment_context: Additional context about the deployment

        Returns:
            Dictionary with rollback results

        Requirement: 7.1 - Automatic rollback on deployment failure
        """
        logger.info(f"Deployment failure detected for {deployment_id}, triggering rollback")

        # Log the deployment failure
        await self.logging_service.log_error(
            error,
            {
                "deployment_id": deployment_id,
                "user_id": user_id,
                "provisioned_resources": len(provisioned_resources),
                "context": deployment_context
            }
        )

        # Extract error details
        error_details = {
            "error_type": type(error).__name__,
            "error_message": str(error),
            "failed_step": deployment_context.get("current_step", "unknown"),
            "timestamp": datetime.utcnow().isoformat()
        }

        # Notify user about deployment failure
        await self.notification_service.notify_deployment_failure(
            deployment_id=deployment_id,
            user_id=user_id,
            error_details=error_details,
            channels=[NotificationChannel.WEBSOCKET]
        )

        # Execute rollback
        try:
            rollback_result = await self.execute_rollback(
                deployment_id=deployment_id,
                user_id=user_id,
                provisioned_resources=provisioned_resources
            )

            # Notify user about successful rollback
            await self.notification_service.notify_rollback_success(
                deployment_id=deployment_id,
                user_id=user_id,
                rollback_details=rollback_result,
                channels=[NotificationChannel.WEBSOCKET]
            )

            return {
                "status": "rolled_back",
                "deployment_id": deployment_id,
                "error_details": error_details,
                "rollback_result": rollback_result
            }

        except RollbackError as rollback_error:
            # Rollback itself failed - critical situation
            logger.error(f"Rollback failed for deployment {deployment_id}: {str(rollback_error)}")

            failure_details = {
                "error": str(rollback_error),
                "failed_resources": getattr(rollback_error, 'failed_resources', []),
                "timestamp": datetime.utcnow().isoformat()
            }

            # Alert user about rollback failure
            await self.notification_service.notify_rollback_failure(
                deployment_id=deployment_id,
                user_id=user_id,
                failure_details=failure_details,
                channels=[NotificationChannel.WEBSOCKET, NotificationChannel.EMAIL]
            )

            return {
                "status": "rollback_failed",
                "deployment_id": deployment_id,
                "error_details": error_details,
                "rollback_failure": failure_details
            }

    async def execute_rollback(
        self,
        deployment_id: str,
        user_id: str,
        provisioned_resources: List[ProvisioningResult]
    ) -> Dict[str, Any]:
        """
        Execute rollback procedure to clean up provisioned resources.

        Args:
            deployment_id: ID of the deployment to roll back
            user_id: ID of the user
            provisioned_resources: List of resources to delete

        Returns:
            Dictionary with rollback results

        Raises:
            RollbackError: If rollback fails

        Requirement: 7.2 - Delete CloudFormation stacks in reverse order
        Requirement: 7.3 - Clean up all provisioned resources
        """
        start_time = datetime.utcnow()
        logger.info(f"Starting rollback for deployment {deployment_id}")

        if not provisioned_resources:
            logger.info(f"No resources to roll back for deployment {deployment_id}")
            return {
                "resources_deleted": 0,
                "duration_seconds": 0,
                "status": "no_resources"
            }

        # Delete resources using AWS Integration Layer
        # Resources are deleted in reverse order (reverse_order=True by default)
        if not self.aws_layer:
            logger.warning(f"RollbackService has no AWS layer — cannot delete resources for deployment {deployment_id}. Logging only.")
            await self.logging_service.log_command(
                user_id=user_id,
                command=f"rollback_deployment:{deployment_id}:degraded_mode_no_aws_layer",
                timestamp=datetime.utcnow()
            )
            return {
                "resources_deleted": 0,
                "duration_seconds": (datetime.utcnow() - start_time).total_seconds(),
                "status": "degraded_no_aws_layer",
                "warning": "AWS layer not configured — resources must be cleaned up manually"
            }

        deletion_result = await self.aws_layer.resource_deletion_manager.delete_resources(
            resources=provisioned_resources,
            reverse_order=True
        )

        # Log rollback operations
        await self.logging_service.log_command(
            user_id=user_id,
            command=f"rollback_deployment:{deployment_id}",
            timestamp=datetime.utcnow()
        )

        # Calculate duration
        end_time = datetime.utcnow()
        duration = (end_time - start_time).total_seconds()

        # Check if rollback was successful
        if deletion_result['failed'] > 0:
            # Partial or complete rollback failure
            error = RollbackError(
                f"Rollback failed to delete {deletion_result['failed']} resource(s)"
            )
            error.failed_resources = deletion_result['errors']
            raise error

        logger.info(
            f"Rollback completed successfully for deployment {deployment_id}. "
            f"Deleted {deletion_result['successful']} resources in {duration:.1f}s"
        )

        return {
            "resources_deleted": deletion_result['successful'],
            "duration_seconds": duration,
            "status": "success",
            "deletion_log": deletion_result.get('log', [])
        }

    async def handle_rollback_failure(
        self,
        deployment_id: str,
        user_id: str,
        failed_resources: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Handle rollback failure by providing manual cleanup instructions.

        Args:
            deployment_id: ID of the deployment
            user_id: ID of the user
            failed_resources: List of resources that failed to delete

        Returns:
            Dictionary with cleanup instructions

        Requirement: 7.6 - Alert user when rollback fails and provide manual cleanup instructions
        """
        logger.error(
            f"Rollback failure for deployment {deployment_id}. "
            f"{len(failed_resources)} resources require manual cleanup"
        )

        failure_details = {
            "deployment_id": deployment_id,
            "failed_resources": failed_resources,
            "timestamp": datetime.utcnow().isoformat()
        }

        # Send critical alert to user
        await self.notification_service.notify_rollback_failure(
            deployment_id=deployment_id,
            user_id=user_id,
            failure_details=failure_details,
            channels=[NotificationChannel.WEBSOCKET, NotificationChannel.EMAIL]
        )

        # Log the rollback failure
        await self.logging_service.log_error(
            Exception(f"Rollback failed for deployment {deployment_id}"),
            {
                "deployment_id": deployment_id,
                "user_id": user_id,
                "failed_resources": failed_resources
            }
        )

        return {
            "status": "manual_intervention_required",
            "deployment_id": deployment_id,
            "failed_resources": failed_resources,
            "cleanup_instructions": self._generate_cleanup_instructions(failed_resources)
        }

    def _generate_cleanup_instructions(
        self,
        failed_resources: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Generate detailed manual cleanup instructions.

        Args:
            failed_resources: List of resources that failed to delete

        Returns:
            List of cleanup instructions
        """
        instructions = [
            "Manual cleanup required for the following AWS resources:",
            ""
        ]

        # Group resources by type
        resources_by_type: Dict[str, List[Dict[str, Any]]] = {}
        for resource in failed_resources:
            resource_type = resource.get("resource_type", "unknown")
            if resource_type not in resources_by_type:
                resources_by_type[resource_type] = []
            resources_by_type[resource_type].append(resource)

        # Generate instructions for each resource type
        for resource_type, resources in resources_by_type.items():
            instructions.append(f"\n{resource_type.upper()} Resources:")
            for resource in resources:
                resource_id = resource.get("resource_id", "unknown")
                error = resource.get("error", "unknown error")
                instructions.append(f"  - ID: {resource_id}")
                instructions.append(f"    Error: {error}")

        instructions.extend([
            "",
            "Cleanup Steps:",
            "1. Log into AWS Console (https://console.aws.amazon.com)",
            "2. Navigate to the appropriate service for each resource type",
            "3. Locate each resource by its ID",
            "4. Manually delete the resource",
            "5. Verify deletion is complete",
            "6. Check for any dependent resources that also need cleanup",
            "7. Monitor AWS billing to ensure no ongoing charges",
            "",
            "If you encounter issues during manual cleanup:",
            "- Check IAM permissions for resource deletion",
            "- Look for resource dependencies that must be deleted first",
            "- Contact AWS Support if resources cannot be deleted",
            "- Document any resources that cannot be cleaned up"
        ])

        return instructions
