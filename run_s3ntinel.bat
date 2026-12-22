@echo off
TITLE S3ntinel Terminal Launcher
COLOR 0B

cd /d "%~dp0"

echo ================================================================
echo           S3NTINEL: WORLD-CLASS AGENTIC TRADING TERMINAL
echo ================================================================
echo.

REM 1. Detect Python
set PYTHON_CMD=
python --version >nul 2>&1
if not errorlevel 1 goto :found_python

py -3 --version >nul 2>&1
if not errorlevel 1 goto :found_py

COLOR 0C
echo [ERROR] Python is not installed or not in your Windows PATH.
echo.
echo To fix this:
echo 1. Download Python from https://www.python.org/downloads/
echo 2. During install, CHECK the box: Add python.exe to PATH
echo.
pause
exit /b 1

:found_py
set PYTHON_CMD=py -3
goto :python_ready

:found_python
set PYTHON_CMD=python
goto :python_ready

:python_ready
echo [OK] Python is available:
%PYTHON_CMD% --version
echo.

REM 2. Setup Python Engine Environment
echo [1/3] Checking S3ntinel Python Engine...
cd engine
if exist "venv\Scripts\activate.bat" goto :activate_venv

echo Creating new virtual environment...
%PYTHON_CMD% -m venv venv
if errorlevel 1 (
    COLOR 0C
    echo [ERROR] Failed to create virtual environment.
    pause
    exit /b 1
)

:activate_venv
call venv\Scripts\activate.bat
echo Installing and verifying Python dependencies...
python -m pip install --upgrade pip --quiet >nul 2>&1
pip install -r requirements.txt --quiet

if not exist ".env" (
    if exist ".env.example" (
        copy .env.example .env >nul
        echo Created engine\.env from template.
    )
)

REM 3. Launch Engine REST API and Daemon
echo.
echo [2/3] Starting S3ntinel Background Engine...
start "S3ntinel REST API Bridge" /MIN cmd /c "python s3ntinel\api.py"
start "S3ntinel Market Daemon" /MIN cmd /c "python s3ntinel\daemon.py --interval 3600"
echo - REST API Server: http://localhost:8000/api/status
echo - Market Daemon: Active 1-hour monitoring loop
echo.

REM 4. Setup Web Dashboard
cd ..\dashboard
npm --version >nul 2>&1
if errorlevel 1 goto :no_npm

echo [3/3] Setting up Web Dashboard...
if not exist "node_modules" (
    echo Installing dashboard web packages...
    call npm install --quiet
)

echo Starting Web Dashboard on port 3000...
start "S3ntinel Web Dashboard" /MIN cmd /c "npm run dev"
echo - Dashboard URL: http://localhost:3000
echo.
echo Launching S3ntinel in your web browser...
timeout /t 3 >nul 2>&1
start http://localhost:3000
goto :launcher_finish

:no_npm
echo [NOTICE] Node.js is not installed on this PC.
echo The Python trading engine and API are RUNNING in the background.
echo You can view your dashboard live on Vercel from your phone or PC.
goto :launcher_finish

:launcher_finish
echo.
echo ================================================================
echo               S3NTINEL IS ACTIVE AND MONITORING!
echo ================================================================
echo - API Status:      http://localhost:8000/api/status
echo - Decision Log:    engine\outputs\journal.jsonl
echo - Stop Engine:     Double-click stop_s3ntinel.bat
echo.
echo Leave this window open, or press any key to close this launcher.
echo (S3ntinel background services will continue running).
pause
exit /b 0
