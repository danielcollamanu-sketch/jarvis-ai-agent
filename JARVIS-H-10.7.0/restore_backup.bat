@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  echo Uso: restore_backup.bat jarvis-YYYYMMDD-HHMMSS.zip
  pause
  exit /b 2
)
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" tools\restore_backup.py "%~1"
) else (
  py -3.11 tools\restore_backup.py "%~1"
)
if errorlevel 1 pause
