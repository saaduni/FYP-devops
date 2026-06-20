# start-celery.ps1
# Run the Celery worker for the DevOps AI Agent backend.

param(
    [string]$Pool        = "solo",
    [int]   $Concurrency = 1,
    [string]$LogLevel    = "info",
    [string]$Queues      = "celery"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = $ScriptDir
$RepoRoot   = Split-Path $BackendDir -Parent
$ApiDir     = Join-Path $BackendDir "api"
$EnvFile    = Join-Path $ApiDir ".env"

# Activate venv if found
$VenvPaths = @(
    (Join-Path $BackendDir "venv\.venv\Scripts\Activate.ps1"),
    (Join-Path $BackendDir ".venv\Scripts\Activate.ps1"),
    (Join-Path $BackendDir "venv\Scripts\Activate.ps1"),
    (Join-Path (Split-Path $BackendDir -Parent) ".venv\Scripts\Activate.ps1"),
    (Join-Path (Split-Path $BackendDir -Parent) "venv\Scripts\Activate.ps1")
)

$Activated = $false
foreach ($venv in $VenvPaths) {
    if (Test-Path $venv) {
        Write-Host "Activating venv: $venv" -ForegroundColor Cyan
        & $venv
        $Activated = $true
        break
    }
}

if (-not $Activated) {
    Write-Host "No venv found, using system Python." -ForegroundColor Yellow
}

if (-not (Get-Command celery -ErrorAction SilentlyContinue)) {
    Write-Error "celery not found. Run: pip install celery"
    exit 1
}

# Warn if common build tools are missing -- the build probe needs these
$BuildTools = @("npm", "yarn", "pnpm", "go", "cargo", "python", "java")
$MissingTools = @()
foreach ($tool in $BuildTools) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        $MissingTools += $tool
    }
}
if ($MissingTools.Count -gt 0) {
    Write-Warning "Build probe may fail -- missing tools in PATH: $($MissingTools -join ', ')"
    Write-Warning "Install them or the AI will generate Dockerfiles without observed build output."
}

# Load .env into process environment
if (Test-Path $EnvFile) {
    Write-Host "Loading env: $EnvFile" -ForegroundColor Cyan
    foreach ($line in Get-Content $EnvFile) {
        if ($line -match '^\s*([^#][^=]+?)\s*=\s*(.*)\s*$') {
            $k = $Matches[1].Trim()
            $v = $Matches[2].Trim().Trim('"').Trim("'")
            [System.Environment]::SetEnvironmentVariable($k, $v, "Process")
        }
    }
} else {
    Write-Warning ".env not found at $EnvFile"
}

# Set Celery env vars
$env:ENABLE_CELERY             = "true"
$env:CELERY_WORKER_POOL        = $Pool
$env:CELERY_WORKER_CONCURRENCY = "$Concurrency"

# Mirror the sys.path order from celery_app.py
$existing = $env:PYTHONPATH
if ($existing) {
    $env:PYTHONPATH = "$ApiDir;$BackendDir;$RepoRoot;$existing"
} else {
    $env:PYTHONPATH = "$ApiDir;$BackendDir;$RepoRoot"
}

Write-Host ""
Write-Host "Starting Celery worker..." -ForegroundColor Green
Write-Host "  Pool=$Pool  Concurrency=$Concurrency  LogLevel=$LogLevel  Queues=$Queues"
Write-Host ""

Set-Location $BackendDir

$celeryArgs = @(
    "--app", "celery_app:celery_app",
    "worker",
    "--pool",        $Pool,
    "--concurrency", "$Concurrency",
    "--loglevel",    $LogLevel,
    "--queues",      $Queues
)

& celery @celeryArgs