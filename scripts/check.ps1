param(
    [string]$JdkPath = $env:JAVA_HOME,
    [string]$SdkPath = $env:ANDROID_HOME,
    [switch]$PythonOnly
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $repoRoot '.venv\Scripts\python.exe'

function Invoke-Check {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Check failed (exit $LASTEXITCODE): $Executable $Arguments" }
}

Push-Location $repoRoot
try {
    if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Create the project .venv per README first.' }
    Invoke-Check $pythonPath @('-m', 'ruff', 'check', '.')
    Invoke-Check $pythonPath @('-m', 'ruff', 'format', '--check', '.')
    Invoke-Check $pythonPath @('-m', 'pytest')
    Invoke-Check $pythonPath @('-m', 'build', '--wheel', '--no-isolation')
    Invoke-Check $pythonPath @('-m', 'pip', 'check')
    Invoke-Check 'git' @('diff', '--check')
    if ($PythonOnly) {
        Write-Output 'Android: NOT_RUN (PythonOnly requested).'
    } else {
        if (-not $JdkPath -or -not (Test-Path -LiteralPath (Join-Path $JdkPath 'bin\java.exe'))) {
            throw 'Pass -JdkPath for JDK 21; global Java configuration is not changed.'
        }
        if (-not $SdkPath -or -not (Test-Path -LiteralPath (Join-Path $SdkPath 'platforms\android-35\android.jar'))) {
            throw 'Pass -SdkPath for the installed Android SDK with platform 35.'
        }
        $previousJava = $env:JAVA_HOME
        $previousSdk = $env:ANDROID_HOME
        try {
            $env:JAVA_HOME = $JdkPath
            $env:ANDROID_HOME = $SdkPath
            Push-Location (Join-Path $repoRoot 'apps\android-diagnostics')
            try {
                Invoke-Check '.\gradlew.bat' @('--no-daemon', '--console=plain', ':app:testDebugUnitTest', ':app:lintDebug', ':app:assembleDebug', ':release-experiment:testLegacyReleaseUnitTest', ':release-experiment:testCoreReleaseUnitTest', ':release-experiment:lintLegacyRelease', ':release-experiment:lintCoreRelease', ':bootstrap-probe:lintRelease')
            } finally { Pop-Location }
        } finally {
            $env:JAVA_HOME = $previousJava
            $env:ANDROID_HOME = $previousSdk
        }
    }
} finally { Pop-Location }
