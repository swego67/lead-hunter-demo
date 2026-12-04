@echo off
if "%LH_TRIAL_SESSION%"=="PERSONAL" goto valid
if "%LH_TRIAL_SESSION%"=="P01" goto valid
if "%LH_TRIAL_SESSION%"=="P02" goto valid
echo Invalid session. Use start-trial.cmd or start-P01.cmd / start-P02.cmd.
exit /b 2
:valid
if not defined LOCALAPPDATA (
  echo LOCALAPPDATA is missing. No workspace was opened.
  exit /b 3
)
set "LH_TRIAL_EXE=%~dp0app\Lead Hunter.exe"
if not exist "%LH_TRIAL_EXE%" (
  echo Application missing. Extract the whole ZIP first. See README.txt.
  exit /b 4
)
if not exist "%~dp0forms\SESSION_TEMPLATE.md" exit /b 5
if not exist "%~dp0forms\ISSUES_TEMPLATE.md" exit /b 5
if exist "%~dp0forms\SESSION_TEMPLATE.md\" exit /b 5
if exist "%~dp0forms\ISSUES_TEMPLATE.md\" exit /b 5
set "LH_TRIAL_ROOT=%LOCALAPPDATA%\LeadHunter\UserTesting\@VERSION@\%LH_TRIAL_SESSION%"
if not exist "%LH_TRIAL_ROOT%\screenshots" mkdir "%LH_TRIAL_ROOT%\screenshots"
if not exist "%LH_TRIAL_ROOT%\screenshots" goto write_failed
if exist "%LH_TRIAL_ROOT%\SESSION.md\" goto write_failed
if exist "%LH_TRIAL_ROOT%\ISSUES.md\" goto write_failed
if not exist "%LH_TRIAL_ROOT%\SESSION.md" copy "%~dp0forms\SESSION_TEMPLATE.md" "%LH_TRIAL_ROOT%\SESSION.md" >nul
if not exist "%LH_TRIAL_ROOT%\SESSION.md" goto write_failed
if not exist "%LH_TRIAL_ROOT%\ISSUES.md" copy "%~dp0forms\ISSUES_TEMPLATE.md" "%LH_TRIAL_ROOT%\ISSUES.md" >nul
if not exist "%LH_TRIAL_ROOT%\ISSUES.md" goto write_failed
echo Session: %LH_TRIAL_SESSION%
echo Records: "%LH_TRIAL_ROOT%"
exit /b 0
:write_failed
echo Cannot prepare session files. No application was started.
exit /b 6
