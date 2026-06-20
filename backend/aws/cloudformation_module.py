"""CloudFormation stack operations module for AWS Integration Layer.

This module handles CloudFormation stack operations with:
- Stack creation and deletion
- Automatic rollback on failure
- Stack status monitoring
"""

import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from backend.aws.integration_layer import (
    AWSIntegrationLayer,
    ProvisioningResult,
    ResourceTag,
    ResourceTagger,
)

logger = logging.getLogger(__name__)


@dataclass
class CloudFormationStackConfig:
    """Configuration for CloudFormation stack."""
    stack_name: str
    template_body: Optional[str] = None
    template_url: Optional[str] = None
    parameters: Optional[List[Dict[str, str]]] = None
    capabilities: Optional[List[str]] = None  # e.g., CAPABILITY_IAM, CAPABILITY_NAMED_IAM
    timeout_minutes: int = 30
    on_failure: str = "ROLLBACK"  # ROLLBACK, DELETE, DO_NOTHING
    disable_rollback: bool = False


class CloudFormationModule:
    """CloudFormation stack operations with rollback handling."""
    
    # Stack states that indicate completion
    COMPLETE_STATES = {
        'CREATE_COMPLETE',
        'UPDATE_COMPLETE',
        'DELETE_COMPLETE',
    }
    
    # Stack states that indicate failure
    FAILED_STATES = {
        'CREATE_FAILED',
        'ROLLBACK_COMPLETE',
        'ROLLBACK_FAILED',
        'DELETE_FAILED',
        'UPDATE_ROLLBACK_COMPLETE',
        'UPDATE_ROLLBACK_FAILED',
    }
    
    # Stack states that indicate in-progress operations
    IN_PROGRESS_STATES = {
        'CREATE_IN_PROGRESS',
        'DELETE_IN_PROGRESS',
        'UPDATE_IN_PROGRESS',
        'ROLLBACK_IN_PROGRESS',
        'UPDATE_ROLLBACK_IN_PROGRESS',
        'UPDATE_COMPLETE_CLEANUP_IN_PROGRESS',
    }
    
    def __init__(self, aws_layer: AWSIntegrationLayer):
        """
        Initialize CloudFormation module.
        
        Args:
            aws_layer: AWS Integration Layer instance
        """
        self.aws_layer = aws_layer
        self.cfn_client = aws_layer._get_client('cloudformation')
    
    async def create_stack(
        self,
        config: CloudFormationStackConfig,
        tags: List[ResourceTag]
    ) -> ProvisioningResult:
        """
        Create CloudFormation stack with automatic rollback on failure.
        
        Args:
            config: Stack configuration
            tags: Resource tags to apply
            
        Returns:
            ProvisioningResult with stack details
        """
        try:
            logger.info(f"Creating CloudFormation stack: {config.stack_name}")
            
            # Validate template source
            if not config.template_body and not config.template_url:
                raise ValueError("Either template_body or template_url must be provided")
            
            # Prepare stack parameters
            stack_params = {
                'StackName': config.stack_name,
                'Tags': ResourceTagger.tags_to_boto3_format(tags),
                'TimeoutInMinutes': config.timeout_minutes,
                'OnFailure': config.on_failure,
                'DisableRollback': config.disable_rollback,
            }
            
            # Add template source
            if config.template_body:
                stack_params['TemplateBody'] = config.template_body
            else:
                stack_params['TemplateURL'] = config.template_url
            
            # Add optional parameters
            if config.parameters:
                stack_params['Parameters'] = config.parameters
            
            if config.capabilities:
                stack_params['Capabilities'] = config.capabilities
            
            # Create stack
            async def create():
                return self.cfn_client.create_stack(**stack_params)
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                create,
                f"Create CloudFormation stack {config.stack_name}"
            )
            
            stack_id = response['StackId']
            logger.info(f"Created CloudFormation stack: {stack_id}")
            
            # Wait for stack creation to complete
            final_status = await self._wait_for_stack(
                config.stack_name,
                expected_states=self.COMPLETE_STATES
            )
            
            if final_status in self.FAILED_STATES:
                error_msg = f"Stack creation failed with status: {final_status}"
                logger.error(error_msg)
                return ProvisioningResult(
                    success=False,
                    resource_id=config.stack_name,
                    resource_type="CloudFormationStack",
                    resource_arn=stack_id,
                    details={"status": final_status},
                    error=error_msg
                )
            
            # Get stack outputs
            stack_info = await self._describe_stack(config.stack_name)
            
            return ProvisioningResult(
                success=True,
                resource_id=config.stack_name,
                resource_type="CloudFormationStack",
                resource_arn=stack_id,
                details={
                    "stack_name": config.stack_name,
                    "status": final_status,
                    "outputs": stack_info.get('Outputs', []),
                    "resources": await self._list_stack_resources(config.stack_name),
                }
            )
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to create CloudFormation stack {config.stack_name}: {error_msg}")
            return ProvisioningResult(
                success=False,
                resource_id=None,
                resource_type="CloudFormationStack",
                resource_arn=None,
                details={},
                error=error_msg
            )
    
    async def delete_stack(self, stack_name: str) -> bool:
        """
        Delete CloudFormation stack.
        
        Args:
            stack_name: Stack name to delete
            
        Returns:
            True if deletion was successful
        """
        try:
            logger.info(f"Deleting CloudFormation stack: {stack_name}")
            
            # Delete stack
            async def delete():
                return self.cfn_client.delete_stack(
                    StackName=stack_name
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete,
                f"Delete CloudFormation stack {stack_name}"
            )
            
            # Wait for stack deletion to complete
            final_status = await self._wait_for_stack(
                stack_name,
                expected_states={'DELETE_COMPLETE'},
                check_exists=True
            )
            
            if final_status == 'DELETE_COMPLETE' or final_status == 'DOES_NOT_EXIST':
                logger.info(f"Deleted CloudFormation stack: {stack_name}")
                return True
            else:
                logger.error(f"Stack deletion failed with status: {final_status}")
                return False
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to delete CloudFormation stack {stack_name}: {error_msg}")
            return False
    
    async def _wait_for_stack(
        self,
        stack_name: str,
        expected_states: set,
        check_exists: bool = False,
        poll_interval: int = 10,
        max_wait_time: int = 3600
    ) -> str:
        """
        Wait for stack to reach expected state.
        
        Args:
            stack_name: Stack name
            expected_states: Set of expected final states
            check_exists: If True, return DOES_NOT_EXIST if stack doesn't exist
            poll_interval: Seconds between status checks
            max_wait_time: Maximum time to wait in seconds
            
        Returns:
            Final stack status
        """
        logger.info(f"Waiting for stack {stack_name} to reach state: {expected_states}")
        
        start_time = time.time()
        
        while True:
            # Check timeout
            if time.time() - start_time > max_wait_time:
                raise TimeoutError(f"Stack {stack_name} did not reach expected state within {max_wait_time} seconds")
            
            try:
                stack_info = await self._describe_stack(stack_name)
                status = stack_info['StackStatus']
                
                logger.debug(f"Stack {stack_name} status: {status}")
                
                # Check if reached expected state
                if status in expected_states:
                    logger.info(f"Stack {stack_name} reached expected state: {status}")
                    return status
                
                # Check if reached failed state
                if status in self.FAILED_STATES:
                    logger.error(f"Stack {stack_name} reached failed state: {status}")
                    return status
                
                # Continue waiting if in progress
                if status in self.IN_PROGRESS_STATES:
                    await self.aws_layer.retry_handler.execute_with_retry(
                        lambda: time.sleep(poll_interval),
                        "Wait for stack status update"
                    )
                    continue
                
                # Unknown state
                logger.warning(f"Stack {stack_name} in unknown state: {status}")
                await self.aws_layer.retry_handler.execute_with_retry(
                    lambda: time.sleep(poll_interval),
                    "Wait for stack status update"
                )
                
            except Exception as e:
                error_str = str(e)
                
                # Check if stack doesn't exist (for delete operations)
                if check_exists and 'does not exist' in error_str.lower():
                    logger.info(f"Stack {stack_name} does not exist")
                    return 'DOES_NOT_EXIST'
                
                # Re-raise other errors
                raise
    
    async def _describe_stack(self, stack_name: str) -> Dict[str, Any]:
        """
        Get stack information.
        
        Args:
            stack_name: Stack name
            
        Returns:
            Stack information dictionary
        """
        async def describe():
            response = self.cfn_client.describe_stacks(
                StackName=stack_name
            )
            return response['Stacks'][0]
        
        return await self.aws_layer.retry_handler.execute_with_retry(
            describe,
            f"Describe stack {stack_name}"
        )
    
    async def _list_stack_resources(self, stack_name: str) -> List[Dict[str, Any]]:
        """
        List all resources in stack.
        
        Args:
            stack_name: Stack name
            
        Returns:
            List of stack resources
        """
        try:
            async def list_resources():
                return self.cfn_client.list_stack_resources(
                    StackName=stack_name
                )
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                list_resources,
                f"List resources for stack {stack_name}"
            )
            
            resources = []
            for resource in response.get('StackResourceSummaries', []):
                resources.append({
                    'logical_id': resource['LogicalResourceId'],
                    'physical_id': resource.get('PhysicalResourceId'),
                    'type': resource['ResourceType'],
                    'status': resource['ResourceStatus'],
                })
            
            return resources
            
        except Exception as e:
            logger.warning(f"Could not list resources for stack {stack_name}: {str(e)}")
            return []
    
    async def get_stack_events(
        self,
        stack_name: str,
        limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Get stack events for troubleshooting.
        
        Args:
            stack_name: Stack name
            limit: Maximum number of events to return
            
        Returns:
            List of stack events
        """
        try:
            async def describe_events():
                return self.cfn_client.describe_stack_events(
                    StackName=stack_name
                )
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                describe_events,
                f"Get events for stack {stack_name}"
            )
            
            events = response.get('StackEvents', [])
            
            if limit:
                events = events[:limit]
            
            return [
                {
                    'timestamp': event['Timestamp'],
                    'resource_type': event['ResourceType'],
                    'logical_id': event['LogicalResourceId'],
                    'status': event['ResourceStatus'],
                    'reason': event.get('ResourceStatusReason', ''),
                }
                for event in events
            ]
            
        except Exception as e:
            logger.warning(f"Could not get events for stack {stack_name}: {str(e)}")
            return []
