@echo off
REM Start TARABUT TECH Attendance server (http://localhost:8000)
cd /d "%~dp0"
if not exist "%~dp0python\python.exe" (
  echo Python is not installed yet. Run setup.bat first.
  pause
  exit /b 1
)
set "DJANGO_SETTINGS_MODULE=config.settings.windows"
set "PYTHONUTF8=1"
set "PORT=8000"
for /f "usebackq tokens=1,* delims==" %%a in (`findstr /b /c:"PORT=" "%~dp0.env.windows" 2^>nul`) do set "PORT=%%b"
start "" /min cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:%PORT%/"
title TARABUT Attendance Server
"%~dp0python\python.exe" "%~dp0backend\run_windows.py"
