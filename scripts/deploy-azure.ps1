# Deploy DevOps AI Agent to Azure Container Apps
# Usage: .\scripts\deploy-azure.ps1 [-SkipInfra] [-SkipBuild]

param(
    [switch]$SkipInfra,
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path $PSScriptRoot -Parent

$Location = "eastus"
$Rg = "rg-devops-ai-agent-prod"
$Prefix = "devopsai1074"
$AcrName = "${Prefix}acr"
$RedisName = "${Prefix}redis"
$CaEnv = "${Prefix}-cae"
$LogWs = "${Prefix}-logs"
$BackendApp = "${Prefix}-backend"
$CeleryApp = "${Prefix}-celery"
$FrontendApp = "${Prefix}-frontend"
$ImageTag = "v1"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

function Parse-DotEnv($path) {
    $vars = @{}
    if (-not (Test-Path $path)) { return $vars }
    $content = Get-Content $path -Raw
    foreach ($line in ($content -split "`n")) {
        $line = $line.Trim()
        if (-not $line -or $line.StartsWith("#")) { continue }
        if ($line -match '^\s*([^#=]+?)\s*=\s*(.*)$') {
            $k = $Matches[1].Trim()
            $v = $Matches[2].Trim()
            if (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'"))) {
                $v = $v.Substring(1, $v.Length - 2)
            }
            $vars[$k] = $v
        }
    }
    return $vars
}

Write-Step "Azure login check"
az account show | Out-Null

if (-not $SkipInfra) {
    Write-Step "Resource group"
    az group create --name $Rg --location $Location --output none 2>$null
    if ($LASTEXITCODE -ne 0) { az group show --name $Rg | Out-Null }

    Write-Step "Log Analytics"
    az monitor log-analytics workspace create --resource-group $Rg --workspace-name $LogWs --location $Location --output none 2>$null

    $LogId = az monitor log-analytics workspace show --resource-group $Rg --workspace-name $LogWs --query customerId -o tsv
    $LogKey = az monitor log-analytics workspace get-shared-keys --resource-group $Rg --workspace-name $LogWs --query primarySharedKey -o tsv

    Write-Step "Container Apps environment"
    az containerapp env show --name $CaEnv --resource-group $Rg 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        az containerapp env create --name $CaEnv --resource-group $Rg --location $Location `
            --logs-workspace-id $LogId --logs-workspace-key $LogKey
    }

    Write-Step "Azure Container Registry"
    az acr show --name $AcrName --resource-group $Rg 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        az acr create --resource-group $Rg --name $AcrName --sku Basic --admin-enabled true
    }
    $AcrLogin = az acr show --name $AcrName --resource-group $Rg --query loginServer -o tsv

    Write-Step "Azure Cache for Redis (may take several minutes)"
    az redis show --resource-group $Rg --name $RedisName 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        az redis create --location $Location --resource-group $Rg --name $RedisName `
            --sku Basic --vm-size c0 --enable-non-ssl-port false --minimum-tls-version 1.2
    }
}

$AcrLogin = az acr show --name $AcrName --resource-group $Rg --query loginServer -o tsv
$RedisHost = az redis show --resource-group $Rg --name $RedisName --query hostName -o tsv
$RedisKey = az redis list-keys --resource-group $Rg --name $RedisName --query primaryKey -o tsv
$RedisUrl = "rediss://:$([uri]::EscapeDataString($RedisKey))@${RedisHost}:6380/0"

if (-not $SkipBuild) {
    Write-Step "Build backend image in ACR"
    az acr build --registry $AcrName --image "devops-ai-backend:$ImageTag" --file Dockerfile `
        --path "$RepoRoot\backend" "$RepoRoot\backend"
    if ($LASTEXITCODE -ne 0) { throw "Backend ACR build failed" }
}

$BackendEnv = Parse-DotEnv "$RepoRoot\backend\api\.env"
$BackendEnv["ENVIRONMENT"] = "production"
$BackendEnv["DEBUG"] = "false"
$BackendEnv["ENABLE_REDIS"] = "true"
$BackendEnv["ENABLE_CELERY"] = "true"
$BackendEnv["REDIS_URL"] = $RedisUrl
$BackendEnv["CELERY_BROKER_URL"] = $RedisUrl
$BackendEnv["CELERY_RESULT_BACKEND"] = $RedisUrl
$BackendEnv["CELERY_WORKER_POOL"] = "prefork"
$BackendEnv["CELERY_WORKER_CONCURRENCY"] = "4"
$BackendEnv["PORT"] = "8000"

Write-Step "Deploy backend Container App"
az containerapp show --name $BackendApp --resource-group $Rg 2>$null | Out-Null
$backendExists = ($LASTEXITCODE -eq 0)

# Plain env vars (non-secret)
$plainKeys = @(
    "APP_NAME", "APP_VERSION", "HOST", "PORT", "ENVIRONMENT", "DEBUG", "LOG_LEVEL",
    "ENABLE_REDIS", "ENABLE_CELERY", "CELERY_WORKER_POOL", "CELERY_WORKER_CONCURRENCY",
    "FIREBASE_PROJECT_ID", "FIREBASE_CLIENT_EMAIL", "FIREBASE_CLIENT_ID",
    "FIREBASE_AUTH_URI", "FIREBASE_TOKEN_URI", "FIREBASE_WEB_API_KEY", "FIREBASE_LOGIN_URL",
    "AWS_DEFAULT_REGION", "ALGORITHM", "ACCESS_TOKEN_EXPIRE_MINUTES", "JWT_ALGORITHM",
    "OPENROUTER_MODEL", "CELERY_TASK_TIME_LIMIT", "GITHUB_CLIENT_ID", "GITHUB_APP_SLUG",
    "GITHUB_APP_ID", "AWS_SECRETS_MANAGER_REGION", "TERRAFORM_STATE_BUCKET", "TERRAFORM_STATE_REGION",
    "CONTROL_PLANE_ROLE_ARN", "STS_SESSION_DURATION", "AWS_ACCOUNT_ID", "DEFAULT_COST_THRESHOLD_USD",
    "COST_ESTIMATION_ENABLED", "CLOUDWATCH_METRICS_PERIOD", "CLOUDWATCH_DASHBOARD_PREFIX",
    "RATE_LIMIT_PER_MINUTE", "RATE_LIMIT_WINDOW_SECONDS", "SESSION_TTL_SECONDS",
    "MFA_ISSUER_NAME", "MFA_TOTP_WINDOW", "AWS_ORGANIZATIONS_ENABLED", "AWS_BASE_EMAIL",
    "BILLING_EMAIL_DOMAIN", "AWS_ORGANIZATION_ID", "ENABLE_STS_ASSUME_ROLE",
    "ENABLE_MULTI_TENANCY", "ENABLE_ENHANCED_MONITORING"
)

$secretKeys = @(
    "REDIS_URL", "CELERY_BROKER_URL", "CELERY_RESULT_BACKEND",
    "SECRET_KEY", "JWT_SECRET_KEY", "OPENROUTER_API_KEY", "FIREBASE_PRIVATE_KEY",
    "FIREBASE_PRIVATE_KEY_ID", "GITHUB_CLIENT_SECRET", "GITHUB_WEBHOOK_SECRET",
    "GITHUB_APP_PRIVATE_KEY", "FIRESTORE_ENCRYPTION_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"
)

# Register secrets on the container app (create or update)
$secretArgs = @("redis-url=$RedisUrl")
foreach ($sk in $secretKeys) {
    if ($BackendEnv.ContainsKey($sk) -and $BackendEnv[$sk]) {
        $secretName = ($sk.ToLower() -replace '_', '-')
        $secretArgs += "${secretName}=$($BackendEnv[$sk])"
    }
}

if (-not $backendExists) {
    az containerapp create `
        --name $BackendApp `
        --resource-group $Rg `
        --environment $CaEnv `
        --image "${AcrLogin}/devops-ai-backend:${ImageTag}" `
        --registry-server $AcrLogin `
        --registry-username $(az acr credential show --name $AcrName --query username -o tsv) `
        --registry-password $(az acr credential show --name $AcrName --query "passwords[0].value" -o tsv) `
        --target-port 8000 `
        --ingress external `
        --min-replicas 1 `
        --max-replicas 5 `
        --cpu 1.0 `
        --memory 2.0Gi `
        --secrets $secretArgs `
        --env-vars `
            ENVIRONMENT=production `
            ENABLE_REDIS=true `
            ENABLE_CELERY=true `
            PORT=8000 `
            REDIS_URL=secretref:redis-url `
            CELERY_BROKER_URL=secretref:redis-url `
            CELERY_RESULT_BACKEND=secretref:redis-url
} else {
    az containerapp update --name $BackendApp --resource-group $Rg `
        --image "${AcrLogin}/devops-ai-backend:${ImageTag}"
}

$BackendFqdn = az containerapp show --name $BackendApp --resource-group $Rg `
    --query "properties.configuration.ingress.fqdn" -o tsv
Write-Host "Backend FQDN: https://$BackendFqdn"

$BackendEnv["WEBHOOK_BASE_URL"] = "https://$BackendFqdn"
$BackendEnv["GITHUB_REDIRECT_URI"] = "https://$BackendFqdn/api/auth/github/callback"
$BackendEnv["GITHUB_AUTH_REDIRECT_URI"] = "https://$BackendFqdn/api/auth/github/callback"

Write-Step "Deploy Celery worker"
az containerapp show --name $CeleryApp --resource-group $Rg 2>$null | Out-Null
$celeryExists = ($LASTEXITCODE -eq 0)

if (-not $celeryExists) {
    az containerapp create `
        --name $CeleryApp `
        --resource-group $Rg `
        --environment $CaEnv `
        --image "${AcrLogin}/devops-ai-backend:${ImageTag}" `
        --registry-server $AcrLogin `
        --registry-username $(az acr credential show --name $AcrName --query username -o tsv) `
        --registry-password $(az acr credential show --name $AcrName --query "passwords[0].value" -o tsv) `
        --ingress internal `
        --min-replicas 1 `
        --max-replicas 5 `
        --cpu 2.0 `
        --memory 4.0Gi `
        --command "celery" `
        --args "-A" "celery_app:celery_app" "worker" "--pool" "prefork" "--concurrency" "4" "--loglevel" "info" "--queues" "celery" `
        --secrets $secretArgs `
        --env-vars `
            ENVIRONMENT=production `
            ENABLE_REDIS=true `
            ENABLE_CELERY=true `
            CELERY_WORKER_POOL=prefork `
            CELERY_WORKER_CONCURRENCY=4 `
            REDIS_URL=secretref:redis-url `
            CELERY_BROKER_URL=secretref:redis-url `
            CELERY_RESULT_BACKEND=secretref:redis-url
} else {
    az containerapp update --name $CeleryApp --resource-group $Rg `
        --image "${AcrLogin}/devops-ai-backend:${ImageTag}"
}

Write-Step "Build frontend image"
$feEnv = Parse-DotEnv "$RepoRoot\frontend\.env"
$apiUrl = "https://${BackendFqdn}/api"
$wsUrl = "wss://${BackendFqdn}"

az acr build --registry $AcrName --image "devops-ai-frontend:$ImageTag" --file Dockerfile `
    --build-arg "NEXT_PUBLIC_API_URL=$apiUrl" `
    --build-arg "NEXT_PUBLIC_WS_URL=$wsUrl" `
    --build-arg "NEXT_PUBLIC_FIREBASE_API_KEY=$($feEnv['NEXT_PUBLIC_FIREBASE_API_KEY'])" `
    --build-arg "NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN=$($feEnv['NEXT_PUBLIC_FIREBASE_AUTH_DOMAIN'])" `
    --build-arg "NEXT_PUBLIC_FIREBASE_PROJECT_ID=$($feEnv['NEXT_PUBLIC_FIREBASE_PROJECT_ID'])" `
    --build-arg "NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET=$($feEnv['NEXT_PUBLIC_FIREBASE_STORAGE_BUCKET'])" `
    --build-arg "NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID=$($feEnv['NEXT_PUBLIC_FIREBASE_MESSAGING_SENDER_ID'])" `
    --build-arg "NEXT_PUBLIC_FIREBASE_APP_ID=$($feEnv['NEXT_PUBLIC_FIREBASE_APP_ID'])" `
    --path "$RepoRoot\frontend" "$RepoRoot\frontend"

Write-Step "Deploy frontend Container App"
az containerapp show --name $FrontendApp --resource-group $Rg 2>$null | Out-Null
$feExists = ($LASTEXITCODE -eq 0)

if (-not $feExists) {
    az containerapp create `
        --name $FrontendApp `
        --resource-group $Rg `
        --environment $CaEnv `
        --image "${AcrLogin}/devops-ai-frontend:${ImageTag}" `
        --registry-server $AcrLogin `
        --registry-username $(az acr credential show --name $AcrName --query username -o tsv) `
        --registry-password $(az acr credential show --name $AcrName --query "passwords[0].value" -o tsv) `
        --target-port 3000 `
        --ingress external `
        --min-replicas 1 `
        --max-replicas 3 `
        --cpu 0.5 `
        --memory 1.0Gi `
        --env-vars "NODE_ENV=production" "PORT=3000" "API_URL=$apiUrl"
} else {
    az containerapp update --name $FrontendApp --resource-group $Rg `
        --image "${AcrLogin}/devops-ai-frontend:${ImageTag}"
}

$FrontendFqdn = az containerapp show --name $FrontendApp --resource-group $Rg `
    --query "properties.configuration.ingress.fqdn" -o tsv

$allowed = "https://${FrontendFqdn}"
az containerapp update --name $BackendApp --resource-group $Rg `
    --set-env-vars "ALLOWED_ORIGINS=$allowed" "WEBHOOK_BASE_URL=https://${BackendFqdn}"

Write-Host "`n========================================" -ForegroundColor Green
Write-Host "Deployment complete"
Write-Host "Frontend: https://$FrontendFqdn"
Write-Host "Backend:  https://$BackendFqdn"
Write-Host "Health:   https://$BackendFqdn/health"
Write-Host "========================================`n"
