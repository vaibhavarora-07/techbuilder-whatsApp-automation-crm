@echo off
setlocal EnableExtensions
title TechBuilder CRM - one-time setup
cd /d "%~dp0"

echo.
echo  ==========================================================
echo    TechBuilder CRM - one-time setup
echo    Installs Python / Node.js if missing, then sets up the
echo    backend (local SQLite database) and the CRM website.
echo  ==========================================================
echo.

where winget >nul 2>&1
if errorlevel 1 (
  echo [!] winget was not found. Install "App Installer" from the Microsoft Store, then run this again.
  goto :fail
)

rem ---------------------------------------------------------------- Python
call :find_python
if not defined PY (
  echo [1/6] Installing Python 3.12 ...
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
  call :find_python
)
if not defined PY (
  echo [!] Python install did not finish. Close this window, open a new one and run setup.bat again.
  goto :fail
)
echo [1/6] Python found: %PY%

rem ---------------------------------------------------------------- Node.js
where node >nul 2>&1
if errorlevel 1 if exist "%ProgramFiles%\nodejs\node.exe" set "PATH=%ProgramFiles%\nodejs;%PATH%"
where node >nul 2>&1
if errorlevel 1 (
  echo [2/6] Installing Node.js LTS - Windows may ask for permission ...
  winget install -e --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements
  set "PATH=%ProgramFiles%\nodejs;%PATH%"
)
where node >nul 2>&1
if errorlevel 1 (
  echo [!] Node.js install did not finish. Close this window, open a new one and run setup.bat again.
  goto :fail
)
for /f "delims=" %%v in ('node --version') do echo [2/6] Node.js found: %%v

rem ---------------------------------------------------------------- Backend
cd /d "%~dp0backend"
rem Rebuild the virtual environment if it is missing or its pip is broken.
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m pip --version >nul 2>&1 || (
    echo [3/6] Repairing the Python environment ...
    rmdir /s /q .venv
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo [3/6] Creating Python virtual environment ...
  "%PY%" -m venv .venv || goto :fail
)
echo [3/6] Installing backend packages - takes a few minutes the first time ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet --disable-pip-version-check && goto :deps_ok
echo [3/6] Retrying once - antivirus scans can briefly lock new files ...
timeout /t 5 /nobreak >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt --quiet --disable-pip-version-check || goto :fail
:deps_ok

echo [4/6] Preparing settings ...
".venv\Scripts\python.exe" scripts\init_env.py || goto :fail

echo [5/6] Creating database tables ...
".venv\Scripts\python.exe" -m alembic upgrade head || goto :fail

echo.
echo  Create your admin login for the CRM.
echo  The password is typed here by you and is not shown on screen.
echo  Use 10+ characters with upper and lower case letters and a number.
echo.
set /p "ADMIN_EMAIL=  Your email: "
set /p "ADMIN_NAME=  Your name: "
".venv\Scripts\python.exe" -m app.cli create-admin --email "%ADMIN_EMAIL%" --name "%ADMIN_NAME%"
if errorlevel 1 echo [!] Admin was not created. Run setup.bat again to retry - it skips finished steps.

rem ---------------------------------------------------------------- Frontend
cd /d "%~dp0frontend"
echo [6/6] Installing website packages ...
call npm install --no-fund --no-audit || goto :fail

echo.
echo  ==========================================================
echo    Setup complete.
echo    - Double-click start.bat to run the CRM.
echo    - To turn on the AI agent, open backend\.env in Notepad,
echo      paste your key after ANTHROPIC_API_KEY= and restart.
echo  ==========================================================
echo.
pause
exit /b 0

:find_python
set "PY="
for %%P in (
  "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
  "%ProgramFiles%\Python313\python.exe"
  "%ProgramFiles%\Python312\python.exe"
  "%ProgramFiles%\Python311\python.exe"
) do if not defined PY if exist "%%~P" set "PY=%%~P"
exit /b 0

:fail
echo.
echo  Setup stopped because of the error above.
pause
exit /b 1
