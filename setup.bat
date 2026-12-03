@echo off
REM TARABUT TECH Attendance - one-click Windows installer (no Docker, nothing to pre-install)
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" %*
if errorlevel 1 (
  echo.
  echo Setup FAILED. See the message above and logs\setup.log
  pause
  exit /b 1
)
pause
