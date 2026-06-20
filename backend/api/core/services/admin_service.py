"""
Admin Service - Manages admin operations for tenant oversight.

Provides methods for:
- Listing all tenants
- Getting tenant details and resources
- Cleaning up tenant resources
- Suspending/activating tenants
- Global resource summary
"""

import boto3
from typing import Dict, List, Optional
from datetime import datetime
from core.services.resource_scanner import ResourceScanner
from core.services.cost_calculator import CostCalculator
from core.services.aws_account_service import AWSAccountService


class AdminService:
    """Service for admin operations."""
    
    def __init__(self):
        self.scanner = ResourceScanner()
        self.calculator = CostCalculator()
        self.aws_service = AWSAccountService()
    
    async def list_all_tenants(self) -> List[Dict]:
        """
        List all tenants with AWS accounts.
        
        Returns:
            List of tenant summaries
        """
        from core.database.firebase import initialize_store
        
        db = initialize_store()
        
        # Get all users with AWS accounts
        users_ref = db.collection('users')
        query = users_ref.where('aws_account_id', '!=', None)
        
        tenants = []
        
        for user_doc in query.stream():
            user_data = user_doc.to_dict()
            user_id = user_doc.id
            
            # Count deployments
            deployments_query = db.collection('deployments').where('user_id', '==', user_id)
            total_deployments = len(list(deployments_query.stream()))
            
            active_deployments = len(list(
                db.collection('deployments')
                .where('user_id', '==', user_id)
                .where('status', '==', 'success')
                .stream()
            ))
            
            tenants.append({
                'tenantId': user_id,  # Frontend expects tenantId
                'name': user_data.get('displayName') or user_data.get('email', 'Unknown'),
                'email': user_data.get('email'),
                'primaryUserId': user_id,
                'subscriptionTierId': 'tier-pro',  # Default tier
                'status': 'suspended' if user_data.get('suspended', False) else 'active',
                'createdAt': user_data.get('createdAt'),
                'updatedAt': user_data.get('createdAt'),
                'aws_account_id': user_data.get('aws_account_id'),
                'aws_account_email': user_data.get('aws_account_email'),
                'aws_account_name': user_data.get('aws_account_name'),
                'primaryUser': {
                    'uid': user_id,
                    'username': user_data.get('displayName') or user_data.get('email', '').split('@')[0],
                    'email': user_data.get('email')
                },
                'usersCount': 1,  # Single user per tenant for now
                'applicationsCount': active_deployments
            })
        
        return tenants
    
    async def get_tenant_details(self, user_id: str) -> Dict:
        """
        Get detailed information about a tenant.
        
        Args:
            user_id: User ID
            
        Returns:
            Tenant details with resources and costs
        """
        from core.database.firebase import initialize_store
        
        db = initialize_store()
        
        # Get user data
        user_doc = db.collection('users').document(user_id).get()
        
        if not user_doc.exists:
            raise Exception("User not found")
        
        user_data = user_doc.to_dict()
        aws_account_id = user_data.get('aws_account_id')
        
        if not aws_account_id:
            raise Exception("User doesn't have AWS account")
        
        # Get deployments
        deployments_query = db.collection('deployments').where('user_id', '==', user_id)
        deployments = [doc.to_dict() for doc in deployments_query.stream()]
        
        # Get AWS resources
        resources = {}
        costs = {}
        
        try:
            user_session = self.aws_service.assume_user_account_role(aws_account_id)
            resources = self.scanner.scan_all_resources(user_session)
            costs = self.calculator.calculate_total_cost(resources)
        except Exception as e:
            print(f"⚠ Error scanning resources for {user_id}: {e}")
            resources = {
                's3_buckets': [],
                'cloudfront_distributions': [],
                'ec2_instances': [],
                'rds_databases': [],
                'lambda_functions': []
            }
            costs = {'total_monthly_cost': 0, 'breakdown': {}, 'resource_counts': {}}
        
        return {
            'user': {
                'user_id': user_id,
                'email': user_data.get('email'),
                'display_name': user_data.get('displayName'),
                'created_at': user_data.get('createdAt'),
                'suspended': user_data.get('suspended', False)
            },
            'aws_account': {
                'account_id': aws_account_id,
                'email': user_data.get('aws_account_email'),
                'name': user_data.get('aws_account_name'),
                'status': 'ACTIVE' if not user_data.get('suspended') else 'SUSPENDED'
            },
            'deployments': deployments,
            'resources': resources,
            'costs': costs
        }
    
    async def get_global_summary(self) -> Dict:
        """
        Get global summary of all tenants and resources.
        
        Returns:
            Global statistics
        """
        tenants = await self.list_all_tenants()
        
        total_tenants = len(tenants)
        total_deployments = sum(t.get('total_deployments', 0) for t in tenants)
        
        # Aggregate resources and costs
        total_s3 = 0
        total_cloudfront = 0
        total_ec2 = 0
        total_rds = 0
        total_cost = 0
        
        cost_by_tenant = []
        
        for tenant in tenants:
            try:
                details = await self.get_tenant_details(tenant['user_id'])
                resources = details.get('resources', {})
                costs = details.get('costs', {})
                
                total_s3 += len(resources.get('s3_buckets', []))
                total_cloudfront += len(resources.get('cloudfront_distributions', []))
                total_ec2 += len(resources.get('ec2_instances', []))
                total_rds += len(resources.get('rds_databases', []))
                
                tenant_cost = costs.get('total_monthly_cost', 0)
                total_cost += tenant_cost
                
                cost_by_tenant.append({
                    'user_id': tenant['user_id'],
                    'email': tenant['email'],
                    'cost': tenant_cost
                })
                
            except Exception as e:
                print(f"⚠ Error getting details for {tenant['user_id']}: {e}")
        
        # Sort by cost descending
        cost_by_tenant.sort(key=lambda x: x['cost'], reverse=True)
        
        return {
            'total_tenants': total_tenants,
            'total_deployments': total_deployments,
            'resources': {
                's3_buckets': total_s3,
                'cloudfront_distributions': total_cloudfront,
                'ec2_instances': total_ec2,
                'rds_databases': total_rds
            },
            'total_cost_monthly': round(total_cost, 2),
            'cost_by_tenant': cost_by_tenant[:10]  # Top 10
        }
    
    async def cleanup_tenant_resources(
        self,
        user_id: str,
        resource_type: Optional[str] = None
    ) -> Dict:
        """
        Clean up AWS resources for a tenant.
        
        Args:
            user_id: User ID
            resource_type: Optional specific resource type (s3, cloudfront, ec2, rds, ecs)
            
        Returns:
            Cleanup report
        """
        from core.database.firebase import initialize_store
        
        db = initialize_store()
        user_doc = db.collection('users').document(user_id).get()
        
        if not user_doc.exists:
            raise Exception("User not found")
        
        user_data = user_doc.to_dict()
        aws_account_id = user_data.get('aws_account_id')
        
        if not aws_account_id:
            raise Exception("User doesn't have AWS account")
        
        user_session = self.aws_service.assume_user_account_role(aws_account_id)
        
        cleanup_report = {
            's3_buckets_deleted': 0,
            'cloudfront_distributions_deleted': 0,
            'ec2_instances_terminated': 0,
            'rds_databases_deleted': 0,
            'ecs_services_deleted': 0,
            'ecs_clusters_deleted': 0,
            'ecr_repositories_deleted': 0,
            'load_balancers_deleted': 0,
            'errors': []
        }
        
        # Clean up based on resource type
        if not resource_type or resource_type == 's3':
            cleanup_report['s3_buckets_deleted'] = await self._cleanup_s3(user_session, cleanup_report['errors'])
        
        if not resource_type or resource_type == 'cloudfront':
            cleanup_report['cloudfront_distributions_deleted'] = await self._cleanup_cloudfront(user_session, cleanup_report['errors'])
        
        if not resource_type or resource_type == 'ec2':
            cleanup_report['ec2_instances_terminated'] = await self._cleanup_ec2(user_session, cleanup_report['errors'])
        
        if not resource_type or resource_type == 'rds':
            cleanup_report['rds_databases_deleted'] = await self._cleanup_rds(user_session, cleanup_report['errors'])
        
        if not resource_type or resource_type == 'ecs':
            ecs_report = await self._cleanup_ecs(user_session, cleanup_report['errors'])
            cleanup_report.update(ecs_report)
        
        return cleanup_report
    
    async def _cleanup_s3(self, session: boto3.Session, errors: List) -> int:
        """Clean up S3 buckets."""
        s3 = session.client('s3')
        s3_resource = session.resource('s3')
        
        count = 0
        try:
            response = s3.list_buckets()
            for bucket_info in response.get('Buckets', []):
                bucket_name = bucket_info['Name']
                try:
                    bucket = s3_resource.Bucket(bucket_name)
                    bucket.objects.all().delete()
                    bucket.object_versions.all().delete()
                    s3.delete_bucket(Bucket=bucket_name)
                    count += 1
                except Exception as e:
                    errors.append(f"S3 bucket {bucket_name}: {str(e)}")
        except Exception as e:
            errors.append(f"S3 listing: {str(e)}")
        
        return count
    
    async def _cleanup_cloudfront(self, session: boto3.Session, errors: List) -> int:
        """Clean up CloudFront distributions."""
        cloudfront = session.client('cloudfront')
        
        count = 0
        try:
            response = cloudfront.list_distributions()
            if 'DistributionList' in response and 'Items' in response['DistributionList']:
                for dist in response['DistributionList']['Items']:
                    dist_id = dist['Id']
                    try:
                        # Get config
                        config_response = cloudfront.get_distribution_config(Id=dist_id)
                        config = config_response['DistributionConfig']
                        etag = config_response['ETag']
                        
                        # Disable if enabled
                        if config['Enabled']:
                            config['Enabled'] = False
                            cloudfront.update_distribution(
                                Id=dist_id,
                                DistributionConfig=config,
                                IfMatch=etag
                            )
                            # Wait for deployment
                            waiter = cloudfront.get_waiter('distribution_deployed')
                            waiter.wait(Id=dist_id, WaiterConfig={'Delay': 30, 'MaxAttempts': 40})
                        
                        # Get updated ETag
                        config_response = cloudfront.get_distribution_config(Id=dist_id)
                        etag = config_response['ETag']
                        
                        # Delete
                        cloudfront.delete_distribution(Id=dist_id, IfMatch=etag)
                        count += 1
                    except Exception as e:
                        errors.append(f"CloudFront {dist_id}: {str(e)}")
        except Exception as e:
            errors.append(f"CloudFront listing: {str(e)}")
        
        return count
    
    async def _cleanup_ec2(self, session: boto3.Session, errors: List) -> int:
        """Clean up EC2 instances."""
        ec2 = session.client('ec2')
        
        count = 0
        try:
            response = ec2.describe_instances()
            instance_ids = []
            
            for reservation in response.get('Reservations', []):
                for instance in reservation.get('Instances', []):
                    if instance['State']['Name'] != 'terminated':
                        instance_ids.append(instance['InstanceId'])
            
            if instance_ids:
                ec2.terminate_instances(InstanceIds=instance_ids)
                count = len(instance_ids)
        except Exception as e:
            errors.append(f"EC2: {str(e)}")
        
        return count
    
    async def _cleanup_rds(self, session: boto3.Session, errors: List) -> int:
        """Clean up RDS databases."""
        rds = session.client('rds')
        
        count = 0
        try:
            response = rds.describe_db_instances()
            for db in response.get('DBInstances', []):
                db_id = db['DBInstanceIdentifier']
                try:
                    rds.delete_db_instance(
                        DBInstanceIdentifier=db_id,
                        SkipFinalSnapshot=True
                    )
                    count += 1
                except Exception as e:
                    errors.append(f"RDS {db_id}: {str(e)}")
        except Exception as e:
            errors.append(f"RDS listing: {str(e)}")
        
        return count
    
    async def _cleanup_ecs(self, session: boto3.Session, errors: List) -> Dict:
        """Clean up ECS resources."""
        ecs = session.client('ecs')
        ecr = session.client('ecr')
        elbv2 = session.client('elbv2')
        
        services_deleted = 0
        clusters_deleted = 0
        ecr_repos_deleted = 0
        albs_deleted = 0
        
        try:
            # Get all clusters
            clusters_response = ecs.list_clusters()
            cluster_arns = clusters_response.get('clusterArns', [])
            
            for cluster_arn in cluster_arns:
                try:
                    # List and delete services in cluster
                    services_response = ecs.list_services(cluster=cluster_arn)
                    service_arns = services_response.get('serviceArns', [])
                    
                    for service_arn in service_arns:
                        try:
                            # Update service to 0 desired count
                            ecs.update_service(
                                cluster=cluster_arn,
                                service=service_arn,
                                desiredCount=0
                            )
                            # Delete service
                            ecs.delete_service(cluster=cluster_arn, service=service_arn, force=True)
                            services_deleted += 1
                        except Exception as e:
                            errors.append(f"ECS service {service_arn}: {str(e)}")
                    
                    # Delete cluster
                    ecs.delete_cluster(cluster=cluster_arn)
                    clusters_deleted += 1
                    
                except Exception as e:
                    errors.append(f"ECS cluster {cluster_arn}: {str(e)}")
            
            # Clean up ECR repositories
            try:
                repos_response = ecr.describe_repositories()
                for repo in repos_response.get('repositories', []):
                    repo_name = repo['repositoryName']
                    try:
                        ecr.delete_repository(repositoryName=repo_name, force=True)
                        ecr_repos_deleted += 1
                    except Exception as e:
                        errors.append(f"ECR {repo_name}: {str(e)}")
            except Exception as e:
                errors.append(f"ECR listing: {str(e)}")
            
            # Clean up ALBs
            try:
                albs_response = elbv2.describe_load_balancers()
                for lb in albs_response.get('LoadBalancers', []):
                    if lb.get('Type') == 'application':
                        try:
                            elbv2.delete_load_balancer(LoadBalancerArn=lb['LoadBalancerArn'])
                            albs_deleted += 1
                        except Exception as e:
                            errors.append(f"ALB {lb['LoadBalancerName']}: {str(e)}")
            except Exception as e:
                errors.append(f"ALB listing: {str(e)}")
                
        except Exception as e:
            errors.append(f"ECS cleanup: {str(e)}")
        
        return {
            'ecs_services_deleted': services_deleted,
            'ecs_clusters_deleted': clusters_deleted,
            'ecr_repositories_deleted': ecr_repos_deleted,
            'load_balancers_deleted': albs_deleted
        }
    
    async def suspend_tenant(self, user_id: str, reason: str = None) -> Dict:
        """
        Suspend a tenant account.
        
        Marks user as suspended in Firestore. The actual AWS resource
        stoppage (scale ECS to 0, disable CloudFront) is handled by the
        Celery task admin.suspend_tenant — this method is kept for
        synchronous callers that only need the Firestore update.
        
        Args:
            user_id: User ID
            reason: Optional suspension reason
            
        Returns:
            Suspension report
        """
        from core.database.firebase import initialize_store
        
        db = initialize_store()
        
        # Update user record
        db.collection('users').document(user_id).update({
            'suspended': True,
            'suspended_at': datetime.utcnow().isoformat(),
            'suspension_reason': reason,
        })
        
        return {
            'success': True,
            'message': 'Tenant suspended successfully',
            'note': 'AWS resources will be stopped by the Celery suspend task',
        }
    
    async def activate_tenant(self, user_id: str) -> Dict:
        """
        Activate a suspended tenant account.
        
        Marks user as active in Firestore. The actual AWS resource
        restart (scale ECS back, enable CloudFront) is handled by the
        Celery task admin.activate_tenant — this method is kept for
        synchronous callers that only need the Firestore update.
        
        Args:
            user_id: User ID
            
        Returns:
            Activation report
        """
        from core.database.firebase import initialize_store
        
        db = initialize_store()
        
        # Update user record
        db.collection('users').document(user_id).update({
            'suspended': False,
            'suspended_at': None,
            'suspension_reason': None,
        })
        
        return {
            'success': True,
            'message': 'Tenant activated successfully',
            'note': 'AWS resources will be restarted by the Celery activate task',
        }
