#!/usr/bin/env python3
"""Run a kinematics experiment from FR5 web-control style inputs.

This script uses the same motion description style as the FR5 Chrono web page:
six joint speeds in rad/s, six start times, six end times, and a total duration.
It converts that description into an 8 ms absolute joint trajectory txt file,
then delegates theory/full execution and comparison plots to the sync-ready
kinematics runner.
"""

import argparse
import json
import math
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Sequence, Tuple

from generate_joint_trajectory_sync_trapezoid import (
    NUM_JOINTS,
    SAMPLE_PERIOD,
    save_trajectory,
    validate_joint_values,
    validate_trajectory,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"
DEFAULT_OUTPUT_ROOT = WORK_ROOT / "运动学实验结果"
DEFAULT_SOURCE_ROOT = WORK_ROOT / "fr5_web_input_trajectories"
KINEMATICS_SCRIPT = Path(__file__).resolve().parent / "run_kinematics_experiment_sync_ready.py"
DEFAULT_RUNNER_PYTHON = Path(
    os.environ.get("FR5_KINEMATICS_PYTHON", sys.executable)
).expanduser()


def parse_six_floats(text: str, label: str) -> List[float]:
    try:
        values = [float(item.strip()) for item in text.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{label} 必须是 6 个数字，用英文逗号分隔。") from exc
    if len(values) != NUM_JOINTS:
        raise argparse.ArgumentTypeError(f"{label} 必须包含 6 个数字。")
    return values


def safe_name(raw_name: str) -> str:
    cleaned = "".join(
        char if char.isalnum() or char in {"-", "_"} else "_"
        for char in raw_name.strip()
    ).strip("_")
    return cleaned or "fr5_web_input"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="使用 FR5 前端风格输入生成轨迹，并运行运动学理论/实机/对比流程。"
    )
    parser.add_argument("--experiment-name", default="fr5_web_input", help="实验名称。")
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT, help="运动学实验总输出目录。")
    parser.add_argument("--source-root", type=Path, default=DEFAULT_SOURCE_ROOT, help="中间轨迹文件保存目录。")
    parser.add_argument(
        "--mode",
        choices=["theory-only", "full"],
        default="theory-only",
        help="执行模式。默认只生成理论结果；full 会进入实机流程。",
    )
    parser.add_argument(
        "--initial",
        required=True,
        help="真实机械臂/轨迹的初始六关节角 deg，例如 0,-100,90,10,10,0。",
    )
    parser.add_argument(
        "--joint-speeds",
        required=True,
        help="FR5 前端风格关节角速度 rad/s，例如 0.02,0.04,0,0,0,0。",
    )
    parser.add_argument(
        "--start-times",
        required=True,
        help="FR5 前端风格开始时间 s，例如 0,0,0,0,0,0。",
    )
    parser.add_argument(
        "--end-times",
        required=True,
        help="FR5 前端风格结束时间 s，例如 14,14,14,0,0,0。",
    )
    parser.add_argument("--duration", type=float, required=True, help="总时长 s。")
    parser.add_argument(
        "--speed-ramp",
        type=float,
        default=0.20,
        help="与 FR5 web-control 一致的启动平滑时间 s；0 表示恒速直接启动。",
    )
    parser.add_argument(
        "--joint-limit-deg",
        type=float,
        default=90.0,
        help="与 FR5 前端一致的相对关节位移限位 deg，用于生成轨迹时截断相对位移。",
    )
    parser.add_argument("--robot-ip", default=None, help="传给同步 ready 集合脚本的机械臂 IP。")
    parser.add_argument("--global-speed", type=float, default=None, help="实机全局速度百分比。")
    parser.add_argument("--move-to-start-speed", type=float, default=None, help="MoveJ 到起点速度百分比。")
    parser.add_argument("--skip-start-move", action="store_true", help="传给集合脚本：跳过 MoveJ 到轨迹起点。")
    parser.add_argument(
        "--skip-tool-config",
        action="store_true",
        help="传给集合脚本：跳过工具坐标系写入。",
    )
    parser.add_argument("--yes-run", action="store_true", help="传给集合脚本：跳过 full 模式实机确认。")
    parser.add_argument(
        "--wait-for-start-file",
        type=Path,
        default=None,
        help="传给集合脚本：实机 ServoJ 轨迹开始前等待该文件出现。",
    )
    parser.add_argument(
        "--wait-timeout",
        type=float,
        default=30.0,
        help="传给集合脚本：等待启动文件的最长秒数。",
    )
    parser.add_argument("--smooth-window", type=int, default=None, help="理论/实际对比平滑窗口。")
    parser.add_argument(
        "--runner-python",
        default=str(DEFAULT_RUNNER_PYTHON if DEFAULT_RUNNER_PYTHON.exists() else Path(sys.executable)),
        help="用于运行同步 ready 集合脚本的 Python 解释器。",
    )
    return parser


def web_joint_angle_rad(
    speed_rad_s: float,
    start_time: float,
    end_time: float,
    duration: float,
    speed_ramp: float,
    joint_limit_rad: float,
    t: float,
) -> float:
    if t < start_time:
        return 0.0

    stop_t = min(duration, end_time)
    local_t = min(t, stop_t) - start_time
    if local_t <= 0.0:
        return 0.0

    if speed_ramp <= 1e-12:
        angle = speed_rad_s * local_t
    elif local_t < speed_ramp:
        u = local_t / speed_ramp
        angle = speed_rad_s * speed_ramp * (u**3 - 0.5 * u**4)
    else:
        angle = speed_rad_s * (local_t - 0.5 * speed_ramp)

    return max(-joint_limit_rad, min(joint_limit_rad, angle))


def validate_web_inputs(
    initial: Sequence[float],
    speeds: Sequence[float],
    starts: Sequence[float],
    ends: Sequence[float],
    duration: float,
    speed_ramp: float,
    joint_limit_deg: float,
) -> None:
    validate_joint_values("初始姿态", list(initial))
    if duration <= 0:
        raise ValueError("--duration 必须大于 0。")
    if speed_ramp < 0:
        raise ValueError("--speed-ramp 不能小于 0。")
    if joint_limit_deg <= 0:
        raise ValueError("--joint-limit-deg 必须大于 0。")
    for joint_index, (start, end) in enumerate(zip(starts, ends), start=1):
        if start < 0 or end < 0:
            raise ValueError(f"J{joint_index} start/end time 不能小于 0。")
        if end + 1e-12 < start:
            raise ValueError(f"J{joint_index} end time 不能早于 start time。")
        if end > duration + 1e-12:
            raise ValueError(f"J{joint_index} end time 不能超过 duration。")
    for joint_index, speed in enumerate(speeds, start=1):
        if not math.isfinite(speed):
            raise ValueError(f"J{joint_index} speed 不是有效数字。")


def build_fr5_web_input_trajectory(
    initial: Sequence[float],
    speeds: Sequence[float],
    starts: Sequence[float],
    ends: Sequence[float],
    duration: float,
    speed_ramp: float,
    joint_limit_deg: float,
) -> List[List[float]]:
    step_count = max(1, round(duration / SAMPLE_PERIOD))
    actual_duration = step_count * SAMPLE_PERIOD
    joint_limit_rad = math.radians(joint_limit_deg)
    trajectory: List[List[float]] = []

    for step in range(step_count + 1):
        t = step * SAMPLE_PERIOD
        pose = []
        for joint_index in range(NUM_JOINTS):
            relative_angle_rad = web_joint_angle_rad(
                speeds[joint_index],
                starts[joint_index],
                ends[joint_index],
                actual_duration,
                speed_ramp,
                joint_limit_rad,
                t,
            )
            pose.append(initial[joint_index] + math.degrees(relative_angle_rad))
        trajectory.append(pose)

    validate_trajectory(trajectory)
    return trajectory


def write_source_metadata(
    path: Path,
    args: argparse.Namespace,
    initial: Sequence[float],
    speeds: Sequence[float],
    starts: Sequence[float],
    ends: Sequence[float],
    trajectory: Sequence[Sequence[float]],
) -> None:
    payload = {
        "createdAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": "run_fr5_web_input_kinematics_experiment.py",
        "inputStyle": "fr5_web_control",
        "samplePeriodS": SAMPLE_PERIOD,
        "requestedDurationS": args.duration,
        "actualDurationS": (len(trajectory) - 1) * SAMPLE_PERIOD,
        "pointCount": len(trajectory),
        "initialDeg": list(initial),
        "jointSpeedsRadS": list(speeds),
        "startTimesS": list(starts),
        "endTimesS": list(ends),
        "speedRampS": args.speed_ramp,
        "jointLimitDeg": args.joint_limit_deg,
        "startPoseDeg": list(trajectory[0]),
        "endPoseDeg": list(trajectory[-1]),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_source_paths(source_root: Path, experiment_name: str) -> Tuple[Path, Path]:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = f"{safe_name(experiment_name)}_{timestamp}"
    source_root.mkdir(parents=True, exist_ok=True)
    return source_root / f"{stem}.txt", source_root / f"{stem}_metadata.json"


def build_kinematics_command(args: argparse.Namespace, trajectory_path: Path) -> List[str]:
    command = [
        args.runner_python,
        str(KINEMATICS_SCRIPT),
        "--experiment-name",
        args.experiment_name,
        "--output-root",
        str(args.output_root),
        "--mode",
        args.mode,
        "--trajectory-source",
        "existing",
        "--existing-trajectory",
        str(trajectory_path),
    ]
    if args.robot_ip:
        command.extend(["--robot-ip", args.robot_ip])
    if args.global_speed is not None:
        command.extend(["--global-speed", f"{args.global_speed:.9g}"])
    if args.move_to_start_speed is not None:
        command.extend(["--move-to-start-speed", f"{args.move_to_start_speed:.9g}"])
    if args.skip_start_move:
        command.append("--skip-start-move")
    if args.skip_tool_config:
        command.append("--skip-tool-config")
    if args.yes_run:
        command.append("--yes-run")
    if args.wait_for_start_file is not None:
        command.extend(["--wait-for-start-file", str(args.wait_for_start_file)])
        command.extend(["--wait-timeout", f"{args.wait_timeout:.9g}"])
    if args.smooth_window is not None:
        command.extend(["--smooth-window", str(args.smooth_window)])
    return command


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    initial = parse_six_floats(args.initial, "--initial")
    speeds = parse_six_floats(args.joint_speeds, "--joint-speeds")
    starts = parse_six_floats(args.start_times, "--start-times")
    ends = parse_six_floats(args.end_times, "--end-times")
    validate_web_inputs(initial, speeds, starts, ends, args.duration, args.speed_ramp, args.joint_limit_deg)

    trajectory = build_fr5_web_input_trajectory(
        initial=initial,
        speeds=speeds,
        starts=starts,
        ends=ends,
        duration=args.duration,
        speed_ramp=args.speed_ramp,
        joint_limit_deg=args.joint_limit_deg,
    )
    trajectory_path, metadata_path = build_source_paths(args.source_root.expanduser(), args.experiment_name)
    save_trajectory(trajectory_path, trajectory)
    write_source_metadata(metadata_path, args, initial, speeds, starts, ends, trajectory)

    print(f"已生成 FR5 前端输入风格轨迹: {trajectory_path}")
    print(f"轨迹元数据: {metadata_path}")
    print(f"轨迹点数量: {len(trajectory)}")
    print(f"实际轨迹时长: {(len(trajectory) - 1) * SAMPLE_PERIOD:.6f} s")
    print(f"轨迹起点: {trajectory[0]}")
    print(f"轨迹终点: {trajectory[-1]}")

    command = build_kinematics_command(args, trajectory_path)
    print("开始调用运动学集合脚本:")
    print(" ".join(command))
    return subprocess.run(command, cwd=str(PROJECT_ROOT), check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
