@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ============================================================
echo   TARABUT TECH - Attendance System Setup (Windows)
echo ============================================================
echo.

cd /d "%~dp0"

:: 1) Check Docker Desktop
where docker >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Docker Desktop is not installed.
    echo Please install Docker Desktop from: https://www.docker.com/products/docker-desktop/
    echo Then run this script again.
    pause
    exit /b 1
)

docker info >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Docker Desktop is not running.
    echo Please start Docker Desktop and wait until it is ready, then run this script again.
    pause
    exit /b 1
)

echo [1/5] Docker Desktop is running.

:: 2) Ask for Domain or Server IP
set "DOMAIN=localhost"
set /p "INPUT_DOMAIN=Enter Domain or Server IP [default: localhost]: "
if not "%INPUT_DOMAIN%"=="" set "DOMAIN=%INPUT_DOMAIN%"

:: 3) Generate .env if it does not exist
echo [2/5] Preparing .env file for: %DOMAIN%
if exist ".env" (
    echo   - .env already exists, keeping current file.
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -Command ^
      "$bytes1 = New-Object byte[] 48; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes1); $secret = [Convert]::ToBase64String($bytes1) -replace '\+','-' -replace '/','_' -replace '=','';" ^
      "$bytes2 = New-Object byte[] 24; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes2); $dbpass = [Convert]::ToBase64String($bytes2) -replace '\+','-' -replace '/','_' -replace '=','';" ^
      "$domain = '%DOMAIN%';" ^
      "$lines = Get-Content -Path '.env.production.example' -Encoding UTF8;" ^
      "$out = foreach ($l in $lines) {" ^
      "  if ($l -like 'SECRET_KEY=*') { 'SECRET_KEY=' + $secret }" ^
      "  elseif ($l -like 'DB_PASSWORD=*') { 'DB_PASSWORD=' + $dbpass }" ^
      "  elseif ($l -like 'ALLOWED_HOSTS=*') { 'ALLOWED_HOSTS=' + $domain + ',localhost,127.0.0.1' }" ^
      "  elseif ($l -like 'CSRF_TRUSTED_ORIGINS=*') { 'CSRF_TRUSTED_ORIGINS=https://' + $domain + ',http://' + $domain + ',http://localhost' }" ^
      "  elseif ($l -like 'CORS_ALLOWED_ORIGINS=*') { 'CORS_ALLOWED_ORIGINS=https://' + $domain + ',http://' + $domain + ',http://localhost' }" ^
      "  else { $l }" ^
      "};" ^
      "$out | Set-Content -Path '.env' -Encoding UTF8"
    if errorlevel 1 (
        echo [ERROR] Failed to generate .env file.
        pause
        exit /b 1
    )
    echo   - .env created with strong random secrets.
)

:: 4) Build and start containers
echo [3/5] Building and starting services (this may take a few minutes on first run)...
docker compose up -d --build
if errorlevel 1 (
    echo [ERROR] docker compose up failed. Check logs with: docker compose logs
    pause
    exit /b 1
)

:: 5) Run migrations & collectstatic
echo [4/5] Running database migrations and collectstatic...
timeout /t 10 /nobreak >nul
docker compose exec -T backend python manage.py migrate --noinput
docker compose exec -T backend python manage.py collectstatic --noinput

:: 6) Create superuser if needed
echo [5/5] Creating first admin account (skip with Ctrl+C if already created)...
docker compose exec backend python manage.py createsuperuser

echo.
echo ============================================================
echo   Setup Complete!
echo   - Web App:     http://%DOMAIN%/
echo   - Admin Panel: http://%DOMAIN%/admin/
echo   - API Docs:    http://%DOMAIN%/api/docs/
echo   To configure WhatsApp later, edit .env then run:
echo     docker compose up -d
echo ============================================================
start "" "http://%DOMAIN%/"
pause
