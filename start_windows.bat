@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Crear entorno primero: py -3.11 -m venv .venv
  echo Luego: .venv\Scripts\python.exe -m pip install -r requirements.txt
  pause
  exit /b 1
)
.venv\Scripts\python.exe manage.py serve
pause
