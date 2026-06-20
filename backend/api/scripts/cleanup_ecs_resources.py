#!/usr/bin/env python3
"""
ECS Resource Cleanup Script

Cleans up ECS resources from a user's AWS account, including:
- ECS Services
- ECS Task Definitions
- ECS Clusters
- ECR Repositories
- Application Load Balancers
- Target Groups
- CloudWatch Log Groups
- IAM Roles (ECS task execution and task roles)

Usage:
    python cleanup_ecs_resources.py --aws-account-id 123456789012 [--dry-run] [--prefix opsynth]
    python cleanup_ecs_resources.py --aws-account-id 123456789012 --app-id abc123 [--dry-run]
"""

import argparse
import sys
import os
import time
from typing import List, Dict, Any

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import boto3
from botocore.exceptions import ClientError


class ECSResourceCleaner:
    """Cleans up ECS and related AWS resources."""
    
    def __init__(self, aws_account_id: str, region: str = 'us-east-1', dry_run: bool = False):
        """
        Initialize the cleaner.
        
        Args:
            aws_account_id: AWS account ID to clean
            region: AWS region (default: us-east-1)
            dry_run: If True, only print what would be deleted
        """
        self.aws_account_id = aws_account_id
        self.region = region
        self.dry_run = dry_run
        
        # Assume role in user's account
        print(f"🔐 Assuming role in account {aws_account_id}...")
        sts = boto3.client('sts')
        role_arn = f"arn:aws:iam::{aws_account_id}:role/OrganizationAccountAccessRole"
        
        try:
            assumed_role = sts.assume_role(
                RoleArn=role_arn,
                RoleSessionName='ECSResourceCleanup'
            )
            
            credentials = assumed_role['Credentials']
            session = boto3.Session(
                aws_access_key_id=credentials['AccessKeyId'],
                aws_secret_access_key=credentials['SecretAccessKey'],
                aws_session_token=credentials['SessionToken'],
                region_name=region
            )
            
            self.ecs = session.client('ecs')
            self.ecr = session.client('ecr')
            self.elbv2 = session.client('elbv2')
            self.logs = session.client('logs')
            self.iam = session.client('iam')
            self.ec2 = session.client('ec2')
            
            print(f"✓ Successfully assumed role in account {aws_account_id}")
            
        except ClientError as e:
            print(f"✗ Failed to assume role: {e}")
            raise
    
    def cleanup_all(self, prefix: str = 'opsynth', app_id: str = None):
        """
        Clean up all ECS resources.
        
        Args:
            prefix: Resource name prefix to filter (default: 'opsynth')
            app_id: Specific app ID to clean (optional)
        """
        if self.dry_run:
            print("\n🔍 DRY RUN MODE - No resources will be deleted\n")
        else:
            print("\n⚠️  DELETION MODE - Resources will be permanently deleted\n")
        
        filter_str = f"app_id={app_id}" if app_id else f"prefix={prefix}"
        print(f"🧹 Cleaning up ECS resources ({filter_str})...\n")
        
        # Step 1: Delete ECS Services (must be done before clusters)
        self.cleanup_ecs_services(prefix, app_id)
        
        # Step 2: Deregister Task Definitions
        self.cleanup_task_definitions(prefix, app_id)
        
        # Step 3: Delete ECS Clusters
        self.cleanup_ecs_clusters(prefix, app_id)
        
        # Step 4: Delete ECR Repositories
        self.cleanup_ecr_repositories(prefix, app_id)
        
        # Step 5: Delete Load Balancers and Target Groups
        self.cleanup_load_balancers(prefix, app_id)
        
        # Step 6: Delete CloudWatch Log Groups
        self.cleanup_log_groups(prefix, app_id)
        
        # Step 7: Delete IAM Roles
        self.cleanup_iam_roles(prefix, app_id)
        
        print("\n✓ Cleanup complete!")
    
    def cleanup_ecs_services(self, prefix: str, app_id: str = None):
        """Delete ECS services."""
        print("📦 Cleaning up ECS Services...")
        
        try:
            # List all clusters
            clusters = self.ecs.list_clusters()['clusterArns']
            
            for cluster_arn in clusters:
                cluster_name = cluster_arn.split('/')[-1]
                
                # Filter by prefix or app_id
                if app_id and app_id not in cluster_name:
                    continue
                if not app_id and not cluster_name.startswith(prefix):
                    continue
                
                # List services in cluster
                services = self.ecs.list_services(cluster=cluster_arn)['serviceArns']
                
                for service_arn in services:
                    service_name = service_arn.split('/')[-1]
                    
                    if self.dry_run:
                        print(f"  [DRY RUN] Would delete service: {service_name} in {cluster_name}")
                    else:
                        try:
                            # Update service to 0 desired count
                            self.ecs.update_service(
                                cluster=cluster_arn,
                                service=service_arn,
                                desiredCount=0
                            )
                            print(f"  → Scaled down service: {service_name}")
                            
                            # Delete service
                            self.ecs.delete_service(
                                cluster=cluster_arn,
                                service=service_arn,
                                force=True
                            )
                            print(f"  ✓ Deleted service: {service_name}")
                            
                        except ClientError as e:
                            print(f"  ✗ Failed to delete service {service_name}: {e}")
            
            if not self.dry_run:
                print("  ⏳ Waiting for services to drain...")
                time.sleep(10)
                
        except ClientError as e:
            print(f"  ✗ Error listing services: {e}")
    
    def cleanup_task_definitions(self, prefix: str, app_id: str = None):
        """Deregister ECS task definitions."""
        print("\n📋 Cleaning up Task Definitions...")
        
        try:
            # List task definition families
            families = self.ecs.list_task_definition_families(
                status='ACTIVE'
            )['families']
            
            for family in families:
                # Filter by prefix or app_id
                if app_id and app_id not in family:
                    continue
                if not app_id and not family.startswith(prefix):
                    continue
                
                # List all revisions
                task_defs = self.ecs.list_task_definitions(
                    familyPrefix=family,
                    status='ACTIVE'
                )['taskDefinitionArns']
                
                for task_def_arn in task_defs:
                    if self.dry_run:
                        print(f"  [DRY RUN] Would deregister: {task_def_arn}")
                    else:
                        try:
                            self.ecs.deregister_task_definition(
                                taskDefinition=task_def_arn
                            )
                            print(f"  ✓ Deregistered: {task_def_arn}")
                        except ClientError as e:
                            print(f"  ✗ Failed to deregister {task_def_arn}: {e}")
                            
        except ClientError as e:
            print(f"  ✗ Error listing task definitions: {e}")
    
    def cleanup_ecs_clusters(self, prefix: str, app_id: str = None):
        """Delete ECS clusters."""
        print("\n🏗️  Cleaning up ECS Clusters...")
        
        try:
            clusters = self.ecs.list_clusters()['clusterArns']
            
            for cluster_arn in clusters:
                cluster_name = cluster_arn.split('/')[-1]
                
                # Filter by prefix or app_id
                if app_id and app_id not in cluster_name:
                    continue
                if not app_id and not cluster_name.startswith(prefix):
                    continue
                
                if self.dry_run:
                    print(f"  [DRY RUN] Would delete cluster: {cluster_name}")
                else:
                    try:
                        self.ecs.delete_cluster(cluster=cluster_arn)
                        print(f"  ✓ Deleted cluster: {cluster_name}")
                    except ClientError as e:
                        print(f"  ✗ Failed to delete cluster {cluster_name}: {e}")
                        
        except ClientError as e:
            print(f"  ✗ Error listing clusters: {e}")
    
    def cleanup_ecr_repositories(self, prefix: str, app_id: str = None):
        """Delete ECR repositories."""
        print("\n🐳 Cleaning up ECR Repositories...")
        
        try:
            repos = self.ecr.describe_repositories()['repositories']
            
            for repo in repos:
                repo_name = repo['repositoryName']
                
                # Filter by prefix or app_id
                if app_id and app_id not in repo_name:
                    continue
                if not app_id and not repo_name.startswith(prefix):
                    continue
                
                if self.dry_run:
                    print(f"  [DRY RUN] Would delete repository: {repo_name}")
                else:
                    try:
                        self.ecr.delete_repository(
                            repositoryName=repo_name,
                            force=True  # Delete even if contains images
                        )
                        print(f"  ✓ Deleted repository: {repo_name}")
                    except ClientError as e:
                        print(f"  ✗ Failed to delete repository {repo_name}: {e}")
                        
        except ClientError as e:
            print(f"  ✗ Error listing repositories: {e}")
    
    def cleanup_load_balancers(self, prefix: str, app_id: str = None):
        """Delete Application Load Balancers and Target Groups."""
        print("\n⚖️  Cleaning up Load Balancers...")
        
        try:
            # List load balancers
            lbs = self.elbv2.describe_load_balancers()['LoadBalancers']
            
            for lb in lbs:
                lb_name = lb['LoadBalancerName']
                lb_arn = lb['LoadBalancerArn']
                
                # Filter by prefix or app_id
                if app_id and app_id not in lb_name:
                    continue
                if not app_id and not lb_name.startswith(prefix):
                    continue
                
                if self.dry_run:
                    print(f"  [DRY RUN] Would delete load balancer: {lb_name}")
                else:
                    try:
                        self.elbv2.delete_load_balancer(LoadBalancerArn=lb_arn)
                        print(f"  ✓ Deleted load balancer: {lb_name}")
                    except ClientError as e:
                        print(f"  ✗ Failed to delete load balancer {lb_name}: {e}")
            
            # Wait for LBs to delete before deleting target groups
            if not self.dry_run and lbs:
                print("  ⏳ Waiting for load balancers to delete...")
                time.sleep(30)
            
            # List target groups
            print("\n🎯 Cleaning up Target Groups...")
            tgs = self.elbv2.describe_target_groups()['TargetGroups']
            
            for tg in tgs:
                tg_name = tg['TargetGroupName']
                tg_arn = tg['TargetGroupArn']
                
                # Filter by prefix or app_id
                if app_id and app_id not in tg_name:
                    continue
                if not app_id and not tg_name.startswith(prefix):
                    continue
                
                if self.dry_run:
                    print(f"  [DRY RUN] Would delete target group: {tg_name}")
                else:
                    try:
                        self.elbv2.delete_target_group(TargetGroupArn=tg_arn)
                        print(f"  ✓ Deleted target group: {tg_name}")
                    except ClientError as e:
                        print(f"  ✗ Failed to delete target group {tg_name}: {e}")
                        
        except ClientError as e:
            print(f"  ✗ Error with load balancers: {e}")
    
    def cleanup_log_groups(self, prefix: str, app_id: str = None):
        """Delete CloudWatch Log Groups."""
        print("\n📊 Cleaning up CloudWatch Log Groups...")
        
        try:
            # List log groups with prefix
            log_prefix = f"/ecs/{prefix}" if not app_id else f"/ecs/{prefix}"
            
            paginator = self.logs.get_paginator('describe_log_groups')
            for page in paginator.paginate(logGroupNamePrefix=log_prefix):
                for log_group in page['logGroups']:
                    log_group_name = log_group['logGroupName']
                    
                    # Filter by app_id if specified
                    if app_id and app_id not in log_group_name:
                        continue
                    
                    if self.dry_run:
                        print(f"  [DRY RUN] Would delete log group: {log_group_name}")
                    else:
                        try:
                            self.logs.delete_log_group(logGroupName=log_group_name)
                            print(f"  ✓ Deleted log group: {log_group_name}")
                        except ClientError as e:
                            print(f"  ✗ Failed to delete log group {log_group_name}: {e}")
                            
        except ClientError as e:
            print(f"  ✗ Error listing log groups: {e}")
    
    def cleanup_iam_roles(self, prefix: str, app_id: str = None):
        """Delete IAM roles for ECS tasks."""
        print("\n🔑 Cleaning up IAM Roles...")
        
        try:
            # List roles
            paginator = self.iam.get_paginator('list_roles')
            
            for page in paginator.paginate():
                for role in page['Roles']:
                    role_name = role['RoleName']
                    
                    # Filter by prefix or app_id
                    if app_id and app_id not in role_name:
                        continue
                    if not app_id and not role_name.startswith(prefix):
                        continue
                    
                    if self.dry_run:
                        print(f"  [DRY RUN] Would delete role: {role_name}")
                    else:
                        try:
                            # Detach managed policies
                            attached_policies = self.iam.list_attached_role_policies(
                                RoleName=role_name
                            )['AttachedPolicies']
                            
                            for policy in attached_policies:
                                self.iam.detach_role_policy(
                                    RoleName=role_name,
                                    PolicyArn=policy['PolicyArn']
                                )
                            
                            # Delete inline policies
                            inline_policies = self.iam.list_role_policies(
                                RoleName=role_name
                            )['PolicyNames']
                            
                            for policy_name in inline_policies:
                                self.iam.delete_role_policy(
                                    RoleName=role_name,
                                    PolicyName=policy_name
                                )
                            
                            # Delete role
                            self.iam.delete_role(RoleName=role_name)
                            print(f"  ✓ Deleted role: {role_name}")
                            
                        except ClientError as e:
                            print(f"  ✗ Failed to delete role {role_name}: {e}")
                            
        except ClientError as e:
            print(f"  ✗ Error listing roles: {e}")


def main():
    parser = argparse.ArgumentParser(
        description='Clean up ECS resources from AWS account',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Dry run - see what would be deleted
  python cleanup_ecs_resources.py --aws-account-id 123456789012 --dry-run
  
  # Delete all resources with 'opsynth' prefix
  python cleanup_ecs_resources.py --aws-account-id 123456789012
  
  # Delete resources for specific app
  python cleanup_ecs_resources.py --aws-account-id 123456789012 --app-id abc123
  
  # Use custom prefix
  python cleanup_ecs_resources.py --aws-account-id 123456789012 --prefix myapp
        """
    )
    
    parser.add_argument(
        '--aws-account-id',
        required=True,
        help='AWS account ID to clean up'
    )
    
    parser.add_argument(
        '--app-id',
        help='Specific application ID to clean (optional)'
    )
    
    parser.add_argument(
        '--prefix',
        default='opsynth',
        help='Resource name prefix to filter (default: opsynth)'
    )
    
    parser.add_argument(
        '--region',
        default='us-east-1',
        help='AWS region (default: us-east-1)'
    )
    
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help='Show what would be deleted without actually deleting'
    )
    
    args = parser.parse_args()
    
    # Confirm deletion if not dry run
    if not args.dry_run:
        filter_str = f"app_id={args.app_id}" if args.app_id else f"prefix={args.prefix}"
        print(f"\n⚠️  WARNING: This will DELETE all ECS resources ({filter_str}) in account {args.aws_account_id}")
        print("This action cannot be undone!\n")
        
        confirm = input("Type 'DELETE' to confirm: ")
        if confirm != 'DELETE':
            print("Aborted.")
            return
    
    try:
        cleaner = ECSResourceCleaner(
            aws_account_id=args.aws_account_id,
            region=args.region,
            dry_run=args.dry_run
        )
        
        cleaner.cleanup_all(
            prefix=args.prefix,
            app_id=args.app_id
        )
        
    except Exception as e:
        print(f"\n✗ Cleanup failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
