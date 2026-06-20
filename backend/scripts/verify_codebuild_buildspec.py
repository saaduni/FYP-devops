"""
Verify CodeBuild project buildspec is correct.
"""

import boto3
import os
import sys

def verify_buildspec():
    """Check if CodeBuild project has the correct buildspec."""
    
    region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    project_name = 'opsynth-repo-analyzer'
    
    # Load expected buildspec from file
    buildspec_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'codebuild',
        'analysis-buildspec.yml'
    )
    
    if not os.path.exists(buildspec_path):
        print(f"✗ Buildspec file not found at {buildspec_path}")
        return False
    
    with open(buildspec_path, 'r', encoding='utf-8') as f:
        expected_buildspec = f.read()
    
    # Get current buildspec from CodeBuild
    try:
        codebuild = boto3.client('codebuild', region_name=region)
        response = codebuild.batch_get_projects(names=[project_name])
        
        if not response['projects']:
            print(f"✗ CodeBuild project '{project_name}' not found")
            return False
        
        project = response['projects'][0]
        current_buildspec = project['source'].get('buildspec', '')
        
        print(f"✓ Found CodeBuild project: {project_name}")
        print(f"\nCurrent buildspec length: {len(current_buildspec)} chars")
        print(f"Expected buildspec length: {len(expected_buildspec)} chars")
        
        if current_buildspec.strip() == expected_buildspec.strip():
            print("\n✓ Buildspec is correct!")
            return True
        else:
            print("\n✗ Buildspec does not match!")
            print("\nExpected buildspec:")
            print("=" * 60)
            print(expected_buildspec)
            print("=" * 60)
            print("\nCurrent buildspec:")
            print("=" * 60)
            print(current_buildspec)
            print("=" * 60)
            return False
            
    except Exception as e:
        print(f"✗ Error checking buildspec: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = verify_buildspec()
    sys.exit(0 if success else 1)
