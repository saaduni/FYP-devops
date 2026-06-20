"""Lambda provisioning module for AWS Integration Layer.

This module handles Lambda function provisioning with:
- IAM role configuration
- Trigger configuration
- Consistent resource tagging
"""

import base64
import logging
import zipfile
from dataclasses import dataclass
from io import BytesIO
from typing import Any, Dict, List, Optional

from backend.aws.integration_layer import (
    AWSIntegrationLayer,
    ProvisioningResult,
    ResourceTag,
    ResourceTagger,
)

logger = logging.getLogger(__name__)


@dataclass
class LambdaFunctionConfig:
    """Configuration for Lambda function provisioning."""
    function_name: str
    runtime: str  # python3.11, nodejs18.x, java17, etc.
    handler: str  # e.g., index.handler, lambda_function.lambda_handler
    role_arn: str  # IAM role ARN
    code_zip_path: Optional[str] = None  # Path to zip file
    code_content: Optional[bytes] = None  # Direct code content
    description: Optional[str] = None
    timeout: int = 30  # seconds
    memory_size: int = 128  # MB
    environment_variables: Optional[Dict[str, str]] = None
    vpc_config: Optional[Dict[str, Any]] = None
    layers: Optional[List[str]] = None  # Layer ARNs
    dead_letter_config: Optional[Dict[str, str]] = None
    tracing_config: Optional[str] = "PassThrough"  # Active or PassThrough


@dataclass
class LambdaTriggerConfig:
    """Configuration for Lambda trigger."""
    trigger_type: str  # s3, dynamodb, sqs, sns, api_gateway, cloudwatch_events
    source_arn: str
    enabled: bool = True
    batch_size: Optional[int] = None  # For stream-based triggers
    starting_position: Optional[str] = None  # LATEST or TRIM_HORIZON


class LambdaModule:
    """Lambda provisioning module with IAM roles and triggers."""
    
    def __init__(self, aws_layer: AWSIntegrationLayer):
        """
        Initialize Lambda module.
        
        Args:
            aws_layer: AWS Integration Layer instance
        """
        self.aws_layer = aws_layer
        self.lambda_client = aws_layer._get_client('lambda')
        self.iam_client = aws_layer._get_client('iam')
    
    def _create_deployment_package(self, code_content: str, handler_file: str = "index.py") -> bytes:
        """
        Create Lambda deployment package (zip file) from code content.
        
        Args:
            code_content: Lambda function code
            handler_file: Handler file name
            
        Returns:
            Zip file content as bytes
        """
        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            zip_file.writestr(handler_file, code_content)
        
        return zip_buffer.getvalue()
    
    async def create_lambda_role(
        self,
        role_name: str,
        assume_role_policy: Dict[str, Any],
        policy_arns: List[str],
        tags: List[ResourceTag]
    ) -> str:
        """
        Create IAM role for Lambda function.
        
        Args:
            role_name: Name for the IAM role
            assume_role_policy: Trust policy document
            policy_arns: List of managed policy ARNs to attach
            tags: Resource tags to apply
            
        Returns:
            Role ARN
        """
        try:
            logger.info(f"Creating IAM role for Lambda: {role_name}")
            
            # Create role
            async def create_role():
                return self.iam_client.create_role(
                    RoleName=role_name,
                    AssumeRolePolicyDocument=str(assume_role_policy),
                    Tags=ResourceTagger.tags_to_boto3_format(tags)
                )
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                create_role,
                f"Create IAM role {role_name}"
            )
            
            role_arn = response['Role']['Arn']
            logger.info(f"Created IAM role: {role_arn}")
            
            # Attach managed policies
            for policy_arn in policy_arns:
                await self._attach_role_policy(role_name, policy_arn)
            
            return role_arn
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to create Lambda role {role_name}: {error_msg}")
            raise
    
    async def _attach_role_policy(self, role_name: str, policy_arn: str) -> None:
        """
        Attach managed policy to IAM role.
        
        Args:
            role_name: IAM role name
            policy_arn: Policy ARN to attach
        """
        async def attach():
            return self.iam_client.attach_role_policy(
                RoleName=role_name,
                PolicyArn=policy_arn
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            attach,
            f"Attach policy {policy_arn} to role {role_name}"
        )
        logger.debug(f"Attached policy {policy_arn} to role {role_name}")
    
    async def provision_lambda(
        self,
        config: LambdaFunctionConfig,
        tags: List[ResourceTag]
    ) -> ProvisioningResult:
        """
        Deploy Lambda function with IAM roles and consistent tagging.
        
        Args:
            config: Lambda function configuration
            tags: Resource tags to apply
            
        Returns:
            ProvisioningResult with function details
        """
        try:
            logger.info(f"Provisioning Lambda function: {config.function_name}")
            
            # Prepare function code
            if config.code_zip_path:
                with open(config.code_zip_path, 'rb') as f:
                    code_bytes = f.read()
            elif config.code_content:
                code_bytes = config.code_content
            else:
                raise ValueError("Either code_zip_path or code_content must be provided")
            
            # Prepare function parameters
            function_params = {
                'FunctionName': config.function_name,
                'Runtime': config.runtime,
                'Role': config.role_arn,
                'Handler': config.handler,
                'Code': {'ZipFile': code_bytes},
                'Timeout': config.timeout,
                'MemorySize': config.memory_size,
                'Tags': ResourceTagger.tags_to_dict(tags)
            }
            
            # Add optional parameters
            if config.description:
                function_params['Description'] = config.description
            
            if config.environment_variables:
                function_params['Environment'] = {
                    'Variables': config.environment_variables
                }
            
            if config.vpc_config:
                function_params['VpcConfig'] = config.vpc_config
            
            if config.layers:
                function_params['Layers'] = config.layers
            
            if config.dead_letter_config:
                function_params['DeadLetterConfig'] = config.dead_letter_config
            
            if config.tracing_config:
                function_params['TracingConfig'] = {'Mode': config.tracing_config}
            
            # Create Lambda function
            async def create_function():
                return self.lambda_client.create_function(**function_params)
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                create_function,
                f"Create Lambda function {config.function_name}"
            )
            
            function_arn = response['FunctionArn']
            logger.info(f"Provisioned Lambda function: {function_arn}")
            
            return ProvisioningResult(
                success=True,
                resource_id=config.function_name,
                resource_type="LambdaFunction",
                resource_arn=function_arn,
                details={
                    "function_name": config.function_name,
                    "runtime": config.runtime,
                    "handler": config.handler,
                    "timeout": config.timeout,
                    "memory_size": config.memory_size,
                    "code_size": response.get('CodeSize'),
                    "state": response.get('State'),
                    "last_modified": response.get('LastModified'),
                }
            )
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to provision Lambda function {config.function_name}: {error_msg}")
            return ProvisioningResult(
                success=False,
                resource_id=None,
                resource_type="LambdaFunction",
                resource_arn=None,
                details={},
                error=error_msg
            )
    
    async def add_trigger(
        self,
        function_name: str,
        trigger_config: LambdaTriggerConfig
    ) -> bool:
        """
        Configure trigger for Lambda function.
        
        Args:
            function_name: Lambda function name
            trigger_config: Trigger configuration
            
        Returns:
            True if trigger was configured successfully
        """
        try:
            logger.info(f"Adding {trigger_config.trigger_type} trigger to {function_name}")
            
            # Add event source mapping for stream-based triggers
            if trigger_config.trigger_type in ['dynamodb', 'kinesis', 'sqs']:
                await self._add_event_source_mapping(function_name, trigger_config)
            
            # Add permission for service invocations
            elif trigger_config.trigger_type in ['s3', 'sns', 'api_gateway', 'cloudwatch_events']:
                await self._add_permission(function_name, trigger_config)
            
            else:
                raise ValueError(f"Unsupported trigger type: {trigger_config.trigger_type}")
            
            logger.info(f"Added trigger to {function_name}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to add trigger to {function_name}: {error_msg}")
            return False
    
    async def _add_event_source_mapping(
        self,
        function_name: str,
        trigger_config: LambdaTriggerConfig
    ) -> None:
        """
        Add event source mapping for stream-based triggers.
        
        Args:
            function_name: Lambda function name
            trigger_config: Trigger configuration
        """
        mapping_params = {
            'FunctionName': function_name,
            'EventSourceArn': trigger_config.source_arn,
            'Enabled': trigger_config.enabled,
        }
        
        if trigger_config.batch_size:
            mapping_params['BatchSize'] = trigger_config.batch_size
        
        if trigger_config.starting_position:
            mapping_params['StartingPosition'] = trigger_config.starting_position
        
        async def create_mapping():
            return self.lambda_client.create_event_source_mapping(**mapping_params)
        
        await self.aws_layer.retry_handler.execute_with_retry(
            create_mapping,
            f"Create event source mapping for {function_name}"
        )
    
    async def _add_permission(
        self,
        function_name: str,
        trigger_config: LambdaTriggerConfig
    ) -> None:
        """
        Add permission for service to invoke Lambda function.
        
        Args:
            function_name: Lambda function name
            trigger_config: Trigger configuration
        """
        # Map trigger types to AWS service principals
        service_principals = {
            's3': 's3.amazonaws.com',
            'sns': 'sns.amazonaws.com',
            'api_gateway': 'apigateway.amazonaws.com',
            'cloudwatch_events': 'events.amazonaws.com',
        }
        
        principal = service_principals.get(trigger_config.trigger_type)
        if not principal:
            raise ValueError(f"Unknown service principal for {trigger_config.trigger_type}")
        
        async def add_permission():
            return self.lambda_client.add_permission(
                FunctionName=function_name,
                StatementId=f"{trigger_config.trigger_type}-trigger-{function_name}",
                Action='lambda:InvokeFunction',
                Principal=principal,
                SourceArn=trigger_config.source_arn
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            add_permission,
            f"Add permission for {trigger_config.trigger_type} to invoke {function_name}"
        )
    
    async def delete_function(self, function_name: str) -> bool:
        """
        Delete Lambda function.
        
        Args:
            function_name: Function name to delete
            
        Returns:
            True if deletion was successful
        """
        try:
            logger.info(f"Deleting Lambda function: {function_name}")
            
            async def delete():
                return self.lambda_client.delete_function(
                    FunctionName=function_name
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete,
                f"Delete Lambda function {function_name}"
            )
            
            logger.info(f"Deleted Lambda function: {function_name}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to delete Lambda function {function_name}: {error_msg}")
            return False
    
    async def delete_role(self, role_name: str) -> bool:
        """
        Delete IAM role (detach policies first).
        
        Args:
            role_name: Role name to delete
            
        Returns:
            True if deletion was successful
        """
        try:
            logger.info(f"Deleting IAM role: {role_name}")
            
            # List and detach all attached policies
            async def list_policies():
                return self.iam_client.list_attached_role_policies(
                    RoleName=role_name
                )
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                list_policies,
                f"List policies for role {role_name}"
            )
            
            # Detach each policy
            for policy in response.get('AttachedPolicies', []):
                await self._detach_role_policy(role_name, policy['PolicyArn'])
            
            # Delete role
            async def delete():
                return self.iam_client.delete_role(
                    RoleName=role_name
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete,
                f"Delete IAM role {role_name}"
            )
            
            logger.info(f"Deleted IAM role: {role_name}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to delete IAM role {role_name}: {error_msg}")
            return False
    
    async def _detach_role_policy(self, role_name: str, policy_arn: str) -> None:
        """
        Detach managed policy from IAM role.
        
        Args:
            role_name: IAM role name
            policy_arn: Policy ARN to detach
        """
        async def detach():
            return self.iam_client.detach_role_policy(
                RoleName=role_name,
                PolicyArn=policy_arn
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            detach,
            f"Detach policy {policy_arn} from role {role_name}"
        )
        logger.debug(f"Detached policy {policy_arn} from role {role_name}")