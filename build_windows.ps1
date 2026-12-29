# Windows PowerShell Build Script for Mobile Data Backup Pro
$ErrorActionPreference = "Stop"

Write-Host "=== Mobile Data Backup Pro — Windows Build ===" -ForegroundColor Cyan
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt

Write-Host "Running pytest suite..." -ForegroundColor Yellow
pytest

Write-Host "Building MobileDataBackupPro.exe via PyInstaller..." -ForegroundColor Yellow
pyinstaller --clean --noconfirm mobile_backup_pro.spec

Write-Host "Build complete: dist\MobileDataBackupPro.exe" -ForegroundColor Green
