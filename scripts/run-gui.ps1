param([switch]$Console)
$ErrorActionPreference='Stop'
$repo=Split-Path -Parent $PSScriptRoot
$python=Join-Path $repo '.venv\Scripts\pythonw.exe'
if($Console){$python=Join-Path $repo '.venv\Scripts\python.exe'}
if(-not(Test-Path -LiteralPath $python)){
 Add-Type -AssemblyName System.Windows.Forms
 [System.Windows.Forms.MessageBox]::Show('Не найдена проектная .venv. Подготовьте окружение по README.','Inspection Bench') | Out-Null
 exit 2
}
$env:PYTHONPATH=(Join-Path $repo 'apps\desktop-bench\src')+';'+(Join-Path $repo 'packages\contracts\src')
if($Console){Push-Location $repo;try{& $python -m desktop_bench gui;exit $LASTEXITCODE}finally{Pop-Location}}
else{Start-Process -FilePath $python -ArgumentList @('-m','desktop_bench','gui') -WorkingDirectory $repo -WindowStyle Hidden}
