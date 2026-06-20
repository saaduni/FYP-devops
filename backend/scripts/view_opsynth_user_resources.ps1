# PowerShell script to view OpSynth user AWS resources
# This script configures AWS CLI with IAM user credentials and accesses the sub-account

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "OpSynth User AWS Resources Viewer" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan
Write-Host ""

# IAM user credentials set via environment variables (AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, AWS_DEFAULT_REGION)
$env:AWS_DEFAULT_REGION = "us-east-1"

Write-Host "Step 1: Verifying IAM user credentials..." -ForegroundColor Yellow
$caller = aws sts get-caller-identity | ConvertFrom-Json

if ($caller.Arn -like "*:user/opsynth-backend") {
    Write-Host "✓ Using IAM user: opsynth-backend" -ForegroundColor Green
} else {
    Write-Host "✗ ERROR: Not using IAM user credentials!" -ForegroundColor Red
    Write-Host "Current identity: $($caller.Arn)" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Step 2: Assuming role in OpSynth user account..." -ForegroundColor Yellow

$accountId = "879655065762"
$roleArn = "arn:aws:iam::${accountId}:role/OrganizationAccountAccessRole"

$assumeRole = aws sts assume-role `
    --role-arn $roleArn `
    --role-session-name "opsynth-admin-session" | ConvertFrom-Json

if ($LASTEXITCODE -eq 0) {
    Write-Host "✓ Successfully assumed role" -ForegroundColor Green
    
    # Set temporary credentials
    $env:AWS_ACCESS_KEY_ID = $assumeRole.Credentials.AccessKeyId
    $env:AWS_SECRET_ACCESS_KEY = $assumeRole.Credentials.SecretAccessKey
    $env:AWS_SESSION_TOKEN = $assumeRole.Credentials.SessionToken
    
    Write-Host ""
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "OPSYNTH USER ACCOUNT DETAILS" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "Account ID: $accountId"
    Write-Host "Email: icecubesaad+user-xyTPViplH3Sp@gmail.com"
    Write-Host "Name: opsynth-user-xyTPViplH3Sp"
    Write-Host ""
    
    # List S3 buckets
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "S3 BUCKETS" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    $buckets = aws s3 ls
    if ($buckets) {
        Write-Host $buckets
    } else {
        Write-Host "No S3 buckets found" -ForegroundColor Gray
    }
    Write-Host ""
    
    # List EC2 instances
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "EC2 INSTANCES" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    $instances = aws ec2 describe-instances --query 'Reservations[*].Instances[*].[InstanceId,InstanceType,State.Name,Tags[?Key==`Name`].Value|[0]]' --output table
    if ($instances) {
        Write-Host $instances
    } else {
        Write-Host "No EC2 instances found" -ForegroundColor Gray
    }
    Write-Host ""
    
    # List RDS databases
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "RDS DATABASES" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    $databases = aws rds describe-db-instances --query 'DBInstances[*].[DBInstanceIdentifier,DBInstanceClass,Engine,DBInstanceStatus]' --output table 2>$null
    if ($databases) {
        Write-Host $databases
    } else {
        Write-Host "No RDS databases found" -ForegroundColor Gray
    }
    Write-Host ""
    
    # List CloudFront distributions
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "CLOUDFRONT DISTRIBUTIONS" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    $distributions = aws cloudfront list-distributions --query 'DistributionList.Items[*].[Id,DomainName,Status]' --output table 2>$null
    if ($distributions) {
        Write-Host $distributions
    } else {
        Write-Host "No CloudFront distributions found" -ForegroundColor Gray
    }
    Write-Host ""
    
    # List Lambda functions
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "LAMBDA FUNCTIONS" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    $functions = aws lambda list-functions --query 'Functions[*].[FunctionName,Runtime,LastModified]' --output table 2>$null
    if ($functions) {
        Write-Host $functions
    } else {
        Write-Host "No Lambda functions found" -ForegroundColor Gray
    }
    Write-Host ""
    
    # List CloudWatch alarms
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "CLOUDWATCH ALARMS" -ForegroundColor Cyan
    Write-Host "==================================================" -ForegroundColor Cyan
    $alarms = aws cloudwatch describe-alarms --query 'MetricAlarms[*].[AlarmName,StateValue,MetricName]' --output table 2>$null
    if ($alarms) {
        Write-Host $alarms
    } else {
        Write-Host "No CloudWatch alarms found" -ForegroundColor Gray
    }
    Write-Host ""
    
    Write-Host "==================================================" -ForegroundColor Cyan
    Write-Host "✓ Resource scan complete!" -ForegroundColor Green
    Write-Host "==================================================" -ForegroundColor Cyan
    
} else {
    Write-Host "✗ Failed to assume role" -ForegroundColor Red
    Write-Host "Make sure the IAM user has permissions to assume the role" -ForegroundColor Red
}
