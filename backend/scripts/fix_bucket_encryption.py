#!/usr/bin/env python3
"""
Fix S3 bucket encryption to use AES256 instead of KMS.
This resolves the KMS.UnrecognizedClientException error when accessing via CloudFront.
"""

import sys
import boto3
from botocore.exceptions import ClientError

def fix_bucket_encryption(bucket_name: str, profile: str = None):
    """Update bucket encryption to use S3-managed keys (AES256) instead of KMS."""
    
    try:
        # Create session
        if profile:
            session = boto3.Session(profile_name=profile)
        else:
            session = boto3.Session()
        
        s3 = session.client('s3')
        
        print(f"→ Updating encryption for bucket: {bucket_name}")
        
        # Check current encryption
        try:
            current = s3.get_bucket_encryption(Bucket=bucket_name)
            print(f"  Current encryption: {current['ServerSideEncryptionConfiguration']}")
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
        print(f"  Note: You may need to wait a few minutes for CloudFront cache to clear")
        
        return True
        
    except ClientError as e:
        error_code = e.response['Error']['Code']
        if error_code == 'NoSuchBucket':
            print(f"✗ Bucket not found: {bucket_name}")
        else:
            print(f"✗ Error updating bucket: {e}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python fix_bucket_encryption.py <bucket_name> [aws_profile]")
        print("Example: python fix_bucket_encryption.py opsynth-app-abc123")
        print("Example: python fix_bucket_encryption.py opsynth-app-abc123 opsynth-user")
        sys.exit(1)
    
    bucket_name = sys.argv[1]
    profile = sys.argv[2] if len(sys.argv) > 2 else None
    
    success = fix_bucket_encryption(bucket_name, profile)
    sys.exit(0 if success else 1)
