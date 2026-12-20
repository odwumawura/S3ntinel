@echo off
TITLE S3ntinel Terminal Launcher
COLOR 0B

echo ================================================================
echo           S3NTINEL: WORLD-CLASS AGENTIC TRADING TERMINAL
echo ================================================================
echo.

:: 1. Check Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python is not installed or not in your PATH.
    echo Please install Python 3.11+ from https://www.python.org/
    pause
    exit /b 1
)

:: 2. Check Node
npm --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Node.js/npm is not installed or not in your PATH.
    echo Please install Node.js (LTS) from https://nodejs.org/
    pause
    exit /b 1
)

echo [1/4] Checking Python Virtual Environment...
cd engine
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)
call venv\Scripts\activate
echo Installing/updating Python dependencies...
pip install -r requirements.txt --quiet

:: 3. Check .env template
if not exist ".env" (
    echo Creating initial .env from template...
    copy .env.example .env >nul
)

echo [2/4] Starting S3ntinel REST API Bridge on port 8000...
start "S3ntinel API Server" /B venv\Scripts\python s3ntinel\api.py

echo [3/4] Starting S3ntinel Background Daemon (Hourly Loop)...
start "S3ntinel Daemon" /B venv\Scripts\python s3ntinel\daemon.py --interval 3600

cd ..\dashboard
echo [4/4] Starting S3ntinel Web Terminal on port 3000...
if not exist "node_modules" (
    echo Installing dashboard dependencies...
    call npm install --quiet
)
start "S3ntinel Dashboard" /B npm run dev

echo.
echo ================================================================
echo           S3NTINEL IS RUNNING LOCALLY!
echo ================================================================
echo  Dashboard:   http://localhost:3000
echo  REST API:    http://localhost:8000/api/status
echo.
echo Opening browser in 3 seconds...
timeout /t 3 /nobreak >nul
start http://localhost:3000

echo.
echo Leave this window open while trading.
echo To stop S3ntinel, double-click 'stop_s3ntinel.bat' or close the terminal.
pause
