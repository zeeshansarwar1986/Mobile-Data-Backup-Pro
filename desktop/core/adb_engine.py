"""ADB (Android Debug Bridge) engine for authorized device discovery, data extraction, and restore."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable

from .models import DeviceInfo


class AdbError(Exception):
    """Raised when an ADB operation fails."""


class AdbEngine:
    """Subprocess wrapper around the Android Debug Bridge (`adb`) CLI."""

    def __init__(self, adb_path: str = "adb") -> None:
        self.adb_path = adb_path

    def is_available(self) -> bool:
        return shutil.which(self.adb_path) is not None or Path(self.adb_path).exists()

    def _run(
        self,
        args: list[str],
        serial: str | None = None,
        timeout: int = 30,
        check: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [self.adb_path]
        if serial:
            cmd.extend(["-s", serial])
        cmd.extend(args)
        kwargs: dict = {
            "capture_output": True,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "timeout": timeout,
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        try:
            proc = subprocess.run(cmd, **kwargs)
        except subprocess.TimeoutExpired as exc:
            raise AdbError(
                f"USB transfer interrupted or timed out after {timeout}s ({' '.join(args[:2])})."
            ) from exc
        except FileNotFoundError as exc:
            raise AdbError("ADB Platform Tools executable not found.") from exc

        if check and proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"ADB exited with {proc.returncode}"
            if "unauthorized" in err.lower():
                raise AdbError("Device is unauthorized. Accept the USB Debugging RSA prompt on the phone.")
            if "offline" in err.lower() or "not found" in err.lower():
                raise AdbError("Device disconnected or offline. Check the USB data cable.")
            raise AdbError(err)
        return proc

    def get_state(self, serial: str) -> str:
        """Run `adb -s <serial> get-state` and return device/offline/unauthorized/unknown."""
        if not self.is_available():
            return "unavailable"
        proc = self._run(["get-state"], serial=serial, timeout=8)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
        err = (proc.stderr or "").lower()
        if "unauthorized" in err:
            return "unauthorized"
        if "offline" in err:
            return "offline"
        return "disconnected"

    def list_devices(self, companion_pkg: str = "com.mobiledatabackup.pro") -> list[DeviceInfo]:
        if not self.is_available():
            return []
        proc = self._run(["devices", "-l"], timeout=10)
        if proc.returncode != 0:
            return []

        devices: list[DeviceInfo] = []
        for line in proc.stdout.splitlines()[1:]:
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) < 2:
                continue
            serial, state = parts[0], parts[1]
            info = DeviceInfo(serial=serial, adb_state=state)
            if state == "device":
                # Verify via `adb -s <serial> get-state`
                verified_state = self.get_state(serial)
                info.adb_state = verified_state if verified_state != "unavailable" else state
                if info.adb_state == "device":
                    self._populate_device_details(info, companion_pkg)
            else:
                # Extract model hint if present in `devices -l`
                m = re.search(r"model:(\S+)", line)
                if m:
                    info.model = m.group(1).replace("_", " ")
            devices.append(info)
        return devices

    def _getprop(self, serial: str, prop: str) -> str:
        res = self._run(["shell", "getprop", prop], serial=serial, timeout=8)
        return res.stdout.strip() if res.returncode == 0 else ""

    def _populate_device_details(self, info: DeviceInfo, companion_pkg: str) -> None:
        info.manufacturer = self._getprop(info.serial, "ro.product.manufacturer") or "Unknown"
        info.model = self._getprop(info.serial, "ro.product.model") or info.masked_serial
        info.android_version = self._getprop(info.serial, "ro.build.version.release") or "Unknown"
        sdk_str = self._getprop(info.serial, "ro.build.version.sdk")
        info.sdk_int = int(sdk_str) if sdk_str.isdigit() else 0
        if 0 < info.sdk_int < 23:
            info.supported = False

        # Battery
        bat = self._run(["shell", "dumpsys", "battery"], serial=info.serial, timeout=8)
        if bat.returncode == 0:
            m = re.search(r"level:\s*(\d+)", bat.stdout)
            if m:
                info.battery_level = int(m.group(1))

        # Storage (/sdcard)
        df_res = self._run(["shell", "df", "-k", "/sdcard"], serial=info.serial, timeout=8)
        if df_res.returncode == 0:
            lines = [l.strip() for l in df_res.stdout.splitlines() if l.strip()]
            if len(lines) >= 2:
                cols = lines[-1].split()
                if len(cols) >= 4 and cols[1].isdigit() and cols[3].isdigit():
                    info.storage_total_bytes = int(cols[1]) * 1024
                    info.storage_free_bytes = int(cols[3]) * 1024

        # Companion app check
        pm_res = self._run(["shell", "pm", "path", companion_pkg], serial=info.serial, timeout=8)
        info.companion_installed = pm_res.returncode == 0 and "package:" in pm_res.stdout

    def forward_port(self, serial: str, local_port: int, remote_port: int) -> None:
        self._run(
            ["forward", f"tcp:{local_port}", f"tcp:{remote_port}"],
            serial=serial,
            timeout=10,
            check=True,
        )

    def remove_forward(self, serial: str, local_port: int) -> None:
        self._run(["forward", "--remove", f"tcp:{local_port}"], serial=serial, timeout=5)

    def install_apk(self, serial: str, apk_path: Path) -> str:
        if not apk_path.exists():
            raise AdbError(f"APK not found at {apk_path}")
        proc = self._run(["install", "-r", str(apk_path)], serial=serial, timeout=60, check=True)
        return proc.stdout.strip()

    def launch_companion(self, serial: str, companion_pkg: str = "com.mobiledatabackup.pro") -> None:
        self._run(
            ["shell", "am", "start", "-n", f"{companion_pkg}/.MainActivity"],
            serial=serial,
            timeout=10,
        )

    def list_remote_files(self, serial: str, remote_dirs: list[str], max_files: int = 50000) -> list[str]:
        files: list[str] = []
        for rdir in remote_dirs:
            proc = self._run(
                ["shell", f"find {rdir} -type f 2>/dev/null | head -n {max_files}"],
                serial=serial,
                timeout=20,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    p = line.strip()
                    if p.startswith("/"):
                        files.append(p)
        return files[:max_files]

    def pull_file(self, serial: str, remote_path: str, local_path: Path) -> None:
        local_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._run(["pull", remote_path, str(local_path)], serial=serial, timeout=120, check=True)
        except AdbError:
            if local_path.exists():
                local_path.unlink()
            raise

    def push_file(self, serial: str, local_path: Path, remote_path: str) -> None:
        remote_dir = str(Path(remote_path).parent).replace("\\", "/")
        self._run(["shell", "mkdir", "-p", remote_dir], serial=serial, timeout=10)
        self._run(["push", str(local_path), remote_path], serial=serial, timeout=120, check=True)

    def remote_file_exists(self, serial: str, remote_path: str) -> bool:
        proc = self._run(["shell", f"test -e '{remote_path}' && echo EXISTS"], serial=serial, timeout=8)
        return proc.returncode == 0 and "EXISTS" in proc.stdout

    def remote_file_sha256(self, serial: str, remote_path: str) -> str:
        proc = self._run(["shell", f"sha256sum '{remote_path}' 2>/dev/null"], serial=serial, timeout=15)
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip().split()[0]
        return ""

    def list_third_party_packages(self, serial: str) -> list[tuple[str, str]]:
        """Return list of (apk_remote_path, package_name) for user-installed apps."""
        proc = self._run(["shell", "pm", "list", "packages", "-3", "-f"], serial=serial, timeout=15)
        if proc.returncode != 0:
            return []
        result: list[tuple[str, str]] = []
        for line in proc.stdout.splitlines():
            line = line.strip()
            if line.startswith("package:") and "=" in line:
                body = line[len("package:") :]
                apk_path, pkg = body.rsplit("=", 1)
                result.append((apk_path.strip(), pkg.strip()))
        return result

    def get_system_settings_dump(self, serial: str) -> dict[str, dict[str, str]]:
        dump: dict[str, dict[str, str]] = {}
        for ns in ("system", "global", "secure"):
            proc = self._run(["shell", "settings", "list", ns], serial=serial, timeout=10)
            entries: dict[str, str] = {}
            if proc.returncode == 0:
                for line in proc.stdout.splitlines():
                    if "=" in line:
                        k, v = line.split("=", 1)
                        entries[k.strip()] = v.strip()
            dump[ns] = entries
        return dump
