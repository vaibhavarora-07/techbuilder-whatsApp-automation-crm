@echo off
setlocal
title TechBuilder CRM - create admin login
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
echo.
echo  Create (or reset) an admin login for the CRM.
echo  Password: 10+ characters with upper and lower case letters and a number.
echo.
:again
set /p "ADMIN_EMAIL=  Your email: "
set /p "ADMIN_NAME=  Your name: "
".venv\Scripts\python.exe" -m app.cli create-admin --email "%ADMIN_EMAIL%" --name "%ADMIN_NAME%"
if errorlevel 1 (
  echo.
  echo  That didn't work - let's try again.
  echo.
  goto again
)
echo.
echo  Done. Double-click start.bat and sign in at http://localhost:5173
echo.
pause
