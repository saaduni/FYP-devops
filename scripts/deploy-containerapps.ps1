# Deploy Container Apps (images must already be in ACR)
$ErrorActionPreference = "Stop"
function Invoke-Az {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $out = & az @args 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = $prev
    if ($code -ne 0) { throw "az $($args -join ' ') failed: $out" }
    $lines = @($out | Where-Object { $_ -match '\S' -and ($_ -is [string]) -and ($_ -notmatch '^WARNING:') })
    if ($lines.Count -eq 1) { return $lines[0] }
    return ($lines -join "`n")
}
$RepoRoot = Split-Path $PSScriptRoot -Parent
$Rg = "rg-devops-ai-agent-prod"
$CaEnv = "devopsai1074-cae"
$AcrName = "devopsai1074acr"
$AcrLogin = "devopsai1074acr.azurecr.io"
$BackendApp = "devopsai1074-backend"
$CeleryApp = "devopsai1074-celery"
$FrontendApp = "devopsai1074-frontend"
$ImageTag = "v2"
$CeleryImage = "devops-ai-celery:v1"

function Parse-DotEnv($path) {
    $vars = @{}
    if (-not (Test-Path $path)) { return $vars }
    foreach ($line in (Get-Content $path -Raw) -split "`n") {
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

function Secret-Name($key) { return ($key.ToLower() -replace '_', '-') }

$RedisHost = az redis show -g $Rg -n devopsai1074redis --query hostName -o tsv
$RedisKey = az redis list-keys -g $Rg -n devopsai1074redis --query primaryKey -o tsv
$RedisUrl = "rediss://:$([uri]::EscapeDataString($RedisKey))@${RedisHost}:6380/0"

$AcrUser = az acr credential show --name $AcrName --query username -o tsv
$AcrPass = az acr credential show --name $AcrName --query "passwords[0].value" -o tsv

$be = Parse-DotEnv "$RepoRoot\backend\api\.env"
$be["ENVIRONMENT"] = "production"
$be["DEBUG"] = "false"
$be["ENABLE_REDIS"] = "true"
$be["ENABLE_CELERY"] = "true"
$be["REDIS_URL"] = $RedisUrl
$be["CELERY_BROKER_URL"] = $RedisUrl
$be["CELERY_RESULT_BACKEND"] = $RedisUrl
$be["CELERY_WORKER_POOL"] = "prefork"
$be["CELERY_WORKER_CONCURRENCY"] = "4"
$be["PORT"] = "8000"

$secretKeyList = @(
    "REDIS_URL", "CELERY_BROKER_URL", "CELERY_RESULT_BACKEND",
    "SECRET_KEY", "JWT_SECRET_KEY", "OPENROUTER_API_KEY",
    "FIREBASE_PRIVATE_KEY", "FIREBASE_PRIVATE_KEY_ID",
    "GITHUB_CLIENT_SECRET", "GITHUB_WEBHOOK_SECRET", "GITHUB_APP_PRIVATE_KEY",
    "FIRESTORE_ENCRYPTION_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"
)

function Test-ContainerApp($name) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & az containerapp show -n $name -g $Rg 2>$null | Out-Null
    $ok = ($LASTEXITCODE -eq 0)
    $ErrorActionPreference = $prev
    return $ok
}

function Ensure-BackendApp {
    if (Test-ContainerApp $BackendApp) {
        Write-Host "Updating existing backend app..."
        Invoke-Az containerapp update -n $BackendApp -g $Rg --image "${AcrLogin}/devops-ai-backend:${ImageTag}" | Out-Null
        return
    }
    Write-Host "Creating backend Container App..."
    Invoke-Az containerapp create `
        -n $BackendApp -g $Rg --environment $CaEnv `
        --image "${AcrLogin}/devops-ai-backend:${ImageTag}" `
        --registry-server $AcrLogin --registry-username $AcrUser --registry-password $AcrPass `
        --target-port 8000 --ingress external `
        --min-replicas 1 --max-replicas 5 --cpu 1.0 --memory 2.0Gi `
        --env-vars ENVIRONMENT=production ENABLE_REDIS=true ENABLE_CELERY=true PORT=8000 DEBUG=false | Out-Null
}

function Set-AppSecrets($appName) {
    $map = [ordered]@{ "redis-url" = $RedisUrl }
    foreach ($sk in $secretKeyList) {
        if ($sk -in @("REDIS_URL", "CELERY_BROKER_URL", "CELERY_RESULT_BACKEND")) { continue }
        if ($be.ContainsKey($sk) -and $be[$sk]) {
            $name = Secret-Name $sk
            if (-not $map.Contains($name)) { $map[$name] = $be[$sk] }
        }
    }
    $pairs = foreach ($entry in $map.GetEnumerator()) { "$($entry.Key)=$($entry.Value)" }
    for ($i = 0; $i -lt $pairs.Count; $i += 3) {
        $end = [Math]::Min($i + 2, $pairs.Count - 1)
        $chunk = @($pairs[$i..$end])
        Invoke-Az containerapp secret set -n $appName -g $Rg --secrets $chunk | Out-Null
    }
}

function Set-BackendEnvRefs($appName) {
    $envUpdates = @(
        "REDIS_URL=secretref:redis-url",
        "CELERY_BROKER_URL=secretref:redis-url",
        "CELERY_RESULT_BACKEND=secretref:redis-url",
        "SECRET_KEY=secretref:secret-key",
        "JWT_SECRET_KEY=secretref:jwt-secret-key",
        "OPENROUTER_API_KEY=secretref:openrouter-api-key",
        "FIREBASE_PRIVATE_KEY=secretref:firebase-private-key",
        "FIREBASE_PRIVATE_KEY_ID=secretref:firebase-private-key-id",
        "GITHUB_CLIENT_SECRET=secretref:github-client-secret",
        "GITHUB_WEBHOOK_SECRET=secretref:github-webhook-secret",
        "GITHUB_APP_PRIVATE_KEY=secretref:github-app-private-key",
        "FIRESTORE_ENCRYPTION_KEY=secretref:firestore-encryption-key"
    )
    $plain = @(
        "ENVIRONMENT=production", "DEBUG=false", "ENABLE_REDIS=true", "ENABLE_CELERY=true",
        "PORT=8000", "LOG_LEVEL=INFO", "CELERY_WORKER_POOL=prefork", "CELERY_WORKER_CONCURRENCY=4",
        "FIREBASE_PROJECT_ID=$($be['FIREBASE_PROJECT_ID'])",
        "FIREBASE_CLIENT_EMAIL=$($be['FIREBASE_CLIENT_EMAIL'])",
        "FIREBASE_CLIENT_ID=$($be['FIREBASE_CLIENT_ID'])",
        "FIREBASE_AUTH_URI=$($be['FIREBASE_AUTH_URI'])",
        "FIREBASE_TOKEN_URI=$($be['FIREBASE_TOKEN_URI'])",
        "FIREBASE_WEB_API_KEY=$($be['FIREBASE_WEB_API_KEY'])",
        "OPENROUTER_MODEL=$($be['OPENROUTER_MODEL'])",
        "GITHUB_CLIENT_ID=$($be['GITHUB_CLIENT_ID'])",
        "GITHUB_APP_SLUG=$($be['GITHUB_APP_SLUG'])",
        "GITHUB_APP_ID=$($be['GITHUB_APP_ID'])",
        "AWS_DEFAULT_REGION=$($be['AWS_DEFAULT_REGION'])",
        "ENABLE_STS_ASSUME_ROLE=$($be['ENABLE_STS_ASSUME_ROLE'])",
        "CONTROL_PLANE_ROLE_ARN=$($be['CONTROL_PLANE_ROLE_ARN'])",
        "AWS_ACCOUNT_ID=$($be['AWS_ACCOUNT_ID'])"
    )
    $all = $plain + $envUpdates
    Invoke-Az containerapp update -n $appName -g $Rg --set-env-vars $all | Out-Null
}

Ensure-BackendApp
Set-AppSecrets $BackendApp
Set-BackendEnvRefs $BackendApp

$BackendFqdn = (Invoke-Az containerapp show -n $BackendApp -g $Rg --query "properties.configuration.ingress.fqdn" -o tsv).ToString().Trim()
Write-Host "Backend: https://$BackendFqdn"

$be["WEBHOOK_BASE_URL"] = "https://$BackendFqdn"
$be["GITHUB_REDIRECT_URI"] = "https://${BackendFqdn}/api/auth/github/callback"
$be["GITHUB_AUTH_REDIRECT_URI"] = "https://${BackendFqdn}/api/auth/github/callback"
Invoke-Az containerapp update -n $BackendApp -g $Rg --set-env-vars `
    "WEBHOOK_BASE_URL=https://$BackendFqdn" `
    "GITHUB_REDIRECT_URI=https://${BackendFqdn}/api/auth/github/callback" `
    "GITHUB_AUTH_REDIRECT_URI=https://${BackendFqdn}/api/auth/github/callback" | Out-Null

# Celery
if (-not (Test-ContainerApp $CeleryApp)) {
    Write-Host "Creating Celery worker..."
    Invoke-Az containerapp create `
        -n $CeleryApp -g $Rg --environment $CaEnv `
        --image "${AcrLogin}/${CeleryImage}" `
        --registry-server $AcrLogin --registry-username $AcrUser --registry-password $AcrPass `
        --ingress internal --min-replicas 1 --max-replicas 5 --cpu 2.0 --memory 4.0Gi `
        --env-vars ENVIRONMENT=production ENABLE_REDIS=true ENABLE_CELERY=true CELERY_WORKER_POOL=prefork CELERY_WORKER_CONCURRENCY=4 | Out-Null
} else {
    Invoke-Az containerapp update -n $CeleryApp -g $Rg --image "${AcrLogin}/${CeleryImage}" | Out-Null
}
Set-AppSecrets $CeleryApp
Set-BackendEnvRefs $CeleryApp

Write-Host "Celery worker deployed."

# Export for frontend build
@{
    BackendFqdn = $BackendFqdn
    ApiUrl = "https://${BackendFqdn}/api"
    WsUrl = "wss://${BackendFqdn}"
} | ConvertTo-Json | Set-Content "$RepoRoot\scripts\.azure-deploy-urls.json"

Write-Host "URLs saved to scripts/.azure-deploy-urls.json"
