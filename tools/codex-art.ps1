<#
.SYNOPSIS
  Hand an art brief to Codex (OpenAI Codex app's bundled CLI) and let it deliver the assets.
.DESCRIPTION
  Runs `codex exec` in this repository with workspace-write sandboxing. Codex is told to follow
  AGENTS.md (art paths only) and the given brief. Its final message is saved to
  data/logs/codex-art-<timestamp>.md. Review the diff afterwards (git status).
.PARAMETER Brief
  Path (relative to the repo) of the brief, e.g. games\sandbox\art\brief.md or
  platform\unity\com.dropshot.art\README.md
.PARAMETER Task
  Optional extra instruction, e.g. "Only the TennisBall for now".
.PARAMETER Model
  Optional Codex model override.
.EXAMPLE
  .\tools\codex-art.ps1 -Brief platform\unity\com.dropshot.art\README.md -Task "Deliver DropShot/TennisBall only"
#>
param(
    [Parameter(Mandatory = $true)][string]$Brief,
    [string]$Task = '',
    [string]$Model = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

function Find-Codex {
    $cmd = Get-Command codex -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $pkg = Get-AppxPackage -Name 'OpenAI.Codex' -ErrorAction SilentlyContinue | Sort-Object Version -Descending | Select-Object -First 1
    if ($pkg) {
        $exe = Join-Path $pkg.InstallLocation 'app\resources\codex.exe'
        if (Test-Path $exe) { return $exe }
    }
    return $null
}

$codex = Find-Codex
if (-not $codex) { throw 'Codex CLI not found. Install the OpenAI Codex app (and sign in once).' }
if (-not (Test-Path (Join-Path $root $Brief))) { throw "Brief not found: $Brief" }

$blender = Get-ChildItem 'C:\Program Files\Blender Foundation' -Filter blender.exe -Recurse -Depth 2 -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName

$prompt = @"
You are the art owner (graphics, 3D models, UI art, VFX, audio) for this repository.
Claude Code is the architect and owns all code.

1. Read AGENTS.md and docs/codex-art-pipeline.md and follow them strictly.
2. Deliver what this brief asks for: $Brief
3. Only create or modify files in the art paths AGENTS.md allows. Never edit code, configs, package manifests or .meta files.
4. For 3D assets, write a Blender Python script under tools/art/ and run Blender headless:
   "$blender" -b -P tools/art/<script>.py -- <args>
   Save the .blend source next to the asset as AGENTS.md describes and export FBX to the exact load-key path.
5. Render a small preview PNG into the previews folder.
6. Update the Status column of the brief and finish with a short summary: files delivered, triangle counts, texture sizes, anything you need from Claude.
$Task
"@

$logs = Join-Path $root 'data\logs'
New-Item -ItemType Directory -Force $logs | Out-Null
$out = Join-Path $logs ("codex-art-{0:yyyyMMdd-HHmmss}.md" -f (Get-Date))

$codexArgs = @('exec', '-C', $root, '--sandbox', 'workspace-write', '--skip-git-repo-check', '--output-last-message', $out)
if ($Model) { $codexArgs += @('-m', $Model) }
$codexArgs += '-'   # prompt comes on stdin: Windows PowerShell 5.1 mangles quoted multi-line arguments

Write-Host "codex: $codex"
Write-Host "brief: $Brief"
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
$ErrorActionPreference = 'Continue'  # codex reports progress on stderr; do not treat it as failure
$prompt | & $codex @codexArgs
$code = $LASTEXITCODE
Write-Host ''
if (Test-Path $out) { Write-Host "Codex summary saved to $out" }
exit $code
