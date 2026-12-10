param([string]$JdkPath='C:\Program Files\Android\Android Studio\jbr',[string]$SdkPath="$env:LOCALAPPDATA\Android\Sdk")
$ErrorActionPreference='Stop'
$target=Join-Path (Split-Path -Parent $PSScriptRoot) '.venv\inspection-runtime'
New-Item -ItemType Directory -Path $target -Force | Out-Null
# JBR supplied with Android Studio is already a runtime image without jmods.
# Retain vendor legal notices; no installers, drivers, global PATH or keys changed.
if(-not(Test-Path -LiteralPath (Join-Path $target 'java\bin\java.exe'))){Copy-Item -LiteralPath $JdkPath -Destination (Join-Path $target 'java') -Recurse}
Copy-Item -LiteralPath (Join-Path $SdkPath 'build-tools\35.0.1\lib\apksigner.jar') -Destination $target
Copy-Item -LiteralPath (Join-Path $SdkPath 'build-tools\35.0.1\aapt2.exe') -Destination $target
Write-Output 'Local developer runtime prepared. Vendor notices retained; keys not copied. Not a distribution.'
