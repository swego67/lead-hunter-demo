@echo off
setlocal
cd /d "%~dp0"
set "LH_TEST_EXE=%~dp0.runtime\desktop-release-0.41.4-final\win-unpacked\Lead Hunter.exe"
if not exist "%LH_TEST_EXE%" (
  echo Build Lead Hunter 0.41.4 first. See README.md.
  pause
  exit /b 1
)
set "LH_TEST_SESSION=%~1"
if "%LH_TEST_SESSION%"=="" (
  choice /c 123 /n /m "Test session: 1 Personal, 2 Participant P01, 3 Participant P02: "
  if errorlevel 4 exit /b 1
  if errorlevel 3 (set "LH_TEST_SESSION=P02") else if errorlevel 2 (set "LH_TEST_SESSION=P01") else (set "LH_TEST_SESSION=PERSONAL")
)
if /I "%LH_TEST_SESSION%"=="PERSONAL" goto ready
if /I "%LH_TEST_SESSION%"=="P01" goto ready
if /I "%LH_TEST_SESSION%"=="P02" goto ready
echo Allowed sessions: PERSONAL, P01, P02.
exit /b 2
:ready
set "LH_TEST_ROOT=%~dp0.runtime\user-testing-041\%LH_TEST_SESSION%"
if not exist "%LH_TEST_ROOT%\screenshots" mkdir "%LH_TEST_ROOT%\screenshots"
if not exist "%LH_TEST_ROOT%\SESSION.md" copy "docs\testing\SESSION_TEMPLATE.md" "%LH_TEST_ROOT%\SESSION.md" >nul
if not exist "%LH_TEST_ROOT%\ISSUES.md" copy "docs\testing\ISSUES_TEMPLATE.md" "%LH_TEST_ROOT%\ISSUES.md" >nul
echo Session: %LH_TEST_SESSION%
echo Records: %LH_TEST_ROOT%
start "" "%LH_TEST_EXE%" "--data-dir=%LH_TEST_ROOT%\workspace"
