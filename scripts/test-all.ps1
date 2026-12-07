<#
.SYNOPSIS
  Run every Python test suite (platform, services, games), each in its own venv.
#>
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$env:DROPSHOT_ROOT = $root

$projects = @('platform\python') +
    (Get-ChildItem (Join-Path $root 'services') -Directory | ForEach-Object { "services\$($_.Name)" }) +
    (Get-ChildItem (Join-Path $root 'games') -Directory | Where-Object { $_.Name -notlike '_*' } | ForEach-Object { "games\$($_.Name)\service" })

$failed = @()
foreach ($p in $projects) {
    $dir = Join-Path $root $p
    $py = Join-Path $dir '.venv\Scripts\python.exe'
    $tests = Join-Path $dir 'tests'
    if (-not (Test-Path $tests)) { continue }
    if (-not (Test-Path $py)) { Write-Warning "$p has no venv - run: .\scripts\dropshot.ps1 setup"; $failed += $p; continue }
    Write-Host "== $p"
    & $py -m pytest -q $tests
    if ($LASTEXITCODE -ne 0) { $failed += $p }
}
Write-Host ''
if ($failed.Count) { Write-Host "FAILED: $($failed -join ', ')"; exit 1 }
Write-Host 'all test suites passed'
