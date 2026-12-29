# Windows PowerShell Build & Installer Script for Mobile Data Backup Pro
$ErrorActionPreference = "Stop"

Write-Host "=== Mobile Data Backup Pro — Windows x64 Build & Installer ===" -ForegroundColor Cyan

if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

if (-not (Test-Path "platform-tools\adb.exe")) {
    Write-Host "Downloading Android Platform Tools for Windows..." -ForegroundColor Yellow
    $ptZip = "platform-tools-latest-windows.zip"
    Invoke-WebRequest -Uri "https://dl.google.com/android/repository/platform-tools-latest-windows.zip" -OutFile $ptZip
    Expand-Archive -Path $ptZip -DestinationPath "." -Force
    Remove-Item $ptZip
}

Write-Host "Running pytest suite..." -ForegroundColor Yellow
pytest -v

Write-Host "Building MobileDataBackupPro (--onedir) via PyInstaller..." -ForegroundColor Yellow
pyinstaller --clean --noconfirm mobile_backup_pro.spec

Write-Host "Testing packaged executable (--smoke-test)..." -ForegroundColor Yellow
$env:QT_QPA_PLATFORM = "offscreen"
& ".\dist\MobileDataBackupPro\MobileDataBackupPro.exe" --smoke-test
if ($LASTEXITCODE -ne 0) {
    throw "Packaged executable smoke test failed with exit code $LASTEXITCODE"
}

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) {
    Write-Host "Compiling Windows x64 Installer via Inno Setup..." -ForegroundColor Yellow
    & $iscc "installer\windows_installer.iss"
    Write-Host "Installer ready: dist\installer\MobileDataBackupPro_Setup.exe" -ForegroundColor Green
} else {
    Write-Host "Inno Setup 6 not found at $iscc. Portable x64 bundle ready in dist\MobileDataBackupPro\" -ForegroundColor Yellow
}
