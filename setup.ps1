#Requires -Version 5.1
# TARABUT TECH Attendance - Windows native installer (no Docker, no pre-installed software).
# Downloads a private copy of Python (embeddable) into .\python, installs the packages,
# creates .env.windows + SQLite database in .\data, the first admin user and a desktop shortcut.
# Internet is needed only the first time - or never with -Offline (bundled python_emb.zip + bundled_wheels\,
# as shipped inside TARABUT_TECH_Setup.exe). Safe to run again (it skips finished steps).
# Console messages are English on purpose (Windows PowerShell 5.1 encoding).

param(
    [string]$Port = "8000",
    [switch]$NoLaunch,
    [switch]$Offline
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # much faster Invoke-WebRequest on PS 5.1
$env:PYTHONUTF8 = "1"                       # Arabic text in console output/logs
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root = $PSScriptRoot
Set-Location $Root

$PY_VER   = "3.11.9"
$PY_URL   = "https://www.python.org/ftp/python/$PY_VER/python-$PY_VER-embed-amd64.zip"
$PIP_URL  = "https://bootstrap.pypa.io/get-pip.py"
$PY_DIR   = Join-Path $Root "python"
$PY_EXE   = Join-Path $PY_DIR "python.exe"
$BACKEND  = Join-Path $Root "backend"
$DATA_DIR = Join-Path $Root "data"
$LOG_DIR  = Join-Path $Root "logs"
$ENV_FILE = Join-Path $Root ".env.windows"
$REQ      = Join-Path $BACKEND "requirements_windows.txt"
$SETTINGS = "config.settings.windows"
$WHEELS   = Join-Path $Root "bundled_wheels"
$EMB_ZIP  = Join-Path $Root "python_emb.zip"

New-Item -ItemType Directory -Force -Path $LOG_DIR | Out-Null
try { Start-Transcript -Path (Join-Path $LOG_DIR "setup.log") -Append | Out-Null } catch {}

function Step($n, $msg) { Write-Host "`n[$n/9] $msg" -ForegroundColor Cyan }
function OK($msg)       { Write-Host "   OK  $msg" -ForegroundColor Green }
function Warn($msg)     { Write-Host "   !!  $msg" -ForegroundColor Yellow }
function Fail($msg)     { Write-Host "   ERROR  $msg" -ForegroundColor Red; try { Stop-Transcript | Out-Null } catch {}; exit 1 }

function Download($url, $dest) {
    for ($i = 1; $i -le 3; $i++) {
        try { Invoke-WebRequest -Uri $url -OutFile $dest -UseBasicParsing; return }
        catch { Warn "Download attempt $i failed: $($_.Exception.Message)"; Start-Sleep -Seconds 3 }
    }
    Fail "Could not download $url . Check the internet connection and run setup.bat again."
}

# Run python with arguments; stop on failure. (Do NOT name the parameter $args - it is reserved.)
function Py([string[]]$PyArgs, [string]$WorkDir = $BACKEND) {
    Push-Location $WorkDir
    try {
        & $PY_EXE @PyArgs
        if ($LASTEXITCODE -ne 0) { Fail "Command failed (exit $LASTEXITCODE): python $($PyArgs -join ' ')" }
    } finally { Pop-Location }
}

if (-not [Environment]::Is64BitOperatingSystem) { Fail "64-bit Windows is required." }
if (-not (Test-Path (Join-Path $BACKEND "manage.py"))) { Fail "Run setup.bat from the program folder (backend\manage.py not found)." }
if ($Offline -and -not (Test-Path $WHEELS)) { Fail "Offline mode: folder bundled_wheels not found next to setup.ps1." }
if ($Offline) { Write-Host "Offline installation (no internet needed)." -ForegroundColor White }
if (-not (Test-Path (Join-Path $Root "frontend\dist\index.html"))) { Warn "frontend\dist is missing - the web interface will not load (API only)." }

# 1 - folders
Step 1 "Creating folders"
foreach ($d in @($DATA_DIR, (Join-Path $BACKEND "media\tmp_uploads"), (Join-Path $BACKEND "staticfiles"), (Join-Path $Root "backups"))) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}
OK "folders ready"

# 2 - private Python
Step 2 "Python $PY_VER (embeddable, ~11 MB)"
if (-not (Test-Path $PY_EXE)) {
    if (Test-Path $EMB_ZIP) {
        Expand-Archive -Path $EMB_ZIP -DestinationPath $PY_DIR -Force   # bundled copy (kept for re-install)
    } elseif ($Offline) {
        Fail "Offline mode: python_emb.zip not found."
    } else {
        $zip = Join-Path $Root "python_embed.zip"
        Download $PY_URL $zip
        Expand-Archive -Path $zip -DestinationPath $PY_DIR -Force
        Remove-Item $zip -ErrorAction SilentlyContinue
    }
}
if (-not (Test-Path $PY_EXE)) { Fail "python.exe was not extracted to $PY_DIR" }
# enable site-packages and make backend importable (._pth disables the default sys.path rules)
$pth = Get-ChildItem $PY_DIR -Filter "python3*._pth" | Select-Object -First 1
if ($pth) {
    $lines = Get-Content $pth.FullName | Where-Object { $_ -ne "#import site" -and $_ -ne "import site" -and $_ -ne "..\backend" }
    $lines += "..\backend"
    $lines += "import site"
    [IO.File]::WriteAllLines($pth.FullName, $lines)
}
OK "Python ready: $PY_EXE"

# 3 - pip
Step 3 "pip"
$ErrorActionPreference = "Continue"   # PS 5.1: redirected native stderr would otherwise abort the script
& $PY_EXE -m pip --version *> $null
$pipCode = $LASTEXITCODE
$ErrorActionPreference = "Stop"
if ($pipCode -ne 0 -and $Offline) {
    # pip runs from its wheel file (zip import) and installs itself from bundled_wheels.
    # Started through runpy because pip refuses to modify itself when argv[0] is "pip" on Windows.
    $pipWhl = Get-ChildItem $WHEELS -Filter "pip-*.whl" | Select-Object -First 1
    if (-not $pipWhl) { Fail "Offline mode: pip wheel missing in bundled_wheels." }
    $boot = "import sys,runpy;sys.path.insert(0,sys.argv.pop(1));sys.argv[0]='pip-bootstrap';runpy.run_module('pip',run_name='__main__',alter_sys=True)"
    Py @("-c", $boot, $pipWhl.FullName, "install", "--no-index", "--find-links", $WHEELS, "--no-warn-script-location", "-q", "pip") $Root
} elseif ($pipCode -ne 0) {
    $gp = Join-Path $Root "get-pip.py"
    Download $PIP_URL $gp
    Py @($gp, "--no-warn-script-location") $Root
    Remove-Item $gp -ErrorAction SilentlyContinue
}
OK "pip ready"

# 4 - packages
Step 4 "Installing Python packages (first time: 3-10 minutes)"
if (-not (Test-Path $REQ)) { Fail "Missing $REQ" }
$pipBase = @("-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", "-q")
if ($Offline) { $pipBase += @("--no-index", "--find-links", $WHEELS) }
Py ($pipBase + @("setuptools", "wheel")) $Root
Py ($pipBase + @("-r", $REQ)) $Root
OK "packages installed"

# 5 - settings file
Step 5 "Settings file (.env.windows)"
if (-not (Test-Path $ENV_FILE)) {
    $bytes = New-Object byte[] 48
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $secret = [Convert]::ToBase64String($bytes) -replace '[+/=]', 'x'
    $dbPath = (Join-Path $DATA_DIR "attendance.db") -replace '\\', '/'
    $envText = @(
        "# TARABUT TECH - Windows settings (generated by setup.ps1). Keep this file private.",
        "SECRET_KEY=$secret",
        "DEBUG=False",
        "PORT=$Port",
        "DATABASE_URL=sqlite:///$dbPath",
        "TIME_ZONE=Africa/Cairo",
        "# Add LAN addresses if needed, e.g. CSRF_TRUSTED_ORIGINS=http://192.168.1.10:$Port",
        "CSRF_TRUSTED_ORIGINS=",
        "# Optional WhatsApp notifications:",
        "WHATSAPP_API_TOKEN=",
        "WHATSAPP_PHONE_NUMBER_ID="
    )
    [IO.File]::WriteAllLines($ENV_FILE, $envText)   # UTF-8 without BOM
    OK ".env.windows created with a random SECRET_KEY"
} else { OK ".env.windows already exists - kept" }

# 6 - database + static files
Step 6 "Database (SQLite) and static files"
$env:DJANGO_SETTINGS_MODULE = $SETTINGS
Py @("manage.py", "migrate", "--noinput")
Py @("manage.py", "collectstatic", "--noinput", "-v", "0")
OK "database ready: $DATA_DIR\attendance.db"

# 7 - first admin
Step 7 "Administrator account"
$ErrorActionPreference = "Continue"
& $PY_EXE -c "import os,django;os.chdir(r'$BACKEND');django.setup();from django.contrib.auth import get_user_model as g;raise SystemExit(0 if g().objects.filter(is_superuser=True).exists() else 3)" 2>$null
$adminCode = $LASTEXITCODE
$ErrorActionPreference = "Stop"
if ($adminCode -ne 0) {
    Write-Host "   Create the first administrator. Suggested username: admin (email optional, then password twice):" -ForegroundColor White
    Push-Location $BACKEND
    & $PY_EXE manage.py createsuperuser
    Pop-Location
    if ($LASTEXITCODE -ne 0) { Warn "Admin not created. Later run: python\python.exe backend\manage.py createsuperuser" }
} else { OK "an administrator already exists" }

# 8 - firewall (so other PCs on the LAN can open the system)
Step 8 "Windows Firewall rule for port $Port"
try {
    $ErrorActionPreference = "Continue"
    $exists = netsh advfirewall firewall show rule name="TARABUT Attendance $Port" 2>$null | Select-String "TARABUT"
    if (-not $exists) {
        netsh advfirewall firewall add rule name="TARABUT Attendance $Port" dir=in action=allow protocol=TCP localport=$Port | Out-Null
        if ($LASTEXITCODE -eq 0) { OK "port $Port opened" } else { throw "netsh failed" }
    } else { OK "rule already exists" }
    $ErrorActionPreference = "Stop"
} catch { $ErrorActionPreference = "Stop"; Warn "Could not add the firewall rule (needs 'Run as administrator'). Only this PC can open the system until port $Port is allowed." }

# 9 - desktop + Start Menu shortcuts (with the TARABUT icon)
Step 9 "Desktop + Start Menu shortcuts"
try {
    $wsh = New-Object -ComObject WScript.Shell
    $icon = Join-Path $Root "tarabut.ico"
    $targets = @(
        (Join-Path ([Environment]::GetFolderPath("Desktop")) "TARABUT Attendance.lnk"),
        (Join-Path ([Environment]::GetFolderPath("Programs")) "TARABUT Attendance.lnk")
    )
    foreach ($path in $targets) {
        $lnk = $wsh.CreateShortcut($path)
        $lnk.TargetPath = Join-Path $Root "start.bat"
        $lnk.WorkingDirectory = $Root
        $lnk.Description = "TARABUT TECH Attendance System"
        if (Test-Path $icon) { $lnk.IconLocation = "$icon,0" } else { Warn "tarabut.ico not found - default icon used" }
        $lnk.Save()
    }
    OK "shortcuts 'TARABUT Attendance' created on the desktop and in the Start Menu"
} catch { Warn "Could not create the shortcut: $($_.Exception.Message)" }

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Installation finished." -ForegroundColor Green
Write-Host "  Start:  desktop shortcut 'TARABUT Attendance'  or  start.bat" -ForegroundColor Green
Write-Host "  Open:   http://localhost:$Port/" -ForegroundColor Green
Write-Host "  Stop:   close the server window or run stop.bat" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
try { Stop-Transcript | Out-Null } catch {}

if (-not $NoLaunch) { Start-Process -FilePath (Join-Path $Root "start.bat") -WorkingDirectory $Root }
exit 0
