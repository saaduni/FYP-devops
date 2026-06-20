"""
Setup Analysis Infrastructure

Creates the necessary AWS resources for repository analysis:
- S3 bucket for analysis artifacts
- IAM role for CodeBuild
- CodeBuild project for analysis
"""

import boto3
import json
import os
import sys
from botocore.exceptions import ClientError

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'api'))

from dotenv import load_dotenv

# Load environment variables
env_path = os.path.join(os.path.dirname(__file__), '..', 'api', '.env')
load_dotenv(dotenv_path=env_path)


def setup_infrastructure():
    """Set up all infrastructure for repository analysis."""
    
    region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    analysis_bucket = f"opsynth-analysis-{region}"
    project_name = "opsynth-repo-analyzer"
    role_name = "OpSynthCodeBuildAnalysisRole"
    
    print("=" * 60)
    print("SETTING UP ANALYSIS INFRASTRUCTURE")
    print("=" * 60)
    print()
    print(f"Region: {region}")
    print(f"Bucket: {analysis_bucket}")
    print(f"Project: {project_name}")
    print()
    
    # Initialize AWS clients
    s3 = boto3.client('s3', region_name=region)
    iam = boto3.client('iam')
    codebuild = boto3.client('codebuild', region_name=region)
    
    # 1. Create S3 bucket
    print("→ Creating S3 bucket...")
    try:
        s3.head_bucket(Bucket=analysis_bucket)
        print(f"✓ Bucket already exists: {analysis_bucket}")
    except ClientError:
        try:
            if region == 'us-east-1':
                s3.create_bucket(Bucket=analysis_bucket)
            else:
                s3.create_bucket(
                    Bucket=analysis_bucket,
                    CreateBucketConfiguration={'LocationConstraint': region}
                )
            print(f"✓ Created bucket: {analysis_bucket}")
        except Exception as e:
            print(f"✗ Failed to create bucket: {e}")
            return False
    
    # 2. Upload analysis script
    print("→ Uploading analysis script...")
    script_path = os.path.join(os.path.dirname(__file__), 'analyze_repo.py')
    
    if not os.path.exists(script_path):
        print(f"✗ Analysis script not found: {script_path}")
        return False
    
    try:
        with open(script_path, 'r') as f:
            script_content = f.read()
        
        s3.put_object(
            Bucket=analysis_bucket,
            Key='scripts/analyze_repo.py',
            Body=script_content,
            ContentType='text/x-python'
        )
        print("✓ Uploaded analysis script")
    except Exception as e:
        print(f"✗ Failed to upload script: {e}")
        return False
    
    # 3. Create IAM role
    print("→ Creating IAM role...")
    try:
        role = iam.get_role(RoleName=role_name)
        role_arn = role['Role']['Arn']
        print(f"✓ Role already exists: {role_name}")
    except ClientError:
        try:
            trust_policy = {
                "Version": "2012-10-17",
                "Statement": [{
                    "Effect": "Allow",
                    "Principal": {"Service": "codebuild.amazonaws.com"},
                    "Action": "sts:AssumeRole"
                }]
            }
            
            role = iam.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=json.dumps(trust_policy),
                Description='Role for OpSynth CodeBuild repository analysis'
            )
            role_arn = role['Role']['Arn']
            print(f"✓ Created role: {role_name}")
            
            # Attach CloudWatch Logs policy
            iam.attach_role_policy(
                RoleName=role_name,
                PolicyArn='arn:aws:iam::aws:policy/CloudWatchLogsFullAccess'
            )
            print("✓ Attached CloudWatch Logs policy")
            
            # Create S3 access policy
            s3_policy = {
                "Version": "2012-10-17",
                "Statement": [{
                    "Effect": "Allow",
                    "Action": [
                        "s3:GetObject",
                        "s3:PutObject",
                        "s3:ListBucket"
                    ],
                    "Resource": [
                        f"arn:aws:s3:::{analysis_bucket}",
                        f"arn:aws:s3:::{analysis_bucket}/*"
                    ]
                }]
            }
            
            iam.put_role_policy(
                RoleName=role_name,
                PolicyName='S3AnalysisAccess',
                PolicyDocument=json.dumps(s3_policy)
            )
            print("✓ Created S3 access policy")
            
            # Wait for role to propagate
            import time
            print("→ Waiting for role to propagate...")
            time.sleep(10)
            
        except Exception as e:
            print(f"✗ Failed to create role: {e}")
            return False
    
    # 4. Create CodeBuild project
    print("→ Creating CodeBuild project...")
    
    # Read buildspec
    buildspec_path = os.path.join(
        os.path.dirname(__file__),
        '..',
        'codebuild',
        'analysis-buildspec.yml'
    )
    
    with open(buildspec_path, 'r') as f:
        buildspec = f.read()
    
    try:
        # Check if project exists
        codebuild.batch_get_projects(names=[project_name])
        print(f"✓ Project already exists: {project_name}")
    except ClientError:
        try:
            codebuild.create_project(
                name=project_name,
                description='OpSynth repository analysis project',
                source={
                    'type': 'GITHUB',
                    'location': 'https://github.com/placeholder/repo.git',
                    'buildspec': buildspec
                },
                artifacts={
                    'type': 'S3',
                    'location': analysis_bucket,
                    'path': 'artifacts',
                    'namespaceType': 'BUILD_ID',
                    'packaging': 'ZIP'
                },
                environment={
                    'type': 'LINUX_CONTAINER',
                    'image': 'aws/codebuild/standard:7.0',
                    'computeType': 'BUILD_GENERAL1_SMALL',
                    'environmentVariables': [
                        {
                            'name': 'ANALYSIS_BUCKET',
                            'value': analysis_bucket,
                            'type': 'PLAINTEXT'
                        }
                    ]
                },
                serviceRole=role_arn,
                timeoutInMinutes=15,
                cache={
                    'type': 'LOCAL',
                    'modes': ['LOCAL_SOURCE_CACHE']
                }
            )
            print(f"✓ Created project: {project_name}")
        except Exception as e:
            print(f"✗ Failed to create project: {e}")
            return False
    
    print()
    print("=" * 60)
    print("INFRASTRUCTURE SETUP COMPLETE")
    print("=" * 60)
    print()
    print(f"S3 Bucket: {analysis_bucket}")
    print(f"IAM Role: {role_name}")
    print(f"CodeBuild Project: {project_name}")
    print()
    print("You can now trigger repository analysis via the API:")
    print(f"  POST /api/applications/{{app_id}}/analyze")
    print()
    
    return True


if __name__ == '__main__':
    success = setup_infrastructure()
    sys.exit(0 if success else 1)
