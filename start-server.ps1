$ErrorActionPreference='Stop'
$pilotRoot=Join-Path $PSScriptRoot 'data/server-mode'
$readyFile=Join-Path $pilotRoot 'running.json'
$serviceFile=Join-Path $pilotRoot 'service.json'
if (Test-Path -LiteralPath $serviceFile) {
    $service=Get-Content -LiteralPath $serviceFile -Raw | ConvertFrom-Json
    if (Get-Process -Id $service.pid -ErrorAction SilentlyContinue) {
        if (Test-Path -LiteralPath $readyFile) {$running=Get-Content -LiteralPath $readyFile -Raw | ConvertFrom-Json;Write-Output "Сервер работает: $($running.login)"}
        else {Write-Output 'Сервер восстанавливает подключение. Адрес появится в data/server-mode/running.json'}
        exit 0
    }
}
if (Test-Path -LiteralPath $readyFile) {
    $running=Get-Content -LiteralPath $readyFile -Raw | ConvertFrom-Json
    if (Get-Process -Id $running.pid -ErrorAction SilentlyContinue) {Write-Output "Сервер уже работает: $($running.login)"; exit 0}
}
New-Item -ItemType Directory -Force -Path (Join-Path $pilotRoot 'logs') | Out-Null
$pythonPath=Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {throw 'Установите зависимости по docs/SERVER_MODE.md'}
$releaseFile=Join-Path $pilotRoot 'release.json'
if (-not (Test-Path -LiteralPath $releaseFile)) {throw 'Сначала закрепите серверный выпуск: .\.venv\Scripts\python.exe scripts/freeze_server_release.py'}
$release=Get-Content -LiteralPath $releaseFile -Raw | ConvertFrom-Json
$releaseRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot $release.path))
$allowedRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '.runtime/server-releases'))+[IO.Path]::DirectorySeparatorChar
if (-not $releaseRoot.StartsWith($allowedRoot,[StringComparison]::OrdinalIgnoreCase) -or -not (Test-Path -LiteralPath (Join-Path $releaseRoot 'server_mode.py'))) {throw 'Неверный закреплённый выпуск сервера'}
$previousBrowserPath=$env:PLAYWRIGHT_BROWSERS_PATH
$env:PLAYWRIGHT_BROWSERS_PATH=Join-Path $PSScriptRoot '.browsers'
try {
Start-Process -FilePath $pythonPath -ArgumentList @('server_mode.py','--share','--data-dir',('"'+$pilotRoot+'"')) -WorkingDirectory $releaseRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $pilotRoot 'logs/startup.log') -RedirectStandardError (Join-Path $pilotRoot 'logs/startup-error.log') | Out-Null
} finally {$env:PLAYWRIGHT_BROWSERS_PATH=$previousBrowserPath}
Write-Output 'Сервер запускается. Адрес появится в data/server-mode/running.json. Для остановки: .\stop-server.ps1'
