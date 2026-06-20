"""List all AWS resources across services in account 025277631523."""
import sys
from pathlib import Path

B = Path(__file__).resolve().parent
sys.path.insert(0, str(B))
sys.path.insert(0, str(B / "api"))

from dotenv import load_dotenv
load_dotenv(B / "api" / ".env")

from api.core.services.aws_account_service import AWSAccountService

s = AWSAccountService()
sess = s.assume_user_account_role("686458136386")

# ECS
print("\n=== ECS Clusters ===")
ecs = sess.client("ecs")
for c in ecs.list_clusters()["clusterArns"]:
    print(f"  {c}")

# ECR
print("\n=== ECR Repositories ===")
ecr = sess.client("ecr")
for r in ecr.describe_repositories()["repositories"]:
    print(f"  {r['repositoryName']} ({r['repositoryUri']})")

# ALBs
print("\n=== Application Load Balancers ===")
elbv2 = sess.client("elbv2")
for lb in elbv2.describe_load_balancers()["LoadBalancers"]:
    print(f"  {lb['LoadBalancerName']} - {lb['DNSName']} ({lb['Scheme']})")

# Target Groups
print("\n=== Target Groups ===")
for tg in elbv2.describe_target_groups()["TargetGroups"]:
    print(f"  {tg['TargetGroupName']} (port={tg['Port']}, health={tg['HealthCheckPath']})")

# IAM Roles
print("\n=== IAM Roles ===")
iam = sess.client("iam")
roles = iam.list_roles()["Roles"]
print(f"  Total roles: {len(roles)}")
for role in roles:
    if any(p in role["RoleName"] for p in ["opsynth", "ecs", "lambda", "ecr", "codebuild"]):
        print(f"    {role['RoleName']}")

# Security Groups
print("\n=== Security Groups ===")
ec2 = sess.client("ec2")
for sg in ec2.describe_security_groups()["SecurityGroups"]:
    if sg["GroupName"] != "default":
        print(f"  {sg['GroupName']} ({sg['GroupId']}) in {sg['VpcId']}")

# VPCs
print("\n=== VPCs ===")
for vpc in ec2.describe_vpcs()["Vpcs"]:
    name = next((t["Value"] for t in vpc.get("Tags", []) if t["Key"] == "Name"), "Untagged")
    print(f"  {name} ({vpc['VpcId']}) - {vpc['CidrBlock']}")

# CloudWatch Log Groups
print("\n=== CloudWatch Log Groups ===")
logs = sess.client("logs")
for g in logs.describe_log_groups()["logGroups"]:
    print(f"  {g['logGroupName']}")

# CloudWatch Dashboards
print("\n=== CloudWatch Dashboards ===")
cw = sess.client("cloudwatch")
for d in cw.list_dashboards()["DashboardEntries"]:
    print(f"  {d['DashboardName']}")

# CodeBuild Projects
print("\n=== CodeBuild Projects ===")
cb = sess.client("codebuild")
for p in cb.list_projects()["projects"]:
    print(f"  {p}")

# S3 Buckets
print("\n=== S3 Buckets ===")
s3 = sess.client("s3")
for b in s3.list_buckets()["Buckets"]:
    print(f"  {b['Name']}")

print("\n=== Resource Inventory Complete ===")
