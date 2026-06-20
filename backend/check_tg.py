"""Check target group health for all ALBs."""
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
elbv2 = sess.client("elbv2")

# List all target groups
tgs = elbv2.describe_target_groups()
for tg in tgs["TargetGroups"]:
    tg_arn = tg["TargetGroupArn"]
    tg_name = tg.get("TargetGroupName", "")
    health_path = tg.get("HealthCheckPath", "")
    health_port = tg.get("HealthCheckPort", "")
    
    # Get target health
    try:
        health = elbv2.describe_target_health(TargetGroupArn=tg_arn)
        targets = health.get("TargetHealthDescriptions", [])
        print(f"\nTG: {tg_name} (health_path={health_path}, port={health_port})")
        for t in targets:
            th = t.get("TargetHealth", {})
            target = t.get("Target", {})
            print(f"  Target {target.get('Id','')[:20]} port={target.get('Port')} state={th.get('State')} reason={th.get('Reason','')} description={th.get('Description','')[:100]}")
    except Exception as e:
        print(f"  Error: {e}")
