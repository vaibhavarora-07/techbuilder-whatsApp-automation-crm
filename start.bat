@echo off
setlocal
cd /d "%~dp0"
if not exist "backend\.venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"

start "TechBuilder API (keep open)" /D "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --reload --reload-dir app --port 8000"
start "TechBuilder CRM website (keep open)" /D "%~dp0frontend" cmd /k "npm run dev"

echo Starting the CRM... your browser opens in a few seconds.
timeout /t 8 /nobreak >nul
start "" http://localhost:5173
