"""Unit tests for Template Generator."""

import pytest
import yaml
from unittest.mock import AsyncMock, MagicMock
from backend.services.template_generator import TemplateGenerator
from backend.core.models import (
    DeploymentSpecification,
    Intent,
    AppType
)


@pytest.fixture
def mock_llm_service():
    """Create a mock LLM service."""
    mock_service = MagicMock()
    mock_service.generate_template = AsyncMock()
    return mock_service


@pytest.fixture
def template_generator(mock_llm_service):
    """Create a TemplateGenerator instance with mock LLM service."""
    return TemplateGenerator(llm_service=mock_llm_service)


@pytest.fixture
def sample_ec2_spec():
    """Create a sample deployment specification for EC2."""
    intent = Intent(
        app_type=AppType.NODEJS,
        target_services=["ec2"],
        configuration={"instance_type": "t2.micro"}
    )
    
    return DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "ec2",
                "name": "WebServer",
                "instance_type": "t2.micro",
                "ami_id": "ami-0c55b159cbfafe1f0"
            }
        ],
        security_config={
            "iam_policies": [],
            "security_groups": []
        },
        monitoring_config={
            "cloudwatch_enabled": True
        }
    )


@pytest.fixture
def sample_rds_spec():
    """Create a sample deployment specification for RDS."""
    intent = Intent(
        app_type=AppType.PYTHON,
        target_services=["rds"],
        configuration={"engine": "postgres"}
    )
    
    return DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "rds",
                "name": "AppDatabase",
                "engine": "postgres",
                "instance_class": "db.t3.micro",
                "allocated_storage": 20,
                "subnet_ids": []
            }
        ],
        security_config={
            "iam_policies": [],
            "security_groups": []
        },
        monitoring_config={
            "cloudwatch_enabled": True
        }
    )


@pytest.fixture
def sample_lambda_spec():
    """Create a sample deployment specification for Lambda."""
    intent = Intent(
        app_type=AppType.SERVERLESS,
        target_services=["lambda"],
        configuration={"runtime": "python3.11"}
    )
    
    return DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "lambda",
                "name": "ApiFunction",
                "runtime": "python3.11",
                "handler": "index.handler",
                "timeout": 30,
                "memory_size": 256
            }
        ],
        security_config={
            "iam_policies": [],
            "security_groups": []
        },
        monitoring_config={
            "cloudwatch_enabled": True
        }
    )


@pytest.fixture
def sample_s3_spec():
    """Create a sample deployment specification for S3."""
    intent = Intent(
        app_type=AppType.STATIC,
        target_services=["s3"],
        configuration={"versioning": True}
    )
    
    return DeploymentSpecification(
        intent=intent,
        resources=[
            {
                "type": "s3",
                "name": "StaticAssets",
                "versioning": True
            }
        ],
        security_config={
            "iam_policies": [],
            "security_groups": []
        },
        monitoring_config={
            "cloudwatch_enabled": True
        }
    )


@pytest.mark.asyncio
async def test_generate_cloudformation_ec2(template_generator, mock_llm_service, sample_ec2_spec):
    """Test CloudFormation generation for EC2 instance via LLM."""
    # Mock LLM response with valid CloudFormation template
    mock_template = """AWSTemplateFormatVersion: '2010-09-09'
Description: CloudFormation template for nodejs application
Parameters:
  Environment:
    Type: String
    Default: production
  ProjectName:
    Type: String
    Default: devops-ai-app
Resources:
  WebServerSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: Security group for WebServer
      SecurityGroupIngress:
        - IpProtocol: tcp
          FromPort: 80
          ToPort: 80
          CidrIp: 0.0.0.0/0
          Description: Allow HTTP traffic
        - IpProtocol: tcp
          FromPort: 443
          ToPort: 443
          CidrIp: 0.0.0.0/0
          Description: Allow HTTPS traffic
        - IpProtocol: tcp
          FromPort: 22
          ToPort: 22
          CidrIp: 0.0.0.0/0
          Description: Allow SSH access
      Tags:
        - Key: Name
          Value: !Sub '${ProjectName}-WebServerSecurityGroup'
        - Key: Environment
          Value: !Ref Environment
        - Key: ManagedBy
          Value: DevOpsAI
  WebServer:
    Type: AWS::EC2::Instance
    Properties:
      InstanceType: t2.micro
      ImageId: ami-0c55b159cbfafe1f0
      SecurityGroupIds:
        - !Ref WebServerSecurityGroup
      Tags:
        - Key: Name
          Value: !Sub '${ProjectName}-WebServer'
        - Key: Environment
          Value: !Ref Environment
        - Key: ManagedBy
          Value: DevOpsAI
        - Key: AppType
          Value: nodejs
Outputs:
  WebServerPublicIP:
    Description: Public IP address of WebServer
    Value: !GetAtt WebServer.PublicIp
    Export:
      Name: !Sub '${ProjectName}-WebServer-PublicIP'
  WebServerInstanceId:
    Description: Instance ID of WebServer
    Value: !Ref WebServer
    Export:
      Name: !Sub '${ProjectName}-WebServer-InstanceId'
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_cloudformation(sample_ec2_spec)
    
    # Verify LLM service was called with correct parameters
    mock_llm_service.generate_template.assert_called_once_with(
        sample_ec2_spec,
        format="cloudformation"
    )
    
    # Verify it's valid YAML
    assert template is not None
    assert isinstance(template, str)
    assert len(template) > 0
    
    # Parse and validate structure
    parsed = yaml.safe_load(template)
    assert parsed['AWSTemplateFormatVersion'] == '2010-09-09'
    assert 'Description' in parsed
    assert 'Parameters' in parsed
    assert 'Resources' in parsed
    assert 'Outputs' in parsed
    
    # Verify EC2 resources
    assert 'WebServer' in parsed['Resources']
    assert parsed['Resources']['WebServer']['Type'] == 'AWS::EC2::Instance'
    assert 'WebServerSecurityGroup' in parsed['Resources']
    assert parsed['Resources']['WebServerSecurityGroup']['Type'] == 'AWS::EC2::SecurityGroup'


@pytest.mark.asyncio
async def test_generate_cloudformation_rds(template_generator, sample_rds_spec):
    """Test CloudFormation generation for RDS database."""
    template = await template_generator.generate_cloudformation(sample_rds_spec)
    
    # Parse and validate
    parsed = yaml.safe_load(template)
    
    # Verify RDS resources
    assert 'AppDatabase' in parsed['Resources']
    assert parsed['Resources']['AppDatabase']['Type'] == 'AWS::RDS::DBInstance'
    assert 'AppDatabaseSubnetGroup' in parsed['Resources']
    assert 'AppDatabaseSecurityGroup' in parsed['Resources']
    
    # Verify backup configuration
    assert parsed['Resources']['AppDatabase']['Properties']['BackupRetentionPeriod'] == 7


@pytest.mark.asyncio
async def test_generate_cloudformation_lambda(template_generator, sample_lambda_spec):
    """Test CloudFormation generation for Lambda function."""
    template = await template_generator.generate_cloudformation(sample_lambda_spec)
    
    # Parse and validate
    parsed = yaml.safe_load(template)
    
    # Verify Lambda resources
    assert 'ApiFunction' in parsed['Resources']
    assert parsed['Resources']['ApiFunction']['Type'] == 'AWS::Lambda::Function'
    assert 'ApiFunctionExecutionRole' in parsed['Resources']
    assert parsed['Resources']['ApiFunctionExecutionRole']['Type'] == 'AWS::IAM::Role'


@pytest.mark.asyncio
async def test_generate_cloudformation_s3(template_generator, sample_s3_spec):
    """Test CloudFormation generation for S3 bucket."""
    template = await template_generator.generate_cloudformation(sample_s3_spec)
    
    # Parse and validate
    parsed = yaml.safe_load(template)
    
    # Verify S3 resources
    assert 'StaticAssets' in parsed['Resources']
    assert parsed['Resources']['StaticAssets']['Type'] == 'AWS::S3::Bucket'
    
    # Verify security settings
    props = parsed['Resources']['StaticAssets']['Properties']
    assert props['BucketEncryption'] is not None
    assert props['PublicAccessBlockConfiguration']['BlockPublicAcls'] is True


@pytest.mark.asyncio
async def test_cloudformation_includes_comments(template_generator, sample_ec2_spec):
    """Test that generated CloudFormation includes explanatory comments."""
    template = await template_generator.generate_cloudformation(sample_ec2_spec)
    
    # Verify comments are present
    assert '# CloudFormation Template' in template
    assert '# Generated by DevOps AI Agent' in template
    assert '# Input parameters for customization' in template
    assert '# AWS resources to be created' in template
    assert '# Output values for reference' in template


@pytest.mark.asyncio
async def test_cloudformation_includes_tags(template_generator, sample_ec2_spec):
    """Test that all resources include proper tags."""
    template = await template_generator.generate_cloudformation(sample_ec2_spec)
    parsed = yaml.safe_load(template)
    
    # Check that resources have tags
    for resource_name, resource_def in parsed['Resources'].items():
        if 'Properties' in resource_def and 'Tags' in resource_def['Properties']:
            tags = resource_def['Properties']['Tags']
            tag_keys = [tag['Key'] for tag in tags]
            
            # Verify required tags
            assert 'ManagedBy' in tag_keys
            assert 'Environment' in tag_keys


def test_validate_cloudformation_valid(template_generator):
    """Test validation of valid CloudFormation template."""
    valid_template = """
AWSTemplateFormatVersion: '2010-09-09'
Description: Test template
Resources:
  TestBucket:
    Type: AWS::S3::Bucket
    Properties:
      BucketName: test-bucket
"""
    
    assert template_generator.validate_cloudformation(valid_template) is True


def test_validate_cloudformation_invalid_yaml(template_generator):
    """Test validation rejects invalid YAML."""
    invalid_template = """
AWSTemplateFormatVersion: '2010-09-09'
Resources:
  TestBucket:
    Type: AWS::S3::Bucket
    Properties:
      BucketName: test-bucket
    InvalidIndentation
"""
    
    assert template_generator.validate_cloudformation(invalid_template) is False


def test_validate_cloudformation_missing_type(template_generator):
    """Test validation rejects resources without Type."""
    invalid_template = """
AWSTemplateFormatVersion: '2010-09-09'
Resources:
  TestBucket:
    Properties:
      BucketName: test-bucket
"""
    
    assert template_generator.validate_cloudformation(invalid_template) is False


def test_validate_cloudformation_invalid_version(template_generator):
    """Test validation rejects invalid template version."""
    invalid_template = """
AWSTemplateFormatVersion: '2020-01-01'
Resources:
  TestBucket:
    Type: AWS::S3::Bucket
"""
    
    assert template_generator.validate_cloudformation(invalid_template) is False


@pytest.mark.asyncio
async def test_cloudformation_outputs_generated(template_generator, sample_ec2_spec):
    """Test that outputs are generated for resources."""
    template = await template_generator.generate_cloudformation(sample_ec2_spec)
    parsed = yaml.safe_load(template)
    
    # Verify outputs exist
    assert 'Outputs' in parsed
    assert 'WebServerPublicIP' in parsed['Outputs']
    assert 'WebServerInstanceId' in parsed['Outputs']
    
    # Verify output structure
    assert 'Description' in parsed['Outputs']['WebServerPublicIP']
    assert 'Value' in parsed['Outputs']['WebServerPublicIP']
    assert 'Export' in parsed['Outputs']['WebServerPublicIP']


@pytest.mark.asyncio
async def test_cloudformation_user_data_nodejs(template_generator, sample_ec2_spec):
    """Test that Node.js user data is generated correctly."""
    template = await template_generator.generate_cloudformation(sample_ec2_spec)
    parsed = yaml.safe_load(template)
    
    # Get user data
    user_data = parsed['Resources']['WebServer']['Properties']['UserData']
    assert 'Fn::Base64' in user_data
    
    # Verify Node.js installation commands are present
    user_data_script = user_data['Fn::Base64']
    assert 'nodejs' in user_data_script
    assert 'npm' in user_data_script


@pytest.mark.asyncio
async def test_cloudformation_security_group_rules(template_generator, sample_ec2_spec):
    """Test that security group rules are properly configured."""
    template = await template_generator.generate_cloudformation(sample_ec2_spec)
    parsed = yaml.safe_load(template)
    
    # Get security group
    sg = parsed['Resources']['WebServerSecurityGroup']
    ingress_rules = sg['Properties']['SecurityGroupIngress']
    
    # Verify HTTP, HTTPS, and SSH rules
    ports = [rule['FromPort'] for rule in ingress_rules]
    assert 80 in ports  # HTTP
    assert 443 in ports  # HTTPS
    assert 22 in ports  # SSH
    
    # Verify descriptions are present
    for rule in ingress_rules:
        assert 'Description' in rule


# ===== Terraform Tests =====

@pytest.mark.asyncio
async def test_generate_terraform_ec2(template_generator, mock_llm_service, sample_ec2_spec):
    """Test Terraform generation for EC2 instance via LLM."""
    # Mock LLM response with valid Terraform template
    mock_template = """# ===== terraform.tf =====
terraform {
  required_version = ">= 1.0"
  
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
  
  backend "s3" {
    bucket         = "devops-ai-terraform-state"
    key            = "nodejs-app/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "terraform-state-lock"
  }
}

provider "aws" {
  region = var.region
  
  default_tags {
    tags = {
      ManagedBy   = "DevOpsAI"
      Environment = var.environment
      Project     = var.project_name
    }
  }
}

# ===== variables.tf =====
variable "environment" {
  description = "Environment name (development, staging, production)"
  type        = string
  default     = "production"
}

variable "project_name" {
  description = "Project name for resource naming"
  type        = string
  default     = "devops-ai-app"
}

variable "region" {
  description = "AWS region for resources"
  type        = string
  default     = "us-east-1"
}

variable "instance_type" {
  description = "EC2 instance type"
  type        = string
  default     = "t2.micro"
}

# ===== main.tf =====
# Security Group for Web Server
resource "aws_security_group" "web_server" {
  name        = "${var.project_name}-web-server-sg"
  description = "Security group for web server"
  
  # Allow HTTP traffic
  ingress {
    description = "Allow HTTP traffic"
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  
  # Allow HTTPS traffic
  ingress {
    description = "Allow HTTPS traffic"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  
  # Allow SSH access
  ingress {
    description = "Allow SSH access"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  
  # Allow all outbound traffic
  egress {
    description = "Allow all outbound traffic"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
  
  tags = {
    Name    = "${var.project_name}-web-server-sg"
    AppType = "nodejs"
  }
}

# EC2 Instance for Web Server
resource "aws_instance" "web_server" {
  ami           = "ami-0c55b159cbfafe1f0"
  instance_type = var.instance_type
  
  vpc_security_group_ids = [aws_security_group.web_server.id]
  
  user_data = <<-EOF
              #!/bin/bash
              yum update -y
              curl -sL https://rpm.nodesource.com/setup_18.x | bash -
              yum install -y nodejs
              npm install -g pm2
              EOF
  
  tags = {
    Name    = "${var.project_name}-web-server"
    AppType = "nodejs"
  }
}

# ===== outputs.tf =====
output "web_server_public_ip" {
  description = "Public IP address of the web server"
  value       = aws_instance.web_server.public_ip
}

output "web_server_instance_id" {
  description = "Instance ID of the web server"
  value       = aws_instance.web_server.id
}

output "security_group_id" {
  description = "Security group ID"
  value       = aws_security_group.web_server.id
}
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_terraform(sample_ec2_spec)
    
    # Verify LLM service was called with correct parameters
    mock_llm_service.generate_template.assert_called_once_with(
        sample_ec2_spec,
        format="terraform"
    )
    
    # Verify it's valid Terraform
    assert template is not None
    assert isinstance(template, str)
    assert len(template) > 0
    
    # Verify required blocks are present
    assert 'terraform {' in template
    assert 'provider "aws"' in template
    assert 'backend "s3"' in template
    assert 'resource "aws_instance"' in template
    assert 'resource "aws_security_group"' in template
    
    # Verify S3 backend configuration
    assert 'bucket' in template
    assert 'encrypt' in template
    assert 'dynamodb_table' in template


@pytest.mark.asyncio
async def test_generate_terraform_rds(template_generator, mock_llm_service, sample_rds_spec):
    """Test Terraform generation for RDS database via LLM."""
    mock_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket  = "devops-ai-terraform-state"
    key     = "rds/terraform.tfstate"
    region  = "us-east-1"
    encrypt = true
  }
}

provider "aws" {
  region = "us-east-1"
  
  default_tags {
    tags = {
      ManagedBy = "DevOpsAI"
    }
  }
}

resource "aws_db_instance" "app_database" {
  identifier           = "app-database"
  engine              = "postgres"
  engine_version      = "14.7"
  instance_class      = "db.t3.micro"
  allocated_storage   = 20
  storage_type        = "gp3"
  
  backup_retention_period = 7
  multi_az               = false
  
  tags = {
    Name = "app-database"
  }
}
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_terraform(sample_rds_spec)
    
    # Verify RDS resource
    assert 'resource "aws_db_instance"' in template
    assert 'postgres' in template
    assert 'backup_retention_period' in template


@pytest.mark.asyncio
async def test_generate_terraform_lambda(template_generator, mock_llm_service, sample_lambda_spec):
    """Test Terraform generation for Lambda function via LLM."""
    mock_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket  = "devops-ai-terraform-state"
    key     = "lambda/terraform.tfstate"
    region  = "us-east-1"
    encrypt = true
  }
}

provider "aws" {
  region = "us-east-1"
  
  default_tags {
    tags = {
      ManagedBy = "DevOpsAI"
    }
  }
}

resource "aws_iam_role" "lambda_execution" {
  name = "lambda-execution-role"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_lambda_function" "api_function" {
  function_name = "api-function"
  role         = aws_iam_role.lambda_execution.arn
  runtime      = "python3.11"
  handler      = "index.handler"
  timeout      = 30
  memory_size  = 256
  
  filename = "function.zip"
  
  tags = {
    Name = "api-function"
  }
}
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_terraform(sample_lambda_spec)
    
    # Verify Lambda resources
    assert 'resource "aws_lambda_function"' in template
    assert 'resource "aws_iam_role"' in template
    assert 'python3.11' in template


@pytest.mark.asyncio
async def test_generate_terraform_s3(template_generator, mock_llm_service, sample_s3_spec):
    """Test Terraform generation for S3 bucket via LLM."""
    mock_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket  = "devops-ai-terraform-state"
    key     = "s3/terraform.tfstate"
    region  = "us-east-1"
    encrypt = true
  }
}

provider "aws" {
  region = "us-east-1"
  
  default_tags {
    tags = {
      ManagedBy = "DevOpsAI"
    }
  }
}

resource "aws_s3_bucket" "static_assets" {
  bucket = "static-assets-bucket"
  
  tags = {
    Name = "static-assets"
  }
}

resource "aws_s3_bucket_versioning" "static_assets" {
  bucket = aws_s3_bucket.static_assets.id
  
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "static_assets" {
  bucket = aws_s3_bucket.static_assets.id
  
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_terraform(sample_s3_spec)
    
    # Verify S3 resources
    assert 'resource "aws_s3_bucket"' in template
    assert 'versioning_configuration' in template
    assert 'server_side_encryption' in template or 'sse_algorithm' in template


@pytest.mark.asyncio
async def test_terraform_includes_comments(template_generator, mock_llm_service, sample_ec2_spec):
    """Test that generated Terraform includes explanatory comments."""
    mock_template = """# Terraform configuration for nodejs application
# Generated by DevOps AI Agent

terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket  = "devops-ai-terraform-state"
    key     = "app/terraform.tfstate"
    region  = "us-east-1"
    encrypt = true
  }
}

provider "aws" {
  region = "us-east-1"
  
  default_tags {
    tags = {
      ManagedBy = "DevOpsAI"
    }
  }
}

# Security Group for Web Server
resource "aws_security_group" "web" {
  name = "web-sg"
}

# EC2 Instance for Web Server
resource "aws_instance" "web" {
  ami           = "ami-123"
  instance_type = "t2.micro"
}
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_terraform(sample_ec2_spec)
    
    # Verify comments are present
    assert '#' in template
    assert 'Security Group' in template or 'EC2 Instance' in template or 'Generated by' in template


@pytest.mark.asyncio
async def test_terraform_includes_backend_config(template_generator, mock_llm_service, sample_ec2_spec):
    """Test that Terraform includes S3 backend configuration."""
    mock_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket         = "devops-ai-terraform-state"
    key            = "app/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "terraform-state-lock"
  }
}

provider "aws" {
  region = "us-east-1"
  
  default_tags {
    tags = {
      ManagedBy = "DevOpsAI"
    }
  }
}

resource "aws_instance" "web" {
  ami           = "ami-123"
  instance_type = "t2.micro"
}
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_terraform(sample_ec2_spec)
    
    # Verify S3 backend configuration
    assert 'backend "s3"' in template
    assert 'bucket' in template
    assert 'encrypt' in template


def test_validate_terraform_valid(template_generator):
    """Test validation of valid Terraform template."""
    valid_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket  = "my-state-bucket"
    key     = "terraform.tfstate"
    region  = "us-east-1"
    encrypt = true
  }
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_s3_bucket" "test" {
  bucket = "test-bucket"
}
"""
    
    assert template_generator.validate_terraform(valid_template) is True


def test_validate_terraform_missing_backend(template_generator):
    """Test validation rejects Terraform without S3 backend."""
    invalid_template = """terraform {
  required_version = ">= 1.0"
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_s3_bucket" "test" {
  bucket = "test-bucket"
}
"""
    
    assert template_generator.validate_terraform(invalid_template) is False


def test_validate_terraform_missing_provider(template_generator):
    """Test validation rejects Terraform without AWS provider."""
    invalid_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-bucket"
  }
}

resource "aws_s3_bucket" "test" {
  bucket = "test-bucket"
}
"""
    
    assert template_generator.validate_terraform(invalid_template) is False


def test_validate_terraform_missing_terraform_block(template_generator):
    """Test validation rejects template without terraform block."""
    invalid_template = """provider "aws" {
  region = "us-east-1"
}

resource "aws_s3_bucket" "test" {
  bucket = "test-bucket"
}
"""
    
    assert template_generator.validate_terraform(invalid_template) is False


def test_validate_terraform_unbalanced_braces(template_generator):
    """Test validation rejects Terraform with unbalanced braces."""
    invalid_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-bucket"
  }

provider "aws" {
  region = "us-east-1"
}

resource "aws_s3_bucket" "test" {
  bucket = "test-bucket"
}
"""
    
    assert template_generator.validate_terraform(invalid_template) is False


def test_validate_terraform_no_resources(template_generator):
    """Test validation rejects Terraform without resources."""
    invalid_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-bucket"
  }
}

provider "aws" {
  region = "us-east-1"
}
"""
    
    assert template_generator.validate_terraform(invalid_template) is False


def test_validate_terraform_empty(template_generator):
    """Test validation rejects empty template."""
    assert template_generator.validate_terraform("") is False
    assert template_generator.validate_terraform("   ") is False


@pytest.mark.asyncio
async def test_terraform_default_tags(template_generator, mock_llm_service, sample_ec2_spec):
    """Test that Terraform includes default tags in provider."""
    mock_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-bucket"
  }
}

provider "aws" {
  region = "us-east-1"
  
  default_tags {
    tags = {
      ManagedBy   = "DevOpsAI"
      Environment = var.environment
      Project     = var.project_name
    }
  }
}

resource "aws_instance" "web" {
  ami           = "ami-123"
  instance_type = "t2.micro"
}
"""
    mock_llm_service.generate_template.return_value = mock_template
    
    template = await template_generator.generate_terraform(sample_ec2_spec)
    
    # Verify default tags
    assert 'default_tags' in template
    assert 'ManagedBy' in template


@pytest.mark.asyncio
async def test_terraform_generation_failure(template_generator, mock_llm_service, sample_ec2_spec):
    """Test handling of LLM generation failure."""
    # Mock LLM to raise an exception
    mock_llm_service.generate_template.side_effect = Exception("LLM API error")
    
    with pytest.raises(ValueError, match="Failed to generate terraform template"):
        await template_generator.generate_terraform(sample_ec2_spec)


@pytest.mark.asyncio
async def test_terraform_validation_failure(template_generator, mock_llm_service, sample_ec2_spec):
    """Test handling of invalid Terraform template from LLM."""
    # Mock LLM to return invalid template (missing backend)
    mock_llm_service.generate_template.return_value = """terraform {
  required_version = ">= 1.0"
}

provider "aws" {
  region = "us-east-1"
}
"""
    
    with pytest.raises(ValueError, match="Generated Terraform template failed validation"):
        await template_generator.generate_terraform(sample_ec2_spec)


@pytest.mark.asyncio
async def test_terraform_no_llm_service(sample_ec2_spec):
    """Test error when LLM service is not configured."""
    generator = TemplateGenerator(llm_service=None)
    
    with pytest.raises(ValueError, match="LLM service is required"):
        await generator.generate_terraform(sample_ec2_spec)


# ===== Template Parsing Tests =====

def test_parse_cloudformation_ec2(template_generator):
    """Test parsing CloudFormation template back to DeploymentSpecification."""
    cfn_template = """AWSTemplateFormatVersion: '2010-09-09'
Description: CloudFormation template for nodejs application
Parameters:
  Environment:
    Type: String
    Default: production
  InstanceType:
    Type: String
    Default: t2.micro
Resources:
  WebServerSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: Security group for WebServer
      SecurityGroupIngress:
        - IpProtocol: tcp
          FromPort: 80
          ToPort: 80
          CidrIp: 0.0.0.0/0
  WebServer:
    Type: AWS::EC2::Instance
    Properties:
      InstanceType: t2.micro
      ImageId: ami-0c55b159cbfafe1f0
      SecurityGroupIds:
        - !Ref WebServerSecurityGroup
      UserData:
        Fn::Base64: |
          #!/bin/bash
          yum update -y
          curl -sL https://rpm.nodesource.com/setup_18.x | bash -
          yum install -y nodejs
          npm install -g pm2
  WebServerAlarm:
    Type: AWS::CloudWatch::Alarm
    Properties:
      AlarmName: WebServerCPUAlarm
      MetricName: CPUUtilization
      Namespace: AWS/EC2
      Statistic: Average
      Period: 300
      EvaluationPeriods: 2
      Threshold: 80
Outputs:
  WebServerPublicIP:
    Description: Public IP address of WebServer
    Value: !GetAtt WebServer.PublicIp
"""
    
    spec = template_generator.parse_cloudformation(cfn_template)
    
    # Verify Intent
    assert spec.intent.app_type == AppType.NODEJS
    assert 'EC2' in spec.intent.target_services
    assert 'CloudWatch' in spec.intent.target_services
    assert spec.intent.configuration['instance_type'] == 't2.micro'
    
    # Verify resources
    assert len(spec.resources) == 3
    resource_names = [r['name'] for r in spec.resources]
    assert 'WebServer' in resource_names
    assert 'WebServerSecurityGroup' in resource_names
    
    # Verify security config
    assert len(spec.security_config['security_groups']) == 1
    assert spec.security_config['security_groups'][0]['name'] == 'WebServerSecurityGroup'
    
    # Verify monitoring config
    assert len(spec.monitoring_config['alarms']) == 1
    assert spec.monitoring_config['alarms'][0]['name'] == 'WebServerAlarm'


def test_parse_cloudformation_rds(template_generator):
    """Test parsing CloudFormation template with RDS resources."""
    cfn_template = """AWSTemplateFormatVersion: '2010-09-09'
Resources:
  AppDatabase:
    Type: AWS::RDS::DBInstance
    Properties:
      DBInstanceClass: db.t3.micro
      Engine: postgres
      AllocatedStorage: 20
      MasterUsername: admin
      MasterUserPassword: password123
  DatabaseSecurityGroup:
    Type: AWS::EC2::SecurityGroup
    Properties:
      GroupDescription: Security group for database
"""
    
    spec = template_generator.parse_cloudformation(cfn_template)
    
    # Verify Intent
    assert 'RDS' in spec.intent.target_services
    assert spec.intent.configuration['db_instance_class'] == 'db.t3.micro'
    assert spec.intent.configuration['db_engine'] == 'postgres'
    assert spec.intent.configuration['db_allocated_storage'] == 20
    
    # Verify resources
    resource_names = [r['name'] for r in spec.resources]
    assert 'AppDatabase' in resource_names


def test_parse_cloudformation_lambda(template_generator):
    """Test parsing CloudFormation template with Lambda resources."""
    cfn_template = """AWSTemplateFormatVersion: '2010-09-09'
Resources:
  ApiFunction:
    Type: AWS::Lambda::Function
    Properties:
      Runtime: python3.11
      Handler: index.handler
      Timeout: 30
      MemorySize: 256
      Code:
        ZipFile: |
          def handler(event, context):
              return {'statusCode': 200}
  ApiFunctionRole:
    Type: AWS::IAM::Role
    Properties:
      AssumeRolePolicyDocument:
        Version: '2012-10-17'
        Statement:
          - Effect: Allow
            Principal:
              Service: lambda.amazonaws.com
            Action: sts:AssumeRole
"""
    
    spec = template_generator.parse_cloudformation(cfn_template)
    
    # Verify Intent
    assert spec.intent.app_type == AppType.SERVERLESS
    assert 'Lambda' in spec.intent.target_services
    assert spec.intent.configuration['lambda_runtime'] == 'python3.11'
    assert spec.intent.configuration['lambda_memory'] == 256
    assert spec.intent.configuration['lambda_timeout'] == 30
    
    # Verify security config
    assert len(spec.security_config['iam_roles']) == 1
    assert spec.security_config['iam_roles'][0]['name'] == 'ApiFunctionRole'


def test_parse_cloudformation_s3(template_generator):
    """Test parsing CloudFormation template with S3 resources."""
    cfn_template = """AWSTemplateFormatVersion: '2010-09-09'
Resources:
  StaticAssets:
    Type: AWS::S3::Bucket
    Properties:
      BucketName: my-static-assets
      WebsiteConfiguration:
        IndexDocument: index.html
        ErrorDocument: error.html
      VersioningConfiguration:
        Status: Enabled
"""
    
    spec = template_generator.parse_cloudformation(cfn_template)
    
    # Verify Intent
    assert spec.intent.app_type == AppType.STATIC
    assert 'S3' in spec.intent.target_services
    
    # Verify resources
    resource_names = [r['name'] for r in spec.resources]
    assert 'StaticAssets' in resource_names


def test_parse_cloudformation_invalid_yaml(template_generator):
    """Test parsing invalid YAML raises ValueError."""
    invalid_template = """
AWSTemplateFormatVersion: '2010-09-09'
Resources:
  TestBucket:
    Type: AWS::S3::Bucket
    InvalidIndentation
"""
    
    with pytest.raises(ValueError, match="Invalid CloudFormation YAML"):
        template_generator.parse_cloudformation(invalid_template)


def test_parse_terraform_ec2(template_generator):
    """Test parsing Terraform template back to DeploymentSpecification."""
    tf_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-state-bucket"
  }
}

provider "aws" {
  region = "us-east-1"
}

variable "instance_type" {
  default = "t2.micro"
}

resource "aws_security_group" "web_server" {
  name        = "web-server-sg"
  description = "Security group for web server"
  
  ingress {
    from_port   = 80
    to_port     = 80
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_instance" "web_server" {
  ami           = "ami-0c55b159cbfafe1f0"
  instance_type = "t2.micro"
  
  vpc_security_group_ids = [aws_security_group.web_server.id]
  
  user_data = <<-EOF
              #!/bin/bash
              yum update -y
              curl -sL https://rpm.nodesource.com/setup_18.x | bash -
              yum install -y nodejs
              npm install -g pm2
              EOF
}

resource "aws_cloudwatch_metric_alarm" "cpu_alarm" {
  alarm_name          = "web-server-cpu-alarm"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "2"
  metric_name         = "CPUUtilization"
  namespace           = "AWS/EC2"
  period              = "300"
  statistic           = "Average"
  threshold           = "80"
}
"""
    
    spec = template_generator.parse_terraform(tf_template)
    
    # Verify Intent
    assert spec.intent.app_type == AppType.NODEJS
    assert 'EC2' in spec.intent.target_services
    assert 'CloudWatch' in spec.intent.target_services
    assert spec.intent.configuration['instance_type'] == 't2.micro'
    
    # Verify resources
    assert len(spec.resources) == 3
    resource_names = [r['name'] for r in spec.resources]
    assert 'web_server' in resource_names
    
    # Verify security config
    assert len(spec.security_config['security_groups']) == 1
    assert spec.security_config['security_groups'][0]['name'] == 'web_server'
    
    # Verify monitoring config
    assert len(spec.monitoring_config['alarms']) == 1
    assert spec.monitoring_config['alarms'][0]['name'] == 'cpu_alarm'


def test_parse_terraform_rds(template_generator):
    """Test parsing Terraform template with RDS resources."""
    tf_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-state-bucket"
  }
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_db_instance" "app_database" {
  identifier           = "app-database"
  engine              = "postgres"
  engine_version      = "14.7"
  instance_class      = "db.t3.micro"
  allocated_storage   = 20
  
  username = "admin"
  password = "password123"
}

resource "aws_security_group" "database" {
  name = "database-sg"
}
"""
    
    spec = template_generator.parse_terraform(tf_template)
    
    # Verify Intent
    assert 'RDS' in spec.intent.target_services
    assert spec.intent.configuration['db_instance_class'] == 'db.t3.micro'
    assert spec.intent.configuration['db_engine'] == 'postgres'
    assert spec.intent.configuration['db_allocated_storage'] == 20
    
    # Verify resources
    resource_names = [r['name'] for r in spec.resources]
    assert 'app_database' in resource_names


def test_parse_terraform_lambda(template_generator):
    """Test parsing Terraform template with Lambda resources."""
    tf_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-state-bucket"
  }
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_iam_role" "lambda_execution" {
  name = "lambda-execution-role"
  
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "lambda.amazonaws.com"
      }
    }]
  })
}

resource "aws_lambda_function" "api_function" {
  function_name = "api-function"
  role         = aws_iam_role.lambda_execution.arn
  runtime      = "python3.11"
  handler      = "index.handler"
  timeout      = 30
  memory_size  = 256
  
  filename = "function.zip"
}
"""
    
    spec = template_generator.parse_terraform(tf_template)
    
    # Verify Intent
    assert spec.intent.app_type == AppType.SERVERLESS
    assert 'Lambda' in spec.intent.target_services
    assert spec.intent.configuration['lambda_runtime'] == 'python3.11'
    assert spec.intent.configuration['lambda_memory'] == 256
    assert spec.intent.configuration['lambda_timeout'] == 30
    
    # Verify security config
    assert len(spec.security_config['iam_roles']) == 1
    assert spec.security_config['iam_roles'][0]['name'] == 'lambda_execution'


def test_parse_terraform_s3(template_generator):
    """Test parsing Terraform template with S3 resources."""
    tf_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-state-bucket"
  }
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_s3_bucket" "static_assets" {
  bucket = "my-static-assets"
}

resource "aws_s3_bucket_website_configuration" "static_assets" {
  bucket = aws_s3_bucket.static_assets.id
  
  index_document {
    suffix = "index.html"
  }
  
  error_document {
    key = "error.html"
  }
}

resource "aws_s3_bucket_versioning" "static_assets" {
  bucket = aws_s3_bucket.static_assets.id
  
  versioning_configuration {
    status = "Enabled"
  }
}
"""
    
    spec = template_generator.parse_terraform(tf_template)
    
    # Verify Intent
    assert spec.intent.app_type == AppType.STATIC
    assert 'S3' in spec.intent.target_services
    
    # Verify resources
    resource_names = [r['name'] for r in spec.resources]
    assert 'static_assets' in resource_names


def test_parse_terraform_invalid_hcl(template_generator):
    """Test parsing invalid HCL raises ValueError."""
    invalid_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-bucket"
  }

provider "aws" {
  region = "us-east-1"
}
"""
    
    with pytest.raises(ValueError, match="Invalid Terraform HCL"):
        template_generator.parse_terraform(invalid_template)


def test_parse_cloudformation_multiple_services(template_generator):
    """Test parsing CloudFormation with multiple AWS services."""
    cfn_template = """AWSTemplateFormatVersion: '2010-09-09'
Resources:
  WebServer:
    Type: AWS::EC2::Instance
    Properties:
      InstanceType: t2.micro
      ImageId: ami-123
  AppDatabase:
    Type: AWS::RDS::DBInstance
    Properties:
      DBInstanceClass: db.t3.micro
      Engine: postgres
  StaticBucket:
    Type: AWS::S3::Bucket
    Properties:
      BucketName: my-bucket
  WebServerAlarm:
    Type: AWS::CloudWatch::Alarm
    Properties:
      AlarmName: CPUAlarm
"""
    
    spec = template_generator.parse_cloudformation(cfn_template)
    
    # Verify multiple services detected
    assert 'EC2' in spec.intent.target_services
    assert 'RDS' in spec.intent.target_services
    assert 'S3' in spec.intent.target_services
    assert 'CloudWatch' in spec.intent.target_services
    
    # Verify all resources parsed
    assert len(spec.resources) == 4


def test_parse_terraform_multiple_services(template_generator):
    """Test parsing Terraform with multiple AWS services."""
    tf_template = """terraform {
  required_version = ">= 1.0"
  
  backend "s3" {
    bucket = "my-state-bucket"
  }
}

provider "aws" {
  region = "us-east-1"
}

resource "aws_instance" "web" {
  ami           = "ami-123"
  instance_type = "t2.micro"
}

resource "aws_db_instance" "db" {
  engine         = "postgres"
  instance_class = "db.t3.micro"
}

resource "aws_s3_bucket" "assets" {
  bucket = "my-assets"
}

resource "aws_cloudwatch_metric_alarm" "alarm" {
  alarm_name = "cpu-alarm"
}
"""
    
    spec = template_generator.parse_terraform(tf_template)
    
    # Verify multiple services detected
    assert 'EC2' in spec.intent.target_services
    assert 'RDS' in spec.intent.target_services
    assert 'S3' in spec.intent.target_services
    assert 'CloudWatch' in spec.intent.target_services
    
    # Verify all resources parsed
    assert len(spec.resources) == 4
