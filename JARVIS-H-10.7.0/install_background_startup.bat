@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Ejecuta primero install_windows.bat.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" background_service.py install-startup
pause
