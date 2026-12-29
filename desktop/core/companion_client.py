"""TCP JSON-lines client for communicating with the Android Companion App over ADB forward."""

from __future__ import annotations

import json
import socket
from typing import Any


class CompanionError(Exception):
    """Raised when communication with the Android Companion App fails."""


class CompanionClient:
    """Connects to `127.0.0.1:<port>` forwarded to Android Companion port 29876."""

    def __init__(self, host: str = "127.0.0.1", port: int = 29876, timeout: float = 15.0) -> None:
        self.host = host
        self.port = port
        self.timeout = timeout

    def send_command(self, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        request = {"action": action, "payload": payload or {}}
        raw = (json.dumps(request) + "\n").encode("utf-8")
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout) as sock:
                sock.settimeout(self.timeout)
                sock.sendall(raw)
                buf = bytearray()
                while True:
                    chunk = sock.recv(65536)
                    if not chunk:
                        break
                    buf.extend(chunk)
                    if b"\n" in chunk:
                        break
            line = bytes(buf).decode("utf-8", errors="replace").splitlines()[0]
            resp = json.loads(line)
            if not resp.get("ok", False):
                raise CompanionError(resp.get("error", f"Companion rejected action {action}"))
            return resp
        except OSError as exc:
            raise CompanionError(
                f"Cannot reach Android Companion App on {self.host}:{self.port}: {exc}"
            ) from exc
        except (IndexError, json.JSONDecodeError) as exc:
            raise CompanionError(f"Malformed response from Android Companion App: {exc}") from exc

    def ping(self) -> dict[str, Any]:
        return self.send_command("PING")

    def get_consent_status(self) -> dict[str, Any]:
        return self.send_command("GET_CONSENT_STATUS")

    def request_consent(self, categories: list[str], operator_name: str) -> dict[str, Any]:
        return self.send_command(
            "REQUEST_CONSENT",
            {"categories": categories, "operator_name": operator_name},
        )

    def extract_category(self, category: str) -> dict[str, Any]:
        action_map = {
            "contacts": "EXTRACT_CONTACTS",
            "call_logs": "EXTRACT_CALL_LOGS",
            "sms_messages": "EXTRACT_SMS",
            "calendar": "EXTRACT_CALENDAR",
            "installed_apps": "EXTRACT_INSTALLED_APPS",
            "device_info": "EXTRACT_DEVICE_INFO",
        }
        action = action_map.get(category)
        if not action:
            raise CompanionError(f"Unsupported companion extraction category: {category}")
        return self.send_command(action)

    def restore_contacts(self, contacts: list[dict[str, Any]]) -> dict[str, Any]:
        return self.send_command("RESTORE_CONTACTS", {"items": contacts})

    def restore_calendar(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        return self.send_command("RESTORE_CALENDAR", {"items": events})
