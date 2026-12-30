# Mobile Data Backup Pro — Automated Windows x64 Build Script
$ErrorActionPreference = "Stop"

Write-Host "=== Mobile Data Backup Pro — Build Automation ===" -ForegroundColor Cyan

# 1. Validate Git repository
git rev-parse --is-inside-work-tree | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Current directory is not a valid Git repository."
}
Write-Host "[1/10] Git repository validated." -ForegroundColor Green

# 2. Validate Python installation
$pyVer = python --version 2>&1
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.12+ is required but was not found on PATH."
}
Write-Host "[2/10] Python validated: $pyVer" -ForegroundColor Green

# 3. Create virtual environment
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
.\.venv\Scripts\Activate.ps1
Write-Host "[3/10] Virtual environment active." -ForegroundColor Green

# 4. Install requirements
python -m pip install --upgrade pip
pip install -r requirements-build.txt
Write-Host "[4/10] Build requirements installed." -ForegroundColor Green

# Download Windows Android SDK Platform Tools if not already present
if (-not (Test-Path "platform-tools\adb.exe")) {
    Write-Host "Downloading Android SDK Platform Tools (Windows)..." -ForegroundColor Yellow
    $ptZip = "platform-tools-latest-windows.zip"
    Invoke-WebRequest -Uri "https://dl.google.com/android/repository/platform-tools-latest-windows.zip" -OutFile $ptZip
    Expand-Archive -Path $ptZip -DestinationPath "." -Force
    Remove-Item $ptZip
}

# 5. Run automated tests
pytest -v
if ($LASTEXITCODE -ne 0) {
    throw "Automated pytest suite failed."
}
Write-Host "[5/10] Automated tests passed." -ForegroundColor Green

# 6. Build application using PyInstaller (--onedir)
pyinstaller --clean --noconfirm MobileDataBackupPro.spec
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}
Write-Host "[6/10] PyInstaller build complete." -ForegroundColor Green

# 7. Verify executable exists & passes smoke test
$exePath = "dist\MobileDataBackupPro\MobileDataBackupPro.exe"
if (-not (Test-Path $exePath)) {
    throw "Expected executable not found at $exePath"
}
$env:QT_QPA_PLATFORM = "offscreen"
$p = Start-Process -FilePath $exePath -ArgumentList "--smoke-test" -Wait -PassThru
if ($p.ExitCode -ne 0) {
    throw "Packaged executable smoke test failed with exit code $($p.ExitCode)"
}
Write-Host "[7/10] Executable verified: $exePath" -ForegroundColor Green

# 8. Compile Inno Setup installer
New-Item -ItemType Directory -Force -Path "dist\installer" | Out-Null
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) {
    throw "Inno Setup 6 compiler not found at $iscc"
}
& $iscc "installer\setup.iss"
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup compilation failed."
}
Write-Host "[8/10] Inno Setup installer compiled." -ForegroundColor Green

# 9 & 10. Generate SHA-256 checksum & verify final installer in dist/installer/
$installerPath = "dist\installer\MobileDataBackupPro_Setup.exe"
if (-not (Test-Path $installerPath)) {
    throw "Final installer not found at $installerPath"
}
$hash = (Get-FileHash -Path $installerPath -Algorithm SHA256).Hash
"$hash  MobileDataBackupPro_Setup.exe" | Out-File -FilePath "$installerPath.sha256" -Encoding ascii
Write-Host "[9-10/10] Final installer & SHA-256 saved in dist\installer\:" -ForegroundColor Green
Write-Host "  Installer : $installerPath"
Write-Host "  SHA-256   : $hash"
