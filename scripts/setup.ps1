<#
.SYNOPSIS
  One-shot, re-runnable setup of the Drop Shot platform on Windows.
.DESCRIPTION
  1. Installs missing tools with winget (Git, uv, NATS Server, Node.js LTS, Blender, Unity Hub).
  2. Installs Python 3.12 through uv.
  3. Runs `dropshot setup` (one venv per service/game, CUDA PyTorch for inference) and `dropshot doctor`.
  It never accepts Unity or vendor licence terms for you. See docs/setup-windows.md for manual steps.
.PARAMETER SkipApps
  Skip the winget step (Python side only).
#>
param([switch]$SkipApps)
# 'Continue': uv/winget/dropshot write progress to stderr, which Windows PowerShell 5.1 would
# otherwise turn into errors. Failures are caught through $LASTEXITCODE below.
$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot

function Update-SessionPath {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Install-WingetPackage([string]$Id, [string]$Command) {
    if ($Command -and (Get-Command $Command -ErrorAction SilentlyContinue)) {
        Write-Host "  [ok] $Id ($Command found)"
        return
    }
    $listed = winget list --id $Id --exact --accept-source-agreements 2>$null | Select-String -SimpleMatch $Id
    if ($listed) {
        Write-Host "  [ok] $Id (installed)"
        return
    }
    Write-Host "  [..] installing $Id"
    winget install --id $Id --exact --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { Write-Warning "winget could not install $Id (exit $LASTEXITCODE)" }
}

Write-Host '== Drop Shot setup =='
Update-SessionPath

if (-not $SkipApps) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw 'winget is missing. Install "App Installer" from the Microsoft Store, then re-run.'
    }
    Write-Host '-- tools'
    Install-WingetPackage 'Git.Git' 'git'
    Install-WingetPackage 'astral-sh.uv' 'uv'
    Install-WingetPackage 'NATSAuthors.NATSServer' 'nats-server'
    Install-WingetPackage 'OpenJS.NodeJS.LTS' 'node'
    Install-WingetPackage 'BlenderFoundation.Blender' ''
    Install-WingetPackage 'Unity.UnityHub' ''
    Update-SessionPath
}

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is still not on PATH. Open a new PowerShell window and re-run this script.'
}

# Exact patch version (from .python-version) so existing venvs, which point at
# <uv python dir>\cpython-<version>-windows-x86_64-none, keep working.
$pyVersion = (Get-Content (Join-Path $root '.python-version') -TotalCount 1).Trim()
Write-Host "-- python $pyVersion"
$pyDir = (uv python dir 2>$null | Select-Object -First 1)
$havePython = $pyDir -and (Get-ChildItem $pyDir.Trim() -Directory -Filter "cpython-$pyVersion-*" -ErrorAction SilentlyContinue |
    Where-Object { Test-Path (Join-Path $_.FullName 'python.exe') })
if ($havePython) {
    Write-Host "  [ok] Python $pyVersion"
} else {
    uv python install $pyVersion
    if ($LASTEXITCODE -ne 0) { throw "uv python install $pyVersion failed" }
}

Write-Host '-- platform + services + games'
$env:DROPSHOT_ROOT = $root
uv sync --project (Join-Path $root 'platform\python')
if ($LASTEXITCODE -ne 0) { throw 'uv sync of platform/python failed' }
$dropshot = Join-Path $root 'platform\python\.venv\Scripts\dropshot.exe'
& $dropshot setup
if ($LASTEXITCODE -ne 0) { throw 'dropshot setup failed' }

Write-Host '-- doctor'
& $dropshot doctor

$editor = 'C:\Program Files\Unity\Hub\Editor\6000.3.30f1\Editor\Unity.exe'
if (-not (Test-Path $editor)) {
    Write-Host ''
    Write-Host 'Unity editor 6000.3.30f1 not found. In Unity Hub: sign in, activate a licence,'
    Write-Host 'Installs > Install Editor > 6000.3.30f1 (add "Windows Build Support (IL2CPP)").'
}
Write-Host ''
Write-Host 'Done. Start the platform with:  .\scripts\dropshot.ps1 up'
