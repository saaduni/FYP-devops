"""
Fix CodeBuild IAM role permissions to access S3 bucket.
"""

import boto3
import json
import os

def fix_permissions():
    """Add S3 permissions to CodeBuild role."""
    
    region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    role_name = 'OpSynthCodeBuildAnalysisRole'
    bucket_name = f'opsynth-analysis-{region}'
    
    iam = boto3.client('iam')
    
    print("=" * 60)
    print("Fixing CodeBuild Permissions")
    print("=" * 60)
    
    # Create S3 access policy
    s3_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": [
                    "s3:GetObject",
                    "s3:PutObject"
                ],
                "Resource": f"arn:aws:s3:::{bucket_name}/*"
            },
            {
                "Effect": "Allow",
                "Action": [
                    "s3:ListBucket"
                ],
                "Resource": f"arn:aws:s3:::{bucket_name}"
            }
        ]
    }
    
    try:
        # Add inline policy to role
        iam.put_role_policy(
            RoleName=role_name,
            PolicyName='S3AnalysisAccess',
            PolicyDocument=json.dumps(s3_policy)
        )
        
        print(f"\n✓ Added S3 permissions to role: {role_name}")
        print(f"  Policy: S3AnalysisAccess")
        print(f"  Bucket: {bucket_name}")
        print(f"\nPermissions granted:")
        print(f"  - s3:GetObject on {bucket_name}/*")
        print(f"  - s3:PutObject on {bucket_name}/*")
        print(f"  - s3:ListBucket on {bucket_name}")
        
        print(f"\n{'='*60}")
        print(f"✓ Permissions fixed!")
        print(f"{'='*60}")
        print(f"\nYou can now create a new application and analysis should work.")
        
        return True
        
    except Exception as e:
        print(f"\n✗ Error adding permissions: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    import sys
    success = fix_permissions()
    sys.exit(0 if success else 1)
