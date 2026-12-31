"""Experiment-2 conditions: the presets A, B and C, the ranges students may adjust, and checks.

All use the cycloidal law (rates and accelerations zero at both ends; see
:func:`fr5lab.trajectory.cycloidal_trajectory`), so the measured acceleration can be compared
with the theory, and start from the pose verified on the real arm on 2026-12-19.

- A: J1 alone, +60° in 4 s.
- B: J2 −40° and J3 +50° together in 3 s, so the J4 velocity is the sum of two joint
  contributions and its acceleration carries the coupling term. The angles differ so that the
  forearm turns (by 10°): with equal ones it only translates, and a mistake in its direction
  cosines goes unnoticed.
- C: J1 +60°, J2 −30° and J3 +40° together in 4 s. J4 comes 190 mm closer to the axis of J1 while
  J1 turns, so its acceleration has a Coriolis part of up to 101 mm/s².

Until 2026-12-31 the motions were small (A +15° in 2 s; B −15° and +10° in 2 s, start angles
±20°); the runs stored in work/verified/real_arm_2026* belong to those. The theoretical J4
acceleration peaks at about 200 to 240 mm/s² as it did then, so its noise of 10 to 12 mm/s² stays
within the 10 % criterion.

Students may change the amplitude of each moving joint (from 5° to :data:`AMPLITUDE_MAX_DEG`,
keeping its direction), the duration (1.5–5 s) and the start pose (each joint within ±10° of the
default), as long as

- the J4 acceleration peaks at 120 mm/s² or more, so that the measured one can be judged
  (:mod:`fr5lab.tolerance`);
- no joint turns faster than 40 °/s, the fastest that was possible with the small motions;
- the longest tool allowed on the flange (195 mm, the TCP) stays 50 mm above the plane the arm
  stands on. The arm itself does so everywhere in these ranges.

:func:`check` enforces this together with the soft limits and the ServoJ step limits. A teacher
may allow slow motions (up to 6 s) for trying out the arm; the acceleration is then not judged.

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

import numpy as np

from fr5lab.model import forward_kinematics
from fr5lab.rigid_body import point_motion
from fr5lab.robot import config as robot_config
from fr5lab.tolerance import ACCELERATION_MIN_PEAK_MM_S2, measured_is_judged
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
AMPLITUDE_MIN_DEG = 5.0
AMPLITUDE_MAX_DEG = (60.0, 40.0, 50.0)          # J1, J2, J3
DURATION_RANGE_S = (1.5, 5.0)
SLOW_DURATION_S = 6.0                 # longest duration when the teacher allows slow motions
START_RANGE_DEG = 10.0
MAX_RATE_DEG_S = 40.0
LOWEST_TOOL_MM = 50.0                 # height of the TCP over the plane the arm stands on
HEIGHT_CHECK_EVERY = 5                # samples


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
    "A": Preset("A", "工况 A：J1 单关节摆线", "J1 单独转动，观察 J4 的速度以及切向、向心加速度。",
                START_DEG, (60.0, 0.0, 0.0, 0.0, 0.0, 0.0), 4.0),
    "B": Preset("B", "工况 B：J2、J3 同步摆线", "J2、J3 同时转动，观察速度的合成和两个关节对加速度的共同影响。",
                START_DEG, (0.0, -40.0, 50.0, 0.0, 0.0, 0.0), 3.0),
    "C": Preset("C", "工况 C：J1、J2、J3 同步摆线", "J1、J2、J3 同时转动，观察 J4 的科氏加速度。",
                START_DEG, (60.0, -30.0, 40.0, 0.0, 0.0, 0.0), 4.0),
}


def amplitude_range_deg(joint: int) -> Tuple[float, float]:
    """Smallest and largest angle a joint (0 for J1) may turn by."""
    return AMPLITUDE_MIN_DEG, AMPLITUDE_MAX_DEG[joint]


def start_range_deg(base: Preset) -> Tuple[Tuple[float, float], ...]:
    """Start angles of each joint a student may choose, rounded inward to the 0.1° the form shows.

    The form and the check use these same numbers, so an angle shown as the limit is accepted.
    """
    return tuple((math.ceil(round((value - START_RANGE_DEG) * 10, 6)) / 10,
                  math.floor(round((value + START_RANGE_DEG) * 10, 6)) / 10) for value in base.start_deg)


def duration_range_s(allow_slow: bool = False) -> Tuple[float, float]:
    return DURATION_RANGE_S[0], SLOW_DURATION_S if allow_slow else DURATION_RANGE_S[1]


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
            reach = math.copysign(amplitude_range_deg(joint)[1], base.delta_deg[joint]) if base.delta_deg[joint] else 0.0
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


def peak_acceleration(trajectory: JointTrajectory, point: str = "J4") -> float:
    """Largest theoretical acceleration of the point along the trajectory, mm/s²."""
    return max(float(np.linalg.norm(point_motion(forward_kinematics(q), qd, qdd, point).acceleration))
               for q, qd, qdd in zip(trajectory.q_deg, trajectory.qd_deg_s, trajectory.qdd_deg_s2))


def longest_duration_s(trajectory: JointTrajectory, duration_s: float) -> float:
    """Longest duration (0.1 s steps) at which the same motion still accelerates enough to be judged.

    The peak acceleration falls with the square of the duration. It is taken a hair lower, because the
    samples of a motion with another duration do not meet the peak at the same place.
    """
    return math.floor(10 * duration_s * math.sqrt(0.9998 * peak_acceleration(trajectory) / ACCELERATION_MIN_PEAK_MM_S2)) / 10


def check(item: Condition, allow_slow: bool = False) -> Planned:
    """Allowed ranges, soft limits, then ServoJ step limits and a large enough acceleration of the trajectory.

    A value outside its range ends the check: what the rest would advise could lie outside the ranges too.
    The messages use the names of the desktop software's form (转角, 时长, 起始角度) and are shown there.
    """
    planned = Planned(item)
    base = PRESETS[item.preset]
    outside = [f"J{joint + 1} 转角 {_deg(abs(item.delta_deg[joint]))}，允许 {_deg(low)}～{_deg(high)}"
               for joint, (low, high) in ((joint, amplitude_range_deg(joint)) for joint in base.moving_joints)
               if not low <= abs(item.delta_deg[joint]) <= high]
    planned.checks.append(Check("幅度范围", not outside, "；".join(outside)))
    low, high = duration_range_s(allow_slow)
    planned.checks.append(Check("时长范围", low <= item.duration_s <= high,
                                f"时长 {item.duration_s:g} s，允许 {low:g}～{high:g} s"))
    outside = [f"J{joint + 1} 起始角度 {_deg(value)}，允许 {_deg(low)}～{_deg(high)}"
               for joint, (value, (low, high)) in enumerate(zip(item.start_deg, start_range_deg(base)))
               if not low <= value <= high]
    planned.checks.append(Check("起始位形范围", not outside, "；".join(outside)))
    outside = _outside_limits(item)
    if outside:
        planned.checks.append(Check("软限位", False, "；".join(outside)))
    if not all(check.ok for check in planned.checks):
        return planned
    planned.checks.append(Check("软限位", True, "各关节都在允许的角度范围内"))
    trajectory = item.trajectory()
    max_rate = min(MAX_RATE_DEG_S, robot_config.MAX_SERVO_RATE_DEG_S)
    max_accel = robot_config.MAX_SERVO_ACCEL_DEG_S2
    try:
        validate_servo_steps(trajectory.q_deg, max_rate, max_accel)
    except ValueError:
        rate, accel = servo_step_peaks(trajectory.q_deg)
        what = (f"最大角速度 {rate:.0f} °/s，允许 {max_rate:g} °/s" if rate > max_rate
                else f"最大角加速度 {accel:.0f} °/s²，允许 {max_accel:g} °/s²")
        planned.checks.append(Check("伺服步进", False, f"关节转得太快（{what}），请加长时长或减小转角"))
        return planned
    planned.checks.append(Check("伺服步进", True, f"角速度不超过 {max_rate:g} °/s，角加速度不超过 {max_accel:g} °/s²"))
    lowest = min(float(forward_kinematics(q).point("tcp")[2]) for q in trajectory.q_deg[::HEIGHT_CHECK_EVERY])
    if lowest < LOWEST_TOOL_MM:         # only J3 lowers it, and J2 lifts it
        planned.checks.append(Check("离台面高度", False, "机械臂末端离台面太近，请减小 J3 转角或加大 J2 转角"))
        return planned
    planned.trajectory = trajectory
    if measured_is_judged("acceleration", peak_acceleration(trajectory)):
        message = ""
    elif allow_slow:
        message = "动作较慢，加速度不作判定"
    elif (longest := longest_duration_s(trajectory, item.duration_s)) < DURATION_RANGE_S[0]:
        # The first moving joint: in condition B the rotation of J3 partly cancels that of J2.
        message = f"转角太小，加速度测不准，请加大 J{base.moving_joints[0] + 1} 转角"
    else:
        message = f"动作太慢，加速度测不准，这组参数的时长最长 {longest:g} s"
    planned.checks.append(Check("加速度大小", not message, message, blocking=not allow_slow))
    return planned
