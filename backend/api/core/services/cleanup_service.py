"""
Cleanup Service - Programmatic cleanup of AWS resources

This service can be used from API endpoints to clean up resources.
"""

import hashlib as _hl

import boto3
from typing import Dict, List, Optional
from botocore.exceptions import ClientError
import time


class CleanupService:
    """Service for cleaning up AWS deployment resources."""
    
    def __init__(self, session: boto3.Session):
        """
        Initialize cleanup service with AWS session.
        
        Args:
            session: Boto3 session with credentials for user's account
        """
        self.ecs = session.client('ecs')
        self.ecr = session.client('ecr')
        self.elbv2 = session.client('elbv2')
        self.logs = session.client('logs')
        self.iam = session.client('iam')
        self.s3 = session.client('s3')
        self.cloudfront = session.client('cloudfront')
        self.ec2 = session.client('ec2')
        self.rds = session.client('rds')
        self.secrets = session.client('secretsmanager')
    
    async def cleanup_application(
        self,
        app_id: str,
        deployment_type: str,
        resources: Dict,
        progress_callback=None
    ) -> Dict:
        """
        Clean up all resources for a specific application.
        
        Args:
            app_id: Application ID
            deployment_type: Type of deployment (static_site, ecs_app, etc.)
            resources: Dict of resource identifiers from deployment
            progress_callback: Optional async callback(resource_type, current, total, message)
            
        Returns:
            Dict with cleanup results
        """
        results = {
            'app_id': app_id,
            'deployment_type': deployment_type,
            'deleted_resources': [],
            'failed_resources': [],
        }
        
        if deployment_type == 'static_site':
            await self._cleanup_static_site(app_id, resources, results, progress_callback)
        elif deployment_type in ('ecs_app', 'ecs_with_db'):
            await self._cleanup_ecs_deployment(app_id, resources, results, progress_callback)
        elif deployment_type in ('ec2_app', 'ec2_with_db'):
            await self._cleanup_ec2_deployment(app_id, resources, results, progress_callback)
        
        return results
    
    async def _cleanup_static_site(
        self,
        app_id: str,
        resources: Dict,
        results: Dict,
        progress_callback=None
    ):
        """Clean up S3 + CloudFront deployment."""
        
        total_resources = 2  # CloudFront + S3
        current = 0
        
        # Delete CloudFront distribution
        dist_id = resources.get('cloudfront_distribution_id')
        if dist_id:
            await self._delete_cloudfront_distribution(dist_id, results, progress_callback)
        
        # Delete S3 bucket
        # Support both old key (bucket_name) and new key (s3_bucket_name)
        bucket_name = resources.get('s3_bucket_name') or resources.get('bucket_name')
        if bucket_name:
            try:
                if progress_callback:
                    await progress_callback('s3', current, total_resources,
                                          f"Deleting S3 bucket objects...")

                # Delete all objects first (handle pagination > 1000)
                paginator = self.s3.get_paginator('list_objects_v2')
                for page in paginator.paginate(Bucket=bucket_name):
                    if 'Contents' in page:
                        objects = [{'Key': obj['Key']} for obj in page['Contents']]
                        if objects:
                            self.s3.delete_objects(
                                Bucket=bucket_name,
                                Delete={'Objects': objects}
                            )

                # Delete bucket
                self.s3.delete_bucket(Bucket=bucket_name)
                results['deleted_resources'].append(f"s3:{bucket_name}")

                if progress_callback:
                    await progress_callback('s3', current, total_resources,
                                          f"S3 bucket deleted")

            except ClientError as e:
                results['failed_resources'].append(f"s3:{bucket_name} - {str(e)}")
                if progress_callback:
                    await progress_callback('s3', current, total_resources,
                                          f"Failed to delete S3: {str(e)}")
    
    async def _cleanup_ecs_deployment(
        self,
        app_id: str,
        resources: Dict,
        results: Dict,
        progress_callback=None
    ):
        """Clean up ECS deployment with full resource coverage."""

        total_resources = 14
        current = 0
        _short_id = _hl.md5(app_id.encode()).hexdigest()[:12]

        # ── Resolve resource keys (support old + new keys) ────────────
        service_arn = resources.get('ecs_service_arn') or resources.get('service_arn')
        cluster_arn = resources.get('ecs_cluster_arn') or resources.get('cluster_arn')
        cluster_name = resources.get('ecs_cluster_name')
        service_name = resources.get('ecs_service_name')
        alb_arn = resources.get('load_balancer_arn')
        tg_arn = resources.get('target_group_arn')
        listener_arn = resources.get('alb_listener_arn')
        task_def_arn = resources.get('task_definition_arn')
        ecr_repo_name = resources.get('ecr_repository_name')
        if not ecr_repo_name:
            # Try to extract name from URI
            ecr_uri = resources.get('ecr_repository_uri', '')
            ecr_repo_name = ecr_uri.split('/')[-1] if '/' in ecr_uri else ecr_uri
        sg_id = resources.get('security_group_id')
        vpc_id = resources.get('vpc_id')
        rds_name = resources.get('rds_instance_name')
        rds_engine = resources.get('rds_engine')
        log_group_name = resources.get('log_group_name')

        # ── Delete ECS service ────────────────────────────────────────
        if service_arn and cluster_arn:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('ecs_service', current, total_resources,
                                          "Scaling down ECS service...")
                self.ecs.update_service(
                    cluster=cluster_arn,
                    service=service_arn,
                    desiredCount=0
                )
                self.ecs.delete_service(
                    cluster=cluster_arn,
                    service=service_arn,
                    force=True
                )
                results['deleted_resources'].append(f"ecs_service:{service_arn}")
                if progress_callback:
                    await progress_callback('ecs_service', current, total_resources,
                                          "ECS service deleted")
            except ClientError as e:
                results['failed_resources'].append(f"ecs_service - {str(e)}")
                if progress_callback:
                    await progress_callback('ecs_service', current, total_resources,
                                          f"Failed: {str(e)}")

        time.sleep(5)

        # ── Delete ALB listener first (before ALB itself) ──────────────
        if listener_arn:
            try:
                current += 1
                self.elbv2.delete_listener(ListenerArn=listener_arn)
                results['deleted_resources'].append(f"alb_listener:{listener_arn}")
            except ClientError as e:
                if e.response['Error']['Code'] != 'ListenerNotFound':
                    results['failed_resources'].append(f"alb_listener - {str(e)}")
        else:
            # Fallback: try to discover listener from ALB ARN
            if alb_arn:
                try:
                    listeners = self.elbv2.describe_listeners(LoadBalancerArn=alb_arn)
                    for listener in listeners.get('Listeners', []):
                        self.elbv2.delete_listener(ListenerArn=listener['ListenerArn'])
                        results['deleted_resources'].append(f"alb_listener:{listener['ListenerArn']}")
                except ClientError:
                    pass

        # ── Delete load balancer ──────────────────────────────────────
        if alb_arn:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('alb', current, total_resources,
                                          "Deleting load balancer...")
                self.elbv2.delete_load_balancer(LoadBalancerArn=alb_arn)
                results['deleted_resources'].append(f"alb:{alb_arn}")
                if progress_callback:
                    await progress_callback('alb', current, total_resources,
                                          "Load balancer deleted")
            except ClientError as e:
                results['failed_resources'].append(f"alb - {str(e)}")
                if progress_callback:
                    await progress_callback('alb', current, total_resources,
                                          f"Failed: {str(e)}")

        # ── Delete target group ───────────────────────────────────────
        if tg_arn:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('target_group', current, total_resources,
                                          "Deleting target group...")
                time.sleep(10)
                self.elbv2.delete_target_group(TargetGroupArn=tg_arn)
                results['deleted_resources'].append(f"target_group:{tg_arn}")
                if progress_callback:
                    await progress_callback('target_group', current, total_resources,
                                          "Target group deleted")
            except ClientError as e:
                results['failed_resources'].append(f"target_group - {str(e)}")
                if progress_callback:
                    await progress_callback('target_group', current, total_resources,
                                          f"Failed: {str(e)}")

        # ── Deregister task definition ────────────────────────────────
        if task_def_arn:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('task_definition', current, total_resources,
                                          "Deregistering task definition...")
                self.ecs.deregister_task_definition(taskDefinition=task_def_arn)
                results['deleted_resources'].append(f"task_def:{task_def_arn}")
                if progress_callback:
                    await progress_callback('task_definition', current, total_resources,
                                          "Task definition deregistered")
            except ClientError as e:
                results['failed_resources'].append(f"task_def - {str(e)}")
                if progress_callback:
                    await progress_callback('task_definition', current, total_resources,
                                          f"Failed: {str(e)}")

        # ── Delete ECS cluster ──────────────────────────────────────
        if cluster_arn:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('ecs_cluster', current, total_resources,
                                          "Deleting ECS cluster...")
                self.ecs.delete_cluster(cluster=cluster_arn)
                results['deleted_resources'].append(f"cluster:{cluster_arn}")
                if progress_callback:
                    await progress_callback('ecs_cluster', current, total_resources,
                                          "ECS cluster deleted")
            except ClientError as e:
                results['failed_resources'].append(f"cluster - {str(e)}")
                if progress_callback:
                    await progress_callback('ecs_cluster', current, total_resources,
                                          f"Failed: {str(e)}")

        # ── Delete ECR repository ─────────────────────────────────────
        if ecr_repo_name:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('ecr', current, total_resources,
                                          "Deleting ECR repository...")
                self.ecr.delete_repository(repositoryName=ecr_repo_name, force=True)
                results['deleted_resources'].append(f"ecr:{ecr_repo_name}")
                if progress_callback:
                    await progress_callback('ecr', current, total_resources,
                                          "ECR repository deleted")
            except ClientError as e:
                results['failed_resources'].append(f"ecr - {str(e)}")
                if progress_callback:
                    await progress_callback('ecr', current, total_resources,
                                          f"Failed: {str(e)}")

        # ── Delete CloudWatch log group ─────────────────────────────
        log_group = log_group_name or f"/ecs/opsynth-{app_id}"
        try:
            current += 1
            if progress_callback:
                await progress_callback('logs', current, total_resources,
                                      "Deleting CloudWatch logs...")
            self.logs.delete_log_group(logGroupName=log_group)
            results['deleted_resources'].append(f"logs:{log_group}")
            if progress_callback:
                await progress_callback('logs', current, total_resources,
                                      "CloudWatch logs deleted")
        except ClientError as e:
            results['failed_resources'].append(f"logs - {str(e)}")
            if progress_callback:
                await progress_callback('logs', current, total_resources,
                                      f"Failed: {str(e)}")

        # ── Delete IAM roles (use correct _short_id derivation) ──────
        for role_suffix in ['execution', 'task']:
            role_name = f"opsynth-ecs-{role_suffix}-{_short_id}"
            try:
                current += 1
                if progress_callback:
                    await progress_callback('iam_role', current, total_resources,
                                          f"Deleting IAM role {role_suffix}...")
                # Detach policies
                attached = self.iam.list_attached_role_policies(RoleName=role_name)
                for policy in attached.get('AttachedPolicies', []):
                    self.iam.detach_role_policy(RoleName=role_name, PolicyArn=policy['PolicyArn'])
                # Detach inline policies
                inline = self.iam.list_role_policies(RoleName=role_name)
                for policy_name in inline.get('PolicyNames', []):
                    self.iam.delete_role_policy(RoleName=role_name, PolicyName=policy_name)
                # Delete role
                self.iam.delete_role(RoleName=role_name)
                results['deleted_resources'].append(f"iam_role:{role_name}")
                if progress_callback:
                    await progress_callback('iam_role', current, total_resources,
                                          f"IAM role {role_suffix} deleted")
            except ClientError as e:
                if e.response['Error']['Code'] != 'NoSuchEntity':
                    results['failed_resources'].append(f"iam_role:{role_name} - {str(e)}")
                    if progress_callback:
                        await progress_callback('iam_role', current, total_resources,
                                              f"Failed: {str(e)}")

        # ── Delete security group ───────────────────────────────────
        if sg_id:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('security_group', current, total_resources,
                                          "Deleting security group...")
                self.ec2.delete_security_group(GroupId=sg_id)
                results['deleted_resources'].append(f"security_group:{sg_id}")
                if progress_callback:
                    await progress_callback('security_group', current, total_resources,
                                          "Security group deleted")
            except ClientError as e:
                if e.response['Error']['Code'] not in ('InvalidGroup.InUse', 'DependencyViolation'):
                    results['failed_resources'].append(f"security_group:{sg_id} - {str(e)}")

        # ── Delete RDS instance (if ecs_with_db) ──────────────────────
        if rds_name:
            try:
                current += 1
                if progress_callback:
                    await progress_callback('rds', current, total_resources,
                                          "Deleting RDS instance...")
                # First take a final snapshot, then delete
                self.rds.delete_db_instance(
                    DBInstanceIdentifier=rds_name,
                    SkipFinalSnapshot=False,
                    FinalDBSnapshotIdentifier=f"opsynth-final-{rds_name}"
                )
                results['deleted_resources'].append(f"rds:{rds_name}")
                if progress_callback:
                    await progress_callback('rds', current, total_resources,
                                          "RDS instance deleted")
            except ClientError as e:
                if e.response['Error']['Code'] != 'DBInstanceNotFound':
                    results['failed_resources'].append(f"rds:{rds_name} - {str(e)}")

        # ── Delete Secrets Manager secret for RDS ─────────────────────
        secret_name = f"opsynth-db-secret-{app_id[:12]}"
        try:
            current += 1
            self.secrets.delete_secret(SecretId=secret_name, ForceDeleteWithoutRecovery=True)
            results['deleted_resources'].append(f"secrets:{secret_name}")
        except ClientError as e:
            if e.response['Error']['Code'] != 'ResourceNotFoundException':
                results['failed_resources'].append(f"secrets:{secret_name} - {str(e)}")

        # ── Delete auto-created VPC resources ─────────────────────────
        vpc_owned = resources.get('vpc_owned', False)
        if vpc_owned and vpc_id:
            await self._delete_vpc_resources(app_id, vpc_id, results, progress_callback)
    
    # ── CloudFront distribution deletion ────────────────────────────
    async def _delete_cloudfront_distribution(
        self,
        dist_id: str,
        results: Dict,
        progress_callback=None
    ):
        """Disable a CloudFront distribution so a follow-up async task can delete it."""
        try:
            if progress_callback:
                await progress_callback('cloudfront', 0, 2, "Disabling CloudFront distribution...")

            config_resp = self.cloudfront.get_distribution_config(Id=dist_id)
            config = config_resp['DistributionConfig']
            etag = config_resp['ETag']

            if config.get('Enabled'):
                config['Enabled'] = False
                self.cloudfront.update_distribution(
                    Id=dist_id,
                    IfMatch=etag,
                    DistributionConfig=config
                )

            results['deleted_resources'].append(f"cloudfront_disabled:{dist_id}")
            if progress_callback:
                await progress_callback('cloudfront', 1, 2,
                                      "CloudFront distribution disabled (async delete pending)")
        except ClientError as e:
            results['failed_resources'].append(f"cloudfront:{dist_id} - {str(e)}")
            if progress_callback:
                await progress_callback('cloudfront', 1, 2,
                                      f"Failed to disable CloudFront: {str(e)}")

    # ── VPC resources cleanup ─────────────────────────────────────────
    async def _delete_vpc_resources(
        self,
        app_id: str,
        vpc_id: str,
        results: Dict,
        progress_callback=None
    ):
        """Delete auto-created VPC, IGW, subnets, route tables."""
        try:
            # Detach and delete IGW
            igws = self.ec2.describe_internet_gateways(
                Filters=[{'Name': 'attachment.vpc-id', 'Values': [vpc_id]}]
            )
            for igw in igws.get('InternetGateways', []):
                igw_id = igw['InternetGatewayId']
                self.ec2.detach_internet_gateway(InternetGatewayId=igw_id, VpcId=vpc_id)
                self.ec2.delete_internet_gateway(InternetGatewayId=igw_id)
                results['deleted_resources'].append(f"internet_gateway:{igw_id}")
        except ClientError as e:
            results['failed_resources'].append(f"internet_gateway - {str(e)}")

        try:
            # Delete subnets
            subnets = self.ec2.describe_subnets(
                Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}]
            )
            for subnet in subnets.get('Subnets', []):
                sid = subnet['SubnetId']
                self.ec2.delete_subnet(SubnetId=sid)
                results['deleted_resources'].append(f"subnet:{sid}")
        except ClientError as e:
            results['failed_resources'].append(f"subnet - {str(e)}")

        try:
            # Delete route tables (non-main)
            rts = self.ec2.describe_route_tables(
                Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}]
            )
            for rt in rts.get('RouteTables', []):
                rt_id = rt['RouteTableId']
                is_main = any(a.get('Main') for a in rt.get('Associations', []))
                if not is_main:
                    self.ec2.delete_route_table(RouteTableId=rt_id)
                    results['deleted_resources'].append(f"route_table:{rt_id}")
        except ClientError as e:
            results['failed_resources'].append(f"route_table - {str(e)}")

        try:
            # Finally delete VPC
            self.ec2.delete_vpc(VpcId=vpc_id)
            results['deleted_resources'].append(f"vpc:{vpc_id}")
        except ClientError as e:
            results['failed_resources'].append(f"vpc:{vpc_id} - {str(e)}")

    async def _cleanup_ec2_deployment(
        self,
        app_id: str,
        resources: Dict,
        results: Dict
    ):
        """Clean up EC2 deployment."""
        # EC2 path falls back to ECS in current codebase; nothing extra to clean.
        pass
    
    def cleanup_failed_deployment(
        self,
        app_id: str,
        partial_resources: Dict
    ) -> Dict:
        """
        Clean up resources from a failed deployment.
        
        This is a synchronous version for immediate cleanup.
        
        Args:
            app_id: Application ID
            partial_resources: Dict of resources that were created before failure
            
        Returns:
            Dict with cleanup results
        """
        results = {
            'app_id': app_id,
            'deleted_resources': [],
            'failed_resources': [],
        }
        
        # Clean up whatever resources exist
        for resource_type, resource_id in partial_resources.items():
            try:
                if resource_type == 'cluster_arn':
                    self.ecs.delete_cluster(cluster=resource_id)
                    results['deleted_resources'].append(f"cluster:{resource_id}")
                    
                elif resource_type == 'ecr_repository':
                    self.ecr.delete_repository(repositoryName=resource_id, force=True)
                    results['deleted_resources'].append(f"ecr:{resource_id}")
                    
                elif resource_type == 'log_group':
                    self.logs.delete_log_group(logGroupName=resource_id)
                    results['deleted_resources'].append(f"logs:{resource_id}")
                    
            except ClientError as e:
                results['failed_resources'].append(f"{resource_type}:{resource_id} - {str(e)}")
        
        return results
