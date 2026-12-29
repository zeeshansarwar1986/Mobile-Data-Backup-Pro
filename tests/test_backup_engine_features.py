"""Tests for Section 6 Backup Engine features: incremental, deduplication, pause/resume, retry, telemetry."""

import threading
from pathlib import Path

from desktop.core.adb_engine import AdbError
from desktop.core.backup_manager import BackupManager, BackupProgress
from desktop.core.config import AppConfig
from desktop.core.models import ConsentRecord, DataCategory, DeviceInfo
from desktop.core.storage import VaultStorage


class FlakyAdb:
    """Simulates transient pull failure (retries), duplicate files, and incremental repeats."""

    def __init__(self, files: dict[str, bytes], fail_once_path: str | None = None) -> None:
        self.files = files
        self.fail_once_path = fail_once_path
        self.attempts: dict[str, int] = {}

    def is_available(self) -> bool:
        return True

    def forward_port(self, serial: str, local_port: int, remote_port: int) -> None:
        pass

    def remove_forward(self, serial: str, local_port: int) -> None:
        pass

    def list_remote_files(self, serial: str, remote_dirs: list[str], max_files: int = 5000) -> list[str]:
        return [p for p in self.files if any(p.startswith(d) for d in remote_dirs)]

    def pull_file(self, serial: str, remote_path: str, local_path: Path) -> None:
        self.attempts[remote_path] = self.attempts.get(remote_path, 0) + 1
        if remote_path == self.fail_once_path and self.attempts[remote_path] == 1:
            raise AdbError("Transient USB error")
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(self.files[remote_path])


def test_incremental_dedup_retry_and_telemetry(tmp_path: Path) -> None:
    cfg = AppConfig(
        vault_root=tmp_path / "vaults",
        reports_root=tmp_path / "reports",
        db_path=tmp_path / "mdb.sqlite3",
    )
    storage = VaultStorage(cfg)
    adb = FlakyAdb(
        files={
            "/sdcard/DCIM/a.jpg": b"SAME_BYTES_123",
            "/sdcard/DCIM/a_dup.jpg": b"SAME_BYTES_123",  # duplicate of a.jpg
            "/sdcard/DCIM/b.jpg": b"UNIQUE_BYTES_456",
        },
        fail_once_path="/sdcard/DCIM/b.jpg",
    )
    manager = BackupManager(cfg, storage, adb=adb)  # type: ignore[arg-type]
    device = DeviceInfo(serial="ENG_DEV_1", model="Pixel 8", adb_state="device")
    cats = [DataCategory.MEDIA_PHOTOS_VIDEOS.value]
    consent = ConsentRecord(
        consent_id="CON_ENG_1",
        device_serial=device.serial,
        operator_name="qa",
        categories=cats,
        encrypted_storage=False,
        companion_confirmed=False,
    )

    progress_events: list[BackupProgress] = []
    m1, v1 = manager.run_backup(
        device=device,
        consent=consent,
        categories=cats,
        password=None,
        auto_verify=True,
        incremental=False,
        deduplicate=True,
        max_retries=2,
        progress_cb=progress_events.append,
    )
    assert v1 is not None and v1.passed is True
    # b.jpg was retried once and succeeded
    assert adb.attempts["/sdcard/DCIM/b.jpg"] == 2
    # a_dup.jpg was skipped as a duplicate
    assert progress_events[-1].duplicates_skipped == 1

    # Second run with incremental=True should skip unchanged files
    consent2 = ConsentRecord(
        consent_id="CON_ENG_2",
        device_serial=device.serial,
        operator_name="qa",
        categories=cats,
        encrypted_storage=False,
        companion_confirmed=False,
    )
    events2: list[BackupProgress] = []
    m2, v2 = manager.run_backup(
        device=device,
        consent=consent2,
        categories=cats,
        password=None,
        auto_verify=True,
        incremental=True,
        deduplicate=True,
        progress_cb=events2.append,
    )
    assert v2 is not None and v2.passed is True
    assert events2[-1].incremental_skipped >= 2


def test_pause_and_resume_backup(tmp_path: Path) -> None:
    cfg = AppConfig(
        vault_root=tmp_path / "vaults",
        reports_root=tmp_path / "reports",
        db_path=tmp_path / "mdb.sqlite3",
    )
    storage = VaultStorage(cfg)
    adb = FlakyAdb(files={"/sdcard/DCIM/one.jpg": b"123456"})
    manager = BackupManager(cfg, storage, adb=adb)  # type: ignore[arg-type]
    device = DeviceInfo(serial="PAUSE_DEV", model="Pixel", adb_state="device")
    cats = [DataCategory.MEDIA_PHOTOS_VIDEOS.value]
    consent = ConsentRecord(
        consent_id="CON_PAUSE",
        device_serial=device.serial,
        operator_name="qa",
        categories=cats,
        encrypted_storage=False,
        companion_confirmed=False,
    )

    gate = threading.Event()
    gate.clear()  # Start paused

    def resume_soon() -> None:
        gate.set()

    t = threading.Timer(0.15, resume_soon)
    t.start()
    m, v = manager.run_backup(
        device=device,
        consent=consent,
        categories=cats,
        pause_wait=lambda: gate.wait(timeout=2.0),
    )
    assert m.status == "completed"
    assert v is not None and v.passed is True
