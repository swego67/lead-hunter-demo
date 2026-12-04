# Start only the isolated local runtime installed for Lead Hunter. No downloads or paid APIs.
[CmdletBinding()]
param(
    [string]$RuntimeDirectory = (Join-Path $env:LOCALAPPDATA 'LeadHunter/ollama/v0.40.16'),
    [string]$ModelsDirectory = (Join-Path $env:LOCALAPPDATA 'LeadHunter/ollama/models')
)
$ErrorActionPreference = 'Stop'
$executable = Join-Path $RuntimeDirectory 'ollama.exe'
if (-not (Test-Path -LiteralPath $executable -PathType Leaf)) {
    throw 'Portable Ollama not found. See docs/AI_MODEL_SELECTION_2026_11_18.md.'
}
$projectRoot = Split-Path $PSScriptRoot -Parent
$logDirectory = Join-Path $projectRoot '.runtime'
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
try {
    $running = Invoke-RestMethod 'http://127.0.0.1:11435/api/version' -TimeoutSec 2
    throw "Port 11435 is already serving a runtime ($($running.version)); no process was changed."
} catch {
    if ($_.Exception.Message -like 'Port 11435*') { throw }
}
$settings = @{
    OLLAMA_NO_CLOUD='1'; OLLAMA_HOST='127.0.0.1:11435'; OLLAMA_MODELS=$ModelsDirectory
    OLLAMA_CONTEXT_LENGTH='2048'; OLLAMA_NUM_PARALLEL='1'; OLLAMA_MAX_LOADED_MODELS='1'
    OLLAMA_KEEP_ALIVE='30s'; OLLAMA_LLM_LIBRARY='cuda_v12'
}
$previous = @{}
try {
    foreach ($entry in $settings.GetEnumerator()) {
        $previous[$entry.Key] = [Environment]::GetEnvironmentVariable($entry.Key, 'Process')
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
    $process = Start-Process -FilePath $executable -ArgumentList 'serve' -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $logDirectory 'ollama-cuda12.stdout.log') `
        -RedirectStandardError (Join-Path $logDirectory 'ollama-cuda12.stderr.log')
    $process.Id | Set-Content -LiteralPath (Join-Path $logDirectory 'ollama.pid')
    Write-Output "Local runtime starting: PID $($process.Id), 127.0.0.1:11435, cloud disabled."
    Write-Output 'This does not connect the model to the application or publish a server.'
} finally {
    foreach ($entry in $previous.GetEnumerator()) {
        [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
    }
}
