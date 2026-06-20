"""
Check CodeBuild project permissions and configuration.
"""

import boto3
import json
import os

def check_permissions():
    """Check CodeBuild project and IAM role permissions."""
    
    region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    project_name = 'opsynth-repo-analyzer'
    bucket_name = f'opsynth-analysis-{region}'
    
    codebuild = boto3.client('codebuild', region_name=region)
    iam = boto3.client('iam')
    s3 = boto3.client('s3', region_name=region)
    
    print("=" * 60)
    print("CodeBuild Permissions Check")
    print("=" * 60)
    
    # 1. Check CodeBuild project
    try:
        response = codebuild.batch_get_projects(names=[project_name])
        
        if not response['projects']:
            print(f"\n✗ CodeBuild project not found: {project_name}")
            return False
        
        project = response['projects'][0]
        service_role_arn = project['serviceRole']
        
        print(f"\n✓ CodeBuild project: {project_name}")
        print(f"  Service Role: {service_role_arn}")
        
        # Extract role name from ARN
        role_name = service_role_arn.split('/')[-1]
        
        # Check environment variables
        env_vars = project.get('environment', {}).get('environmentVariables', [])
        print(f"\n  Environment Variables:")
        for var in env_vars:
            print(f"    {var['name']} = {var['value']}")
        
        if not any(v['name'] == 'ANALYSIS_BUCKET' for v in env_vars):
            print(f"\n  ⚠ WARNING: ANALYSIS_BUCKET not set in project environment!")
            print(f"    It should be set to: {bucket_name}")
        
    except Exception as e:
        print(f"\n✗ Error checking CodeBuild project: {e}")
        return False
    
    # 2. Check IAM role
    try:
        role = iam.get_role(RoleName=role_name)
        print(f"\n✓ IAM Role exists: {role_name}")
        
        # Get inline policies
        inline_policies = iam.list_role_policies(RoleName=role_name)
        
        print(f"\n  Inline Policies:")
        for policy_name in inline_policies['PolicyNames']:
            print(f"    - {policy_name}")
            policy = iam.get_role_policy(RoleName=role_name, PolicyName=policy_name)
            policy_doc = policy['PolicyDocument']
            print(f"      {json.dumps(policy_doc, indent=6)}")
        
        # Get attached policies
        attached_policies = iam.list_attached_role_policies(RoleName=role_name)
        
        print(f"\n  Attached Policies:")
        for policy in attached_policies['AttachedPolicies']:
            print(f"    - {policy['PolicyName']} ({policy['PolicyArn']})")
        
    except Exception as e:
        print(f"\n✗ Error checking IAM role: {e}")
        return False
    
    # 3. Check S3 bucket
    try:
        s3.head_bucket(Bucket=bucket_name)
        print(f"\n✓ S3 bucket exists: {bucket_name}")
        
        # Check if script exists
        try:
            s3.head_object(Bucket=bucket_name, Key='scripts/analyze_repo.py')
            print(f"  ✓ Analysis script exists")
        except:
            print(f"  ✗ Analysis script not found")
        
    except Exception as e:
        print(f"\n✗ Error checking S3 bucket: {e}")
        return False
    
    # 4. Test S3 access
    print(f"\n{'='*60}")
    print(f"Recommendations:")
    print(f"{'='*60}")
    
    print(f"\nThe CodeBuild role needs these permissions:")
    print(f"  1. s3:GetObject on arn:aws:s3:::{bucket_name}/*")
    print(f"  2. s3:PutObject on arn:aws:s3:::{bucket_name}/*")
    print(f"  3. logs:CreateLogGroup, logs:CreateLogStream, logs:PutLogEvents")
    
    print(f"\nTo fix, run:")
    print(f"  python scripts/fix_codebuild_permissions.py")
    
    return True

if __name__ == '__main__':
    check_permissions()
