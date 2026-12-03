#Requires -Version 5.1
# TARABUT TECH Attendance - OFFLINE installer (no internet at all).
# Same steps as setup.ps1, but Python comes from python_emb.zip and every package from bundled_wheels\
# (pip install --no-index --find-links=bundled_wheels). Used by TARABUT_TECH_Setup.exe / setup.bat.
param(
    [string]$Port = "8000",
    [switch]$NoLaunch
)
& (Join-Path $PSScriptRoot "setup.ps1") -Offline -Port $Port -NoLaunch:$NoLaunch
exit $LASTEXITCODE
