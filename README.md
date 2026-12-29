# Mobile Data Backup Pro

A secure, production-oriented **Windows desktop application** (Python 3.12 + PySide6) and **Kotlin Android Companion App** for creating, verifying, and restoring authorized USB backups from Android smartphones.

---

## Application Screenshots

### Dashboard — KPIs, Encryption Coverage & Storage Usage
![Dashboard](docs/screenshots/preview_dashboard.png)

### Create Backup — Categories, AES-256-GCM Encryption & Live Telemetry
![Create Backup](docs/screenshots/preview_backup.png)

### Restore Center — Backup History, File Preview & Selective Restore
![Restore Center](docs/screenshots/preview_restore.png)

### Security Center — Encryption Status Indicator & Audit Trail
![Security Center](docs/screenshots/preview_security.png)

---

## Key Capabilities

- **Multi-Channel Authorized Extraction**
  - **ADB (Android Debug Bridge):** Controlled subprocess wrapper (`adb devices -l`, `get-state`, `getprop`, `df`, `pull`, `push`, `install`), `/sdcard/DCIM`, `Pictures`, `Movies`, `Documents`, `Download`, `Audio`/`Music`, accessible `WhatsApp Media`, and user-installed APKs.
  - **MTP / Windows Portable Devices (WPD):** PowerShell `Shell.Application` COM bridge on Windows (plus Linux GVFS fallback).
  - **Android Companion App (Kotlin + Jetpack):** Connects over `adb forward` (`127.0.0.1:29876`) using **Room Database**, **Storage Access Framework (SAF)**, **WorkManager**, **Contacts Provider** (with photos & groups), and **Telephony Provider** (where permitted).
- **Backup Engine Features**
  - Full, Selective, and Incremental backups, SHA-256 duplicate detection, Pause / Resume / Cancel, automatic retries on failed transfers, real-time speed (`MB/s`) and ETA telemetry, and desktop completion notifications.
- **Zero-Trust Security & Storage**
  - Chunked **AES-256-GCM** encryption with **PBKDF2-HMAC-SHA256** (310,000 iterations), SHA-256 signed JSON manifests, portable `.mdbp` encrypted backup archives, 12-table SQLite database (`PRAGMA foreign_keys = ON`, WAL mode, migrations), and zero raw key storage.
- **Audit-Ready Reports**
  - Export detailed 7-section reports in **PDF**, **CSV**, **JSON**, and **HTML**.

---

## Documentation

- [Installation Guide](docs/INSTALLATION_GUIDE.md)
- [Urdu User Manual (اردو صارف گائیڈ)](docs/USER_MANUAL_URDU.md)
- [Developer Guide](docs/DEVELOPER_GUIDE.md)
- [Architecture Overview](docs/ARCHITECTURE.md)

---

## Quick Start (Development)

```bash
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
python -m desktop.main
```

## Building the Android Companion APK

```bash
cd android_companion
gradle assembleDebug
```

## Building the Windows Installer (`MobileDataBackupPro_Setup.exe`)

Run `.\build_windows.ps1` in Windows PowerShell (uses PyInstaller + `installer/windows_installer.iss` Inno Setup for Windows 10/11 x64).
