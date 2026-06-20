#!/usr/bin/env python3
"""
Test script to verify buildspec generation with devDependencies.
"""

import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from api.core.services.codebuild_service import CodeBuildService
import boto3

def test_buildspec_generation():
    """Test that buildspec includes devDependencies installation."""
    
    # Create a mock session (won't actually connect to AWS)
    session = boto3.Session(region_name='us-east-1')
    service = CodeBuildService(session=session)
    
    # Test configuration for Next.js with Tailwind v4
    build_config = {
        'framework': 'next.js',
        'build_command': 'npm run build',
        'output_directory': 'out',
        'node_version': '18',
        'ai_buildspec': None  # Test fallback template
    }
    
    buildspec = service._generate_buildspec(build_config)
    
    print("Generated Buildspec:")
    print("=" * 80)
    print(buildspec)
    print("=" * 80)
    
    # Verify it includes devDependencies
    if '--include=dev' in buildspec:
        print("✓ Buildspec correctly includes devDependencies installation")
    else:
        print("✗ Buildspec missing devDependencies installation")
        return False
    
    # Verify it has proper fallback
    if 'npm ci --include=dev || npm install --include=dev' in buildspec:
        print("✓ Buildspec has proper npm ci fallback")
    else:
        print("⚠ Buildspec might not have optimal npm ci fallback")
    
    return True

if __name__ == "__main__":
    success = test_buildspec_generation()
    sys.exit(0 if success else 1)
