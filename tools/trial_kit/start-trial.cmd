@echo off
setlocal
choice /c 123 /n /m "Session: 1 PERSONAL, 2 P01, 3 P02: "
if errorlevel 4 exit /b 1
if errorlevel 3 (set "LH_TRIAL_SESSION=P02") else if errorlevel 2 (set "LH_TRIAL_SESSION=P01") else (set "LH_TRIAL_SESSION=PERSONAL")
call "%~dp0start-session.cmd"
exit /b %errorlevel%
