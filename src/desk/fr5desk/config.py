"""Paths, ports and names shared by the backend and the shell."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Dict, Optional

DESK_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DESK_DIR.parents[1]
STATIC_DIR = DESK_DIR / "static"
STL_DIR = REPO_ROOT / "src" / "sim" / "assets"
SIM_DIR = REPO_ROOT / "src" / "sim"
VARIANT_FILE = DESK_DIR / "variant.json"        # {"id": "1", "name": …} in a checkout of another look of the software

APP_NAME = "机械臂理论力学实验平台"
APP_SUBTITLE = "FR5 · 静力学 · 运动学 · 动力学"
ESTOP_PRESSED = "急停已按下"      # the motion layer reports it, the status bar gives it its own item
EXPERIMENT_NAMES = {"e1": "实验一", "e2": "实验二", "e3": "实验三"}
EXPERIMENT_SUBJECTS = {"e1": "静力学", "e2": "运动学", "e3": "动力学"}
EXPERIMENT_TITLES = {"e1": "机械臂末端力系的简化与平衡验证实验", "e2": "多关节机械臂上给定点的位置、速度与加速度测量实验",
                     "e3": "机械臂推板推沙阻力与力矩的测量实验"}
_FIRST_STEPS = (
    ("prepare", "准备与概念"), ("condition", "选工况"), ("handcalc", "手算录入"), ("theory", "理论计算"), ("simulation", "仿真计算"))
_LAST_STEPS = (("real", "实验测量"), ("compare", "三方对照"), ("report", "实验结果汇总"))
# The steps of each experiment this software has, in order.
STEPS = {"e1": (*_FIRST_STEPS, ("calibration", "传感器标定"), *_LAST_STEPS), "e2": (*_FIRST_STEPS, *_LAST_STEPS),
         "e3": (*_FIRST_STEPS, *_LAST_STEPS)}
STEP_KEYS = {experiment: tuple(key for key, _ in steps) for experiment, steps in STEPS.items()}

DEFAULT_CONTROL_PORT = 8095
TOKEN_ENV = "FR5DESK_TOKEN"
WORK_ENV = "FR5DESK_WORK"
STATION_ENV = "FR5_STATION_CONFIG"
DEMO_ENV = "FR5DESK_DEMO"           # set by tests/desk_demo.py: arm and sensor are simulated
DEFAULT_STATION_PATH = Path.home() / ".config" / "fr5" / "station.toml"


def work_dir() -> Path:
    """``work/desk`` of the repository unless ``FR5DESK_WORK`` points elsewhere (tests)."""
    override = os.environ.get(WORK_ENV)
    return Path(override) if override else REPO_ROOT / "work" / "desk"


def station_path() -> Path:
    override = os.environ.get(STATION_ENV)
    return Path(override).expanduser() if override else DEFAULT_STATION_PATH


def demo() -> bool:
    """The arm and the sensor are not real: page and report say so."""
    return os.environ.get(DEMO_ENV) == "1"


def variant() -> Optional[Dict[str, str]]:
    """Which of several looks this checkout is; None for the software itself. Their windows and icons keep apart."""
    try:
        return json.loads(VARIANT_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def window_title() -> str:
    look = variant()
    return f"{APP_NAME}（{look['name']}）" if look else APP_NAME


def desktop_id() -> str:
    """The name by which the desktop finds the icon of a window (StartupWMClass in scripts/fr5-desk.desktop.in)."""
    look = variant()
    return f"fr5-desk-ui{look['id']}" if look else "fr5-desk-demo" if demo() else "fr5-desk"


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
