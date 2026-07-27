#!/usr/bin/env python3
"""Convert a 6-joint trajectory txt file to FR5 web-control parameters.

The current FR5 Chrono web-control executable accepts one constant angular
speed and one start/end time per joint. This adapter fits our trajectory file
to that interface without modifying /home/fengyeshan/fr5_project.
"""

import argparse
import json
import math
from pathlib import Path
from typing import List, Sequence, Tuple


NUM_JOINTS = 6
DEFAULT_SAMPLE_PERIOD = 0.008
DEFAULT_STEP_DT = 0.001
DEFAULT_FRAME_INTERVAL = 0.1
DEFAULT_RENDER_FPS = 24
DEFAULT_JOINT_LIMIT_DEG = 180.0
DEFAULT_COLLISION_CHECK_INTERVAL = 0.02
DEFAULT_COLLISION_CLEARANCE = 0.0015


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Convert a my_python_project trajectory.txt file into the "
            "joint-speeds/start-times/end-times format used by the current "
            "FR5 Chrono web simulation."
        )
    )
    parser.add_argument("trajectory", type=Path, help="Input trajectory txt file, 6 comma-separated joint angles in deg per row.")
    parser.add_argument("--output", type=Path, default=None, help="Optional JSON output path. Defaults to stdout only.")
    parser.add_argument("--sample-period", type=float, default=DEFAULT_SAMPLE_PERIOD, help="Trajectory sample period in seconds.")
    parser.add_argument("--speed-ramp", type=float, default=0.0, help="FR5 web --speed-ramp value in seconds. Use 0 for the closest constant-speed fit.")
    parser.add_argument("--step-dt", type=float, default=DEFAULT_STEP_DT, help="Chrono simulation step dt.")
    parser.add_argument("--frame-interval", type=float, default=DEFAULT_FRAME_INTERVAL, help="Web frame save interval.")
    parser.add_argument("--render-fps", type=float, default=DEFAULT_RENDER_FPS, help="Render FPS.")
    parser.add_argument("--joint-limit-deg", type=float, default=DEFAULT_JOINT_LIMIT_DEG, help="FR5 web joint limit parameter.")
    parser.add_argument("--collision-clearance", type=float, default=DEFAULT_COLLISION_CLEARANCE, help="Collision clearance in meters.")
    parser.add_argument("--change-tol-deg", type=float, default=1e-6, help="Tolerance used to detect when a joint starts/stops changing.")
    parser.add_argument("--max-abs-speed", type=float, default=1.0, help="Warn when any fitted speed exceeds this rad/s.")
    return parser.parse_args()


def load_trajectory(path: Path) -> List[List[float]]:
    rows: List[List[float]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = [part.strip() for part in line.split(",")]
            if len(parts) != NUM_JOINTS:
                raise ValueError(f"{path}:{line_number} expected {NUM_JOINTS} columns, got {len(parts)}.")
            try:
                rows.append([float(part) for part in parts])
            except ValueError as exc:
                raise ValueError(f"{path}:{line_number} contains a non-numeric value.") from exc

    if len(rows) < 2:
        raise ValueError("Trajectory must contain at least two rows.")
    return rows


def active_index_range(values: Sequence[float], change_tol_deg: float) -> Tuple[int, int]:
    first = 0
    last = len(values) - 1

    for index in range(1, len(values)):
        if abs(values[index] - values[index - 1]) > change_tol_deg:
            first = index - 1
            break
    else:
        return 0, 0

    for index in range(len(values) - 1, 0, -1):
        if abs(values[index] - values[index - 1]) > change_tol_deg:
            last = index
            break

    return first, last


def final_angle_denominator(active_duration: float, speed_ramp: float) -> float:
    if active_duration <= 0:
        return 0.0
    if speed_ramp <= 1e-12:
        return active_duration
    if active_duration < speed_ramp:
        u = active_duration / speed_ramp
        return speed_ramp * (u**3 - 0.5 * u**4)
    return active_duration - 0.5 * speed_ramp


def max_linear_fit_error_deg(
    values: Sequence[float],
    first: int,
    last: int,
    fitted_delta_deg: float,
) -> float:
    if last <= first:
        return 0.0

    start_value = values[first]
    span = last - first
    max_error = 0.0
    for index in range(first, last + 1):
        ratio = (index - first) / span
        fitted = start_value + fitted_delta_deg * ratio
        max_error = max(max_error, abs(values[index] - fitted))
    return max_error


def build_adapter_payload(
    trajectory_path: Path,
    trajectory: Sequence[Sequence[float]],
    sample_period: float,
    speed_ramp: float,
    step_dt: float,
    frame_interval: float,
    render_fps: float,
    joint_limit_deg: float,
    collision_clearance: float,
    change_tol_deg: float,
    max_abs_speed: float,
) -> dict:
    if sample_period <= 0:
        raise ValueError("--sample-period must be positive.")
    if speed_ramp < 0:
        raise ValueError("--speed-ramp must be non-negative.")

    point_count = len(trajectory)
    duration = (point_count - 1) * sample_period
    start_angles = list(trajectory[0])
    end_angles = list(trajectory[-1])
    delta_angles = [end_angles[index] - start_angles[index] for index in range(NUM_JOINTS)]

    joint_speeds_rad_s: List[float] = []
    start_times_s: List[float] = []
    end_times_s: List[float] = []
    active_ranges = []
    linear_fit_errors_deg = []
    warnings = []

    for joint_index in range(NUM_JOINTS):
        values = [row[joint_index] for row in trajectory]
        first, last = active_index_range(values, change_tol_deg)
        active_ranges.append([first, last])

        if last <= first:
            joint_speeds_rad_s.append(0.0)
            start_times_s.append(0.0)
            end_times_s.append(0.0)
            linear_fit_errors_deg.append(0.0)
            continue

        active_duration = (last - first) * sample_period
        delta_deg = values[last] - values[first]
        denom = final_angle_denominator(active_duration, speed_ramp)
        if denom <= 0:
            raise ValueError(f"Joint J{joint_index + 1} active duration is too short for the requested speed ramp.")

        speed_rad_s = math.radians(delta_deg) / denom
        joint_speeds_rad_s.append(speed_rad_s)
        start_times_s.append(first * sample_period)
        end_times_s.append(last * sample_period)
        linear_fit_errors_deg.append(max_linear_fit_error_deg(values, first, last, delta_deg))

    if any(abs(speed) > max_abs_speed for speed in joint_speeds_rad_s):
        warnings.append(
            f"At least one fitted speed exceeds {max_abs_speed:g} rad/s; the current FR5 web backend may reject it."
        )

    if any(abs(angle) > joint_limit_deg for angle in delta_angles):
        warnings.append(
            "At least one start-to-end delta exceeds jointLimitDeg. Increase jointLimitDeg or reduce the motion."
        )

    if any(abs(angle) > change_tol_deg for angle in start_angles):
        warnings.append(
            "The current FR5 web-control interface has no explicit initial joint angle input. "
            "This adapter fits motion relative to the simulation zero pose; exact absolute-pose matching "
            "requires FR5 Chrono support for an initial pose or a trajectory file."
        )

    if max(linear_fit_errors_deg) > 0.25:
        warnings.append(
            "The source trajectory is not close to a single constant-speed segment. "
            "This output matches the rough displacement/timing, not the full point-by-point trajectory."
        )

    limitations = [
        "FR5 web-control currently accepts constant speed per joint, not a trajectory.txt file.",
        "The adapter therefore produces a constant-speed fit, not an exact replay of trapezoid/quintic trajectories.",
        "Exact synchronized simulation and real motion need FR5 Chrono support for --trajectory-file or equivalent.",
    ]

    frontend_payload = {
        "speeds": joint_speeds_rad_s,
        "starts": start_times_s,
        "ends": end_times_s,
        "duration": duration,
        "stepDt": step_dt,
        "frameInterval": frame_interval,
        "renderFps": render_fps,
        "speedRamp": speed_ramp,
        "jointLimitDeg": joint_limit_deg,
        "collisionCheckInterval": DEFAULT_COLLISION_CHECK_INTERVAL,
        "collisionClearance": collision_clearance,
    }

    chrono_args = [
        "--web-control",
        "--joint-speeds",
        ",".join(f"{value:.9g}" for value in joint_speeds_rad_s),
        "--start-times",
        ",".join(f"{value:.9g}" for value in start_times_s),
        "--end-times",
        ",".join(f"{value:.9g}" for value in end_times_s),
        "--duration",
        f"{duration:.9g}",
        "--step-dt",
        f"{step_dt:.9g}",
        "--frame-interval",
        f"{frame_interval:.9g}",
        "--render-fps",
        f"{render_fps:.9g}",
        "--speed-ramp",
        f"{speed_ramp:.9g}",
        "--joint-limit-deg",
        f"{joint_limit_deg:.9g}",
        "--collision-check-interval",
        f"{DEFAULT_COLLISION_CHECK_INTERVAL:.9g}",
        "--collision-clearance",
        f"{collision_clearance:.9g}",
    ]

    return {
        "sourceTrajectory": str(trajectory_path),
        "fitMode": "constant_speed_relative_to_web_zero",
        "samplePeriodS": sample_period,
        "pointCount": point_count,
        "durationS": duration,
        "startAnglesDeg": start_angles,
        "endAnglesDeg": end_angles,
        "deltaAnglesDeg": delta_angles,
        "activeIndexRanges": active_ranges,
        "linearFitMaxErrorDegByJoint": linear_fit_errors_deg,
        "frontendPayload": frontend_payload,
        "chronoArgs": chrono_args,
        "warnings": warnings,
        "limitations": limitations,
    }


def main() -> int:
    args = parse_args()
    trajectory_path = args.trajectory.resolve()
    trajectory = load_trajectory(trajectory_path)
    payload = build_adapter_payload(
        trajectory_path=trajectory_path,
        trajectory=trajectory,
        sample_period=args.sample_period,
        speed_ramp=args.speed_ramp,
        step_dt=args.step_dt,
        frame_interval=args.frame_interval,
        render_fps=args.render_fps,
        joint_limit_deg=args.joint_limit_deg,
        collision_clearance=args.collision_clearance,
        change_tol_deg=args.change_tol_deg,
        max_abs_speed=args.max_abs_speed,
    )

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
