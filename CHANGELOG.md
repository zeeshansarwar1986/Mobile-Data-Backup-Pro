# Changelog

All notable changes to **Mobile Data Backup Pro** are documented in this file.

## [1.0.0] - 2026-12-29

### Added
- **Windows Desktop Application (Python 3.12 + PySide6):** Modern Dark + Light QSS design system, 20-item fixed sidebar, 6-KPI Dashboard with custom `QPainter` charts, and `FirstRunWizard`.
- **USB / ADB / MTP Device Engine:** Controlled ADB wrapper (`devices -l`, `get-state`, `getprop`, `df`, `pull`, `push`, `install`), Windows WPD/MTP bridge, masked serials, and multi-OEM support.
- **Smart Backup Engine:** Full, Selective, and Incremental backups, SHA-256 deduplication, Pause/Resume/Cancel, automatic retries, and real-time speed/ETA telemetry.
- **Android Companion App (Kotlin + Jetpack):** Room Database, Storage Access Framework (`OpenDocumentTree`), WorkManager, ContactsProvider (photos & groups), TelephonyProvider (SMS & Call Logs), and Installed Apps over `adb forward` port `29876`.
- **Security & Storage:** Chunked AES-256-GCM encryption, PBKDF2-HMAC-SHA256 (310,000 iterations), SHA-256 signed JSON manifests, portable `.mdbp` encrypted archives, and 12-table SQLite database with migrations and foreign keys.
- **Restore Center & Reports:** File preview, selective restore, overwrite confirmation, post-restore SHA-256 verification, and 7-section PDF/CSV/JSON/HTML reports.
- **Windows x64 Installer:** PyInstaller `--onedir` spec (`MobileDataBackupPro.spec`), Inno Setup (`installer/setup.iss`), PowerShell build pipeline (`build.ps1`), and GitHub Actions Release workflow.
