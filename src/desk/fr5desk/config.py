"""Paths, ports and names shared by the backend and the shell."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

DESK_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DESK_DIR.parents[1]
STATIC_DIR = DESK_DIR / "static"
STL_DIR = REPO_ROOT / "src" / "sim" / "assets"
SIM_DIR = REPO_ROOT / "src" / "sim"

APP_NAME = "机械臂理论力学实验平台"
APP_SUBTITLE = "FR5 · 静力学 · 运动学 · 动力学"
ESTOP_PRESSED = "急停已按下"      # the motion layer reports it, the status bar gives it its own item
EXPERIMENT_NAMES = {"e1": "实验一", "e2": "实验二", "e3": "实验三"}
EXPERIMENT_TITLES = {"e2": "多关节机械臂上给定点的位置、速度与加速度测量实验"}

DEFAULT_CONTROL_PORT = 8095
TOKEN_ENV = "FR5DESK_TOKEN"
WORK_ENV = "FR5DESK_WORK"
STATION_ENV = "FR5_STATION_CONFIG"
DEFAULT_STATION_PATH = Path.home() / ".config" / "fr5" / "station.toml"


def work_dir() -> Path:
    """``work/desk`` of the repository unless ``FR5DESK_WORK`` points elsewhere (tests)."""
    override = os.environ.get(WORK_ENV)
    return Path(override) if override else REPO_ROOT / "work" / "desk"


def station_path() -> Path:
    override = os.environ.get(STATION_ENV)
    return Path(override).expanduser() if override else DEFAULT_STATION_PATH


def software_commit() -> str:
    """Short git commit of the checkout, ``+`` when the tree has changes; ``unknown`` outside git."""
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                                text=True, timeout=5).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=REPO_ROOT,
                               capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return (commit + ("+" if dirty else "")) if commit else "unknown"
