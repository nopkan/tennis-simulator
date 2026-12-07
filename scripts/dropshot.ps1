<#
.SYNOPSIS
  Run the dropshot CLI without activating a venv.
.EXAMPLE
  .\scripts\dropshot.ps1 up
  .\scripts\dropshot.ps1 up --game sandbox
  .\scripts\dropshot.ps1 status
  .\scripts\dropshot.ps1 down
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$env:DROPSHOT_ROOT = $root

$exe = Join-Path $root 'platform\python\.venv\Scripts\dropshot.exe'
if (-not (Test-Path $exe)) {
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Write-Error 'uv is not installed. Run: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1'
    }
    uv sync --project (Join-Path $root 'platform\python')
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
# dropshot logs to stderr; with 'Stop', Windows PowerShell 5.1 would turn those lines into errors.
$ErrorActionPreference = 'Continue'
& $exe @args
exit $LASTEXITCODE
