# Start Backend Server
# This script starts the FastAPI backend server

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "STARTING BACKEND SERVER" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan

# Navigate to backend/api directory
Set-Location -Path "$PSScriptRoot/api"

# Activate virtual environment
Write-Host "`nActivating virtual environment..." -ForegroundColor Yellow
& "$PSScriptRoot/.venv/Scripts/Activate.ps1"

# Start uvicorn server
Write-Host "`nStarting FastAPI server on http://localhost:8000..." -ForegroundColor Yellow
Write-Host "Press Ctrl+C to stop the server`n" -ForegroundColor Gray

uvicorn main:app --reload --host 0.0.0.0 --port 8000
