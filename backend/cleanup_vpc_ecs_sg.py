"""
Delete specific VPC, Security Groups, and ECS cluster.
Handles dependency cleanup order safely.
"""

import boto3
import sys
from pathlib import Path

B = Path(__file__).resolve().parent
sys.path.insert(0, str(B))
sys.path.insert(0, str(B / "api"))

from dotenv import load_dotenv
load_dotenv(B / "api" / ".env")

from api.core.services.aws_account_service import AWSAccountService

AWS_ACCOUNT_ID = "686458136386"
REGION = "us-east-1"

ECS_CLUSTER_NAME = "opsynth-cluster-2f80851d-563f-4020-9cfc-f14b6aea1d77"
VPC_ID = "vpc-0fca1596486008ce3"
SG_IDS = ["sg-0a2715ec254a0bc11", "sg-021518ad55ff4914c"]


def get_session():
    s = AWSAccountService()
    return s.assume_user_account_role(AWS_ACCOUNT_ID)


def delete_ecs_services_and_cluster(ecs_client, cluster_name):
    """Scale down and delete all services, then delete the cluster."""
    print(f"\n=== ECS Cluster: {cluster_name} ===")

    services = []
    paginator = ecs_client.get_paginator('list_services')
    for page in paginator.paginate(cluster=cluster_name):
        services.extend(page['serviceArns'])

    if services:
        print(f"  Found {len(services)} service(s)")
        for svc_arn in services:
            svc_name = svc_arn.split('/')[-1]
            print(f"  → Scaling down service {svc_name}...")
            ecs_client.update_service(cluster=cluster_name, service=svc_name, desiredCount=0)
            print(f"  → Deleting service {svc_name}...")
            ecs_client.delete_service(cluster=cluster_name, service=svc_name, force=True)
            print(f"    ✓ Deleted.")
    else:
        print("  No services found.")

    tasks = []
    paginator = ecs_client.get_paginator('list_tasks')
    for page in paginator.paginate(cluster=cluster_name):
        tasks.extend(page['taskArns'])

    if tasks:
        print(f"  Stopping {len(tasks)} remaining task(s)...")
        for t in tasks:
            try:
                ecs_client.stop_task(cluster=cluster_name, task=t, reason='cleanup')
            except Exception:
                pass

    print(f"  → Deleting cluster {cluster_name}...")
    try:
        ecs_client.delete_cluster(cluster=cluster_name)
        print(f"  ✓ Cluster deleted.")
    except Exception as e:
        print(f"  ✗ Could not delete cluster: {e}")


def delete_target_groups_for_vpc(elbv2_client, vpc_id):
    """Delete target groups attached to the VPC."""
    print(f"\n=== Target Groups for VPC {vpc_id} ===")
    tgs = elbv2_client.describe_target_groups()['TargetGroups']
    vpc_tgs = [tg for tg in tgs if tg.get('VpcId') == vpc_id]

    for tg in vpc_tgs:
        tg_arn = tg['TargetGroupArn']
        tg_name = tg['TargetGroupName']
        print(f"  → Deleting target group {tg_name}...")
        try:
            elbv2_client.delete_target_group(TargetGroupArn=tg_arn)
            print(f"    ✓ Deleted.")
        except Exception as e:
            print(f"    ✗ Could not delete: {e}")

    if not vpc_tgs:
        print("  No target groups found for this VPC.")


def delete_security_groups(ec2_client, sg_ids):
    """Delete security groups."""
    print(f"\n=== Security Groups ===")
    for sg_id in sg_ids:
        print(f"  → Deleting {sg_id}...")
        try:
            ec2_client.delete_security_group(GroupId=sg_id)
            print(f"    ✓ Deleted.")
        except Exception as e:
            print(f"    ✗ Could not delete: {e}")


def delete_vpc_dependencies(ec2_client, vpc_id):
    """Delete subnets, IGW, route tables, NAT gateways, ENIs, etc."""
    print(f"\n=== VPC Dependencies for {vpc_id} ===")

    # NAT Gateways
    nat_gws = ec2_client.describe_nat_gateways(
        Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}]
    )['NatGateways']
    for nat in nat_gws:
        print(f"  → Deleting NAT gateway {nat['NatGatewayId']}...")
        try:
            ec2_client.delete_nat_gateway(NatGatewayId=nat['NatGatewayId'])
            print(f"    ✓ Deleted.")
        except Exception as e:
            print(f"    ✗ Could not delete: {e}")

    # Subnets
    subnets = ec2_client.describe_subnets(
        Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}]
    )['Subnets']
    for subnet in subnets:
        sid = subnet['SubnetId']
        print(f"  → Deleting subnet {sid}...")
        try:
            ec2_client.delete_subnet(SubnetId=sid)
            print(f"    ✓ Deleted.")
        except Exception as e:
            print(f"    ✗ Could not delete: {e}")

    # Detach & delete IGWs
    igws = ec2_client.describe_internet_gateways(
        Filters=[{'Name': 'attachment.vpc-id', 'Values': [vpc_id]}]
    )['InternetGateways']
    for igw in igws:
        igwid = igw['InternetGatewayId']
        print(f"  → Detaching and deleting IGW {igwid}...")
        try:
            ec2_client.detach_internet_gateway(InternetGatewayId=igwid, VpcId=vpc_id)
            ec2_client.delete_internet_gateway(InternetGatewayId=igwid)
            print(f"    ✓ Deleted.")
        except Exception as e:
            print(f"    ✗ Could not delete: {e}")

    # Route tables (skip main)
    rts = ec2_client.describe_route_tables(
        Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}]
    )['RouteTables']
    for rt in rts:
        rt_id = rt['RouteTableId']
        # Check if it's the main route table
        is_main = any(assoc.get('Main', False) for assoc in rt.get('Associations', []))
        if is_main:
            print(f"  → Skipping main route table {rt_id}")
            continue
        print(f"  → Deleting route table {rt_id}...")
        try:
            ec2_client.delete_route_table(RouteTableId=rt_id)
            print(f"    ✓ Deleted.")
        except Exception as e:
            print(f"    ✗ Could not delete: {e}")

    # Network interfaces
    enis = ec2_client.describe_network_interfaces(
        Filters=[{'Name': 'vpc-id', 'Values': [vpc_id]}]
    )['NetworkInterfaces']
    for eni in enis:
        eni_id = eni['NetworkInterfaceId']
        print(f"  → Deleting network interface {eni_id}...")
        try:
            if eni.get('Attachment'):
                ec2_client.detach_network_interface(
                    AttachmentId=eni['Attachment']['AttachmentId'], Force=True
                )
            ec2_client.delete_network_interface(NetworkInterfaceId=eni_id)
            print(f"    ✓ Deleted.")
        except Exception as e:
            print(f"    ✗ Could not delete: {e}")


def delete_vpc(ec2_client, vpc_id):
    """Delete the VPC itself."""
    print(f"\n=== VPC: {vpc_id} ===")
    print(f"  → Deleting VPC {vpc_id}...")
    try:
        ec2_client.delete_vpc(VpcId=vpc_id)
        print(f"  ✓ VPC deleted.")
    except Exception as e:
        print(f"  ✗ Could not delete VPC: {e}")


def main():
    print(f"→ Assuming role in account {AWS_ACCOUNT_ID}")
    session = get_session()
    print(f"✓ Successfully assumed role in account {AWS_ACCOUNT_ID}\n")

    ecs = session.client('ecs', region_name=REGION)
    elbv2 = session.client('elbv2', region_name=REGION)
    ec2 = session.client('ec2', region_name=REGION)

    # 1. ECS cleanup first
    delete_ecs_services_and_cluster(ecs, ECS_CLUSTER_NAME)

    # 2. Target groups (may reference VPC or SG)
    delete_target_groups_for_vpc(elbv2, VPC_ID)

    # 3. Security groups
    delete_security_groups(ec2, SG_IDS)

    # 4. VPC dependencies
    delete_vpc_dependencies(ec2, VPC_ID)

    # 5. VPC itself
    delete_vpc(ec2, VPC_ID)

    print("\n=== Cleanup Complete ===")


if __name__ == "__main__":
    main()
