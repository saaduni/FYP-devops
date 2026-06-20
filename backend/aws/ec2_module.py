"""EC2 provisioning module for AWS Integration Layer.

This module handles EC2 instance provisioning with:
- Security group configuration with minimal required access
- Consistent resource tagging
- Instance lifecycle management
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
class EC2InstanceConfig:
    """Configuration for EC2 instance provisioning."""
    instance_type: str
    ami_id: str
    key_name: Optional[str]
    subnet_id: Optional[str]
    security_group_ids: List[str]
    user_data: Optional[str] = None
    iam_instance_profile: Optional[str] = None
    min_count: int = 1
    max_count: int = 1
    monitoring_enabled: bool = True
    ebs_optimized: bool = False
    block_device_mappings: Optional[List[Dict[str, Any]]] = None


@dataclass
class SecurityGroupConfig:
    """Configuration for security group creation."""
    group_name: str
    description: str
    vpc_id: str
    ingress_rules: List[Dict[str, Any]]
    egress_rules: List[Dict[str, Any]]


class EC2Module:
    """EC2 provisioning module with security group management."""
    
    def __init__(self, aws_layer: AWSIntegrationLayer):
        """
        Initialize EC2 module.
        
        Args:
            aws_layer: AWS Integration Layer instance
        """
        self.aws_layer = aws_layer
        self.ec2_client = aws_layer._get_client('ec2')
    
    async def create_security_group(
        self,
        config: SecurityGroupConfig,
        tags: List[ResourceTag]
    ) -> ProvisioningResult:
        """
        Create security group with minimal required access.
        
        Args:
            config: Security group configuration
            tags: Resource tags to apply
            
        Returns:
            ProvisioningResult with security group details
        """
        try:
            logger.info(f"Creating security group: {config.group_name}")
            
            # Create security group
            async def create_sg():
                return self.ec2_client.create_security_group(
                    GroupName=config.group_name,
                    Description=config.description,
                    VpcId=config.vpc_id
                )
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                create_sg,
                f"Create security group {config.group_name}"
            )
            
            group_id = response['GroupId']
            logger.info(f"Created security group: {group_id}")
            
            # Apply tags
            await self._tag_resource(group_id, tags)
            
            # Configure ingress rules (minimal required access)
            if config.ingress_rules:
                await self._authorize_ingress(group_id, config.ingress_rules)
            
            # Configure egress rules
            if config.egress_rules:
                # First, revoke default egress rule (allow all)
                await self._revoke_default_egress(group_id, config.vpc_id)
                # Then add specific egress rules
                await self._authorize_egress(group_id, config.egress_rules)
            
            return ProvisioningResult(
                success=True,
                resource_id=group_id,
                resource_type="SecurityGroup",
                resource_arn=f"arn:aws:ec2:{self.aws_layer.credentials.region}::security-group/{group_id}",
                details={
                    "group_name": config.group_name,
                    "vpc_id": config.vpc_id,
                    "ingress_rules_count": len(config.ingress_rules),
                    "egress_rules_count": len(config.egress_rules),
                }
            )
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to create security group {config.group_name}: {error_msg}")
            return ProvisioningResult(
                success=False,
                resource_id=None,
                resource_type="SecurityGroup",
                resource_arn=None,
                details={},
                error=error_msg
            )
    
    async def _authorize_ingress(
        self,
        group_id: str,
        rules: List[Dict[str, Any]]
    ) -> None:
        """
        Authorize ingress rules for security group.
        
        Args:
            group_id: Security group ID
            rules: List of ingress rule configurations
        """
        async def authorize():
            return self.ec2_client.authorize_security_group_ingress(
                GroupId=group_id,
                IpPermissions=rules
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            authorize,
            f"Authorize ingress rules for {group_id}"
        )
        logger.info(f"Authorized {len(rules)} ingress rules for {group_id}")
    
    async def _authorize_egress(
        self,
        group_id: str,
        rules: List[Dict[str, Any]]
    ) -> None:
        """
        Authorize egress rules for security group.
        
        Args:
            group_id: Security group ID
            rules: List of egress rule configurations
        """
        async def authorize():
            return self.ec2_client.authorize_security_group_egress(
                GroupId=group_id,
                IpPermissions=rules
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            authorize,
            f"Authorize egress rules for {group_id}"
        )
        logger.info(f"Authorized {len(rules)} egress rules for {group_id}")
    
    async def _revoke_default_egress(self, group_id: str, vpc_id: str) -> None:
        """
        Revoke default egress rule (allow all) from security group.
        
        Args:
            group_id: Security group ID
            vpc_id: VPC ID
        """
        try:
            async def revoke():
                return self.ec2_client.revoke_security_group_egress(
                    GroupId=group_id,
                    IpPermissions=[
                        {
                            'IpProtocol': '-1',
                            'IpRanges': [{'CidrIp': '0.0.0.0/0'}]
                        }
                    ]
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                revoke,
                f"Revoke default egress for {group_id}"
            )
            logger.info(f"Revoked default egress rule for {group_id}")
        except Exception as e:
            # It's okay if this fails (rule might not exist)
            logger.debug(f"Could not revoke default egress for {group_id}: {str(e)}")
    
    async def provision_ec2(
        self,
        config: EC2InstanceConfig,
        tags: List[ResourceTag]
    ) -> ProvisioningResult:
        """
        Provision EC2 instance with security groups and consistent tagging.
        
        Args:
            config: EC2 instance configuration
            tags: Resource tags to apply
            
        Returns:
            ProvisioningResult with instance details
        """
        try:
            logger.info(f"Provisioning EC2 instance: {config.instance_type}")
            
            # Prepare instance parameters
            instance_params = {
                'ImageId': config.ami_id,
                'InstanceType': config.instance_type,
                'MinCount': config.min_count,
                'MaxCount': config.max_count,
                'SecurityGroupIds': config.security_group_ids,
                'Monitoring': {'Enabled': config.monitoring_enabled},
                'EbsOptimized': config.ebs_optimized,
                'TagSpecifications': [
                    {
                        'ResourceType': 'instance',
                        'Tags': ResourceTagger.tags_to_boto3_format(tags)
                    }
                ]
            }
            
            # Add optional parameters
            if config.key_name:
                instance_params['KeyName'] = config.key_name
            
            if config.subnet_id:
                instance_params['SubnetId'] = config.subnet_id
            
            if config.user_data:
                instance_params['UserData'] = config.user_data
            
            if config.iam_instance_profile:
                instance_params['IamInstanceProfile'] = {'Name': config.iam_instance_profile}
            
            if config.block_device_mappings:
                instance_params['BlockDeviceMappings'] = config.block_device_mappings
            
            # Launch instance
            async def run_instances():
                return self.ec2_client.run_instances(**instance_params)
            
            response = await self.aws_layer.retry_handler.execute_with_retry(
                run_instances,
                f"Launch EC2 instance {config.instance_type}"
            )
            
            instances = response['Instances']
            if not instances:
                raise Exception("No instances were created")
            
            instance = instances[0]
            instance_id = instance['InstanceId']
            
            logger.info(f"Provisioned EC2 instance: {instance_id}")
            
            return ProvisioningResult(
                success=True,
                resource_id=instance_id,
                resource_type="EC2Instance",
                resource_arn=f"arn:aws:ec2:{self.aws_layer.credentials.region}::instance/{instance_id}",
                details={
                    "instance_type": config.instance_type,
                    "ami_id": config.ami_id,
                    "private_ip": instance.get('PrivateIpAddress'),
                    "public_ip": instance.get('PublicIpAddress'),
                    "state": instance['State']['Name'],
                    "security_groups": [sg['GroupId'] for sg in instance.get('SecurityGroups', [])],
                }
            )
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to provision EC2 instance: {error_msg}")
            return ProvisioningResult(
                success=False,
                resource_id=None,
                resource_type="EC2Instance",
                resource_arn=None,
                details={},
                error=error_msg
            )
    
    async def terminate_instance(self, instance_id: str) -> bool:
        """
        Terminate EC2 instance.
        
        Args:
            instance_id: Instance ID to terminate
            
        Returns:
            True if termination was successful
        """
        try:
            logger.info(f"Terminating EC2 instance: {instance_id}")
            
            async def terminate():
                return self.ec2_client.terminate_instances(
                    InstanceIds=[instance_id]
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                terminate,
                f"Terminate instance {instance_id}"
            )
            
            logger.info(f"Terminated EC2 instance: {instance_id}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to terminate instance {instance_id}: {error_msg}")
            return False
    
    async def delete_security_group(self, group_id: str) -> bool:
        """
        Delete security group.
        
        Args:
            group_id: Security group ID to delete
            
        Returns:
            True if deletion was successful
        """
        try:
            logger.info(f"Deleting security group: {group_id}")
            
            async def delete():
                return self.ec2_client.delete_security_group(
                    GroupId=group_id
                )
            
            await self.aws_layer.retry_handler.execute_with_retry(
                delete,
                f"Delete security group {group_id}"
            )
            
            logger.info(f"Deleted security group: {group_id}")
            return True
            
        except Exception as e:
            error_msg = self.aws_layer._sanitize_error_message(e)
            logger.error(f"Failed to delete security group {group_id}: {error_msg}")
            return False
    
    async def _tag_resource(
        self,
        resource_id: str,
        tags: List[ResourceTag]
    ) -> None:
        """
        Apply tags to EC2 resource.
        
        Args:
            resource_id: Resource ID to tag
            tags: Tags to apply
        """
        async def create_tags():
            return self.ec2_client.create_tags(
                Resources=[resource_id],
                Tags=ResourceTagger.tags_to_boto3_format(tags)
            )
        
        await self.aws_layer.retry_handler.execute_with_retry(
            create_tags,
            f"Tag resource {resource_id}"
        )
        logger.debug(f"Applied {len(tags)} tags to {resource_id}")
