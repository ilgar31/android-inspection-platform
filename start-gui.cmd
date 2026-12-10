@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
  powershell.exe -NoProfile -Command "Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show('Не найдена проектная .venv. Подготовьте окружение по README.','Inspection Bench')"
  exit /b 2
)
set "PYTHONPATH=%~dp0apps\desktop-bench\src;%~dp0packages\contracts\src"
start "" "%~dp0.venv\Scripts\pythonw.exe" -m desktop_bench gui
endlocal
