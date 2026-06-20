"""RDS provisioning module for AWS Integration Layer.

This module handles RDS database instance provisioning with:
- Parameter groups configuration
- Automated backups
- Consistent resource tagging
"""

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
class RDSInstanceConfig:
    """Configuration for RDS instance provisioning."""
    db_instance_identifier: str
    db_instance_class: str
    engine: str  # mysql, postgres, mariadb, oracle-se2, sqlserver-ex, etc.
    engine_version: str
    master_username: str
    master_user_password: str
    allocated_storage: int  # GB
    storage_type: str = "gp2"  # gp2, gp3, io1, io2
    db_name: Optional[str] = None
    vpc_security_group_ids: Optional[List[str]] = None
    db_subnet_group_name: Optional[str] = None
    parameter_group_name: Optional[str] = None
    backup_retention_period: int = 7  # days
    preferred_backup_window: str = "03:00-04:00"  # UTC
    preferred_maintenance_window: str = "sun:04:00-sun:05:00"  # UTC
    multi_az: bool = False
    publicly_accessible: bool = False
    storage_encrypted: bool = True
    auto_minor_version_upgrade: bool = True
    deletion_protection: bool = False
    max_allocated_storage: Optional[int] = None  # For autoscaling


@dataclass
class DBParameterGroupConfig:
    """Configuration for DB parameter group."""
    group_name: str
    family: str  # e.g., mysql8.0, postgres14
    description: str
    parameters: List[Dict[str, Any]]


class RDSModule:
    """RDS provisioning module with parameter groups and automated backups."""
    
    def __init__(self, aws_layer: AWSIntegrationLayer):
        """
        Initialize RDS module.
        
        Args:
            aws_layer: AWS Integration Layer instance
        """
        self.aws_layer = aws_layer
        self.rds_client = aws_layer._get_client('rds')
    
    async def create_parameter_group(
        self,
        config: DBParameterGroupConfig,
        tags: List[ResourceTag]
    ) -> ProvisioningResult:
        """
        Create DB parameter group with custom parameters.
        
        Args:
            config: Parameter group configuration
            tags: Resource tags to apply
            
        Returns:
            ProvisioningResult with parameter group details
        """
        try:
            logger.info(f"Creating DB parameter group: {config.group_name}")
            
            # Create parameter group
            async def create_pg():
                return self.rds_client.create_db_parameter_group(
                    DBParameterGroupName=config.group_name,
                    DBParameterGroupFamily=config.family,
                    Description=config.description,
                    Tags=ResourceTagger.tags_to_boto3_format(tags)
                )
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                create_pg,
                f"Create parameter group {config.group_name}"
            )
            
            group_arn = response['DBParameterGroup']['DBParameterGroupArn']
            logger.info(f"Created DB parameter group: {config.group_name}")
            
            # Modify parameters if provided
            if config.parameters:
                await self._modify_parameters(config.group_name, config.parameters)
            
            return ProvisioningResult(
                success=True,
                resource_id=config.group_name,
                resource_type="DBParameterGroup",
                resource_arn=group_arn,
                details={
                    "family": config.family,
                    "parameters_count": len(config.parameters),
                }
            )
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to create parameter group {config.group_name}: {error_msg}")
            return ProvisioningResult(
                success=False,
                resource_id=None,
                resource_type="DBParameterGroup",
                resource_arn=None,
                details={},
                error=error_msg
            )
    
    async def _modify_parameters(
        self,
        group_name: str,
        parameters: List[Dict[str, Any]]
    ) -> None:
        """
        Modify DB parameter group parameters.
        
        Args:
            group_name: Parameter group name
            parameters: List of parameter configurations
        """
        async def modify():
            return self.rds_client.modify_db_parameter_group(
                DBParameterGroupName=group_name,
                Parameters=parameters
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            modify,
            f"Modify parameters for {group_name}"
        )
        logger.info(f"Modified {len(parameters)} parameters for {group_name}")
    
    async def provision_rds(
        self,
        config: RDSInstanceConfig,
        tags: List[ResourceTag]
    ) -> ProvisioningResult:
        """
        Provision RDS database instance with parameter groups and automated backups.
        
        Args:
            config: RDS instance configuration
            tags: Resource tags to apply
            
        Returns:
            ProvisioningResult with instance details
        """
        try:
            logger.info(f"Provisioning RDS instance: {config.db_instance_identifier}")
            
            # Prepare instance parameters
            instance_params = {
                'DBInstanceIdentifier': config.db_instance_identifier,
                'DBInstanceClass': config.db_instance_class,
                'Engine': config.engine,
                'EngineVersion': config.engine_version,
                'MasterUsername': config.master_username,
                'MasterUserPassword': config.master_user_password,
                'AllocatedStorage': config.allocated_storage,
                'StorageType': config.storage_type,
                'BackupRetentionPeriod': config.backup_retention_period,
                'PreferredBackupWindow': config.preferred_backup_window,
                'PreferredMaintenanceWindow': config.preferred_maintenance_window,
                'MultiAZ': config.multi_az,
                'PubliclyAccessible': config.publicly_accessible,
                'StorageEncrypted': config.storage_encrypted,
                'AutoMinorVersionUpgrade': config.auto_minor_version_upgrade,
                'DeletionProtection': config.deletion_protection,
                'Tags': ResourceTagger.tags_to_boto3_format(tags),
            }
            
            # Add optional parameters
            if config.db_name:
                instance_params['DBName'] = config.db_name
            
            if config.vpc_security_group_ids:
                instance_params['VpcSecurityGroupIds'] = config.vpc_security_group_ids
            
            if config.db_subnet_group_name:
                instance_params['DBSubnetGroupName'] = config.db_subnet_group_name
            
            if config.parameter_group_name:
                instance_params['DBParameterGroupName'] = config.parameter_group_name
            
            if config.max_allocated_storage:
                instance_params['MaxAllocatedStorage'] = config.max_allocated_storage
            
            # Create DB instance
            async def create_db():
                return self.rds_client.create_db_instance(**instance_params)
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                create_db,
                f"Create RDS instance {config.db_instance_identifier}"
            )
            
            db_instance = response['DBInstance']
            instance_arn = db_instance['DBInstanceArn']
            
            logger.info(f"Provisioned RDS instance: {config.db_instance_identifier}")
            
            return ProvisioningResult(
                success=True,
                resource_id=config.db_instance_identifier,
                resource_type="RDSInstance",
                resource_arn=instance_arn,
                details={
                    "engine": config.engine,
                    "engine_version": config.engine_version,
                    "instance_class": config.db_instance_class,
                    "allocated_storage": config.allocated_storage,
                    "endpoint": db_instance.get('Endpoint', {}).get('Address'),
                    "port": db_instance.get('Endpoint', {}).get('Port'),
                    "status": db_instance['DBInstanceStatus'],
                    "backup_retention_period": config.backup_retention_period,
                    "multi_az": config.multi_az,
                    "storage_encrypted": config.storage_encrypted,
                }
            )
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to provision RDS instance: {error_msg}")
            return ProvisioningResult(
                success=False,
                resource_id=None,
                resource_type="RDSInstance",
                resource_arn=None,
                details={},
                error=error_msg
            )
    
    async def delete_instance(self, db_instance_identifier: str, skip_final_snapshot: bool = True) -> bool:
        """
        Delete RDS instance.
        
        Args:
            db_instance_identifier: Instance identifier to delete
            skip_final_snapshot: Whether to skip final snapshot
            
        Returns:
            True if deletion was successful
        """
        try:
            logger.info(f"Deleting RDS instance: {db_instance_identifier}")
            
            delete_params = {
                'DBInstanceIdentifier': db_instance_identifier,
                'SkipFinalSnapshot': skip_final_snapshot,
            }
            
            if not skip_final_snapshot:
                # Generate snapshot identifier with timestamp
                from datetime import datetime
                timestamp = datetime.utcnow().strftime('%Y%m%d-%H%M%S')
                delete_params['FinalDBSnapshotIdentifier'] = f"{db_instance_identifier}-final-{timestamp}"
            
            async def delete():
                return self.rds_client.delete_db_instance(**delete_params)
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete,
                f"Delete RDS instance {db_instance_identifier}"
            )
            
            logger.info(f"Deleted RDS instance: {db_instance_identifier}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to delete RDS instance {db_instance_identifier}: {error_msg}")
            return False
    
    async def delete_parameter_group(self, group_name: str) -> bool:
        """
        Delete DB parameter group.
        
        Args:
            group_name: Parameter group name to delete
            
        Returns:
            True if deletion was successful
        """
        try:
            logger.info(f"Deleting DB parameter group: {group_name}")
            
            async def delete():
                return self.rds_client.delete_db_parameter_group(
                    DBParameterGroupName=group_name
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete,
                f"Delete parameter group {group_name}"
            )
            
            logger.info(f"Deleted DB parameter group: {group_name}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to delete parameter group {group_name}: {error_msg}")
            return False
    
    async def get_instance_status(self, db_instance_identifier: str) -> Optional[str]:
        """
        Get RDS instance status.
        
        Args:
            db_instance_identifier: Instance identifier
            
        Returns:
            Instance status string or None if not found
        """
        try:
            async def describe():
                return self.rds_client.describe_db_instances(
                    DBInstanceIdentifier=db_instance_identifier
                )
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                describe,
                f"Describe RDS instance {db_instance_identifier}"
            )
            
            instances = response.get('DBInstances', [])
            if instances:
                return instances[0]['DBInstanceStatus']
            
            return None
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to get instance status for {db_instance_identifier}: {error_msg}")
            return None
