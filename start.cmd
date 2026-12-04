@echo off
setlocal
cd /d "%~dp0"
set "LH_WORKSPACE_ARGS=%*"
if "%~1"=="" set "LH_WORKSPACE_ARGS=--open"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" workspace.py %LH_WORKSPACE_ARGS%
) else (
  where py >nul 2>&1
  if errorlevel 1 (
    python workspace.py %LH_WORKSPACE_ARGS%
  ) else (
    py -3 workspace.py %LH_WORKSPACE_ARGS%
  )
)
set "LH_START_EXIT=%ERRORLEVEL%"
if not "%LH_START_EXIT%"=="0" if "%~1"=="" pause
exit /b %LH_START_EXIT%
