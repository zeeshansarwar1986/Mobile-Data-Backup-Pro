"""Optional user-initiated application update checker with SHA-256 verification.

Never checks or downloads silently in the background, never silently replaces
application files, and always preserves existing backups and SQLite databases.
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .crypto import sha256_file

GITHUB_LATEST_RELEASE_URL = (
    "https://api.github.com/repos/zeeshansarwar1986/Mobile-Data-Backup-Pro/releases/latest"
)


class UpdateError(Exception):
    """Raised when checking, downloading, or verifying an update fails."""


@dataclass
class ReleaseInfo:
    tag_name: str
    version: str
    name: str
    notes: str
    installer_url: str = ""
    sha256_url: str = ""
    html_url: str = ""


def parse_version(version_str: str) -> tuple[int, ...]:
    cleaned = version_str.strip().lstrip("vV")
    parts = []
    for token in cleaned.split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer_version(latest: str, current: str) -> bool:
    return parse_version(latest) > parse_version(current)


def parse_sha256_text(text: str) -> str:
    """Extract the 64-char hex SHA-256 digest from a `.sha256` file."""
    for token in text.strip().split():
        if len(token) == 64 and all(c in "0123456789abcdefABCDEF" for c in token):
            return token.lower()
    raise UpdateError("Malformed SHA-256 checksum file.")


class UpdateChecker:
    """Checks GitHub Releases for newer versions and verifies downloaded installers."""

    def __init__(self, release_api_url: str = GITHUB_LATEST_RELEASE_URL) -> None:
        self.release_api_url = release_api_url

    def fetch_latest_release(self, timeout: float = 10.0) -> ReleaseInfo:
        req = urllib.request.Request(
            self.release_api_url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "MobileDataBackupPro-Updater/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            raise UpdateError(f"Could not check for updates: {exc}") from exc

        tag = str(data.get("tag_name", "v0.0.0"))
        installer_url = ""
        sha256_url = ""
        for asset in data.get("assets", []):
            name = str(asset.get("name", ""))
            url = str(asset.get("browser_download_url", ""))
            if name.endswith(".exe"):
                installer_url = url
            elif name.endswith(".sha256"):
                sha256_url = url

        return ReleaseInfo(
            tag_name=tag,
            version=tag.lstrip("vV"),
            name=str(data.get("name", tag)),
            notes=str(data.get("body", "")),
            installer_url=installer_url,
            sha256_url=sha256_url,
            html_url=str(data.get("html_url", "")),
        )

    def download_and_verify(
        self,
        release: ReleaseInfo,
        destination_dir: Path,
        timeout: float = 60.0,
    ) -> tuple[Path, str]:
        """Download installer and verify its SHA-256 checksum before returning path."""
        if not release.installer_url:
            raise UpdateError("No Windows installer (.exe) asset found in this release.")
        if not release.sha256_url:
            raise UpdateError("No SHA-256 checksum file found in this release; aborting for safety.")

        destination_dir.mkdir(parents=True, exist_ok=True)
        dst_exe = destination_dir / "MobileDataBackupPro_Setup.exe"

        try:
            req_sha = urllib.request.Request(
                release.sha256_url,
                headers={"User-Agent": "MobileDataBackupPro-Updater/1.0"},
            )
            with urllib.request.urlopen(req_sha, timeout=15.0) as r:
                expected_sha = parse_sha256_text(r.read().decode("utf-8"))

            req_exe = urllib.request.Request(
                release.installer_url,
                headers={"User-Agent": "MobileDataBackupPro-Updater/1.0"},
            )
            with urllib.request.urlopen(req_exe, timeout=timeout) as r, dst_exe.open("wb") as fout:
                while chunk := r.read(65536):
                    fout.write(chunk)
        except Exception as exc:
            if dst_exe.exists():
                dst_exe.unlink()
            raise UpdateError(f"Failed to download update: {exc}") from exc

        actual_sha = sha256_file(dst_exe).lower()
        if actual_sha != expected_sha:
            dst_exe.unlink()
            raise UpdateError(
                f"SHA-256 checksum mismatch! Expected {expected_sha[:16]}..., got {actual_sha[:16]}... "
                "The downloaded file was deleted for your safety."
            )
        return dst_exe, actual_sha
