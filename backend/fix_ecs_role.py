"""Create the ECS service-linked role in the tenant AWS account."""
import sys, os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "api"))

from dotenv import load_dotenv
load_dotenv(BACKEND_DIR / "api" / ".env")

from api.core.services.aws_account_service import AWSAccountService

account_id = "025277631523"
svc = AWSAccountService()
session = svc.assume_user_account_role(account_id)

iam = session.client("iam")

try:
    iam.create_service_linked_role(AWSServiceName="ecs.amazonaws.com")
    print("Created ECS service-linked role")
except iam.exceptions.InvalidInputException as e:
    if "already exists" in str(e) or "Service linked role" in str(e):
        print("ECS service-linked role already exists")
    else:
        print(f"Error: {e}")
except Exception as e:
    if "already exists" in str(e).lower():
        print("ECS service-linked role already exists")
    else:
        print(f"Error: {e}")
