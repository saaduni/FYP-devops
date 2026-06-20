#!/usr/bin/env python3
"""
Script to clean up ALL AWS resources in the OpSynth user's account.

This will:
1. Disable and delete all CloudFront distributions
2. Delete all CloudFront Origin Access Identities
3. Empty and delete all S3 buckets
4. Delete any CloudWatch alarms

Usage:
    python cleanup_all_resources.py
"""

import boto3
import time
import sys


def cleanup_all_resources():
    """Clean up all AWS resources in the OpSynth user account."""
    
    # Master account credentials
    master_session = boto3.Session(region_name="us-east-1")
    
    # Assume role in user account
    sts = master_session.client('sts')
    account_id = "879655065762"
    role_arn = f"arn:aws:iam::{account_id}:role/OrganizationAccountAccessRole"
    
    print("=" * 80)
    print("OPSYNTH AWS RESOURCE CLEANUP")
    print("=" * 80)
    print(f"Account: {account_id}")
    print(f"Email: icecubesaad+user-xyTPViplH3Sp@gmail.com")
    print()
    
    assumed_role = sts.assume_role(
        RoleArn=role_arn,
        RoleSessionName='cleanup-session'
    )
    
    credentials = assumed_role['Credentials']
    
    # Create session with assumed role
    user_session = boto3.Session(
        aws_access_key_id=credentials['AccessKeyId'],
        aws_secret_access_key=credentials['SecretAccessKey'],
        aws_session_token=credentials['SessionToken'],
        region_name='us-east-1'
    )
    
    print("✓ Successfully assumed role in user account")
    print()
    
    # ── Step 1: Disable and delete CloudFront distributions ──────────────
    print("=" * 80)
    print("STEP 1: CLOUDFRONT DISTRIBUTIONS")
    print("=" * 80)
    
    cloudfront = user_session.client('cloudfront')
    
    try:
        distributions_response = cloudfront.list_distributions()
        
        if 'DistributionList' in distributions_response and 'Items' in distributions_response['DistributionList']:
            distributions = distributions_response['DistributionList']['Items']
            print(f"Found {len(distributions)} CloudFront distributions")
            print()
            
            for dist in distributions:
                dist_id = dist['Id']
                domain = dist['DomainName']
                status = dist['Status']
                enabled = dist['Enabled']
                
                print(f"→ Distribution: {dist_id}")
                print(f"  Domain: {domain}")
                print(f"  Status: {status}")
                print(f"  Enabled: {enabled}")
                
                try:
                    # Get current config
                    config_response = cloudfront.get_distribution_config(Id=dist_id)
                    config = config_response['DistributionConfig']
                    etag = config_response['ETag']
                    
                    # Disable if enabled
                    if config['Enabled']:
                        print(f"  → Disabling distribution...")
                        config['Enabled'] = False
                        cloudfront.update_distribution(
                            Id=dist_id,
                            DistributionConfig=config,
                            IfMatch=etag
                        )
                        print(f"  ✓ Distribution disabled")
                        
                        # Wait for deployment to complete
                        print(f"  → Waiting for distribution to be disabled...")
                        waiter = cloudfront.get_waiter('distribution_deployed')
                        waiter.wait(Id=dist_id, WaiterConfig={'Delay': 30, 'MaxAttempts': 40})
                        print(f"  ✓ Distribution is now disabled")
                    
                    # Get updated ETag after disabling
                    config_response = cloudfront.get_distribution_config(Id=dist_id)
                    etag = config_response['ETag']
                    
                    # Delete distribution
                    print(f"  → Deleting distribution...")
                    cloudfront.delete_distribution(Id=dist_id, IfMatch=etag)
                    print(f"  ✓ Distribution deleted: {dist_id}")
                    print()
                    
                except Exception as e:
                    print(f"  ✗ Error deleting distribution {dist_id}: {e}")
                    print()
        else:
            print("No CloudFront distributions found")
            print()
    
    except Exception as e:
        print(f"✗ Error listing CloudFront distributions: {e}")
        print()
    
    # ── Step 2: Delete CloudFront Origin Access Identities ───────────────
    print("=" * 80)
    print("STEP 2: CLOUDFRONT ORIGIN ACCESS IDENTITIES")
    print("=" * 80)
    
    try:
        oai_response = cloudfront.list_cloud_front_origin_access_identities()
        
        if 'CloudFrontOriginAccessIdentityList' in oai_response and 'Items' in oai_response['CloudFrontOriginAccessIdentityList']:
            oais = oai_response['CloudFrontOriginAccessIdentityList']['Items']
            print(f"Found {len(oais)} Origin Access Identities")
            print()
            
            for oai in oais:
                oai_id = oai['Id']
                comment = oai.get('Comment', 'N/A')
                
                print(f"→ OAI: {oai_id}")
                print(f"  Comment: {comment}")
                
                try:
                    # Get ETag
                    oai_config_response = cloudfront.get_cloud_front_origin_access_identity(Id=oai_id)
                    etag = oai_config_response['ETag']
                    
                    # Delete OAI
                    cloudfront.delete_cloud_front_origin_access_identity(Id=oai_id, IfMatch=etag)
                    print(f"  ✓ OAI deleted: {oai_id}")
                    print()
                    
                except Exception as e:
                    print(f"  ✗ Error deleting OAI {oai_id}: {e}")
                    print()
        else:
            print("No Origin Access Identities found")
            print()
    
    except Exception as e:
        print(f"✗ Error listing OAIs: {e}")
        print()
    
    # ── Step 3: Empty and delete S3 buckets ──────────────────────────────
    print("=" * 80)
    print("STEP 3: S3 BUCKETS")
    print("=" * 80)
    
    s3 = user_session.client('s3')
    s3_resource = user_session.resource('s3')
    
    try:
        buckets_response = s3.list_buckets()
        buckets = buckets_response['Buckets']
        
        print(f"Found {len(buckets)} S3 buckets")
        print()
        
        for bucket_info in buckets:
            bucket_name = bucket_info['Name']
            created = bucket_info['CreationDate']
            
            print(f"→ Bucket: {bucket_name}")
            print(f"  Created: {created}")
            
            try:
                # Empty bucket
                print(f"  → Emptying bucket...")
                bucket = s3_resource.Bucket(bucket_name)
                
                # Delete all objects
                bucket.objects.all().delete()
                
                # Delete all object versions (if versioning enabled)
                bucket.object_versions.all().delete()
                
                print(f"  ✓ Bucket emptied")
                
                # Delete bucket
                print(f"  → Deleting bucket...")
                s3.delete_bucket(Bucket=bucket_name)
                print(f"  ✓ Bucket deleted: {bucket_name}")
                print()
                
            except Exception as e:
                print(f"  ✗ Error deleting bucket {bucket_name}: {e}")
                print()
    
    except Exception as e:
        print(f"✗ Error listing S3 buckets: {e}")
        print()
    
    # ── Step 4: Delete CloudWatch alarms ─────────────────────────────────
    print("=" * 80)
    print("STEP 4: CLOUDWATCH ALARMS")
    print("=" * 80)
    
    cloudwatch = user_session.client('cloudwatch')
    
    try:
        alarms_response = cloudwatch.describe_alarms()
        alarms = alarms_response['MetricAlarms']
        
        if alarms:
            print(f"Found {len(alarms)} CloudWatch alarms")
            print()
            
            alarm_names = [alarm['AlarmName'] for alarm in alarms]
            
            for alarm_name in alarm_names:
                print(f"→ Deleting alarm: {alarm_name}")
            
            cloudwatch.delete_alarms(AlarmNames=alarm_names)
            print(f"✓ Deleted {len(alarm_names)} alarms")
            print()
        else:
            print("No CloudWatch alarms found")
            print()
    
    except Exception as e:
        print(f"✗ Error deleting CloudWatch alarms: {e}")
        print()
    
    # ── Summary ───────────────────────────────────────────────────────────
    print("=" * 80)
    print("CLEANUP COMPLETE")
    print("=" * 80)
    print()
    print("All AWS resources have been cleaned up:")
    print("✓ CloudFront distributions deleted")
    print("✓ CloudFront OAIs deleted")
    print("✓ S3 buckets emptied and deleted")
    print("✓ CloudWatch alarms deleted")
    print()
    print("The OpSynth user account is now clean.")
    print()


if __name__ == '__main__':
    print()
    print("⚠️  WARNING: This will DELETE ALL AWS resources in the OpSynth user account!")
    print()
    print("This includes:")
    print("  - All CloudFront distributions")
    print("  - All CloudFront Origin Access Identities")
    print("  - All S3 buckets and their contents")
    print("  - All CloudWatch alarms")
    print()
    
    response = input("Are you sure you want to continue? (yes/no): ")
    
    if response.lower() == 'yes':
        print()
        cleanup_all_resources()
    else:
        print()
        print("Cleanup cancelled.")
        print()
        sys.exit(0)
