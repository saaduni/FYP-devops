"""AWS Integration Layer for resource provisioning and management.

This module provides the core AWS integration functionality including:
- Boto3 client management with credential handling
- Exponential backoff retry logic for transient failures
- Consistent resource tagging across all AWS resources
- Error handling and status reporting
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, TypeVar
from datetime import datetime

import boto3
from botocore.exceptions import ClientError, BotoCoreError

# Configure logging
logger = logging.getLogger(__name__)

T = TypeVar('T')


@dataclass
class AWSCredentials:
    """AWS credentials for authentication."""
    access_key_id: str
    secret_access_key: str
    session_token: Optional[str] = None
    region: str = "us-east-1"


@dataclass
class ResourceTag:
    """AWS resource tag."""
    key: str
    value: str


@dataclass
class ProvisioningResult:
    """Result of a resource provisioning operation."""
    success: bool
    resource_id: Optional[str]
    resource_type: str
    resource_arn: Optional[str]
    details: Dict[str, Any]
    error: Optional[str] = None


class RetryHandler:
    """Exponential backoff retry logic for AWS API calls."""
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0
    ):
        """
        Initialize retry handler.
        
        Args:
            max_retries: Maximum number of retry attempts
            base_delay: Initial delay in seconds
            max_delay: Maximum delay between retries in seconds
            exponential_base: Base for exponential backoff calculation
        """
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
    
    def _calculate_delay(self, attempt: int) -> float:
        """
        Calculate delay for the given attempt using exponential backoff.
        
        Args:
            attempt: Current attempt number (0-indexed)
            
        Returns:
            Delay in seconds
        """
        delay = self.base_delay * (self.exponential_base ** attempt)
        return min(delay, self.max_delay)
    
    def _is_retryable_error(self, error: Exception) -> bool:
        """
        Determine if an error is retryable.
        
        Args:
            error: Exception to check
            
        Returns:
            True if error is transient and retryable
        """
        if isinstance(error, ClientError):
            error_code = error.response.get('Error', {}).get('Code', '')
            # Retryable AWS error codes
            retryable_codes = [
                'Throttling',
                'ThrottlingException',
                'RequestLimitExceeded',
                'TooManyRequestsException',
                'ProvisionedThroughputExceededException',
                'RequestTimeout',
                'ServiceUnavailable',
                'InternalError',
                'InternalFailure',
            ]
            return error_code in retryable_codes
        
        # Network-related errors are retryable
        if isinstance(error, (BotoCoreError, ConnectionError, TimeoutError)):
            return True
        
        return False
    
    async def execute_with_retry(
        self,
        operation: Callable[[], T],
        operation_name: str = "AWS operation"
    ) -> T:
        """
        Execute operation with exponential backoff retry logic.
        
        Args:
            operation: Callable to execute
            operation_name: Name of operation for logging
            
        Returns:
            Result of the operation
            
        Raises:
            Exception: If all retries are exhausted
        """
        last_exception = None
        
        for attempt in range(self.max_retries + 1):
            try:
                logger.debug(f"Executing {operation_name}, attempt {attempt + 1}/{self.max_retries + 1}")
                
                # Execute the operation
                if asyncio.iscoroutinefunction(operation):
                    result = await operation()
                else:
                    result = operation()
                
                if attempt > 0:
                    logger.info(f"{operation_name} succeeded after {attempt + 1} attempts")
                
                return result
                
            except Exception as e:
                last_exception = e
                
                # Check if we should retry
                if attempt < self.max_retries and self._is_retryable_error(e):
                    delay = self._calculate_delay(attempt)
                    logger.warning(
                        f"{operation_name} failed (attempt {attempt + 1}/{self.max_retries + 1}): {str(e)}. "
                        f"Retrying in {delay:.2f} seconds..."
                    )
                    await asyncio.sleep(delay)
                else:
                    # Not retryable or out of retries
                    logger.error(f"{operation_name} failed after {attempt + 1} attempts: {str(e)}")
                    raise
        
        # Should not reach here, but just in case
        raise last_exception


class ResourceTagger:
    """Utility for consistent resource tagging across all AWS resources."""
    
    # Standard tags applied to all resources
    STANDARD_TAGS = {
        "ManagedBy": "DevOpsAIAgent",
        "Platform": "DevOpsAI",
    }
    
    @classmethod
    def create_tags(
        cls,
        deployment_id: str,
        tenant_id: str,
        app_name: str,
        environment: str,
        additional_tags: Optional[Dict[str, str]] = None
    ) -> List[ResourceTag]:
        """
        Create consistent resource tags for AWS resources.
        
        Args:
            deployment_id: Unique deployment identifier
            tenant_id: Tenant identifier for multi-tenant isolation
            app_name: Application name
            environment: Environment name (dev, staging, prod)
            additional_tags: Optional additional tags
            
        Returns:
            List of ResourceTag objects
        """
        tags = {
            **cls.STANDARD_TAGS,
            "DeploymentId": deployment_id,
            "TenantId": tenant_id,
            "Application": app_name,
            "Environment": environment,
            "CreatedAt": datetime.utcnow().isoformat(),
        }
        
        if additional_tags:
            tags.update(additional_tags)
        
        return [ResourceTag(key=k, value=v) for k, v in tags.items()]
    
    @classmethod
    def tags_to_boto3_format(cls, tags: List[ResourceTag]) -> List[Dict[str, str]]:
        """
        Convert ResourceTag list to boto3 format.
        
        Args:
            tags: List of ResourceTag objects
            
        Returns:
            List of dicts in boto3 format: [{"Key": "...", "Value": "..."}]
        """
        return [{"Key": tag.key, "Value": tag.value} for tag in tags]
    
    @classmethod
    def tags_to_dict(cls, tags: List[ResourceTag]) -> Dict[str, str]:
        """
        Convert ResourceTag list to dictionary.
        
        Args:
            tags: List of ResourceTag objects
            
        Returns:
            Dictionary mapping tag keys to values
        """
        return {tag.key: tag.value for tag in tags}


class AWSIntegrationLayer:
    """
    Boto3-based AWS service operations with retry logic and error handling.
    
    This class provides the foundation for all AWS resource provisioning,
    including credential management, retry logic, and consistent tagging.
    """
    
    def __init__(
        self,
        credentials: Optional[AWSCredentials] = None,
        boto3_session: Optional[Any] = None,
        retry_handler: Optional[RetryHandler] = None
    ):
        """
        Initialize AWS Integration Layer.
        
        Args:
            credentials: AWS credentials for authentication
            retry_handler: Optional custom retry handler (uses default if not provided)
        """
        self.credentials = credentials
        self.boto3_session = boto3_session
        self.retry_handler = retry_handler or RetryHandler()
        self._clients: Dict[str, Any] = {}
        
        region = credentials.region if credentials else getattr(boto3_session, 'region_name', None)
        logger.info(f"Initialized AWS Integration Layer for region {region or 'default'}")
    
    def _get_client(self, service_name: str) -> Any:
        """
        Get or create boto3 client for the specified service.
        
        Args:
            service_name: AWS service name (ec2, rds, s3, lambda, etc.)
            
        Returns:
            Configured boto3 client
        """
        if service_name not in self._clients:
            if self.boto3_session is not None:
                self._clients[service_name] = self.boto3_session.client(service_name)
            else:
                client_config = {
                    'aws_access_key_id': self.credentials.access_key_id,
                    'aws_secret_access_key': self.credentials.secret_access_key,
                    'region_name': self.credentials.region,
                }
                
                if self.credentials.session_token:
                    client_config['aws_session_token'] = self.credentials.session_token
                
                self._clients[service_name] = boto3.client(service_name, **client_config)
            logger.debug(f"Created boto3 client for service: {service_name}")
        
        return self._clients[service_name]
    
    def _sanitize_error_message(self, error: Exception) -> str:
        """
        Sanitize error message to remove sensitive information.
        
        Args:
            error: Exception to sanitize
            
        Returns:
            Sanitized error message
        """
        error_str = str(error)
        
        # Remove potential credentials from error messages
        sensitive_patterns = []
        if self.credentials:
            sensitive_patterns = [
                self.credentials.access_key_id,
                self.credentials.secret_access_key,
            ]
        
        if self.credentials and self.credentials.session_token:
            sensitive_patterns.append(self.credentials.session_token)
        
        for pattern in sensitive_patterns:
            if pattern and pattern in error_str:
                error_str = error_str.replace(pattern, "***REDACTED***")
        
        return error_str
    
    async def test_connection(self) -> bool:
        """
        Test AWS connection and credentials.
        
        Returns:
            True if connection is successful
            
        Raises:
            Exception: If connection fails
        """
        try:
            sts_client = self._get_client('sts')
            
            async def get_caller_identity():
                return sts_client.get_caller_identity()
            
            response = await self.retry_handler.execute_with_retry(
                get_caller_identity,
                "Test AWS connection"
            )
            
            logger.info(f"AWS connection successful. Account: {response.get('Account')}")
            return True
            
        except Exception as e:
            sanitized_error = self._sanitize_error_message(e)
            logger.error(f"AWS connection test failed: {sanitized_error}")
            raise
    
    def close(self):
        """Close all boto3 clients."""
        for service_name, client in self._clients.items():
            try:
                if hasattr(client, 'close'):
                    client.close()
                logger.debug(f"Closed boto3 client for service: {service_name}")
            except Exception as e:
                logger.warning(f"Error closing client for {service_name}: {str(e)}")
        
        self._clients.clear()
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.close()


class ResourceDeletionManager:
    """
    Manages resource deletion for rollback operations.
    
    Deletes resources in reverse creation order and logs all operations.
    """
    
    def __init__(self, aws_layer: AWSIntegrationLayer):
        """
        Initialize resource deletion manager.
        
        Args:
            aws_layer: AWS Integration Layer instance
        """
        self.aws_layer = aws_layer
        self.deletion_log: List[Dict[str, Any]] = []
    
    async def delete_resources(
        self,
        resources: List[ProvisioningResult],
        reverse_order: bool = True
    ) -> Dict[str, Any]:
        """
        Delete provisioned resources in reverse creation order.
        
        Args:
            resources: List of provisioned resources to delete
            reverse_order: If True, delete in reverse order (default)
            
        Returns:
            Dictionary with deletion results and log
        """
        logger.info(f"Starting resource deletion for {len(resources)} resources")
        
        # Sort resources in reverse order if requested
        resources_to_delete = list(reversed(resources)) if reverse_order else resources
        
        deletion_results = {
            'total': len(resources_to_delete),
            'successful': 0,
            'failed': 0,
            'errors': [],
        }
        
        for resource in resources_to_delete:
            try:
                success = await self._delete_resource(resource)
                
                if success:
                    deletion_results['successful'] += 1
                    self._log_deletion(resource, success=True)
                else:
                    deletion_results['failed'] += 1
                    self._log_deletion(resource, success=False, error="Deletion returned False")
                    deletion_results['errors'].append({
                        'resource_id': resource.resource_id,
                        'resource_type': resource.resource_type,
                        'error': 'Deletion failed'
                    })
                    
            except Exception as e:
                error_msg = self.aws_layer._sanitize_error_message(e)
                deletion_results['failed'] += 1
                self._log_deletion(resource, success=False, error=error_msg)
                deletion_results['errors'].append({
                    'resource_id': resource.resource_id,
                    'resource_type': resource.resource_type,
                    'error': error_msg
                })
                logger.error(f"Failed to delete resource {resource.resource_id}: {error_msg}")
        
        logger.info(
            f"Resource deletion complete. "
            f"Successful: {deletion_results['successful']}, "
            f"Failed: {deletion_results['failed']}"
        )
        
        deletion_results['log'] = self.deletion_log
        return deletion_results
    
    async def _delete_resource(self, resource: ProvisioningResult) -> bool:
        """
        Delete a single resource based on its type.
        
        Args:
            resource: Resource to delete
            
        Returns:
            True if deletion was successful
        """
        logger.info(f"Deleting {resource.resource_type}: {resource.resource_id}")
        
        # Import modules here to avoid circular dependencies
        from backend.aws.ec2_module import EC2Module
        from backend.aws.rds_module import RDSModule
        from backend.aws.lambda_module import LambdaModule
        from backend.aws.s3_module import S3Module
        from backend.aws.cloudformation_module import CloudFormationModule
        
        try:
            if resource.resource_type == "EC2Instance":
                ec2_module = EC2Module(self.aws_layer)
                return await ec2_module.terminate_instance(resource.resource_id)
            
            elif resource.resource_type == "SecurityGroup":
                ec2_module = EC2Module(self.aws_layer)
                return await ec2_module.delete_security_group(resource.resource_id)
            
            elif resource.resource_type == "RDSInstance":
                rds_module = RDSModule(self.aws_layer)
                return await rds_module.delete_instance(resource.resource_id)
            
            elif resource.resource_type == "LambdaFunction":
                lambda_module = LambdaModule(self.aws_layer)
                return await lambda_module.delete_function(resource.resource_id)
            
            elif resource.resource_type == "IAMRole":
                lambda_module = LambdaModule(self.aws_layer)
                return await lambda_module.delete_role(resource.resource_id)
            
            elif resource.resource_type == "S3Bucket":
                s3_module = S3Module(self.aws_layer)
                return await s3_module.delete_bucket(resource.resource_id, force=True)
            
            elif resource.resource_type == "CloudFormationStack":
                cfn_module = CloudFormationModule(self.aws_layer)
                return await cfn_module.delete_stack(resource.resource_id)
            
            else:
                logger.warning(f"Unknown resource type for deletion: {resource.resource_type}")
                return False
                
        except Exception as e:
            logger.error(f"Error deleting {resource.resource_type} {resource.resource_id}: {str(e)}")
            raise
    
    def _log_deletion(
        self,
        resource: ProvisioningResult,
        success: bool,
        error: Optional[str] = None
    ) -> None:
        """
        Log resource deletion operation.
        
        Args:
            resource: Resource that was deleted
            success: Whether deletion was successful
            error: Error message if deletion failed
        """
        log_entry = {
            'timestamp': datetime.utcnow().isoformat(),
            'resource_id': resource.resource_id,
            'resource_type': resource.resource_type,
            'resource_arn': resource.resource_arn,
            'success': success,
            'error': error,
        }
        
        self.deletion_log.append(log_entry)
        logger.info(f"Logged deletion: {resource.resource_type} {resource.resource_id} - Success: {success}")
    
    def get_deletion_log(self) -> List[Dict[str, Any]]:
        """
        Get the deletion log.
        
        Returns:
            List of deletion log entries
        """
        return self.deletion_log
    
    def clear_deletion_log(self) -> None:
        """Clear the deletion log."""
        self.deletion_log.clear()



class StatusReporter:
    """
    Reports provisioning status to the Orchestration Engine.
    
    Provides detailed error logging and status updates.
    """
    
    def __init__(self):
        """Initialize status reporter."""
        self.status_history: List[Dict[str, Any]] = []
    
    def report_provisioning_start(
        self,
        resource_type: str,
        resource_config: Dict[str, Any]
    ) -> None:
        """
        Report start of provisioning operation.
        
        Args:
            resource_type: Type of resource being provisioned
            resource_config: Resource configuration
        """
        status = {
            'timestamp': datetime.utcnow().isoformat(),
            'event': 'provisioning_start',
            'resource_type': resource_type,
            'config': resource_config,
        }
        
        self.status_history.append(status)
        logger.info(f"Provisioning started: {resource_type}")
    
    def report_provisioning_success(
        self,
        result: ProvisioningResult
    ) -> None:
        """
        Report successful provisioning.
        
        Args:
            result: Provisioning result
        """
        status = {
            'timestamp': datetime.utcnow().isoformat(),
            'event': 'provisioning_success',
            'resource_type': result.resource_type,
            'resource_id': result.resource_id,
            'resource_arn': result.resource_arn,
            'details': result.details,
        }
        
        self.status_history.append(status)
        logger.info(f"Provisioning succeeded: {result.resource_type} {result.resource_id}")
    
    def report_provisioning_failure(
        self,
        resource_type: str,
        error: Exception,
        context: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Report provisioning failure with detailed error information.
        
        Args:
            resource_type: Type of resource that failed
            error: Exception that occurred
            context: Additional context about the failure
        """
        import traceback
        
        status = {
            'timestamp': datetime.utcnow().isoformat(),
            'event': 'provisioning_failure',
            'resource_type': resource_type,
            'error_type': type(error).__name__,
            'error_message': str(error),
            'stack_trace': traceback.format_exc(),
            'context': context or {},
        }
        
        self.status_history.append(status)
        logger.error(
            f"Provisioning failed: {resource_type} - {type(error).__name__}: {str(error)}",
            exc_info=True
        )
    
    def report_deletion_start(
        self,
        resource_type: str,
        resource_id: str
    ) -> None:
        """
        Report start of deletion operation.
        
        Args:
            resource_type: Type of resource being deleted
            resource_id: Resource identifier
        """
        status = {
            'timestamp': datetime.utcnow().isoformat(),
            'event': 'deletion_start',
            'resource_type': resource_type,
            'resource_id': resource_id,
        }
        
        self.status_history.append(status)
        logger.info(f"Deletion started: {resource_type} {resource_id}")
    
    def report_deletion_success(
        self,
        resource_type: str,
        resource_id: str
    ) -> None:
        """
        Report successful deletion.
        
        Args:
            resource_type: Type of resource deleted
            resource_id: Resource identifier
        """
        status = {
            'timestamp': datetime.utcnow().isoformat(),
            'event': 'deletion_success',
            'resource_type': resource_type,
            'resource_id': resource_id,
        }
        
        self.status_history.append(status)
        logger.info(f"Deletion succeeded: {resource_type} {resource_id}")
    
    def report_deletion_failure(
        self,
        resource_type: str,
        resource_id: str,
        error: Exception
    ) -> None:
        """
        Report deletion failure.
        
        Args:
            resource_type: Type of resource that failed to delete
            resource_id: Resource identifier
            error: Exception that occurred
        """
        import traceback
        
        status = {
            'timestamp': datetime.utcnow().isoformat(),
            'event': 'deletion_failure',
            'resource_type': resource_type,
            'resource_id': resource_id,
            'error_type': type(error).__name__,
            'error_message': str(error),
            'stack_trace': traceback.format_exc(),
        }
        
        self.status_history.append(status)
        logger.error(
            f"Deletion failed: {resource_type} {resource_id} - {type(error).__name__}: {str(error)}",
            exc_info=True
        )
    
    def get_status_history(self) -> List[Dict[str, Any]]:
        """
        Get complete status history.
        
        Returns:
            List of status events
        """
        return self.status_history
    
    def get_latest_status(self) -> Optional[Dict[str, Any]]:
        """
        Get the most recent status event.
        
        Returns:
            Latest status event or None if no events
        """
        return self.status_history[-1] if self.status_history else None
    
    def clear_history(self) -> None:
        """Clear status history."""
        self.status_history.clear()
    
    def get_summary(self) -> Dict[str, Any]:
        """
        Get summary of all operations.
        
        Returns:
            Summary dictionary with counts and statistics
        """
        summary = {
            'total_events': len(self.status_history),
            'provisioning_started': 0,
            'provisioning_succeeded': 0,
            'provisioning_failed': 0,
            'deletion_started': 0,
            'deletion_succeeded': 0,
            'deletion_failed': 0,
            'errors': [],
        }
        
        for event in self.status_history:
            event_type = event['event']
            
            if event_type == 'provisioning_start':
                summary['provisioning_started'] += 1
            elif event_type == 'provisioning_success':
                summary['provisioning_succeeded'] += 1
            elif event_type == 'provisioning_failure':
                summary['provisioning_failed'] += 1
                summary['errors'].append({
                    'resource_type': event['resource_type'],
                    'error': event['error_message'],
                    'timestamp': event['timestamp'],
                })
            elif event_type == 'deletion_start':
                summary['deletion_started'] += 1
            elif event_type == 'deletion_success':
                summary['deletion_succeeded'] += 1
            elif event_type == 'deletion_failure':
                summary['deletion_failed'] += 1
                summary['errors'].append({
                    'resource_type': event['resource_type'],
                    'resource_id': event['resource_id'],
                    'error': event['error_message'],
                    'timestamp': event['timestamp'],
                })
        
        return summary


class AWSError(Exception):
    """Base exception for AWS integration errors."""
    pass


class ProvisioningError(AWSError):
    """Exception raised when resource provisioning fails."""
    
    def __init__(
        self,
        message: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        original_error: Optional[Exception] = None
    ):
        """
        Initialize provisioning error.
        
        Args:
            message: Error message
            resource_type: Type of resource that failed
            resource_id: Resource identifier (if available)
            original_error: Original exception that caused the error
        """
        super().__init__(message)
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.original_error = original_error


class DeletionError(AWSError):
    """Exception raised when resource deletion fails."""
    
    def __init__(
        self,
        message: str,
        resource_type: str,
        resource_id: str,
        original_error: Optional[Exception] = None
    ):
        """
        Initialize deletion error.
        
        Args:
            message: Error message
            resource_type: Type of resource that failed to delete
            resource_id: Resource identifier
            original_error: Original exception that caused the error
        """
        super().__init__(message)
        self.resource_type = resource_type
        self.resource_id = resource_id
        self.original_error = original_error


class RollbackError(AWSError):
    """Exception raised when rollback operation fails."""
    
    def __init__(
        self,
        message: str,
        failed_resources: List[Dict[str, Any]],
        original_error: Optional[Exception] = None
    ):
        """
        Initialize rollback error.
        
        Args:
            message: Error message
            failed_resources: List of resources that failed to rollback
            original_error: Original exception that caused the error
        """
        super().__init__(message)
        self.failed_resources = failed_resources
        self.original_error = original_error
