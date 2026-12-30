"""MTP / Windows Portable Devices (WPD) engine for USB media & document access."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class MtpDevice:
    name: str
    device_id: str
    mount_path: str = ""  # Used on Linux GVFS if mounted; empty on Windows Shell COM


class MtpEngine:
    """Discovers and copies accessible files from MTP-connected Android devices.

    - On Windows: uses PowerShell + `Shell.Application` WPD COM namespace to list
      and copy accessible folders (`DCIM`, `Pictures`, `Movies`, `Download`, `Documents`).
    - On Linux: inspects GVFS MTP mounts (`/run/user/<uid>/gvfs/mtp:*`) if present.
    """

    def list_devices(self) -> list[MtpDevice]:
        if sys.platform == "win32":
            return self._list_windows_mtp()
        return self._list_linux_gvfs_mtp()

    def _list_windows_mtp(self) -> list[MtpDevice]:
        ps_script = r"""
        $shell = New-Object -ComObject Shell.Application
        $computer = $shell.NameSpace(17)
        $out = @()
        foreach ($item in $computer.Items()) {
            if ($item.Type -match 'Portable|Phone|MTP' -or $item.Path -match '::\{') {
                $out += [PSCustomObject]@{
                    name = $item.Name
                    device_id = $item.Path
                }
            }
        }
        $out | ConvertTo-Json -Compress
        """
        try:
            kw = {"capture_output": True, "text": True, "timeout": 15}
            if sys.platform == "win32":
                kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                **kw,
            )
            if proc.returncode != 0 or not proc.stdout.strip():
                return []
            data = json.loads(proc.stdout.strip())
            if isinstance(data, dict):
                data = [data]
            return [MtpDevice(name=d["name"], device_id=d["device_id"]) for d in data]
        except Exception:
            return []

    def _list_linux_gvfs_mtp(self) -> list[MtpDevice]:
        uid = os.getuid() if hasattr(os, "getuid") else 1000
        gvfs_dir = Path(f"/run/user/{uid}/gvfs")
        if not gvfs_dir.exists():
            return []
        devices: list[MtpDevice] = []
        for entry in gvfs_dir.iterdir():
            if entry.is_dir() and entry.name.startswith("mtp:"):
                devices.append(
                    MtpDevice(
                        name=entry.name.replace("mtp:host=", ""),
                        device_id=entry.name,
                        mount_path=str(entry),
                    )
                )
        return devices

    def copy_folder_from_mtp(
        self,
        device: MtpDevice,
        subfolders: list[str],
        local_staging_dir: Path,
    ) -> list[Path]:
        """Copy accessible files from MTP subfolders into `local_staging_dir`."""
        local_staging_dir.mkdir(parents=True, exist_ok=True)
        copied: list[Path] = []

        if sys.platform == "win32":
            copied.extend(self._copy_windows_mtp(device, subfolders, local_staging_dir))
        elif device.mount_path:
            root = Path(device.mount_path)
            for storage_root in root.iterdir():
                if not storage_root.is_dir():
                    continue
                for sub in subfolders:
                    candidate = storage_root / sub
                    if candidate.exists() and candidate.is_dir():
                        for src in candidate.rglob("*"):
                            if src.is_file():
                                rel = src.relative_to(storage_root)
                                dst = local_staging_dir / rel
                                dst.parent.mkdir(parents=True, exist_ok=True)
                                shutil.copy2(src, dst)
                                copied.append(dst)
        return copied

    def _copy_windows_mtp(
        self,
        device: MtpDevice,
        subfolders: list[str],
        local_staging_dir: Path,
    ) -> list[Path]:
        folders_json = json.dumps(subfolders).replace("'", "''")
        safe_dev_id = device.device_id.replace("'", "''")
        safe_dest = str(local_staging_dir).replace("'", "''")
        ps_script = f"""
        $shell = New-Object -ComObject Shell.Application
        $computer = $shell.NameSpace(17)
        $target = $null
        foreach ($item in $computer.Items()) {{
            if ($item.Path -eq '{safe_dev_id}') {{ $target = $item; break }}
        }}
        if ($null -eq $target) {{ exit 1 }}
        $wanted = '{folders_json}' | ConvertFrom-Json
        $destRoot = '{safe_dest}'
        New-Item -ItemType Directory -Force -Path $destRoot | Out-Null
        $destRootNs = $shell.NameSpace($destRoot)
        $targetFolder = $target.GetFolder()
        if ($null -eq $targetFolder) {{ exit 2 }}
        foreach ($storage in $targetFolder.Items()) {{
            if ($storage.IsFolder) {{
                $storageFolder = $storage.GetFolder()
                if ($null -eq $storageFolder) {{ continue }}
                foreach ($sub in $storageFolder.Items()) {{
                    if ($wanted -contains $sub.Name -and $sub.IsFolder) {{
                        $destRootNs.CopyHere($sub, 20)
                    }}
                }}
            }}
        }}
        """
        try:
            kw = {"capture_output": True, "text": True, "timeout": 300}
            if sys.platform == "win32":
                kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-STA", "-Command", ps_script],
                **kw,
            )
        except Exception:
            return []
        return [p for p in local_staging_dir.rglob("*") if p.is_file()]
