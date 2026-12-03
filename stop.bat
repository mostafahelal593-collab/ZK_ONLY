@echo off
REM Stop TARABUT TECH Attendance server
cd /d "%~dp0"
set "PORT=8000"
for /f "usebackq tokens=1,* delims==" %%a in (`findstr /b /c:"PORT=" "%~dp0.env.windows" 2^>nul`) do set "PORT=%%b"
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%PORT% .*LISTENING"') do taskkill /F /PID %%p >nul 2>nul
echo Server stopped.
timeout /t 2 /nobreak >nul
