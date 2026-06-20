#!/usr/bin/env python3
"""
Fix S3 bucket encryption using assumed role credentials.
This resolves the KMS.UnrecognizedClientException error when accessing via CloudFront.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import boto3
from botocore.exceptions import ClientError

def assume_role(account_id: str, role_name: str = "OrganizationAccountAccessRole"):
    """Assume role in the target account."""
    sts = boto3.client('sts')
    
    role_arn = f"arn:aws:iam::{account_id}:role/{role_name}"
    
    print(f"→ Assuming role: {role_arn}")
    
    response = sts.assume_role(
        RoleArn=role_arn,
        RoleSessionName='opsynth-bucket-fix'
    )
    
    credentials = response['Credentials']
    
    return boto3.Session(
        aws_access_key_id=credentials['AccessKeyId'],
        aws_secret_access_key=credentials['SecretAccessKey'],
        aws_session_token=credentials['SessionToken']
    )

def fix_bucket_encryption(bucket_name: str, account_id: str):
    """Update bucket encryption to use S3-managed keys (AES256) instead of KMS."""
    
    try:
        # Assume role in the user's account
        session = assume_role(account_id)
        s3 = session.client('s3')
        
        print(f"✓ Assumed role in account {account_id}")
        print(f"→ Updating encryption for bucket: {bucket_name}")
        
        # Check current encryption
        try:
            current = s3.get_bucket_encryption(Bucket=bucket_name)
            rules = current['ServerSideEncryptionConfiguration']['Rules']
            algo = rules[0]['ApplyServerSideEncryptionByDefault']['SSEAlgorithm']
            print(f"  Current encryption: {algo}")
            
            if algo == 'AES256':
                print(f"  ✓ Bucket already uses AES256 encryption")
                print(f"  The KMS error might be from cached CloudFront responses")
                print(f"  Try invalidating CloudFront cache: /*")
                return True
                
        except ClientError as e:
            if e.response['Error']['Code'] == 'ServerSideEncryptionConfigurationNotFoundError':
                print(f"  No encryption configured")
            else:
                print(f"  Could not get current encryption: {e}")
        
        # Set encryption to AES256 (S3-managed keys)
        s3.put_bucket_encryption(
            Bucket=bucket_name,
            ServerSideEncryptionConfiguration={
                'Rules': [{
                    'ApplyServerSideEncryptionByDefault': {
                        'SSEAlgorithm': 'AES256'
                    },
                    'BucketKeyEnabled': False
                }]
            }
        )
        
        print(f"✓ Bucket encryption updated to AES256")
        print(f"  CloudFront should now be able to access objects without KMS errors")
        print(f"  Note: You may need to invalidate CloudFront cache (/*) for immediate effect")
        
        return True
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        if error_code == 'NoSuchBucket':
            print(f"✗ Bucket not found: {bucket_name}")
        elif error_code == 'AccessDenied':
            print(f"✗ Access denied. Make sure you have permissions to assume the role.")
        else:
            print(f"✗ Error updating bucket: {e}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python fix_bucket_encryption_with_role.py <bucket_name> <account_id>")
        print("Example: python fix_bucket_encryption_with_role.py opsynth-app-abc123 879655065762")
        sys.exit(1)
    
    bucket_name = sys.argv[1]
    account_id = sys.argv[2]
    
    success = fix_bucket_encryption(bucket_name, account_id)
    sys.exit(0 if success else 1)
