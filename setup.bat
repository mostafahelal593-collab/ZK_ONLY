@echo off
setlocal EnableExtensions
REM TARABUT TECH Attendance - Windows installer (no Docker, nothing to pre-install).
REM  * Run by TARABUT_TECH_Setup.exe from a temporary folder (marker file .sfx_bundle):
REM    copies the program to %TARABUT_DIR% (default C:\TARABUT_Attendance) and installs there.
REM  * Run from an extracted folder: installs in place. Offline when bundled_wheels\ exists, otherwise online.
cd /d "%~dp0"
set "SRC=%~dp0"
if "%SRC:~-1%"=="\" set "SRC=%SRC:~0,-1%"

if not exist "%SRC%\.sfx_bundle" goto :install
if not defined TARABUT_DIR set "TARABUT_DIR=%SystemDrive%\TARABUT_Attendance"
echo.
echo Installing TARABUT TECH Attendance to %TARABUT_DIR%
echo (your data, settings and logs in that folder are kept)
if not exist "%TARABUT_DIR%" mkdir "%TARABUT_DIR%"
if not exist "%TARABUT_DIR%" goto :copyfail
if exist "%TARABUT_DIR%\stop.bat" call "%TARABUT_DIR%\stop.bat" >nul 2>&1
robocopy "%SRC%" "%TARABUT_DIR%" /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XF .sfx_bundle >nul
if errorlevel 8 goto :copyfail
call "%TARABUT_DIR%\setup.bat" %*
exit /b %errorlevel%

:install
if exist "%~dp0python\python.exe" goto :run
if not exist "%~dp0python_emb.zip" goto :run
echo Extracting the bundled Python ...
if not exist "%~dp0python" mkdir "%~dp0python"
tar -xf "%~dp0python_emb.zip" -C "%~dp0python" >nul 2>&1
set "EMBZIP=%~dp0python_emb.zip"
set "EMBDIR=%~dp0python"
if not exist "%~dp0python\python.exe" powershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath $env:EMBZIP -DestinationPath $env:EMBDIR -Force"
:run
set "PS1=setup.ps1"
if exist "%~dp0bundled_wheels\" if exist "%~dp0setup_offline.ps1" set "PS1=setup_offline.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0%PS1%" %*
if errorlevel 1 goto :failed
pause
exit /b 0

:failed
echo.
echo Setup FAILED. See the message above and logs\setup.log
pause
exit /b 1

:copyfail
echo.
echo Could not copy the program to "%TARABUT_DIR%".
echo Run TARABUT_TECH_Setup.exe as administrator, or set TARABUT_DIR to another folder.
pause
exit /b 1
