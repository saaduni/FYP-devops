"""
Tests for _extract_app_characteristics helper method in AIPromptBuilder.
Task 2.1 - AI Deployment Recommendation Context Fix
"""

import pytest
from backend.api.core.services.ai_prompt_builder import AIPromptBuilder


class TestExtractAppCharacteristics:
    """Test the _extract_app_characteristics method."""
    
    def test_static_frontend_no_database_no_api(self):
        """Test static site detection: non-SSR frontend with no database and no API."""
        component = {
            'type': 'frontend',
            'framework': 'React',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isStatic'] is True
        assert result['hasApiRoutes'] is False
        assert result['hasDatabase'] is False
        assert result['isServerless'] is False
        assert result['isContainerized'] is False
    
    def test_backend_with_api_routes(self):
        """Test API detection: backend type."""
        component = {
            'type': 'backend',
            'framework': 'Express',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isStatic'] is False
        assert result['hasApiRoutes'] is True
        assert result['hasDatabase'] is False
    
    def test_fullstack_with_api_routes(self):
        """Test API detection: fullstack type."""
        component = {
            'type': 'fullstack',
            'framework': 'Next.js',
            'database': 'PostgreSQL',
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isStatic'] is False
        assert result['hasApiRoutes'] is True
        assert result['hasDatabase'] is True
    
    def test_api_type_with_api_routes(self):
        """Test API detection: api type."""
        component = {
            'type': 'api',
            'framework': 'FastAPI',
            'database': None,
            'buildCommand': 'pip install -r requirements.txt'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isStatic'] is False
        assert result['hasApiRoutes'] is True
        assert result['hasDatabase'] is False
    
    def test_database_detection_with_valid_database(self):
        """Test database detection with valid database string."""
        component = {
            'type': 'backend',
            'framework': 'Django',
            'database': 'PostgreSQL',
            'buildCommand': 'python manage.py migrate'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['hasDatabase'] is True
    
    def test_database_detection_with_none_detected(self):
        """Test database detection with 'None detected' string."""
        component = {
            'type': 'frontend',
            'framework': 'React',
            'database': 'None detected',
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['hasDatabase'] is False
    
    def test_database_detection_with_none_value(self):
        """Test database detection with None value."""
        component = {
            'type': 'frontend',
            'framework': 'Vue',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['hasDatabase'] is False
    
    def test_database_detection_with_empty_string(self):
        """Test database detection with empty string."""
        component = {
            'type': 'frontend',
            'framework': 'Angular',
            'database': '',
            'buildCommand': 'ng build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['hasDatabase'] is False
    
    def test_serverless_aws_lambda_framework(self):
        """Test serverless detection with aws-lambda framework."""
        component = {
            'type': 'backend',
            'framework': 'aws-lambda',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isServerless'] is True
    
    def test_serverless_lambda_framework(self):
        """Test serverless detection with lambda framework."""
        component = {
            'type': 'backend',
            'framework': 'Lambda',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isServerless'] is True
    
    def test_serverless_netlify_functions(self):
        """Test serverless detection with netlify-functions."""
        component = {
            'type': 'backend',
            'framework': 'netlify-functions',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isServerless'] is True
    
    def test_serverless_vercel_functions(self):
        """Test serverless detection with vercel-functions."""
        component = {
            'type': 'backend',
            'framework': 'vercel-functions',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isServerless'] is True
    
    def test_containerized_docker_framework(self):
        """Test containerization detection with docker in framework."""
        component = {
            'type': 'backend',
            'framework': 'Docker',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isContainerized'] is True
    
    def test_containerized_ecs_framework(self):
        """Test containerization detection with ecs in framework."""
        component = {
            'type': 'backend',
            'framework': 'ECS',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isContainerized'] is True
    
    def test_containerized_docker_in_build_command(self):
        """Test containerization detection with docker in build command."""
        component = {
            'type': 'backend',
            'framework': 'Node.js',
            'database': None,
            'buildCommand': 'docker build -t myapp .'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isContainerized'] is True
    
    def test_complex_fullstack_with_database(self):
        """Test complex fullstack app with database."""
        component = {
            'type': 'fullstack',
            'framework': 'Next.js',
            'database': 'PostgreSQL with Prisma ORM',
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isStatic'] is False
        assert result['hasApiRoutes'] is True
        assert result['hasDatabase'] is True
        assert result['isServerless'] is False
        assert result['isContainerized'] is False
    
    def test_static_site_with_static_export(self):
        """Test Next.js static site with explicit static_site recommendation."""
        component = {
            'type': 'frontend',
            'framework': 'Next.js (Static Export)',
            'database': None,
            'buildCommand': 'npm run build && npm run export',
            'recommendedDeploymentType': 'static_site',
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        # SSR framework but explicitly overridden to static_site
        assert result['isStatic'] is True
        assert result['hasApiRoutes'] is False
        assert result['hasDatabase'] is False
    
    def test_case_insensitive_framework_detection(self):
        """Test that framework detection is case-insensitive."""
        component = {
            'type': 'backend',
            'framework': 'AWS-LAMBDA',
            'database': None,
            'buildCommand': 'npm run build'
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        assert result['isServerless'] is True
    
    def test_missing_fields_defaults(self):
        """Test handling of missing fields with defaults."""
        component = {}
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        
        # Should default to frontend type with no special characteristics
        assert result['isStatic'] is True  # frontend with no database/api
        assert result['hasApiRoutes'] is False
        assert result['hasDatabase'] is False
        assert result['isServerless'] is False
        assert result['isContainerized'] is False

    def test_recommended_deployment_type_override_static(self):
        """Test that recommendedDeploymentType='static_site' overrides isStatic to True."""
        component = {
            'type': 'frontend',
            'framework': 'Next.js',
            'recommendedDeploymentType': 'static_site',
            'hasApiRoutes': True  # Normally makes isStatic False
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is True
        assert result['recommendedDeploymentType'] == 'static_site'

    def test_recommended_deployment_type_override_ecs(self):
        """Test that recommendedDeploymentType='ecs_app' overrides isStatic to False."""
        component = {
            'type': 'frontend',
            'framework': 'Next.js',
            'recommendedDeploymentType': 'ecs_app'
            # Normally, no api/dynamic routes/db would make isStatic True
        }
        
        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is False
        assert result['recommendedDeploymentType'] == 'ecs_app'

    # ── New SSR Framework Tests ──────────────────────────────────────

    def test_nextjs_frontend_defaults_to_not_static(self):
        """Next.js frontend should NOT default to static — it's an SSR framework."""
        component = {
            'type': 'frontend',
            'framework': 'Next.js',
            'database': None,
            'buildCommand': 'npm run build',
        }

        result = AIPromptBuilder._extract_app_characteristics(component)

        assert result['isStatic'] is False, (
            "Next.js is an SSR framework and should default to isStatic=False"
        )

    def test_nuxtjs_frontend_defaults_to_not_static(self):
        """Nuxt.js frontend should NOT default to static."""
        component = {
            'type': 'frontend',
            'framework': 'Nuxt.js',
            'database': None,
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is False

    def test_sveltekit_frontend_defaults_to_not_static(self):
        """SvelteKit frontend should NOT default to static."""
        component = {
            'type': 'frontend',
            'framework': 'SvelteKit',
            'database': None,
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is False

    def test_remix_frontend_defaults_to_not_static(self):
        """Remix frontend should NOT default to static."""
        component = {
            'type': 'frontend',
            'framework': 'Remix',
            'database': None,
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is False

    def test_react_frontend_defaults_to_static(self):
        """Plain React (non-SSR) frontend should default to static."""
        component = {
            'type': 'frontend',
            'framework': 'React',
            'database': None,
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is True

    def test_vue_frontend_defaults_to_static(self):
        """Plain Vue.js (non-SSR) frontend should default to static."""
        component = {
            'type': 'frontend',
            'framework': 'Vue.js',
            'database': None,
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is True

    def test_nextjs_with_static_site_recommendation_is_static(self):
        """Next.js with explicit static_site recommendedDeploymentType should be static."""
        component = {
            'type': 'frontend',
            'framework': 'Next.js',
            'database': None,
            'recommendedDeploymentType': 'static_site',
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is True

    def test_nextjs_with_ecs_app_recommendation_is_not_static(self):
        """Next.js with ecs_app recommendedDeploymentType should NOT be static."""
        component = {
            'type': 'frontend',
            'framework': 'Next.js',
            'database': None,
            'recommendedDeploymentType': 'ecs_app',
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is False

    def test_recommended_deployment_field_fallback(self):
        """recommendedDeployment (CodeBuild key) should be read when recommendedDeploymentType is absent."""
        component = {
            'type': 'frontend',
            'framework': 'Next.js',
            'database': None,
            'recommendedDeployment': 'static_site',
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is True
        assert result['recommendedDeploymentType'] == 'static_site'

    def test_recommended_deployment_ecs_field_fallback(self):
        """recommendedDeployment='ecs_app' should force isStatic=False."""
        component = {
            'type': 'frontend',
            'framework': 'React',
            'database': None,
            'recommendedDeployment': 'ecs_app',
        }

        result = AIPromptBuilder._extract_app_characteristics(component)
        assert result['isStatic'] is False
        assert result['recommendedDeploymentType'] == 'ecs_app'


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
