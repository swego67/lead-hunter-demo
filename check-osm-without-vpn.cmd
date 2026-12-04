@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
where node >nul 2>nul
if errorlevel 1 (
  echo Для этой проверки нужен Node.js. Самому приложению он не требуется.
  pause
  exit /b 1
)
for /f "delims=" %%V in ('node -p "require('./desktop/package.json').version"') do set "LEAD_HUNTER_CHECK_VERSION=%%V"
if not exist ".runtime\desktop-release-%LEAD_HUNTER_CHECK_VERSION%\win-unpacked\Lead Hunter.exe" (
  echo Не найдена сборка Lead Hunter %LEAD_HUNTER_CHECK_VERSION%.
  pause
  exit /b 1
)
echo Проверка OSM без связи с Codex
echo.
echo 1. Сохраните ввод в открытом приложении.
echo 2. Выключите VPN самостоятельно и подождите 10-15 секунд. Настройки программа не меняет.
echo 3. Нажмите любую клавишу. Проверится ОДНА выбранная пара:
echo    Краснодар, парикмахерские, 500 метров, до 20 объектов.
echo    Используется новая отдельная база. Ваша папка data не открывается.
echo    При временном сбое — до 4 последовательных попыток с разрешённым резервом.
echo    TLS и ограничения источников сохраняются; бесконечных повторов нет.
echo 4. Дождитесь результата и снова включите VPN.
echo.
pause
node tools\check_osm_live.cjs --confirm-external-osm --require-no-vpn
set "LEAD_HUNTER_CHECK_EXIT=%ERRORLEVEL%"
echo.
echo Проверка завершена. Теперь можно снова включить VPN и вернуться в Codex.
echo Отчет: .runtime\osm-live-checks\latest.json
echo Успех означает passed: true. При ошибке вымышленные данные не подставляются.
pause
exit /b %LEAD_HUNTER_CHECK_EXIT%
