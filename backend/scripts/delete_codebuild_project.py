#!/usr/bin/env python3
"""
Delete a CodeBuild project to force recreation with updated buildspec.
"""

import sys
import os
import boto3
from botocore.exceptions import ClientError

def delete_codebuild_project(app_id: str, profile: str = None):
    """Delete the CodeBuild project for an application."""
    
    project_name = f"opsynth-build-{app_id}"
    
    try:
        # Create session
        if profile:
            session = boto3.Session(profile_name=profile)
        else:
            session = boto3.Session()
        
        codebuild = session.client('codebuild')
        
        print(f"→ Deleting CodeBuild project: {project_name}")
        
        # Delete the project
        response = codebuild.delete_project(name=project_name)
        
        print(f"✓ CodeBuild project deleted successfully")
        print(f"  Next deployment will create a new project with updated buildspec")
        
        return True
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        if error_code == 'ResourceNotFoundException':
            print(f"ℹ CodeBuild project not found: {project_name}")
            return True
        else:
            print(f"✗ Error deleting project: {e}")
            return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python delete_codebuild_project.py <app_id> [aws_profile]")
        print("Example: python delete_codebuild_project.py abc123")
        print("Example: python delete_codebuild_project.py abc123 opsynth-user")
        sys.exit(1)
    
    app_id = sys.argv[1]
    profile = sys.argv[2] if len(sys.argv) > 2 else None
    
    success = delete_codebuild_project(app_id, profile)
    sys.exit(0 if success else 1)
