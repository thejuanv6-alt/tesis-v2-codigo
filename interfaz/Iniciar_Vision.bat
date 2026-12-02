@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
 echo Ejecuta primero Instalar_Vision_GTX1050.ps1.
 pause
 exit /b 1
)
"%PY%" "%~dp0main.py"
if errorlevel 1 pause
