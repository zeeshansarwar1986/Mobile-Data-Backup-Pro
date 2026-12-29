# Mobile Data Backup Pro — Architecture Overview

## Layers

1. **Desktop UI (`desktop/ui/`)**: PySide6/Qt Dark+Light design system (`theme.py`), fixed 20-item sidebar (`main_window.py`), custom `QPainter` charts (`charts.py`), and background `QThread` workers.
2. **Services (`desktop/services/` & `desktop/core/`)**:
   - `adb_service.py`: Controlled ADB Platform Tools wrapper (`devices -l`, `get-state`, `getprop`, `df`, `pull`, `push`, `install`).
   - `mtp_service.py`: Windows WPD COM (`Shell.Application`) and Linux GVFS MTP bridge.
   - `backup_service.py`: Full, Selective, and Incremental backups with SHA-256 deduplication, pause/resume/cancel, retries, and real-time speed/ETA telemetry.
   - `restore_service.py`: Selective file/category restore with overwrite confirmation and post-restore SHA-256 verification.
   - `encryption_service.py`: Chunked AES-256-GCM encryption + PBKDF2-HMAC-SHA256 (310,000 iterations).
   - `integrity_service.py`: Manifest and per-file SHA-256 + AES-GCM tag verification.
   - `report_service.py`: PDF, CSV, JSON, and HTML audit report generation.
3. **Database (`desktop/database/`)**: 12-table SQLite schema (`PRAGMA foreign_keys = ON`, WAL mode, indexes, migrations, transactions).
4. **Android Companion (`android_companion/`)**: Native Kotlin + Jetpack app using Room Database, Storage Access Framework (SAF), ContactsProvider, TelephonyProvider, and WorkManager over `adb forward` TCP port `29876`.
