#!/usr/bin/env python3
"""
Script to get user's AWS account information and resources.

Usage:
    python get_user_aws_info.py <user_email>
    python get_user_aws_info.py <user_id>
"""

import sys
import os
import boto3
from google.cloud import firestore

# Add parent directory to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from api.core.database.firebase import initialize_store


def get_user_aws_info(identifier: str):
    """Get user's AWS account info by email or user_id."""
    
    # Initialize Firestore
    db = initialize_store()
    
    # Try to find user by email or user_id
    users_ref = db.collection('users')
    
    # Check if identifier is email or user_id
    if '@' in identifier:
        # Search by email
        query = users_ref.where('email', '==', identifier).limit(1)
    else:
        # Search by user_id
        query = users_ref.where('__name__', '==', identifier).limit(1)
    
    users = list(query.stream())
    
    if not users:
        print(f"❌ User not found: {identifier}")
        return
    
    user_doc = users[0]
    user_data = user_doc.to_dict()
    user_id = user_doc.id
    
    print("=" * 60)
    print("USER INFORMATION")
    print("=" * 60)
    print(f"User ID: {user_id}")
    print(f"Email: {user_data.get('email', 'N/A')}")
    print(f"Name: {user_data.get('displayName', 'N/A')}")
    print()
    
    # AWS Account Info
    aws_account_id = user_data.get('aws_account_id')
    aws_account_name = user_data.get('aws_account_name')
    aws_account_email = user_data.get('aws_account_email')
    
    if not aws_account_id:
        print("❌ User has not created AWS tenant yet")
        return
    
    print("=" * 60)
    print("AWS TENANT ACCOUNT")
    print("=" * 60)
    print(f"Account ID: {aws_account_id}")
    print(f"Account Name: {aws_account_name}")
    print(f"Account Email: {aws_account_email}")
    print(f"Role ARN: arn:aws:iam::{aws_account_id}:role/OrganizationAccountAccessRole")
    print()
    
    # Try to assume role and list resources
    try:
        print("=" * 60)
        print("ASSUMING ROLE IN USER'S ACCOUNT...")
        print("=" * 60)
        
        sts = boto3.client('sts')
        role_arn = f"arn:aws:iam::{aws_account_id}:role/OrganizationAccountAccessRole"
        
        assumed_role = sts.assume_role(
            RoleArn=role_arn,
            RoleSessionName='admin-session'
        )
        
        credentials = assumed_role['Credentials']
        
        # Create session with assumed role
        session = boto3.Session(
            aws_access_key_id=credentials['AccessKeyId'],
            aws_secret_access_key=credentials['SecretAccessKey'],
            aws_session_token=credentials['SessionToken']
        )
        
        print("✓ Successfully assumed role")
        print()
        
        # List S3 buckets
        print("=" * 60)
        print("S3 BUCKETS")
        print("=" * 60)
        s3 = session.client('s3')
        buckets = s3.list_buckets()
        
        if buckets['Buckets']:
            for bucket in buckets['Buckets']:
                print(f"  • {bucket['Name']} (created: {bucket['CreationDate']})")
        else:
            print("  No S3 buckets found")
        print()
        
        # List EC2 instances
        print("=" * 60)
        print("EC2 INSTANCES")
        print("=" * 60)
        ec2 = session.client('ec2', region_name='us-east-1')
        instances = ec2.describe_instances()
        
        instance_count = 0
        for reservation in instances['Reservations']:
            for instance in reservation['Instances']:
                instance_count += 1
                instance_id = instance['InstanceId']
                instance_type = instance['InstanceType']
                state = instance['State']['Name']
                print(f"  • {instance_id} ({instance_type}) - {state}")
        
        if instance_count == 0:
            print("  No EC2 instances found")
        print()
        
        # List RDS instances
        print("=" * 60)
        print("RDS DATABASES")
        print("=" * 60)
        rds = session.client('rds', region_name='us-east-1')
        databases = rds.describe_db_instances()
        
        if databases['DBInstances']:
            for db in databases['DBInstances']:
                db_id = db['DBInstanceIdentifier']
                db_class = db['DBInstanceClass']
                engine = db['Engine']
                status = db['DBInstanceStatus']
                print(f"  • {db_id} ({db_class}, {engine}) - {status}")
        else:
            print("  No RDS databases found")
        print()
        
        # List CloudFront distributions
        print("=" * 60)
        print("CLOUDFRONT DISTRIBUTIONS")
        print("=" * 60)
        cloudfront = session.client('cloudfront')
        distributions = cloudfront.list_distributions()
        
        if 'DistributionList' in distributions and 'Items' in distributions['DistributionList']:
            for dist in distributions['DistributionList']['Items']:
                dist_id = dist['Id']
                domain = dist['DomainName']
                status = dist['Status']
                print(f"  • {dist_id}")
                print(f"    Domain: {domain}")
                print(f"    Status: {status}")
        else:
            print("  No CloudFront distributions found")
        print()
        
        # List CloudWatch alarms
        print("=" * 60)
        print("CLOUDWATCH ALARMS")
        print("=" * 60)
        cloudwatch = session.client('cloudwatch', region_name='us-east-1')
        alarms = cloudwatch.describe_alarms()
        
        if alarms['MetricAlarms']:
            for alarm in alarms['MetricAlarms']:
                alarm_name = alarm['AlarmName']
                state = alarm['StateValue']
                print(f"  • {alarm_name} - {state}")
        else:
            print("  No CloudWatch alarms found")
        print()
        
        print("=" * 60)
        print("AWS CLI COMMANDS")
        print("=" * 60)
        print("To access this account via AWS CLI, run:")
        print()
        print(f"aws sts assume-role \\")
        print(f"  --role-arn 'arn:aws:iam::{aws_account_id}:role/OrganizationAccountAccessRole' \\")
        print(f"  --role-session-name 'admin-session'")
        print()
        print("Then export the credentials and use AWS CLI normally.")
        print()
        
    except Exception as e:
        print(f"❌ Error accessing AWS account: {str(e)}")
        print()
        print("Make sure you have the correct IAM permissions to assume the role.")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python get_user_aws_info.py <user_email_or_id>")
        print()
        print("Examples:")
        print("  python get_user_aws_info.py user@example.com")
        print("  python get_user_aws_info.py xyTPViplH3SpSJoZiNEYjDrvdAx2")
        sys.exit(1)
    
    identifier = sys.argv[1]
    get_user_aws_info(identifier)
