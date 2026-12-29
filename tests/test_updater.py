"""Tests for Section 8 Application Update System: version check, download, and SHA-256 verification."""

import io
import json
from pathlib import Path
from unittest.mock import patch
import pytest

from desktop.core.crypto import sha256_bytes
from desktop.core.updater import (
    ReleaseInfo,
    UpdateChecker,
    UpdateError,
    is_newer_version,
    parse_sha256_text,
)


def test_version_comparison_and_sha256_parsing() -> None:
    assert is_newer_version("v1.0.1", "1.0.0") is True
    assert is_newer_version("v1.1.0", "1.0.9") is True
    assert is_newer_version("v1.0.0", "1.0.0") is False
    assert is_newer_version("v0.9.9", "1.0.0") is False

    digest = "a" * 64
    assert parse_sha256_text(f"{digest}  MobileDataBackupPro_Setup.exe\n") == digest
    with pytest.raises(UpdateError):
        parse_sha256_text("invalid-checksum")


def test_update_download_and_sha256_verification(tmp_path: Path) -> None:
    fake_exe = b"MZ_FAKE_INSTALLER_BINARY_DATA"
    good_sha = sha256_bytes(fake_exe)
    bad_sha = "0" * 64

    release_json = json.dumps(
        {
            "tag_name": "v1.1.0",
            "name": "Mobile Data Backup Pro 1.1.0",
            "body": "Bug fixes",
            "html_url": "https://github.com/example/releases/v1.1.0",
            "assets": [
                {
                    "name": "MobileDataBackupPro_Setup.exe",
                    "browser_download_url": "https://example.com/Setup.exe",
                },
                {
                    "name": "MobileDataBackupPro_Setup.exe.sha256",
                    "browser_download_url": "https://example.com/Setup.exe.sha256",
                },
            ],
        }
    ).encode("utf-8")

    def fake_urlopen(req, timeout=10.0):
        url = req.full_url
        if url.endswith("latest"):
            return io.BytesIO(release_json)
        if url.endswith(".sha256"):
            return io.BytesIO(f"{good_sha}  MobileDataBackupPro_Setup.exe\n".encode("utf-8"))
        return io.BytesIO(fake_exe)

    checker = UpdateChecker()
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        rel = checker.fetch_latest_release()
        assert rel.version == "1.1.0"
        dst, actual_sha = checker.download_and_verify(rel, tmp_path / "dl")
        assert dst.exists()
        assert actual_sha == good_sha

    # Now test SHA-256 mismatch -> must raise UpdateError and delete corrupted file
    def fake_urlopen_bad(req, timeout=10.0):
        if req.full_url.endswith(".sha256"):
            return io.BytesIO(f"{bad_sha}  MobileDataBackupPro_Setup.exe\n".encode("utf-8"))
        return io.BytesIO(fake_exe)

    with patch("urllib.request.urlopen", side_effect=fake_urlopen_bad):
        with pytest.raises(UpdateError, match="SHA-256 checksum mismatch"):
            checker.download_and_verify(
                ReleaseInfo(
                    tag_name="v1.1.0",
                    version="1.1.0",
                    name="1.1.0",
                    notes="",
                    installer_url="https://example.com/Setup.exe",
                    sha256_url="https://example.com/Setup.exe.sha256",
                ),
                tmp_path / "dl_bad",
            )
        assert not (tmp_path / "dl_bad" / "MobileDataBackupPro_Setup.exe").exists()
