"""Test script to invoke Celery task without browser."""

import sys
from pathlib import Path

# Setup paths
backend_dir = Path(__file__).parent
api_dir = backend_dir / "api"
sys.path.insert(0, str(api_dir))
sys.path.insert(1, str(backend_dir))

# Load env
from dotenv import load_dotenv
load_dotenv(api_dir / ".env")

from celery_app import celery_app

# Test the task
result = celery_app.send_task(
    "tasks.run_deployment_pipeline",
    kwargs={
        "user_id": "test-user-123",
        "deployment_id": "test-deployment-456",
        "app_id": "test-app-789",
        "deployment_type": "ec2",
        "instance_type": "t2.micro",
        "db_instance_type": "db.t3.micro",
        "region": "us-east-1",
    }
)

print(f"Task sent! ID: {result.id}")
print(f"Waiting for result (timeout 60s)...")

try:
    # Wait up to 60 seconds for result
    task_result = result.get(timeout=60, propagate=False)
    if result.failed():
        print(f"Task failed with: {result.result}")
    else:
        print(f"Task completed! Result: {task_result}")
        print(f"State: {result.state}")
except Exception as e:
    print(f"Exception: {e}")
    print(f"Task state: {result.state}")
    print(f"Task result: {result.result}")