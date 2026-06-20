"""S3 provisioning module for AWS Integration Layer.

This module handles S3 bucket provisioning with:
- Bucket policies and lifecycle rules
- Consistent resource tagging
- Versioning and encryption configuration
"""

import json
import logging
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
class S3BucketConfig:
    """Configuration for S3 bucket provisioning."""
    bucket_name: str
    region: Optional[str] = None
    versioning_enabled: bool = False
    encryption_enabled: bool = True
    encryption_algorithm: str = "AES256"  # AES256 or aws:kms
    kms_key_id: Optional[str] = None  # Required if encryption_algorithm is aws:kms
    public_access_block: bool = True  # Block all public access by default
    lifecycle_rules: Optional[List[Dict[str, Any]]] = None
    bucket_policy: Optional[Dict[str, Any]] = None
    cors_configuration: Optional[List[Dict[str, Any]]] = None
    website_configuration: Optional[Dict[str, Any]] = None


class S3Module:
    """S3 provisioning module with policies and lifecycle rules."""
    
    def __init__(self, aws_layer: AWSIntegrationLayer):
        """
        Initialize S3 module.
        
        Args:
            aws_layer: AWS Integration Layer instance
        """
        self.aws_layer = aws_layer
        self.s3_client = aws_layer._get_client('s3')
    
    async def provision_s3(
        self,
        config: S3BucketConfig,
        tags: List[ResourceTag]
    ) -> ProvisioningResult:
        """
        Create S3 bucket with policies, lifecycle rules, and consistent tagging.
        
        Args:
            config: S3 bucket configuration
            tags: Resource tags to apply
            
        Returns:
            ProvisioningResult with bucket details
        """
        try:
            logger.info(f"Provisioning S3 bucket: {config.bucket_name}")
            
            # Create bucket
            bucket_params = {
                'Bucket': config.bucket_name,
            }
            
            # Add region-specific configuration
            if config.region and config.region != 'us-east-1':
                bucket_params['CreateBucketConfiguration'] = {
                    'LocationConstraint': config.region
                }
            
            async def create_bucket():
                return self.s3_client.create_bucket(**bucket_params)
            
            await self.aws_layer.retry_handler.execute_with_retry(
                create_bucket,
                f"Create S3 bucket {config.bucket_name}"
            )
            
            logger.info(f"Created S3 bucket: {config.bucket_name}")
            
            # Apply tags
            await self._tag_bucket(config.bucket_name, tags)
            
            # Configure versioning
            if config.versioning_enabled:
                await self._enable_versioning(config.bucket_name)
            
            # Configure encryption
            if config.encryption_enabled:
                await self._enable_encryption(
                    config.bucket_name,
                    config.encryption_algorithm,
                    config.kms_key_id
                )
            
            # Block public access
            if config.public_access_block:
                await self._block_public_access(config.bucket_name)
            
            # Configure lifecycle rules
            if config.lifecycle_rules:
                await self._configure_lifecycle(config.bucket_name, config.lifecycle_rules)
            
            # Apply bucket policy
            if config.bucket_policy:
                await self._apply_bucket_policy(config.bucket_name, config.bucket_policy)
            
            # Configure CORS
            if config.cors_configuration:
                await self._configure_cors(config.bucket_name, config.cors_configuration)
            
            # Configure website hosting
            if config.website_configuration:
                await self._configure_website(config.bucket_name, config.website_configuration)
            
            bucket_arn = f"arn:aws:s3:::{config.bucket_name}"
            
            return ProvisioningResult(
                success=True,
                resource_id=config.bucket_name,
                resource_type="S3Bucket",
                resource_arn=bucket_arn,
                details={
                    "bucket_name": config.bucket_name,
                    "region": config.region or self.aws_layer.credentials.region,
                    "versioning_enabled": config.versioning_enabled,
                    "encryption_enabled": config.encryption_enabled,
                    "public_access_blocked": config.public_access_block,
                }
            )
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to provision S3 bucket {config.bucket_name}: {error_msg}")
            return ProvisioningResult(
                success=False,
                resource_id=None,
                resource_type="S3Bucket",
                resource_arn=None,
                details={},
                error=error_msg
            )
    
    async def _tag_bucket(
        self,
        bucket_name: str,
        tags: List[ResourceTag]
    ) -> None:
        """
        Apply tags to S3 bucket.
        
        Args:
            bucket_name: Bucket name
            tags: Tags to apply
        """
        async def put_tags():
            return self.s3_client.put_bucket_tagging(
                Bucket=bucket_name,
                Tagging={
                    'TagSet': ResourceTagger.tags_to_boto3_format(tags)
                }
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            put_tags,
            f"Tag S3 bucket {bucket_name}"
        )
        logger.debug(f"Applied {len(tags)} tags to bucket {bucket_name}")
    
    async def _enable_versioning(self, bucket_name: str) -> None:
        """
        Enable versioning on S3 bucket.
        
        Args:
            bucket_name: Bucket name
        """
        async def enable():
            return self.s3_client.put_bucket_versioning(
                Bucket=bucket_name,
                VersioningConfiguration={
                    'Status': 'Enabled'
                }
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            enable,
            f"Enable versioning for bucket {bucket_name}"
        )
        logger.info(f"Enabled versioning for bucket {bucket_name}")
    
    async def _enable_encryption(
        self,
        bucket_name: str,
        algorithm: str,
        kms_key_id: Optional[str]
    ) -> None:
        """
        Enable server-side encryption on S3 bucket.
        
        Args:
            bucket_name: Bucket name
            algorithm: Encryption algorithm (AES256 or aws:kms)
            kms_key_id: KMS key ID (required for aws:kms)
        """
        encryption_config = {
            'Rules': [
                {
                    'ApplyServerSideEncryptionByDefault': {
                        'SSEAlgorithm': algorithm
                    },
                    'BucketKeyEnabled': True
                }
            ]
        }
        
        if algorithm == 'aws:kms' and kms_key_id:
            encryption_config['Rules'][0]['ApplyServerSideEncryptionByDefault']['KMSMasterKeyID'] = kms_key_id
        
        async def enable():
            return self.s3_client.put_bucket_encryption(
                Bucket=bucket_name,
                ServerSideEncryptionConfiguration=encryption_config
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            enable,
            f"Enable encryption for bucket {bucket_name}"
        )
        logger.info(f"Enabled {algorithm} encryption for bucket {bucket_name}")
    
    async def _block_public_access(self, bucket_name: str) -> None:
        """
        Block all public access to S3 bucket.
        
        Args:
            bucket_name: Bucket name
        """
        async def block():
            return self.s3_client.put_public_access_block(
                Bucket=bucket_name,
                PublicAccessBlockConfiguration={
                    'BlockPublicAcls': True,
                    'IgnorePublicAcls': True,
                    'BlockPublicPolicy': True,
                    'RestrictPublicBuckets': True
                }
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            block,
            f"Block public access for bucket {bucket_name}"
        )
        logger.info(f"Blocked public access for bucket {bucket_name}")
    
    async def _configure_lifecycle(
        self,
        bucket_name: str,
        rules: List[Dict[str, Any]]
    ) -> None:
        """
        Configure lifecycle rules for S3 bucket.
        
        Args:
            bucket_name: Bucket name
            rules: List of lifecycle rule configurations
        """
        async def configure():
            return self.s3_client.put_bucket_lifecycle_configuration(
                Bucket=bucket_name,
                LifecycleConfiguration={
                    'Rules': rules
                }
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            configure,
            f"Configure lifecycle rules for bucket {bucket_name}"
        )
        logger.info(f"Configured {len(rules)} lifecycle rules for bucket {bucket_name}")
    
    async def _apply_bucket_policy(
        self,
        bucket_name: str,
        policy: Dict[str, Any]
    ) -> None:
        """
        Apply bucket policy to S3 bucket.
        
        Args:
            bucket_name: Bucket name
            policy: Bucket policy document
        """
        async def apply():
            return self.s3_client.put_bucket_policy(
                Bucket=bucket_name,
                Policy=json.dumps(policy)
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            apply,
            f"Apply bucket policy to {bucket_name}"
        )
        logger.info(f"Applied bucket policy to {bucket_name}")
    
    async def _configure_cors(
        self,
        bucket_name: str,
        cors_rules: List[Dict[str, Any]]
    ) -> None:
        """
        Configure CORS for S3 bucket.
        
        Args:
            bucket_name: Bucket name
            cors_rules: List of CORS rule configurations
        """
        async def configure():
            return self.s3_client.put_bucket_cors(
                Bucket=bucket_name,
                CORSConfiguration={
                    'CORSRules': cors_rules
                }
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            configure,
            f"Configure CORS for bucket {bucket_name}"
        )
        logger.info(f"Configured CORS for bucket {bucket_name}")
    
    async def _configure_website(
        self,
        bucket_name: str,
        website_config: Dict[str, Any]
    ) -> None:
        """
        Configure static website hosting for S3 bucket.
        
        Args:
            bucket_name: Bucket name
            website_config: Website configuration
        """
        async def configure():
            return self.s3_client.put_bucket_website(
                Bucket=bucket_name,
                WebsiteConfiguration=website_config
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            configure,
            f"Configure website hosting for bucket {bucket_name}"
        )
        logger.info(f"Configured website hosting for bucket {bucket_name}")
    
    async def delete_bucket(self, bucket_name: str, force: bool = False) -> bool:
        """
        Delete S3 bucket.
        
        Args:
            bucket_name: Bucket name to delete
            force: If True, delete all objects in bucket first
            
        Returns:
            True if deletion was successful
        """
        try:
            logger.info(f"Deleting S3 bucket: {bucket_name}")
            
            # If force, delete all objects first
            if force:
                await self._empty_bucket(bucket_name)
            
            # Delete bucket
            async def delete():
                return self.s3_client.delete_bucket(
                    Bucket=bucket_name
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete,
                f"Delete S3 bucket {bucket_name}"
            )
            
            logger.info(f"Deleted S3 bucket: {bucket_name}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to delete S3 bucket {bucket_name}: {error_msg}")
            return False
    
    async def _empty_bucket(self, bucket_name: str) -> None:
        """
        Delete all objects and versions from S3 bucket.
        
        Args:
            bucket_name: Bucket name
        """
        logger.info(f"Emptying S3 bucket: {bucket_name}")
        
        # Delete all object versions
        async def list_versions():
            return self.s3_client.list_object_versions(
                Bucket=bucket_name
            )
        
        response = await self.aws_layer.retry_handler.execute_with_retry(
            list_versions,
            f"List object versions in bucket {bucket_name}"
        )
        
        # Delete versions
        versions = response.get('Versions', [])
        delete_markers = response.get('DeleteMarkers', [])
        
        objects_to_delete = []
        
        for version in versions:
            objects_to_delete.append({
                'Key': version['Key'],
                'VersionId': version['VersionId']
            })
        
        for marker in delete_markers:
            objects_to_delete.append({
                'Key': marker['Key'],
                'VersionId': marker['VersionId']
            })
        
        # Delete in batches of 1000 (S3 limit)
        batch_size = 1000
        for i in range(0, len(objects_to_delete), batch_size):
            batch = objects_to_delete[i:i + batch_size]
            
            async def delete_batch():
                return self.s3_client.delete_objects(
                    Bucket=bucket_name,
                    Delete={
                        'Objects': batch,
                        'Quiet': True
                    }
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete_batch,
                f"Delete batch of objects from bucket {bucket_name}"
            )
        
        logger.info(f"Emptied bucket {bucket_name} ({len(objects_to_delete)} objects deleted}")
