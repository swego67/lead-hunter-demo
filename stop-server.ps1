$ErrorActionPreference='Stop'
$pilotRoot=Join-Path $PSScriptRoot 'data/server-mode'
if (-not (Test-Path -LiteralPath (Join-Path $pilotRoot 'service.json')) -and -not (Test-Path -LiteralPath (Join-Path $pilotRoot 'running.json'))) {Write-Output 'Серверный пилот не запущен';exit 0}
Set-Content -LiteralPath (Join-Path $pilotRoot 'stop.request') -Value 'stop' -Encoding utf8
Write-Output 'Запрошена остановка сервера и туннеля. Данные участников сохраняются.'
