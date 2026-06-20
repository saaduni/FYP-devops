"""
Fix CodeBuild project buildspec immediately.
Run this to update the buildspec without restarting the backend.
"""

import boto3
import os
import sys

def fix_buildspec():
    """Update CodeBuild project with correct buildspec."""
    
    region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    project_name = 'opsynth-repo-analyzer'
    
    # Load buildspec from file
    buildspec_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'codebuild',
        'analysis-buildspec.yml'
    )
    
    buildspec_path = os.path.normpath(buildspec_path)
    
    if not os.path.exists(buildspec_path):
        print(f"✗ Buildspec file not found at {buildspec_path}")
        return False
    
    with open(buildspec_path, 'r', encoding='utf-8') as f:
        buildspec = f.read()
    
    print(f"✓ Loaded buildspec from {buildspec_path}")
    print(f"  Buildspec length: {len(buildspec)} chars")
    
    # Update CodeBuild project
    try:
        codebuild = boto3.client('codebuild', region_name=region)
        
        # Check if project exists
        response = codebuild.batch_get_projects(names=[project_name])
        
        if not response['projects']:
            print(f"✗ CodeBuild project '{project_name}' not found")
            return False
        
        print(f"✓ Found CodeBuild project: {project_name}")
        
        # Update the project
        codebuild.update_project(
            name=project_name,
            source={
                'type': 'GITHUB',
                'location': 'https://github.com/placeholder/repo.git',
                'buildspec': buildspec
            }
        )
        
        print(f"✓ Successfully updated CodeBuild project with correct buildspec!")
        print(f"\nNext steps:")
        print(f"  1. Create a new application from GitHub")
        print(f"  2. Watch the backend logs for CodeBuild progress")
        print(f"  3. Build should now succeed without YAML errors")
        
        return True
            
    except Exception as e:
        print(f"✗ Error updating buildspec: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = fix_buildspec()
    sys.exit(0 if success else 1)
