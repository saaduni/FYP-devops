"""Clean up all AWS resources created for app_id 5fca4dd4-5d54-48b4-a129-8d61e349d6aa."""
import sys
from pathlib import Path

B = Path(__file__).resolve().parent
sys.path.insert(0, str(B))
sys.path.insert(0, str(B / "api"))

from dotenv import load_dotenv
load_dotenv(B / "api" / ".env")

from api.core.services.aws_account_service import AWSAccountService

s = AWSAccountService()
sess = s.assume_user_account_role("025277631523")

ecs = sess.client("ecs")
elbv2 = sess.client("elbv2")
ecr = sess.client("ecr")
iam = sess.client("iam")
logs = sess.client("logs")
cw = sess.client("cloudwatch")

def delete_ecs_services_and_clusters():
    print("\n=== ECS Services & Clusters ===")
    clusters = ecs.list_clusters()["clusterArns"]
    target_clusters = [c for c in clusters if "5fca4dd4" in c]
    
    for carn in target_clusters:
        cname = carn.split("/")[-1]
        svcs = ecs.list_services(cluster=cname)["serviceArns"]
        for sarn in svcs:
            sname = sarn.split("/")[-1]
            print(f"  Deleting ECS service: {sname}")
            try:
                ecs.update_service(cluster=cname, service=sname, desiredCount=0)
                ecs.delete_service(cluster=cname, service=sname, force=True)
                print(f"    ✓ Deleted")
            except Exception as e:
                print(f"    ✗ {e}")
        
        # Wait for services to drain
        import time
        time.sleep(10)
        
        print(f"  Deleting ECS cluster: {cname}")
        try:
            ecs.delete_cluster(cluster=cname)
            print(f"    ✓ Deleted")
        except Exception as e:
            print(f"    ✗ {e}")

def delete_albs_and_target_groups():
    print("\n=== ALBs & Target Groups ===")
    lbs = elbv2.describe_load_balancers()["LoadBalancers"]
    target_lbs = [lb for lb in lbs if "5fca4dd4" in lb["LoadBalancerName"]]
    
    for lb in target_lbs:
        lb_arn = lb["LoadBalancerArn"]
        lb_name = lb["LoadBalancerName"]
        print(f"  Deleting ALB: {lb_name}")
        try:
            elbv2.delete_load_balancer(LoadBalancerArn=lb_arn)
            print(f"    ✓ Deleted")
        except Exception as e:
            print(f"    ✗ {e}")
    
    # Wait for ALBs to delete
    import time
    time.sleep(15)
    
    tgs = elbv2.describe_target_groups()["TargetGroups"]
    target_tgs = [tg for tg in tgs if "5fca4dd4" in tg["TargetGroupName"]]
    
    for tg in target_tgs:
        tg_arn = tg["TargetGroupArn"]
        tg_name = tg["TargetGroupName"]
        print(f"  Deleting target group: {tg_name}")
        try:
            elbv2.delete_target_group(TargetGroupArn=tg_arn)
            print(f"    ✓ Deleted")
        except Exception as e:
            print(f"    ✗ {e}")

def delete_ecr_repos():
    print("\n=== ECR Repositories ===")
    repos = ecr.describe_repositories()["repositories"]
    target_repos = [r for r in repos if "5fca4dd4" in r["repositoryName"]]
    
    for repo in target_repos:
        rname = repo["repositoryName"]
        print(f"  Deleting ECR repo: {rname}")
        try:
            ecr.delete_repository(repositoryName=rname, force=True)
            print(f"    ✓ Deleted")
        except Exception as e:
            print(f"    ✗ {e}")

def delete_iam_roles():
    print("\n=== IAM Roles ===")
    role_prefixes = [
        "opsynth-ecs-execution-",
        "opsynth-ecs-task-",
        "opsynth-lambda-",
    ]
    
    for role in iam.list_roles()["Roles"]:
        rname = role["RoleName"]
        if any(prefix in rname for prefix in role_prefixes):
            # Only delete if related to our app_id hash
            if any(h in rname for h in ["5fca4dd4", "bf6b05685a87", "a48dd2552d3a"]):
                print(f"  Deleting IAM role: {rname}")
                try:
                    # Detach all policies first
                    attached = iam.list_attached_role_policies(RoleName=rname)["AttachedPolicies"]
                    for pol in attached:
                        iam.detach_role_policy(RoleName=rname, PolicyArn=pol["PolicyArn"])
                    
                    inline = iam.list_role_policies(RoleName=rname)["PolicyNames"]
                    for pol in inline:
                        iam.delete_role_policy(RoleName=rname, PolicyName=pol)
                    
                    iam.delete_role(RoleName=rname)
                    print(f"    ✓ Deleted")
                except Exception as e:
                    print(f"    ✗ {e}")

def delete_log_groups():
    print("\n=== CloudWatch Log Groups ===")
    groups = logs.describe_log_groups()["logGroups"]
    target_groups = [g for g in groups if "5fca4dd4" in g["logGroupName"]]
    
    for g in target_groups:
        gname = g["logGroupName"]
        print(f"  Deleting log group: {gname}")
        try:
            logs.delete_log_group(logGroupName=gname)
            print(f"    ✓ Deleted")
        except Exception as e:
            print(f"    ✗ {e}")

def delete_cloudwatch_dashboards():
    print("\n=== CloudWatch Dashboards ===")
    dashboards = cw.list_dashboards()["DashboardEntries"]
    target_dbs = [d for d in dashboards if "5fca4dd4" in d["DashboardName"]]
    
    for db in target_dbs:
        dbname = db["DashboardName"]
        print(f"  Deleting dashboard: {dbname}")
        try:
            cw.delete_dashboards(DashboardNames=[dbname])
            print(f"    ✓ Deleted")
        except Exception as e:
            print(f"    ✗ {e}")

if __name__ == "__main__":
    import time
    
    print("Starting cleanup of AWS resources for app 5fca4dd4-5d54-48b4-a129-8d61e349d6aa")
    print("Account: 025277631523")
    
    delete_ecs_services_and_clusters()
    delete_albs_and_target_groups()
    delete_ecr_repos()
    delete_iam_roles()
    delete_log_groups()
    delete_cloudwatch_dashboards()
    
    print("\n=== Cleanup Complete ===")
