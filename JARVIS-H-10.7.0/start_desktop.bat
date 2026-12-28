@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo No se encontro el entorno virtual. Ejecuta primero los comandos de instalacion del README.md.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" desktop_app.py
pause
