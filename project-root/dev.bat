@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [dev] Creating virtual environment...
  py -3.13 -m venv .venv 2>nul
  if errorlevel 1 python -m venv .venv
)

set "PY=%CD%\.venv\Scripts\python.exe"

if not exist ".env" (
  echo [dev] Creating .env from .env.example...
  copy /Y ".env.example" ".env" >nul
  powershell -NoProfile -Command "$p='.env'; $c=Get-Content -Raw $p; if($c -match 'mysql://USER:PASSWORD@'){ $c=$c -replace 'mysql://USER:PASSWORD@','mysql://root:@'; Set-Content -NoNewline -Path $p -Value $c; Write-Host '[dev] Set default local MySQL credentials (root, empty password). Update .env if yours differ.' }"
)

echo [dev] Checking dependencies...
"%PY%" -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo [dev] Dependency install failed.
  exit /b 1
)

cd /d "%~dp0backend"

echo [dev] Applying migrations...
"%PY%" manage.py migrate --noinput
if errorlevel 1 exit /b 1

echo [dev] Seeding demo data...
"%PY%" manage.py seed_demo
if errorlevel 1 exit /b 1

echo [dev] Starting server at http://127.0.0.1:8000
"%PY%" manage.py runserver 127.0.0.1:8000
endlocal
