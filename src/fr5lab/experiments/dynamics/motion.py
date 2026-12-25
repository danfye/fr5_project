"""Prescribed plate motion: (optional) insertion, pause, push with smooth ends, as tip position in frame B.

The plate goes into the sand along its own plane, so an inclined plate cuts in without pushing sand
aside; it moves forward by depth / tan(rake angle) on the way and arrives at x = 0.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

import numpy as np

from fr5lab.experiments.dynamics.presets import PushCase

HOLD, INSERT, PUSH = 0, 1, 2
PHASE_NAMES = {HOLD: "停留", INSERT: "插入", PUSH: "推进"}
SAMPLE_PERIOD_S = 0.008


@dataclass(frozen=True)
class PlatePath:
    time_s: np.ndarray
    x: np.ndarray
    z: np.ndarray
    vx: np.ndarray
    vz: np.ndarray
    phase: np.ndarray

    def save(self, path: Path) -> Path:
        np.savetxt(path, np.column_stack([self.time_s, self.x, self.z, self.vx, self.vz, self.phase]),
                   delimiter=",", header="t,x,z,vx,vz,phase", comments="", fmt=["%.6f"] + ["%.9f"] * 4 + ["%d"])
        return path


def smooth_move(distance: float, speed: float, ramp_s: float, t: float) -> Tuple[float, float]:
    """Displacement and speed at time t of a move with cycloidal start and stop ramps."""
    ramp = min(ramp_s, distance / speed)
    cruise = distance / speed - ramp
    total = cruise + 2.0 * ramp

    def start(u: float) -> Tuple[float, float]:
        w = math.pi / ramp
        return speed * (u - math.sin(w * u) / w) / 2.0, speed * (1.0 - math.cos(w * u)) / 2.0

    if t <= 0.0:
        return 0.0, 0.0
    if t >= total:
        return distance, 0.0
    if t < ramp:
        return start(t)
    if t <= ramp + cruise:
        return speed * (t - ramp / 2.0), speed
    s, v = start(total - t)
    return distance - s, v


def move_time(distance: float, speed: float, ramp_s: float) -> float:
    return distance / speed + min(ramp_s, distance / speed)


def plate_path(case: PushCase, *, settle_s: float = 0.2, insert_speed: float = 0.0, insert_gap: float = 0.005,
               pause_s: float = 0.5, insert_ramp_s: float = 0.2) -> PlatePath:
    """Tip path of one push. `insert_speed` = 0 starts with the plate already at depth."""
    rake = math.radians(case.rake_deg)
    down, forward = math.sin(rake), 0.0 if case.rake_deg == 90.0 else math.cos(rake)
    segments: List[Tuple[int, float, float, float, float, float, float]] = []
    # (phase, duration, x0, z0, distance, speed, ramp)
    if insert_speed > 0.0:
        travel = (case.depth + insert_gap) / down
        segments.append((HOLD, settle_s, -travel * forward, insert_gap, 0.0, 0.0, 0.0))
        segments.append((INSERT, move_time(travel, insert_speed, insert_ramp_s), -travel * forward, insert_gap, travel,
                         insert_speed, insert_ramp_s))
        segments.append((HOLD, pause_s, 0.0, -case.depth, 0.0, 0.0, 0.0))
    else:
        segments.append((HOLD, settle_s, 0.0, -case.depth, 0.0, 0.0, 0.0))
    segments.append((PUSH, move_time(case.stroke, case.speed, case.ramp_s), 0.0, -case.depth, case.stroke,
                     case.speed, case.ramp_s))

    rows = []
    begin = 0.0
    for number, (phase, duration, x0, z0, distance, speed, ramp) in enumerate(segments):
        count = max(1, int(math.ceil(duration / SAMPLE_PERIOD_S - 1e-9)))
        last = number == len(segments) - 1
        for i in range(count + (1 if last else 0)):
            t = duration * i / count
            s, v = smooth_move(distance, speed, ramp, t) if distance > 0.0 else (0.0, 0.0)
            ahead, below = (forward, down) if phase == INSERT else (1.0, 0.0)
            rows.append((begin + t, x0 + ahead * s, z0 - below * s, ahead * v, -below * v, phase))
        begin += duration
    table = np.asarray(rows, dtype=float)
    return PlatePath(table[:, 0], table[:, 1], table[:, 2], table[:, 3], table[:, 4], table[:, 5].astype(int))
