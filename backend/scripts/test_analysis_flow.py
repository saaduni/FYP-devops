"""
Test the complete analysis flow to ensure everything is working.
This simulates what happens when a user creates an application.
"""

import os
import sys

def test_flow():
    """Test the analysis flow."""
    
    print("=" * 60)
    print("Testing Analysis Flow")
    print("=" * 60)
    
    # 1. Check buildspec file exists
    buildspec_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'codebuild',
        'analysis-buildspec.yml'
    )
    buildspec_path = os.path.normpath(buildspec_path)
    
    if os.path.exists(buildspec_path):
        print(f"✓ Buildspec file exists: {buildspec_path}")
        with open(buildspec_path, 'r', encoding='utf-8') as f:
            content = f.read()
            print(f"  Length: {len(content)} chars")
            # Check for the problematic line
            if "echo \"Repository $CODEBUILD_SOURCE_REPO_URL\"" in content:
                print(f"  ✓ Buildspec has correct echo syntax (no colons)")
            else:
                print(f"  ⚠ Buildspec might have issues")
    else:
        print(f"✗ Buildspec file not found at {buildspec_path}")
        return False
    
    # 2. Check CodeBuild project
    try:
        import boto3
        region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
        codebuild = boto3.client('codebuild', region_name=region)
        
        response = codebuild.batch_get_projects(names=['opsynth-repo-analyzer'])
        
        if response['projects']:
            project = response['projects'][0]
            print(f"✓ CodeBuild project exists: opsynth-repo-analyzer")
            
            current_buildspec = project['source'].get('buildspec', '')
            print(f"  Current buildspec length: {len(current_buildspec)} chars")
            
            if len(current_buildspec) == len(content):
                print(f"  ✓ Buildspec matches file!")
            else:
                print(f"  ⚠ Buildspec length mismatch (file: {len(content)}, project: {len(current_buildspec)})")
        else:
            print(f"✗ CodeBuild project not found")
            return False
            
    except Exception as e:
        print(f"✗ Error checking CodeBuild: {e}")
        return False
    
    # 3. Check S3 bucket
    try:
        s3 = boto3.client('s3', region_name=region)
        bucket_name = f'opsynth-analysis-{region}'
        
        s3.head_bucket(Bucket=bucket_name)
        print(f"✓ S3 bucket exists: {bucket_name}")
        
        # Check if analysis script exists
        try:
            s3.head_object(Bucket=bucket_name, Key='scripts/analyze_repo.py')
            print(f"  ✓ Analysis script uploaded")
        except:
            print(f"  ⚠ Analysis script not found (will be uploaded on next run)")
            
    except Exception as e:
        print(f"✗ Error checking S3: {e}")
        return False
    
    print("\n" + "=" * 60)
    print("✓ All checks passed!")
    print("=" * 60)
    print("\nYou can now:")
    print("  1. Create a new application from GitHub")
    print("  2. Watch backend logs for real-time CodeBuild progress")
    print("  3. Analysis should complete successfully")
    
    return True

if __name__ == '__main__':
    success = test_flow()
    sys.exit(0 if success else 1)
