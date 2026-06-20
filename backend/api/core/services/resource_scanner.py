"""
Resource Scanner Service - Scans AWS resources in tenant accounts.

Provides methods to scan and inventory all AWS resources:
- S3 buckets
- CloudFront distributions
- EC2 instances
- RDS databases
- Lambda functions
"""

import boto3
from typing import Dict, List, Optional
from datetime import datetime


class ResourceScanner:
    """Service for scanning AWS resources in tenant accounts."""
    
    def scan_s3_buckets(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all S3 buckets in the account.
        
        Returns:
            List of bucket details with size and file count
        """
        s3 = session.client('s3')
        cloudwatch = session.client('cloudwatch')
        
        try:
            response = s3.list_buckets()
            buckets = []
            
            for bucket_info in response.get('Buckets', []):
                bucket_name = bucket_info['Name']
                created = bucket_info['CreationDate'].isoformat()
                
                # Get bucket size and object count
                try:
                    # Get bucket location
                    location = s3.get_bucket_location(Bucket=bucket_name)
                    region = location.get('LocationConstraint') or 'us-east-1'
                    
                    # Count objects
                    paginator = s3.get_paginator('list_objects_v2')
                    object_count = 0
                    total_size = 0
                    
                    for page in paginator.paginate(Bucket=bucket_name):
                        object_count += page.get('KeyCount', 0)
                        for obj in page.get('Contents', []):
                            total_size += obj.get('Size', 0)
                    
                    buckets.append({
                        'name': bucket_name,
                        'created': created,
                        'region': region,
                        'object_count': object_count,
                        'size_bytes': total_size,
                        'size_mb': round(total_size / (1024 * 1024), 2),
                        'size_gb': round(total_size / (1024 * 1024 * 1024), 2)
                    })
                    
                except Exception as e:
                    print(f"⚠ Error scanning bucket {bucket_name}: {e}")
                    buckets.append({
                        'name': bucket_name,
                        'created': created,
                        'region': 'unknown',
                        'object_count': 0,
                        'size_bytes': 0,
                        'size_mb': 0,
                        'size_gb': 0,
                        'error': str(e)
                    })
            
            return buckets
            
        except Exception as e:
            print(f"✗ Error listing S3 buckets: {e}")
            return []
    
    def scan_cloudfront_distributions(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all CloudFront distributions.
        
        Returns:
            List of distribution details
        """
        cloudfront = session.client('cloudfront')
        
        try:
            response = cloudfront.list_distributions()
            
            if 'DistributionList' not in response or 'Items' not in response['DistributionList']:
                return []
            
            distributions = []
            
            for dist in response['DistributionList']['Items']:
                distributions.append({
                    'id': dist['Id'],
                    'domain': dist['DomainName'],
                    'status': dist['Status'],
                    'enabled': dist['Enabled'],
                    'comment': dist.get('Comment', ''),
                    'origins': [
                        {
                            'id': origin['Id'],
                            'domain': origin['DomainName']
                        }
                        for origin in dist.get('Origins', {}).get('Items', [])
                    ],
                    'price_class': dist.get('PriceClass', 'PriceClass_All'),
                    'last_modified': dist.get('LastModifiedTime', '').isoformat() if dist.get('LastModifiedTime') else None
                })
            
            return distributions
            
        except Exception as e:
            print(f"✗ Error listing CloudFront distributions: {e}")
            return []
    
    def scan_ec2_instances(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all EC2 instances.
        
        Returns:
            List of instance details
        """
        ec2 = session.client('ec2')
        
        try:
            response = ec2.describe_instances()
            instances = []
            
            for reservation in response.get('Reservations', []):
                for instance in reservation.get('Instances', []):
                    # Get instance name from tags
                    name = 'N/A'
                    for tag in instance.get('Tags', []):
                        if tag['Key'] == 'Name':
                            name = tag['Value']
                            break
                    
                    instances.append({
                        'instance_id': instance['InstanceId'],
                        'name': name,
                        'instance_type': instance['InstanceType'],
                        'state': instance['State']['Name'],
                        'availability_zone': instance['Placement']['AvailabilityZone'],
                        'public_ip': instance.get('PublicIpAddress'),
                        'private_ip': instance.get('PrivateIpAddress'),
                        'launch_time': instance['LaunchTime'].isoformat(),
                        'platform': instance.get('Platform', 'linux')
                    })
            
            return instances
            
        except Exception as e:
            print(f"✗ Error listing EC2 instances: {e}")
            return []
    
    def scan_rds_databases(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all RDS database instances.
        
        Returns:
            List of database details
        """
        rds = session.client('rds')
        
        try:
            response = rds.describe_db_instances()
            databases = []
            
            for db in response.get('DBInstances', []):
                databases.append({
                    'instance_id': db['DBInstanceIdentifier'],
                    'instance_class': db['DBInstanceClass'],
                    'engine': db['Engine'],
                    'engine_version': db['EngineVersion'],
                    'status': db['DBInstanceStatus'],
                    'endpoint': db.get('Endpoint', {}).get('Address'),
                    'port': db.get('Endpoint', {}).get('Port'),
                    'allocated_storage': db['AllocatedStorage'],
                    'storage_type': db.get('StorageType', 'gp2'),
                    'availability_zone': db.get('AvailabilityZone'),
                    'multi_az': db.get('MultiAZ', False),
                    'created': db.get('InstanceCreateTime', '').isoformat() if db.get('InstanceCreateTime') else None
                })
            
            return databases
            
        except Exception as e:
            print(f"✗ Error listing RDS databases: {e}")
            return []
    
    def scan_lambda_functions(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all Lambda functions.
        
        Returns:
            List of function details
        """
        lambda_client = session.client('lambda')
        
        try:
            response = lambda_client.list_functions()
            functions = []
            
            for func in response.get('Functions', []):
                functions.append({
                    'name': func['FunctionName'],
                    'runtime': func['Runtime'],
                    'handler': func['Handler'],
                    'code_size': func['CodeSize'],
                    'memory': func['MemorySize'],
                    'timeout': func['Timeout'],
                    'last_modified': func['LastModified']
                })
            
            return functions
            
        except Exception as e:
            print(f"✗ Error listing Lambda functions: {e}")
            return []
    
    def scan_ecs_clusters(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all ECS clusters.
        
        Returns:
            List of cluster details
        """
        ecs = session.client('ecs')
        
        try:
            # List cluster ARNs
            response = ecs.list_clusters()
            cluster_arns = response.get('clusterArns', [])
            
            if not cluster_arns:
                return []
            
            # Describe clusters
            clusters_response = ecs.describe_clusters(clusters=cluster_arns, include=['STATISTICS'])
            clusters = []
            
            for cluster in clusters_response.get('clusters', []):
                clusters.append({
                    'name': cluster['clusterName'],
                    'arn': cluster['clusterArn'],
                    'status': cluster['status'],
                    'running_tasks': cluster.get('runningTasksCount', 0),
                    'pending_tasks': cluster.get('pendingTasksCount', 0),
                    'active_services': cluster.get('activeServicesCount', 0),
                    'registered_instances': cluster.get('registeredContainerInstancesCount', 0)
                })
            
            return clusters
            
        except Exception as e:
            print(f"✗ Error listing ECS clusters: {e}")
            return []
    
    def scan_ecs_services(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all ECS services across all clusters.
        
        Returns:
            List of service details
        """
        ecs = session.client('ecs')
        
        try:
            # Get all clusters
            clusters_response = ecs.list_clusters()
            cluster_arns = clusters_response.get('clusterArns', [])
            
            all_services = []
            
            for cluster_arn in cluster_arns:
                # List services in cluster
                services_response = ecs.list_services(cluster=cluster_arn)
                service_arns = services_response.get('serviceArns', [])
                
                if not service_arns:
                    continue
                
                # Describe services
                services_detail = ecs.describe_services(cluster=cluster_arn, services=service_arns)
                
                for service in services_detail.get('services', []):
                    all_services.append({
                        'name': service['serviceName'],
                        'arn': service['serviceArn'],
                        'cluster': cluster_arn.split('/')[-1],
                        'status': service['status'],
                        'desired_count': service.get('desiredCount', 0),
                        'running_count': service.get('runningCount', 0),
                        'pending_count': service.get('pendingCount', 0),
                        'launch_type': service.get('launchType', 'FARGATE'),
                        'task_definition': service.get('taskDefinition', '').split('/')[-1],
                        'created_at': service.get('createdAt', '').isoformat() if service.get('createdAt') else None
                    })
            
            return all_services
            
        except Exception as e:
            print(f"✗ Error listing ECS services: {e}")
            return []
    
    def scan_ecs_task_definitions(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all ECS task definitions.
        
        Returns:
            List of task definition details
        """
        ecs = session.client('ecs')
        
        try:
            # List task definition families
            families_response = ecs.list_task_definition_families(status='ACTIVE')
            families = families_response.get('families', [])
            
            task_definitions = []
            
            for family in families:
                # Get latest task definition for each family
                latest_response = ecs.list_task_definitions(
                    familyPrefix=family,
                    status='ACTIVE',
                    sort='DESC',
                    maxResults=1
                )
                
                task_def_arns = latest_response.get('taskDefinitionArns', [])
                
                if task_def_arns:
                    # Describe task definition
                    task_def_response = ecs.describe_task_definition(taskDefinition=task_def_arns[0])
                    task_def = task_def_response.get('taskDefinition', {})
                    
                    # Calculate total CPU and memory
                    total_cpu = int(task_def.get('cpu', '0'))
                    total_memory = int(task_def.get('memory', '0'))
                    
                    task_definitions.append({
                        'family': family,
                        'revision': task_def.get('revision'),
                        'arn': task_def.get('taskDefinitionArn'),
                        'status': task_def.get('status'),
                        'cpu': total_cpu,
                        'memory': total_memory,
                        'network_mode': task_def.get('networkMode'),
                        'requires_compatibilities': task_def.get('requiresCompatibilities', []),
                        'container_count': len(task_def.get('containerDefinitions', []))
                    })
            
            return task_definitions
            
        except Exception as e:
            print(f"✗ Error listing ECS task definitions: {e}")
            return []
    
    def scan_ecr_repositories(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all ECR repositories.
        
        Returns:
            List of repository details
        """
        ecr = session.client('ecr')
        
        try:
            response = ecr.describe_repositories()
            repositories = []
            
            for repo in response.get('repositories', []):
                # Get image count
                try:
                    images_response = ecr.list_images(repositoryName=repo['repositoryName'])
                    image_count = len(images_response.get('imageIds', []))
                except Exception:
                    image_count = 0
                
                repositories.append({
                    'name': repo['repositoryName'],
                    'arn': repo['repositoryArn'],
                    'uri': repo['repositoryUri'],
                    'created_at': repo.get('createdAt', '').isoformat() if repo.get('createdAt') else None,
                    'image_count': image_count
                })
            
            return repositories
            
        except Exception as e:
            print(f"✗ Error listing ECR repositories: {e}")
            return []
    
    def scan_load_balancers(self, session: boto3.Session) -> List[Dict]:
        """
        Scan all Application Load Balancers.
        
        Returns:
            List of load balancer details
        """
        elbv2 = session.client('elbv2')
        
        try:
            response = elbv2.describe_load_balancers()
            load_balancers = []
            
            for lb in response.get('LoadBalancers', []):
                # Only include ALBs (not NLBs or CLBs)
                if lb.get('Type') == 'application':
                    load_balancers.append({
                        'name': lb['LoadBalancerName'],
                        'arn': lb['LoadBalancerArn'],
                        'dns_name': lb['DNSName'],
                        'state': lb.get('State', {}).get('Code'),
                        'type': lb.get('Type'),
                        'scheme': lb.get('Scheme'),
                        'vpc_id': lb.get('VpcId'),
                        'availability_zones': [az['ZoneName'] for az in lb.get('AvailabilityZones', [])],
                        'created_at': lb.get('CreatedTime', '').isoformat() if lb.get('CreatedTime') else None
                    })
            
            return load_balancers
            
        except Exception as e:
            print(f"✗ Error listing load balancers: {e}")
            return []
    
    def scan_all_resources(self, session: boto3.Session) -> Dict:
        """
        Scan all resource types.
        
        Returns:
            Dictionary with all resource types
        """
        return {
            's3_buckets': self.scan_s3_buckets(session),
            'cloudfront_distributions': self.scan_cloudfront_distributions(session),
            'ec2_instances': self.scan_ec2_instances(session),
            'rds_databases': self.scan_rds_databases(session),
            'lambda_functions': self.scan_lambda_functions(session),
            'ecs_clusters': self.scan_ecs_clusters(session),
            'ecs_services': self.scan_ecs_services(session),
            'ecs_task_definitions': self.scan_ecs_task_definitions(session),
            'ecr_repositories': self.scan_ecr_repositories(session),
            'load_balancers': self.scan_load_balancers(session)
        }
