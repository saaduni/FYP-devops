"""
Test to verify that component selection properly filters analysis to only the selected component.
"""
import pytest
from core.services.ai_prompt_builder import AIPromptBuilder


def test_selected_component_filters_ai_summary():
    """
    Test that when a component is selected from a monorepo,
    the AI summary is filtered to only show that component's information.
    """
    # Simulate a v3.0 analysis with multiple components
    code_analysis = {
        'isDeployable': True,
        'requiresUserChoice': True,
        'deployableComponents': [
            {
                'id': 'client-nextjs',
                'name': 'Next.js Frontend',
                'framework': 'Next.js',
                'type': 'frontend',
                'path': 'client/',
                'buildCommand': 'npm run build',
                'startCommand': 'npm start',
                'port': 3000,
                'database': None
            },
            {
                'id': 'backend-express',
                'name': 'Express.js Backend',
                'framework': 'Express.js',
                'type': 'backend',
                'path': 'backend/',
                'buildCommand': 'npm run build',
                'startCommand': 'npm start',
                'port': 5000,
                'database': 'MongoDB'
            }
        ],
        'aiSummary': 'This is a fullstack Twitter clone application with Next.js frontend and Express.js backend using MongoDB.',
        'aiRecommendations': [
            'Deploy Next.js frontend to AWS S3 + CloudFront for $5-10/month with global CDN and edge caching.',
            'Run Express.js backend on AWS ECS Fargate with 2 vCPU, 4GB RAM for $15-30/month with auto-scaling.',
            'Deploy MongoDB database on AWS DocumentDB (MongoDB-compatible) db.t3.medium for $50/month with 3-node cluster.'
        ],
        'securityNotes': [
            'Ensure JWT_SECRET and Cloudinary credentials are stored in AWS Secrets Manager, not in .env files.'
        ],
        'estimatedComplexity': 'moderate'
    }
    
    # Build prompt for selected frontend component
    prompt = AIPromptBuilder._build_v3_prompt(code_analysis, 'client-nextjs')
    
    # Verify the prompt focuses on frontend only
    assert 'Next.js Frontend' in prompt or 'Next.js' in prompt
    assert 'frontend' in prompt.lower()
    
    # Verify it doesn't mention the full repository summary
    assert 'Twitter clone application with Next.js frontend and Express.js backend' not in prompt
    
    # Verify it doesn't mention backend-specific recommendations
    assert 'Express.js backend' not in prompt
    assert 'ECS Fargate' not in prompt or 'backend' not in prompt.lower()
    
    # Verify it mentions S3+CloudFront (appropriate for frontend)
    assert 'S3' in prompt or 'CloudFront' in prompt or 'static' in prompt.lower()
    
    # Verify component scope is clearly stated
    assert 'ONLY' in prompt or 'exclusively' in prompt.lower()
    
    print("✓ Component selection properly filters AI summary")


def test_selected_backend_component_filters_correctly():
    """
    Test that selecting backend component shows only backend-relevant information.
    """
    code_analysis = {
        'isDeployable': True,
        'requiresUserChoice': True,
        'deployableComponents': [
            {
                'id': 'client-nextjs',
                'name': 'Next.js Frontend',
                'framework': 'Next.js',
                'type': 'frontend',
                'path': 'client/',
                'buildCommand': 'npm run build',
                'startCommand': 'npm start',
                'port': 3000,
                'database': None
            },
            {
                'id': 'backend-express',
                'name': 'Express.js Backend',
                'framework': 'Express.js',
                'type': 'backend',
                'path': 'backend/',
                'buildCommand': 'npm run build',
                'startCommand': 'npm start',
                'port': 5000,
                'database': 'MongoDB'
            }
        ],
        'aiSummary': 'This is a fullstack Twitter clone application with Next.js frontend and Express.js backend using MongoDB.',
        'aiRecommendations': [
            'Deploy Next.js frontend to AWS S3 + CloudFront for $5-10/month with global CDN and edge caching.',
            'Run Express.js backend on AWS ECS Fargate with 2 vCPU, 4GB RAM for $15-30/month with auto-scaling.',
            'Deploy MongoDB database on AWS DocumentDB (MongoDB-compatible) db.t3.medium for $50/month with 3-node cluster.'
        ],
        'securityNotes': [],
        'estimatedComplexity': 'moderate'
    }
    
    # Build prompt for selected backend component
    prompt = AIPromptBuilder._build_v3_prompt(code_analysis, 'backend-express')
    
    # Verify the prompt focuses on backend only
    assert 'Express' in prompt or 'backend' in prompt.lower()
    
    # Verify it doesn't mention the full repository summary
    assert 'Twitter clone application with Next.js frontend and Express.js backend' not in prompt
    
    # Verify it doesn't mention frontend-specific recommendations
    assert 'Next.js frontend' not in prompt
    
    # Verify it mentions database (relevant for backend)
    assert 'MongoDB' in prompt or 'database' in prompt.lower()
    
    # Verify component scope is clearly stated
    assert 'ONLY' in prompt or 'exclusively' in prompt.lower()
    
    print("✓ Backend component selection properly filters AI summary")


if __name__ == '__main__':
    test_selected_component_filters_ai_summary()
    test_selected_backend_component_filters_correctly()
    print("\n✅ All component selection filtering tests passed!")
