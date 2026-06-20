# ECS Resource Cleanup Scripts

Two ways to clean up OpSynth-created AWS resources:

## 1. Standalone Script (Recommended for bulk cleanup)

**File:** `cleanup_ecs_resources.py`

Cleans up ALL OpSynth resources in an AWS account.

### Usage

```bash
# Dry run (see what would be deleted)
python backend/api/scripts/cleanup_ecs_resources.py \
  --aws-account-id 879655065762 \
  --dry-run

# Actually delete resources
python backend/api/scripts/cleanup_ecs_resources.py \
  --aws-account-id 879655065762

# Specific region
python backend/api/scripts/cleanup_ecs_resources.py \
  --aws-account-id 879655065762 \
  --region us-west-2

# Custom prefix
python backend/api/scripts/cleanup_ecs_resources.py \
  --aws-account-id 879655065762 \
  --prefix myapp
```

### What It Deletes

1. **ECS Services** - Scales down and deletes all services
2. **ECS Task Definitions** - Deregisters all task definitions
3. **ECS Clusters** - Deletes all clusters
4. **Application Load Balancers** - Deletes ALBs and listeners
5. **Target Groups** - Deletes all target groups
6. **ECR Repositories** - Deletes repos (including images)
7. **CloudWatch Log Groups** - Deletes all log groups
8. **IAM Roles** - Detaches policies and deletes roles
9. **Security Groups** - Deletes custom security groups

### Safety Features

- **Dry run mode** - See what would be deleted without actually deleting
- **Confirmation prompt** - Requires typing "yes" to proceed
- **Prefix filtering** - Only deletes resources with specific prefix
- **Detailed logging** - Shows exactly what's being deleted
- **Error handling** - Continues even if some resources fail

### Example Output

```
🔐 Assuming role: arn:aws:iam::879655065762:role/OrganizationAccountAccessRole
============================================================
🧹 Starting cleanup for account: 879655065762
   Region: us-east-1
   Prefix: opsynth
   Dry run: False
============================================================

📦 Cleaning up ECS Services...
   ⏳ Scaled down service: opsynth-service-eaf1ddd8
   ✓ Deleted service: opsynth-service-eaf1ddd8

📋 Cleaning up ECS Task Definitions...
   ✓ Deregistered: opsynth-task-eaf1ddd8:1

🏢 Cleaning up ECS Clusters...
   ✓ Deleted cluster: opsynth-cluster-eaf1ddd8

⚖️  Cleaning up Application Load Balancers...
   ✓ Deleted listener for ALB: opsynth-alb-eaf1ddd8
   ✓ Deleted ALB: opsynth-alb-eaf1ddd8

🎯 Cleaning up Target Groups...
   ✓ Deleted target group: opsynth-tg-eaf1ddd8

📦 Cleaning up ECR Repositories...
   ✓ Deleted ECR repository: opsynth-eaf1ddd8

📊 Cleaning up CloudWatch Log Groups...
   ✓ Deleted log group: /ecs/opsynth-eaf1ddd8

🔐 Cleaning up IAM Roles...
   ✓ Detached policy from role: opsynth-ecs-execution-eaf1ddd8
   ✓ Deleted IAM role: opsynth-ecs-execution-eaf1ddd8
   ✓ Deleted IAM role: opsynth-ecs-task-eaf1ddd8

🛡️  Cleaning up Security Groups...
   ✓ Deleted security group: opsynth-sg-eaf1ddd8

============================================================
📊 Cleanup Summary
============================================================

✅ Successfully deleted (15):
   • ECS Service: opsynth-service-eaf1ddd8
   • Task Definition: opsynth-task-eaf1ddd8:1
   • ECS Cluster: opsynth-cluster-eaf1ddd8
   • ALB: opsynth-alb-eaf1ddd8
   • Target Group: opsynth-tg-eaf1ddd8
   • ECR Repository: opsynth-eaf1ddd8
   • Log Group: /ecs/opsynth-eaf1ddd8
   • IAM Role: opsynth-ecs-execution-eaf1ddd8
   • IAM Role: opsynth-ecs-task-eaf1ddd8
   • Security Group: opsynth-sg-eaf1ddd8

============================================================
✨ Cleanup complete!
============================================================
```

## 2. Programmatic Cleanup (For API integration)

**File:** `backend/api/core/services/cleanup_service.py`

Use this from your API to clean up specific deployments.

### Usage

```python
from core.services.cleanup_service import CleanupService
from core.services.aws_account_service import AWSAccountService

# Get user's AWS session
account_service = AWSAccountService()
user_session = account_service.assume_user_account_role(aws_account_id)

# Clean up deployment
result = await CleanupService.cleanup_deployment(
    deployment_id="abc-123",
    user_session=user_session,
    app_id="eaf1ddd8-5829-4bf7-bf16-1b013e3912b0"
)

print(f"Deleted: {len(result['deleted'])} resources")
print(f"Failed: {len(result['failed'])} resources")
```

### Add API Endpoint

Add this to `backend/api/core/routes/deploy/routes.py`:

```python
@router.delete("/applications/{app_id}/deployments/{deployment_id}")
async def delete_deployment(
    app_id: str,
    deployment_id: str,
    current_user: dict = Depends(get_current_user)
):
    """Delete a deployment and clean up all AWS resources."""
    
    # Get user's AWS account
    user_doc = db.collection("users").document(current_user["uid"]).get()
    aws_account_id = user_doc.to_dict().get("aws_account_id")
    
    # Get AWS session
    account_service = AWSAccountService()
    user_session = account_service.assume_user_account_role(aws_account_id)
    
    # Clean up resources
    result = await CleanupService.cleanup_deployment(
        deployment_id=deployment_id,
        user_session=user_session,
        app_id=app_id
    )
    
    # Update deployment record
    db.collection("deployments").document(deployment_id).update({
        "status": "deleted",
        "deleted_at": datetime.utcnow().isoformat(),
        "cleanup_result": result
    })
    
    return result
```

## Troubleshooting

### "Access Denied" errors
- Ensure the OrganizationAccountAccessRole exists in the target account
- Check that the role has sufficient permissions

### Resources still exist after cleanup
- Some resources (like CloudFront) take time to delete
- Run the script again after 15-20 minutes
- Check for dependencies (e.g., ALB must be deleted before target groups)

### Script hangs
- ECS services can take 5-10 minutes to fully delete
- ALB deletion can take 2-3 minutes
- Be patient or use Ctrl+C and run again

## Best Practices

1. **Always dry run first** - See what will be deleted
2. **Clean up regularly** - Don't let resources accumulate
3. **Check AWS Console** - Verify resources are actually deleted
4. **Monitor costs** - Ensure no orphaned resources are charging you
5. **Keep logs** - Save cleanup output for audit trail

## Cost Savings

Running this cleanup regularly can save significant costs:

- **ECS Fargate**: ~$30-40/month per deployment
- **Application Load Balancer**: ~$16/month per ALB
- **ECR Storage**: ~$0.10/GB/month
- **CloudWatch Logs**: ~$0.50/GB/month

**Example:** If you have 5 test deployments running, cleanup saves ~$250/month!
