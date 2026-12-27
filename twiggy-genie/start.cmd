@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || python -m venv .venv || goto error
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto error
echo Open http://127.0.0.1:8000 in your browser
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
exit /b
:error
echo Setup failed. Check Python 3.12 and internet access.
pause
exit /b 1
