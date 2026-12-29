"""Cryptographic primitives for Mobile Data Backup Pro.

Uses PBKDF2-HMAC-SHA256 (310,000 iterations) for key derivation and
chunked AES-256-GCM with per-chunk nonces and AAD for authenticated
streaming file encryption.
"""

from __future__ import annotations

import base64
import hashlib
import os
import struct
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC_HEADER = b"MDBP1"  # Mobile Data Backup Pro v1 chunked stream
CHUNK_SIZE = 4 * 1024 * 1024  # 4 MiB chunks
DEFAULT_KDF_ITERATIONS = 310_000
KEY_CHECK_PLAINTEXT = b"MOBILE_DATA_BACKUP_PRO_KEY_VERIFICATION_V1"


class CryptoError(Exception):
    """Raised when encryption, decryption, or key verification fails."""


def generate_salt(length: int = 32) -> bytes:
    return os.urandom(length)


def derive_key(password: str, salt: bytes, iterations: int = DEFAULT_KDF_ITERATIONS) -> bytes:
    if not password:
        raise CryptoError("Backup password must not be empty.")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=iterations,
    )
    return kdf.derive(password.encode("utf-8"))


def create_key_check_token(key: bytes) -> str:
    nonce = os.urandom(12)
    aes = AESGCM(key)
    ct = aes.encrypt(nonce, KEY_CHECK_PLAINTEXT, b"key_check")
    return base64.b64encode(nonce + ct).decode("ascii")


def verify_key_check_token(key: bytes, token_b64: str) -> bool:
    try:
        raw = base64.b64decode(token_b64.encode("ascii"))
        nonce, ct = raw[:12], raw[12:]
        aes = AESGCM(key)
        pt = aes.decrypt(nonce, ct, b"key_check")
        return pt == KEY_CHECK_PLAINTEXT
    except Exception:
        return False


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _chunk_nonce(base_nonce: bytes, index: int) -> bytes:
    """Derive a unique 96-bit nonce per chunk by XORing the 8-byte counter."""
    prefix = base_nonce[:4]
    tail = int.from_bytes(base_nonce[4:12], "big") ^ index
    return prefix + tail.to_bytes(8, "big")


def encrypt_bytes(data: bytes, key: bytes, aad: bytes = b"") -> tuple[bytes, str]:
    base_nonce = os.urandom(12)
    aes = AESGCM(key)
    ct = aes.encrypt(base_nonce, data, aad)
    return ct, base64.b64encode(base_nonce).decode("ascii")


def decrypt_bytes(ciphertext: bytes, key: bytes, nonce_b64: str, aad: bytes = b"") -> bytes:
    try:
        nonce = base64.b64decode(nonce_b64.encode("ascii"))
        aes = AESGCM(key)
        return aes.decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise CryptoError("Decryption failed: invalid key or tampered data.") from exc


def encrypt_file(src: Path, dst: Path, key: bytes, aad: bytes = b"") -> tuple[str, int, str]:
    """Encrypt `src` to `dst` using chunked AES-256-GCM.

    Returns (plaintext_sha256, stored_bytes, base_nonce_b64).
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    base_nonce = os.urandom(12)
    aes = AESGCM(key)
    plain_hash = hashlib.sha256()

    with src.open("rb") as fin, dst.open("wb") as fout:
        fout.write(MAGIC_HEADER)
        fout.write(base_nonce)
        idx = 0
        while True:
            chunk = fin.read(CHUNK_SIZE)
            if not chunk and idx > 0:
                break
            plain_hash.update(chunk)
            nonce = _chunk_nonce(base_nonce, idx)
            chunk_aad = aad + struct.pack(">Q", idx)
            ct = aes.encrypt(nonce, chunk, chunk_aad)
            fout.write(struct.pack(">I", len(ct)))
            fout.write(ct)
            idx += 1
            if not chunk:
                break

    stored_size = dst.stat().st_size
    return plain_hash.hexdigest(), stored_size, base64.b64encode(base_nonce).decode("ascii")


def decrypt_file(
    src: Path,
    dst: Path | None,
    key: bytes,
    nonce_b64: str,
    aad: bytes = b"",
) -> str:
    """Decrypt `src` to `dst` (or verify-only if `dst` is None).

    Returns plaintext SHA-256 hex digest.
    """
    expected_base = base64.b64decode(nonce_b64.encode("ascii"))
    aes = AESGCM(key)
    plain_hash = hashlib.sha256()

    if dst is not None:
        dst.parent.mkdir(parents=True, exist_ok=True)

    fout = dst.open("wb") if dst is not None else None
    try:
        with src.open("rb") as fin:
            magic = fin.read(len(MAGIC_HEADER))
            if magic != MAGIC_HEADER:
                raise CryptoError("Invalid encrypted backup file header.")
            file_nonce = fin.read(12)
            if file_nonce != expected_base:
                raise CryptoError("Nonce mismatch: manifest or file may be tampered.")

            idx = 0
            while True:
                len_bytes = fin.read(4)
                if not len_bytes:
                    break
                if len(len_bytes) != 4:
                    raise CryptoError("Truncated encrypted chunk length.")
                (ct_len,) = struct.unpack(">I", len_bytes)
                ct = fin.read(ct_len)
                if len(ct) != ct_len:
                    raise CryptoError("Truncated encrypted chunk payload.")
                nonce = _chunk_nonce(file_nonce, idx)
                chunk_aad = aad + struct.pack(">Q", idx)
                try:
                    pt = aes.decrypt(nonce, ct, chunk_aad)
                except InvalidTag as exc:
                    raise CryptoError(
                        f"Authentication tag mismatch in chunk {idx}: wrong password or corrupted file."
                    ) from exc
                plain_hash.update(pt)
                if fout is not None:
                    fout.write(pt)
                idx += 1
    finally:
        if fout is not None:
            fout.close()

    return plain_hash.hexdigest()
