"""
Unit tests for GitHub Integration Service.

Tests workflow and Dockerfile generation including:
- GitHub Actions workflow YAML validity
- Dockerfile syntax for different app types
- Workflow validation logic

Validates: Requirements 12.2, 12.3, 12.4
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import yaml

# Add the backend directory to the path for imports
backend_path = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(backend_path))

import pytest

from backend.services.github_integration_service import GitHubIntegrationService
from backend.core.models import AppType, Intent, DeploymentSpecification


class TestGitHubIntegrationService:
    """Test suite for GitHub Integration Service."""

    @pytest.fixture
    def github_service(self):
        """Create GitHubIntegrationService instance."""
        with patch('boto3.client'):
            service = GitHubIntegrationService(secrets_manager_region="us-east-1")
            return service

    @pytest.fixture
    def nodejs_spec(self):
        """Create a Node.js deployment specification."""
        intent = Intent(
            app_type=AppType.NODEJS,
            target_services=["ecs", "s3"],
            configuration={
                "region": "us-east-1",
                "node_version": "18",
                "port": 3000
            }
        )
        return DeploymentSpecification(
            intent=intent,
            resources=[],
            security_config={},
            monitoring_config={}
        )

    @pytest.fixture
    def python_spec(self):
        """Create a Python deployment specification."""
        intent = Intent(
            app_type=AppType.PYTHON,
            target_services=["lambda"],
            configuration={
                "region": "us-west-2",
                "python_version": "3.11",
                "port": 8000
            }
        )
        return DeploymentSpecification(
            intent=intent,
            resources=[],
            security_config={},
            monitoring_config={}
        )

    @pytest.fixture
    def java_spec(self):
        """Create a Java deployment specification."""
        intent = Intent(
            app_type=AppType.JAVA,
            target_services=["ecs"],
            configuration={
                "region": "us-east-1",
                "java_version": "17",
                "build_tool": "maven",
                "port": 8080
            }
        )
        return DeploymentSpecification(
            intent=intent,
            resources=[],
            security_config={},
            monitoring_config={}
        )

    @pytest.fixture
    def docker_spec(self):
        """Create a Docker deployment specification."""
        intent = Intent(
            app_type=AppType.DOCKER,
            target_services=["ecs"],
            configuration={
                "region": "us-east-1"
            }
        )
        return DeploymentSpecification(
            intent=intent,
            resources=[],
            security_config={},
            monitoring_config={}
        )

    @pytest.fixture
    def static_spec(self):
        """Create a static website deployment specification."""
        intent = Intent(
            app_type=AppType.STATIC,
            target_services=["s3", "cloudfront"],
            configuration={
                "region": "us-east-1"
            }
        )
        return DeploymentSpecification(
            intent=intent,
            resources=[],
            security_config={},
            monitoring_config={}
        )

    @pytest.fixture
    def serverless_spec(self):
        """Create a serverless deployment specification."""
        intent = Intent(
            app_type=AppType.SERVERLESS,
            target_services=["lambda"],
            configuration={
                "region": "us-east-1",
                "runtime": "python3.11"
            }
        )
        return DeploymentSpecification(
            intent=intent,
            resources=[],
            security_config={},
            monitoring_config={}
        )

    # Workflow Generation Tests

    @pytest.mark.asyncio
    async def test_generate_workflow_nodejs(self, github_service, nodejs_spec):
        """Test GitHub Actions workflow generation for Node.js application."""
        workflow_yaml = await github_service.generate_workflow(nodejs_spec)
        
        # Validate YAML is parseable
        workflow = yaml.safe_load(workflow_yaml)
        
        # Check required fields
        assert 'name' in workflow
        assert 'on' in workflow
        assert 'jobs' in workflow
        assert 'deploy' in workflow['jobs']
        
        # Check Node.js specific steps
        steps = workflow['jobs']['deploy']['steps']
        step_names = [step.get('name', '') for step in steps]
        
        assert 'Checkout code' in step_names
        assert 'Configure AWS credentials' in step_names
        assert 'Setup Node.js' in step_names
        assert 'Install dependencies' in step_names
        assert 'Run tests' in step_names
        assert 'Build application' in step_names
        
        # Check for ECS deployment step
        assert any('Deploy to ECS' in name for name in step_names)

    @pytest.mark.asyncio
    async def test_generate_workflow_python(self, github_service, python_spec):
        """Test GitHub Actions workflow generation for Python application."""
        workflow_yaml = await github_service.generate_workflow(python_spec)
        
        workflow = yaml.safe_load(workflow_yaml)
        steps = workflow['jobs']['deploy']['steps']
        step_names = [step.get('name', '') for step in steps]
        
        # Check Python specific steps
        assert 'Setup Python' in step_names
        assert 'Install dependencies' in step_names
        assert 'Run tests' in step_names
        
        # Check for Lambda deployment
        assert any('Lambda' in name for name in step_names)

    @pytest.mark.asyncio
    async def test_generate_workflow_java(self, github_service, java_spec):
        """Test GitHub Actions workflow generation for Java application."""
        workflow_yaml = await github_service.generate_workflow(java_spec)
        
        workflow = yaml.safe_load(workflow_yaml)
        steps = workflow['jobs']['deploy']['steps']
        step_names = [step.get('name', '') for step in steps]
        
        # Check Java specific steps
        assert 'Setup Java' in step_names
        assert 'Build with Maven' in step_names

    @pytest.mark.asyncio
    async def test_generate_workflow_docker(self, github_service, docker_spec):
        """Test GitHub Actions workflow generation for Docker application."""
        workflow_yaml = await github_service.generate_workflow(docker_spec)
        
        workflow = yaml.safe_load(workflow_yaml)
        steps = workflow['jobs']['deploy']['steps']
        step_names = [step.get('name', '') for step in steps]
        
        # Check Docker specific steps
        assert 'Login to Amazon ECR' in step_names
        assert 'Build and push Docker image' in step_names

    @pytest.mark.asyncio
    async def test_generate_workflow_static(self, github_service, static_spec):
        """Test GitHub Actions workflow generation for static website."""
        workflow_yaml = await github_service.generate_workflow(static_spec)
        
        workflow = yaml.safe_load(workflow_yaml)
        steps = workflow['jobs']['deploy']['steps']
        step_names = [step.get('name', '') for step in steps]
        
        # Check static deployment steps
        assert 'Deploy to S3' in step_names
        assert 'Invalidate CloudFront cache' in step_names

    @pytest.mark.asyncio
    async def test_generate_workflow_serverless(self, github_service, serverless_spec):
        """Test GitHub Actions workflow generation for serverless application."""
        workflow_yaml = await github_service.generate_workflow(serverless_spec)
        
        workflow = yaml.safe_load(workflow_yaml)
        steps = workflow['jobs']['deploy']['steps']
        step_names = [step.get('name', '') for step in steps]
        
        # Check serverless deployment steps
        assert 'Setup Python' in step_names
        assert 'Package Lambda function' in step_names
        assert 'Deploy to Lambda' in step_names

    # Dockerfile Generation Tests

    @pytest.mark.asyncio
    async def test_generate_dockerfile_nodejs(self, github_service, nodejs_spec):
        """Test Dockerfile generation for Node.js application."""
        dockerfile = await github_service.generate_dockerfile(nodejs_spec)
        
        # Check Dockerfile syntax and required elements
        assert 'FROM node:18-alpine' in dockerfile
        assert 'WORKDIR /app' in dockerfile
        assert 'COPY package*.json' in dockerfile
        assert 'RUN npm ci' in dockerfile
        assert 'EXPOSE 3000' in dockerfile
        assert 'CMD ["npm", "start"]' in dockerfile
        assert 'ENV NODE_ENV=production' in dockerfile

    @pytest.mark.asyncio
    async def test_generate_dockerfile_python(self, github_service, python_spec):
        """Test Dockerfile generation for Python application."""
        dockerfile = await github_service.generate_dockerfile(python_spec)
        
        # Check Dockerfile syntax and required elements
        assert 'FROM python:3.11-slim' in dockerfile
        assert 'WORKDIR /app' in dockerfile
        assert 'COPY requirements.txt' in dockerfile
        assert 'RUN pip install' in dockerfile
        assert 'EXPOSE 8000' in dockerfile
        assert 'ENV PYTHONUNBUFFERED=1' in dockerfile

    @pytest.mark.asyncio
    async def test_generate_dockerfile_java_maven(self, github_service, java_spec):
        """Test Dockerfile generation for Java Maven application."""
        dockerfile = await github_service.generate_dockerfile(java_spec)
        
        # Check multi-stage build
        assert 'FROM maven:3.8-openjdk-17 AS build' in dockerfile
        assert 'FROM openjdk:17-jre-slim' in dockerfile
        assert 'COPY pom.xml' in dockerfile
        assert 'RUN mvn' in dockerfile
        assert 'EXPOSE 8080' in dockerfile
        assert 'ENTRYPOINT ["java", "-jar", "app.jar"]' in dockerfile

    @pytest.mark.asyncio
    async def test_generate_dockerfile_java_gradle(self, github_service):
        """Test Dockerfile generation for Java Gradle application."""
        intent = Intent(
            app_type=AppType.JAVA,
            target_services=["ecs"],
            configuration={
                "java_version": "17",
                "build_tool": "gradle",
                "port": 8080
            }
        )
        spec = DeploymentSpecification(
            intent=intent,
            resources=[],
            security_config={},
            monitoring_config={}
        )
        
        dockerfile = await github_service.generate_dockerfile(spec)
        
        # Check Gradle-specific elements
        assert 'FROM gradle:7.6-jdk17 AS build' in dockerfile
        assert 'COPY build.gradle' in dockerfile
        assert 'RUN gradle' in dockerfile

    @pytest.mark.asyncio
    async def test_generate_dockerfile_unsupported_type(self, github_service, static_spec):
        """Test Dockerfile generation raises error for unsupported app types."""
        with pytest.raises(ValueError) as exc_info:
            await github_service.generate_dockerfile(static_spec)
        
        assert "not supported" in str(exc_info.value).lower()

    # Workflow Validation Tests

    def test_validate_workflow_yaml_valid(self, github_service):
        """Test workflow validation with valid YAML."""
        valid_workflow = """name: Test Workflow
on:
  push:
    branches: [main]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v3
      - name: Run tests
        run: npm test
"""
        assert github_service.validate_workflow_yaml(valid_workflow) is True

    def test_validate_workflow_yaml_missing_name(self, github_service):
        """Test workflow validation fails when name is missing."""
        invalid_workflow = """on:
  push:
    branches: [main]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v3
"""
        assert github_service.validate_workflow_yaml(invalid_workflow) is False

    def test_validate_workflow_yaml_missing_on(self, github_service):
        """Test workflow validation fails when 'on' is missing."""
        invalid_workflow = """name: Test Workflow
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v3
"""
        assert github_service.validate_workflow_yaml(invalid_workflow) is False

    def test_validate_workflow_yaml_missing_jobs(self, github_service):
        """Test workflow validation fails when jobs are missing."""
        invalid_workflow = """name: Test Workflow
on:
  push:
    branches: [main]
"""
        assert github_service.validate_workflow_yaml(invalid_workflow) is False

    def test_validate_workflow_yaml_missing_runs_on(self, github_service):
        """Test workflow validation fails when runs-on is missing."""
        invalid_workflow = """name: Test Workflow
on:
  push:
    branches: [main]
jobs:
  test:
    steps:
      - name: Checkout
        uses: actions/checkout@v3
"""
        assert github_service.validate_workflow_yaml(invalid_workflow) is False

    def test_validate_workflow_yaml_missing_steps(self, github_service):
        """Test workflow validation fails when steps are missing."""
        invalid_workflow = """name: Test Workflow
on:
  push:
    branches: [main]
jobs:
  test:
    runs-on: ubuntu-latest
"""
        assert github_service.validate_workflow_yaml(invalid_workflow) is False

    def test_validate_workflow_yaml_invalid_step(self, github_service):
        """Test workflow validation fails when step has neither uses nor run."""
        invalid_workflow = """name: Test Workflow
on:
  push:
    branches: [main]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: Invalid step
"""
        assert github_service.validate_workflow_yaml(invalid_workflow) is False

    def test_validate_workflow_yaml_malformed(self, github_service):
        """Test workflow validation fails with malformed YAML."""
        malformed_yaml = """name: Test Workflow
on:
  push:
    branches: [main
jobs:
  test:
"""
        assert github_service.validate_workflow_yaml(malformed_yaml) is False

    # OAuth Token Storage Tests

    @pytest.mark.asyncio
    async def test_store_oauth_token_new(self, github_service):
        """Test storing a new OAuth token."""
        mock_secrets_client = MagicMock()
        mock_secrets_client.create_secret.return_value = {
            'ARN': 'arn:aws:secretsmanager:us-east-1:123456789012:secret:github-token-user123'
        }
        github_service.secrets_client = mock_secrets_client
        
        token_ref = await github_service.store_oauth_token("user123", "ghp_test_token")
        
        assert token_ref.startswith('arn:aws:secretsmanager')
        mock_secrets_client.create_secret.assert_called_once()

    @pytest.mark.asyncio
    async def test_store_oauth_token_update_existing(self, github_service):
        """Test updating an existing OAuth token."""
        from botocore.exceptions import ClientError
        
        mock_secrets_client = MagicMock()
        # Simulate ResourceExistsException on create
        mock_secrets_client.create_secret.side_effect = ClientError(
            {'Error': {'Code': 'ResourceExistsException'}},
            'CreateSecret'
        )
        mock_secrets_client.update_secret.return_value = {
            'ARN': 'arn:aws:secretsmanager:us-east-1:123456789012:secret:github-token-user123'
        }
        github_service.secrets_client = mock_secrets_client
        
        token_ref = await github_service.store_oauth_token("user123", "ghp_new_token")
        
        assert token_ref.startswith('arn:aws:secretsmanager')
        mock_secrets_client.update_secret.assert_called_once()

    @pytest.mark.asyncio
    async def test_retrieve_oauth_token(self, github_service):
        """Test retrieving an OAuth token."""
        mock_secrets_client = MagicMock()
        mock_secrets_client.get_secret_value.return_value = {
            'SecretString': 'ghp_test_token'
        }
        github_service.secrets_client = mock_secrets_client
        
        token = await github_service.retrieve_oauth_token(
            'arn:aws:secretsmanager:us-east-1:123456789012:secret:github-token-user123'
        )
        
        assert token == 'ghp_test_token'
        mock_secrets_client.get_secret_value.assert_called_once()

    @pytest.mark.asyncio
    async def test_retrieve_oauth_token_not_found(self, github_service):
        """Test retrieving a non-existent OAuth token."""
        from botocore.exceptions import ClientError
        
        mock_secrets_client = MagicMock()
        mock_secrets_client.get_secret_value.side_effect = ClientError(
            {'Error': {'Code': 'ResourceNotFoundException'}},
            'GetSecretValue'
        )
        github_service.secrets_client = mock_secrets_client
        
        with pytest.raises(Exception) as exc_info:
            await github_service.retrieve_oauth_token('invalid-arn')
        
        assert 'Failed to retrieve GitHub token' in str(exc_info.value)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
