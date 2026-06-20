"""
Tests for AIPromptBuilder._determine_aws_service method.

This test suite validates that the AWS service determination logic
correctly maps application characteristics to appropriate AWS services.
"""

import pytest
from api.core.services.ai_prompt_builder import AIPromptBuilder


class TestDetermineAwsService:
    """Test suite for _determine_aws_service method."""

    def test_static_site_returns_s3_cloudfront(self):
        """Static sites should recommend S3 + CloudFront."""
        characteristics = {
            'isStatic': True,
            'hasApiRoutes': False,
            'hasDatabase': False,
            'isServerless': False,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 's3-cloudfront'

    def test_serverless_without_database_returns_lambda(self):
        """Serverless apps without database should recommend Lambda."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': False,
            'isServerless': True,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'lambda'

    def test_serverless_with_database_fallback_returns_ecs(self):
        """Serverless apps WITH database fallback to ECS when no AI recommendation."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': True,
            'isServerless': True,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs'

    def test_containerized_without_database_returns_ecs(self):
        """Containerized apps without database should recommend ECS."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': False,
            'isServerless': False,
            'isContainerized': True
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs'

    def test_containerized_with_database_returns_ecs_rds(self):
        """Containerized apps with database should recommend ECS + RDS."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': True,
            'isServerless': False,
            'isContainerized': True
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs-rds'

    def test_app_with_database_fallback_returns_ecs(self):
        """Apps with database fallback to ECS when no AI recommendation."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': True,
            'isServerless': False,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs'

    def test_default_fallback_returns_ecs(self):
        """Default fallback should recommend ECS (not EC2)."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': False,
            'isServerless': False,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs'

    def test_static_takes_priority_over_other_characteristics(self):
        """Static characteristic should take priority over others."""
        # Even if other characteristics are true, static should win
        characteristics = {
            'isStatic': True,
            'hasApiRoutes': True,  # Shouldn't happen but testing priority
            'hasDatabase': True,   # Shouldn't happen but testing priority
            'isServerless': False,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 's3-cloudfront'

    def test_serverless_priority_over_containerized(self):
        """Serverless without DB should take priority over containerized."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': False,
            'isServerless': True,
            'isContainerized': True
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'lambda'

    def test_containerized_priority_over_database(self):
        """Containerized should take priority over plain database."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': True,
            'hasDatabase': True,
            'isServerless': False,
            'isContainerized': True
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs-rds'

    def test_empty_characteristics_returns_ecs(self):
        """Empty characteristics should default to ECS."""
        characteristics = {}
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs'

    def test_all_false_characteristics_returns_ecs(self):
        """All false characteristics should default to ECS."""
        characteristics = {
            'isStatic': False,
            'hasApiRoutes': False,
            'hasDatabase': False,
            'isServerless': False,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ecs'


class TestDetermineAwsServiceEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_missing_keys_handled_gracefully(self):
        """Missing keys should be handled with defaults."""
        characteristics = {
            'isStatic': True
            # Other keys missing
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 's3-cloudfront'

    def test_none_values_treated_as_false(self):
        """None values should be treated as False."""
        characteristics = {
            'isStatic': None,
            'hasApiRoutes': None,
            'hasDatabase': None,
            'isServerless': None,
            'isContainerized': None
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 'ec2'

    def test_truthy_values_work(self):
        """Truthy values (not just True) should work."""
        characteristics = {
            'isStatic': 1,  # Truthy
            'hasApiRoutes': False,
            'hasDatabase': False,
            'isServerless': False,
            'isContainerized': False
        }
        result = AIPromptBuilder._determine_aws_service(characteristics)
        assert result == 's3-cloudfront'


class TestDetermineAwsServiceIntegration:
    """Integration tests with _extract_app_characteristics."""

    def test_static_react_portfolio(self):
        """Static React portfolio should recommend S3 + CloudFront."""
        component = {
            'type': 'frontend',
            'framework': 'React',
            'database': None,
            'buildCommand': 'npm run build'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 's3-cloudfront'

    def test_nextjs_ssr_portfolio_defaults_to_ecs(self):
        """Plain Next.js SSR portfolio should default to ECS (not EC2)."""
        component = {
            'type': 'frontend',
            'framework': 'next.js',
            'database': None,
            'buildCommand': 'npm run build'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs'

    def test_nextjs_static_export_portfolio(self):
        """Next.js portfolio with static export recommendation should recommend S3 + CloudFront."""
        component = {
            'type': 'frontend',
            'framework': 'next.js',
            'database': None,
            'buildCommand': 'npm run build',
            'recommendedDeploymentType': 'static_site'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 's3-cloudfront'

    def test_serverless_lambda_function(self):
        """Serverless Lambda function should recommend Lambda."""
        component = {
            'type': 'backend',
            'framework': 'aws-lambda',
            'database': None,
            'buildCommand': 'npm run build'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'lambda'

    def test_containerized_microservice(self):
        """Containerized microservice should recommend ECS."""
        component = {
            'type': 'backend',
            'framework': 'express',
            'database': None,
            'buildCommand': 'docker build -t app .'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs'

    def test_fullstack_app_with_database_fallback_returns_ecs(self):
        """Full-stack app with database fallback to ECS (EC2/RDS are not defaults)."""
        component = {
            'type': 'fullstack',
            'framework': 'next.js',
            'database': 'PostgreSQL',
            'buildCommand': 'npm run build'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs'

    def test_containerized_app_with_database(self):
        """Containerized app with database should recommend ECS + RDS."""
        component = {
            'type': 'backend',
            'framework': 'express',
            'database': 'PostgreSQL',
            'buildCommand': 'docker build -t app .'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs-rds'

    def test_simple_backend_api_returns_ecs(self):
        """Simple backend API should default to ECS (not EC2)."""
        component = {
            'type': 'backend',
            'framework': 'express',
            'database': None,
            'buildCommand': 'npm run build'
        }
        characteristics = AIPromptBuilder._extract_app_characteristics(component)
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs'

    def test_recommended_deployment_type_static_site(self):
        """Test that recommendedDeploymentType='static_site' resolves to s3-cloudfront."""
        characteristics = {
            'recommendedDeploymentType': 'static_site',
            'isStatic': False  # Normally wouldn't be static, but override wins
        }
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 's3-cloudfront'

    def test_recommended_deployment_type_ecs_app(self):
        """Test that recommendedDeploymentType='ecs_app' resolves to ecs."""
        characteristics = {
            'recommendedDeploymentType': 'ecs_app',
            'isStatic': True  # Normally would be static, but override wins
        }
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs'

    def test_recommended_deployment_type_ecs_with_db(self):
        """Test that recommendedDeploymentType='ecs_with_db' resolves to ecs (guardrail maps any ecs variant)."""
        characteristics = {
            'recommendedDeploymentType': 'ecs_with_db',
            'isStatic': True
        }
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs'

    def test_recommended_deployment_type_lambda_api(self):
        """Test that recommendedDeploymentType='lambda_api' resolves to lambda."""
        characteristics = {
            'recommendedDeploymentType': 'lambda_api',
            'isStatic': False
        }
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'lambda'

    def test_recommended_deployment_type_ecs_app(self):
        """Test that recommendedDeploymentType='ecs_app' resolves to ecs."""
        characteristics = {
            'recommendedDeploymentType': 'ecs_app',
            'isStatic': True
        }
        service = AIPromptBuilder._determine_aws_service(characteristics)
        assert service == 'ecs'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
