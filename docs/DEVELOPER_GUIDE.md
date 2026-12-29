# Mobile Data Backup Pro — Developer Guide

## 1. Repository Layout
- `desktop/main.py`, `desktop/app.py`, `desktop/config.py`: Application bootstrap and configuration.
- `desktop/core/`: Core engines (`adb_engine.py`, `mtp_engine.py`, `companion_client.py`, `backup_manager.py`, `restore_manager.py`, `crypto.py`, `storage.py`, `verifier.py`, `database.py`, `report_generator.py`, `errors.py`).
- `desktop/services/`, `desktop/database/`, `desktop/ui/`, `desktop/utils/`: Clean modular layers.
- `android_companion/`: Native Kotlin Android Studio / Gradle project (`minSdk = 26`, `targetSdk = 35`).
- `tests/`: Automated `pytest` suite.
- `installer/`: PyInstaller `version_info.txt`, `windows_installer.iss` (Inno Setup), and `assets/app_icon.ico`.

## 2. Companion TCP Protocol (ADB Forward `127.0.0.1:29876`)
Requests and responses are newline-delimited JSON objects:
- `PING` → `{ok, version, authorized}`
- `GET_CONSENT_STATUS` → `{ok, authorized, operator, categories}`
- `EXTRACT_DEVICE_INFO`, `EXTRACT_CONTACTS`, `EXTRACT_CALL_LOGS`, `EXTRACT_SMS`, `EXTRACT_CALENDAR`, `EXTRACT_INSTALLED_APPS`, `EXTRACT_SAF_FILES`
- `RESTORE_CONTACTS`, `RESTORE_CALENDAR`

## 3. Android OS Limitations & Supported Alternatives
- **SMS & Call Logs Restore:** Android restricts third-party writes to `Telephony.Sms` and `CallLog` unless the app holds the Default SMS/Dialer role. `RestoreManager` exports verified JSON archives to `/sdcard/Download/MobileDataBackupPro_Restore/` for user-controlled import.
- **Private App Data & WhatsApp Databases:** Non-rooted devices enforce app-sandbox isolation (`/data/data/`). The app never attempts to bypass sandboxes or E2E encryption; it backs up user-accessible WhatsApp media (`/sdcard/Android/media/com.whatsapp/WhatsApp/Media`) and user-installed APKs where permitted.

## 4. Running Tests & Building
```bash
pytest -v
cd android_companion && gradle assembleDebug --no-daemon
```
