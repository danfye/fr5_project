import argparse
import ctypes
import json
import shutil
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np

try:
    from akai_fr_xmlrpc import AkaiFrXmlRPC
except ImportError:
    # Vendor SDK absent: fall back to the in-repo stub under src/sim/akai_fr_xmlrpc.
    sys.path.append(str(Path(__file__).resolve().parents[1] / "sim"))
    from akai_fr_xmlrpc import AkaiFrXmlRPC

from calculate_fr5_joint_centers_chrono_cad import (
    JOINT_NAMES,
    calculate_joint_centers,
    calculate_speed_rows,
    calculate_velocity_rows,
    save_speed_plot as save_theoretical_speed_plot,
    save_velocity_component_plots as save_theoretical_velocity_component_plots,
    write_trajectory_csv as write_theoretical_trajectory_csv,
)
from compare_theoretical_actual_kinematics import (
    DEFAULT_SMOOTH_WINDOW,
    ensure_joint_angle_velocity_fields,
    plot_center_component_comparison,
    plot_center_speed_grid,
    plot_joint_grid,
    read_csv as read_kinematics_csv,
)
from compare_theoretical_actual_kinematics_chrono_cad import (
    write_metadata as write_comparison_metadata,
)
from generate_joint_trajectory_sync_trapezoid import (
    JOINT_LIMITS_DEG,
    NUM_JOINTS,
    SAMPLE_PERIOD,
    build_trapezoid_trajectory,
    save_trajectory,
    save_trajectory_plot,
    validate_joint_values,
    validate_phase_times,
    validate_trajectory,
)
from run_joint_trajectory_with_actual_kinematics_chrono_cad import (
    AXIS_POS,
    AXES_ID,
    AXES_TYPE,
    CMD_T,
    CMD_TYPE,
    GLOBAL_SPEED,
    INSTALL_TYPE,
    LOAD_NUM,
    ROBOT_ARM_IP,
    TCP,
    TOOL_ID,
    USER_ID,
    ActualJointCollector,
    save_all_results,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"
DEFAULT_OUTPUT_ROOT = WORK_ROOT / "运动学实验结果"
TRAJECTORY_TYPE_TRAPEZOID = "trapezoid"
MODEL_DESCRIPTION = (
    "calculate_fr5_joint_centers_chrono_cad.py 已确认关节中心模型；"
    "关节中心采用旋转轴与连杆中心线交点，J3 符号约定与 Chrono web-control 保持一致。"
)


@dataclass
class ExperimentConfig:
    experiment_name: str
    output_root: Path
    output_dir: Path
    mode: str
    trajectory_source: str
    trajectory_type: str = TRAJECTORY_TYPE_TRAPEZOID
    existing_trajectory_original_path: Optional[Path] = None
    start_values: Optional[List[float]] = None
    end_values: Optional[List[float]] = None
    delta_values: Optional[List[float]] = None
    accel_time: Optional[float] = None
    cruise_time: Optional[float] = None
    decel_time: Optional[float] = None
    total_time: Optional[float] = None
    time_input_mode: Optional[str] = None
    robot_ip: str = ROBOT_ARM_IP
    global_speed: float = GLOBAL_SPEED
    move_to_start_speed: Optional[float] = None
    skip_start_move: bool = False
    skip_tool_config: bool = False
    yes_run: bool = False
    smooth_window: int = DEFAULT_SMOOTH_WINDOW
    wait_for_start_file: Optional[Path] = None
    wait_timeout: float = 30.0
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


@dataclass
class MotionResult:
    samples: List[Tuple[float, List[float]]] = field(default_factory=list)
    final_joint_angles: Optional[List[float]] = None
    final_joint_read_error: Optional[str] = None
    endpoint_errors: Optional[List[float]] = None
    error_message: Optional[str] = None
    servo_end_error: Optional[str] = None


class ActualLiveSpeedWriter:
    def __init__(self, collector: ActualJointCollector, output_path: Path, interval_s: float = 0.1):
        self.collector = collector
        self.output_path = output_path
        self.interval_s = interval_s
        self.running = False
        self.thread = threading.Thread(target=self._worker, daemon=True)

    def start(self) -> None:
        self.running = True
        self.thread.start()

    def stop(self) -> None:
        self.running = False
        if self.thread.is_alive():
            self.thread.join(timeout=1.0)

    def _write_latest(self) -> None:
        samples = self.collector.position_samples[-2:]
        if len(samples) < 2:
            return
        previous_t, previous_angles = samples[0]
        current_t, current_angles = samples[1]
        dt = current_t - previous_t
        if dt <= 0:
            return

        previous_centers = calculate_joint_centers(previous_angles)
        current_centers = calculate_joint_centers(current_angles)
        speeds = []
        for joint_name in JOINT_NAMES:
            displacement = np.asarray(current_centers[joint_name]) - np.asarray(previous_centers[joint_name])
            speeds.append(float(np.linalg.norm(displacement) / dt))

        payload = {
            "time_s": float(current_t),
            "sample_count": len(self.collector.position_samples),
            "actualMmS": speeds,
            "updated_at": time.time(),
        }
        tmp_path = self.output_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        tmp_path.replace(self.output_path)

    def _worker(self) -> None:
        while self.running:
            try:
                self._write_latest()
            except Exception:
                pass
            time.sleep(self.interval_s)


PROGRAM_STATE_MSG = {
    1: "STOP",
    2: "RUNNING",
    3: "PAUSE",
    4: "DRAG",
}
ROBOT_STATE_MSG = {
    1: "STOP",
    2: "RUNNING",
    3: "PAUSE",
    4: "DRAG",
}
ROBOT_MODE_MSG = {
    0: "AUTO",
    1: "MANUAL",
    2: "DRAG",
}


def _format_number_list(values, limit: int = 6) -> str:
    try:
        items = list(values)[:limit]
    except TypeError:
        return str(values)
    return "[" + ", ".join(f"{float(value):.6f}" for value in items) + "]"


def _field_received(pkg, name: str) -> bool:
    """Return False when a 20004 field lies beyond the payload the controller sent.

    With the vendored SDK (V20260424, matched to controller v3.9.4) every field is sent.
    An SDK built for v3.9.5 has a longer struct, so its trailing fields such as
    rbtEnableState would hold stale buffer bytes. The struct starts with
    frame_head(2) + frame_cnt(1) + data_len(2).
    """
    descriptor = getattr(type(pkg), name, None)
    data_len = getattr(pkg, "data_len", None)
    if descriptor is None or data_len is None or not hasattr(descriptor, "offset"):
        return True
    return descriptor.offset + descriptor.size <= 5 + int(data_len)


def _state_value(pkg, *names, default=None):
    for name in names:
        if hasattr(pkg, name):
            return getattr(pkg, name) if _field_received(pkg, name) else default
    return default


def format_robot_state_snapshot(label: str, source: str, pkg, age_s: Optional[float] = None) -> str:
    fields = [f"{label} ({source})"]
    if age_s is not None:
        fields.append(f"状态年龄={age_s * 1000:.1f}ms")

    program_state = _state_value(pkg, "program_state")
    if program_state is not None:
        fields.append(f"program_state={program_state}({PROGRAM_STATE_MSG.get(int(program_state), 'UNKNOWN')})")

    robot_state = _state_value(pkg, "robot_state")
    if robot_state is not None:
        fields.append(f"robot_state={robot_state}({ROBOT_STATE_MSG.get(int(robot_state), 'UNKNOWN')})")

    robot_mode = _state_value(pkg, "robot_mode")
    if robot_mode is not None:
        fields.append(f"robot_mode={robot_mode}({ROBOT_MODE_MSG.get(int(robot_mode), 'UNKNOWN')})")

    main_code = _state_value(pkg, "main_code", "main_err_code")
    sub_code = _state_value(pkg, "sub_code", "sub_err_code")
    if main_code is not None or sub_code is not None:
        fields.append(f"error=({main_code},{sub_code})")

    compact_fields = [
        ("emergency", "EmergencyStop"),
        ("motion_done", "motion_done", "robot_motion_done"),
        ("queue", "mc_queue_len"),
        ("collision", "collisionState"),
        ("safety0", "safety_stop0_state"),
        ("safety1", "safety_stop1_state"),
        ("enable", "rbtEnableState"),
        ("servoJCmdNum", "servoJCmdNum"),
        ("tool", "tool", "tool_id"),
        ("user", "user"),
    ]
    for label_name, *attr_names in compact_fields:
        value = _state_value(pkg, *attr_names)
        if value is not None:
            fields.append(f"{label_name}={value}")

    joints = _state_value(pkg, "jt_cur_pos")
    if joints is not None:
        fields.append(f"joints={_format_number_list(joints)}")

    tool_coord = _state_value(pkg, "toolCoord", "tool_coord")
    if tool_coord is not None:
        fields.append(f"toolCoord={_format_number_list(tool_coord)}")

    load = _state_value(pkg, "load", "load_weight")
    if load is not None:
        fields.append(f"load={float(load):.6f}")

    return "控制器状态快照: " + " | ".join(fields)


def print_robot_state_snapshot(label: str, arm: Optional[AkaiFrXmlRPC] = None, collector=None) -> None:
    printed = False
    if arm is not None and getattr(arm, "_state_received", False):
        age_s = time.time() - float(getattr(arm, "_last_state_update_time", time.time()))
        print(format_robot_state_snapshot(label, "20004", arm.robot_state_pkg, age_s=age_s))
        printed = True

    collector_pkg = getattr(collector, "last_status_pkg", None) if collector is not None else None
    if collector_pkg is not None:
        print(format_robot_state_snapshot(label, "8083", collector_pkg))
        printed = True

    if not printed:
        print(f"控制器状态快照: {label} 暂无可用状态帧")


def describe_layout_mismatch(pkg) -> Optional[str]:
    """Describe a 20004 layout mismatch between the installed SDK and the controller.

    A frame is 5 header bytes + data_len payload bytes + 2 checksum bytes. When the SDK
    struct has another size it was built for another controller version, and every
    field after the first difference is read from the wrong offset (V20260606 vs
    controller v3.9.4 diverge after byte 582), so no state value can be trusted.
    """
    data_len = int(getattr(pkg, "data_len", 0) or 0)
    if data_len <= 0:
        return None
    sdk_size = ctypes.sizeof(type(pkg))
    frame_size = 5 + data_len + 2
    if sdk_size == frame_size:
        return None
    return (
        f"SDK 状态结构与控制器版本不匹配(SDK {sdk_size} 字节, 控制器帧 {frame_size} 字节)，"
        "请用 scripts/install_robot_sdk.sh 安装仓库内的 SDK"
    )


def infer_servo_reject_reasons(arm: Optional[AkaiFrXmlRPC], collector=None) -> List[str]:
    pkg = None
    if arm is not None and getattr(arm, "_state_received", False):
        pkg = arm.robot_state_pkg
        mismatch = describe_layout_mismatch(pkg)
        if mismatch:
            return [mismatch]
    elif collector is not None:
        pkg = getattr(collector, "last_status_pkg", None)

    if pkg is None:
        return ["未取得控制器状态帧"]

    reasons = []
    program_state = _state_value(pkg, "program_state")
    if program_state is not None and int(program_state) in (2, 3, 4):
        reasons.append(f"程序状态不是停止(program_state={program_state})")

    robot_state = _state_value(pkg, "robot_state")
    if robot_state is not None and int(robot_state) in (2, 3, 4):
        reasons.append(f"机器人运动状态不是停止(robot_state={robot_state})")

    main_code = _state_value(pkg, "main_code", "main_err_code", default=0)
    sub_code = _state_value(pkg, "sub_code", "sub_err_code", default=0)
    if int(main_code or 0) != 0 or int(sub_code or 0) != 0:
        reasons.append(f"控制器有主/子故障码({main_code},{sub_code})")

    emergency = _state_value(pkg, "EmergencyStop", default=0)
    if int(emergency or 0) != 0:
        reasons.append(f"急停有效(EmergencyStop={emergency})")

    collision = _state_value(pkg, "collisionState", default=0)
    if int(collision or 0) != 0:
        reasons.append(f"碰撞状态有效(collisionState={collision})")

    safety0 = _state_value(pkg, "safety_stop0_state", default=0)
    safety1 = _state_value(pkg, "safety_stop1_state", default=0)
    if int(safety0 or 0) != 0 or int(safety1 or 0) != 0:
        reasons.append(f"安全停止有效(safety0={safety0}, safety1={safety1})")

    queue_len = _state_value(pkg, "mc_queue_len", default=0)
    if int(queue_len or 0) > 0:
        reasons.append(f"运动队列未清空(queue={queue_len})")

    enable = _state_value(pkg, "rbtEnableState")
    if enable is not None and int(enable) == 0:
        reasons.append(f"机器人未使能(enable={enable})")

    return reasons


def ensure_robot_ready_for_external_control(arm: AkaiFrXmlRPC, label: str) -> None:
    print_robot_state_snapshot(label, arm=arm)
    reasons = infer_servo_reject_reasons(arm)
    blocking_reasons = [reason for reason in reasons if reason != "未取得控制器状态帧"]
    if blocking_reasons:
        raise RuntimeError("实机预检失败，控制器当前不允许外部轨迹控制: " + "；".join(blocking_reasons))


def configure_tool_for_servo(arm: AkaiFrXmlRPC) -> None:
    error_code = arm.SetToolCoord(AXES_ID, TCP, AXES_TYPE, INSTALL_TYPE, TOOL_ID, LOAD_NUM)
    print(f"工具坐标系配置错误码: {error_code}")
    if error_code == 0:
        print("工具坐标系配置成功")
        return
    if error_code == 14:
        print("工具坐标系配置返回 14，按已存在工具坐标继续执行。")
        return
    raise RuntimeError(f"工具坐标系配置失败，错误码: {error_code}")


def start_servo_with_retry(arm: AkaiFrXmlRPC) -> int:
    error_code = arm.ServoMoveStart(cmdType=CMD_TYPE)
    if error_code == 0:
        return 0
    print(f"ServoMoveStart 首次错误码: {error_code}")
    if error_code == 14:
        end_error = arm.ServoMoveEnd(cmdType=CMD_TYPE)
        print(f"ServoMoveStart 恢复调用 ServoMoveEnd 错误码: {end_error}")
        time.sleep(0.2)
        retry_error = arm.ServoMoveStart(cmdType=CMD_TYPE)
        print(f"ServoMoveStart 重试错误码: {retry_error}")
        return retry_error
    return error_code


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
    raise FileNotFoundError(f"轨迹文件不存在: {raw_path}")


def load_trajectory_txt(path: Path) -> np.ndarray:
    trajectory = np.loadtxt(path, delimiter=",")
    if trajectory.ndim == 1:
        trajectory = trajectory.reshape(1, -1)
    if trajectory.shape[1] != NUM_JOINTS:
        raise ValueError("轨迹文件必须是 6 列关节角数据。")
    return trajectory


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
    parser.add_argument("--start", default=None, help="生成新轨迹时的起点，例如 40,-100,90,10,10,0。")
    parser.add_argument("--end", default=None, help="生成新轨迹时的终点，例如 40,-70,130,10,10,0。")
    parser.add_argument("--accel-time", type=float, default=None, help="同步梯形轨迹加速时间，单位 s。")
    parser.add_argument("--cruise-time", type=float, default=None, help="同步梯形轨迹匀速时间，单位 s。")
    parser.add_argument("--decel-time", type=float, default=None, help="同步梯形轨迹减速时间，单位 s。")
    parser.add_argument(
        "--total-time",
        type=float,
        default=None,
        help="只输入总时间时使用，脚本按 2:3:2 自动分配加速/匀速/减速时间。",
    )
    parser.add_argument("--robot-ip", default=None, help=f"机械臂 IP，默认 {ROBOT_ARM_IP}。")
    parser.add_argument("--global-speed", type=float, default=None, help=f"全局速度百分比，默认 {GLOBAL_SPEED}。")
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
        "--smooth-window",
        type=int,
        default=None,
        help=f"实际曲线平滑窗口，默认 {DEFAULT_SMOOTH_WINDOW}。",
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
        robot_ip=args.robot_ip or ROBOT_ARM_IP,
        global_speed=args.global_speed if args.global_speed is not None else GLOBAL_SPEED,
        move_to_start_speed=args.move_to_start_speed,
        skip_start_move=args.skip_start_move,
        skip_tool_config=args.skip_tool_config,
        yes_run=args.yes_run,
        smooth_window=args.smooth_window if args.smooth_window is not None else DEFAULT_SMOOTH_WINDOW,
        wait_for_start_file=args.wait_for_start_file.expanduser() if args.wait_for_start_file else None,
        wait_timeout=args.wait_timeout,
    )

    if not 0 <= config.global_speed <= 100:
        raise ValueError("全局速度百分比必须在 0 到 100 之间。")
    if config.move_to_start_speed is None:
        config.move_to_start_speed = config.global_speed
    if not 0 <= config.move_to_start_speed <= 100:
        raise ValueError("起点移动速度必须在 0 到 100 之间。")
    if config.smooth_window < 1:
        raise ValueError("平滑窗口必须大于 0。")
    if config.wait_timeout <= 0:
        raise ValueError("等待启动文件超时时间必须大于 0。")

    if config.trajectory_source == "existing":
        raw_path = args.existing_trajectory
        if raw_path is None:
            raw_path = prompt_text("已有轨迹文件路径")
        config.existing_trajectory_original_path = resolve_existing_path(raw_path)
        return config

    start_values = parse_float_list(args.start, "起点") if args.start else prompt_float_list("轨迹起点")
    end_values = parse_float_list(args.end, "终点") if args.end else prompt_float_list("轨迹终点")
    validate_joint_values("轨迹起点", start_values)
    validate_joint_values("轨迹终点", end_values)

    config.start_values = start_values
    config.end_values = end_values
    config.delta_values = [end_values[index] - start_values[index] for index in range(NUM_JOINTS)]

    phase_values_provided = (
        args.accel_time is not None
        or args.cruise_time is not None
        or args.decel_time is not None
    )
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


def prepare_trajectory(config: ExperimentConfig) -> np.ndarray:
    trajectory_path = config.output_dir / "trajectory.txt"

    if config.trajectory_source == "existing":
        assert config.existing_trajectory_original_path is not None
        shutil.copyfile(config.existing_trajectory_original_path, trajectory_path)
        trajectory = load_trajectory_txt(trajectory_path)
        config.start_values = trajectory[0].tolist()
        config.end_values = trajectory[-1].tolist()
        config.delta_values = [
            config.end_values[index] - config.start_values[index] for index in range(NUM_JOINTS)
        ]
    else:
        assert config.start_values is not None
        assert config.delta_values is not None
        assert config.accel_time is not None
        assert config.cruise_time is not None
        assert config.decel_time is not None
        trajectory_list = build_trapezoid_trajectory(
            start_values=config.start_values,
            delta_values=config.delta_values,
            accel_time=config.accel_time,
            cruise_time=config.cruise_time,
            decel_time=config.decel_time,
        )
        validate_trajectory(trajectory_list)
        save_trajectory(trajectory_path, trajectory_list)
        trajectory = np.asarray(trajectory_list, dtype=float)

    validate_joint_values("轨迹起点", trajectory[0].tolist())
    validate_joint_values("轨迹终点", trajectory[-1].tolist())
    validate_trajectory(trajectory.tolist())
    save_trajectory_plot(config.output_dir / "ideal_joint_angles.png", trajectory.tolist())
    return trajectory


def generate_theoretical_results(output_dir: Path, trajectory: np.ndarray) -> Path:
    trajectory_list = trajectory.tolist()
    center_rows = [calculate_joint_centers(joint_angles) for joint_angles in trajectory_list]
    velocity_rows = calculate_velocity_rows(center_rows, SAMPLE_PERIOD)
    speed_rows = calculate_speed_rows(velocity_rows)

    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    theoretical_speed_plot = output_dir / "theoretical_joint_center_speeds.png"
    component_dir = output_dir / "theoretical_joint_center_velocity_components"

    write_theoretical_trajectory_csv(
        theoretical_csv,
        trajectory_list,
        center_rows,
        velocity_rows,
        speed_rows,
        SAMPLE_PERIOD,
    )
    save_theoretical_speed_plot(theoretical_speed_plot, speed_rows, SAMPLE_PERIOD)
    save_theoretical_velocity_component_plots(component_dir, velocity_rows, SAMPLE_PERIOD)
    return theoretical_csv


def print_experiment_summary(config: ExperimentConfig, trajectory: np.ndarray) -> None:
    print("\n运动学实验准备完成")
    print(f"输出目录: {config.output_dir}")
    print(f"执行模式: {config.mode}")
    print(f"轨迹来源: {config.trajectory_source}")
    print(f"轨迹点数量: {len(trajectory)}")
    print(f"轨迹起点: {trajectory[0].tolist()}")
    print(f"轨迹终点: {trajectory[-1].tolist()}")
    print(f"采样周期: {SAMPLE_PERIOD} s")
    print(f"理论总时长: {(len(trajectory) - 1) * SAMPLE_PERIOD:.6f} s")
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
    result = MotionResult()
    arm = None
    collector = None
    live_speed_writer = None
    servo_started = False

    try:
        arm = AkaiFrXmlRPC(ip=config.robot_ip)
        ensure_robot_ready_for_external_control(arm, "实机连接建立后")
        if config.skip_tool_config:
            print("已按参数跳过工具坐标系配置。")
        else:
            configure_tool_for_servo(arm)
            print_robot_state_snapshot("工具坐标系配置后", arm=arm)

        error_code = arm.SetSpeed(config.global_speed)
        if error_code != 0:
            raise RuntimeError(f"全局速度设置失败，错误码: {error_code}")
        print(f"全局速度设置成功: {config.global_speed}%")

        if config.skip_start_move:
            print("已按参数跳过 MoveJ 到轨迹起点。")
        else:
            error_code = arm.MoveJ(trajectory[0].tolist(), TOOL_ID, USER_ID, vel=config.move_to_start_speed)
            if error_code != 0:
                raise RuntimeError(f"移动到轨迹起点失败，错误码: {error_code}")
            print("已移动到轨迹起点")

        wait_for_start_file(config)
        print_robot_state_snapshot("仿真 ready 后 ServoMoveStart 前", arm=arm)

        collector = ActualJointCollector(robot_ip=config.robot_ip)
        collector.start()
        live_speed_writer = ActualLiveSpeedWriter(
            collector,
            config.output_dir / "actual_live_speed.json",
        )
        live_speed_writer.start()
        print("仿真 ready 后开始采集实际关节角度")

        error_code = start_servo_with_retry(arm)
        if error_code != 0:
            print_robot_state_snapshot("ServoMoveStart 失败后", arm=arm, collector=collector)
            reasons = infer_servo_reject_reasons(arm, collector=collector)
            reason_text = "；".join(reasons) if reasons else "控制器状态未显示明确禁止原因"
            raise RuntimeError(f"伺服位置控制开始失败，错误码: {error_code}；可能原因: {reason_text}")
        servo_started = True
        print("伺服模式启动成功")

        for cmd_id, joint_angle_deg in enumerate(trajectory):
            error_code = arm.ServoJ(joint_angle_deg.tolist(), AXIS_POS, cmdT=CMD_T, id=cmd_id, cmdType=CMD_TYPE)
            if error_code != 0:
                raise RuntimeError(f"第 {cmd_id + 1} 个轨迹点执行失败，错误码: {error_code}")
            time.sleep(CMD_T)

        print("轨迹点发送完成")
    except Exception:
        result.error_message = traceback.format_exc()
    finally:
        if servo_started and arm is not None:
            end_error = arm.ServoMoveEnd(cmdType=CMD_TYPE)
            if end_error != 0:
                result.servo_end_error = f"伺服位置控制结束失败，错误码: {end_error}"
                print(result.servo_end_error)

        if live_speed_writer is not None:
            live_speed_writer.stop()

        if collector is not None:
            collector.stop()
            result.samples = collector.position_samples[:]
            print(f"实际关节角采集已停止，样本数: {len(result.samples)}")

        if arm is not None:
            try:
                read_error, final_angles = arm.GetActualJointPosDegree()
                if read_error == 0:
                    result.final_joint_angles = [float(value) for value in final_angles]
                    target = trajectory[-1].tolist()
                    result.endpoint_errors = [
                        result.final_joint_angles[index] - target[index] for index in range(NUM_JOINTS)
                    ]
                else:
                    result.final_joint_read_error = f"读取最终关节角失败，错误码: {read_error}"
            except Exception as exc:
                result.final_joint_read_error = f"读取最终关节角异常: {exc}"
            finally:
                arm.CloseRPC()
                print("机械臂连接已关闭")

    return result


def save_actual_results_if_possible(
    output_dir: Path,
    trajectory_path: Path,
    config: ExperimentConfig,
    trajectory: np.ndarray,
    samples: List[Tuple[float, List[float]]],
) -> Optional[Path]:
    if not samples:
        print("没有采集到实际关节角度数据，跳过实际图像和实际 CSV 生成。")
        return None
    save_all_results(
        output_dir,
        trajectory_path,
        config.robot_ip,
        config.global_speed,
        trajectory,
        samples,
        config.smooth_window,
    )
    return output_dir / "actual_joint_centers_and_velocities.csv"


def generate_comparison_results(
    output_dir: Path,
    theoretical_csv: Path,
    actual_csv: Path,
    smooth_window: int,
) -> Path:
    theoretical = read_kinematics_csv(theoretical_csv, normalize_time=False)
    actual = read_kinematics_csv(actual_csv, normalize_time=True)
    ensure_joint_angle_velocity_fields(theoretical)
    ensure_joint_angle_velocity_fields(actual)

    comparison_dir = output_dir / "comparison"
    comparison_dir.mkdir(parents=True, exist_ok=True)

    plot_joint_grid(
        comparison_dir / "joint_angle_compare.png",
        theoretical,
        actual,
        "q{joint_index}_deg",
        "Theoretical vs Actual Joint Angles",
        "(deg)",
        smooth_window,
    )
    plot_joint_grid(
        comparison_dir / "joint_angle_velocity_compare.png",
        theoretical,
        actual,
        "q{joint_index}_deg_s",
        "Theoretical vs Actual Joint Angular Velocities",
        "(deg/s)",
        smooth_window,
    )
    plot_center_speed_grid(
        comparison_dir / "joint_center_speed_compare.png",
        theoretical,
        actual,
        smooth_window,
    )
    plot_center_component_comparison(
        comparison_dir / "joint_center_velocity_components_compare",
        theoretical,
        actual,
        smooth_window,
    )
    write_comparison_metadata(comparison_dir, theoretical_csv, actual_csv, smooth_window)
    return comparison_dir


def write_metadata(
    path: Path,
    config: ExperimentConfig,
    trajectory: Optional[np.ndarray],
    status: str,
    theoretical_csv: Optional[Path] = None,
    actual_csv: Optional[Path] = None,
    comparison_dir: Optional[Path] = None,
    motion_result: Optional[MotionResult] = None,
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
        f"力矩采集: 未采集",
        "",
        "轨迹参数",
        f"轨迹文件: {config.output_dir / 'trajectory.txt'}",
        f"已有轨迹原始路径: {config.existing_trajectory_original_path or '(无)'}",
        f"起点: {config.start_values}",
        f"终点: {config.end_values}",
        f"角度变化量: {config.delta_values}",
        f"时间输入方式: {config.time_input_mode or '(已有轨迹)'}",
        f"加速时间 s: {config.accel_time}",
        f"匀速时间 s: {config.cruise_time}",
        f"减速时间 s: {config.decel_time}",
        f"总时间 s: {config.total_time}",
        f"采样周期 s: {SAMPLE_PERIOD}",
        "",
        "机械臂执行参数",
        f"机械臂 IP: {config.robot_ip}",
        f"全局速度百分比: {config.global_speed}",
        f"MoveJ 到起点速度: {config.move_to_start_speed}",
        f"是否跳过 MoveJ 到起点: {config.skip_start_move}",
        f"是否跳过工具坐标系配置: {config.skip_tool_config}",
        f"等待启动文件: {config.wait_for_start_file or '(无)'}",
        f"等待启动文件超时 s: {config.wait_timeout}",
        f"ServoJ cmdT: {CMD_T}",
        f"平滑窗口: {config.smooth_window}",
    ]

    if trajectory is not None:
        lines.extend(
            [
                "",
                "轨迹统计",
                f"轨迹点数量: {len(trajectory)}",
                f"轨迹起点: {trajectory[0].tolist()}",
                f"轨迹终点: {trajectory[-1].tolist()}",
                f"理论时长 s: {(len(trajectory) - 1) * SAMPLE_PERIOD:.6f}",
                f"软限位检查: 已通过",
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
            f"实际运动学 CSV: {actual_csv or '(未生成)'}",
            f"理论/实际对比目录: {comparison_dir or '(未生成)'}",
        ]
    )

    if motion_result is not None:
        lines.extend(
            [
                "",
                "实机结果",
                f"采集样本数: {len(motion_result.samples)}",
                f"最终实际关节角: {motion_result.final_joint_angles}",
                f"目标终点: {trajectory[-1].tolist() if trajectory is not None else None}",
                f"终点误差 actual-target deg: {motion_result.endpoint_errors}",
                f"最终关节角读取错误: {motion_result.final_joint_read_error or '(无)'}",
                f"ServoMoveEnd 错误: {motion_result.servo_end_error or '(无)'}",
                f"运动/采集错误: {motion_result.error_message or '(无)'}",
            ]
        )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run() -> int:
    parser = build_parser()
    args = parser.parse_args()
    config = collect_config(args)
    trajectory: Optional[np.ndarray] = None
    theoretical_csv: Optional[Path] = None
    actual_csv: Optional[Path] = None
    comparison_dir: Optional[Path] = None
    motion_result: Optional[MotionResult] = None
    metadata_path = config.output_dir / "metadata.txt"

    try:
        trajectory = prepare_trajectory(config)
        theoretical_csv = generate_theoretical_results(config.output_dir, trajectory)
        write_metadata(metadata_path, config, trajectory, "theory_generated", theoretical_csv)
        print_experiment_summary(config, trajectory)

        if config.mode == "theory-only":
            print("已按 theory-only 模式停止，未连接机械臂。")
            write_metadata(metadata_path, config, trajectory, "theory_only_done", theoretical_csv)
            return 0

        if not confirm_motion(config):
            print("用户未确认实机运动，流程停止在理论结果阶段。")
            write_metadata(metadata_path, config, trajectory, "stopped_before_motion", theoretical_csv)
            return 0

        motion_result = execute_motion_and_collect(config, trajectory)
        actual_csv = save_actual_results_if_possible(
            config.output_dir,
            config.output_dir / "trajectory.txt",
            config,
            trajectory,
            motion_result.samples,
        )

        if motion_result.error_message:
            write_metadata(
                metadata_path,
                config,
                trajectory,
                "motion_failed",
                theoretical_csv,
                actual_csv,
                comparison_dir,
                motion_result,
            )
            print("实机运动或采集过程中出现错误，已尽量保存已有数据。")
            print(motion_result.error_message)
            return 1

        if actual_csv is not None:
            comparison_dir = generate_comparison_results(
                config.output_dir,
                theoretical_csv,
                actual_csv,
                config.smooth_window,
            )

        write_metadata(
            metadata_path,
            config,
            trajectory,
            "done",
            theoretical_csv,
            actual_csv,
            comparison_dir,
            motion_result,
        )
        print(f"运动学集合实验完成，输出目录: {config.output_dir}")
        return 0
    except Exception:
        error_text = traceback.format_exc()
        fallback_config = config
        write_metadata(
            metadata_path,
            fallback_config,
            trajectory,
            "failed_before_or_during_pipeline",
            theoretical_csv,
            actual_csv,
            comparison_dir,
            motion_result,
        )
        with (config.output_dir / "error.txt").open("w", encoding="utf-8") as handle:
            handle.write(error_text)
        print(error_text, file=sys.stderr)
        print(f"流程异常退出，已写入错误信息: {config.output_dir / 'error.txt'}", file=sys.stderr)
        return 1


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
