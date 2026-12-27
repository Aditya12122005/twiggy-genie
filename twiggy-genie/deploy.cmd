@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || python -m venv .venv || goto end
)
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto end
.venv\Scripts\python.exe deploy.py
:end
pause
