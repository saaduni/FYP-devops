"""
Unit tests for LLM Service process_command() method.

Tests intent extraction from natural language commands including:
- Each supported application type
- Ambiguous command handling
- Context preservation across multi-turn interactions
- Error handling for LLM failures

Validates: Requirements 1.1, 1.2, 1.3, 1.4
"""

import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import json

# Add the backend directory to the path for imports
backend_path = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(backend_path))

import pytest

from backend.services.llm_service import LLMService
from backend.core.models import AppType, Intent


class TestProcessCommand:
    """Test suite for LLMService.process_command() method."""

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

    @pytest.mark.asyncio
    async def test_process_command_nodejs_app(self, llm_service):
        """Test intent extraction for Node.js application deployment."""
        # Mock LLM response
        mock_response = json.dumps({
            "app_type": "nodejs",
            "target_services": ["ec2", "rds"],
            "configuration": {
                "region": "us-east-1",
                "instance_type": "t2.micro",
                "database": "postgresql"
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            # Execute
            intent = await llm_service.process_command(
                "Deploy my Node.js app with PostgreSQL database"
            )

            # Verify
            assert intent.app_type == AppType.NODEJS
            assert "ec2" in intent.target_services
            assert "rds" in intent.target_services
            assert intent.configuration["region"] == "us-east-1"
            assert intent.is_ambiguous is False
            assert intent.clarification_needed is None

    @pytest.mark.asyncio
    async def test_process_command_python_app(self, llm_service):
        """Test intent extraction for Python application deployment."""
        mock_response = json.dumps({
            "app_type": "python",
            "target_services": ["lambda", "s3"],
            "configuration": {
                "region": "us-west-2",
                "runtime": "python3.11"
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "Deploy Python serverless function"
            )

            assert intent.app_type == AppType.PYTHON
            assert "lambda" in intent.target_services
            assert intent.configuration["runtime"] == "python3.11"

    @pytest.mark.asyncio
    async def test_process_command_java_app(self, llm_service):
        """Test intent extraction for Java application deployment."""
        mock_response = json.dumps({
            "app_type": "java",
            "target_services": ["ec2", "rds", "s3"],
            "configuration": {
                "region": "eu-west-1",
                "instance_type": "t3.medium",
                "java_version": "17"
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "Deploy Java Spring Boot application"
            )

            assert intent.app_type == AppType.JAVA
            assert intent.configuration["java_version"] == "17"

    @pytest.mark.asyncio
    async def test_process_command_docker_app(self, llm_service):
        """Test intent extraction for Docker container deployment."""
        mock_response = json.dumps({
            "app_type": "docker",
            "target_services": ["ecs", "ecr"],
            "configuration": {
                "region": "us-east-1",
                "container_port": 8080
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "Deploy my Docker container"
            )

            assert intent.app_type == AppType.DOCKER
            assert "ecs" in intent.target_services
            assert "ecr" in intent.target_services

    @pytest.mark.asyncio
    async def test_process_command_static_website(self, llm_service):
        """Test intent extraction for static website deployment."""
        mock_response = json.dumps({
            "app_type": "static",
            "target_services": ["s3", "cloudfront"],
            "configuration": {
                "region": "us-east-1",
                "custom_domain": "example.com"
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "Deploy static website to S3 with CloudFront"
            )

            assert intent.app_type == AppType.STATIC
            assert "s3" in intent.target_services
            assert "cloudfront" in intent.target_services

    @pytest.mark.asyncio
    async def test_process_command_serverless_app(self, llm_service):
        """Test intent extraction for serverless application deployment."""
        mock_response = json.dumps({
            "app_type": "serverless",
            "target_services": ["lambda", "api_gateway", "dynamodb"],
            "configuration": {
                "region": "us-east-1",
                "runtime": "nodejs18.x"
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "Deploy serverless API with DynamoDB"
            )

            assert intent.app_type == AppType.SERVERLESS
            assert "lambda" in intent.target_services
            assert "dynamodb" in intent.target_services

    @pytest.mark.asyncio
    async def test_process_command_ambiguous_request(self, llm_service):
        """Test handling of ambiguous commands requiring clarification."""
        mock_response = json.dumps({
            "app_type": "nodejs",
            "target_services": ["ec2"],
            "configuration": {
                "region": "us-east-1"
            },
            "is_ambiguous": True,
            "clarification_needed": "What database engine do you prefer? (PostgreSQL, MySQL, or MongoDB)"
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "Deploy my app with a database"
            )

            assert intent.is_ambiguous is True
            assert intent.clarification_needed is not None
            assert "database engine" in intent.clarification_needed.lower()

    @pytest.mark.asyncio
    async def test_process_command_with_context(self, llm_service):
        """Test context preservation across multi-turn interactions."""
        # First turn
        context = [
            {"role": "user", "content": "I want to deploy a Node.js app"},
            {"role": "assistant", "content": "What database do you need?"},
            {"role": "user", "content": "PostgreSQL"}
        ]

        mock_response = json.dumps({
            "app_type": "nodejs",
            "target_services": ["ec2", "rds"],
            "configuration": {
                "region": "us-east-1",
                "database": "postgresql"
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "PostgreSQL",
                context=context
            )

            # Verify context was passed to LLM
            call_args = mock_call.call_args[0][0]
            assert "user: I want to deploy a Node.js app" in call_args
            assert "assistant: What database do you need?" in call_args
            assert "user: PostgreSQL" in call_args

            # Verify intent includes context information
            assert intent.configuration["database"] == "postgresql"

    @pytest.mark.asyncio
    async def test_process_command_llm_failure(self, llm_service):
        """Test error handling when LLM fails to process command."""
        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.side_effect = Exception("API rate limit exceeded")

            with pytest.raises(ValueError) as exc_info:
                await llm_service.process_command("Deploy my app")

            assert "Failed to process command" in str(exc_info.value)
            assert "API rate limit exceeded" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_process_command_invalid_json_response(self, llm_service):
        """Test error handling when LLM returns invalid JSON."""
        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = "This is not valid JSON"

            with pytest.raises(ValueError) as exc_info:
                await llm_service.process_command("Deploy my app")

            assert "Failed to process command" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_process_command_missing_required_fields(self, llm_service):
        """Test error handling when LLM response is missing required fields."""
        mock_response = json.dumps({
            "app_type": "nodejs",
            # Missing target_services and configuration
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            with pytest.raises(ValueError):
                await llm_service.process_command("Deploy my app")

    @pytest.mark.asyncio
    async def test_process_command_invalid_app_type(self, llm_service):
        """Test error handling when LLM returns invalid app_type."""
        mock_response = json.dumps({
            "app_type": "invalid_type",
            "target_services": ["ec2"],
            "configuration": {}
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            with pytest.raises(ValueError):
                await llm_service.process_command("Deploy my app")

    @pytest.mark.asyncio
    async def test_process_command_empty_command(self, llm_service):
        """Test handling of empty command string."""
        mock_response = json.dumps({
            "app_type": "nodejs",
            "target_services": [],
            "configuration": {},
            "is_ambiguous": True,
            "clarification_needed": "Please provide more details about what you want to deploy"
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command("")

            assert intent.is_ambiguous is True
            assert intent.clarification_needed is not None

    @pytest.mark.asyncio
    async def test_process_command_complex_configuration(self, llm_service):
        """Test intent extraction with complex configuration requirements."""
        mock_response = json.dumps({
            "app_type": "nodejs",
            "target_services": ["ec2", "rds", "s3", "cloudfront", "route53"],
            "configuration": {
                "region": "us-east-1",
                "instance_type": "t3.medium",
                "database": "postgresql",
                "database_size": "db.t3.small",
                "storage": "100GB",
                "cdn_enabled": True,
                "custom_domain": "api.example.com",
                "ssl_certificate": "auto"
            },
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            intent = await llm_service.process_command(
                "Deploy Node.js API with PostgreSQL, S3 storage, CloudFront CDN, and custom domain"
            )

            assert len(intent.target_services) == 5
            assert intent.configuration["cdn_enabled"] is True
            assert intent.configuration["custom_domain"] == "api.example.com"

    @pytest.mark.asyncio
    async def test_process_command_uses_cache_when_available(self, llm_service):
        """Test that process_command uses cache service when available."""
        # Create mock cache service
        mock_cache = MagicMock()
        mock_cache.get_cached_llm_response = AsyncMock(return_value=None)
        mock_cache.cache_llm_response = AsyncMock()
        
        llm_service.cache_service = mock_cache

        mock_response = json.dumps({
            "app_type": "nodejs",
            "target_services": ["ec2"],
            "configuration": {"region": "us-east-1"},
            "is_ambiguous": False,
            "clarification_needed": None
        })

        with patch.object(llm_service, '_call_claude', new_callable=AsyncMock) as mock_claude:
            mock_claude.return_value = mock_response

            await llm_service.process_command("Deploy Node.js app")

            # Verify cache was checked
            assert mock_cache.get_cached_llm_response.called
            # Verify response was cached
            assert mock_cache.cache_llm_response.called


class TestGenerateDeploymentSpec:
    """Test suite for LLMService.generate_deployment_spec() method."""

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
    def sample_intent_nodejs(self):
        """Sample Intent for Node.js application."""
        return Intent(
            app_type=AppType.NODEJS,
            target_services=["ec2", "rds"],
            configuration={
                "region": "us-east-1",
                "instance_type": "t2.micro",
                "database": "postgresql"
            }
        )

    @pytest.fixture
    def sample_intent_python(self):
        """Sample Intent for Python serverless application."""
        return Intent(
            app_type=AppType.PYTHON,
            target_services=["lambda", "s3"],
            configuration={
                "region": "us-west-2",
                "runtime": "python3.11"
            }
        )

    @pytest.fixture
    def sample_intent_docker(self):
        """Sample Intent for Docker container application."""
        return Intent(
            app_type=AppType.DOCKER,
            target_services=["ecs", "ecr"],
            configuration={
                "region": "us-east-1",
                "container_port": 8080
            }
        )

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_nodejs(self, llm_service, sample_intent_nodejs):
        """Test deployment specification generation for Node.js application."""
        mock_response = json.dumps({
            "resources": [
                {
                    "type": "ec2",
                    "name": "nodejs-app-server",
                    "instance_type": "t2.micro",
                    "ami": "ami-0c55b159cbfafe1f0",
                    "security_groups": ["nodejs-app-sg"]
                },
                {
                    "type": "rds",
                    "name": "nodejs-app-db",
                    "engine": "postgresql",
                    "instance_class": "db.t3.micro",
                    "allocated_storage": 20
                }
            ],
            "security_config": {
                "iam_roles": [
                    {
                        "name": "nodejs-app-role",
                        "policies": ["AmazonEC2ReadOnlyAccess"]
                    }
                ],
                "security_groups": [
                    {
                        "name": "nodejs-app-sg",
                        "ingress_rules": [
                            {"port": 80, "protocol": "tcp", "cidr": "0.0.0.0/0"},
                            {"port": 443, "protocol": "tcp", "cidr": "0.0.0.0/0"}
                        ]
                    }
                ]
            },
            "monitoring_config": {
                "cloudwatch_alarms": [
                    {
                        "name": "high-cpu",
                        "metric": "CPUUtilization",
                        "threshold": 80
                    }
                ],
                "log_groups": ["/aws/ec2/nodejs-app"]
            },
            "estimated_cost": 45.50
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(sample_intent_nodejs)

            # Verify DeploymentSpecification structure
            assert spec.intent == sample_intent_nodejs
            assert len(spec.resources) == 2
            assert spec.resources[0]["type"] == "ec2"
            assert spec.resources[1]["type"] == "rds"
            
            # Verify security configuration
            assert "iam_roles" in spec.security_config
            assert "security_groups" in spec.security_config
            assert len(spec.security_config["iam_roles"]) == 1
            
            # Verify monitoring configuration
            assert "cloudwatch_alarms" in spec.monitoring_config
            assert "log_groups" in spec.monitoring_config
            
            # Verify cost estimate
            assert spec.estimated_cost == 45.50

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_python_serverless(self, llm_service, sample_intent_python):
        """Test deployment specification generation for Python serverless application."""
        mock_response = json.dumps({
            "resources": [
                {
                    "type": "lambda",
                    "name": "python-function",
                    "runtime": "python3.11",
                    "memory": 256,
                    "timeout": 30
                },
                {
                    "type": "s3",
                    "name": "python-function-bucket",
                    "versioning": True
                }
            ],
            "security_config": {
                "iam_roles": [
                    {
                        "name": "lambda-execution-role",
                        "policies": ["AWSLambdaBasicExecutionRole", "AmazonS3ReadOnlyAccess"]
                    }
                ],
                "security_groups": []
            },
            "monitoring_config": {
                "cloudwatch_alarms": [
                    {
                        "name": "lambda-errors",
                        "metric": "Errors",
                        "threshold": 5
                    }
                ],
                "log_groups": ["/aws/lambda/python-function"]
            },
            "estimated_cost": 12.00
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(sample_intent_python)

            assert spec.intent == sample_intent_python
            assert len(spec.resources) == 2
            assert spec.resources[0]["type"] == "lambda"
            assert spec.resources[0]["runtime"] == "python3.11"
            assert spec.resources[1]["type"] == "s3"
            assert spec.estimated_cost == 12.00

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_docker(self, llm_service, sample_intent_docker):
        """Test deployment specification generation for Docker container application."""
        mock_response = json.dumps({
            "resources": [
                {
                    "type": "ecs_cluster",
                    "name": "docker-app-cluster"
                },
                {
                    "type": "ecs_service",
                    "name": "docker-app-service",
                    "desired_count": 2,
                    "container_port": 8080
                },
                {
                    "type": "ecr",
                    "name": "docker-app-repo"
                }
            ],
            "security_config": {
                "iam_roles": [
                    {
                        "name": "ecs-task-execution-role",
                        "policies": ["AmazonECSTaskExecutionRolePolicy"]
                    }
                ],
                "security_groups": [
                    {
                        "name": "ecs-service-sg",
                        "ingress_rules": [
                            {"port": 8080, "protocol": "tcp", "cidr": "0.0.0.0/0"}
                        ]
                    }
                ]
            },
            "monitoring_config": {
                "cloudwatch_alarms": [
                    {
                        "name": "ecs-cpu-high",
                        "metric": "CPUUtilization",
                        "threshold": 75
                    }
                ],
                "log_groups": ["/ecs/docker-app"]
            },
            "estimated_cost": 65.00
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(sample_intent_docker)

            assert spec.intent == sample_intent_docker
            assert len(spec.resources) == 3
            assert spec.resources[0]["type"] == "ecs_cluster"
            assert spec.resources[1]["desired_count"] == 2
            assert spec.estimated_cost == 65.00

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_java(self, llm_service):
        """Test deployment specification generation for Java application."""
        intent = Intent(
            app_type=AppType.JAVA,
            target_services=["ec2", "rds", "s3"],
            configuration={
                "region": "eu-west-1",
                "instance_type": "t3.medium",
                "java_version": "17"
            }
        )

        mock_response = json.dumps({
            "resources": [
                {
                    "type": "ec2",
                    "name": "java-app-server",
                    "instance_type": "t3.medium",
                    "ami": "ami-java-17"
                },
                {
                    "type": "rds",
                    "name": "java-app-db",
                    "engine": "mysql",
                    "instance_class": "db.t3.small"
                },
                {
                    "type": "s3",
                    "name": "java-app-assets"
                }
            ],
            "security_config": {
                "iam_roles": [
                    {
                        "name": "java-app-role",
                        "policies": ["AmazonS3FullAccess"]
                    }
                ],
                "security_groups": [
                    {
                        "name": "java-app-sg",
                        "ingress_rules": [
                            {"port": 8080, "protocol": "tcp", "cidr": "0.0.0.0/0"}
                        ]
                    }
                ]
            },
            "monitoring_config": {
                "cloudwatch_alarms": [
                    {
                        "name": "java-app-health",
                        "metric": "HealthCheckStatus",
                        "threshold": 1
                    }
                ],
                "log_groups": ["/aws/ec2/java-app"]
            },
            "estimated_cost": 85.00
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(intent)

            assert spec.intent.app_type == AppType.JAVA
            assert len(spec.resources) == 3
            assert spec.resources[0]["instance_type"] == "t3.medium"

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_static_website(self, llm_service):
        """Test deployment specification generation for static website."""
        intent = Intent(
            app_type=AppType.STATIC,
            target_services=["s3", "cloudfront"],
            configuration={
                "region": "us-east-1",
                "custom_domain": "example.com"
            }
        )

        mock_response = json.dumps({
            "resources": [
                {
                    "type": "s3",
                    "name": "static-website-bucket",
                    "website_hosting": True
                },
                {
                    "type": "cloudfront",
                    "name": "static-website-cdn",
                    "origin": "static-website-bucket.s3.amazonaws.com"
                }
            ],
            "security_config": {
                "iam_roles": [],
                "security_groups": [],
                "bucket_policies": [
                    {
                        "bucket": "static-website-bucket",
                        "policy": "public-read"
                    }
                ]
            },
            "monitoring_config": {
                "cloudwatch_alarms": [],
                "log_groups": []
            },
            "estimated_cost": 5.00
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(intent)

            assert spec.intent.app_type == AppType.STATIC
            assert len(spec.resources) == 2
            assert spec.resources[0]["website_hosting"] is True
            assert spec.estimated_cost == 5.00

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_serverless(self, llm_service):
        """Test deployment specification generation for serverless application."""
        intent = Intent(
            app_type=AppType.SERVERLESS,
            target_services=["lambda", "api_gateway", "dynamodb"],
            configuration={
                "region": "us-east-1",
                "runtime": "nodejs18.x"
            }
        )

        mock_response = json.dumps({
            "resources": [
                {
                    "type": "lambda",
                    "name": "api-handler",
                    "runtime": "nodejs18.x",
                    "memory": 512
                },
                {
                    "type": "api_gateway",
                    "name": "api",
                    "stage": "prod"
                },
                {
                    "type": "dynamodb",
                    "name": "api-data",
                    "billing_mode": "PAY_PER_REQUEST"
                }
            ],
            "security_config": {
                "iam_roles": [
                    {
                        "name": "lambda-api-role",
                        "policies": ["AWSLambdaBasicExecutionRole", "AmazonDynamoDBFullAccess"]
                    }
                ],
                "security_groups": []
            },
            "monitoring_config": {
                "cloudwatch_alarms": [
                    {
                        "name": "api-throttles",
                        "metric": "Throttles",
                        "threshold": 10
                    }
                ],
                "log_groups": ["/aws/lambda/api-handler", "/aws/apigateway/api"]
            },
            "estimated_cost": 25.00
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(intent)

            assert spec.intent.app_type == AppType.SERVERLESS
            assert len(spec.resources) == 3
            assert spec.resources[2]["billing_mode"] == "PAY_PER_REQUEST"

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_with_defaults(self, llm_service):
        """Test that deployment specification includes default values for unspecified options."""
        intent = Intent(
            app_type=AppType.NODEJS,
            target_services=["ec2"],
            configuration={"region": "us-east-1"}  # Minimal configuration
        )

        mock_response = json.dumps({
            "resources": [
                {
                    "type": "ec2",
                    "name": "nodejs-app-server",
                    "instance_type": "t2.micro",  # Default value
                    "ami": "ami-default",
                    "security_groups": ["default-sg"]
                }
            ],
            "security_config": {
                "iam_roles": [
                    {
                        "name": "default-ec2-role",
                        "policies": ["AmazonEC2ReadOnlyAccess"]  # Default policy
                    }
                ],
                "security_groups": [
                    {
                        "name": "default-sg",
                        "ingress_rules": [
                            {"port": 80, "protocol": "tcp", "cidr": "0.0.0.0/0"}  # Default rule
                        ]
                    }
                ]
            },
            "monitoring_config": {
                "cloudwatch_alarms": [
                    {
                        "name": "default-cpu-alarm",
                        "metric": "CPUUtilization",
                        "threshold": 80  # Default threshold
                    }
                ],
                "log_groups": ["/aws/ec2/nodejs-app"]
            },
            "estimated_cost": 30.00
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(intent)

            # Verify defaults were applied
            assert spec.resources[0]["instance_type"] == "t2.micro"
            assert spec.security_config["iam_roles"][0]["policies"] == ["AmazonEC2ReadOnlyAccess"]
            assert spec.monitoring_config["cloudwatch_alarms"][0]["threshold"] == 80

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_without_cost_estimate(self, llm_service, sample_intent_nodejs):
        """Test deployment specification generation when cost estimate is not provided."""
        mock_response = json.dumps({
            "resources": [
                {
                    "type": "ec2",
                    "name": "nodejs-app-server",
                    "instance_type": "t2.micro"
                }
            ],
            "security_config": {
                "iam_roles": [],
                "security_groups": []
            },
            "monitoring_config": {
                "cloudwatch_alarms": [],
                "log_groups": []
            }
            # No estimated_cost field
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(sample_intent_nodejs)

            assert spec.estimated_cost is None

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_llm_failure(self, llm_service, sample_intent_nodejs):
        """Test error handling when LLM fails to generate specification."""
        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.side_effect = Exception("API timeout")

            with pytest.raises(ValueError) as exc_info:
                await llm_service.generate_deployment_spec(sample_intent_nodejs)

            assert "Failed to generate deployment specification" in str(exc_info.value)
            assert "API timeout" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_invalid_json(self, llm_service, sample_intent_nodejs):
        """Test error handling when LLM returns invalid JSON."""
        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = "This is not valid JSON"

            with pytest.raises(ValueError) as exc_info:
                await llm_service.generate_deployment_spec(sample_intent_nodejs)

            assert "Failed to generate deployment specification" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_missing_required_fields(self, llm_service, sample_intent_nodejs):
        """Test error handling when LLM response is missing required fields."""
        mock_response = json.dumps({
            "resources": [],
            # Missing security_config and monitoring_config
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            with pytest.raises(ValueError):
                await llm_service.generate_deployment_spec(sample_intent_nodejs)

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_complex_multi_service(self, llm_service):
        """Test deployment specification generation for complex multi-service application."""
        intent = Intent(
            app_type=AppType.NODEJS,
            target_services=["ec2", "rds", "s3", "cloudfront", "route53", "elasticache"],
            configuration={
                "region": "us-east-1",
                "instance_type": "t3.medium",
                "database": "postgresql",
                "cache": "redis",
                "cdn_enabled": True,
                "custom_domain": "api.example.com"
            }
        )

        mock_response = json.dumps({
            "resources": [
                {"type": "ec2", "name": "app-server", "instance_type": "t3.medium"},
                {"type": "rds", "name": "app-db", "engine": "postgresql"},
                {"type": "s3", "name": "app-storage"},
                {"type": "cloudfront", "name": "app-cdn"},
                {"type": "route53", "name": "app-dns", "domain": "api.example.com"},
                {"type": "elasticache", "name": "app-cache", "engine": "redis"}
            ],
            "security_config": {
                "iam_roles": [
                    {"name": "app-role", "policies": ["AmazonS3FullAccess", "AmazonElastiCacheFullAccess"]}
                ],
                "security_groups": [
                    {
                        "name": "app-sg",
                        "ingress_rules": [
                            {"port": 80, "protocol": "tcp", "cidr": "0.0.0.0/0"},
                            {"port": 443, "protocol": "tcp", "cidr": "0.0.0.0/0"}
                        ]
                    },
                    {
                        "name": "cache-sg",
                        "ingress_rules": [
                            {"port": 6379, "protocol": "tcp", "source_sg": "app-sg"}
                        ]
                    }
                ]
            },
            "monitoring_config": {
                "cloudwatch_alarms": [
                    {"name": "cpu-high", "metric": "CPUUtilization", "threshold": 80},
                    {"name": "db-connections", "metric": "DatabaseConnections", "threshold": 100},
                    {"name": "cache-evictions", "metric": "Evictions", "threshold": 1000}
                ],
                "log_groups": ["/aws/ec2/app", "/aws/rds/app-db"]
            },
            "estimated_cost": 250.00
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            spec = await llm_service.generate_deployment_spec(intent)

            assert len(spec.resources) == 6
            assert len(spec.security_config["security_groups"]) == 2
            assert len(spec.monitoring_config["cloudwatch_alarms"]) == 3
            assert spec.estimated_cost == 250.00

    @pytest.mark.asyncio
    async def test_generate_deployment_spec_prompt_includes_intent(self, llm_service, sample_intent_nodejs):
        """Test that the prompt sent to LLM includes the intent details."""
        mock_response = json.dumps({
            "resources": [],
            "security_config": {"iam_roles": [], "security_groups": []},
            "monitoring_config": {"cloudwatch_alarms": [], "log_groups": []}
        })

        with patch.object(llm_service, '_call_llm', new_callable=AsyncMock) as mock_call:
            mock_call.return_value = mock_response

            await llm_service.generate_deployment_spec(sample_intent_nodejs)

            # Verify the prompt includes intent information
            call_args = mock_call.call_args[0][0]
            assert "nodejs" in call_args.lower()
            assert "ec2" in call_args.lower()
            assert "rds" in call_args.lower()
            assert "us-east-1" in call_args.lower()
