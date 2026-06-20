"""Infrastructure Agent for handling AWS resource provisioning."""

import boto3
import json
import asyncio
import time
from typing import Any, Dict, List
from core.models import GraphState


class InfrastructureAgent:
    """Handles REAL AWS resource provisioning using boto3."""

    async def provision(
        self,
        plan: Dict[str, Any],
        state: GraphState,
        status_callback=None,
    ) -> List[Dict[str, Any]]:
        """
        Provision AWS resources according to plan.
        
        This now ACTUALLY calls AWS APIs instead of simulating.

        Args:
            plan: Deployment plan from planner node
            state: Current graph state with all context
            status_callback: Optional async callback for per-resource status updates

        Returns:
            List of provisioned resource details
        """
        # Get AWS session from state
        session = state.get("aws_session")
        if not session:
            raise Exception("No AWS session provided in state")
        
        deployment_spec = state["deployment_spec"]
        deployment_type = deployment_spec.intent.configuration.get("deployment_type")

        # Use planner output for resource ordering if available
        if plan and isinstance(plan, dict):
            resource_order = plan.get("resource_order", [])
            estimated_duration = plan.get("estimated_duration", 0)
            if resource_order:
                print(f"  → Planner resource order: {resource_order}")
            if estimated_duration:
                print(f"  → Planner estimated duration: {estimated_duration}s")
            # Store plan in state for downstream agents to reference
            state["deployment_plan"] = plan
        
        # Route to appropriate provisioning method
        if deployment_type in ("ecs_app",):
            resources = await self._provision_ecs_app(session, state, status_callback=status_callback)
        elif deployment_type == "ecs_with_db":
            resources = await self._provision_ecs_with_db(session, state, status_callback=status_callback)
        elif deployment_type == "static_site":
            resources = await self._provision_static_site(session, state, status_callback=status_callback)
        elif deployment_type == "lambda_api":
            raise Exception("lambda_api provisioning is not production-ready; choose ecs_app until Lambda code deployment is supported")
        elif deployment_type == "ec2_app":
            resources = await self._provision_ec2_app(session, state, status_callback=status_callback)
        elif deployment_type == "ec2_with_db":
            resources = await self._provision_ec2_with_db(session, state)
        else:
            raise Exception(f"Unknown deployment type: {deployment_type}")
        
        return resources

    def _find_resource_config(
        self,
        resource_name: str,
        resources: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """
        Find resource configuration by name.

        Args:
            resource_name: Name of the resource to find
            resources: List of resource configurations

        Returns:
            Resource configuration dict or empty dict if not found
        """
        for resource in resources:
            if resource.get("name") == resource_name:
                return resource
        return {}

    async def _provision_resource(
        self,
        resource_name: str,
        resource_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Provision a single AWS resource.

        This is a placeholder that simulates resource provisioning.
        In a real implementation, this would:
        1. Call AWS Integration Layer
        2. Use Boto3 to create the resource
        3. Apply tags and configurations
        4. Return resource details (ARN, ID, etc.)

        Args:
            resource_name: Name of the resource
            resource_config: Resource configuration

        Returns:
            Provisioned resource details
        """
        resource_type = resource_config.get("type", "unknown")

        # Simulate provisioning by creating a resource record
        provisioned_resource = {
            "name": resource_name,
            "type": resource_type,
            "status": "provisioned",
            "resource_id": f"{resource_type}-{resource_name}-12345",
            "arn": f"arn:aws:{resource_type}:us-east-1:123456789012:{resource_type}/{resource_name}",
            "tags": {
                "Name": resource_name,
                "ManagedBy": "DevOpsAI",
                "Environment": resource_config.get("environment", "production")
            },
            "config": resource_config
        }

        # Add type-specific details
        if resource_type == "ec2":
            provisioned_resource["instance_id"] = f"i-{resource_name[:8]}"
            provisioned_resource["public_ip"] = "203.0.113.1"
            provisioned_resource["private_ip"] = "10.0.1.10"

        elif resource_type == "rds":
            provisioned_resource["db_instance_id"] = f"db-{resource_name[:8]}"
            provisioned_resource["endpoint"] = f"{resource_name}.abc123.us-east-1.rds.amazonaws.com"
            provisioned_resource["port"] = 5432

        elif resource_type == "s3":
            provisioned_resource["bucket_name"] = resource_name
            provisioned_resource["region"] = "us-east-1"

        elif resource_type == "lambda":
            provisioned_resource["function_name"] = resource_name
            provisioned_resource["function_arn"] = f"arn:aws:lambda:us-east-1:123456789012:function:{resource_name}"

        return provisioned_resource

    async def validate_provisioning(
        self,
        provisioned_resources: List[Dict[str, Any]]
    ) -> bool:
        """
        Validate that all resources were provisioned successfully.

        Args:
            provisioned_resources: List of provisioned resources

        Returns:
            True if all resources are healthy, False otherwise
        """
        for resource in provisioned_resources:
            if resource.get("status") != "provisioned":
                return False
        return True

    def get_resource_arns(
        self,
        provisioned_resources: List[Dict[str, Any]]
    ) -> List[str]:
        """
        Extract ARNs from provisioned resources.

        Args:
            provisioned_resources: List of provisioned resources

        Returns:
            List of resource ARNs
        """
        return [
            resource.get("arn", "")
            for resource in provisioned_resources
            if resource.get("arn")
        ]
    
    async def _provision_ecs_app(
        self,
        session: boto3.Session,
        state: GraphState,
        status_callback=None,
    ) -> List[Dict[str, Any]]:
        """
        Provision ECS Fargate application with ALB.
        
        Creates:
        - ECR repository for Docker images
        - CloudWatch log group
        - ECS cluster
        - IAM roles (execution + task)
        - Application Load Balancer
        - Target group
        - ECS service with auto-scaling
        
        Args:
            session: AWS session for user's tenant account
            state: Graph state with deployment spec
            
        Returns:
            List of provisioned resource details
        """
        app_id = state["deployment_spec"].intent.configuration["app_id"]
        config = state["deployment_spec"].intent.configuration

        # Deterministic short ID from full app_id (including component suffix).
        # This ensures each component (e.g., app-server, app-client) gets its own
        # ECR repo, ALB, target group, ECS service, etc.
        import hashlib as _hl
        _short_id = _hl.md5(app_id.encode()).hexdigest()[:12]
        
        ecs = session.client('ecs')
        ecr = session.client('ecr')
        elbv2 = session.client('elbv2')
        ec2 = session.client('ec2')
        logs = session.client('logs')
        iam = session.client('iam')
        
        region = session.region_name or 'us-east-1'
        resources = []
        
        # ── Phase 5: Parallel Infrastructure — Group A (independent) ───
        account_id = session.client('sts').get_caller_identity()['Account']

        def _create_ecr():
            _repo_name = f"opsynth-{app_id}"
            try:
                _resp = ecr.create_repository(
                    repositoryName=_repo_name,
                    imageScanningConfiguration={'scanOnPush': True},
                    encryptionConfiguration={'encryptionType': 'AES256'}
                )
                return ("created", _resp['repository']['repositoryUri'], _resp['repository']['repositoryArn'])
            except ecr.exceptions.RepositoryAlreadyExistsException:
                _resp = ecr.describe_repositories(repositoryNames=[_repo_name])
                _repo = _resp['repositories'][0]
                return ("exists", _repo['repositoryUri'], _repo['repositoryArn'])

        def _create_logs():
            _log_group_name = f"/ecs/opsynth-{app_id}"
            try:
                logs.create_log_group(logGroupName=_log_group_name)
                return ("created", _log_group_name)
            except logs.exceptions.ResourceAlreadyExistsException:
                return ("exists", _log_group_name)

        def _ensure_slr():
            try:
                iam.get_role(RoleName='AWSServiceRoleForECS')
                return ("exists", None)
            except iam.exceptions.NoSuchEntityException:
                try:
                    iam.create_service_linked_role(AWSServiceName='ecs.amazonaws.com')
                    return ("created", None)
                except Exception as _slr_err:
                    if 'has been taken' in str(_slr_err):
                        return ("exists", None)
                    return ("error", _slr_err)
            except Exception as _e:
                return ("error", _e)

        def _create_exec_role():
            _role_name = f"opsynth-ecs-execution-{_short_id}"
            try:
                _role = iam.create_role(
                    RoleName=_role_name,
                    AssumeRolePolicyDocument=json.dumps({
                        "Version": "2012-10-17",
                        "Statement": [{
                            "Effect": "Allow",
                            "Principal": {"Service": "ecs-tasks.amazonaws.com"},
                            "Action": "sts:AssumeRole"
                        }]
                    })
                )
                _arn = _role['Role']['Arn']
                iam.attach_role_policy(
                    RoleName=_role_name,
                    PolicyArn='arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy'
                )
                return ("created", _arn)
            except iam.exceptions.EntityAlreadyExistsException:
                _resp = iam.get_role(RoleName=_role_name)
                return ("exists", _resp['Role']['Arn'])

        def _create_task_role():
            _role_name = f"opsynth-ecs-task-{_short_id}"
            try:
                _role = iam.create_role(
                    RoleName=_role_name,
                    AssumeRolePolicyDocument=json.dumps({
                        "Version": "2012-10-17",
                        "Statement": [{
                            "Effect": "Allow",
                            "Principal": {"Service": "ecs-tasks.amazonaws.com"},
                            "Action": "sts:AssumeRole"
                        }]
                    })
                )
                return ("created", _role['Role']['Arn'])
            except iam.exceptions.EntityAlreadyExistsException:
                _resp = iam.get_role(RoleName=_role_name)
                return ("exists", _resp['Role']['Arn'])

        def _get_or_create_vpc():
            # Returns (vpc_id, subnet_ids, owned_resources). owned_resources is
            # the list of {type, id, ...} dicts representing resources THIS
            # deployment created and is therefore safe to delete on rollback.
            # When we reuse an existing VPC, owned_resources is empty so we
            # never delete shared infrastructure.
            # 1) Prefer default VPC
            _vpcs = ec2.describe_vpcs(Filters=[{'Name': 'isDefault', 'Values': ['true']}])
            if _vpcs['Vpcs']:
                _vpc_id = _vpcs['Vpcs'][0]['VpcId']
                _subnets = ec2.describe_subnets(Filters=[{'Name': 'vpc-id', 'Values': [_vpc_id]}])
                _subnet_ids = [s['SubnetId'] for s in _subnets['Subnets']]
                if len(_subnet_ids) >= 2:
                    print(f"→ Using default VPC: {_vpc_id} ({len(_subnet_ids)} subnets)")
                    return (_vpc_id, _subnet_ids, [])

            # 2) Fall back to any existing VPC with ≥2 subnets
            _all_vpcs = ec2.describe_vpcs()
            for _vpc in _all_vpcs.get('Vpcs', []):
                _vid = _vpc['VpcId']
                _subs = ec2.describe_subnets(Filters=[{'Name': 'vpc-id', 'Values': [_vid]}])
                _sids = [s['SubnetId'] for s in _subs['Subnets']]
                if len(_sids) >= 2:
                    print(f"→ Using existing VPC: {_vid} ({len(_sids)} subnets)")
                    return (_vid, _sids, [])

            # 3) Auto-create VPC + subnets + IGW + route table
            print("⚠ No suitable VPC found — auto-creating VPC, subnets, and IGW…")
            _vpc = ec2.create_vpc(
                CidrBlock='10.0.0.0/16',
                TagSpecifications=[{
                    'ResourceType': 'vpc',
                    'Tags': [{'Key': 'Name', 'Value': f'opsynth-vpc-{app_id}'}]
                }]
            )
            _vpc_id = _vpc['Vpc']['VpcId']
            ec2.modify_vpc_attribute(VpcId=_vpc_id, EnableDnsSupport={'Value': True})
            ec2.modify_vpc_attribute(VpcId=_vpc_id, EnableDnsHostnames={'Value': True})
            print(f"  ✓ VPC created: {_vpc_id}")

            # IGW
            _igw = ec2.create_internet_gateway(
                TagSpecifications=[{
                    'ResourceType': 'internet-gateway',
                    'Tags': [{'Key': 'Name', 'Value': f'opsynth-igw-{app_id}'}]
                }]
            )
            _igw_id = _igw['InternetGateway']['InternetGatewayId']
            ec2.attach_internet_gateway(InternetGatewayId=_igw_id, VpcId=_vpc_id)
            print(f"  ✓ IGW created: {_igw_id}")

            # Availability zones
            _azs = ec2.describe_availability_zones(
                Filters=[{'Name': 'state', 'Values': ['available']}]
            )['AvailabilityZones']
            _az_names = [a['ZoneName'] for a in _azs[:2]]  # pick first 2 AZs
            if len(_az_names) < 2:
                raise Exception("Region has fewer than 2 available AZs; cannot create HA subnets.")

            # Subnets
            _subnet_ids = []
            for _i, _az in enumerate(_az_names):
                _cidr = f'10.0.{_i}.0/24'
                _subnet = ec2.create_subnet(
                    VpcId=_vpc_id,
                    CidrBlock=_cidr,
                    AvailabilityZone=_az,
                    TagSpecifications=[{
                        'ResourceType': 'subnet',
                        'Tags': [{'Key': 'Name', 'Value': f'opsynth-subnet-{app_id}-{_i}'}]
                    }]
                )
                _sid = _subnet['Subnet']['SubnetId']
                ec2.modify_subnet_attribute(SubnetId=_sid, MapPublicIpOnLaunch={'Value': True})
                _subnet_ids.append(_sid)
                print(f"  ✓ Subnet created: {_sid} ({_az}, {_cidr})")

            # Route table
            _rt = ec2.create_route_table(
                VpcId=_vpc_id,
                TagSpecifications=[{
                    'ResourceType': 'route-table',
                    'Tags': [{'Key': 'Name', 'Value': f'opsynth-rt-{app_id}'}]
                }]
            )
            _rt_id = _rt['RouteTable']['RouteTableId']
            ec2.create_route(
                RouteTableId=_rt_id,
                DestinationCidrBlock='0.0.0.0/0',
                GatewayId=_igw_id
            )
            for _sid in _subnet_ids:
                ec2.associate_route_table(RouteTableId=_rt_id, SubnetId=_sid)
            print(f"  ✓ Route table created: {_rt_id}")

            print(f"✓ Auto-created VPC {_vpc_id} with {len(_subnet_ids)} public subnets")
            _owned = [
                {"type": "vpc", "id": _vpc_id, "name": f"opsynth-vpc-{app_id}", "status": "created"},
                {"type": "internet_gateway", "id": _igw_id, "name": f"opsynth-igw-{app_id}", "vpc_id": _vpc_id, "status": "created"},
                {"type": "route_table", "id": _rt_id, "name": f"opsynth-rt-{app_id}", "vpc_id": _vpc_id, "status": "created"},
            ]
            for _sid in _subnet_ids:
                _owned.append({"type": "subnet", "id": _sid, "vpc_id": _vpc_id, "status": "created"})
            return (_vpc_id, _subnet_ids, _owned)

        # Run all independent base resources in parallel
        ecr_result, logs_result, slr_result, exec_role_result, task_role_result, vpc_result = await asyncio.gather(
            asyncio.to_thread(_create_ecr),
            asyncio.to_thread(_create_logs),
            asyncio.to_thread(_ensure_slr),
            asyncio.to_thread(_create_exec_role),
            asyncio.to_thread(_create_task_role),
            asyncio.to_thread(_get_or_create_vpc),
            return_exceptions=True,
        )

        # Merge ECR
        if isinstance(ecr_result, Exception):
            print(f"⚠ ECR error: {ecr_result}")
            raise ecr_result
        ecr_status, repo_uri, ecr_arn = ecr_result
        resources.append({
            "type": "ecr",
            "name": f"opsynth-{app_id}",
            "uri": repo_uri,
            "arn": ecr_arn,
            "status": ecr_status,
        })
        print(f"{'✓ ECR repository created' if ecr_status == 'created' else '→ ECR repository already exists'}: {repo_uri}")
        if status_callback:
            await status_callback("infrastructure_agent", "provisioning", f"✓ ECR repository ready")

        # Merge Logs
        if isinstance(logs_result, Exception):
            print(f"⚠ CloudWatch Logs error: {logs_result}")
            raise logs_result
        logs_status, log_group_name = logs_result
        log_resource = {
            "type": "logs",
            "name": log_group_name,
            "status": logs_status,
        }
        if logs_status == "created":
            log_resource["arn"] = f"arn:aws:logs:{region}:{account_id}:log-group:{log_group_name}"
        resources.append(log_resource)
        print(f"{'✓ CloudWatch log group created' if logs_status == 'created' else '→ CloudWatch log group already exists'}: {log_group_name}")
        if status_callback:
            await status_callback("infrastructure_agent", "provisioning", f"✓ CloudWatch log group ready")

        # Merge SLR
        if isinstance(slr_result, Exception):
            print(f"⚠ Could not verify ECS SLR: {slr_result}")
        else:
            slr_status, slr_err = slr_result
            if slr_status == "created":
                print("✓ Created ECS service-linked role (AWSServiceRoleForECS)")
            elif slr_status == "exists":
                print("→ ECS service-linked role already exists")
            elif slr_status == "error":
                print(f"⚠ Could not create ECS SLR: {slr_err}")

        # Merge Execution Role
        if isinstance(exec_role_result, Exception):
            print(f"⚠ Execution role error: {exec_role_result}")
            raise exec_role_result
        exec_status, execution_role_arn = exec_role_result
        execution_role_name = f"opsynth-ecs-execution-{_short_id}"
        resources.append({
            "type": "iam_role",
            "name": execution_role_name,
            "arn": execution_role_arn,
            "status": exec_status,
        })
        print(f"{'✓ Task execution role created' if exec_status == 'created' else '→ Task execution role already exists'}: {execution_role_name}")
        if status_callback:
            await status_callback("infrastructure_agent", "provisioning", f"✓ IAM execution role ready")

        # Merge Task Role
        if isinstance(task_role_result, Exception):
            print(f"⚠ Task role error: {task_role_result}")
            raise task_role_result
        task_status, task_role_arn = task_role_result
        task_role_name = f"opsynth-ecs-task-{_short_id}"
        resources.append({
            "type": "iam_role",
            "name": task_role_name,
            "arn": task_role_arn,
            "status": task_status,
        })
        print(f"{'✓ Task role created' if task_status == 'created' else '→ Task role already exists'}: {task_role_name}")
        if status_callback:
            await status_callback("infrastructure_agent", "provisioning", f"✓ IAM task role ready")

        # Merge VPC
        if isinstance(vpc_result, Exception):
            print(f"⚠ VPC error: {vpc_result}")
            raise vpc_result
        vpc_id, subnet_ids, vpc_owned = vpc_result
        print(f"✓ Using VPC: {vpc_id} with {len(subnet_ids)} subnets")
        # Fix #9: register any auto-created VPC resources (IGW/RT/subnets) so
        # rollback can clean them up.  Existing-VPC paths return [] here.
        if vpc_owned:
            resources.extend(vpc_owned)
        if status_callback:
            await status_callback("infrastructure_agent", "provisioning", f"✓ VPC and subnets configured")

        # ── Step 3: Create ECS Cluster (depends on SLR) ────────────────
        cluster_name = f"opsynth-cluster-{app_id}"

        def _create_cluster():
            for _attempt in range(1, 4):
                try:
                    return ecs.create_cluster(
                        clusterName=cluster_name,
                        capacityProviders=['FARGATE', 'FARGATE_SPOT'],
                        defaultCapacityProviderStrategy=[
                            {'capacityProvider': 'FARGATE', 'weight': 1, 'base': 1}
                        ]
                    )
                except ecs.exceptions.InvalidParameterException as _e:
                    if 'service linked role' in str(_e).lower() and _attempt < 3:
                        print(f"⚠ ECS SLR not yet assumable (attempt {_attempt}/3), retrying in 10s…")
                        time.sleep(10)
                    else:
                        raise

        cluster_response = await asyncio.to_thread(_create_cluster)
        cluster_arn = cluster_response['cluster']['clusterArn']
        resources.append({
            "type": "ecs_cluster",
            "name": cluster_name,
            "arn": cluster_arn,
            "status": "created" if cluster_response['cluster'].get('status') != 'ACTIVE' else "exists"
        })
        print(f"✓ ECS cluster ready: {cluster_name}")
        if status_callback:
            await status_callback("infrastructure_agent", "provisioning", f"✓ ECS cluster ready")

        # ── Step 6: Create Security Group ──────────────────────────────
        sg_name = f"opsynth-ecs-sg-{app_id}"
        
        try:
            sg_response = ec2.create_security_group(
                GroupName=sg_name,
                Description=f"Security group for OpSynth ECS app {app_id}",
                VpcId=vpc_id
            )
            sg_id = sg_response['GroupId']
            
            # Use actual container port from config (not hardcoded 3000)
            container_port = config.get('port', 3000)
            
            # Build unique set of ports to avoid duplicate rule errors
            # Always need: 80 (HTTP), 443 (HTTPS), and container_port
            ports_to_allow = {80, 443, container_port}
            
            sg_ingress_rules = [
                {
                    'IpProtocol': 'tcp',
                    'FromPort': port,
                    'ToPort': port,
                    'IpRanges': [{'CidrIp': '0.0.0.0/0'}]
                }
                for port in sorted(ports_to_allow)
            ]
            ec2.authorize_security_group_ingress(
                GroupId=sg_id,
                IpPermissions=sg_ingress_rules
            )
            resources.append({
                "type": "security_group",
                "name": sg_name,
                "id": sg_id,
                "status": "created"
            })
            print(f"✓ Security group created: {sg_id}")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", f"✓ Security group created")
        except ec2.exceptions.ClientError as e:
            if 'InvalidGroup.Duplicate' in str(e):
                sgs = ec2.describe_security_groups(
                    Filters=[
                        {'Name': 'group-name', 'Values': [sg_name]},
                        {'Name': 'vpc-id', 'Values': [vpc_id]}
                    ]
                )
                sg_id = sgs['SecurityGroups'][0]['GroupId']
                resources.append({
                    "type": "security_group",
                    "name": sg_name,
                    "id": sg_id,
                    "status": "exists"
                })
                print(f"→ Security group already exists: {sg_id}")
            else:
                raise
        
        # ── Step 7: Create Application Load Balancer ───────────────────
        # ALB names have a 32-char limit. Use a deterministic hash of the
        # app_id + deployment_id so each deployment gets its own ALB.
        # This prevents race conditions when two deployments for the same
        # app_id run concurrently (check-then-act on describe → create).
        import hashlib as _hl
        _deployment_id = state.get("deployment_id", "")
        _id_hash = _hl.md5(f"{app_id}:{_deployment_id}".encode()).hexdigest()[:12]
        alb_name = f"opsynth-alb-{_id_hash}"
        
        # Pick one subnet per AZ (ALB needs >= 2 AZs).
        # Use the SAME subnet set for both ALB and ECS to avoid AZ mismatch.
        seen_azs = {}
        for sub in ec2.describe_subnets(SubnetIds=subnet_ids)['Subnets']:
            az = sub['AvailabilityZone']
            if az not in seen_azs:
                seen_azs[az] = sub['SubnetId']
        # Use all unique-AZ subnets (at least 2 required for ALB)
        alb_subnet_ids = list(seen_azs.values())
        if len(alb_subnet_ids) < 2:
            alb_subnet_ids = subnet_ids[:2]
        
        try:
            alb_response = elbv2.create_load_balancer(
                Name=alb_name,
                Subnets=alb_subnet_ids,
                SecurityGroups=[sg_id],
                Scheme='internet-facing',
                Type='application',
                IpAddressType='ipv4'
            )
            alb_arn = alb_response['LoadBalancers'][0]['LoadBalancerArn']
            alb_dns = alb_response['LoadBalancers'][0]['DNSName']
            resources.append({
                "type": "alb",
                "name": alb_name,
                "arn": alb_arn,
                "dns_name": alb_dns,
                "status": "created"
            })
            print(f"✓ Application Load Balancer created: {alb_dns}")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", f"✓ Application Load Balancer created")
        except elbv2.exceptions.DuplicateLoadBalancerNameException:
            albs = elbv2.describe_load_balancers(Names=[alb_name])
            alb_arn = albs['LoadBalancers'][0]['LoadBalancerArn']
            alb_dns = albs['LoadBalancers'][0]['DNSName']
            resources.append({
                "type": "alb",
                "name": alb_name,
                "arn": alb_arn,
                "dns_name": alb_dns,
                "status": "exists"
            })
            print(f"→ Application Load Balancer already exists: {alb_dns}")
        
        # ── Step 8: Create Target Group ────────────────────────────────
        tg_name = f"opsynth-tg-{_short_id}"
        container_port = config.get('port', 3000)
        print(
            f"→ ECS target group inputs: framework={config.get('framework', 'unknown')}, "
            f"componentPath={config.get('componentPath') or '/'}, port={container_port}, "
            f"configuredHealthPath={config.get('health_check_path') or 'none'}"
        )
        
        # Use health_check_path from deployment spec config (set by deployment_service)
        # This ensures the path flows correctly through the pipeline
        health_check_path = config.get('health_check_path', '')
        if not health_check_path:
            # Fallback: determine health check path based on framework
            framework = config.get('framework', '').lower()
            api_frameworks = [
                'fastapi', 'flask', 'django', 'sanic', 'tornado', 'pyramid',  # Python
                'express', 'fastify', 'nest', 'koa', 'hapi', 'adonis',        # Node.js
                'laravel', 'symfony', 'php', 'codeigniter', 'slim', 'lumen',   # PHP
                'rails', 'sinatra', 'ruby', 'hanami',                          # Ruby
                'go', 'gin', 'echo', 'fiber', 'chi',                           # Go
                'rust', 'actix', 'rocket', 'axum', 'warp',                     # Rust
                'spring', 'java', 'quarkus', 'micronaut',                      # Java
                'dotnet', 'aspnet', 'blazor',                                   # .NET
            ]
            if any(kw in framework for kw in api_frameworks):
                health_check_path = '/health'
            else:
                health_check_path = '/'  # Default for Next.js, React, Vue, static sites, etc.
        print(
            f"→ ECS target group resolved health check: path={health_check_path}, "
            f"matcher=200-404, interval=30s, timeout=10s"
        )
        
        try:
            tg_response = elbv2.create_target_group(
                Name=tg_name,
                Protocol='HTTP',
                Port=container_port,
                VpcId=vpc_id,
                TargetType='ip',
                HealthCheckEnabled=True,
                HealthCheckPath=health_check_path,
                HealthCheckIntervalSeconds=30,
                HealthCheckTimeoutSeconds=10,
                HealthyThresholdCount=2,
                UnhealthyThresholdCount=5,
                # Accept 200-404 so Express/API apps without a root route still pass
                Matcher={'HttpCode': '200-404'}
            )
            tg_arn = tg_response['TargetGroups'][0]['TargetGroupArn']
            resources.append({
                "type": "target_group",
                "name": tg_name,
                "arn": tg_arn,
                "status": "created"
            })
            print(f"✓ Target group created: {tg_name} (port={container_port}, health_check={health_check_path})")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", f"✓ Target group created (port={container_port})")
        except elbv2.exceptions.DuplicateTargetGroupNameException:
            tgs = elbv2.describe_target_groups(Names=[tg_name])
            existing_tg = tgs['TargetGroups'][0]
            tg_arn = existing_tg['TargetGroupArn']
            # Check if the existing target group port matches the config port
            existing_tg_port = existing_tg.get('Port', container_port)
            if existing_tg_port != container_port:
                # Target group ports are immutable and the old TG may still be
                # attached to the listener/service. Create a port-specific TG
                # and switch the listener/service to it instead of silently
                # reverting the desired PORT back to the old value.
                print(f"  ⚠ Existing target group port ({existing_tg_port}) differs from config port ({container_port}) — creating replacement target group")
                replacement_tg_name = f"{tg_name}-{container_port}"[:32]
                try:
                    tg_response = elbv2.create_target_group(
                        Name=replacement_tg_name,
                        Protocol='HTTP',
                        Port=container_port,
                        VpcId=vpc_id,
                        TargetType='ip',
                        HealthCheckEnabled=True,
                        HealthCheckPath=health_check_path,
                        HealthCheckIntervalSeconds=30,
                        HealthCheckTimeoutSeconds=10,
                        HealthyThresholdCount=2,
                        UnhealthyThresholdCount=3,
                        Matcher={'HttpCode': '200-404'}
                    )
                    new_tg = tg_response['TargetGroups'][0]
                    tg_arn = new_tg['TargetGroupArn']
                    tg_name = replacement_tg_name
                    print(f"  ✓ Created replacement target group {tg_name} with port {container_port}")
                except elbv2.exceptions.DuplicateTargetGroupNameException:
                    replacement = elbv2.describe_target_groups(Names=[replacement_tg_name])['TargetGroups'][0]
                    tg_arn = replacement['TargetGroupArn']
                    tg_name = replacement_tg_name
                    print(f"  → Replacement target group already exists: {tg_name}")
                except Exception as e:
                    print(f"  ⚠ Could not create replacement target group: {e} — aligning to existing port {existing_tg_port}")
                    container_port = existing_tg_port
            resources.append({
                "type": "target_group",
                "name": tg_name,
                "arn": tg_arn,
                "status": "exists"
            })
            print(f"→ Target group already exists: {tg_name}")
        
        # ── Step 9: Create ALB Listener ────────────────────────────────
        listener_arn = None
        try:
            listener_resp = elbv2.create_listener(
                LoadBalancerArn=alb_arn,
                Protocol='HTTP',
                Port=80,
                DefaultActions=[{
                    'Type': 'forward',
                    'TargetGroupArn': tg_arn
                }]
            )
            listener_arn = listener_resp['Listeners'][0]['ListenerArn']
            resources.append({
                "type": "alb_listener",
                "name": f"opsynth-listener-{app_id}",
                "arn": listener_arn,
            })
            print(f"✓ ALB listener created on port 80")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", f"✓ ALB listener created on port 80")
        except elbv2.exceptions.DuplicateListenerException:
            print(f"→ ALB listener already exists")
            # Try to fetch existing listener ARN for tracking
            try:
                listeners = elbv2.describe_listeners(LoadBalancerArn=alb_arn)
                for listener in listeners.get('Listeners', []):
                    if listener.get('Port') == 80:
                        listener_arn = listener['ListenerArn']
                        try:
                            current_tg_arn = listener.get('DefaultActions', [{}])[0].get('TargetGroupArn')
                            if current_tg_arn != tg_arn:
                                elbv2.modify_listener(
                                    ListenerArn=listener_arn,
                                    DefaultActions=[{
                                        'Type': 'forward',
                                        'TargetGroupArn': tg_arn
                                    }]
                                )
                                print(f"✓ ALB listener updated to target group {tg_name}")
                        except Exception as listener_update_error:
                            print(f"⚠ Could not update ALB listener target group: {listener_update_error}")
                        resources.append({
                            "type": "alb_listener",
                            "name": f"opsynth-listener-{app_id}",
                            "arn": listener_arn,
                        })
                        break
            except Exception:
                pass
        
        # ── Step 10: Register Task Definition ──────────────────────────
        task_family = f"opsynth-task-{app_id}"
        
        # Base environment (always present, non-sensitive).
        #
        # HOSTNAME=0.0.0.0 is critical for Next.js standalone mode: the
        # generated `server.js` reads `process.env.HOSTNAME` and defaults
        # to `localhost`, which only binds to the loopback interface
        # inside the Fargate task. The ALB then can't reach it and the
        # target group goes unhealthy -> every request returns 503.
        # Setting HOSTNAME=0.0.0.0 makes the Node server bind to all
        # interfaces. This is harmless for non-Next.js runtimes that
        # ignore HOSTNAME.
        container_env = [
            {'name': 'PORT', 'value': str(container_port)},
            {'name': 'HOSTNAME', 'value': '0.0.0.0'},
            {'name': 'NODE_ENV', 'value': 'production'},
        ]
        
        # Fetch user-defined environment variables from SSM (preferred) or Firestore
        container_secrets = []  # ECS secrets field: pull from SSM at task startup
        try:
            from core.database.firebase import initialize_store
            db = initialize_store()
            app_doc = db.collection("applications").document(app_id).get()
            if app_doc.exists:
                app_data = app_doc.to_dict()
                ssm_arns = app_data.get("ssm_env_arns", {})
                
                # ALWAYS grant execution role permission to read this app's SSM params.
                # Even if there are no secrets right now, the user might add them later
                # during an env-var fast redeploy, and the role needs the permission.
                try:
                    iam.put_role_policy(
                        RoleName=execution_role_name,
                        PolicyName='opsynth-ssm-read',
                        PolicyDocument=json.dumps({
                            "Version": "2012-10-17",
                            "Statement": [{
                                "Effect": "Allow",
                                "Action": [
                                    "ssm:GetParameters",
                                    "ssm:GetParameter"
                                ],
                                "Resource": f"arn:aws:ssm:{region}:{session.client('sts').get_caller_identity()['Account']}:parameter/opsynth/{app_id}/*"
                            }]
                        })
                    )
                    print(f"✓ SSM read permission added to execution role")
                except Exception as e:
                    print(f"⚠ Could not add SSM policy: {e}")
                
                if ssm_arns:
                    # Use SSM secrets (ECS pulls from SSM at runtime)
                    for key, arn in ssm_arns.items():
                        container_secrets.append({
                            'name': key,
                            'valueFrom': arn
                        })
                    print(f"✓ Referencing {len(container_secrets)} env vars from SSM Parameter Store")
                else:
                    # Fallback: inject from Firestore directly as plain env vars
                    user_env_vars = app_data.get("environment_variables", [])
                    for env_var in user_env_vars:
                        key = env_var.get("key", "")
                        value = env_var.get("value", "")
                        if key and not env_var.get("is_secret", False):
                            container_env.append({'name': key, 'value': str(value)})
                    if user_env_vars:
                        print(f"✓ Injecting {len(user_env_vars)} env vars directly (no SSM)")
        except Exception as e:
            print(f"⚠ Could not fetch env vars: {e}")
        
        # Build container definition
        container_def = {
            'name': 'app',
            'image': f"{repo_uri}:latest",
            'essential': True,
            'portMappings': [{
                'containerPort': container_port,
                'protocol': 'tcp'
            }],
            'logConfiguration': {
                'logDriver': 'awslogs',
                'options': {
                    'awslogs-group': log_group_name,
                    'awslogs-region': region,
                    'awslogs-stream-prefix': 'ecs'
                }
            },
            'environment': container_env,
        }
        
        # Add SSM-backed secrets if available
        if container_secrets:
            # PORT / HOSTNAME / NODE_ENV are infrastructure-level: they must match
            # portMappings and target group config. Never override them from user SSM.
            protected_keys = {'PORT', 'HOSTNAME', 'NODE_ENV'}
            container_secrets = [s for s in container_secrets if s['name'] not in protected_keys]
            
            # ECS requires env var names to be unique across environment + secrets
            ssm_keys = {s['name'] for s in container_secrets}
            container_def['environment'] = [
                e for e in container_def['environment'] if e['name'] not in ssm_keys
            ]
            if container_secrets:
                container_def['secrets'] = container_secrets
        
        # Register task definition with retry for IAM role propagation.
        # Newly-created IAM roles need a few seconds (sometimes up to 30s)
        # before ECS can assume them.  We retry on "Unable to assume role"
        # rather than using a fixed sleep.
        task_def_response = None
        for _attempt in range(1, 6):
            try:
                task_def_response = ecs.register_task_definition(
                    family=task_family,
                    networkMode='awsvpc',
                    requiresCompatibilities=['FARGATE'],
                    cpu=str(config.get('task_cpu', 512)),
                    memory=str(config.get('task_memory', 1024)),
                    executionRoleArn=execution_role_arn,
                    taskRoleArn=task_role_arn,
                    containerDefinitions=[container_def]
                )
                break
            except ecs.exceptions.ClientError as e:
                msg = str(e).lower()
                if "unable to assume role" in msg or "not authorized" in msg or "assume role" in msg:
                    wait = _attempt * 10  # 10, 20, 30, 40, 50 seconds
                    print(f"⚠ ECS cannot assume IAM role yet (attempt {_attempt}/5), retrying in {wait}s…")
                    time.sleep(wait)
                else:
                    raise
        if task_def_response is None:
            raise Exception("ECS register_task_definition failed after 5 attempts — IAM role still not assumable.")

        task_def_arn = task_def_response['taskDefinition']['taskDefinitionArn']
        resources.append({
            "type": "task_definition",
            "name": task_family,
            "arn": task_def_arn,
            "status": "created"
        })
        print(f"✓ Task definition registered: {task_family}")
        if status_callback:
            await status_callback("infrastructure_agent", "provisioning", f"✓ ECS task definition registered")
        
        # ── Step 11: Create ECS Service ────────────────────────────────
        service_name = f"opsynth-service-{app_id}"
        
        try:
            service_response = ecs.create_service(
                cluster=cluster_name,
                serviceName=service_name,
                taskDefinition=task_def_arn,
                desiredCount=1,
                launchType='FARGATE',
                networkConfiguration={
                    'awsvpcConfiguration': {
                        'subnets': alb_subnet_ids,  # Same subnets as ALB to avoid AZ mismatch
                        'securityGroups': [sg_id],
                        'assignPublicIp': 'ENABLED'
                    }
                },
                loadBalancers=[{
                    'targetGroupArn': tg_arn,
                    'containerName': 'app',
                    'containerPort': container_port
                }],
                healthCheckGracePeriodSeconds=120
            )
            
            service_arn = service_response['service']['serviceArn']
            resources.append({
                "type": "ecs_service",
                "name": service_name,
                "arn": service_arn,
                "status": "created"
            })
            print(f"✓ ECS service created: {service_name}")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", f"✓ ECS service created")
            
        except ecs.exceptions.InvalidParameterException as e:
            # Service already exists - update it instead
            if "not idempotent" in str(e):
                service_response = ecs.update_service(
                    cluster=cluster_name,
                    service=service_name,
                    taskDefinition=task_def_arn,
                    desiredCount=1,
                    loadBalancers=[{
                        'targetGroupArn': tg_arn,
                        'containerName': 'app',
                        'containerPort': container_port
                    }],
                    forceNewDeployment=True
                )
                service_arn = service_response['service']['serviceArn']
                resources.append({
                    "type": "ecs_service",
                    "name": service_name,
                    "arn": service_arn,
                    "status": "updated"
                })
                print(f"→ ECS service updated: {service_name}")
            else:
                # Re-raise unexpected InvalidParameterException
                raise
        
        # Check if the ECR image already exists before waiting for stabilization.
        # The task definition references repo_uri:latest, but the build agent
        # hasn't run yet on first deployments — ECS tasks will repeatedly fail
        # to pull the missing image and the service can never stabilize.
        image_exists = False
        repo_name = f"opsynth-{app_id}"
        image_missing_exception = getattr(ecr.exceptions, "ImageNotFoundException", Exception)
        try:
            ecr.describe_images(repositoryName=repo_name, imageIds=[{'imageTag': 'latest'}])
            image_exists = True
            print(f"→ ECR image {repo_uri}:latest exists — build agent will verify ECS stabilization after deployment")
        except image_missing_exception:
            print(f"→ ECR image {repo_uri}:latest not found yet — skipping stabilization wait (build agent will deploy)")
        except Exception as e:
            print(f"  ⚠ Could not check ECR image: {e} — skipping stabilization wait")

        if image_exists:
            print(f"→ Deferring ECS stabilization to build agent so pre-build tasks do not block deployment progress")

        print(f"✓ ECS infrastructure provisioned. Build agent will deploy the application.")
        print(f"  → ALB URL: http://{alb_dns}")
        if status_callback:
            await status_callback("infrastructure_agent", "provisioned", f"✓ All infrastructure provisioned — ALB URL: http://{alb_dns}")
        
        return resources
    
    async def _provision_lambda_api(
        self,
        session: boto3.Session,
        state: GraphState
    ) -> List[Dict[str, Any]]:
        """
        Provision Lambda + API Gateway for stateless APIs.
        
        This is the CHEAPEST option for APIs (~$0.60-5/mo vs $35/mo for ECS).
        
        Creates:
        - IAM Role for Lambda execution
        - Lambda function (placeholder - code deployed by build agent)
        - API Gateway HTTP API
        - Lambda integration with API Gateway
        
        Note: This creates infrastructure only. Code deployment happens via build agent.
        """
        config = state["deployment_spec"].intent.configuration
        app_id = config["app_id"]
        region = config.get("region", "us-east-1")
        framework = config.get("framework", "").lower()

        import hashlib as _hl
        _short_id = _hl.md5(app_id.encode()).hexdigest()[:12]
        
        lambda_client = session.client('lambda', region_name=region)
        apigateway = session.client('apigatewayv2', region_name=region)
        iam = session.client('iam')
        sts = session.client('sts')
        
        account_id = sts.get_caller_identity()['Account']
        resources = []
        
        # ── Step 1: Create Lambda Execution Role ─────────────────────────
        role_name = f"opsynth-lambda-{_short_id}"
        
        assume_role_policy = {
            "Version": "2012-10-17",
            "Statement": [{
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole"
            }]
        }
        
        try:
            role_response = iam.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=json.dumps(assume_role_policy),
                Description=f"Lambda execution role for OpSynth app {app_id}"
            )
            role_arn = role_response['Role']['Arn']
            
            # Attach basic Lambda execution policy
            iam.attach_role_policy(
                RoleName=role_name,
                PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
            )
            
            resources.append({
                "type": "iam_role",
                "name": role_name,
                "arn": role_arn,
                "status": "created"
            })
            print(f"✓ Lambda execution role created: {role_name}")
            
            # Wait for IAM propagation
            await asyncio.sleep(10)
            
        except iam.exceptions.EntityAlreadyExistsException:
            role_arn = f"arn:aws:iam::{account_id}:role/{role_name}"
            resources.append({
                "type": "iam_role",
                "name": role_name,
                "arn": role_arn,
                "status": "exists"
            })
            print(f"→ Lambda execution role already exists: {role_name}")
        
        # ── Step 2: Create Lambda Function (placeholder) ─────────────────
        function_name = f"opsynth-{app_id[:16]}"
        
        # Determine runtime based on framework
        if any(kw in framework for kw in ['python', 'fastapi', 'flask', 'django', 'sanic']):
            runtime = 'python3.11'
            handler = 'main.handler'
        elif any(kw in framework for kw in ['node', 'express', 'fastify', 'nest', 'koa']):
            runtime = 'nodejs18.x'
            handler = 'index.handler'
        elif any(kw in framework for kw in ['go', 'gin', 'echo', 'fiber']):
            runtime = 'provided.al2'  # Custom runtime for Go
            handler = 'bootstrap'
        elif any(kw in framework for kw in ['rust', 'actix', 'rocket', 'axum']):
            runtime = 'provided.al2'  # Custom runtime for Rust
            handler = 'bootstrap'
        else:
            runtime = 'python3.11'  # Default
            handler = 'main.handler'
        
        # Create placeholder zip (will be replaced by build agent)
        import zipfile
        import io
        
        placeholder_code = b'def handler(event, context): return {"statusCode": 200, "body": "Deploying..."}'
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('main.py', placeholder_code)
        zip_buffer.seek(0)
        
        try:
            lambda_response = lambda_client.create_function(
                FunctionName=function_name,
                Runtime=runtime,
                Role=role_arn,
                Handler=handler,
                Code={'ZipFile': zip_buffer.read()},
                Description=f"OpSynth Lambda API for {app_id}",
                Timeout=30,
                MemorySize=512,
                Environment={
                    'Variables': {
                        'APP_ID': app_id,
                        'NODE_ENV': 'production'
                    }
                },
                Tags={
                    'opsynth-app-id': app_id,
                    'opsynth-managed': 'true'
                }
            )
            function_arn = lambda_response['FunctionArn']
            resources.append({
                "type": "lambda_function",
                "name": function_name,
                "arn": function_arn,
                "runtime": runtime,
                "status": "created"
            })
            print(f"✓ Lambda function created: {function_name} ({runtime})")
            
        except lambda_client.exceptions.ResourceConflictException:
            function_arn = f"arn:aws:lambda:{region}:{account_id}:function:{function_name}"
            resources.append({
                "type": "lambda_function",
                "name": function_name,
                "arn": function_arn,
                "runtime": runtime,
                "status": "exists"
            })
            print(f"→ Lambda function already exists: {function_name}")
        
        # ── Step 3: Create API Gateway HTTP API ──────────────────────────
        api_name = f"opsynth-api-{_short_id}"
        
        try:
            api_response = apigateway.create_api(
                Name=api_name,
                ProtocolType='HTTP',
                Description=f"API Gateway for OpSynth app {app_id}",
                Tags={'opsynth-app-id': app_id}
            )
            api_id = api_response['ApiId']
            api_endpoint = api_response['ApiEndpoint']
            
            resources.append({
                "type": "api_gateway",
                "name": api_name,
                "id": api_id,
                "endpoint": api_endpoint,
                "status": "created"
            })
            print(f"✓ API Gateway created: {api_name}")
            
            # Create Lambda integration
            integration_response = apigateway.create_integration(
                ApiId=api_id,
                IntegrationType='AWS_PROXY',
                IntegrationUri=function_arn,
                PayloadFormatVersion='2.0'
            )
            integration_id = integration_response['IntegrationId']
            
            # Create default route (catch-all)
            apigateway.create_route(
                ApiId=api_id,
                RouteKey='$default',
                Target=f'integrations/{integration_id}'
            )
            
            # Create default stage with auto-deploy
            apigateway.create_stage(
                ApiId=api_id,
                StageName='$default',
                AutoDeploy=True
            )
            
            # Add Lambda permission for API Gateway
            try:
                lambda_client.add_permission(
                    FunctionName=function_name,
                    StatementId=f'apigateway-{api_id}',
                    Action='lambda:InvokeFunction',
                    Principal='apigateway.amazonaws.com',
                    SourceArn=f'arn:aws:execute-api:{region}:{account_id}:{api_id}/*'
                )
            except lambda_client.exceptions.ResourceConflictException:
                pass  # Permission already exists
            
            print(f"✓ Lambda integration configured")
            print(f"  → API Endpoint: {api_endpoint}")
            
        except apigateway.exceptions.ConflictException:
            # API already exists - find it
            apis = apigateway.get_apis()
            for api in apis.get('Items', []):
                if api['Name'] == api_name:
                    api_id = api['ApiId']
                    api_endpoint = api['ApiEndpoint']
                    break
            else:
                api_id = "unknown"
                api_endpoint = "unknown"
            
            resources.append({
                "type": "api_gateway",
                "name": api_name,
                "id": api_id,
                "endpoint": api_endpoint,
                "status": "exists"
            })
            print(f"→ API Gateway already exists: {api_name}")
        
        print(f"✓ Lambda infrastructure provisioned (est. cost: $0.60-5/mo)")
        print(f"  → API URL: {api_endpoint}")
        print(f"  💰 Savings: ~$34/mo compared to ECS deployment")
        
        return resources
    
    async def _provision_static_site(
        self,
        session: boto3.Session,
        state: GraphState,
        status_callback=None,
    ) -> List[Dict[str, Any]]:
        """
        Provision static site to S3 + CloudFront.
        
        Creates:
        - S3 bucket for static hosting
        - CloudFront Origin Access Identity (OAI)
        - CloudFront distribution
        - Bucket policy for CloudFront access
        
        Note: This creates infrastructure only. Build/upload must happen separately.
        """
        app_id = state["deployment_spec"].intent.configuration["app_id"]
        
        s3 = session.client('s3')
        cloudfront = session.client('cloudfront')
        
        region = session.region_name or 'us-east-1'
        resources = []
        
        # ── Step 1: Create S3 Bucket ───────────────────────────────────
        bucket_name = f"opsynth-app-{app_id}"
        
        try:
            if region == 'us-east-1':
                s3.create_bucket(Bucket=bucket_name)
            else:
                s3.create_bucket(
                    Bucket=bucket_name,
                    CreateBucketConfiguration={'LocationConstraint': region}
                )
            resources.append({
                "type": "s3",
                "name": bucket_name,
                "status": "created"
            })
            print(f"✓ S3 bucket created: {bucket_name}")
        except s3.exceptions.BucketAlreadyOwnedByYou:
            resources.append({
                "type": "s3",
                "name": bucket_name,
                "status": "exists"
            })
            print(f"→ S3 bucket already exists: {bucket_name}")
        
        # Enable SSE-S3 encryption (CloudFront works with encrypted S3 via OAI)
        try:
            s3.put_bucket_encryption(
                Bucket=bucket_name,
                ServerSideEncryptionConfiguration={
                    'Rules': [
                        {
                            'ApplyServerSideEncryptionByDefault': {
                                'SSEAlgorithm': 'AES256'
                            },
                            'BucketKeyEnabled': False
                        }
                    ]
                }
            )
            print(f"✓ Bucket encryption enabled (SSE-S3)")
        except Exception as e:
            print(f"⚠ Could not set bucket encryption: {e}")
        
        # Configure public access block
        try:
            s3.put_public_access_block(
                Bucket=bucket_name,
                PublicAccessBlockConfiguration={
                    'BlockPublicAcls': True,
                    'IgnorePublicAcls': True,
                    'BlockPublicPolicy': False,
                    'RestrictPublicBuckets': False
                }
            )
            print(f"✓ Public access block configured")
        except Exception as e:
            print(f"⚠ Could not set public access block: {e}")
        
        # ── Step 2: Create CloudFront OAI ──────────────────────────────
        try:
            oai_response = cloudfront.create_cloud_front_origin_access_identity(
                CloudFrontOriginAccessIdentityConfig={
                    'CallerReference': f"opsynth-{app_id}",
                    'Comment': f"OAI for {bucket_name}"
                }
            )
            oai_id = oai_response['CloudFrontOriginAccessIdentity']['Id']
            oai_canonical_user = oai_response['CloudFrontOriginAccessIdentity']['S3CanonicalUserId']
            resources.append({
                "type": "cloudfront_oai",
                "name": oai_id,
                "canonical_user": oai_canonical_user,
                "status": "created"
            })
            print(f"✓ CloudFront OAI created: {oai_id}")
        except cloudfront.exceptions.CloudFrontOriginAccessIdentityAlreadyExists:
            # OAI already exists — find it by listing
            print(f"→ CloudFront OAI already exists, searching for existing OAI...")
            oai_list = cloudfront.list_cloud_front_origin_access_identities()
            oai_id = None
            oai_canonical_user = None
            for oai in oai_list.get('CloudFrontOriginAccessIdentityList', {}).get('Items', []):
                if f"opsynth-{app_id}" in oai.get('Comment', '') or f"OAI for {bucket_name}" in oai.get('Comment', ''):
                    oai_id = oai['Id']
                    oai_canonical_user = oai['S3CanonicalUserId']
                    break
            if not oai_id and oai_list.get('CloudFrontOriginAccessIdentityList', {}).get('Items'):
                # Fallback: use the first OAI
                first = oai_list['CloudFrontOriginAccessIdentityList']['Items'][0]
                oai_id = first['Id']
                oai_canonical_user = first['S3CanonicalUserId']
            if oai_id:
                resources.append({
                    "type": "cloudfront_oai",
                    "name": oai_id,
                    "canonical_user": oai_canonical_user,
                    "status": "exists"
                })
                print(f"→ Using existing CloudFront OAI: {oai_id}")
            else:
                raise Exception("CloudFront OAI already exists but could not be found via list API")
        except Exception as e:
            print(f"✗ CloudFront OAI creation failed: {e}")
            raise
        
        # ── Step 3: Set Bucket Policy ──────────────────────────────────
        bucket_policy = {
            "Version": "2012-10-17",
            "Statement": [{
                "Sid": "CloudFrontOAIAccess",
                "Effect": "Allow",
                "Principal": {"CanonicalUser": oai_canonical_user},
                "Action": "s3:GetObject",
                "Resource": f"arn:aws:s3:::{bucket_name}/*"
            }]
        }
        
        # Retry with backoff for DNS propagation
        for attempt in range(4):
            try:
                if attempt > 0:
                    wait = 2 ** attempt
                    print(f"  ↻ Retrying bucket policy (attempt {attempt + 1}, waiting {wait}s)...")
                    await asyncio.sleep(wait)
                s3.put_bucket_policy(
                    Bucket=bucket_name,
                    Policy=json.dumps(bucket_policy)
                )
                break
            except Exception as e:
                if attempt == 3:
                    raise
                print(f"  ⚠ Bucket policy attempt {attempt + 1} failed: {e}")
        
        print(f"✓ Bucket policy configured")
        
        # ── Step 4: Create CloudFront Distribution ─────────────────────
        distribution_config = {
            'CallerReference': f"opsynth-{app_id}-{int(asyncio.get_event_loop().time())}",
            'Comment': f"OpSynth deployment for {app_id}",
            'Enabled': True,
            'Origins': {
                'Quantity': 1,
                'Items': [{
                    'Id': f"S3-{bucket_name}",
                    'DomainName': f"{bucket_name}.s3.{region}.amazonaws.com",
                    'S3OriginConfig': {
                        'OriginAccessIdentity': f"origin-access-identity/cloudfront/{oai_id}"
                    }
                }]
            },
            'DefaultRootObject': 'index.html',
            'DefaultCacheBehavior': {
                'TargetOriginId': f"S3-{bucket_name}",
                'ViewerProtocolPolicy': 'redirect-to-https',
                'AllowedMethods': {
                    'Quantity': 2,
                    'Items': ['GET', 'HEAD'],
                    'CachedMethods': {
                        'Quantity': 2,
                        'Items': ['GET', 'HEAD']
                    }
                },
                'ForwardedValues': {
                    'QueryString': False,
                    'Cookies': {'Forward': 'none'}
                },
                'MinTTL': 0,
                'DefaultTTL': 86400,
                'MaxTTL': 31536000,
                'Compress': True,
                'TrustedSigners': {
                    'Enabled': False,
                    'Quantity': 0
                }
            },
            'CustomErrorResponses': {
                'Quantity': 2,
                'Items': [
                    {
                        'ErrorCode': 403,
                        'ResponsePagePath': '/index.html',
                        'ResponseCode': '200',
                        'ErrorCachingMinTTL': 300
                    },
                    {
                        'ErrorCode': 404,
                        'ResponsePagePath': '/index.html',
                        'ResponseCode': '200',
                        'ErrorCachingMinTTL': 300
                    }
                ]
            }
        }
        
        cf_response = cloudfront.create_distribution(
            DistributionConfig=distribution_config
        )
        
        distribution_id = cf_response['Distribution']['Id']
        distribution_domain = cf_response['Distribution']['DomainName']
        
        resources.append({
            "type": "cloudfront",
            "name": distribution_id,
            "dns_name": distribution_domain,
            "status": "created"
        })
        print(f"✓ CloudFront distribution created: {distribution_id}")
        print(f"✓ Distribution domain: {distribution_domain}")
        print(f"→ Static infrastructure ready. Build agent will build and upload files.")
        
        return resources
    
    async def _provision_ec2_app(
        self,
        session: boto3.Session,
        state: GraphState,
        status_callback=None,
    ) -> List[Dict[str, Any]]:
        """Provision EC2 application.

        EC2-specific bootstrapping is not productionized yet. Fail explicitly
        instead of silently deploying ECS under an EC2 label.
        """
        raise Exception("ec2_app provisioning is not implemented; choose ecs_app until EC2 is supported")

    async def _provision_ec2_with_db(
        self,
        session: boto3.Session,
        state: GraphState
    ) -> List[Dict[str, Any]]:
        """Provision EC2 with RDS database.

        EC2-specific bootstrapping is not productionized yet. Fail explicitly
        instead of silently deploying ECS+RDS under an EC2 label.
        """
        raise Exception("ec2_with_db provisioning is not implemented; choose ecs_with_db until EC2 is supported")

    async def _provision_ecs_with_db(
        self,
        session: boto3.Session,
        state: GraphState,
        status_callback=None,
    ) -> List[Dict[str, Any]]:
        """
        Provision ECS Fargate application with RDS database.

        Creates:
        - All ECS resources (via _provision_ecs_app)
        - RDS PostgreSQL instance
        - DB security group (allow access from ECS task security group)
        - DATABASE_URL environment variable injected into ECS task
        """
        # Step 1: Provision ECS infrastructure first
        resources = await self._provision_ecs_app(session, state, status_callback=status_callback)

        config = state["deployment_spec"].intent.configuration
        app_id = config["app_id"]
        region = session.region_name or 'us-east-1'

        import hashlib as _hl
        _short_id = _hl.md5(app_id.encode()).hexdigest()[:12]

        # Determine DB engine from framework
        framework = (config.get("framework") or "").lower()
        if any(kw in framework for kw in ['mysql', 'laravel', 'symfony', 'rails', 'codeigniter']):
            db_engine = 'mysql'
            db_port = 3306
            db_instance_class = 'db.t3.micro'
        else:
            db_engine = 'postgres'
            db_port = 5432
            db_instance_class = 'db.t3.micro'

        db_instance_id = f"opsynth-db-{app_id[:12]}"
        db_username = 'appuser'
        import secrets as _secrets
        db_password = _secrets.token_urlsafe(24)

        rds = session.client('rds', region_name=region)
        ec2_client = session.client('ec2', region_name=region)

        # Step 2: Create DB security group
        db_sg_name = f"opsynth-db-sg-{_short_id}"
        try:
            sg_resp = ec2_client.create_security_group(
                GroupName=db_sg_name,
                Description=f"RDS security group for OpSynth app {app_id}",
            )
            db_sg_id = sg_resp['GroupId']
            resources.append({"type": "security_group", "name": db_sg_name, "id": db_sg_id, "status": "created"})

            # Allow inbound from ECS task security group
            ecs_sg_id = None
            for r in resources:
                if r.get("type") == "security_group" and r.get("name", "").startswith("opsynth-sg-"):
                    ecs_sg_id = r.get("id")
                    break

            if ecs_sg_id:
                ec2_client.authorize_security_group_ingress(
                    GroupId=db_sg_id,
                    IpPermissions=[{
                        "IpProtocol": "tcp",
                        "FromPort": db_port,
                        "ToPort": db_port,
                        "UserIdGroupPairs": [{"GroupId": ecs_sg_id}]
                    }]
                )

            print(f"✓ DB security group created: {db_sg_name}")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", f"✓ DB security group created")
        except ec2_client.exceptions.ClientError as e:
            if 'already exists' in str(e):
                # Find existing
                sgs = ec2_client.describe_security_groups(GroupNames=[db_sg_name])
                db_sg_id = sgs['SecurityGroups'][0]['GroupId']
                resources.append({"type": "security_group", "name": db_sg_name, "id": db_sg_id, "status": "exists"})
            else:
                print(f"  ⚠ DB security group creation failed: {e}")
                db_sg_id = None

        # Step 3: Create RDS instance
        try:
            rds_params = {
                "DBInstanceIdentifier": db_instance_id,
                "DBInstanceClass": db_instance_class,
                "Engine": db_engine,
                "MasterUsername": db_username,
                "MasterUserPassword": db_password,
                "AllocatedStorage": 20,
                "StorageType": "gp2",
                "PubliclyAccessible": False,
                "DBName": f"app{app_id[:4]}",
                "VpcSecurityGroupIds": [db_sg_id] if db_sg_id else [],
                "Tags": [
                    {"Key": "ManagedBy", "Value": "OpSynth"},
                    {"Key": "AppId", "Value": app_id},
                ],
            }

            rds.create_db_instance(**rds_params)
            print(f"✓ RDS instance creating: {db_instance_id} ({db_engine})")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", f"✓ RDS instance creating ({db_engine})...")

            # Wait for RDS to become available (can take 5-10 min)
            print(f"  ⏳ Waiting for RDS instance to become available...")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioning", "⏳ Waiting for RDS instance to become available...")
            waiter = rds.get_waiter('db_instance_available')
            waiter.wait(DBInstanceIdentifier=db_instance_id, WaiterConfig={'Delay': 30, 'MaxAttempts': 40})

            # Get the endpoint
            db_info = rds.describe_db_instances(DBInstanceIdentifier=db_instance_id)
            db_endpoint = db_info['DBInstances'][0]['Endpoint']
            db_host = db_endpoint['Address']
            db_port_actual = db_endpoint['Port']

            db_url = f"{db_engine}://{db_username}:{db_password}@{db_host}:{db_port_actual}/app{app_id[:4]}"

            resources.append({
                "type": "rds",
                "name": db_instance_id,
                "engine": db_engine,
                "endpoint": db_host,
                "port": db_port_actual,
                "db_name": f"app{app_id[:4]}",
                "database_url_set": True,
                "status": "created",
            })
            print(f"✓ RDS instance available: {db_host}:{db_port_actual}")
            if status_callback:
                await status_callback("infrastructure_agent", "provisioned", f"✓ RDS instance available: {db_host}:{db_port_actual}")

            # Step 4: Inject DATABASE_URL into ECS task definition
            ecs = session.client('ecs', region_name=region)
            service_name = f"opsynth-service-{app_id}"

            clusters = ecs.list_clusters().get("clusterArns", [])
            target_cluster = None
            for arn in clusters:
                if app_id in arn:
                    target_cluster = arn.split("/")[-1]
                    break
            if not target_cluster and clusters:
                target_cluster = clusters[0].split("/")[-1]

            if target_cluster:
                try:
                    svc_desc = ecs.describe_services(cluster=target_cluster, services=[service_name])
                    services = svc_desc.get("services", [])
                    if services and services[0].get("taskDefinition"):
                        task_def_arn = services[0]["taskDefinition"]
                        task_def = ecs.describe_task_definition(taskDefinition=task_def_arn)["taskDefinition"]

                        container = task_def["containerDefinitions"][0]
                        existing_env = {e["name"]: e for e in container.get("environment", [])}
                        existing_env["DATABASE_URL"] = {"name": "DATABASE_URL", "value": db_url}
                        container["environment"] = list(existing_env.values())

                        new_task_def = {
                            "family": task_def["family"],
                            "taskRoleArn": task_def.get("taskRoleArn"),
                            "executionRoleArn": task_def.get("executionRoleArn"),
                            "networkMode": task_def.get("networkMode", "awsvpc"),
                            "containerDefinitions": task_def["containerDefinitions"],
                            "requiresCompatibilities": task_def.get("requiresCompatibilities", ["FARGATE"]),
                            "cpu": task_def.get("cpu", "256"),
                            "memory": task_def.get("memory", "512"),
                        }
                        new_task = ecs.register_task_definition(**new_task_def)
                        new_task_arn = new_task["taskDefinition"]["taskDefinitionArn"]

                        ecs.update_service(
                            cluster=target_cluster,
                            service=service_name,
                            taskDefinition=new_task_arn,
                            forceNewDeployment=True,
                        )
                        print(f"✓ Updated ECS task with DATABASE_URL env var")
                except Exception as e:
                    print(f"  ⚠ Failed to update ECS task with DATABASE_URL: {e}")

        except rds.exceptions.DBInstanceAlreadyExistsFault:
            db_info = rds.describe_db_instances(DBInstanceIdentifier=db_instance_id)
            db_endpoint = db_info['DBInstances'][0]['Endpoint']
            db_host = db_endpoint['Address']
            db_port_actual = db_endpoint['Port']
            resources.append({
                "type": "rds",
                "name": db_instance_id,
                "engine": db_engine,
                "endpoint": db_host,
                "port": db_port_actual,
                "db_name": f"app{app_id[:4]}",
                "database_url_set": False,
                "status": "exists",
            })
            print(f"→ RDS instance already exists: {db_host}")
        except Exception as e:
            print(f"✗ RDS provisioning failed: {e}")
            resources.append({"type": "rds", "name": db_instance_id, "status": "failed", "error": str(e)})

        return resources

