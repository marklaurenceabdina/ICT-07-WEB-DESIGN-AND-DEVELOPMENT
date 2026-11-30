@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
)

set "PY=%CD%\.venv\Scripts\python.exe"

if not exist ".env" (
  copy /Y ".env.example" ".env" >nul
)

"%PY%" -c "import django, rest_framework, environ, pymysql, reportlab" >nul 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r requirements.txt
)

cd backend
"%PY%" manage.py migrate
"%PY%" manage.py seed_demo
"%PY%" manage.py runserver 127.0.0.1:8000
endlocal
