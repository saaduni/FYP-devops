$ErrorActionPreference = 'SilentlyContinue'

function Invoke-AwsJson {
    param(
        [Parameter(Mandatory = $true)][string[]]$Args
    )

    $raw = & aws @Args 2>$null
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($raw)) {
        return $null
    }

    try {
        return $raw | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Write-Section {
    param(
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][object[]]$Items,
        [int]$Limit = 50
    )

    Write-Host "`n=== $Title ==="
    if (-not $Items -or $Items.Count -eq 0) {
        Write-Host "  (none)"
        return
    }

    Write-Host ("  Count: {0}" -f $Items.Count)
    $Items | Select-Object -First $Limit | ForEach-Object {
        Write-Host "  $_"
    }
    if ($Items.Count -gt $Limit) {
        Write-Host ("  ... {0} more" -f ($Items.Count - $Limit))
    }
}

Write-Host "=== Identity ==="
Invoke-AwsJson @('sts', 'get-caller-identity', '--output', 'json') | ConvertTo-Json -Compress | Write-Host

Write-Section 'Organizations Roots' (
    (Invoke-AwsJson @('organizations', 'list-roots', '--query', 'Roots[].Id', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'Organizations Accounts' (
    @(Invoke-AwsJson @('organizations', 'list-accounts')).Accounts | ForEach-Object { "$($_.Name) [$($_.Id)] $($_.Status)" }
)
Write-Section 'Organizations SCPs' (
    (Invoke-AwsJson @('organizations', 'list-policies', '--filter', 'SERVICE_CONTROL_POLICY', '--query', 'Policies[].Name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)

Write-Section 'IAM Roles' (
    (Invoke-AwsJson @('iam', 'list-roles', '--query', 'Roles[].RoleName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'IAM Users' (
    (Invoke-AwsJson @('iam', 'list-users', '--query', 'Users[].UserName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'IAM Groups' (
    (Invoke-AwsJson @('iam', 'list-groups', '--query', 'Groups[].GroupName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'IAM Local Policies' (
    (Invoke-AwsJson @('iam', 'list-policies', '--scope', 'Local', '--query', 'Policies[].PolicyName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'IAM Instance Profiles' (
    (Invoke-AwsJson @('iam', 'list-instance-profiles', '--query', 'InstanceProfiles[].InstanceProfileName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)

Write-Section 'S3 Buckets' (
    (Invoke-AwsJson @('s3api', 'list-buckets', '--query', 'Buckets[].Name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'CloudFront Distributions' (
    (Invoke-AwsJson @('cloudfront', 'list-distributions', '--query', 'DistributionList.Items[].Id', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'CloudTrail Trails' (
    (Invoke-AwsJson @('cloudtrail', 'describe-trails', '--query', 'trailList[].Name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'AWS Config Recorders' (
    (Invoke-AwsJson @('configservice', 'describe-configuration-recorders', '--query', 'ConfigurationRecorders[].name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'AWS Config Delivery Channels' (
    (Invoke-AwsJson @('configservice', 'describe-delivery-channels', '--query', 'DeliveryChannels[].name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'CloudWatch Dashboards' (
    (Invoke-AwsJson @('cloudwatch', 'list-dashboards', '--query', 'DashboardEntries[].DashboardName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'CloudWatch Alarms' (
    (Invoke-AwsJson @('cloudwatch', 'describe-alarms', '--query', 'MetricAlarms[].AlarmName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)
Write-Section 'Route53 Hosted Zones' (
    (Invoke-AwsJson @('route53', 'list-hosted-zones', '--query', 'HostedZones[].Name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
)

$regions = (Invoke-AwsJson @('ec2', 'describe-regions', '--all-regions', '--query', 'Regions[].RegionName', '--output', 'text')) -split '\s+'

foreach ($region in $regions) {
    if ([string]::IsNullOrWhiteSpace($region)) { continue }
    $env:AWS_DEFAULT_REGION = $region

    $regionalItems = @()

    $ecs = (Invoke-AwsJson @('ecs', 'list-clusters', '--query', 'clusterArns[]', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($ecs.Count -gt 0) { $regionalItems += "ECS clusters: $($ecs.Count)" }

    $ecr = (Invoke-AwsJson @('ecr', 'describe-repositories', '--query', 'repositories[].repositoryName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($ecr.Count -gt 0) { $regionalItems += "ECR repos: $($ecr.Count)" }

    $lbs = (Invoke-AwsJson @('elbv2', 'describe-load-balancers', '--query', 'LoadBalancers[].LoadBalancerName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($lbs.Count -gt 0) { $regionalItems += "ALBs: $($lbs.Count)" }

    $tgs = (Invoke-AwsJson @('elbv2', 'describe-target-groups', '--query', 'TargetGroups[].TargetGroupName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($tgs.Count -gt 0) { $regionalItems += "Target groups: $($tgs.Count)" }

    $lambda = (Invoke-AwsJson @('lambda', 'list-functions', '--query', 'Functions[].FunctionName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($lambda.Count -gt 0) { $regionalItems += "Lambda: $($lambda.Count)" }

    $stacks = (Invoke-AwsJson @('cloudformation', 'list-stacks', '--stack-status-filter', 'CREATE_COMPLETE', 'UPDATE_COMPLETE', 'ROLLBACK_COMPLETE', 'UPDATE_ROLLBACK_COMPLETE', 'DELETE_FAILED', 'CREATE_FAILED', 'UPDATE_FAILED', 'UPDATE_ROLLBACK_FAILED', '--query', 'StackSummaries[].StackName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($stacks.Count -gt 0) { $regionalItems += "CloudFormation stacks: $($stacks.Count)" }

    $rds = (Invoke-AwsJson @('rds', 'describe-db-instances', '--query', 'DBInstances[].DBInstanceIdentifier', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($rds.Count -gt 0) { $regionalItems += "RDS instances: $($rds.Count)" }

    $rdsClusters = (Invoke-AwsJson @('rds', 'describe-db-clusters', '--query', 'DBClusters[].DBClusterIdentifier', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($rdsClusters.Count -gt 0) { $regionalItems += "RDS clusters: $($rdsClusters.Count)" }

    $ddb = (Invoke-AwsJson @('dynamodb', 'list-tables', '--query', 'TableNames[]', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($ddb.Count -gt 0) { $regionalItems += "DynamoDB tables: $($ddb.Count)" }

    $sns = (Invoke-AwsJson @('sns', 'list-topics', '--query', 'Topics[].TopicArn', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($sns.Count -gt 0) { $regionalItems += "SNS topics: $($sns.Count)" }

    $sqs = (Invoke-AwsJson @('sqs', 'list-queues', '--query', 'QueueUrls[]', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($sqs.Count -gt 0) { $regionalItems += "SQS queues: $($sqs.Count)" }

    $apigw = (Invoke-AwsJson @('apigateway', 'get-rest-apis', '--query', 'items[].name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($apigw.Count -gt 0) { $regionalItems += "API Gateway REST: $($apigw.Count)" }

    $apigw2 = (Invoke-AwsJson @('apigatewayv2', 'get-apis', '--query', 'Items[].Name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($apigw2.Count -gt 0) { $regionalItems += "API Gateway v2: $($apigw2.Count)" }

    $cb = (Invoke-AwsJson @('codebuild', 'list-projects', '--query', 'projects[]', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($cb.Count -gt 0) { $regionalItems += "CodeBuild: $($cb.Count)" }

    $logs = (Invoke-AwsJson @('logs', 'describe-log-groups', '--query', 'logGroups[].logGroupName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($logs.Count -gt 0) { $regionalItems += "Log groups: $($logs.Count)" }

    $vpcs = (Invoke-AwsJson @('ec2', 'describe-vpcs', '--query', 'Vpcs[].VpcId', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($vpcs.Count -gt 0) { $regionalItems += "VPCs: $($vpcs.Count)" }

    $instances = (Invoke-AwsJson @('ec2', 'describe-instances', '--query', 'Reservations[].Instances[].InstanceId', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($instances.Count -gt 0) { $regionalItems += "EC2 instances: $($instances.Count)" }

    $sg = (Invoke-AwsJson @('ec2', 'describe-security-groups', '--query', 'SecurityGroups[].GroupName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($sg.Count -gt 0) { $regionalItems += "Security groups: $($sg.Count)" }

    $nat = (Invoke-AwsJson @('ec2', 'describe-nat-gateways', '--query', 'NatGateways[].NatGatewayId', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($nat.Count -gt 0) { $regionalItems += "NAT gateways: $($nat.Count)" }

    $asg = (Invoke-AwsJson @('autoscaling', 'describe-auto-scaling-groups', '--query', 'AutoScalingGroups[].AutoScalingGroupName', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($asg.Count -gt 0) { $regionalItems += "ASGs: $($asg.Count)" }

    $secrets = (Invoke-AwsJson @('secretsmanager', 'list-secrets', '--query', 'SecretList[].Name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($secrets.Count -gt 0) { $regionalItems += "Secrets: $($secrets.Count)" }

    $ssm = (Invoke-AwsJson @('ssm', 'describe-parameters', '--query', 'Parameters[].Name', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($ssm.Count -gt 0) { $regionalItems += "SSM parameters: $($ssm.Count)" }

    $efs = (Invoke-AwsJson @('efs', 'describe-file-systems', '--query', 'FileSystems[].FileSystemId', '--output', 'text')) -split '\s+' | Where-Object { $_ }
    if ($efs.Count -gt 0) { $regionalItems += "EFS file systems: $($efs.Count)" }

    if ($regionalItems.Count -gt 0) {
        Write-Host "`n=== Region: $region ==="
        $regionalItems | ForEach-Object { Write-Host "  $_" }
    }
}
