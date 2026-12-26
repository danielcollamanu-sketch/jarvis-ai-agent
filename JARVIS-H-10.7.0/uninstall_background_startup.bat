@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" background_service.py remove-startup
pause
