# Starts the try-on worker on 127.0.0.1:7861 using the token from ../backend/.env.
# -Background runs it hidden, logs to worker.log and returns the process (used by preview.ps1).
param([int]$Port = 7861, [switch]$Background)
$ErrorActionPreference = 'Stop'
$line = Get-Content (Join-Path $PSScriptRoot '..\backend\.env') | Where-Object { $_ -match '^TRYON_TOKEN=' } | Select-Object -First 1
if (-not $line) { throw 'TRYON_TOKEN is missing from backend\.env' }
$env:TRYON_TOKEN = $line.Substring('TRYON_TOKEN='.Length).Trim()
if (-not $env:CATVTON_DIR) { $env:CATVTON_DIR = 'E:\ai\CatVTON' }
$env:PYTHONUNBUFFERED = '1'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$uvicorn = @('-m', 'uvicorn', 'server:app', '--host', '127.0.0.1', '--port', $Port, '--log-level', 'info')

try {
    if ($Background) {
        # Redirect at process level. PowerShell 5.1's own redirection (*>) turns the first stderr
        # line into a terminating error under 'Stop', and uvicorn logs to stderr.
        Start-Process $python -ArgumentList $uvicorn -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru `
            -RedirectStandardError (Join-Path $PSScriptRoot 'worker.log') `
            -RedirectStandardOutput (Join-Path $PSScriptRoot 'worker.out.log')
    } else {
        Push-Location $PSScriptRoot
        try { $ErrorActionPreference = 'Continue'; & $python @uvicorn } finally { Pop-Location }
    }
} finally {
    Remove-Item Env:TRYON_TOKEN -ErrorAction SilentlyContinue
}
