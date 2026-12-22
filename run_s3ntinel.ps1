# S3ntinel PowerShell Launcher (Windows 10/11 Native)
$ErrorActionPreference = "Stop"
$Host.UI.RawUI.WindowTitle = "S3ntinel Terminal Launcher"

Set-Location -Path $PSScriptRoot

Write-Host "================================================================" -ForegroundColor Cyan
Write-Host "          S3NTINEL: WORLD-CLASS AGENTIC TRADING TERMINAL        " -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Detect Python
$pythonCmd = $null
if (Get-Command python -ErrorAction SilentlyContinue) {
    $pythonCmd = "python"
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $pythonCmd = "py -3"
} else {
    Write-Host "[ERROR] Python is not installed or not in PATH." -ForegroundColor Red
    Write-Host "Please install Python from https://www.python.org/downloads/" -ForegroundColor Yellow
    Read-Host "Press Enter to exit"
    Exit 1
}

Write-Host "[OK] Detected Python: $(& $pythonCmd --version)" -ForegroundColor Green

# 2. Setup Python Engine
Write-Host "`n[1/3] Setting up Python Engine..." -ForegroundColor Cyan
Set-Location -Path "$PSScriptRoot\engine"

if (-not (Test-Path "venv")) {
    Write-Host "Creating virtual environment..." -ForegroundColor Yellow
    Invoke-Expression "$pythonCmd -m venv venv"
}

$venvPython = "$PSScriptRoot\engine\venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    $venvPython = "python"
}

& $venvPython -m pip install --upgrade pip --quiet
& $venvPython -m pip install -r requirements.txt --quiet

if (-not (Test-Path ".env") -and (Test-Path ".env.example")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created engine\.env from template." -ForegroundColor Green
}

# 3. Launch Engine REST API and Daemon
Write-Host "`n[2/3] Starting Background Engine Services..." -ForegroundColor Cyan
Start-Process -FilePath $venvPython -ArgumentList "s3ntinel\api.py" -WindowStyle Hidden
Start-Process -FilePath $venvPython -ArgumentList "s3ntinel\daemon.py --interval 3600" -WindowStyle Hidden
Write-Host " - REST API: http://localhost:8000/api/status" -ForegroundColor Green
Write-Host " - Daemon:   Active 1-hour continuous market monitoring" -ForegroundColor Green

# 4. Setup Dashboard
Set-Location -Path "$PSScriptRoot\dashboard"
Write-Host "`n[3/3] Checking Web Dashboard..." -ForegroundColor Cyan

if (Get-Command npm -ErrorAction SilentlyContinue) {
    if (-not (Test-Path "node_modules")) {
        Write-Host "Installing dashboard packages..." -ForegroundColor Yellow
        npm install --quiet
    }
    Write-Host "Starting Web Dashboard on port 3000..." -ForegroundColor Green
    Start-Process -FilePath "npm" -ArgumentList "run dev" -WindowStyle Hidden
    Start-Sleep -Seconds 2
    Start-Process "http://localhost:3000"
} else {
    Write-Host "[NOTICE] Node.js is not installed. Python Engine is running." -ForegroundColor Yellow
    Write-Host "You can view the dashboard on Vercel from your phone or browser." -ForegroundColor Gray
}

Write-Host "`n================================================================" -ForegroundColor Cyan
Write-Host "              S3NTINEL IS ACTIVE AND PROTECTED!                 " -ForegroundColor Cyan
Write-Host "================================================================" -ForegroundColor Cyan
Write-Host " - API Status:     http://localhost:8000/api/status"
Write-Host " - Decision Log:   engine\outputs\journal.jsonl"
Write-Host " - Shutdown:       Double-click stop_s3ntinel.bat"
Write-Host ""
Read-Host "Press Enter to finish launcher (services remain active in background)"
