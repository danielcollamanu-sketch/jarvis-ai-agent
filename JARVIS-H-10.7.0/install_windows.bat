@echo off
setlocal
cd /d "%~dp0"
if not exist ".env" (
  if exist ".env.example" copy ".env.example" ".env" >nul
)
where py >nul 2>nul
if errorlevel 1 (
  echo No se encontro Python Launcher. Instala Python 3.11 o superior.
  pause
  exit /b 1
)
py -3.11 --version
if errorlevel 1 (
  echo Se requiere Python 3.11. Instala esa version y vuelve a ejecutar este archivo.
  pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" py -3.11 -m venv .venv
".venv\Scripts\python.exe" -m pip install --upgrade pip
if exist "requirements-6.lock" (
  ".venv\Scripts\python.exe" -m pip install --require-hashes -r requirements-6.lock
) else (
  echo AVISO: No existe requirements-6.lock. Se instalara desde rangos de version, sin hashes fijados.
  echo Para generar el lock reproducible ejecuta: python -m pip install pip-tools
  echo y luego: python tools\compile_lockfile.py
  ".venv\Scripts\python.exe" -m pip install -r requirements-6.txt
)
if errorlevel 1 (
  echo Hubo un error instalando dependencias. Revisa tu conexion y vuelve a intentarlo.
  pause
  exit /b 1
)
echo.
echo Instalacion base completada.
echo Instala Ollama y descarga los modelos descritos en README.md.
echo.
choice /c SN /m "Instalar ahora los extras Office (Word, Excel, PowerPoint, PDF)"
if errorlevel 2 goto skip_office
".venv\Scripts\python.exe" -m pip install -r requirements-office.txt
if errorlevel 1 goto optional_error
:skip_office
choice /c SN /m "Instalar ahora los extras de voz local (Whisper, Piper, microfono)"
if errorlevel 2 goto skip_voice
".venv\Scripts\python.exe" -m pip install -r requirements-voice-local.txt
if errorlevel 1 goto optional_error
:skip_voice
choice /c SN /m "Instalar ahora la bandeja del sistema y extras de escritorio"
if errorlevel 2 goto skip_desktop
".venv\Scripts\python.exe" -m pip install -r requirements-desktop.txt
if errorlevel 1 goto optional_error
:skip_desktop
echo.
echo Capacidades opcionales:
echo - Multimedia: instala FFmpeg y ffprobe y anadelos al PATH.
echo - Voz en segundo plano: habilita background_voice.enabled solo despues de probar microfono y modelos.
echo - PC Control: revisa la allowlist en config/config.yaml; empieza desactivado.
pause
exit /b 0
:optional_error
echo No se pudo instalar un extra opcional. La instalacion base sigue disponible; revisa conexion y dependencias.
pause
exit /b 1
