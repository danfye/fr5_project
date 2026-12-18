"""Locate the bundled PyChrono runtime before an external installation."""

from __future__ import annotations

import ctypes
import platform
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
VENDOR_CHRONO_DIR = ROOT / "vendor" / "chrono8"
REQUIREMENT = "Linux x86_64、glibc ≥ 2.34、CPython 3.12"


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


def load_failure(error: Exception) -> str:
    """Why the bundled Chrono failed to import: the dynamic loader's message when it has one.

    A library that fails to load shows up in Python only as a circular-import error from the
    SWIG wrapper, so the extension is loaded once more directly to get the real reason.
    """
    reason = str(error)
    library = VENDOR_CHRONO_DIR / "_core.so"
    if library.is_file():
        try:
            ctypes.CDLL(str(library))
        except OSError as loader_error:
            reason = str(loader_error)
    libc, libc_version = platform.libc_ver()
    here = f"Python {sys.version_info.major}.{sys.version_info.minor}、{platform.machine()}、{libc or 'libc'} {libc_version or '?'}"
    return f"随仓库的 Chrono 8 运行库需要 {REQUIREMENT}（本机 {here}）：{reason}"
