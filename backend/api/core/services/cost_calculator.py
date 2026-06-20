"""
Cost Calculator Service - Estimates AWS costs for resources.

Provides cost estimation for:
- S3 storage and requests
- CloudFront data transfer and requests
- EC2 instances
- RDS databases
- Lambda invocations
"""

from typing import Dict, List
from core.aws_pricing import get_pricing


class CostCalculator:
    """Service for calculating AWS resource costs."""

    def __init__(self):
        self.pricing = get_pricing()
        self.HOURS_PER_MONTH = self.pricing.HOURS_PER_MONTH
    
    def calculate_s3_cost(self, buckets: List[Dict]) -> Dict:
        """
        Calculate S3 costs based on storage and estimated requests.
        
        Args:
            buckets: List of bucket details from ResourceScanner
            
        Returns:
            Cost breakdown dict
        """
        total_storage_gb = sum(bucket.get('size_gb', 0) for bucket in buckets)
        
        # Estimate requests (very rough estimate)
        # Assume 1000 GET requests per GB per month
        estimated_get_requests = total_storage_gb * 1000
        estimated_put_requests = total_storage_gb * 100  # 10% of GETs
        
        storage_cost = total_storage_gb * self.pricing.get("s3_storage_standard_per_gb")
        get_cost = (estimated_get_requests / 1000) * self.pricing.get("s3_requests_get_per_1000")
        put_cost = (estimated_put_requests / 1000) * self.pricing.get("s3_requests_put_per_1000")
        
        total_cost = storage_cost + get_cost + put_cost
        
        return {
            'storage_gb': round(total_storage_gb, 2),
            'storage_cost': round(storage_cost, 2),
            'request_cost': round(get_cost + put_cost, 2),
            'total_cost': round(total_cost, 2),
            'bucket_count': len(buckets)
        }
    
    def calculate_cloudfront_cost(self, distributions: List[Dict]) -> Dict:
        """
        Calculate CloudFront costs based on distributions.
        
        Args:
            distributions: List of distribution details
            
        Returns:
            Cost breakdown dict
        """
        enabled_count = sum(1 for d in distributions if d.get('enabled', False))
        
        # Estimate data transfer (very rough)
        # Assume 10 GB per enabled distribution per month
        estimated_data_transfer_gb = enabled_count * 10
        
        # Estimate requests
        # Assume 100,000 HTTPS requests per distribution per month
        estimated_requests = enabled_count * 100000
        
        data_transfer_cost = estimated_data_transfer_gb * self.pricing.get("cloudfront_transfer_first_10tb_per_gb")
        request_cost = (estimated_requests / 10000) * self.pricing.get("cloudfront_requests_https_per_10000")
        
        total_cost = data_transfer_cost + request_cost
        
        return {
            'distribution_count': len(distributions),
            'enabled_count': enabled_count,
            'estimated_data_transfer_gb': estimated_data_transfer_gb,
            'data_transfer_cost': round(data_transfer_cost, 2),
            'request_cost': round(request_cost, 2),
            'total_cost': round(total_cost, 2)
        }
    
    def calculate_ec2_cost(self, instances: List[Dict]) -> Dict:
        """
        Calculate EC2 costs based on instance types and states.
        
        Args:
            instances: List of instance details
            
        Returns:
            Cost breakdown dict
        """
        total_cost = 0
        running_instances = []
        
        for instance in instances:
            instance_type = instance.get('instance_type', 't3.micro')
            state = instance.get('state', 'stopped')
            
            if state == 'running':
                monthly_cost = self.pricing.ec2_monthly(instance_type)
                total_cost += monthly_cost
                
                running_instances.append({
                    'instance_id': instance.get('instance_id'),
                    'instance_type': instance_type,
                    'monthly_cost': round(monthly_cost, 2)
                })
        
        return {
            'instance_count': len(instances),
            'running_count': len(running_instances),
            'total_cost': round(total_cost, 2),
            'instances': running_instances
        }
    
    def calculate_rds_cost(self, databases: List[Dict]) -> Dict:
        """
        Calculate RDS costs based on instance types and storage.
        
        Args:
            databases: List of database details
            
        Returns:
            Cost breakdown dict
        """
        total_cost = 0
        active_databases = []
        
        for db in databases:
            instance_class = db.get('instance_class', 'db.t3.micro')
            status = db.get('status', 'stopped')
            storage_gb = db.get('allocated_storage', 20)
            
            if status == 'available':
                # Instance cost
                instance_cost = self.pricing.rds_hourly(instance_class) * self.HOURS_PER_MONTH
                storage_cost = storage_gb * self.pricing.get("rds_storage_gp3_per_gb")
                
                monthly_cost = instance_cost + storage_cost
                total_cost += monthly_cost
                
                active_databases.append({
                    'instance_id': db.get('instance_id'),
                    'instance_class': instance_class,
                    'storage_gb': storage_gb,
                    'monthly_cost': round(monthly_cost, 2)
                })
        
        return {
            'database_count': len(databases),
            'active_count': len(active_databases),
            'total_cost': round(total_cost, 2),
            'databases': active_databases
        }
    
    def calculate_lambda_cost(self, functions: List[Dict]) -> Dict:
        """
        Calculate Lambda costs (rough estimate).
        
        Args:
            functions: List of function details
            
        Returns:
            Cost breakdown dict
        """
        # Very rough estimate
        # Assume 10,000 invocations per function per month
        # Assume average 512 MB memory and 1 second duration
        
        function_count = len(functions)
        estimated_invocations = function_count * 10000
        
        request_cost = (estimated_invocations / 1000000) * self.pricing.get("lambda_requests_per_million")

        # Compute cost (512 MB * 1 second * invocations)
        gb_seconds = (0.5 * 1 * estimated_invocations)
        compute_cost = gb_seconds * self.pricing.get("lambda_compute_per_gb_second")
        
        total_cost = request_cost + compute_cost
        
        return {
            'function_count': function_count,
            'estimated_invocations': estimated_invocations,
            'request_cost': round(request_cost, 2),
            'compute_cost': round(compute_cost, 2),
            'total_cost': round(total_cost, 2)
        }
    
    def calculate_ecs_cost(self, services: List[Dict], task_definitions: List[Dict]) -> Dict:
        """
        Calculate ECS Fargate costs based on services and task definitions.
        
        Args:
            services: List of ECS service details
            task_definitions: List of task definition details
            
        Returns:
            Cost breakdown dict
        """
        # Create task definition lookup
        task_def_map = {td['family']: td for td in task_definitions}
        
        total_cost = 0
        service_costs = []
        
        for service in services:
            if service.get('status') != 'ACTIVE':
                continue
            
            # Get task definition
            task_def_family = service.get('task_definition', '').split(':')[0]
            task_def = task_def_map.get(task_def_family, {})
            
            # Get CPU and memory (in vCPU and GB)
            cpu_vcpu = int(task_def.get('cpu', 256)) / 1024  # Convert from CPU units to vCPU
            memory_gb = int(task_def.get('memory', 512)) / 1024  # Convert from MB to GB
            
            # Calculate cost per task per month
            running_count = service.get('running_count', 0)
            
            cpu_cost_per_task = cpu_vcpu * self.pricing.get("fargate_vcpu_per_hour") * self.HOURS_PER_MONTH
            memory_cost_per_task = memory_gb * self.pricing.get("fargate_gb_per_hour") * self.HOURS_PER_MONTH
            
            task_cost_monthly = cpu_cost_per_task + memory_cost_per_task
            service_cost = task_cost_monthly * running_count
            
            total_cost += service_cost
            
            service_costs.append({
                'service_name': service.get('name'),
                'cluster': service.get('cluster'),
                'running_count': running_count,
                'cpu_vcpu': cpu_vcpu,
                'memory_gb': memory_gb,
                'monthly_cost': round(service_cost, 2)
            })
        
        return {
            'service_count': len(services),
            'active_service_count': len([s for s in services if s.get('status') == 'ACTIVE']),
            'total_cost': round(total_cost, 2),
            'services': service_costs
        }
    
    def calculate_alb_cost(self, load_balancers: List[Dict]) -> Dict:
        """
        Calculate Application Load Balancer costs.
        
        Args:
            load_balancers: List of ALB details
            
        Returns:
            Cost breakdown dict
        """
        active_albs = [lb for lb in load_balancers if lb.get('state') == 'active']
        
        # Base ALB cost
        alb_cost = len(active_albs) * self.pricing.get("elb_alb_per_hour") * self.HOURS_PER_MONTH

        # Estimate LCU cost (very rough - assume 1 LCU per ALB)
        lcu_cost = len(active_albs) * self.pricing.get("elb_alb_lcu_per_hour") * self.HOURS_PER_MONTH
        
        total_cost = alb_cost + lcu_cost
        
        return {
            'alb_count': len(load_balancers),
            'active_count': len(active_albs),
            'alb_cost': round(alb_cost, 2),
            'lcu_cost': round(lcu_cost, 2),
            'total_cost': round(total_cost, 2)
        }
    
    def calculate_total_cost(self, resources: Dict) -> Dict:
        """
        Calculate total cost across all resource types.
        
        Args:
            resources: Dict with all resource types from ResourceScanner
            
        Returns:
            Complete cost breakdown
        """
        s3_cost = self.calculate_s3_cost(resources.get('s3_buckets', []))
        cf_cost = self.calculate_cloudfront_cost(resources.get('cloudfront_distributions', []))
        ec2_cost = self.calculate_ec2_cost(resources.get('ec2_instances', []))
        rds_cost = self.calculate_rds_cost(resources.get('rds_databases', []))
        lambda_cost = self.calculate_lambda_cost(resources.get('lambda_functions', []))
        ecs_cost = self.calculate_ecs_cost(
            resources.get('ecs_services', []),
            resources.get('ecs_task_definitions', [])
        )
        alb_cost = self.calculate_alb_cost(resources.get('load_balancers', []))
        
        total_monthly_cost = (
            s3_cost['total_cost'] +
            cf_cost['total_cost'] +
            ec2_cost['total_cost'] +
            rds_cost['total_cost'] +
            lambda_cost['total_cost'] +
            ecs_cost['total_cost'] +
            alb_cost['total_cost']
        )
        
        return {
            'total_monthly_cost': round(total_monthly_cost, 2),
            'breakdown': {
                's3': s3_cost,
                'cloudfront': cf_cost,
                'ec2': ec2_cost,
                'rds': rds_cost,
                'lambda': lambda_cost,
                'ecs': ecs_cost,
                'alb': alb_cost
            },
            'resource_counts': {
                's3_buckets': len(resources.get('s3_buckets', [])),
                'cloudfront_distributions': len(resources.get('cloudfront_distributions', [])),
                'ec2_instances': len(resources.get('ec2_instances', [])),
                'rds_databases': len(resources.get('rds_databases', [])),
                'lambda_functions': len(resources.get('lambda_functions', [])),
                'ecs_clusters': len(resources.get('ecs_clusters', [])),
                'ecs_services': len(resources.get('ecs_services', [])),
                'ecr_repositories': len(resources.get('ecr_repositories', [])),
                'load_balancers': len(resources.get('load_balancers', []))
            }
        }
