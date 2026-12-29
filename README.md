# Mobile Data Backup Pro

A secure, production-oriented Windows desktop application and Kotlin Android Companion App for creating, verifying, and restoring authorized USB backups from Android smartphones.

## Key Capabilities

- **Multi-Channel Authorized Extraction**
  - **ADB (Android Debug Bridge):** Device diagnostics, `/sdcard/DCIM`, `Pictures`, `Movies`, `Documents`, `Download`, third-party APK extraction, and authorized system settings.
  - **MTP / Windows Portable Devices (WPD):** PowerShell Shell COM bridge for accessing user media and documents when USB File Transfer (MTP) is active.
  - **Android Companion App (Kotlin):** Connects over `adb forward` (`127.0.0.1:29876`) with explicit user consent and runtime Android permissions to extract and restore Contacts, Call Logs, SMS, Calendar Events, and Installed Apps.
- **Zero-Trust Encrypted Vault Storage**
  - Chunked **AES-256-GCM** streaming encryption with **PBKDF2-HMAC-SHA256** (310,000 iterations), per-chunk AAD & nonces, key-check verification tokens, and SHA-256 signed `manifest.json`.
- **Consent & Audit Trail**
  - Explicit operator consent dialog before every backup, persisted in both the encrypted vault (`audit/consent_record.json`) and local SQLite catalog (`mdb_pro.sqlite3`).
- **Cryptographic Verification & Selective Restore**
  - Full manifest SHA-256 + per-file/per-chunk AES-GCM tag verification, local decrypted export, and selective restore back to Android.
- **Audit-Ready Reports**
  - Export detailed backup and verification reports in **PDF**, **HTML**, and **JSON**.

## Project Structure

- `desktop/` — Python 3.12 + PySide6 Windows Desktop Application
- `android_companion/` — Native Kotlin Android Companion Application (Gradle)
- `tests/` — Automated `pytest` suite covering cryptography, storage, verification, reporting, and end-to-end backup/restore
- `mobile_backup_pro.spec` & `build_windows.ps1` — Windows `.exe` packaging via PyInstaller

## Quick Start (Development)

```bash
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
python -m desktop.main
```

## Building the Android Companion APK

```bash
cd android_companion
gradle assembleDebug
```

## Building for Windows (`MobileDataBackupPro.exe`)

Run `.\build_windows.ps1` on Windows PowerShell.
