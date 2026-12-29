"""Tests for PBKDF2-HMAC-SHA256 key derivation and chunked AES-256-GCM encryption."""

from pathlib import Path
import pytest

from desktop.core.crypto import (
    CryptoError,
    create_key_check_token,
    decrypt_file,
    derive_key,
    encrypt_file,
    generate_salt,
    sha256_file,
    verify_key_check_token,
)


def test_key_derivation_and_token_verification() -> None:
    salt = generate_salt()
    key = derive_key("SuperSecretBackupPass!1", salt, iterations=10_000)
    token = create_key_check_token(key)
    assert verify_key_check_token(key, token) is True

    wrong_key = derive_key("WrongPassword", salt, iterations=10_000)
    assert verify_key_check_token(wrong_key, token) is False


def test_encrypt_decrypt_file_roundtrip_and_tamper_detection(tmp_path: Path) -> None:
    src = tmp_path / "sample.bin"
    payload = b"MobileDataBackupPro-" * 50_000  # ~1 MB
    src.write_bytes(payload)
    orig_sha = sha256_file(src)

    key = derive_key("VaultPass123", generate_salt(), iterations=10_000)
    enc = tmp_path / "sample.bin.enc"
    plain_sha, stored_size, nonce_b64 = encrypt_file(src, enc, key, aad=b"sample.bin")
    assert plain_sha == orig_sha
    assert stored_size > len(payload)

    dec = tmp_path / "sample.dec"
    dec_sha = decrypt_file(enc, dec, key, nonce_b64, aad=b"sample.bin")
    assert dec_sha == orig_sha
    assert dec.read_bytes() == payload

    # Wrong AAD must fail authentication
    with pytest.raises(CryptoError):
        decrypt_file(enc, None, key, nonce_b64, aad=b"other.bin")

    # Tampered ciphertext must fail authentication
    raw = bytearray(enc.read_bytes())
    raw[-10] ^= 0xFF
    enc.write_bytes(bytes(raw))
    with pytest.raises(CryptoError):
        decrypt_file(enc, None, key, nonce_b64, aad=b"sample.bin")
