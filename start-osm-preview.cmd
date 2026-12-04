@echo off
setlocal
set "LEAD_HUNTER_PREVIEW_EXE=%~dp0.runtime\desktop-release-0.41.4-final\win-unpacked\Lead Hunter.exe"
set "LEAD_HUNTER_PREVIEW_DATA=%~dp0.runtime\osm-preview-0.28.4"
if not exist "%LEAD_HUNTER_PREVIEW_EXE%" exit /b 1
if not exist "%LEAD_HUNTER_PREVIEW_DATA%\platform.sqlite3" (
  echo This local preview needs the saved real OSM results. It is not included in Git.
  exit /b 1
)
rem Keep this existing user workspace; do not replace it with an empty new-version folder.
rem Separate real-results workspace. Never opens the personal data/ folder.
start "" "%LEAD_HUNTER_PREVIEW_EXE%" "--data-dir=%LEAD_HUNTER_PREVIEW_DATA%"
