"""Entry point for Mobile Data Backup Pro."""

from __future__ import annotations

from desktop.app import run_app


def main() -> int:
    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
