@echo off
setlocal enabledelayedexpansion
TITLE S3ntinel Terminal Launcher
COLOR 0B

:: Ensure current working directory is always the script's exact folder
cd /d "%~dp0"

echo ================================================================
echo           S3NTINEL: WORLD-CLASS AGENTIC TRADING TERMINAL
echo ================================================================
echo.

:: 1. Detect Python command (checks 'python', then 'py')
set PYTHON_CMD=
python --version >nul 2>&1
if %errorlevel% equ 0 (
    set PYTHON_CMD=python
) else (
    py -3 --version >nul 2>&1
    if %errorlevel% equ 0 (
        set PYTHON_CMD=py -3
    )
)

if "%PYTHON_CMD%"=="" (
    COLOR 0C
    echo [ERROR] Python is not detected in your PATH.
    echo.
    echo To fix this:
    echo 1. Download Python from https://www.python.org/downloads/
    echo 2. During installation, BE SURE to check "Add python.exe to PATH"
    echo.
    pause
    exit /b 1
)

echo [OK] Python detected:
%PYTHON_CMD% --version
echo.

:: 2. Setup Engine Virtual Environment
echo [1/3] Setting up S3ntinel Python Engine...
cd engine
if not exist "venv" (
    echo Creating virtual environment (venv)...
    %PYTHON_CMD% -m venv venv
    if %errorlevel% neq 0 (
        COLOR 0C
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

if exist "venv\Scripts\activate.bat" (
    call venv\Scripts\activate.bat
) else (
    COLOR 0C
    echo [ERROR] venv\Scripts\activate.bat not found. Re-creating venv...
    %PYTHON_CMD% -m venv venv
    call venv\Scripts\activate.bat
)

echo Installing / checking Python dependencies...
python -m pip install --upgrade pip --quiet >nul 2>&1
pip install -r requirements.txt --quiet
if %errorlevel% neq 0 (
    echo [WARN] Dependency installation had warnings, continuing...
)

if not exist ".env" (
    if exist ".env.example" (
        copy .env.example .env >nul
        echo Created engine\.env from template.
    )
)

:: 3. Launch Python Services (REST API Bridge on port 8000 + Daemon)
echo.
echo [2/3] Starting S3ntinel Background Engine...
start "S3ntinel REST API Bridge" /MIN cmd /c "python s3ntinel\api.py"
start "S3ntinel Market Daemon" /MIN cmd /c "python s3ntinel\daemon.py --interval 3600"
echo   - REST API running on http://localhost:8000/api/status
echo   - Market Daemon active (1h monitoring loop)
echo.

:: 4. Detect Node.js / npm for Web Dashboard
cd ..\dashboard
set HAS_NPM=0
npm --version >nul 2>&1
if %errorlevel% equ 0 (
    set HAS_NPM=1
)

echo [3/3] Setting up Web Dashboard...
if %HAS_NPM% equ 1 (
    if not exist "node_modules" (
        echo Installing web dependencies (one-time setup)...
        call npm install --quiet
    )
    echo Starting Web Terminal on port 3000...
    start "S3ntinel Web Dashboard" /MIN cmd /c "npm run dev"
    echo   - Dashboard running on http://localhost:3000
    echo.
    echo Launching S3ntinel in your browser...
    timeout /t 3 >nul 2>&1
    start http://localhost:3000
) else (
    echo [NOTICE] Node.js/npm is not installed on this PC.
    echo The Python engine is RUNNING in the background.
    echo.
    echo You can:
    echo 1. View the dashboard on Vercel from your phone/browser.
    echo 2. Or install Node.js from https://nodejs.org to run the dashboard locally.
)

echo.
echo ================================================================
echo               S3NTINEL IS ACTIVE & PROTECTED!
echo ================================================================
echo  - To view status:   http://localhost:8000/api/status
echo  - To view journal:  engine\outputs\journal.jsonl
echo  - To STOP all:      Double-click 'stop_s3ntinel.bat'
echo.
echo Press any key to exit this launcher window (services stay running in background).
pause >nul
exit /b 0
