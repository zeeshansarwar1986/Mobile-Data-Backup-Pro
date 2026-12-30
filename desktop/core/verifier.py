"""Backup integrity and cryptographic verification engine."""

from __future__ import annotations

import json
from typing import Callable

from .crypto import CryptoError, decrypt_file, sha256_bytes, sha256_file
from .models import BackupManifest, VerificationResult
from .storage import VaultStorage


class BackupVerifier:
    """Verifies manifest integrity, file presence, SHA-256 digests, and AES-GCM tags."""

    def __init__(self, storage: VaultStorage) -> None:
        self.storage = storage

    def verify_backup(
        self,
        backup_id: str,
        password: str | None = None,
        progress_cb: Callable[[int, int, str], None] | None = None,
    ) -> VerificationResult:
        manifest: BackupManifest = self.storage.load_manifest(backup_id)
        vault_dir = self.storage.get_vault_dir(backup_id)

        # 1. Verify manifest canonical SHA-256
        manifest_dict = manifest.to_dict()
        recorded_manifest_sha = manifest_dict.get("manifest_sha256", "")
        manifest_dict["manifest_sha256"] = ""
        computed_manifest_sha = sha256_bytes(
            json.dumps(manifest_dict, sort_keys=True, indent=2).encode("utf-8")
        )
        manifest_integrity_ok = bool(
            recorded_manifest_sha and recorded_manifest_sha == computed_manifest_sha
        )

        # 2. Unlock key if encrypted
        key: bytes | None = None
        decryption_checked = False
        if manifest.encrypted:
            if password:
                key = self.storage.unlock_key(manifest, password)
                decryption_checked = True
            else:
                raise CryptoError(
                    "This backup is encrypted. Provide the vault password to verify integrity."
                )

        # 3. Verify every item
        ok_items = [i for i in manifest.items if i.status == "ok"]
        total = len(ok_items)
        verified_count = 0
        missing: list[str] = []
        corrupted: list[str] = []

        for idx, item in enumerate(ok_items, start=1):
            if progress_cb:
                progress_cb(idx, total, item.relative_path)

            if item.encrypted:
                src = vault_dir / "payload" / f"{item.relative_path}.enc"
                if not src.exists():
                    missing.append(item.relative_path)
                    continue
                try:
                    computed_sha = decrypt_file(
                        src=src,
                        dst=None,  # streaming verify-only
                        key=key,  # type: ignore[arg-type]
                        nonce_b64=item.nonce_b64,
                        aad=item.relative_path.encode("utf-8"),
                    )
                    if computed_sha != item.sha256:
                        corrupted.append(item.relative_path)
                    else:
                        verified_count += 1
                except CryptoError:
                    corrupted.append(item.relative_path)
            else:
                cat_dir = self.storage._structured_category_dir(item.category, item.relative_path)
                structured = vault_dir / cat_dir / item.relative_path
                direct = vault_dir / item.relative_path
                src = (
                    structured
                    if structured.exists()
                    else (direct if direct.exists() else (vault_dir / "payload" / item.relative_path))
                )
                if not src.exists():
                    missing.append(item.relative_path)
                    continue
                computed_sha = sha256_file(src)
                if computed_sha != item.sha256:
                    corrupted.append(item.relative_path)
                else:
                    verified_count += 1

        passed = (
            manifest_integrity_ok
            and not missing
            and not corrupted
            and verified_count == total
        )

        if passed:
            summary = f"PASSED: All {verified_count}/{total} items and manifest verified cleanly."
        else:
            parts = []
            if not manifest_integrity_ok:
                parts.append("manifest checksum mismatch")
            if missing:
                parts.append(f"{len(missing)} missing")
            if corrupted:
                parts.append(f"{len(corrupted)} corrupted/tampered")
            summary = f"FAILED ({verified_count}/{total} ok): " + ", ".join(parts)

        self.storage.record_verification(
            backup_id=backup_id,
            passed=passed,
            verified_items=verified_count,
            total_items=total,
            summary=summary,
        )

        return VerificationResult(
            backup_id=backup_id,
            passed=passed,
            total_items=total,
            verified_items=verified_count,
            missing_items=missing,
            corrupted_items=corrupted,
            decryption_checked=decryption_checked,
            manifest_integrity_ok=manifest_integrity_ok,
            summary=summary,
        )
