"""Template Generator for CloudFormation and Terraform templates."""

from typing import Optional, Dict, Any, List
import yaml
from core.models import DeploymentSpecification, AppType, Intent


def _require_master_password(resource: Dict[str, Any], db_name: str) -> Any:
    """Return a safe MasterUserPassword value, or raise.

    Callers must either pre-generate a strong random password (and typically
    store it in Secrets Manager) or pass a CloudFormation dynamic reference
    like ``"{{resolve:secretsmanager:MySecret:SecretString:password}}"``.
    Silent fallbacks to a literal default were the root cause of
    publishing CloudFormation with credentials anyone could read.
    """
    pwd = resource.get("master_password")
    if pwd is None or pwd == "":
        raise ValueError(
            f"RDS resource '{db_name}' requires 'master_password' (a strong "
            f"random string or a Secrets Manager dynamic reference). Refusing "
            f"to emit a hardcoded default."
        )
    return pwd


class TemplateGenerator:
    """Generates and validates Infrastructure-as-Code templates."""
    
    def __init__(self, llm_service=None):
        """
        Initialize Template Generator.
        
        Args:
            llm_service: LLM service for AI-powered template generation
        """
        self.llm_service = llm_service
    
    async def generate_cloudformation(
        self, 
        spec: DeploymentSpecification
    ) -> str:
        """
        Generate CloudFormation YAML template using LLM.
        
        Prompts the LLM with:
        - Deployment specification details
        - AWS CloudFormation best practices
        - Request for resource comments and documentation
        - Security and compliance requirements
        
        Args:
            spec: Complete deployment specification
            
        Returns:
            Valid CloudFormation YAML with resource comments
            
        Raises:
            ValueError: If LLM service is not configured or template generation fails
        """
        if not self.llm_service:
            raise ValueError("LLM service is required for template generation")
        
        # Use LLM service to generate CloudFormation template
        template = await self.llm_service.generate_template(spec, format="cloudformation")
        
        # Validate syntax before returning
        if not self.validate_cloudformation(template):
            raise ValueError("Generated CloudFormation template failed validation")
        
        return template
    
    async def generate_terraform(
        self, 
        spec: DeploymentSpecification
    ) -> str:
        """
        Generate Terraform HCL template using LLM.
        
        Prompts the LLM with:
        - Deployment specification details
        - Terraform AWS provider best practices
        - Request for resource comments and documentation
        - Security and cost optimization guidelines
        - S3 backend configuration for state management
        
        Args:
            spec: Complete deployment specification
            
        Returns:
            Valid Terraform HCL with resource comments and S3 backend configuration
            
        Raises:
            ValueError: If LLM service is not configured or template generation fails
        """
        if not self.llm_service:
            raise ValueError("LLM service is required for template generation")
        
        # Use LLM service to generate Terraform template
        template = await self.llm_service.generate_template(spec, format="terraform")
        
        # Validate syntax before returning
        if not self.validate_terraform(template):
            raise ValueError("Generated Terraform template failed validation")
        
        return template
    
    def validate_cloudformation(self, template: str) -> bool:
        """
        Validate CloudFormation template syntax.

        Performs basic validation checks:
        - Parses YAML/JSON structure
        - Checks for required top-level keys (Resources, AWSTemplateFormatVersion)
        - Validates resource types start with AWS::

        Args:
            template: CloudFormation YAML/JSON template string

        Returns:
            True if template is valid, False otherwise
        """
        try:
            if not template or not template.strip():
                return False

            import json
            import yaml

            # Try JSON first, then YAML
            parsed = None
            try:
                parsed = json.loads(template)
            except (json.JSONDecodeError, ValueError):
                try:
                    parsed = yaml.safe_load(template)
                except yaml.YAMLError:
                    return False

            if not isinstance(parsed, dict):
                return False

            # Check for required top-level key: Resources
            if "Resources" not in parsed:
                return False

            resources = parsed.get("Resources", {})
            if not isinstance(resources, dict) or not resources:
                return False

            # Validate resource types start with "AWS::"
            for resource_name, resource_def in resources.items():
                if not isinstance(resource_def, dict):
                    return False
                resource_type = resource_def.get("Type", "")
                if not resource_type:
                    return False
                # Custom resources don't need AWS:: prefix, but standard ones do
                if not resource_type.startswith("AWS::") and not resource_type.startswith("Custom::"):
                    return False

            return True
        except Exception:
            return False
    
    def validate_terraform(self, template: str) -> bool:
        """
        Validate Terraform HCL syntax.
        
        Performs basic validation checks:
        - Parses HCL structure
        - Checks for required blocks (terraform, provider, resource)
        - Validates S3 backend configuration presence
        - Checks for basic syntax errors
        
        Args:
            template: Terraform HCL template string
            
        Returns:
            True if template is valid, False otherwise
        """
        try:
            # Basic validation checks
            if not template or not template.strip():
                return False
            
            # Check for required terraform block
            if 'terraform {' not in template and 'terraform{' not in template:
                return False
            
            # Check for AWS provider configuration
            if 'provider "aws"' not in template and 'provider"aws"' not in template:
                return False
            
            # Check for S3 backend configuration (required per task)
            has_backend = 'backend "s3"' in template or 'backend"s3"' in template
            if not has_backend:
                return False
            
            # Check for at least one resource or data source
            has_resources = 'resource "' in template or 'data "' in template
            if not has_resources:
                return False
            
            # Check for balanced braces (basic syntax check)
            open_braces = template.count('{')
            close_braces = template.count('}')
            if open_braces != close_braces:
                return False
            
            # Check for balanced quotes (basic syntax check)
            # Count non-escaped quotes
            import re
            quotes = len(re.findall(r'(?<!\\)"', template))
            if quotes % 2 != 0:
                return False
            
            return True
            
        except Exception:
            return False
    
    def parse_cloudformation(
        self, 
        template: str
    ) -> DeploymentSpecification:
        """
        Parse CloudFormation template back to specification.
        
        Args:
            template: CloudFormation YAML template string
            
        Returns:
            DeploymentSpecification object
        """
        import yaml
        
        # Parse YAML template
        try:
            cfn_template = yaml.safe_load(template)
        except yaml.YAMLError as e:
            raise ValueError(f"Invalid CloudFormation YAML: {e}")
        
        # Extract resources
        resources = cfn_template.get('Resources', {})
        
        # Determine app type from resources
        app_type = self._infer_app_type_from_cfn(resources)
        
        # Extract target services
        target_services = self._extract_target_services_from_cfn(resources)
        
        # Extract configuration from parameters and resource properties
        configuration = self._extract_configuration_from_cfn(
            cfn_template.get('Parameters', {}),
            resources
        )
        
        # Build Intent
        intent = Intent(
            app_type=app_type,
            target_services=target_services,
            configuration=configuration
        )
        
        # Build resource list
        resource_list = self._build_resource_list_from_cfn(resources)
        
        # Extract security configuration
        security_config = self._extract_security_config_from_cfn(resources)
        
        # Extract monitoring configuration
        monitoring_config = self._extract_monitoring_config_from_cfn(resources)
        
        # Build DeploymentSpecification
        return DeploymentSpecification(
            intent=intent,
            resources=resource_list,
            security_config=security_config,
            monitoring_config=monitoring_config
        )
    
    def parse_terraform(
        self, 
        template: str
    ) -> DeploymentSpecification:
        """
        Parse Terraform template back to specification.
        
        Args:
            template: Terraform HCL template string
            
        Returns:
            DeploymentSpecification object
        """
        import hcl2
        
        # Parse HCL template
        try:
            tf_template = hcl2.loads(template)
        except Exception as e:
            raise ValueError(f"Invalid Terraform HCL: {e}")
        
        # Extract resources
        resources = tf_template.get('resource', [])
        
        # Determine app type from resources
        app_type = self._infer_app_type_from_tf(resources)
        
        # Extract target services
        target_services = self._extract_target_services_from_tf(resources)
        
        # Extract configuration from variables and resource properties
        configuration = self._extract_configuration_from_tf(
            tf_template.get('variable', []),
            resources
        )
        
        # Build Intent
        intent = Intent(
            app_type=app_type,
            target_services=target_services,
            configuration=configuration
        )
        
        # Build resource list
        resource_list = self._build_resource_list_from_tf(resources)
        
        # Extract security configuration
        security_config = self._extract_security_config_from_tf(resources)
        
        # Extract monitoring configuration
        monitoring_config = self._extract_monitoring_config_from_tf(resources)
        
        # Build DeploymentSpecification
        return DeploymentSpecification(
            intent=intent,
            resources=resource_list,
            security_config=security_config,
            monitoring_config=monitoring_config
        )
    
    def _generate_parameters(self, spec: DeploymentSpecification) -> Dict[str, Any]:
        """Generate CloudFormation parameters section."""
        parameters = {}
        
        # Add common parameters
        parameters["Environment"] = {
            "Type": "String",
            "Default": "production",
            "AllowedValues": ["development", "staging", "production"],
            "Description": "Environment name for resource tagging"
        }
        
        parameters["ProjectName"] = {
            "Type": "String",
            "Default": "devops-ai-app",
            "Description": "Project name for resource naming"
        }
        
        return parameters
    
    def _generate_resources(self, spec: DeploymentSpecification) -> Dict[str, Any]:
        """Generate CloudFormation resources based on deployment specification."""
        resources = {}
        
        # Process each resource from the specification
        for resource in spec.resources:
            resource_type = resource.get("type", "")
            
            if resource_type == "ec2":
                resources.update(self._generate_ec2_resources(resource, spec))
            elif resource_type == "rds":
                resources.update(self._generate_rds_resources(resource, spec))
            elif resource_type == "lambda":
                resources.update(self._generate_lambda_resources(resource, spec))
            elif resource_type == "s3":
                resources.update(self._generate_s3_resources(resource, spec))
            elif resource_type == "vpc":
                resources.update(self._generate_vpc_resources(resource, spec))
        
        # Add security group if not already present
        if not any(r.get("type") == "vpc" for r in spec.resources):
            resources.update(self._generate_default_security_group(spec))
        
        return resources
    
    def _generate_ec2_resources(
        self, 
        resource: Dict[str, Any], 
        spec: DeploymentSpecification
    ) -> Dict[str, Any]:
        """Generate EC2 instance and related resources."""
        resources = {}
        
        instance_name = resource.get("name", "AppInstance")
        instance_type = resource.get("instance_type", "t2.micro")
        ami_id = resource.get("ami_id", "ami-0c55b159cbfafe1f0")  # Amazon Linux 2
        
        # Security Group
        sg_name = f"{instance_name}SecurityGroup"
        resources[sg_name] = {
            "Type": "AWS::EC2::SecurityGroup",
            "Properties": {
                "GroupDescription": f"Security group for {instance_name}",
                "SecurityGroupIngress": [
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 80,
                        "ToPort": 80,
                        "CidrIp": "0.0.0.0/0",
                        "Description": "Allow HTTP traffic"
                    },
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 443,
                        "ToPort": 443,
                        "CidrIp": "0.0.0.0/0",
                        "Description": "Allow HTTPS traffic"
                    },
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 22,
                        "ToPort": 22,
                        "CidrIp": "0.0.0.0/0",
                        "Description": "Allow SSH access"
                    }
                ],
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{sg_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # EC2 Instance
        resources[instance_name] = {
            "Type": "AWS::EC2::Instance",
            "Properties": {
                "InstanceType": instance_type,
                "ImageId": ami_id,
                "SecurityGroupIds": [{"Ref": sg_name}],
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{instance_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"},
                    {"Key": "AppType", "Value": spec.intent.app_type.value}
                ],
                "UserData": {
                    "Fn::Base64": self._generate_user_data(spec)
                }
            }
        }
        
        return resources
    
    def _generate_rds_resources(
        self, 
        resource: Dict[str, Any], 
        spec: DeploymentSpecification
    ) -> Dict[str, Any]:
        """Generate RDS database instance and related resources."""
        resources = {}
        
        db_name = resource.get("name", "AppDatabase")
        engine = resource.get("engine", "postgres")
        instance_class = resource.get("instance_class", "db.t3.micro")
        allocated_storage = resource.get("allocated_storage", 20)
        
        # DB Subnet Group
        subnet_group_name = f"{db_name}SubnetGroup"
        resources[subnet_group_name] = {
            "Type": "AWS::RDS::DBSubnetGroup",
            "Properties": {
                "DBSubnetGroupDescription": f"Subnet group for {db_name}",
                "SubnetIds": resource.get("subnet_ids", []),
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{subnet_group_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # DB Security Group
        db_sg_name = f"{db_name}SecurityGroup"
        resources[db_sg_name] = {
            "Type": "AWS::EC2::SecurityGroup",
            "Properties": {
                "GroupDescription": f"Security group for {db_name}",
                "SecurityGroupIngress": [
                    {
                        "IpProtocol": "tcp",
                        "FromPort": 5432 if engine == "postgres" else 3306,
                        "ToPort": 5432 if engine == "postgres" else 3306,
                        "CidrIp": "10.0.0.0/16",
                        "Description": f"Allow {engine} traffic from VPC"
                    }
                ],
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{db_sg_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # RDS Instance
        resources[db_name] = {
            "Type": "AWS::RDS::DBInstance",
            "Properties": {
                "DBInstanceIdentifier": {"Fn::Sub": f"${{ProjectName}}-{db_name.lower()}"},
                "Engine": engine,
                "EngineVersion": resource.get("engine_version", "14.7" if engine == "postgres" else "8.0.32"),
                "DBInstanceClass": instance_class,
                "AllocatedStorage": str(allocated_storage),
                "StorageType": "gp2",
                "MasterUsername": resource.get("master_username", "admin"),
                # Never emit a hardcoded password into a CloudFormation
                # template. The caller must supply one via ``master_password``
                # (e.g. a freshly generated ``secrets.token_urlsafe(24)``
                # stored in Secrets Manager) or pass a CloudFormation
                # dynamic reference such as
                # "{{resolve:secretsmanager:MySecret:SecretString:password}}".
                "MasterUserPassword": _require_master_password(resource, db_name),
                "DBSubnetGroupName": {"Ref": subnet_group_name},
                "VPCSecurityGroups": [{"Ref": db_sg_name}],
                "BackupRetentionPeriod": 7,
                "PreferredBackupWindow": "03:00-04:00",
                "PreferredMaintenanceWindow": "mon:04:00-mon:05:00",
                "MultiAZ": resource.get("multi_az", False),
                "PubliclyAccessible": False,
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{db_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            },
            "DeletionPolicy": "Snapshot"
        }
        
        return resources
    
    def _generate_lambda_resources(
        self, 
        resource: Dict[str, Any], 
        spec: DeploymentSpecification
    ) -> Dict[str, Any]:
        """Generate Lambda function and related resources."""
        resources = {}
        
        function_name = resource.get("name", "AppFunction")
        runtime = resource.get("runtime", "python3.11")
        handler = resource.get("handler", "index.handler")
        
        # IAM Role for Lambda
        role_name = f"{function_name}ExecutionRole"
        resources[role_name] = {
            "Type": "AWS::IAM::Role",
            "Properties": {
                "AssumeRolePolicyDocument": {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {"Service": "lambda.amazonaws.com"},
                            "Action": "sts:AssumeRole"
                        }
                    ]
                },
                "ManagedPolicyArns": [
                    "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
                ],
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{role_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # Lambda Function
        resources[function_name] = {
            "Type": "AWS::Lambda::Function",
            "Properties": {
                "FunctionName": {"Fn::Sub": f"${{ProjectName}}-{function_name}"},
                "Runtime": runtime,
                "Handler": handler,
                "Role": {"Fn::GetAtt": [role_name, "Arn"]},
                "Code": {
                    "ZipFile": resource.get("code", "def handler(event, context):\n    return {'statusCode': 200}")
                },
                "Timeout": resource.get("timeout", 30),
                "MemorySize": resource.get("memory_size", 128),
                "Environment": {
                    "Variables": resource.get("environment_variables", {})
                },
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{function_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        return resources
    
    def _generate_s3_resources(
        self, 
        resource: Dict[str, Any], 
        spec: DeploymentSpecification
    ) -> Dict[str, Any]:
        """Generate S3 bucket and related resources."""
        resources = {}
        
        bucket_name = resource.get("name", "AppBucket")
        
        resources[bucket_name] = {
            "Type": "AWS::S3::Bucket",
            "Properties": {
                "BucketName": {"Fn::Sub": f"${{ProjectName}}-{bucket_name.lower()}-${{AWS::AccountId}}"},
                "VersioningConfiguration": {
                    "Status": "Enabled" if resource.get("versioning", True) else "Suspended"
                },
                "BucketEncryption": {
                    "ServerSideEncryptionConfiguration": [
                        {
                            "ServerSideEncryptionByDefault": {
                                "SSEAlgorithm": "AES256"
                            }
                        }
                    ]
                },
                "PublicAccessBlockConfiguration": {
                    "BlockPublicAcls": True,
                    "BlockPublicPolicy": True,
                    "IgnorePublicAcls": True,
                    "RestrictPublicBuckets": True
                },
                "LifecycleConfiguration": {
                    "Rules": [
                        {
                            "Id": "DeleteOldVersions",
                            "Status": "Enabled",
                            "NoncurrentVersionExpirationInDays": 90
                        }
                    ]
                },
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{bucket_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        return resources
    
    def _generate_vpc_resources(
        self, 
        resource: Dict[str, Any], 
        spec: DeploymentSpecification
    ) -> Dict[str, Any]:
        """Generate VPC and related networking resources."""
        resources = {}
        
        vpc_name = resource.get("name", "AppVPC")
        cidr_block = resource.get("cidr_block", "10.0.0.0/16")
        
        # VPC
        resources[vpc_name] = {
            "Type": "AWS::EC2::VPC",
            "Properties": {
                "CidrBlock": cidr_block,
                "EnableDnsHostnames": True,
                "EnableDnsSupport": True,
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{vpc_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # Internet Gateway
        igw_name = f"{vpc_name}InternetGateway"
        resources[igw_name] = {
            "Type": "AWS::EC2::InternetGateway",
            "Properties": {
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{igw_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # Attach IGW to VPC
        attach_name = f"{vpc_name}IGWAttachment"
        resources[attach_name] = {
            "Type": "AWS::EC2::VPCGatewayAttachment",
            "Properties": {
                "VpcId": {"Ref": vpc_name},
                "InternetGatewayId": {"Ref": igw_name}
            }
        }
        
        # Public Subnet
        subnet_name = f"{vpc_name}PublicSubnet"
        resources[subnet_name] = {
            "Type": "AWS::EC2::Subnet",
            "Properties": {
                "VpcId": {"Ref": vpc_name},
                "CidrBlock": "10.0.1.0/24",
                "AvailabilityZone": {"Fn::Select": [0, {"Fn::GetAZs": ""}]},
                "MapPublicIpOnLaunch": True,
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{subnet_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # Route Table
        rt_name = f"{vpc_name}PublicRouteTable"
        resources[rt_name] = {
            "Type": "AWS::EC2::RouteTable",
            "Properties": {
                "VpcId": {"Ref": vpc_name},
                "Tags": [
                    {"Key": "Name", "Value": {"Fn::Sub": f"${{ProjectName}}-{rt_name}"}},
                    {"Key": "Environment", "Value": {"Ref": "Environment"}},
                    {"Key": "ManagedBy", "Value": "DevOpsAI"}
                ]
            }
        }
        
        # Public Route
        route_name = f"{vpc_name}PublicRoute"
        resources[route_name] = {
            "Type": "AWS::EC2::Route",
            "DependsOn": attach_name,
            "Properties": {
                "RouteTableId": {"Ref": rt_name},
                "DestinationCidrBlock": "0.0.0.0/0",
                "GatewayId": {"Ref": igw_name}
            }
        }
        
        # Subnet Route Table Association
        assoc_name = f"{vpc_name}SubnetRouteTableAssociation"
        resources[assoc_name] = {
            "Type": "AWS::EC2::SubnetRouteTableAssociation",
            "Properties": {
                "SubnetId": {"Ref": subnet_name},
                "RouteTableId": {"Ref": rt_name}
            }
        }
        
        return resources
    
    def _generate_default_security_group(
        self, 
        spec: DeploymentSpecification
    ) -> Dict[str, Any]:
        """Generate a default security group when no VPC is specified."""
        return {
            "DefaultSecurityGroup": {
                "Type": "AWS::EC2::SecurityGroup",
                "Properties": {
                    "GroupDescription": "Default security group for application",
                    "SecurityGroupIngress": [
                        {
                            "IpProtocol": "tcp",
                            "FromPort": 80,
                            "ToPort": 80,
                            "CidrIp": "0.0.0.0/0",
                            "Description": "Allow HTTP traffic"
                        },
                        {
                            "IpProtocol": "tcp",
                            "FromPort": 443,
                            "ToPort": 443,
                            "CidrIp": "0.0.0.0/0",
                            "Description": "Allow HTTPS traffic"
                        }
                    ],
                    "Tags": [
                        {"Key": "Name", "Value": {"Fn::Sub": "${ProjectName}-DefaultSecurityGroup"}},
                        {"Key": "Environment", "Value": {"Ref": "Environment"}},
                        {"Key": "ManagedBy", "Value": "DevOpsAI"}
                    ]
                }
            }
        }
    
    def _generate_user_data(self, spec: DeploymentSpecification) -> str:
        """Generate user data script for EC2 instances based on app type."""
        app_type = spec.intent.app_type
        
        if app_type == AppType.NODEJS:
            return """#!/bin/bash
yum update -y
curl -sL https://rpm.nodesource.com/setup_18.x | bash -
yum install -y nodejs
npm install -g pm2
"""
        elif app_type == AppType.PYTHON:
            return """#!/bin/bash
yum update -y
yum install -y python3 python3-pip
pip3 install virtualenv
"""
        elif app_type == AppType.JAVA:
            return """#!/bin/bash
yum update -y
yum install -y java-11-amazon-corretto
"""
        elif app_type == AppType.DOCKER:
            return """#!/bin/bash
yum update -y
yum install -y docker
systemctl start docker
systemctl enable docker
usermod -aG docker ec2-user
"""
        elif app_type == AppType.GO:
            return """#!/bin/bash
yum update -y
yum install -y golang
"""
        elif app_type == AppType.RUST:
            return """#!/bin/bash
yum update -y
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source $HOME/.cargo/env
"""
        elif app_type == AppType.PHP:
            return """#!/bin/bash
yum update -y
yum install -y php php-cli php-fpm php-mysqlnd php-json php-xml php-mbstring
systemctl start php-fpm
systemctl enable php-fpm
"""
        elif app_type == AppType.RUBY:
            return """#!/bin/bash
yum update -y
yum install -y ruby ruby-devel
"""
        elif app_type == AppType.DOTNET:
            return """#!/bin/bash
yum update -y
rpm -Uvh https://packages.microsoft.com/config/centos/7/packages-microsoft-prod.rpm
yum install -y dotnet-sdk-8.0
"""
        else:
            return """#!/bin/bash
yum update -y
"""
    
    def _generate_outputs(self, spec: DeploymentSpecification) -> Dict[str, Any]:
        """Generate CloudFormation outputs section."""
        outputs = {}
        
        # Add outputs for each resource type
        for resource in spec.resources:
            resource_type = resource.get("type", "")
            resource_name = resource.get("name", "")
            
            if resource_type == "ec2":
                outputs[f"{resource_name}PublicIP"] = {
                    "Description": f"Public IP address of {resource_name}",
                    "Value": {"Fn::GetAtt": [resource_name, "PublicIp"]},
                    "Export": {
                        "Name": {"Fn::Sub": f"${{ProjectName}}-{resource_name}-PublicIP"}
                    }
                }
                outputs[f"{resource_name}InstanceId"] = {
                    "Description": f"Instance ID of {resource_name}",
                    "Value": {"Ref": resource_name},
                    "Export": {
                        "Name": {"Fn::Sub": f"${{ProjectName}}-{resource_name}-InstanceId"}
                    }
                }
            elif resource_type == "rds":
                outputs[f"{resource_name}Endpoint"] = {
                    "Description": f"Database endpoint for {resource_name}",
                    "Value": {"Fn::GetAtt": [resource_name, "Endpoint.Address"]},
                    "Export": {
                        "Name": {"Fn::Sub": f"${{ProjectName}}-{resource_name}-Endpoint"}
                    }
                }
            elif resource_type == "lambda":
                outputs[f"{resource_name}Arn"] = {
                    "Description": f"ARN of Lambda function {resource_name}",
                    "Value": {"Fn::GetAtt": [resource_name, "Arn"]},
                    "Export": {
                        "Name": {"Fn::Sub": f"${{ProjectName}}-{resource_name}-Arn"}
                    }
                }
            elif resource_type == "s3":
                outputs[f"{resource_name}BucketName"] = {
                    "Description": f"Name of S3 bucket {resource_name}",
                    "Value": {"Ref": resource_name},
                    "Export": {
                        "Name": {"Fn::Sub": f"${{ProjectName}}-{resource_name}-BucketName"}
                    }
                }
        
        return outputs
    
    def _dict_to_yaml_with_comments(
        self, 
        template: Dict[str, Any], 
        spec: DeploymentSpecification
    ) -> str:
        """Convert template dictionary to YAML with explanatory comments."""
        lines = []
        
        # Add header comment
        lines.append("# CloudFormation Template")
        lines.append(f"# Generated by DevOps AI Agent for {spec.intent.app_type.value} application")
        lines.append("# This template creates the following resources:")
        for resource in spec.resources:
            lines.append(f"#   - {resource.get('type', 'unknown').upper()}: {resource.get('name', 'unnamed')}")
        lines.append("")
        
        # Convert to YAML
        yaml_content = yaml.dump(
            template,
            default_flow_style=False,
            sort_keys=False,
            allow_unicode=True,
            width=120
        )
        
        # Add section comments
        yaml_lines = yaml_content.split('\n')
        result_lines = []
        
        for line in yaml_lines:
            # Add comments before major sections
            if line.startswith('AWSTemplateFormatVersion:'):
                result_lines.append('# CloudFormation template version')
                result_lines.append(line)
            elif line.startswith('Description:'):
                result_lines.append('')
                result_lines.append('# Template description')
                result_lines.append(line)
            elif line.startswith('Parameters:'):
                result_lines.append('')
                result_lines.append('# Input parameters for customization')
                result_lines.append(line)
            elif line.startswith('Resources:'):
                result_lines.append('')
                result_lines.append('# AWS resources to be created')
                result_lines.append(line)
            elif line.startswith('Outputs:'):
                result_lines.append('')
                result_lines.append('# Output values for reference')
                result_lines.append(line)
            elif line.strip().endswith(':') and not line.startswith(' ') and line.strip() not in ['Resources:', 'Parameters:', 'Outputs:', 'Properties:', 'Tags:']:
                # Resource name
                result_lines.append('')
                result_lines.append(f'  # Resource: {line.strip()[:-1]}')
                result_lines.append(line)
            else:
                result_lines.append(line)
        
        return '\n'.join(lines + result_lines)
    
    def validate_cloudformation(self, template: str) -> bool:
        """
        Validate CloudFormation template syntax.
        
        Args:
            template: CloudFormation YAML template string
            
        Returns:
            True if template is valid, False otherwise
        """
        try:
            # Parse YAML
            parsed = yaml.safe_load(template)
            
            # Check required top-level keys
            if not isinstance(parsed, dict):
                return False
            
            # CloudFormation templates must have AWSTemplateFormatVersion or Resources
            if 'AWSTemplateFormatVersion' not in parsed and 'Resources' not in parsed:
                return False
            
            # Validate AWSTemplateFormatVersion if present
            if 'AWSTemplateFormatVersion' in parsed:
                valid_versions = ['2010-09-09']
                if parsed['AWSTemplateFormatVersion'] not in valid_versions:
                    return False
            
            # Validate Resources section if present
            if 'Resources' in parsed:
                if not isinstance(parsed['Resources'], dict):
                    return False
                
                # Each resource must have a Type
                for resource_name, resource_def in parsed['Resources'].items():
                    if not isinstance(resource_def, dict):
                        return False
                    if 'Type' not in resource_def:
                        return False
            
            return True
            
        except yaml.YAMLError:
            return False
        except Exception:
            return False

    # Helper methods for CloudFormation parsing
    
    def _infer_app_type_from_cfn(self, resources: Dict[str, Any]) -> AppType:
        """Infer application type from CloudFormation resources."""
        # Check for Lambda functions
        if any(r.get('Type') == 'AWS::Lambda::Function' for r in resources.values()):
            return AppType.SERVERLESS
        
        # Check for EC2 instances with specific configurations
        for resource in resources.values():
            if resource.get('Type') == 'AWS::EC2::Instance':
                properties = resource.get('Properties', {})
                user_data = properties.get('UserData', '')
                
                # Check user data for app type indicators
                if 'node' in user_data.lower() or 'npm' in user_data.lower():
                    return AppType.NODEJS
                elif 'python' in user_data.lower() or 'pip' in user_data.lower():
                    return AppType.PYTHON
                elif 'java' in user_data.lower() or 'maven' in user_data.lower():
                    return AppType.JAVA
                elif 'docker' in user_data.lower():
                    return AppType.DOCKER
        
        # Check for S3 bucket with website configuration
        for resource in resources.values():
            if resource.get('Type') == 'AWS::S3::Bucket':
                properties = resource.get('Properties', {})
                if 'WebsiteConfiguration' in properties:
                    return AppType.STATIC
        
        # Default to Docker if we have EC2 but can't determine type
        if any(r.get('Type') == 'AWS::EC2::Instance' for r in resources.values()):
            return AppType.DOCKER
        
        # Default fallback
        return AppType.DOCKER
    
    def _extract_target_services_from_cfn(self, resources: Dict[str, Any]) -> List[str]:
        """Extract target AWS services from CloudFormation resources."""
        services = set()
        
        for resource in resources.values():
            resource_type = resource.get('Type', '')
            
            # Map CloudFormation resource types to service names
            if resource_type.startswith('AWS::EC2::'):
                services.add('EC2')
            elif resource_type.startswith('AWS::RDS::'):
                services.add('RDS')
            elif resource_type.startswith('AWS::Lambda::'):
                services.add('Lambda')
            elif resource_type.startswith('AWS::S3::'):
                services.add('S3')
            elif resource_type.startswith('AWS::ElasticLoadBalancingV2::'):
                services.add('ELB')
            elif resource_type.startswith('AWS::CloudWatch::'):
                services.add('CloudWatch')
        
        return sorted(list(services))
    
    def _extract_configuration_from_cfn(
        self, 
        parameters: Dict[str, Any], 
        resources: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Extract configuration from CloudFormation parameters and resources."""
        config = {}
        
        # Extract from parameters
        for param_name, param_def in parameters.items():
            default_value = param_def.get('Default')
            if default_value is not None:
                config[param_name.lower()] = default_value
        
        # Extract common configurations from resources
        for resource_name, resource in resources.items():
            resource_type = resource.get('Type', '')
            properties = resource.get('Properties', {})
            
            if resource_type == 'AWS::EC2::Instance':
                config['instance_type'] = properties.get('InstanceType', 't2.micro')
                config['region'] = properties.get('AvailabilityZone', 'us-east-1a').rsplit('-', 1)[0]
            
            elif resource_type == 'AWS::RDS::DBInstance':
                config['db_instance_class'] = properties.get('DBInstanceClass', 'db.t3.micro')
                config['db_engine'] = properties.get('Engine', 'postgres')
                config['db_allocated_storage'] = properties.get('AllocatedStorage', 20)
            
            elif resource_type == 'AWS::Lambda::Function':
                config['lambda_runtime'] = properties.get('Runtime', 'python3.9')
                config['lambda_memory'] = properties.get('MemorySize', 128)
                config['lambda_timeout'] = properties.get('Timeout', 30)
        
        return config
    
    def _build_resource_list_from_cfn(self, resources: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build resource list from CloudFormation resources."""
        resource_list = []
        
        for resource_name, resource in resources.items():
            resource_list.append({
                'name': resource_name,
                'type': resource.get('Type', ''),
                'properties': resource.get('Properties', {})
            })
        
        return resource_list
    
    def _extract_security_config_from_cfn(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """Extract security configuration from CloudFormation resources."""
        security_config = {
            'security_groups': [],
            'iam_roles': [],
            'iam_policies': []
        }
        
        for resource_name, resource in resources.items():
            resource_type = resource.get('Type', '')
            
            if resource_type == 'AWS::EC2::SecurityGroup':
                security_config['security_groups'].append({
                    'name': resource_name,
                    'properties': resource.get('Properties', {})
                })
            
            elif resource_type == 'AWS::IAM::Role':
                security_config['iam_roles'].append({
                    'name': resource_name,
                    'properties': resource.get('Properties', {})
                })
            
            elif resource_type == 'AWS::IAM::Policy':
                security_config['iam_policies'].append({
                    'name': resource_name,
                    'properties': resource.get('Properties', {})
                })
        
        return security_config
    
    def _extract_monitoring_config_from_cfn(self, resources: Dict[str, Any]) -> Dict[str, Any]:
        """Extract monitoring configuration from CloudFormation resources."""
        monitoring_config = {
            'alarms': [],
            'dashboards': [],
            'log_groups': []
        }
        
        for resource_name, resource in resources.items():
            resource_type = resource.get('Type', '')
            
            if resource_type == 'AWS::CloudWatch::Alarm':
                monitoring_config['alarms'].append({
                    'name': resource_name,
                    'properties': resource.get('Properties', {})
                })
            
            elif resource_type == 'AWS::CloudWatch::Dashboard':
                monitoring_config['dashboards'].append({
                    'name': resource_name,
                    'properties': resource.get('Properties', {})
                })
            
            elif resource_type == 'AWS::Logs::LogGroup':
                monitoring_config['log_groups'].append({
                    'name': resource_name,
                    'properties': resource.get('Properties', {})
                })
        
        return monitoring_config
    
    # Helper methods for Terraform parsing
    
    def _infer_app_type_from_tf(self, resources: List[Dict[str, Any]]) -> AppType:
        """Infer application type from Terraform resources."""
        # Check for Lambda functions
        for resource_block in resources:
            if 'aws_lambda_function' in resource_block:
                return AppType.SERVERLESS
        
        # Check for EC2 instances with specific configurations
        for resource_block in resources:
            if 'aws_instance' in resource_block:
                for instance_name, instance_config in resource_block['aws_instance'].items():
                    user_data = instance_config.get('user_data', '')
                    
                    # Check user data for app type indicators
                    if 'node' in user_data.lower() or 'npm' in user_data.lower():
                        return AppType.NODEJS
                    elif 'python' in user_data.lower() or 'pip' in user_data.lower():
                        return AppType.PYTHON
                    elif 'java' in user_data.lower() or 'maven' in user_data.lower():
                        return AppType.JAVA
                    elif 'docker' in user_data.lower():
                        return AppType.DOCKER
        
        # Check for S3 bucket with website configuration
        for resource_block in resources:
            if 'aws_s3_bucket_website_configuration' in resource_block:
                return AppType.STATIC
        
        # Default to Docker if we have EC2 but can't determine type
        for resource_block in resources:
            if 'aws_instance' in resource_block:
                return AppType.DOCKER
        
        # Default fallback
        return AppType.DOCKER
    
    def _extract_target_services_from_tf(self, resources: List[Dict[str, Any]]) -> List[str]:
        """Extract target AWS services from Terraform resources."""
        services = set()
        
        for resource_block in resources:
            for resource_type in resource_block.keys():
                # Map Terraform resource types to service names
                if resource_type.startswith('aws_instance') or resource_type.startswith('aws_eip'):
                    services.add('EC2')
                elif resource_type.startswith('aws_db_'):
                    services.add('RDS')
                elif resource_type.startswith('aws_lambda_'):
                    services.add('Lambda')
                elif resource_type.startswith('aws_s3_'):
                    services.add('S3')
                elif resource_type.startswith('aws_lb') or resource_type.startswith('aws_alb'):
                    services.add('ELB')
                elif resource_type.startswith('aws_cloudwatch_'):
                    services.add('CloudWatch')
                elif resource_type.startswith('aws_vpc') or resource_type.startswith('aws_subnet'):
                    services.add('VPC')
        
        return sorted(list(services))
    
    def _extract_configuration_from_tf(
        self, 
        variables: List[Dict[str, Any]], 
        resources: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Extract configuration from Terraform variables and resources."""
        config = {}
        
        # Extract from variables
        for var_block in variables:
            for var_name, var_def in var_block.items():
                default_value = var_def.get('default')
                if default_value is not None:
                    config[var_name] = default_value
        
        # Extract common configurations from resources
        for resource_block in resources:
            if 'aws_instance' in resource_block:
                for instance_name, instance_config in resource_block['aws_instance'].items():
                    config['instance_type'] = instance_config.get('instance_type', 't2.micro')
                    config['ami'] = instance_config.get('ami', '')
            
            elif 'aws_db_instance' in resource_block:
                for db_name, db_config in resource_block['aws_db_instance'].items():
                    config['db_instance_class'] = db_config.get('instance_class', 'db.t3.micro')
                    config['db_engine'] = db_config.get('engine', 'postgres')
                    config['db_allocated_storage'] = db_config.get('allocated_storage', 20)
            
            elif 'aws_lambda_function' in resource_block:
                for lambda_name, lambda_config in resource_block['aws_lambda_function'].items():
                    config['lambda_runtime'] = lambda_config.get('runtime', 'python3.9')
                    config['lambda_memory'] = lambda_config.get('memory_size', 128)
                    config['lambda_timeout'] = lambda_config.get('timeout', 30)
        
        return config
    
    def _build_resource_list_from_tf(self, resources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Build resource list from Terraform resources."""
        resource_list = []
        
        for resource_block in resources:
            for resource_type, resource_instances in resource_block.items():
                for resource_name, resource_config in resource_instances.items():
                    resource_list.append({
                        'name': resource_name,
                        'type': resource_type,
                        'properties': resource_config
                    })
        
        return resource_list
    
    def _extract_security_config_from_tf(self, resources: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract security configuration from Terraform resources."""
        security_config = {
            'security_groups': [],
            'iam_roles': [],
            'iam_policies': []
        }
        
        for resource_block in resources:
            if 'aws_security_group' in resource_block:
                for sg_name, sg_config in resource_block['aws_security_group'].items():
                    security_config['security_groups'].append({
                        'name': sg_name,
                        'properties': sg_config
                    })
            
            elif 'aws_iam_role' in resource_block:
                for role_name, role_config in resource_block['aws_iam_role'].items():
                    security_config['iam_roles'].append({
                        'name': role_name,
                        'properties': role_config
                    })
            
            elif 'aws_iam_policy' in resource_block:
                for policy_name, policy_config in resource_block['aws_iam_policy'].items():
                    security_config['iam_policies'].append({
                        'name': policy_name,
                        'properties': policy_config
                    })
        
        return security_config
    
    def _extract_monitoring_config_from_tf(self, resources: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Extract monitoring configuration from Terraform resources."""
        monitoring_config = {
            'alarms': [],
            'dashboards': [],
            'log_groups': []
        }
        
        for resource_block in resources:
            if 'aws_cloudwatch_metric_alarm' in resource_block:
                for alarm_name, alarm_config in resource_block['aws_cloudwatch_metric_alarm'].items():
                    monitoring_config['alarms'].append({
                        'name': alarm_name,
                        'properties': alarm_config
                    })
            
            elif 'aws_cloudwatch_dashboard' in resource_block:
                for dashboard_name, dashboard_config in resource_block['aws_cloudwatch_dashboard'].items():
                    monitoring_config['dashboards'].append({
                        'name': dashboard_name,
                        'properties': dashboard_config
                    })
            
            elif 'aws_cloudwatch_log_group' in resource_block:
                for log_group_name, log_group_config in resource_block['aws_cloudwatch_log_group'].items():
                    monitoring_config['log_groups'].append({
                        'name': log_group_name,
                        'properties': log_group_config
                    })
        
        return monitoring_config
