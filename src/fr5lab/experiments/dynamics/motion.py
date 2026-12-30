"""Prescribed plate motion as tip position in frame B: insertion, pause, push with smooth ends, lift.

The plate goes into the sand along its own plane, so an inclined plate cuts in without pushing sand
aside; it moves forward by depth / tan(rake angle) on the way and arrives at x = 0. `plate_path` is what
a simulation is given, `arm_tip_path` what the arm does, from above the box and back up.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np

from fr5lab.experiments.dynamics.presets import PushCase

HOLD, INSERT, PUSH, LIFT = 0, 1, 2, 3
PHASE_NAMES = {HOLD: "停留", INSERT: "插入", PUSH: "推进", LIFT: "抬出"}
SAMPLE_PERIOD_S = 0.008

# How the arm moves the plate (m, m/s, s).
ABOVE_WALL_M = 0.080        # the tip waits this high above the wall of the box: the weight of the self check hangs below it
NEAR_SAND_M = 0.005         # from here on slowly
AIR_SPEED, SAND_SPEED = 0.030, 0.010
AIR_RAMP_S, SAND_RAMP_S, PAUSE_S = 0.5, 0.5, 0.5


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


@dataclass(frozen=True)
class _Segment:
    """One straight move of the tip from (x, z), or a rest of `duration` when `distance` is 0."""
    phase: int
    duration: float
    x: float
    z: float
    ahead: float = 0.0          # direction, x and z
    up: float = 0.0
    distance: float = 0.0
    speed: float = 0.0
    ramp: float = 0.0


def _rest(duration: float, x: float, z: float) -> _Segment:
    return _Segment(HOLD, duration, x, z)


def _move(phase: int, x: float, z: float, ahead: float, up: float, distance: float, speed: float, ramp: float) -> _Segment:
    return _Segment(phase, move_time(distance, speed, ramp), x, z, ahead, up, distance, speed, ramp)


def _along_plate(case: PushCase) -> Tuple[float, float]:
    """x and z of the unit vector from the tip up the plate."""
    rake = math.radians(case.rake_deg)
    return 0.0 if case.rake_deg == 90.0 else -math.cos(rake), math.sin(rake)


def _sampled(segments: Sequence[_Segment], period_s: float = SAMPLE_PERIOD_S, exact: bool = False) -> PlatePath:
    """The moves at regular times; `exact` keeps the period and lets a move last up to one period longer."""
    rows = []
    begin = 0.0
    for number, item in enumerate(segments):
        count = max(1, int(math.ceil(item.duration / period_s - 1e-9)))
        spent = count * period_s if exact else item.duration
        last = number == len(segments) - 1
        for i in range(count + (1 if last else 0)):
            t = spent * i / count
            s, v = smooth_move(item.distance, item.speed, item.ramp, t) if item.distance > 0.0 else (0.0, 0.0)
            rows.append((begin + t, item.x + item.ahead * s, item.z + item.up * s, item.ahead * v, item.up * v, item.phase))
        begin += spent
    table = np.asarray(rows, dtype=float)
    return PlatePath(table[:, 0], table[:, 1], table[:, 2], table[:, 3], table[:, 4], table[:, 5].astype(int))


def plate_path(case: PushCase, *, settle_s: float = 0.2, insert_speed: float = 0.0, insert_gap: float = 0.005,
               pause_s: float = 0.5, insert_ramp_s: float = 0.2) -> PlatePath:
    """Tip path of one simulated push. `insert_speed` = 0 starts with the plate already at depth."""
    ahead, up = _along_plate(case)
    segments = []
    if insert_speed > 0.0:
        travel = (case.depth + insert_gap) / up
        segments += [_rest(settle_s, travel * ahead, insert_gap),
                     _move(INSERT, travel * ahead, insert_gap, -ahead, -up, travel, insert_speed, insert_ramp_s),
                     _rest(pause_s, 0.0, -case.depth)]
    else:
        segments.append(_rest(settle_s, 0.0, -case.depth))
    segments.append(_move(PUSH, 0.0, -case.depth, 1.0, 0.0, case.stroke, case.speed, case.ramp_s))
    return _sampled(segments)


def start_height(case: PushCase) -> float:
    """Height of the tip above the flat sand before and after a push."""
    return case.box.height - case.box.sand_depth + ABOVE_WALL_M


def _lift(case: PushCase, x: float, z: float) -> List[_Segment]:
    """Up along the plate to the start height, slowly while the tip is in the sand."""
    ahead, up = _along_plate(case)
    segments, top = [], start_height(case)
    if z < NEAR_SAND_M:
        travel = (NEAR_SAND_M - z) / up
        segments.append(_move(LIFT, x, z, ahead, up, travel, SAND_SPEED, SAND_RAMP_S))
        x, z = x + ahead * travel, NEAR_SAND_M
    if top - z > 1e-6:
        segments.append(_move(LIFT, x, z, ahead, up, (top - z) / up, AIR_SPEED, AIR_RAMP_S))
    return segments


def arm_tip_path(case: PushCase) -> PlatePath:
    """What the arm does in one go: down and into the sand, a pause, the push, a pause, up again.

    One sample every SAMPLE_PERIOD_S.
    """
    ahead, up = _along_plate(case)
    top, slow = start_height(case), (case.depth + NEAR_SAND_M) / up
    fast = (top - NEAR_SAND_M) / up
    return _sampled([
        _move(INSERT, (slow + fast) * ahead, top, -ahead, -up, fast, AIR_SPEED, AIR_RAMP_S),
        _move(INSERT, slow * ahead, NEAR_SAND_M, -ahead, -up, slow, SAND_SPEED, SAND_RAMP_S),
        _rest(PAUSE_S, 0.0, -case.depth),
        _move(PUSH, 0.0, -case.depth, 1.0, 0.0, case.stroke, case.speed, case.ramp_s),
        _rest(PAUSE_S, case.stroke, -case.depth),
        *_lift(case, case.stroke, -case.depth),
    ], exact=True)


def lift_path(case: PushCase, x: float, z: float) -> PlatePath:
    """Up from wherever a push was stopped, along the plate; ValueError when the tip is up already."""
    segments = _lift(case, x, z)
    if not segments:
        raise ValueError("推板已经在沙箱上方")
    return _sampled(segments, exact=True)
