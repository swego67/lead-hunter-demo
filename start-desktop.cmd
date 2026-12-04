@echo off
setlocal
set "LEAD_HUNTER_EXE=%~dp0.runtime\desktop-release-first-site\win-unpacked\Lead Hunter.exe"
if not exist "%LEAD_HUNTER_EXE%" (
  echo Build the desktop application first: .venv\Scripts\python.exe tools\build_desktop.py --installer
  exit /b 1
)
start "" "%LEAD_HUNTER_EXE%" "--data-dir=%~dp0data"
