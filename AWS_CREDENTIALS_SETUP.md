# AWS Credentials Setup Guide

## Current Issues Fixed

✅ **Temporary Fix Applied**: Invalid AWS credentials have been commented out to allow the server to start
✅ **Code Fix Applied**: RepoAnalysisService now gracefully handles missing AWS credentials

## How to Get Valid AWS Credentials

### Option 1: Create New IAM User (Recommended)

1. **Log into AWS Console**
   - Go to https://console.aws.amazon.com/
   - Navigate to IAM (Identity and Access Management)

2. **Create a New IAM User**
   - Click "Users" → "Create user"
   - User name: `devops-ai-agent-user`
   - Select "Provide user access to the AWS Management Console" (optional)
   - Click "Next"

3. **Set Permissions**
   - Choose "Attach policies directly"
   - Add these policies:
     - `AmazonS3FullAccess`
     - `AWSCodeBuildAdminAccess`
     - `IAMFullAccess` (for role creation)
     - `AmazonEC2FullAccess`
     - `AmazonRDSFullAccess`
   - Click "Next" → "Create user"

4. **Create Access Keys**
   - Click on the newly created user
   - Go to "Security credentials" tab
   - Scroll to "Access keys" section
   - Click "Create access key"
   - Choose "Application running outside AWS"
   - Click "Next" → "Create access key"
   - **IMPORTANT**: Copy both:
     - Access key ID (starts with `AKIA...`)
     - Secret access key (shown only once!)

5. **Update Your .env File**
   ```bash
   AWS_ACCESS_KEY_ID=AKIA... (your new key)
   AWS_SECRET_ACCESS_KEY=... (your new secret)
   AWS_DEFAULT_REGION=us-east-1
   ```

### Option 2: Verify Existing Credentials

If you believe your credentials should work:

1. **Check if credentials are expired**
   - IAM access keys don't expire unless manually rotated
   - Security tokens (STS) expire after a set duration

2. **Verify credentials using AWS CLI**
   ```bash
   aws configure
   # Enter your access key and secret key
   
   # Test the credentials
   aws sts get-caller-identity
   ```

3. **Check IAM User Permissions**
   - Ensure the IAM user has the necessary policies attached
   - Check if there are any deny policies blocking access

### Option 3: Use AWS CLI Profiles

Instead of hardcoding credentials in .env:

1. **Configure AWS CLI Profile**
   ```bash
   aws configure --profile devops-ai
   ```

2. **Update Your Code** (if needed)
   - Set environment variable: `AWS_PROFILE=devops-ai`
   - Or modify boto3 client creation to use profile

## Security Best Practices

⚠️ **NEVER commit .env files with real credentials to Git**
⚠️ **Use IAM users, NOT root account credentials**
⚠️ **Rotate access keys regularly (every 90 days)**
⚠️ **Use least-privilege principle** - only grant necessary permissions

## Verify Setup

After updating credentials, test with:

```bash
cd backend/api
python start.py
```

You should see:
- ✅ No AWS credential errors
- ✅ "Analysis bucket exists" or "Created analysis bucket"
- ✅ "CodeBuild project exists" or "Created CodeBuild project"

## Firebase Configuration (Optional)

The warning about Firebase not being configured is non-critical. Templates will work but won't persist between restarts.

To fix Firebase warnings, ensure these are set in your .env:
- `FIREBASE_PROJECT_ID`
- `FIREBASE_PRIVATE_KEY`
- `FIREBASE_CLIENT_EMAIL`

Your current Firebase config looks valid, so this warning might be a false positive.

## Need Help?

If you continue to have issues:
1. Check AWS CloudTrail for detailed error messages
2. Verify IAM user exists in AWS Console
3. Ensure no SCPs (Service Control Policies) are blocking access
4. Check if MFA is required for API access
