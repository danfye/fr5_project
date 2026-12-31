"""Shared helpers for the repository-level tests.

The golden tests pin the observable behaviour of the model geometry, the trajectory
and the theory-only CLI output.
"""

import csv
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
WORK_ROOT = REPO_ROOT / "work"
WEB_INPUT_TRAJECTORY_DIR = WORK_ROOT / "fr5_web_input_trajectories"
WEB_INPUT_MODULE = "fr5lab.experiments.kinematics.web_input"

# Scheme 1 of the course guide: J2 at 3 deg/s for 10 s from [0,-90,90,0,20,0].
SCHEME1_INITIAL = [0.0, -90.0, 90.0, 0.0, 20.0, 0.0]
SCHEME1_SPEEDS_RAD_S = [0.0, 0.0523599, 0.0, 0.0, 0.0, 0.0]

# The right answers to the ten preparation questions of every experiment of the desktop software.
QUIZZES = {experiment: {f"q{number}": letter for number, letter in enumerate(letters, start=1)}
           for experiment, letters in (("e1", "acbbacbcab"), ("e2", "bacbcbacba"), ("e3", "bacbacbbac"))}


def csv_list(values: Sequence[float]) -> str:
    return ",".join(str(value) for value in values)


def run_theory_only(output_root: Path, experiment_name: str, ends: Sequence[float], duration: float,
                    speed_ramp: float = 0.15) -> subprocess.CompletedProcess:
    """Run the web-input kinematics CLI in theory-only mode for scheme 1."""
    command = [
        sys.executable, "-m", WEB_INPUT_MODULE,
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
