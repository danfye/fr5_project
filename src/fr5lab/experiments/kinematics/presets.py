"""Experiment-2 conditions: the presets A and B, the ranges students may adjust, and checks.

Both conditions use the cycloidal law (rates and accelerations zero at both ends; see
:func:`fr5lab.trajectory.cycloidal_trajectory`), so the measured acceleration can be compared
with the theory.

- A: J1 alone, +15° in 2 s from the start pose verified on the real arm on 2026-12-19
  (work/verified/real_arm_20261219, ``accel_j1_cycloid_r4``).
- B: J2 −15° and J3 +15° together in 2 s from the same start pose, so the J4 velocity is
  the sum of two joint contributions and its acceleration carries the coupling term. Run on
  the real arm on 2026-12-20 (work/verified/real_arm_20261220): in 3 s the J4 acceleration
  peaks at only 78 mm/s², so the ~9 mm/s² RMS noise of the measured acceleration came to
  13–15 % of the peak, over the 10 % criterion; in 2 s (peak 175 mm/s²) it is 4.9–5.3 % and
  every criterion passes.

Students may change the amplitude of each moving joint (5°–30°, keeping its direction), the
duration (1.5–6 s) and the start pose (each joint within ±20° of the default). The ranges are
hints for the form; whether a condition may run is decided by :func:`check`, i.e. by the
soft limits and the ServoJ step limits the real arm enforces.

A condition is identified by its fingerprint: the first 12 hex digits of the SHA-256 of its
canonical parameters. Theory, simulation and real-arm results are stored under it, so any
change of a parameter gives a new fingerprint.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from fr5lab.robot import config as robot_config
from fr5lab.trajectory import (
    JOINT_LIMITS_DEG,
    JointTrajectory,
    cycloidal_trajectory,
    servo_step_peaks,
    validate_servo_steps,
)

EXPERIMENT = "kinematics"
PROFILE = "cycloidal"
START_DEG = (6.545, -59.43, 35.74, -67.68, -85.87, -136.24)
AMPLITUDE_RANGE_DEG = (5.0, 30.0)
DURATION_RANGE_S = (1.5, 6.0)
START_RANGE_DEG = 20.0


@dataclass(frozen=True)
class Preset:
    key: str
    name: str
    summary: str
    start_deg: Tuple[float, ...]
    delta_deg: Tuple[float, ...]
    duration_s: float

    @property
    def moving_joints(self) -> Tuple[int, ...]:
        return tuple(index for index, value in enumerate(self.delta_deg) if value != 0.0)


PRESETS: Dict[str, Preset] = {
    "A": Preset("A", "工况 A：J1 单关节摆线", "J1 单独转动，观察 J4 的速度以及切向、法向加速度。",
                START_DEG, (15.0, 0.0, 0.0, 0.0, 0.0, 0.0), 2.0),
    "B": Preset("B", "工况 B：J2、J3 同步摆线", "J2、J3 同时转动，观察速度的合成和两个关节对加速度的共同影响。",
                START_DEG, (0.0, -15.0, 15.0, 0.0, 0.0, 0.0), 2.0),
}


def start_range_deg(base: Preset) -> Tuple[Tuple[float, float], ...]:
    """Start angles of each joint a student may choose, rounded inward to the 0.1° the form shows.

    The form and the check use these same numbers, so an angle shown as the limit is accepted.
    """
    return tuple((math.ceil(round((value - START_RANGE_DEG) * 10, 6)) / 10,
                  math.floor(round((value + START_RANGE_DEG) * 10, 6)) / 10) for value in base.start_deg)


def travel_range_deg(margin_deg: float = robot_config.START_POSE_TOLERANCE_DEG) -> Tuple[Tuple[float, float], ...]:
    """The joint angles any allowed condition can use: every start angle plus the largest amplitude.

    The desktop software moves the arm only inside this range. ``margin_deg`` lets an arm that stopped
    within the start tolerance of an edge be moved back.
    """
    ranges = []
    for joint in range(6):
        low, high = math.inf, -math.inf
        for base in PRESETS.values():
            start_low, start_high = start_range_deg(base)[joint]
            reach = math.copysign(AMPLITUDE_RANGE_DEG[1], base.delta_deg[joint]) if base.delta_deg[joint] else 0.0
            low, high = min(low, start_low + min(reach, 0.0)), max(high, start_high + max(reach, 0.0))
        ranges.append((round(low - margin_deg, 6), round(high + margin_deg, 6)))
    return tuple(ranges)


@dataclass(frozen=True)
class Condition:
    """A preset with the student's adjustments; every value in degrees and seconds."""

    preset: str
    start_deg: Tuple[float, ...]
    delta_deg: Tuple[float, ...]
    duration_s: float

    def canonical(self) -> Dict[str, object]:
        return {
            "experiment": EXPERIMENT,
            "profile": PROFILE,
            "preset": self.preset,
            "start_deg": [round(float(value), 6) for value in self.start_deg],
            "delta_deg": [round(float(value), 6) for value in self.delta_deg],
            "duration_s": round(float(self.duration_s), 6),
        }

    @property
    def fingerprint(self) -> str:
        text = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]

    @property
    def end_deg(self) -> Tuple[float, ...]:
        return tuple(start + delta for start, delta in zip(self.start_deg, self.delta_deg))

    def trajectory(self) -> JointTrajectory:
        return cycloidal_trajectory(self.start_deg, self.delta_deg, self.duration_s)


@dataclass
class Check:
    name: str
    ok: bool
    message: str
    blocking: bool = True


@dataclass
class Planned:
    condition: Condition
    checks: List[Check] = field(default_factory=list)
    trajectory: Optional[JointTrajectory] = None

    @property
    def ok(self) -> bool:
        return self.trajectory is not None and all(check.ok for check in self.checks if check.blocking)


def condition(preset: str, amplitudes_deg: Optional[Sequence[float]] = None, duration_s: Optional[float] = None,
              start_deg: Optional[Sequence[float]] = None) -> Condition:
    """The preset with optional adjustments; ``amplitudes_deg`` are magnitudes of the moving joints in order."""
    if preset not in PRESETS:
        raise ValueError(f"没有工况 {preset!r}，可选 {'、'.join(PRESETS)}。")
    base = PRESETS[preset]
    delta = list(base.delta_deg)
    if amplitudes_deg is not None:
        if len(amplitudes_deg) != len(base.moving_joints):
            raise ValueError(f"工况 {preset} 有 {len(base.moving_joints)} 个运动关节，需要同样多个幅度。")
        for joint, amplitude in zip(base.moving_joints, amplitudes_deg):
            sign = 1.0 if base.delta_deg[joint] > 0 else -1.0
            delta[joint] = sign * abs(float(amplitude))
    start = tuple(float(value) for value in (start_deg if start_deg is not None else base.start_deg))
    if len(start) != 6:
        raise ValueError("起始位形必须是 6 个关节角。")
    return Condition(preset, start, tuple(delta), float(duration_s if duration_s is not None else base.duration_s))


def _deg(value: float) -> str:
    return f"{value:g}°".replace("-", "−")


def _outside_limits(item: Condition) -> List[str]:
    """Joints whose start or end angle lies outside the controller soft limits, in the form's words."""
    return [f"J{joint + 1} {name}角度 {_deg(value)}，机械臂只能到 {_deg(low)}～{_deg(high)}"
            for name, pose in (("起始", item.start_deg), ("终止", item.end_deg))
            for joint, (value, (low, high)) in enumerate(zip(pose, JOINT_LIMITS_DEG)) if not low <= value <= high]


def check(item: Condition) -> Planned:
    """Range hints, soft limits, ServoJ step limits; the trajectory when it can be built.

    The messages use the names of the desktop software's form (转角, 时长, 起始角度) and are shown there.
    """
    planned = Planned(item)
    base = PRESETS[item.preset]
    low, high = AMPLITUDE_RANGE_DEG
    unusual = [f"J{joint + 1} 转角 {_deg(abs(item.delta_deg[joint]))}，建议 {_deg(low)}～{_deg(high)}"
               for joint in base.moving_joints if not low <= abs(item.delta_deg[joint]) <= high]
    planned.checks.append(Check("幅度范围", not unusual, "；".join(unusual), blocking=False))
    low, high = DURATION_RANGE_S
    planned.checks.append(Check("时长范围", low <= item.duration_s <= high,
                                f"时长 {item.duration_s:g} s，建议 {low:g}～{high:g} s", blocking=False))
    unusual = [f"J{joint + 1} 起始角度 {_deg(value)}，建议 {_deg(low)}～{_deg(high)}"
               for joint, (value, (low, high)) in enumerate(zip(item.start_deg, start_range_deg(base)))
               if not low <= value <= high]
    planned.checks.append(Check("起始位形范围", not unusual, "；".join(unusual), blocking=False))
    outside = _outside_limits(item)
    if outside:
        planned.checks.append(Check("软限位", False, "；".join(outside)))
        return planned
    try:
        trajectory = item.trajectory()
    except ValueError as error:
        planned.checks.append(Check("时长", False, "时长必须大于 0" if item.duration_s <= 0 else str(error)))
        return planned
    planned.checks.append(Check("软限位", True, "各关节都在允许的角度范围内"))
    max_rate, max_accel = robot_config.MAX_SERVO_RATE_DEG_S, robot_config.MAX_SERVO_ACCEL_DEG_S2
    try:
        validate_servo_steps(trajectory.q_deg, max_rate, max_accel)
    except ValueError:
        rate, accel = servo_step_peaks(trajectory.q_deg)
        what = (f"最大角速度 {rate:.0f} °/s，允许 {max_rate:g} °/s" if rate > max_rate
                else f"最大角加速度 {accel:.0f} °/s²，允许 {max_accel:g} °/s²")
        planned.checks.append(Check("伺服步进", False, f"关节转得太快（{what}），请加长时长或减小转角"))
        return planned
    planned.checks.append(Check("伺服步进", True, f"角速度不超过 {max_rate:g} °/s，角加速度不超过 {max_accel:g} °/s²"))
    planned.trajectory = trajectory
    return planned
