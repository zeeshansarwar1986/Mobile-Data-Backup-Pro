"""Centralized domain exceptions and user-friendly error formatting for Mobile Data Backup Pro."""

from __future__ import annotations

import sqlite3


class BackupAppError(Exception):
    """Base exception with a user-friendly title and actionable guidance."""

    title: str = "Operation Error"

    def __init__(self, message: str, title: str | None = None) -> None:
        super().__init__(message)
        if title:
            self.title = title


class AdbUnavailableError(BackupAppError):
    title = "ADB Platform Tools Unavailable"


class UsbPermissionDeniedError(BackupAppError):
    title = "USB Debugging Permission Denied"


class DeviceDisconnectedError(BackupAppError):
    title = "Android Device Disconnected"


class StoragePermissionDeniedError(BackupAppError):
    title = "Storage Permission Denied"


class InsufficientDiskSpaceError(BackupAppError):
    title = "Insufficient Computer Disk Space"


class CorruptedFileError(BackupAppError):
    title = "Corrupted or Tampered File Detected"


class InvalidBackupPasswordError(BackupAppError):
    title = "Invalid Backup Password"


class DatabaseError(BackupAppError):
    title = "Local Database Error"


class InterruptedBackupError(BackupAppError):
    title = "Backup Interrupted"


class UnsupportedAndroidVersionError(BackupAppError):
    title = "Unsupported Android Version"


def format_user_error(exc: Exception) -> tuple[str, str]:
    """Convert any exception into a clear (title, user_friendly_message) tuple."""
    if isinstance(exc, BackupAppError):
        return exc.title, str(exc)

    msg = str(exc)
    low = msg.lower()

    if "not found" in low and "adb" in low:
        return (
            AdbUnavailableError.title,
            "Android Platform Tools (adb) could not be found. Install Android Platform Tools or set the ADB path in Settings.",
        )
    if "unauthorized" in low or "rsa" in low:
        return (
            UsbPermissionDeniedError.title,
            "Your phone has not authorized this PC. Unlock your phone and tap 'Allow USB Debugging' on the prompt.",
        )
    if "offline" in low or "disconnected" in low or "device not found" in low:
        return (
            DeviceDisconnectedError.title,
            "The Android device was disconnected or went offline. Reconnect the USB data cable and click 'Scan USB Devices'.",
        )
    if "permission" in low or "securityexception" in low:
        return (
            StoragePermissionDeniedError.title,
            "Required Android storage or data permission was denied. Open the Android Companion App and grant the requested permissions.",
        )
    if "no space" in low or "disk" in low:
        return (
            InsufficientDiskSpaceError.title,
            "There is not enough free disk space on your computer for this backup. Free up space or choose another destination folder in Settings.",
        )
    if "incorrect backup password" in low or "wrong password" in low or "password is required" in low:
        return (
            InvalidBackupPasswordError.title,
            "The password entered for this encrypted vault is incorrect or missing. Please re-enter the exact vault password.",
        )
    if "corrupted" in low or "tampered" in low or "sha-256" in low or "tag mismatch" in low:
        return (
            CorruptedFileError.title,
            "A backup file failed SHA-256 or AES-256-GCM integrity verification. The file may be corrupted or modified.",
        )
    if isinstance(exc, sqlite3.Error) or "sqlite" in low:
        return (
            DatabaseError.title,
            f"A local SQLite catalog error occurred: {msg}. Try restarting the app or restoring your database backup from Settings.",
        )
    if "cancelled" in low or "interrupted" in low or "timed out" in low:
        return (
            InterruptedBackupError.title,
            "The backup operation was interrupted before completion. Reconnect the device and resume or retry the backup.",
        )

    return "Operation Failed", msg
