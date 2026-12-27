"""Locate data relative to the source tree or the packaged executable."""

import sys
from pathlib import Path

LAP_FOLDER = "laps"
LEGACY_LAP_FOLDER = "voltas"


def app_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[1]


def lap_directory() -> Path:
    return app_directory() / LAP_FOLDER


def reference_directory() -> Path:
    root = app_directory()
    current = root / "references"
    legacy = root / "referencias"
    if not current.exists() and legacy.is_dir():
        return legacy
    return current
