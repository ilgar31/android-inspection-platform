param(
    [string]$JdkPath = 'C:\Program Files\Android\Android Studio\jbr',
    [string]$SdkPath = "$env:LOCALAPPDATA\Android\Sdk"
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$previousJava = $env:JAVA_HOME
$previousSdk = $env:ANDROID_HOME
$previousIdentity = $env:INSPECTION_DEVELOPMENT_IDENTITY
$previousPython = $env:PYTHONPATH
try {
    $env:JAVA_HOME = $JdkPath
    $env:ANDROID_HOME = $SdkPath
    $env:INSPECTION_DEVELOPMENT_IDENTITY = Join-Path $env:LOCALAPPDATA 'AndroidInspectionR2\development-identity'
    $env:PYTHONPATH = (Join-Path $repo 'apps\desktop-bench\src') + ';' + (Join-Path $repo 'packages\contracts\src')
    Push-Location $repo
    try {
        & '.\.venv\Scripts\python.exe' -m desktop_bench apk-release setup-key --jdk-path $JdkPath --sdk-path $SdkPath
        if ($LASTEXITCODE -ne 0) { throw 'Development identity setup failed.' }
        Push-Location 'apps\android-diagnostics'
        try {
            & '.\gradlew.bat' --no-daemon --console=plain :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :release-experiment:testLegacyReleaseUnitTest :release-experiment:testCoreReleaseUnitTest :release-experiment:lintLegacyRelease :release-experiment:lintCoreRelease :release-experiment:assembleLegacyRelease :release-experiment:assembleCoreRelease :bootstrap-probe:lintRelease :bootstrap-probe:assembleRelease
            if ($LASTEXITCODE -ne 0) { throw 'Release experiment checks/build failed.' }
            # Preserve the documented legacy default path used by R2-ARCH harnesses.
            $legacyOutput = 'release-experiment\build\outputs\apk\release'
            [IO.Directory]::CreateDirectory((Join-Path (Get-Location) $legacyOutput)) | Out-Null
            Copy-Item -LiteralPath 'release-experiment\build\outputs\apk\legacy\release\release-experiment-legacy-release.apk' -Destination (Join-Path $legacyOutput 'release-experiment-release.apk')
        } finally { Pop-Location }
    } finally { Pop-Location }
} finally {
    $env:JAVA_HOME = $previousJava
    $env:ANDROID_HOME = $previousSdk
    $env:INSPECTION_DEVELOPMENT_IDENTITY = $previousIdentity
    $env:PYTHONPATH = $previousPython
}
