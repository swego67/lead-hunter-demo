@echo off
setlocal
set "LH_NO_PAUSE="
if /I "%~1"=="--no-pause" set "LH_NO_PAUSE=1"
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
    python launcher.py setup
) else (
    py -3 launcher.py setup
)
if errorlevel 1 (
    echo Installation failed. Check the message above and Python 3.12+ installation.
    if not defined LH_NO_PAUSE pause
    exit /b 1
)
echo Ready. Use start.cmd to open Lead Hunter.
if not defined LH_NO_PAUSE pause
