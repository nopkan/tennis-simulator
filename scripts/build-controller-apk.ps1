<#
.SYNOPSIS
  Builds the Android controller app (apps\controller-android) and puts the APK where the PC's
  install page serves it: data\downloads\DropShotController.apk (http://<pc>:8780/ on the tablet).

.DESCRIPTION
  Needs Android Studio (it brings the JDK) and an Android SDK with platform 37 and build-tools
  36: ANDROID_HOME, else %LOCALAPPDATA%\Android\Sdk (Android Studio's wizard) or C:\Android\Sdk
  (installed with sdkmanager, see docs\setup-windows.md).
  The first build downloads Gradle and the app's libraries (Google Maven, Maven Central).

.EXAMPLE
  .\scripts\build-controller-apk.ps1          # release APK
  .\scripts\build-controller-apk.ps1 -Test    # unit tests first
#>
param([switch]$Test)
$ErrorActionPreference = 'Stop'

$repo = Split-Path $PSScriptRoot -Parent
$project = Join-Path $repo 'apps\controller-android'

if (-not $env:JAVA_HOME) {
    foreach ($candidate in @("$env:ProgramFiles\Android\Android Studio\jbr", "$env:ProgramFiles\Android\Android Studio\jre")) {
        if (Test-Path "$candidate\bin\java.exe") { $env:JAVA_HOME = $candidate; break }
    }
}
if (-not $env:JAVA_HOME) { throw 'No JDK found. Install Android Studio (winget install Google.AndroidStudio) and open it once.' }
if (-not $env:ANDROID_HOME) {
    foreach ($sdk in @((Join-Path $env:LOCALAPPDATA 'Android\Sdk'), 'C:\Android\Sdk')) {
        if (Test-Path "$sdk\platforms") { $env:ANDROID_HOME = $sdk; break }
    }
}
if (-not $env:ANDROID_HOME) { throw 'No Android SDK found. Open Android Studio once and finish its setup wizard.' }
"JDK: $env:JAVA_HOME"
"SDK: $env:ANDROID_HOME"

$tasks = @('assembleRelease')
if ($Test) { $tasks = @('testDebugUnitTest') + $tasks }

Push-Location $project
try {
    & .\gradlew.bat --no-daemon @tasks
    if ($LASTEXITCODE -ne 0) { throw "Gradle failed (exit $LASTEXITCODE)" }
}
finally {
    Pop-Location
}

$apk = Join-Path $project 'app\build\outputs\apk\release\app-release.apk'
$downloads = Join-Path $repo 'data\downloads'
New-Item -ItemType Directory -Force $downloads | Out-Null
Copy-Item $apk (Join-Path $downloads 'DropShotController.apk') -Force
"APK ready: $downloads\DropShotController.apk"
'Tablets get it from the install page: scan the QR on the projector, or open http://<pc-ip>:8780/ in Chrome.'
