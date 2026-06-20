#!/usr/bin/env python3
"""Quick cleanup of all AWS resources."""
import sys
from pathlib import Path

B = Path(__file__).resolve().parent
sys.path.insert(0, str(B))
sys.path.insert(0, str(B / "api"))

from dotenv import load_dotenv
load_dotenv(B / "api" / ".env")

from api.core.services.aws_account_service import AWSAccountService

ACCOUNT_ID = os.getenv("AWS_ACCOUNT_ID")
if not ACCOUNT_ID:
    print("ERROR: Set AWS_ACCOUNT_ID environment variable")
    sys.exit(1)

s = AWSAccountService()
sess = s.assume_user_account_role(ACCOUNT_ID)

ecs = sess.client('ecs')
elbv2 = sess.client('elbv2')
ecr = sess.client('ecr')
codebuild = sess.client('codebuild')
logs = sess.client('logs')
cloudwatch = sess.client('cloudwatch')
s3 = sess.resource('s3')
iam = sess.client('iam')
ec2 = sess.client('ec2')

print("Starting cleanup...")

# Delete ECS services
print("\n1. Deleting ECS services...")
for cluster in ['opsynth-cluster-b2b5a219-05b5-49e1-9754-a25451859260', 'opsynth-cluster-38d23911-26ae-49c9-af78-2ed4af51c283', 'opsynth-cluster-03034931-6fca-467c-a91c-3fc0880a09a1']:
    try:
        svcs = ecs.list_services(cluster=cluster)['serviceArns']
        for svc in svcs:
            name = svc.split('/')[-1]
            ecs.update_service(cluster=cluster, service=name, desiredCount=0)
            print(f"  Stopped {name}")
        time.sleep(5)
        for svc in svcs:
            name = svc.split('/')[-1]
            ecs.delete_service(cluster=cluster, service=name)
            print(f"  Deleted service {name}")
    except Exception as e:
        print(f"  Skip cluster {cluster}: {e}")

# Delete ECS clusters
print("\n2. Deleting ECS clusters...")
for cluster in ['opsynth-cluster-b2b5a219-05b5-49e1-9754-a25451859260', 'opsynth-cluster-38d23911-26ae-49c9-af78-2ed4af51c283', 'opsynth-cluster-03034931-6fca-467c-a91c-3fc0880a09a1']:
    try:
        ecs.delete_cluster(cluster=cluster)
        print(f"  Deleted {cluster}")
    except Exception as e:
        print(f"  Skip {cluster}: {e}")

# Delete ALBs
print("\n3. Deleting ALBs...")
for lb in elbv2.describe_load_balancers()['LoadBalancers']:
    if lb['LoadBalancerName'].startswith('opsynth-alb-'):
        try:
            elbv2.delete_load_balancer(LoadBalancerArn=lb['LoadBalancerArn'])
            print(f"  Deleted {lb['LoadBalancerName']}")
        except Exception as e:
            print(f"  Skip {lb['LoadBalancerName']}: {e}")

# Delete target groups
print("\n4. Deleting target groups...")
for tg in elbv2.describe_target_groups()['TargetGroups']:
    if tg['TargetGroupName'].startswith('opsynth-tg-'):
        try:
            elbv2.delete_target_group(TargetGroupArn=tg['TargetGroupArn'])
            print(f"  Deleted {tg['TargetGroupName']}")
        except Exception as e:
            print(f"  Skip {tg['TargetGroupName']}: {e}")

# Delete ECR repos
print("\n5. Deleting ECR repos...")
for repo in ecr.describe_repositories()['repositories']:
    if repo['repositoryName'].startswith('opsynth-'):
        try:
            ecr.delete_repository(repositoryName=repo['repositoryName'], force=True)
            print(f"  Deleted {repo['repositoryName']}")
        except Exception as e:
            print(f"  Skip {repo['repositoryName']}: {e}")

# Delete CodeBuild projects
print("\n6. Deleting CodeBuild projects...")
for proj in codebuild.list_projects()['projects']:
    if proj.startswith('opsynth-'):
        try:
            codebuild.delete_project(name=proj)
            print(f"  Deleted {proj}")
        except Exception as e:
            print(f"  Skip {proj}: {e}")

# Delete CloudWatch log groups
print("\n7. Deleting CloudWatch log groups...")
for lg in logs.describe_log_groups()['logGroups']:
    if '/opsynth' in lg['logGroupName'] or '/ecs/opsynth' in lg['logGroupName']:
        try:
            logs.delete_log_group(logGroupName=lg['logGroupName'])
            print(f"  Deleted {lg['logGroupName']}")
        except Exception as e:
            print(f"  Skip {lg['logGroupName']}: {e}")

# Delete CloudWatch dashboards
print("\n8. Deleting CloudWatch dashboards...")
for dash in cloudwatch.list_dashboards()['DashboardEntries']:
    if dash['DashboardName'].startswith('devops-ai-'):
        try:
            cloudwatch.delete_dashboards(DashboardNames=[dash['DashboardName']])
            print(f"  Deleted {dash['DashboardName']}")
        except Exception as e:
            print(f"  Skip {dash['DashboardName']}: {e}")

# Delete S3 bucket
print("\n9. Deleting S3 bucket...")
try:
    bucket = s3.Bucket('opsynth-build-025277631523-us-east-1')
    bucket.objects.all().delete()
    bucket.delete()
    print("  Deleted S3 bucket")
except Exception as e:
    print(f"  Skip S3: {e}")

# Delete IAM roles
print("\n10. Deleting IAM roles...")
for role in iam.list_roles()['Roles']:
    if role['RoleName'].startswith('opsynth-'):
        try:
            for policy in iam.list_attached_role_policies(RoleName=role['RoleName'])['AttachedPolicies']:
                iam.detach_role_policy(RoleName=role['RoleName'], PolicyArn=policy['PolicyArn'])
            for policy in iam.list_role_policies(RoleName=role['RoleName'])['PolicyNames']:
                iam.delete_role_policy(RoleName=role['RoleName'], PolicyName=policy)
            iam.delete_role(RoleName=role['RoleName'])
            print(f"  Deleted {role['RoleName']}")
        except Exception as e:
            print(f"  Skip {role['RoleName']}: {e}")

# Delete security groups
print("\n11. Deleting security groups...")
for sg in ec2.describe_security_groups()['SecurityGroups']:
    if sg['GroupName'].startswith('opsynth-') and sg['GroupName'] != 'default':
        try:
            ec2.delete_security_group(GroupId=sg['GroupId'])
            print(f"  Deleted {sg['GroupName']}")
        except Exception as e:
            print(f"  Skip {sg['GroupName']}: {e}")

print("\n=== CLEANUP COMPLETE ===")
