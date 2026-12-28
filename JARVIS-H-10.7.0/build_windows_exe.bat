@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo No se encontro .venv. Ejecuta primero install_windows.bat.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip show pyinstaller >nul 2>&1
if errorlevel 1 (
  echo Instalando PyInstaller en el entorno virtual...
  ".venv\Scripts\python.exe" -m pip install "pyinstaller>=6.0,<7"
  if errorlevel 1 exit /b 1
)
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --name JARVIS-H --icon "assets\jarvis_h_icon.ico" --add-data "frontend;frontend" --add-data "config;config" --add-data "assets;assets" --add-data "core;core" --add-data "engine;engine" --add-data "backend;backend" --add-data "tools;tools" --add-data "voice;voice" desktop_app.py
if errorlevel 1 (
  echo La compilacion fallo. Revisa el error anterior.
  pause
  exit /b 1
)
echo Ejecutable creado en dist\JARVIS-H\JARVIS-H.exe
pause
