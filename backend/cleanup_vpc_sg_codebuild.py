#!/usr/bin/env python3
import sys, time
from pathlib import Path
B = Path(__file__).resolve().parent
sys.path.insert(0, str(B))
sys.path.insert(0, str(B / "api"))
from dotenv import load_dotenv
load_dotenv(B / "api" / ".env")
from api.core.services.aws_account_service import AWSAccountService

ACCOUNT_ID = "686458136386"
REGION = "us-east-1"
VPC_ID = "vpc-03ba443880fd6f490"

def log(msg): print(msg, flush=True)

def force_delete(session, dry_run):
    ec2 = session.client("ec2", region_name=REGION)
    codebuild = session.client("codebuild", region_name=REGION)
    elbv2 = session.client("elbv2", region_name=REGION)
    ecs = session.client("ecs", region_name=REGION)

    # CodeBuild Projects
    log("\n=== CodeBuild Projects ===")
    for p in codebuild.list_projects()["projects"]:
        if dry_run:
            log(f"  [dry-run] delete {p}")
        else:
            try:
                codebuild.delete_project(name=p)
                log(f"  ✓ Deleted {p}")
            except Exception as e:
                log(f"  ✗ {p}: {e}")

    # VPC teardown
    log(f"\n=== VPC: {VPC_ID} ===")

    # ECS Services
    log("\n-- ECS Services --")
    for cluster_arn in ecs.list_clusters()["clusterArns"]:
        cluster_name = cluster_arn.split("/")[-1]
        for svc_arn in ecs.list_services(cluster=cluster_name)["serviceArns"]:
            svc_name = svc_arn.split("/")[-1]
            if dry_run:
                log(f"  [dry-run] delete {svc_name}")
            else:
                try:
                    ecs.update_service(cluster=cluster_name, service=svc_name, desiredCount=0)
                    ecs.delete_service(cluster=cluster_name, service=svc_name, force=True)
                    log(f"  ✓ Deleted {svc_name}")
                except Exception as e:
                    log(f"  ✗ {svc_name}: {e}")
    if not dry_run:
        time.sleep(15)

    # ECS Clusters
    log("\n-- ECS Clusters --")
    for cluster_arn in ecs.list_clusters()["clusterArns"]:
        cluster_name = cluster_arn.split("/")[-1]
        if dry_run:
            log(f"  [dry-run] delete {cluster_name}")
        else:
            try:
                ecs.delete_cluster(cluster=cluster_name)
                log(f"  ✓ Deleted {cluster_name}")
            except Exception as e:
                log(f"  ✗ {cluster_name}: {e}")

    # Target Groups
    log("\n-- Target Groups --")
    for tg in elbv2.describe_target_groups()["TargetGroups"]:
        if dry_run:
            log(f"  [dry-run] delete {tg['TargetGroupName']}")
        else:
            try:
                elbv2.delete_target_group(TargetGroupArn=tg["TargetGroupArn"])
                log(f"  ✓ Deleted {tg['TargetGroupName']}")
            except Exception as e:
                log(f"  ✗ {tg['TargetGroupName']}: {e}")

    # Load Balancers
    log("\n-- Load Balancers --")
    for lb in elbv2.describe_load_balancers()["LoadBalancers"]:
        if dry_run:
            log(f"  [dry-run] delete {lb['LoadBalancerName']}")
        else:
            try:
                elbv2.delete_load_balancer(LoadBalancerArn=lb["LoadBalancerArn"])
                log(f"  ✓ Deleted {lb['LoadBalancerName']}")
            except Exception as e:
                log(f"  ✗ {lb['LoadBalancerName']}: {e}")
    if not dry_run:
        time.sleep(10)

    # ENIs
    log("\n-- ENIs --")
    for eni in ec2.describe_network_interfaces(Filters=[{"Name": "vpc-id", "Values": [VPC_ID]}])["NetworkInterfaces"]:
        eni_id = eni["NetworkInterfaceId"]
        if dry_run:
            log(f"  [dry-run] delete {eni_id}")
        else:
            try:
                if eni.get("Status") == "in-use":
                    attach_id = eni.get("Attachment", {}).get("AttachmentId")
                    if attach_id:
                        try:
                            ec2.detach_network_interface(AttachmentId=attach_id, Force=True)
                        except:
                            pass
                ec2.delete_network_interface(NetworkInterfaceId=eni_id)
                log(f"  ✓ Deleted {eni_id}")
            except Exception as e:
                log(f"  ✗ {eni_id}: {e}")

    # Subnets
    log("\n-- Subnets --")
    for sn in ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [VPC_ID]}])["Subnets"]:
        if dry_run:
            log(f"  [dry-run] delete {sn['SubnetId']}")
        else:
            try:
                ec2.delete_subnet(SubnetId=sn["SubnetId"])
                log(f"  ✓ Deleted {sn['SubnetId']}")
            except Exception as e:
                log(f"  ✗ {sn['SubnetId']}: {e}")

    # Route Tables (non-main)
    log("\n-- Route Tables --")
    for rtb in ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [VPC_ID]}])["RouteTables"]:
        is_main = any(a.get("Main") for a in rtb.get("Associations", []))
        if is_main:
            continue
        if dry_run:
            log(f"  [dry-run] delete {rtb['RouteTableId']}")
        else:
            try:
                ec2.delete_route_table(RouteTableId=rtb["RouteTableId"])
                log(f"  ✓ Deleted {rtb['RouteTableId']}")
            except Exception as e:
                log(f"  ✗ {rtb['RouteTableId']}: {e}")

    # IGWs
    log("\n-- IGWs --")
    for igw in ec2.describe_internet_gateways(Filters=[{"Name": "attachment.vpc-id", "Values": [VPC_ID]}])["InternetGateways"]:
        if dry_run:
            log(f"  [dry-run] delete {igw['InternetGatewayId']}")
        else:
            try:
                ec2.detach_internet_gateway(InternetGatewayId=igw["InternetGatewayId"], VpcId=VPC_ID)
                ec2.delete_internet_gateway(InternetGatewayId=igw["InternetGatewayId"])
                log(f"  ✓ Deleted {igw['InternetGatewayId']}")
            except Exception as e:
                log(f"  ✗ {igw['InternetGatewayId']}: {e}")

    # NAT Gateways
    log("\n-- NAT Gateways --")
    for nat in ec2.describe_nat_gateways(Filters=[{"Name": "vpc-id", "Values": [VPC_ID]}])["NatGateways"]:
        if dry_run:
            log(f"  [dry-run] delete {nat['NatGatewayId']}")
        else:
            try:
                ec2.delete_nat_gateway(NatGatewayId=nat["NatGatewayId"])
                log(f"  ✓ Deleted {nat['NatGatewayId']}")
            except Exception as e:
                log(f"  ✗ {nat['NatGatewayId']}: {e}")

    # Security Groups
    log("\n-- Security Groups --")
    for sg in ec2.describe_security_groups(Filters=[{"Name": "vpc-id", "Values": [VPC_ID]}])["SecurityGroups"]:
        if sg["GroupName"] == "default":
            continue
        if dry_run:
            log(f"  [dry-run] delete {sg['GroupId']}")
        else:
            try:
                ec2.delete_security_group(GroupId=sg["GroupId"])
                log(f"  ✓ Deleted {sg['GroupId']}")
            except Exception as e:
                log(f"  ✗ {sg['GroupId']}: {e}")

    # VPC
    log("\n-- VPC --")
    if dry_run:
        log(f"  [dry-run] delete {VPC_ID}")
    else:
        try:
            ec2.delete_vpc(VpcId=VPC_ID)
            log(f"  ✓ Deleted VPC {VPC_ID}")
        except Exception as e:
            log(f"  ✗ VPC: {e}")

if __name__ == "__main__":
    dry_run = "--execute" not in sys.argv
    s = AWSAccountService()
    sess = s.assume_user_account_role(ACCOUNT_ID)
    log(f"{'DRY RUN' if dry_run else 'EXECUTE'} mode")
    force_delete(sess, dry_run)
    log("\nDone")
