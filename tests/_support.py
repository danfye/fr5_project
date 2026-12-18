"""Shared helpers for the repository-level tests.

The tests in this directory pin today's observable behaviour (model geometry, web
trajectory, theory-only CLI output, 8094 HTTP contract) so the restructure in
docs/planning/正式研究准备_重构计划.md can be checked against it.
"""

import csv
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
KINEMATICS_DIR = REPO_ROOT / "src" / "kinematics"
WORK_ROOT = REPO_ROOT / "work"
WEB_INPUT_TRAJECTORY_DIR = WORK_ROOT / "fr5_web_input_trajectories"
WEB_INPUT_RUNNER = KINEMATICS_DIR / "run_fr5_web_input_kinematics_experiment_sync_ready.py"

# Scheme 1 of the course guide: J2 at 3 deg/s for 10 s from [0,-90,90,0,20,0].
SCHEME1_INITIAL = [0.0, -90.0, 90.0, 0.0, 20.0, 0.0]
SCHEME1_SPEEDS_RAD_S = [0.0, 0.0523599, 0.0, 0.0, 0.0, 0.0]


def add_kinematics_path() -> None:
    """Make the kinematics modules importable by bare name, as the runners do."""
    path = str(KINEMATICS_DIR)
    if path not in sys.path:
        sys.path.insert(0, path)


def csv_list(values: Sequence[float]) -> str:
    return ",".join(str(value) for value in values)


def run_theory_only(output_root: Path, experiment_name: str, ends: Sequence[float], duration: float,
                    speed_ramp: float = 0.15) -> subprocess.CompletedProcess:
    """Run the web-input kinematics CLI in theory-only mode for scheme 1."""
    command = [
        sys.executable, str(WEB_INPUT_RUNNER),
        "--experiment-name", experiment_name,
        "--output-root", str(output_root),
        "--mode", "theory-only",
        "--initial", csv_list(SCHEME1_INITIAL),
        "--joint-speeds", csv_list(SCHEME1_SPEEDS_RAD_S),
        "--start-times", csv_list([0] * 6),
        "--end-times", csv_list(ends),
        "--duration", str(duration),
        "--speed-ramp", str(speed_ramp),
    ]
    return subprocess.run(command, cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=300)


def remove_web_input_trajectories(prefix: str) -> None:
    """Delete the trajectory files the web-input runner writes under work/ for one run."""
    for path in WEB_INPUT_TRAJECTORY_DIR.glob(prefix + "*"):
        path.unlink()


def read_numeric_csv(path: Path) -> List[Dict[str, float]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [{key: float(value) for key, value in row.items()} for row in csv.DictReader(handle)]
