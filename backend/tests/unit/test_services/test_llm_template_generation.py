"""
Unit tests for LLM Service generate_template() method.

Tests LLM-based template generation for CloudFormation and Terraform including:
- CloudFormation template generation with best practices
- Terraform template generation with best practices
- Prompt construction for both formats
- Template extraction from LLM responses
- Error handling for invalid formats and LLM failures

Validates: Requirements 6.1, 6.4, 6.6
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch
import json

# Add the backend directory to the path for imports
backend_path = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(backend_path))

import pytest

from backend.services.llm_service import LLMService
from backend.core.models import AppType, Intent, DeploymentSpecification


class TestGenerateTemplate:
    """Test suite for LLMService.generate_template() method."""

    @pytest.fixture
    def llm_service(self):
        """Create LLMService instance with mocked API clients."""
        service = LLMService(
            anthropic_api_key="test_key",
            openai_api_key="test_key",
            cache_service=None,
            default_provider="claude"
        )
        return service

    @pytest.fixture
    def sample_deployment_spec(self):
        """Sample DeploymentSpecification for testing."""
        intent = Intent(
            app_type=AppType.NODEJS,
            target_services=["ec2", "rds"],
            configuration={
                "region": "us-east-1",
                "instance_type": "t2.micro",
                "database": "postgresql"
            }
        )
        
        return DeploymentSpecification(
            intent=intent,
            resources=[
                {
                    "type": "ec2",
                    "name": "nodejs-app-server",
                    "instance_type": "t2.micro"
                },
                {
                    "type": "rds",
                    "name": "nodejs-app-db",
                    "engine": "postgresql"
                }
            ],
            security_config={
                "iam_roles": [{"name": "app-role"}],
                "security_groups": [{"name": "app-sg"}]
            },
            monitoring_config={
                "cloudwatch_alarms": [{"name": "cpu-alarm"}],
                "log_groups": ["/aws/ec2/app"]
            },
            estimated_cost=45.50
        )

    @pytest.mark.asyncio
    async def test_generate_cloudformation_template(self, llm_service, sample_deployment_spec):
        """Test CloudFormation template generation with LLM."""
        mock_cloudformation = """AWSTemplateFormatVersion: '2010-09-09'
Description: CloudFormation template for nodejs application
Resources:
  AppInstance:
    Type: AWS::EC2::Instance
    Properties:
      InstanceType: t2.micro
      ImageId: ami-0c55b159cbfafe1f0
"""

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_cloudformation

            template = await llm_service.generate_template(
                sample_deployment_spec,
                format="cloudformation"
            )

            # Verify template was generated
            assert "AWSTemplateFormatVersion" in template
            assert "Resources" in template
            assert "AppInstance" in template
            
            # Verify LLM was called with use_cache=False
            assert mock_call.called
            call_kwargs = mock_call.call_args[1]
            assert call_kwargs.get('use_cache') is False

    @pytest.mark.asyncio
    async def test_generate_terraform_template(self, llm_service, sample_deployment_spec):
        """Test Terraform template generation with LLM."""
        mock_terraform = """# ===== terraform.tf =====
terraform {
  required_version = ">= 1.0"
  backend "s3" {
    bucket = "terraform-state"
    key    = "app/terraform.tfstate"
  }
}

# ===== main.tf =====
resource "aws_instance" "app" {
  ami           = "ami-0c55b159cbfafe1f0"
  instance_type = "t2.micro"
}
"""

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_terraform

            template = await llm_service.generate_template(
                sample_deployment_spec,
                format="terraform"
            )

            # Verify template was generated
            assert "terraform" in template
            assert "resource" in template
            assert "aws_instance" in template

    @pytest.mark.asyncio
    async def test_generate_template_invalid_format(self, llm_service, sample_deployment_spec):
        """Test error handling for invalid template format."""
        with pytest.raises(ValueError) as exc_info:
            await llm_service.generate_template(
                sample_deployment_spec,
                format="invalid_format"
            )

        assert "Invalid template format" in str(exc_info.value)
        assert "Must be 'cloudformation' or 'terraform'" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_cloudformation_prompt_includes_best_practices(self, llm_service, sample_deployment_spec):
        """Test that CloudFormation prompt includes security and cost optimization best practices."""
        mock_response = "AWSTemplateFormatVersion: '2010-09-09'"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(
                sample_deployment_spec,
                format="cloudformation"
            )

            # Verify prompt includes best practices
            prompt = mock_call.call_args[0][0]
            
            # Security best practices
            assert "least privilege" in prompt.lower()
            assert "encryption" in prompt.lower()
            assert "security groups" in prompt.lower()
            
            # Cost optimization
            assert "cost optimization" in prompt.lower()
            assert "t3" in prompt.lower() or "t4g" in prompt.lower()
            
            # Documentation
            assert "comments" in prompt.lower()
            assert "explaining" in prompt.lower()
            
            # Resource tagging
            assert "tag" in prompt.lower()
            assert "ManagedBy" in prompt
            assert "DevOpsAI" in prompt

    @pytest.mark.asyncio
    async def test_terraform_prompt_includes_best_practices(self, llm_service, sample_deployment_spec):
        """Test that Terraform prompt includes security, cost optimization, and state management best practices."""
        mock_response = "terraform { required_version = \">= 1.0\" }"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(
                sample_deployment_spec,
                format="terraform"
            )

            # Verify prompt includes best practices
            prompt = mock_call.call_args[0][0]
            
            # Security best practices
            assert "least privilege" in prompt.lower()
            assert "encryption" in prompt.lower()
            assert "security groups" in prompt.lower()
            
            # Cost optimization
            assert "cost optimization" in prompt.lower()
            assert "t3" in prompt.lower() or "t4g" in prompt.lower()
            
            # State management
            assert "S3 backend" in prompt
            assert "state" in prompt.lower()
            assert "DynamoDB" in prompt
            
            # Documentation
            assert "comments" in prompt.lower()
            assert "explaining" in prompt.lower()
            
            # Resource tagging
            assert "tag" in prompt.lower()
            assert "ManagedBy" in prompt
            assert "DevOpsAI" in prompt
            
            # Terraform best practices
            assert "terraform.tf" in prompt
            assert "variables.tf" in prompt
            assert "main.tf" in prompt
            assert "outputs.tf" in prompt

    @pytest.mark.asyncio
    async def test_cloudformation_prompt_includes_deployment_spec(self, llm_service, sample_deployment_spec):
        """Test that CloudFormation prompt includes the deployment specification."""
        mock_response = "AWSTemplateFormatVersion: '2010-09-09'"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(
                sample_deployment_spec,
                format="cloudformation"
            )

            # Verify prompt includes deployment spec details
            prompt = mock_call.call_args[0][0]
            assert "nodejs" in prompt.lower()
            assert "ec2" in prompt.lower()
            assert "rds" in prompt.lower()
            assert "postgresql" in prompt.lower()

    @pytest.mark.asyncio
    async def test_terraform_prompt_includes_deployment_spec(self, llm_service, sample_deployment_spec):
        """Test that Terraform prompt includes the deployment specification."""
        mock_response = "terraform { required_version = \">= 1.0\" }"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(
                sample_deployment_spec,
                format="terraform"
            )

            # Verify prompt includes deployment spec details
            prompt = mock_call.call_args[0][0]
            assert "nodejs" in prompt.lower()
            assert "ec2" in prompt.lower()
            assert "rds" in prompt.lower()
            assert "postgresql" in prompt.lower()

    @pytest.mark.asyncio
    async def test_extract_cloudformation_from_markdown(self, llm_service, sample_deployment_spec):
        """Test extraction of CloudFormation template from markdown code blocks."""
        mock_response = """Here's your CloudFormation template:

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Description: Test template
Resources:
  TestResource:
    Type: AWS::EC2::Instance
```

This template creates an EC2 instance."""

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            template = await llm_service.generate_template(
                sample_deployment_spec,
                format="cloudformation"
            )

            # Verify markdown was stripped
            assert "```" not in template
            assert "Here's your CloudFormation template" not in template
            assert "AWSTemplateFormatVersion" in template
            assert "TestResource" in template

    @pytest.mark.asyncio
    async def test_extract_terraform_from_markdown(self, llm_service, sample_deployment_spec):
        """Test extraction of Terraform template from markdown code blocks."""
        mock_response = """Here's your Terraform configuration:

```hcl
terraform {
  required_version = ">= 1.0"
}

resource "aws_instance" "app" {
  ami           = "ami-123"
  instance_type = "t2.micro"
}
```

This configuration creates an EC2 instance."""

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            template = await llm_service.generate_template(
                sample_deployment_spec,
                format="terraform"
            )

            # Verify markdown was stripped
            assert "```" not in template
            assert "Here's your Terraform configuration" not in template
            assert "terraform" in template
            assert "aws_instance" in template

    @pytest.mark.asyncio
    async def test_extract_multiple_terraform_files(self, llm_service, sample_deployment_spec):
        """Test extraction of multiple Terraform files from markdown code blocks."""
        mock_response = """# ===== terraform.tf =====
```hcl
terraform {
  required_version = ">= 1.0"
}
```

# ===== main.tf =====
```hcl
resource "aws_instance" "app" {
  ami = "ami-123"
}
```

# ===== variables.tf =====
```hcl
variable "region" {
  default = "us-east-1"
}
```"""

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            template = await llm_service.generate_template(
                sample_deployment_spec,
                format="terraform"
            )

            # Verify all files were extracted and joined
            assert "terraform" in template
            assert "aws_instance" in template
            assert "variable" in template
            # Files should be separated by double newlines
            assert "\n\n" in template

    @pytest.mark.asyncio
    async def test_generate_template_llm_failure(self, llm_service, sample_deployment_spec):
        """Test error handling when LLM fails to generate template."""
        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.side_effect = Exception("API rate limit exceeded")

            with pytest.raises(ValueError) as exc_info:
                await llm_service.generate_template(
                    sample_deployment_spec,
                    format="cloudformation"
                )

            assert "Failed to generate cloudformation template" in str(exc_info.value)
            assert "API rate limit exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_generate_template_no_caching(self, llm_service, sample_deployment_spec):
        """Test that template generation does not use caching."""
        mock_response = "AWSTemplateFormatVersion: '2010-09-09'"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(
                sample_deployment_spec,
                format="cloudformation"
            )

            # Verify use_cache=False was passed
            call_kwargs = mock_call.call_args[1]
            assert call_kwargs.get('use_cache') is False

    @pytest.mark.asyncio
    async def test_cloudformation_prompt_app_type_specific(self, llm_service):
        """Test that CloudFormation prompt includes app type in tagging requirements."""
        intent = Intent(
            app_type=AppType.PYTHON,
            target_services=["lambda"],
            configuration={"region": "us-east-1"}
        )
        
        spec = DeploymentSpecification(
            intent=intent,
            resources=[{"type": "lambda", "name": "function"}],
            security_config={"iam_roles": []},
            monitoring_config={"cloudwatch_alarms": []},
            estimated_cost=10.0
        )

        mock_response = "AWSTemplateFormatVersion: '2010-09-09'"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(spec, format="cloudformation")

            # Verify app type is in the prompt
            prompt = mock_call.call_args[0][0]
            assert "python" in prompt.lower()
            assert "AppType: python" in prompt

    @pytest.mark.asyncio
    async def test_terraform_prompt_app_type_specific(self, llm_service):
        """Test that Terraform prompt includes app type in tagging requirements."""
        intent = Intent(
            app_type=AppType.DOCKER,
            target_services=["ecs"],
            configuration={"region": "us-east-1"}
        )
        
        spec = DeploymentSpecification(
            intent=intent,
            resources=[{"type": "ecs", "name": "cluster"}],
            security_config={"iam_roles": []},
            monitoring_config={"cloudwatch_alarms": []},
            estimated_cost=50.0
        )

        mock_response = "terraform { required_version = \">= 1.0\" }"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(spec, format="terraform")

            # Verify app type is in the prompt
            prompt = mock_call.call_args[0][0]
            assert "docker" in prompt.lower()
            assert "AppType = \"docker\"" in prompt

    @pytest.mark.asyncio
    async def test_extract_template_no_markdown(self, llm_service, sample_deployment_spec):
        """Test that templates without markdown formatting are returned as-is."""
        mock_response = """AWSTemplateFormatVersion: '2010-09-09'
Description: Clean template without markdown
Resources:
  TestResource:
    Type: AWS::EC2::Instance"""

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            template = await llm_service.generate_template(
                sample_deployment_spec,
                format="cloudformation"
            )

            # Verify template is returned as-is (just stripped)
            assert template == mock_response.strip()

    @pytest.mark.asyncio
    async def test_cloudformation_prompt_includes_monitoring_requirements(self, llm_service, sample_deployment_spec):
        """Test that CloudFormation prompt includes monitoring and logging requirements."""
        mock_response = "AWSTemplateFormatVersion: '2010-09-09'"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(
                sample_deployment_spec,
                format="cloudformation"
            )

            prompt = mock_call.call_args[0][0]
            assert "CloudWatch" in prompt
            assert "monitoring" in prompt.lower()
            assert "log groups" in prompt.lower()
            assert "alarms" in prompt.lower()

    @pytest.mark.asyncio
    async def test_terraform_prompt_includes_monitoring_requirements(self, llm_service, sample_deployment_spec):
        """Test that Terraform prompt includes monitoring and logging requirements."""
        mock_response = "terraform { required_version = \">= 1.0\" }"

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_template(
                sample_deployment_spec,
                format="terraform"
            )

            prompt = mock_call.call_args[0][0]
            assert "CloudWatch" in prompt
            assert "monitoring" in prompt.lower()
            assert "log groups" in prompt.lower()
            assert "alarms" in prompt.lower()
