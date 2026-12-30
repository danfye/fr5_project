"""Joint trajectories sampled every 8 ms, with joint rates and soft-limit checks.

Two motion descriptions produce trajectories with analytic rates:

* web input (``web_input`` and the simulation ``simulate.py``): each joint has a speed, a start time
  and an end time. It ramps up smoothly over ``speed_ramp`` seconds, cruises, and
  holds its angle from its end time on.
* synchronous trapezoid: all joints accelerate, cruise and decelerate together.
* synchronous cycloid: all joints move rest to rest on the cycloidal law, whose
  acceleration is continuous (for measuring the acceleration, see ``cycloidal_trajectory``).

Any other angle sequence gets its rates from central differences (式 4.2-8, 4.2-11b).

Trajectory files hold one pose per line: six comma-separated angles in degrees, the
format the ServoJ loop sends to the arm. The rates go to a separate CSV, so the
theory can use the analytic values.

A run stopped at point k continues with a half-cosine stop ramp from that point's angle and
analytic rate (``stop_ramp``, ``plan_stop_ramps``; UI spec docs/frontend/桌面实验软件界面规格.md §6.3).
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence, Tuple

import numpy as np

from fr5lab.data import central_difference, second_difference
from fr5lab.model import JOINT_LIMITS_DEG, NUM_JOINTS

SAMPLE_PERIOD_S = 0.008
RATES_ANALYTIC = "analytic"
RATES_CENTRAL_DIFFERENCE = "central-difference"
_EPS = 1e-12


@dataclass(frozen=True)
class JointTrajectory:
    """Joint angles and rates at t = k * sample_period, k = 0..N-1; arrays are (N, 6)."""

    q_deg: np.ndarray
    qd_deg_s: np.ndarray
    qdd_deg_s2: np.ndarray
    sample_period: float = SAMPLE_PERIOD_S
    rates_source: str = RATES_ANALYTIC

    @property
    def time_s(self) -> np.ndarray:
        return np.arange(len(self.q_deg)) * self.sample_period

    @property
    def duration_s(self) -> float:
        return (len(self.q_deg) - 1) * self.sample_period


# Validation -----------------------------------------------------------------------


def validate_pose(label: str, values: Sequence[float]) -> None:
    """Raise ValueError if a pose lies outside the controller soft limits."""
    for index, value in enumerate(values):
        low, high = JOINT_LIMITS_DEG[index]
        if not low <= value <= high:
            raise ValueError(f"{label}中 J{index + 1}={value} 超出范围，允许范围为 [{low}, {high}]。")


def validate_angles(q_deg: Sequence[Sequence[float]]) -> None:
    """Raise ValueError naming the first trajectory row outside the soft limits."""
    for row, pose in enumerate(q_deg, start=1):
        validate_pose(f"轨迹第 {row} 行", pose)


def servo_step_peaks(q_deg: np.ndarray, sample_period: float = SAMPLE_PERIOD_S) -> Tuple[float, float]:
    """Largest joint rate (°/s) and acceleration (°/s²) the ServoJ stream asks for, step by step.

    The arm stands at the first pose before the stream and stays at the last after it, so the
    poses are padded with them: a trajectory that starts or stops at speed shows up as a jump.
    """
    q_deg = np.asarray(q_deg, dtype=float)
    padded = np.concatenate([q_deg[:1], q_deg, q_deg[-1:]])
    rate = np.diff(padded, axis=0) / sample_period
    accel = np.diff(padded, n=2, axis=0) / sample_period**2
    return float(np.abs(rate).max()), float(np.abs(accel).max())


def validate_servo_steps(q_deg: np.ndarray, max_rate_deg_s: float, max_accel_deg_s2: float,
                         sample_period: float = SAMPLE_PERIOD_S) -> None:
    """Reject a trajectory whose ServoJ steps exceed the given joint rate or acceleration."""
    rate, accel = servo_step_peaks(q_deg, sample_period)
    if rate > max_rate_deg_s:
        raise ValueError(f"轨迹逐步角速度最大 {rate:.1f} °/s，超过实验上限 {max_rate_deg_s:g} °/s；请加长运动时间。")
    if accel > max_accel_deg_s2:
        raise ValueError(f"轨迹逐步角加速度最大 {accel:.0f} °/s²，超过实验上限 {max_accel_deg_s2:g} °/s²；"
                         "请加长加减速时间，或让已有轨迹从静止开始、回到静止结束。")


def validate_phase_times(accel_s: float, cruise_s: float, decel_s: float) -> None:
    if accel_s <= 0:
        raise ValueError("加速时间必须大于0。")
    if decel_s <= 0:
        raise ValueError("减速时间必须大于0。")
    if cruise_s < 0:
        raise ValueError("匀速时间不能小于0。")


def validate_web_inputs(
    initial_deg: Sequence[float],
    speeds_rad_s: Sequence[float],
    starts_s: Sequence[float],
    ends_s: Sequence[float],
    duration_s: float,
    speed_ramp_s: float,
    joint_limit_deg: float,
) -> None:
    validate_pose("初始姿态", initial_deg)
    if duration_s <= 0:
        raise ValueError("--duration 必须大于 0。")
    if speed_ramp_s < 0:
        raise ValueError("--speed-ramp 不能小于 0。")
    if joint_limit_deg <= 0:
        raise ValueError("--joint-limit-deg 必须大于 0。")
    for index, (start, end) in enumerate(zip(starts_s, ends_s), start=1):
        if start < 0 or end < 0:
            raise ValueError(f"J{index} start/end time 不能小于 0。")
        if end + _EPS < start:
            raise ValueError(f"J{index} end time 不能早于 start time。")
        if end > duration_s + _EPS:
            raise ValueError(f"J{index} end time 不能超过 duration。")
    for index, speed in enumerate(speeds_rad_s, start=1):
        if not math.isfinite(speed):
            raise ValueError(f"J{index} speed 不是有效数字。")


# Web input ------------------------------------------------------------------------


def web_joint_motion(
    speed_rad_s: float,
    start_s: float,
    stop_s: float,
    speed_ramp_s: float,
    limit_rad: float,
    t: float,
) -> Tuple[float, float, float]:
    """Angle (rad) relative to the initial pose, rate (rad/s) and acceleration (rad/s^2) of one joint.

    During the ramp, u = (t - start_s) / speed_ramp_s, the rate is w (3u^2 - 2u^3) and the
    angle w T (u^3 - u^4 / 2); afterwards the joint cruises at w. The joint moves only
    for start_s < t < stop_s, and stops for good where the angle reaches +-limit_rad.
    """
    local = min(t, stop_s) - start_s
    if local <= 0.0:
        return 0.0, 0.0, 0.0
    in_ramp = speed_ramp_s > _EPS and local < speed_ramp_s
    if speed_ramp_s <= _EPS:
        angle = speed_rad_s * local
    elif in_ramp:
        u = local / speed_ramp_s
        angle = speed_rad_s * speed_ramp_s * (u**3 - 0.5 * u**4)
    else:
        angle = speed_rad_s * (local - 0.5 * speed_ramp_s)
    clipped = max(-limit_rad, min(limit_rad, angle))
    if t >= stop_s or abs(angle) >= limit_rad:
        return clipped, 0.0, 0.0
    if in_ramp:
        u = local / speed_ramp_s
        return clipped, speed_rad_s * u * u * (3.0 - 2.0 * u), 6.0 * speed_rad_s * u * (1.0 - u) / speed_ramp_s
    return clipped, speed_rad_s, 0.0


def web_input_trajectory(
    initial_deg: Sequence[float],
    speeds_rad_s: Sequence[float],
    starts_s: Sequence[float],
    ends_s: Sequence[float],
    duration_s: float,
    speed_ramp_s: float = 0.2,
    joint_limit_deg: float = 90.0,
) -> JointTrajectory:
    """Sample the web-input motion every 8 ms from 0 to duration_s (rounded to whole samples)."""
    step_count = max(1, round(duration_s / SAMPLE_PERIOD_S))
    sampled_duration = step_count * SAMPLE_PERIOD_S
    limit_rad = math.radians(joint_limit_deg)
    shape = (step_count + 1, NUM_JOINTS)
    q_deg, qd_deg_s, qdd_deg_s2 = np.empty(shape), np.empty(shape), np.empty(shape)
    for step in range(step_count + 1):
        t = step * SAMPLE_PERIOD_S
        for joint in range(NUM_JOINTS):
            angle, rate, accel = web_joint_motion(
                speeds_rad_s[joint],
                starts_s[joint],
                min(sampled_duration, ends_s[joint]),
                speed_ramp_s,
                limit_rad,
                t,
            )
            q_deg[step, joint] = initial_deg[joint] + math.degrees(angle)
            qd_deg_s[step, joint] = math.degrees(rate)
            qdd_deg_s2[step, joint] = math.degrees(accel)
    validate_angles(q_deg)
    return JointTrajectory(q_deg, qd_deg_s, qdd_deg_s2)


# Synchronous trapezoid ------------------------------------------------------------


def _trapezoid_fraction(t: float, accel_s: float, cruise_s: float, decel_s: float) -> Tuple[float, float, float]:
    """Travelled fraction of the move and its first and second time derivatives."""
    total = accel_s + cruise_s + decel_s
    t = max(0.0, min(t, total))
    effective = cruise_s + 0.5 * accel_s + 0.5 * decel_s
    if t <= accel_s:
        fraction = 0.5 * (t**2 / accel_s) / effective
    elif t <= accel_s + cruise_s:
        fraction = (0.5 * accel_s + (t - accel_s)) / effective
    else:
        t_decel = t - accel_s - cruise_s
        fraction = (0.5 * accel_s + cruise_s + t_decel - 0.5 * (t_decel**2 / decel_s)) / effective
    # Rates are right-continuous: a phase boundary takes the value of the phase it starts.
    if t < accel_s:
        return fraction, t / accel_s / effective, 1.0 / accel_s / effective
    if t < accel_s + cruise_s:
        return fraction, 1.0 / effective, 0.0
    if t < total:
        t_decel = t - accel_s - cruise_s
        return fraction, (1.0 - t_decel / decel_s) / effective, -1.0 / decel_s / effective
    return fraction, 0.0, 0.0


def trapezoid_trajectory(
    start_deg: Sequence[float],
    delta_deg: Sequence[float],
    accel_s: float,
    cruise_s: float,
    decel_s: float,
) -> JointTrajectory:
    """All joints start and stop together; each travels delta_deg with a trapezoidal speed profile."""
    validate_phase_times(accel_s, cruise_s, decel_s)
    total = accel_s + cruise_s + decel_s
    step_count = max(1, round(total / SAMPLE_PERIOD_S))
    start = np.asarray(start_deg, dtype=float)
    delta = np.asarray(delta_deg, dtype=float)
    rows = [_trapezoid_fraction(min(step * SAMPLE_PERIOD_S, total), accel_s, cruise_s, decel_s)
            for step in range(step_count + 1)]
    fraction, rate, accel = (np.array(column)[:, None] for column in zip(*rows))
    q_deg = start + delta * fraction
    q_deg[-1] = start + delta
    validate_angles(q_deg)
    return JointTrajectory(q_deg, delta * rate, delta * accel)


# Synchronous cycloid -------------------------------------------------------------


def cycloidal_trajectory(start_deg: Sequence[float], delta_deg: Sequence[float], duration_s: float) -> JointTrajectory:
    """All joints start and stop together on the cycloidal law q = q0 + Δ (τ - sin 2πτ / 2π), τ = t / T.

    The rate Δ/T (1 - cos 2πτ) and the acceleration 2πΔ/T² sin 2πτ are continuous and zero at
    both ends; peak rate 2Δ/T, peak acceleration 2πΔ/T². The trapezoid's acceleration jumps at
    each phase boundary, which neither the arm nor a filtered estimate of its measured
    acceleration can follow, so the acceleration comparison uses this profile.
    """
    if duration_s <= 0:
        raise ValueError("摆线轨迹的总时间必须大于 0。")
    step_count = max(1, math.ceil(duration_s / SAMPLE_PERIOD_S - 1e-9))  # the last sample reaches τ = 1
    tau = np.minimum(np.arange(step_count + 1) * SAMPLE_PERIOD_S / duration_s, 1.0)[:, None]
    start = np.asarray(start_deg, dtype=float)
    delta = np.asarray(delta_deg, dtype=float)
    angle = 2.0 * math.pi * tau
    q_deg = start + delta * (tau - np.sin(angle) / (2.0 * math.pi))
    q_deg[-1] = start + delta
    validate_angles(q_deg)
    return JointTrajectory(
        q_deg,
        delta / duration_s * (1.0 - np.cos(angle)),
        delta * 2.0 * math.pi / duration_s**2 * np.sin(angle),
    )


# Arbitrary angle sequences --------------------------------------------------------


def from_angles(q_deg: np.ndarray, sample_period: float = SAMPLE_PERIOD_S) -> JointTrajectory:
    """Trajectory whose rates are central differences of the angles."""
    q_deg = np.asarray(q_deg, dtype=float)
    time_s = np.arange(len(q_deg)) * sample_period
    return JointTrajectory(
        q_deg,
        central_difference(q_deg, time_s),
        second_difference(q_deg, time_s),
        sample_period,
        RATES_CENTRAL_DIFFERENCE,
    )


# Controlled stop ------------------------------------------------------------------

# Default stop deceleration (half of fr5lab.robot.config.MAX_SERVO_ACCEL_DEG_S2) and shortest ramp.
DEFAULT_STOP_ACCEL_DEG_S2 = 500.0
DEFAULT_STOP_RAMP_MIN_S = 0.1


@dataclass(frozen=True)
class StopRamp:
    """The ServoJ points that replace trajectory point k and bring every joint to rest.

    ``q_deg`` holds q(t) at t = 0, dt, ..., T: its first row is the trajectory's point k, its
    last row is where the arm stops. ``peak_decel_deg_s2`` is the half-cosine's peak π·max|q̇_k|/(2T).
    """

    k: int
    q_deg: np.ndarray
    duration_s: float
    peak_decel_deg_s2: float


def stop_ramp_duration(qd_deg_s: Sequence[float], stop_accel_deg_s2: float, min_duration_s: float) -> float:
    """T = max(min_duration_s, π·max|q̇|/(2·a_stop)): the half-cosine ramp whose peak deceleration is a_stop."""
    peak_rate = float(np.max(np.abs(qd_deg_s)))
    return max(min_duration_s, math.pi * peak_rate / (2.0 * stop_accel_deg_s2))


def stop_ramp(q_deg: Sequence[float], qd_deg_s: Sequence[float], duration_s: float,
              sample_period: float = SAMPLE_PERIOD_S) -> np.ndarray:
    """Half-cosine stop from angle q and rate q̇, sampled every period; T is rounded up to whole samples.

    v(t) = q̇ (1 + cos πt/T) / 2 and q(t) = q + (q̇/2)(t + (T/π) sin πt/T) for 0 ≤ t ≤ T: the rate starts
    at q̇ with zero deceleration and ends at zero, the arm stops q̇·T/2 further on.
    """
    steps = max(1, math.ceil(duration_s / sample_period - 1e-9))
    duration = steps * sample_period
    t = (np.arange(steps + 1) * sample_period)[:, None]
    q = np.asarray(q_deg, dtype=float)
    qd = np.asarray(qd_deg_s, dtype=float)
    return q + 0.5 * qd * (t + duration / math.pi * np.sin(math.pi * t / duration))


def plan_stop_ramp(trajectory: JointTrajectory, k: int, stop_accel_deg_s2: float, min_duration_s: float,
                   max_rate_deg_s: float, max_accel_deg_s2: float) -> StopRamp:
    """The stop ramp from point k, checked as the controller would receive it.

    The stream ``q[0..k-1]`` followed by the ramp must pass ``validate_servo_steps`` (so the junction
    with the points already sent is checked) and the ramp ``validate_angles``. If the ramp with
    deceleration ``stop_accel_deg_s2`` fails, the shortest ramp that meets ``max_accel_deg_s2`` is
    tried, lengthened one sample at a time up to the first ramp's length. Raises ValueError if none passes.
    """
    dt = trajectory.sample_period
    q_k, qd_k = trajectory.q_deg[k], trajectory.qd_deg_s[k]
    sent = trajectory.q_deg[:k]
    preferred = math.ceil(stop_ramp_duration(qd_k, stop_accel_deg_s2, min_duration_s) / dt - 1e-9)
    shortest = max(1, math.ceil(stop_ramp_duration(qd_k, max_accel_deg_s2, 0.0) / dt - 1e-9))
    problem = None
    for steps in [preferred] + list(range(shortest, preferred)):
        ramp = stop_ramp(q_k, qd_k, steps * dt, dt)
        try:
            validate_angles(ramp)
            validate_servo_steps(np.concatenate([sent, ramp]), max_rate_deg_s, max_accel_deg_s2, dt)
        except ValueError as exc:
            problem = problem or exc
            continue
        duration = steps * dt
        peak = math.pi * float(np.max(np.abs(qd_k))) / (2.0 * duration)
        return StopRamp(k, ramp, duration, peak)
    raise ValueError(f"第 {k + 1} 个轨迹点处的停止斜坡不满足限制：{problem}")


def plan_stop_ramps(trajectory: JointTrajectory, stop_accel_deg_s2: float, min_duration_s: float,
                    max_rate_deg_s: float, max_accel_deg_s2: float) -> List[StopRamp]:
    """``plan_stop_ramp`` for every point; raises ValueError at the first point whose ramp fails."""
    return [plan_stop_ramp(trajectory, k, stop_accel_deg_s2, min_duration_s, max_rate_deg_s, max_accel_deg_s2)
            for k in range(len(trajectory.q_deg))]


# Files ----------------------------------------------------------------------------

_RATE_HEADER = (
    ["time_s"]
    + [f"q{index}_deg_s" for index in range(1, NUM_JOINTS + 1)]
    + [f"q{index}_deg_s2" for index in range(1, NUM_JOINTS + 1)]
)


def save_angles(path: Path, q_deg: np.ndarray) -> None:
    lines = [",".join(f"{value:.6f}" for value in pose) for pose in np.asarray(q_deg, dtype=float)]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_angles(path: Path) -> np.ndarray:
    q_deg = np.loadtxt(path, delimiter=",", ndmin=2)
    if q_deg.size == 0:
        raise ValueError(f"{path} 中没有有效轨迹点。")
    if q_deg.shape[1] != NUM_JOINTS:
        raise ValueError("轨迹文件必须是 6 列关节角数据。")
    return q_deg


def save_rates(path: Path, trajectory: JointTrajectory) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(_RATE_HEADER)
        for t, qd, qdd in zip(trajectory.time_s, trajectory.qd_deg_s, trajectory.qdd_deg_s2):
            writer.writerow([f"{t:.6f}"] + [f"{value:.9f}" for value in (*qd, *qdd)])


def load_rates(path: Path, q_deg: np.ndarray, sample_period: float = SAMPLE_PERIOD_S) -> JointTrajectory:
    """Combine angles with the analytic rates saved next to them."""
    with Path(path).open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header != _RATE_HEADER:
            raise ValueError(f"{path} 不是关节角速度文件，表头应为 {','.join(_RATE_HEADER)}。")
        values = np.array([[float(cell) for cell in row] for row in reader if row])
    if len(values) != len(q_deg):
        raise ValueError(f"{path} 有 {len(values)} 行，与轨迹的 {len(q_deg)} 个点不一致。")
    return JointTrajectory(
        np.asarray(q_deg, dtype=float),
        values[:, 1 : 1 + NUM_JOINTS],
        values[:, 1 + NUM_JOINTS :],
        sample_period,
        RATES_ANALYTIC,
    )


def describe_rates(trajectory: JointTrajectory) -> str:
    return {RATES_ANALYTIC: "解析", RATES_CENTRAL_DIFFERENCE: "中心差分（式 4.2-8、4.2-11b）"}[trajectory.rates_source]
