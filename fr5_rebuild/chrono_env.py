"""Locate the bundled PyChrono runtime before an external installation."""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
VENDOR_CHRONO_DIR = ROOT / "vendor" / "chrono8"


def use_vendored_chrono() -> Path | None:
    """Put the bundled PyChrono 8 core binding first on sys.path."""
    if not VENDOR_CHRONO_DIR.is_dir():
        return None
    vendor = str(VENDOR_CHRONO_DIR)
    if vendor in sys.path:
        sys.path.remove(vendor)
    sys.path.insert(0, vendor)
    return VENDOR_CHRONO_DIR


def pychrono_available() -> bool:
    use_vendored_chrono()
    try:
        import pychrono  # noqa: F401
    except Exception:
        return False
    return True
