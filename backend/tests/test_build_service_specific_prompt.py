"""
Test for Task 2.3: _build_service_specific_prompt helper method
"""
import pytest
from backend.api.core.services.ai_prompt_builder import AIPromptBuilder


class TestBuildServiceSpecificPrompt:
    """Test the _build_service_specific_prompt method"""

    def test_s3_cloudfront_prompt(self):
        """Test S3+CloudFront prompt generation for static sites"""
        component = {
            'framework': 'Next.js',
            'type': 'frontend',
            'database': None
        }
        
        prompt = AIPromptBuilder._build_service_specific_prompt('s3-cloudfront', component)
        
        # Verify key elements are present
        assert 'AWS S3' in prompt
        assert 'CloudFront' in prompt
        assert '$5-10/month' in prompt
        assert 'static' in prompt.lower()
        assert 'DO NOT recommend EC2' in prompt
        assert 'Next.js' in prompt

    def test_lambda_prompt(self):
        """Test Lambda prompt generation for serverless apps"""
        component = {
            'framework': 'AWS Lambda',
            'type': 'backend',
            'database': None
        }
        
        prompt = AIPromptBuilder._build_service_specific_prompt('lambda', component)
        
        # Verify key elements are present
        assert 'AWS Lambda' in prompt
        assert 'serverless' in prompt.lower()
        assert '$5-15/month' in prompt
        assert 'API Gateway' in prompt
        assert 'AWS Lambda' in prompt

    def test_ecs_prompt(self):
        """Test ECS prompt generation for containerized apps"""
        component = {
            'framework': 'Docker',
            'type': 'fullstack',
            'database': None
        }
        
        prompt = AIPromptBuilder._build_service_specific_prompt('ecs', component)
        
        # Verify key elements are present
        assert 'ECS Fargate' in prompt
        assert '$40-60/month' in prompt
        assert 'container' in prompt.lower()
        assert 'Application Load Balancer' in prompt
        assert '0.5 vCPU, 1GB RAM' in prompt

    def test_ec2_prompt(self):
        """Test EC2 prompt generation for standard apps"""
        component = {
            'framework': 'Node.js',
            'type': 'backend',
            'database': None
        }
        
        prompt = AIPromptBuilder._build_service_specific_prompt('ec2', component)
        
        # Verify key elements are present
        assert 'EC2 t3.micro' in prompt
        assert '$10-15/month' in prompt
        assert '1 vCPU, 1GB RAM' in prompt
        assert 'Node.js' in prompt

    def test_ec2_rds_prompt_postgres(self):
        """Test EC2+RDS prompt generation with PostgreSQL"""
        component = {
            'framework': 'Django',
            'type': 'fullstack',
            'database': 'PostgreSQL 14'
        }
        
        prompt = AIPromptBuilder._build_service_specific_prompt('ec2-rds', component)
        
        # Verify key elements are present
        assert 'EC2 t3.micro' in prompt
        assert 'RDS' in prompt
        assert 'PostgreSQL' in prompt
        assert '$25-40/month' in prompt
        assert 'Django' in prompt

    def test_ec2_rds_prompt_mysql(self):
        """Test EC2+RDS prompt generation with MySQL"""
        component = {
            'framework': 'Express.js',
            'type': 'backend',
            'database': 'MySQL 8.0'
        }
        
        prompt = AIPromptBuilder._build_service_specific_prompt('ec2-rds', component)
        
        # Verify key elements are present
        assert 'EC2 t3.micro' in prompt
        assert 'RDS' in prompt
        assert 'MySQL' in prompt
        assert '$25-40/month' in prompt

    def test_ecs_rds_prompt(self):
        """Test ECS+RDS prompt generation for containerized apps with database"""
        component = {
            'framework': 'Docker + Node.js',
            'type': 'fullstack',
            'database': 'PostgreSQL 14'
        }
        
        prompt = AIPromptBuilder._build_service_specific_prompt('ecs-rds', component)
        
        # Verify key elements are present
        assert 'ECS Fargate' in prompt
        assert 'RDS' in prompt
        assert 'PostgreSQL' in prompt
        assert '$55-80/month' in prompt
        assert 'container' in prompt.lower()

    def test_all_service_types_return_non_empty_strings(self):
        """Test that all service types return non-empty prompts"""
        component = {
            'framework': 'Test Framework',
            'type': 'backend',
            'database': 'PostgreSQL'
        }
        
        service_types = ['s3-cloudfront', 'lambda', 'ecs', 'ec2', 'ec2-rds', 'ecs-rds']
        
        for service_type in service_types:
            prompt = AIPromptBuilder._build_service_specific_prompt(service_type, component)
            assert prompt is not None
            assert len(prompt) > 100  # Should be substantial content
            assert 'AWS' in prompt  # Should mention AWS

    def test_prompt_includes_cost_estimates(self):
        """Test that all prompts include cost estimates"""
        component = {
            'framework': 'Test',
            'type': 'backend',
            'database': None
        }
        
        service_types = ['s3-cloudfront', 'lambda', 'ecs', 'ec2', 'ec2-rds', 'ecs-rds']
        
        for service_type in service_types:
            prompt = AIPromptBuilder._build_service_specific_prompt(service_type, component)
            assert 'Cost:' in prompt or 'month' in prompt.lower()
            assert '$' in prompt  # Should have dollar amounts

    def test_prompt_includes_deployment_steps(self):
        """Test that all prompts include deployment steps"""
        component = {
            'framework': 'Test',
            'type': 'backend',
            'database': None
        }
        
        service_types = ['s3-cloudfront', 'lambda', 'ecs', 'ec2', 'ec2-rds', 'ecs-rds']
        
        for service_type in service_types:
            prompt = AIPromptBuilder._build_service_specific_prompt(service_type, component)
            assert 'Deployment Steps:' in prompt or 'Steps:' in prompt


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
