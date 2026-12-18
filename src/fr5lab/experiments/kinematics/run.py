"""Experiment 2 (guide §4.2) in one run: trajectory, theory, tables and, in full mode, the real arm.

    python3 -m fr5lab.experiments.kinematics.run --help

The trajectory is a generated synchronous trapezoid or an existing 8 ms ``.txt`` (with
its analytic rates CSV when available). Every run writes the theory CSV and plots and
the tables 4.2-1 to 4.2-7. ``--chrono`` also solves the trajectory with Chrono 8
(``src/sim/chrono_solve.py``, in a separate process because the bundled Chrono needs
Linux x86_64, glibc >= 2.17 and CPython 3.12) and compares it with the theory. ``--mode full`` then
drives the arm with ServoJ, records the 20004 state, and writes the measured results, the
comparison with errors, and the tables again with the measured column.
"""
import argparse
import math
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Dict, Iterator, List, Optional, Tuple

import numpy as np

from fr5lab.data import FILTER_HALF_WINDOW_S, read_kinematics_csv
from fr5lab.experiments.kinematics.compare import (
    COMPARISON_DIR,
    DEFAULT_SMOOTH_WINDOW,
    FILTERED_KINEMATICS_CSV,
    write_comparison,
)
from fr5lab.experiments.kinematics.tables import TABLES_MARKDOWN, write_kinematics_tables
from fr5lab.experiments.kinematics.theory import write_theory_outputs
from fr5lab.model import JOINT_NAMES, NUM_JOINTS
from fr5lab.robot import config as robot_config
from fr5lab.trajectory import (
    SAMPLE_PERIOD_S,
    JointTrajectory,
    cycloidal_trajectory,
    describe_rates,
    from_angles,
    load_angles,
    load_rates,
    save_angles,
    save_rates,
    trapezoid_trajectory,
    validate_angles,
    validate_phase_times,
    validate_pose,
    validate_servo_steps,
)

if TYPE_CHECKING:
    from fr5lab.robot.state import StateFrame

# The real-arm modules (fr5lab.robot.state/arm, fr5lab.experiments.kinematics.measured) need the
# vendor SDK. They are imported where the real-arm path uses them, so theory-only runs work
# without it (the 8094 server puts the src/sim SDK stand-in first on PYTHONPATH).

PROJECT_ROOT = Path(__file__).resolve().parents[4]
WORK_ROOT = PROJECT_ROOT / "work"
DEFAULT_OUTPUT_ROOT = WORK_ROOT / "运动学实验结果"
TRAJECTORY_TYPE_TRAPEZOID = "trapezoid"
TRAJECTORY_TYPE_CYCLOIDAL = "cycloidal"
MODEL_DESCRIPTION = "fr5lab.model 已确认关节中心模型；关节中心为关节轴线与连杆中心线的交点。"
THEORY_DESCRIPTION = "基点法（实验指导书 v14 式 4.2-1c、4.2-9），关节中心速度和加速度为解析值。"
TRAJECTORY_RATES_FILE = "trajectory_rates.csv"
# The arm follows the last ServoJ point for about 0.2 s; keep recording that long and more.
RECORD_TAIL_S = 0.5
PARALLEL_8083_CSV = "actual_8083_joint_angles.csv"
CHRONO_SOLVER = PROJECT_ROOT / "src" / "sim" / "chrono_solve.py"
CHRONO_CSV = "chrono_joint_centers.csv"  # chrono_solve.CSV_NAME; that module needs Chrono to import
CHRONO_TIMEOUT_S = 600.0
CHRONO_SUMMARY_PREFIX = "Chrono 求解"  # first word of chrono_solve's summary line


class Terminated(Exception):
    """SIGTERM (the 8094 Stop button), raised as an exception so cleanup and metadata still run."""


def _raise_terminated(signum, frame) -> None:
    # Ignore further SIGTERMs so they cannot cut the cleanup short; 8094 sends SIGKILL after 3 s.
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise Terminated("收到 SIGTERM，实验被停止")


def install_sigterm_handler() -> None:
    signal.signal(signal.SIGTERM, _raise_terminated)


@contextmanager
def deferred_signals() -> Iterator[List[int]]:
    """Hold SIGTERM and SIGINT while the arm is released and the data collected.

    The signals that arrive are listed instead of raising, so no cleanup step is cut
    short. A SIGTERM held here stays ignored afterwards, as after :func:`_raise_terminated`.
    """
    received: List[int] = []
    if threading.current_thread() is not threading.main_thread():
        yield received
        return
    previous = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)}
    for number in previous:
        signal.signal(number, lambda signum, frame: received.append(signum))
    try:
        yield received
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)
        if signal.SIGTERM in received:
            signal.signal(signal.SIGTERM, signal.SIG_IGN)


@dataclass
class ExperimentConfig:
    experiment_name: str
    output_root: Path
    output_dir: Path
    mode: str
    trajectory_source: str
    trajectory_type: str = TRAJECTORY_TYPE_TRAPEZOID
    existing_trajectory_original_path: Optional[Path] = None
    existing_rates_original_path: Optional[Path] = None
    theory_rates: Optional[str] = None
    start_values: Optional[List[float]] = None
    end_values: Optional[List[float]] = None
    delta_values: Optional[List[float]] = None
    accel_time: Optional[float] = None
    cruise_time: Optional[float] = None
    decel_time: Optional[float] = None
    total_time: Optional[float] = None
    time_input_mode: Optional[str] = None
    robot_ip: str = field(default_factory=robot_config.robot_ip)
    global_speed: float = robot_config.DEFAULT_GLOBAL_SPEED
    move_to_start_speed: Optional[float] = None
    skip_start_move: bool = False
    skip_tool_config: bool = False
    yes_run: bool = False
    smooth_window: int = DEFAULT_SMOOTH_WINDOW
    accel_window_s: float = FILTER_HALF_WINDOW_S
    wait_for_start_file: Optional[Path] = None
    wait_timeout: float = 30.0
    parallel_8083: bool = False
    chrono: bool = False
    # What the Chrono solve did: its summary line, or why it failed.
    chrono_status: Optional[str] = None
    point: str = "J4"
    table_time: Optional[float] = None
    lag_s: Optional[float] = None
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


@dataclass
class MotionResult:
    frames: List["StateFrame"] = field(default_factory=list)
    origin: Optional["StateFrame"] = None
    stream_stats: Dict[str, object] = field(default_factory=dict)
    send_times: List[float] = field(default_factory=list)
    # (index, seconds): a ServoJ call was late by more than a period and the later points moved back.
    servo_stalls: List[Tuple[int, float]] = field(default_factory=list)
    final_joint_angles: Optional[List[float]] = None
    endpoint_errors: Optional[List[float]] = None
    error_message: Optional[str] = None
    # Stopped by SIGTERM (8094 Stop) or Ctrl+C: the outputs are kept to what is quick to write.
    terminated: bool = False
    cleanup_errors: List[str] = field(default_factory=list)
    parallel_8083_csv: Optional[Path] = None

    def last_servoj_id(self) -> Optional[int]:
        """Id of the last ServoJ the controller received (``servoJCmdNum`` of the last frame)."""
        return int(self.frames[-1].pkg.servoJCmdNum) if self.frames else None

    def servoj_mismatch(self) -> Optional[str]:
        """Warning when the controller did not receive the last ServoJ that was sent (ids 0..n-1)."""
        last_id = self.last_servoj_id()
        if not self.send_times or last_id is None or last_id == len(self.send_times) - 1:
            return None
        return f"控制器最后收到的 ServoJ 编号是 {last_id}，发送的最后一个编号是 {len(self.send_times) - 1}"

    def servo_timing(self) -> str:
        """Spacing of the ServoJ calls on the PC, stalls, and the last id the controller received."""
        if len(self.send_times) < 2:
            return f"已发送 {len(self.send_times)} 个点"
        steps_ms = np.diff(self.send_times) * 1000
        text = (
            f"已发送 {len(self.send_times)} 个点，间隔平均 {steps_ms.mean():.3f} ms、"
            f"最大 {steps_ms.max():.3f} ms，总用时 {self.send_times[-1] - self.send_times[0]:.3f} s"
        )
        if self.servo_stalls:
            delay_ms = sum(seconds for _, seconds in self.servo_stalls) * 1000
            text += f"；调用卡顿超过一个周期 {len(self.servo_stalls)} 次，之后的点共顺延 {delay_ms:.1f} ms"
        last_id = self.last_servoj_id()
        if last_id is not None:
            text += f"；控制器最后收到的 ServoJ 编号 {last_id}"
        return text


def parse_float_list(raw: str, label: str) -> List[float]:
    try:
        values = [float(item.strip()) for item in raw.split(",")]
    except ValueError as exc:
        raise ValueError(f"{label}格式错误，请使用英文逗号分隔数字。") from exc
    if len(values) != NUM_JOINTS:
        raise ValueError(f"{label}必须包含 {NUM_JOINTS} 个数。")
    return values


def prompt_text(label: str, default: Optional[str] = None) -> str:
    if default is None:
        raw = input(f"{label}: ").strip()
        return raw
    raw = input(f"{label} (默认 {default}): ").strip()
    return raw or default


def prompt_choice(label: str, choices: List[str], default: str) -> str:
    choices_text = "/".join(choices)
    while True:
        raw = input(f"{label} ({choices_text}, 默认 {default}): ").strip()
        value = raw or default
        if value in choices:
            return value
        print(f"请输入以下选项之一: {choices_text}")


def prompt_float(label: str, default: Optional[float] = None, min_value: Optional[float] = None) -> float:
    while True:
        default_text = "" if default is None else f" (默认 {default})"
        raw = input(f"{label}{default_text}: ").strip()
        if not raw and default is not None:
            value = default
        else:
            try:
                value = float(raw)
            except ValueError:
                print("请输入数字。")
                continue
        if min_value is not None and value < min_value:
            print(f"输入值必须不小于 {min_value}。")
            continue
        return value


def prompt_float_list(label: str, default: Optional[List[float]] = None) -> List[float]:
    default_text = "" if default is None else f" (默认 {format_float_list(default)})"
    while True:
        raw = input(f"{label}{default_text}: ").strip()
        if not raw and default is not None:
            return default
        try:
            return parse_float_list(raw, label)
        except ValueError as exc:
            print(exc)


def format_float_list(values: List[float]) -> str:
    return ",".join(f"{value:g}" for value in values)


def sanitize_name(name: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in "-_." else "_" for char in name.strip())
    return cleaned.strip("_")


def build_output_dir(output_root: Path, experiment_name: str) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = sanitize_name(experiment_name)
    dirname = f"{safe_name}_{timestamp}" if safe_name else f"kinematics_{timestamp}"
    output_dir = output_root / dirname
    output_dir.mkdir(parents=True, exist_ok=False)
    return output_dir


def resolve_existing_path(raw_path: str) -> Path:
    candidates = []
    path = Path(raw_path).expanduser()
    candidates.append(path)
    if not path.is_absolute():
        candidates.append(PROJECT_ROOT / path)
        candidates.append(WORK_ROOT / path)

    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise FileNotFoundError(f"文件不存在: {raw_path}")


def split_total_time(total_time: float) -> Tuple[float, float, float]:
    if total_time <= 0:
        raise ValueError("总时间必须大于 0。")
    # Keep the same proportion as the earlier 4s/6s/4s experiments.
    accel_time = total_time * 2.0 / 7.0
    cruise_time = total_time * 3.0 / 7.0
    decel_time = total_time * 2.0 / 7.0
    return accel_time, cruise_time, decel_time


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="运行一次完整或分阶段的 FR5 运动学实验。")
    parser.add_argument("--experiment-name", default=None, help="实验名称；不填则只使用时间戳。")
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT, help="运动学实验总输出目录。")
    parser.add_argument(
        "--mode",
        choices=["full", "theory-only"],
        default=None,
        help="执行模式。full 会默认执行到实机运动，theory-only 只生成理论结果。",
    )
    parser.add_argument("--theory-only", action="store_true", help="等同于 --mode theory-only。")
    parser.add_argument(
        "--trajectory-source",
        choices=["generate", "existing"],
        default=None,
        help="轨迹来源。默认生成新同步梯形轨迹。",
    )
    parser.add_argument("--existing-trajectory", type=str, default=None, help="已有轨迹 txt 文件路径。")
    parser.add_argument(
        "--trajectory-rates",
        type=str,
        default=None,
        help="已有轨迹的解析关节角速度/角加速度 CSV（网页输入脚本生成）；不提供时由关节角中心差分得到。",
    )
    parser.add_argument("--start", default=None, help="生成新轨迹时的起点，例如 40,-100,90,10,10,0。")
    parser.add_argument("--end", default=None, help="生成新轨迹时的终点，例如 40,-70,130,10,10,0。")
    parser.add_argument(
        "--profile",
        choices=[TRAJECTORY_TYPE_TRAPEZOID, TRAJECTORY_TYPE_CYCLOIDAL],
        default=TRAJECTORY_TYPE_TRAPEZOID,
        help="生成轨迹的速度规律：trapezoid 同步梯形（默认）；cycloidal 同步摆线，加速度连续，"
        "用于加速度的理论-仿真-实测对照，时长用 --total-time 给出。",
    )
    parser.add_argument("--accel-time", type=float, default=None, help="同步梯形轨迹加速时间，单位 s。")
    parser.add_argument("--cruise-time", type=float, default=None, help="同步梯形轨迹匀速时间，单位 s。")
    parser.add_argument("--decel-time", type=float, default=None, help="同步梯形轨迹减速时间，单位 s。")
    parser.add_argument(
        "--total-time",
        type=float,
        default=None,
        help="总时间 s。梯形轨迹按 2:3:2 自动分配加速/匀速/减速时间；摆线轨迹即运动时长。",
    )
    parser.add_argument(
        "--robot-ip", default=None, help=f"机械臂 IP，默认读环境变量 {robot_config.ROBOT_IP_ENV} 或 {robot_config.DEFAULT_ROBOT_IP}。"
    )
    parser.add_argument(
        "--global-speed", type=float, default=None, help=f"全局速度百分比，默认 {robot_config.DEFAULT_GLOBAL_SPEED}。"
    )
    parser.add_argument("--move-to-start-speed", type=float, default=None, help="MoveJ 到起点的速度，默认等于全局速度。")
    parser.add_argument("--skip-start-move", action="store_true", help="跳过 MoveJ 到轨迹起点。")
    parser.add_argument(
        "--skip-tool-config",
        action="store_true",
        help="跳过 SetToolCoord 工具坐标系写入；用于已完成前置 MoveJ 配置后的同步轨迹阶段。",
    )
    parser.add_argument("--yes-run", action="store_true", help="跳过实机运动前的 yes 确认。")
    parser.add_argument(
        "--wait-for-start-file",
        type=Path,
        default=None,
        help="实机模式下，在 ServoJ 轨迹开始前等待该文件出现；用于和仿真首帧同步。",
    )
    parser.add_argument(
        "--wait-timeout",
        type=float,
        default=30.0,
        help="等待 --wait-for-start-file 的最长秒数，默认 30。",
    )
    parser.add_argument(
        "--point", choices=JOINT_NAMES[1:], default="J4", help="数据记录表和误差统计的目标点，默认 J4（关节 4 中心）。"
    )
    parser.add_argument(
        "--table-time", type=float, default=None, help="数据记录表的时刻 t_k（s）；默认取目标点明显运动区间的中点。"
    )
    parser.add_argument(
        "--chrono",
        action="store_true",
        help=f"再用 Chrono 8 求解同一轨迹（src/sim/chrono_solve.py），写出 {CHRONO_CSV} 并加入对比；"
        "没有实测时数据记录表的平台列取仿真值。Chrono 需要 Linux x86_64、glibc ≥ 2.17、CPython 3.12，失败只给出警告。",
    )
    parser.add_argument(
        "--parallel-8083",
        action="store_true",
        help="同时用旧的 8083 采集器记录关节角，只用于阶段 3 的一次并行核对。",
    )
    parser.add_argument(
        "--smooth-window",
        type=int,
        default=None,
        help=f"实际曲线平滑窗口，默认 {DEFAULT_SMOOTH_WINDOW}。",
    )
    parser.add_argument(
        "--accel-window",
        type=float,
        default=FILTER_HALF_WINDOW_S,
        help="实测速度和加速度局部二次拟合（Savitzky–Golay）的半窗口 s，"
        f"结果写入 actual_joint_centers_filtered.csv 并加入对比；默认 {FILTER_HALF_WINDOW_S}。",
    )
    return parser


def collect_config(args: argparse.Namespace) -> ExperimentConfig:
    experiment_name = args.experiment_name
    if experiment_name is None:
        experiment_name = prompt_text("实验名称，可直接回车跳过", "")

    output_root = args.output_root.expanduser()
    output_dir = build_output_dir(output_root, experiment_name)

    mode = "theory-only" if args.theory_only else args.mode
    if mode is None:
        mode = prompt_choice("执行模式", ["full", "theory-only"], "full")

    trajectory_source = args.trajectory_source
    if trajectory_source is None:
        trajectory_source = "existing" if args.existing_trajectory else None
    if trajectory_source is None:
        trajectory_source = prompt_choice("轨迹来源", ["generate", "existing"], "generate")

    config = ExperimentConfig(
        experiment_name=experiment_name,
        output_root=output_root,
        output_dir=output_dir,
        mode=mode,
        trajectory_source=trajectory_source,
        robot_ip=args.robot_ip or robot_config.robot_ip(),
        global_speed=args.global_speed if args.global_speed is not None else robot_config.DEFAULT_GLOBAL_SPEED,
        move_to_start_speed=args.move_to_start_speed,
        skip_start_move=args.skip_start_move,
        skip_tool_config=args.skip_tool_config,
        yes_run=args.yes_run,
        smooth_window=args.smooth_window if args.smooth_window is not None else DEFAULT_SMOOTH_WINDOW,
        accel_window_s=args.accel_window,
        wait_for_start_file=args.wait_for_start_file.expanduser() if args.wait_for_start_file else None,
        wait_timeout=args.wait_timeout,
        parallel_8083=args.parallel_8083,
        chrono=args.chrono,
        point=args.point,
        table_time=args.table_time,
    )

    if not 0 <= config.global_speed <= 100:
        raise ValueError("全局速度百分比必须在 0 到 100 之间。")
    if config.move_to_start_speed is None:
        config.move_to_start_speed = config.global_speed
    if not 0 <= config.move_to_start_speed <= 100:
        raise ValueError("起点移动速度必须在 0 到 100 之间。")
    if config.smooth_window < 1:
        raise ValueError("平滑窗口必须大于 0。")
    if not math.isfinite(config.accel_window_s) or config.accel_window_s <= 0:
        raise ValueError("--accel-window 必须是大于 0 的有限数。")
    if config.wait_timeout <= 0:
        raise ValueError("等待启动文件超时时间必须大于 0。")
    if config.chrono and config.wait_for_start_file is not None:
        # The solve runs before the motion and would shift the arm's start against the simulation's.
        raise ValueError("--chrono 不能和 --wait-for-start-file 同时使用。")

    if config.trajectory_source == "existing":
        if args.profile != TRAJECTORY_TYPE_TRAPEZOID:
            raise ValueError("--profile 只用于生成的轨迹；已有轨迹按文件里的角度执行。")
        raw_path = args.existing_trajectory
        if raw_path is None:
            raw_path = prompt_text("已有轨迹文件路径")
        config.existing_trajectory_original_path = resolve_existing_path(raw_path)
        if args.trajectory_rates:
            config.existing_rates_original_path = resolve_existing_path(args.trajectory_rates)
        return config
    if args.trajectory_rates:
        raise ValueError("--trajectory-rates 只用于已有轨迹；生成的轨迹自带解析角速度。")

    start_values = parse_float_list(args.start, "起点") if args.start else prompt_float_list("轨迹起点")
    end_values = parse_float_list(args.end, "终点") if args.end else prompt_float_list("轨迹终点")
    validate_pose("轨迹起点", start_values)
    validate_pose("轨迹终点", end_values)

    config.start_values = start_values
    config.end_values = end_values
    config.delta_values = [end_values[index] - start_values[index] for index in range(NUM_JOINTS)]

    phase_values_provided = (
        args.accel_time is not None
        or args.cruise_time is not None
        or args.decel_time is not None
    )
    config.trajectory_type = args.profile
    if config.trajectory_type == TRAJECTORY_TYPE_CYCLOIDAL:
        if phase_values_provided:
            raise ValueError("摆线轨迹没有加速/匀速/减速三段，用 --total-time 给出时长。")
        config.time_input_mode = "total"
        config.total_time = args.total_time if args.total_time is not None else prompt_float("总时间 秒", min_value=0.000001)
        if config.total_time <= 0:
            raise ValueError("摆线轨迹的总时间必须大于 0。")
        return config
    if args.total_time is not None and phase_values_provided:
        raise ValueError("--total-time 不能和 --accel-time/--cruise-time/--decel-time 同时使用。")

    if args.total_time is not None:
        config.time_input_mode = "total"
        config.total_time = args.total_time
        config.accel_time, config.cruise_time, config.decel_time = split_total_time(args.total_time)
    elif phase_values_provided:
        if args.accel_time is None or args.cruise_time is None or args.decel_time is None:
            raise ValueError("使用三段时间时，必须同时提供 --accel-time、--cruise-time、--decel-time。")
        config.time_input_mode = "phases"
        config.accel_time = args.accel_time
        config.cruise_time = args.cruise_time
        config.decel_time = args.decel_time
    else:
        config.time_input_mode = prompt_choice("时间输入方式", ["phases", "total"], "phases")
        if config.time_input_mode == "total":
            config.total_time = prompt_float("总时间 秒", min_value=0.000001)
            config.accel_time, config.cruise_time, config.decel_time = split_total_time(config.total_time)
        else:
            config.accel_time = prompt_float("加速时间 秒", min_value=0.000001)
            config.cruise_time = prompt_float("匀速时间 秒", min_value=0.0)
            config.decel_time = prompt_float("减速时间 秒", min_value=0.000001)

    validate_phase_times(config.accel_time, config.cruise_time, config.decel_time)
    if config.total_time is None:
        config.total_time = config.accel_time + config.cruise_time + config.decel_time
    return config


def prepare_trajectory(config: ExperimentConfig) -> JointTrajectory:
    """Copy or generate trajectory.txt, check the soft limits and save the joint rates beside it."""
    trajectory_path = config.output_dir / "trajectory.txt"

    if config.trajectory_source == "existing":
        assert config.existing_trajectory_original_path is not None
        shutil.copyfile(config.existing_trajectory_original_path, trajectory_path)
        q_deg = load_angles(trajectory_path)
        if config.existing_rates_original_path is not None:
            planned = load_rates(config.existing_rates_original_path, q_deg)
        else:
            planned = from_angles(q_deg)
        config.start_values = q_deg[0].tolist()
        config.end_values = q_deg[-1].tolist()
        config.delta_values = (q_deg[-1] - q_deg[0]).tolist()
    elif config.trajectory_type == TRAJECTORY_TYPE_CYCLOIDAL:
        assert config.start_values is not None
        assert config.delta_values is not None
        assert config.total_time is not None
        planned = cycloidal_trajectory(config.start_values, config.delta_values, config.total_time)
        save_angles(trajectory_path, planned.q_deg)
    else:
        assert config.start_values is not None
        assert config.delta_values is not None
        assert config.accel_time is not None
        assert config.cruise_time is not None
        assert config.decel_time is not None
        planned = trapezoid_trajectory(
            config.start_values,
            config.delta_values,
            config.accel_time,
            config.cruise_time,
            config.decel_time,
        )
        save_angles(trajectory_path, planned.q_deg)

    validate_pose("轨迹起点", planned.q_deg[0])
    validate_pose("轨迹终点", planned.q_deg[-1])
    validate_angles(planned.q_deg)
    save_rates(config.output_dir / TRAJECTORY_RATES_FILE, planned)
    config.theory_rates = describe_rates(planned)
    return planned


def print_experiment_summary(config: ExperimentConfig, trajectory: np.ndarray) -> None:
    print("\n运动学实验准备完成")
    print(f"输出目录: {config.output_dir}")
    print(f"执行模式: {config.mode}")
    print(f"轨迹来源: {config.trajectory_source}")
    print(f"轨迹点数量: {len(trajectory)}")
    print(f"轨迹起点: {trajectory[0].tolist()}")
    print(f"轨迹终点: {trajectory[-1].tolist()}")
    print(f"采样周期: {SAMPLE_PERIOD_S} s")
    print(f"理论总时长: {(len(trajectory) - 1) * SAMPLE_PERIOD_S:.6f} s")
    print("软限位检查: 已通过")
    if config.mode == "full":
        print(f"机械臂 IP: {config.robot_ip}")
        print(f"全局速度: {config.global_speed}%")
        print(f"起点移动: {'跳过' if config.skip_start_move else 'MoveJ 到轨迹起点'}")
        print(f"起点移动速度: {config.move_to_start_speed}%")
        if config.wait_for_start_file:
            print(f"等待启动文件: {config.wait_for_start_file}")
            print(f"等待超时: {config.wait_timeout} s")


def confirm_motion(config: ExperimentConfig) -> bool:
    if config.mode != "full":
        return False
    if config.yes_run:
        return True
    try:
        raw = input("是否执行机械臂实机运动？输入 yes 才继续: ").strip().lower()
    except EOFError:
        return False
    return raw in {"yes", "y"}


def wait_for_start_file(config: ExperimentConfig) -> None:
    if not config.wait_for_start_file:
        return

    start_file = config.wait_for_start_file
    print(f"等待仿真 ready 启动文件: {start_file}", flush=True)
    deadline = time.monotonic() + config.wait_timeout
    while time.monotonic() < deadline:
        if start_file.exists():
            print("已收到仿真 ready 启动信号，开始真实机械臂轨迹。", flush=True)
            return
        time.sleep(0.02)
    raise TimeoutError(f"等待仿真 ready 启动文件超时: {start_file}")


def execute_motion_and_collect(config: ExperimentConfig, trajectory: np.ndarray) -> MotionResult:
    from fr5lab.experiments.kinematics.measured import LIVE_SPEED_JSON, LiveSpeedWriter
    from fr5lab.robot import arm as robot_arm
    from fr5lab.robot.state import StateReader

    result = MotionResult()
    reader = None
    arm = None
    live_writer = None
    collector_8083 = None
    record_start = 0
    servo_started = False

    def mark_origin() -> None:
        result.origin = robot_arm.latest_frame(reader)

    try:
        reader = StateReader(config.robot_ip).start()
        reader.wait_for_frame()
        print("20004 状态连接成功", flush=True)
        arm = robot_arm.connect(config.robot_ip)
        robot_arm.ensure_ready(reader, "连接后")
        if config.skip_tool_config:
            print("已按参数跳过工具坐标系配置。")
        else:
            robot_arm.configure_tool(arm)
        robot_arm.check(arm.SetSpeed(config.global_speed), f"SetSpeed({config.global_speed})")
        print(f"全局速度: {config.global_speed}%")

        if config.skip_start_move:
            print("已按参数跳过 MoveJ 到轨迹起点。")
        else:
            robot_arm.check(
                arm.MoveJ(trajectory[0].tolist(), robot_config.TOOL_ID, robot_config.USER_ID,
                          vel=config.move_to_start_speed),
                "MoveJ 到轨迹起点",
            )
            print("MoveJ 到初始关节角完成")

        wait_for_start_file(config)
        ready = robot_arm.ensure_ready(reader, "ServoMoveStart 前")
        robot_arm.check_start_pose(ready, trajectory[0])
        live_writer = LiveSpeedWriter(reader, config.output_dir / LIVE_SPEED_JSON)
        live_writer.start()
        if config.parallel_8083:
            from fr5lab.robot.legacy_8083 import ActualJointCollector

            collector_8083 = ActualJointCollector(config.robot_ip)
            collector_8083.start()
        record_start = reader.mark()
        # Set first: a start call that raises may still have opened the servo session.
        servo_started = True
        robot_arm.start_servo(arm)
        robot_arm.send_servo_trajectory(arm, trajectory, result.send_times, before_first=mark_origin,
                                        stalls=result.servo_stalls)
        print("轨迹点发送完成")
    except (Exception, KeyboardInterrupt) as exc:
        result.error_message = traceback.format_exc()
        result.terminated = isinstance(exc, (Terminated, KeyboardInterrupt))
    finally:
        with deferred_signals() as received:
            try:
                _clean_up_motion(config, trajectory, result, arm, servo_started, live_writer, collector_8083)
            finally:
                if reader is not None:
                    reader.stop()
                    result.frames = reader.frames(record_start)
                    result.stream_stats = reader.stats(result.frames)
                    if reader.error and result.error_message is None:
                        result.error_message = f"20004 采集中断，实测数据不完整: {reader.error}"
                    print(f"20004 采集结束: {len(result.frames)} 帧，{result.servo_timing()}", flush=True)
                    mismatch = result.servoj_mismatch()
                    if mismatch:
                        print(f"警告: {mismatch}", flush=True)
        if received:
            result.terminated = True
            if result.error_message is None:
                result.error_message = f"收尾时收到信号 {', '.join(signal.Signals(n).name for n in received)}，实验被停止"

    return result


def _clean_up_motion(config, trajectory, result, arm, servo_started, live_writer, collector_8083) -> None:
    """End the servo session and release everything; each step runs even if an earlier one fails."""
    from fr5lab.robot import arm as robot_arm

    def attempt(label: str, action: Callable[[], object]) -> object:
        try:
            return action()
        except Exception as exc:
            message = f"{label}失败: {type(exc).__name__}: {exc}"
            result.cleanup_errors.append(message)
            print(message, flush=True)
            return None

    if servo_started:
        code = attempt("ServoMoveEnd 调用", lambda: robot_arm.end_servo(arm))
        if code is None:
            # A call interrupted by Ctrl+C leaves the XMLRPC connection unusable for exactly one more
            # request (http.client.CannotSendRequest); that request resets it, so try once more.
            code = attempt("ServoMoveEnd 重试", lambda: robot_arm.end_servo(arm))
        if code not in (None, 0):
            result.cleanup_errors.append(f"ServoMoveEnd 失败，错误码 {code}")
            print(result.cleanup_errors[-1], flush=True)
    if result.origin is not None and not result.terminated:
        time.sleep(RECORD_TAIL_S)
    if live_writer is not None:
        attempt("停止实时速度文件", live_writer.stop)
    if collector_8083 is not None:
        from fr5lab.robot.legacy_8083 import write_samples

        attempt("停止 8083 采集", collector_8083.stop)
        if result.origin is not None:
            path = config.output_dir / PARALLEL_8083_CSV
            attempt("写入 8083 记录", lambda: write_samples(path, collector_8083, result.origin.pc_time_s))
            result.parallel_8083_csv = path if path.exists() else None
    if arm is not None:
        angles = attempt("读取最终关节角", lambda: robot_arm.read_joint_positions(arm))
        if angles is not None:
            result.final_joint_angles = angles
            result.endpoint_errors = (np.array(angles) - trajectory[-1]).tolist()
        attempt("关闭 XMLRPC 连接", arm.CloseRPC)
        print("机械臂连接已关闭", flush=True)


def save_actual_results_if_possible(config: ExperimentConfig, motion_result: MotionResult) -> Optional[Path]:
    """Measured CSVs and, unless the run was stopped (8094 kills it 3 s after SIGTERM), the plots."""
    from fr5lab.experiments.kinematics.measured import write_measured_outputs

    if not motion_result.frames:
        print("没有收到 20004 状态帧，跳过实测结果。")
        return None
    return write_measured_outputs(
        config.output_dir, motion_result.frames, motion_result.origin, config.smooth_window,
        plots=not motion_result.terminated, accel_window_s=config.accel_window_s,
    )


def solve_with_chrono(config: ExperimentConfig) -> Optional[Path]:
    """Run the Chrono solve on trajectory.txt and its rates; None, with the reason in ``chrono_status``, if it fails."""
    out = config.output_dir / CHRONO_CSV
    command = [
        sys.executable, str(CHRONO_SOLVER),
        "--trajectory", str(config.output_dir / "trajectory.txt"),
        "--rates", str(config.output_dir / TRAJECTORY_RATES_FILE),
        "--out", str(out),
    ]
    print("Chrono 8 求解轨迹中…", flush=True)
    config.chrono_status = "求解中（未完成）"
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=CHRONO_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        completed = None
        reason = f"超过 {CHRONO_TIMEOUT_S:.0f} s 未完成"
    else:
        output = (completed.stderr or completed.stdout).strip().splitlines()
        reason = output[-1] if output else f"退出码 {completed.returncode}"
    if completed is None or completed.returncode != 0 or not out.exists():
        config.chrono_status = f"失败（{reason}）"
        print(f"警告：Chrono 求解失败，只保留理论结果：{reason}", flush=True)
        return None
    summary = [line for line in completed.stdout.splitlines() if line.startswith(CHRONO_SUMMARY_PREFIX)]
    config.chrono_status = summary[0] if summary else "完成"
    print(config.chrono_status, flush=True)
    return out


def add_chrono_solve(config: ExperimentConfig, planned: JointTrajectory,
                     theoretical_csv: Path) -> Tuple[Optional[Path], Optional[Path]]:
    """Chrono CSV and its comparison with the theory, and the tables' 仿真 column; (None, None) after a warning on failure."""
    try:
        chrono_csv = solve_with_chrono(config)
        if chrono_csv is None:
            return None, None
        comparison_dir = generate_comparison_results(config, theoretical_csv, chrono_csv, None)
        write_kinematics_tables(config.output_dir, planned, config.point, config.table_time,
                                read_kinematics_csv(chrono_csv), "仿真", 0.0)
        return chrono_csv, comparison_dir
    except Terminated:
        raise
    except Exception as error:
        config.chrono_status = f"失败（{type(error).__name__}: {error}）"
        print(f"警告：Chrono 结果处理失败，只保留理论结果：{error}", flush=True)
        write_kinematics_tables(config.output_dir, planned, config.point, config.table_time)
        return None, None


def generate_comparison_results(config: ExperimentConfig, theoretical_csv: Path, chrono_csv: Optional[Path],
                                actual_csv: Optional[Path]) -> Path:
    """Compare the theory with the Chrono solve and the measured run (raw and fitted), whichever exist."""
    filtered_csv = actual_csv.parent / FILTERED_KINEMATICS_CSV if actual_csv is not None else None
    candidates = (
        ("chrono", "Chrono 仿真", chrono_csv),
        ("actual", "实测", actual_csv),
        ("actual_fit", f"实测（拟合 ±{config.accel_window_s * 1e3:.0f} ms）", filtered_csv),
    )
    platforms = {key: (label, path) for key, label, path in candidates if path is not None and path.exists()}
    comparison_dir = config.output_dir / COMPARISON_DIR
    lags = write_comparison(
        comparison_dir,
        read_kinematics_csv(theoretical_csv),
        {key: read_kinematics_csv(path) for key, (_, path) in platforms.items()},
        {"理论": theoretical_csv, **dict(platforms.values())},
        config.point,
        config.smooth_window,
    )
    config.lag_s = lags.get("actual")
    return comparison_dir


def describe_lag(lag_s: Optional[float], actual_csv: Optional[Path]) -> str:
    if actual_csv is None:
        return "(无实测)"
    return f"{lag_s:.3f}" if lag_s is not None else "(关节角重叠不足，无法估计)"


def write_metadata(
    path: Path,
    config: ExperimentConfig,
    trajectory: Optional[np.ndarray],
    status: str,
    theoretical_csv: Optional[Path] = None,
    actual_csv: Optional[Path] = None,
    comparison_dir: Optional[Path] = None,
    motion_result: Optional[MotionResult] = None,
    chrono_csv: Optional[Path] = None,
) -> None:
    lines = [
        "运动学集合实验元数据",
        "",
        f"状态: {status}",
        f"创建时间: {config.created_at}",
        f"实验名称: {config.experiment_name or '(未填写)'}",
        f"输出目录: {config.output_dir}",
        f"执行模式: {config.mode}",
        f"轨迹来源: {config.trajectory_source}",
        f"轨迹类型: {config.trajectory_type}",
        f"运动学模型: {MODEL_DESCRIPTION}",
        f"理论方法: {THEORY_DESCRIPTION}",
        f"理论关节角速度/角加速度: {config.theory_rates or '(未生成)'}",
        "力矩采集: 20004 原始数据中的 tau*_raw 列（未标定）",
        "",
        "轨迹参数",
        f"轨迹文件: {config.output_dir / 'trajectory.txt'}",
        f"已有轨迹原始路径: {config.existing_trajectory_original_path or '(无)'}",
        f"关节角速度文件: {config.output_dir / TRAJECTORY_RATES_FILE}",
        f"关节角速度原始路径: {config.existing_rates_original_path or '(无)'}",
        f"起点: {config.start_values}",
        f"终点: {config.end_values}",
        f"角度变化量: {config.delta_values}",
        f"时间输入方式: {config.time_input_mode or '(已有轨迹)'}",
        f"加速时间 s: {config.accel_time}",
        f"匀速时间 s: {config.cruise_time}",
        f"减速时间 s: {config.decel_time}",
        f"总时间 s: {config.total_time}",
        f"采样周期 s: {SAMPLE_PERIOD_S}",
        "",
        "机械臂执行参数",
        f"机械臂 IP: {config.robot_ip}",
        f"全局速度百分比: {config.global_speed}",
        f"MoveJ 到起点速度: {config.move_to_start_speed}",
        f"是否跳过 MoveJ 到起点: {config.skip_start_move}",
        f"是否跳过工具坐标系配置: {config.skip_tool_config}",
        f"等待启动文件: {config.wait_for_start_file or '(无)'}",
        f"等待启动文件超时 s: {config.wait_timeout}",
        f"ServoJ cmdT: {robot_config.SERVO_PERIOD_S}（按固定截止时刻发送）",
        f"平滑窗口: {config.smooth_window}",
        f"实测速度、加速度拟合半窗口 s: {config.accel_window_s}（局部二次拟合，写入 {FILTERED_KINEMATICS_CSV}）",
    ]

    if trajectory is not None:
        lines.extend(
            [
                "",
                "轨迹统计",
                f"轨迹点数量: {len(trajectory)}",
                f"轨迹起点: {trajectory[0].tolist()}",
                f"轨迹终点: {trajectory[-1].tolist()}",
                f"理论时长 s: {(len(trajectory) - 1) * SAMPLE_PERIOD_S:.6f}",
                "软限位检查: 已通过",
            ]
        )

    lines.extend(
        [
            "",
            "输出文件",
            f"理想关节角图片: {config.output_dir / 'ideal_joint_angles.png'}",
            f"理论运动学 CSV: {theoretical_csv or '(未生成)'}",
            f"理论关节中心合速度图: {config.output_dir / 'theoretical_joint_center_speeds.png'}",
            f"理论关节中心 XYZ 速度分量目录: {config.output_dir / 'theoretical_joint_center_velocity_components'}",
            f"Chrono 求解: {config.chrono_status or '(未启用)'}",
            f"Chrono 运动学 CSV: {chrono_csv or '(未生成)'}",
            f"实际运动学 CSV: {actual_csv or '(未生成)'}",
            f"对比目录（理论与 Chrono、实测中已有的平台）: {comparison_dir or '(未生成)'}",
            f"数据记录表（表 4.2-1 至 4.2-7，目标点 {config.point}）: {config.output_dir / TABLES_MARKDOWN}",
            f"实测相对理论滞后 s: {describe_lag(config.lag_s, actual_csv)}",
        ]
    )

    if motion_result is not None:
        from fr5lab.experiments.kinematics.measured import SAMPLING_DESCRIPTION, STATE_CSV

        lines.extend(
            [
                "",
                "实机结果",
                f"实测采样: {SAMPLING_DESCRIPTION}",
                f"20004 原始数据: {config.output_dir / STATE_CSV if motion_result.frames else '(未生成)'}",
                f"20004 帧数（含 ServoMoveStart 前和结束后 {RECORD_TAIL_S} s）: {len(motion_result.frames)}",
                f"20004 读取统计: {motion_result.stream_stats}",
                f"零点控制器时间: {motion_result.origin.controller_time if motion_result.origin else '(未发出 ServoJ)'}",
                f"ServoJ 发送: {motion_result.servo_timing()}",
                f"8083 并行记录: {motion_result.parallel_8083_csv or '(未启用)'}",
                f"最终实际关节角: {motion_result.final_joint_angles}",
                f"目标终点: {trajectory[-1].tolist() if trajectory is not None else None}",
                f"终点误差 actual-target deg: {motion_result.endpoint_errors}",
                f"收尾错误: {'；'.join(motion_result.cleanup_errors) or '(无)'}",
                f"运动/采集错误: {motion_result.error_message or '(无)'}",
            ]
        )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    config = collect_config(args)
    trajectory: Optional[np.ndarray] = None
    theoretical_csv: Optional[Path] = None
    chrono_csv: Optional[Path] = None
    actual_csv: Optional[Path] = None
    comparison_dir: Optional[Path] = None
    motion_result: Optional[MotionResult] = None

    def record(status: str) -> None:
        write_metadata(config.output_dir / "metadata.txt", config, trajectory, status, theoretical_csv, actual_csv,
                       comparison_dir, motion_result, chrono_csv)

    try:
        planned = prepare_trajectory(config)
        trajectory = planned.q_deg
        theoretical_csv = write_theory_outputs(config.output_dir, planned)
        write_kinematics_tables(config.output_dir, planned, config.point, config.table_time)
        record("theory_generated")
        if config.chrono:
            chrono_csv, comparison_dir = add_chrono_solve(config, planned, theoretical_csv)
            record("theory_generated")
        print_experiment_summary(config, trajectory)

        if config.mode == "theory-only":
            print("已按 theory-only 模式停止，未连接机械臂。")
            record("theory_only_done")
            return 0

        validate_servo_steps(trajectory, robot_config.MAX_SERVO_RATE_DEG_S, robot_config.MAX_SERVO_ACCEL_DEG_S2)
        if not confirm_motion(config):
            print("用户未确认实机运动，流程停止在理论结果阶段。")
            record("stopped_before_motion")
            return 0

        motion_result = execute_motion_and_collect(config, trajectory)
        # Record the motion before the slower outputs; 8094 kills a stopped job 3 s after SIGTERM.
        record("motion_failed" if motion_result.error_message else "motion_recorded")
        actual_csv = save_actual_results_if_possible(config, motion_result)

        if motion_result.error_message:
            record("motion_failed")
            print("实机运动或采集过程中出现错误，已尽量保存已有数据。")
            print(motion_result.error_message)
            return 1

        if actual_csv is not None:
            comparison_dir = generate_comparison_results(config, theoretical_csv, chrono_csv, actual_csv)
            write_kinematics_tables(config.output_dir, planned, config.point, config.table_time,
                                    read_kinematics_csv(actual_csv), "实测", config.lag_s)

        record("done")
        print(f"运动学集合实验完成，输出目录: {config.output_dir}")
        return 0
    except Exception:
        error_text = traceback.format_exc()
        record("failed_before_or_during_pipeline")
        with (config.output_dir / "error.txt").open("w", encoding="utf-8") as handle:
            handle.write(error_text)
        print(error_text, file=sys.stderr)
        print(f"流程异常退出，已写入错误信息: {config.output_dir / 'error.txt'}", file=sys.stderr)
        return 1


def main(argv: Optional[List[str]] = None) -> None:
    install_sigterm_handler()
    raise SystemExit(run(argv))


if __name__ == "__main__":
    main()
