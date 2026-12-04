@echo off
setlocal
call "%~dp0prepare-session.cmd"
if errorlevel 1 goto failed
start "" "%LH_TRIAL_EXE%" "--data-dir=%LH_TRIAL_ROOT%\workspace"
if errorlevel 1 goto failed
exit /b 0
:failed
echo Trial launch failed. Keep this message for the session notes.
pause
exit /b 1
