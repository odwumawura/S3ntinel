@echo off
TITLE Stop S3ntinel
COLOR 0C
cd /d "%~dp0"

echo ================================================================
echo                   STOPPING S3NTINEL SERVICES
echo ================================================================
echo.

echo Terminating Python API Server and Daemon...
taskkill /F /IM python.exe /T >nul 2>&1

echo Terminating Web Dashboard...
taskkill /F /IM node.exe /T >nul 2>&1

echo.
echo [OK] All S3ntinel processes have been safely stopped.
timeout /t 2 >nul
exit /b 0
