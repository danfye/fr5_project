"""The kinematics job: the fr5lab web_input command, start, stop, log summary and restore."""

import os
import signal
import subprocess
import time
import uuid

from . import runs
from .config import (
    DEFAULT_SMOOTH_WINDOW,
    JOB_ROOT,
    KINEMATICS_OUTPUT_ROOT,
    KINEMATICS_PYTHON,
    MAX_ABS_JOINT_SPEED,
    REAL_ROBOT_DISABLED_MESSAGE,
    REAL_ROBOT_ENABLED,
    REPO_ROOT,
    SIMULATION_JOB_ID_PATTERN,
    THEORY_CATEGORIES,
    WEB_INPUT_KINEMATICS_MODULE,
    WORK_ROOT,
)
from .runs import (
    CompletedProcessProxy,
    completed_simulation_record,
    latest_kinematics_output_dir,
    link_simulation,
    linked_frame_dir_for_prefix,
)
from .simulation import duration_from_motion_ends


def safe_experiment_name(raw_name):
    cleaned = "".join(
        char if char.isalnum() or char in "-_." else "_"
        for char in str(raw_name or "").strip()
    ).strip("_")
    return cleaned or "web_kinematics"


def parse_joint_list(payload, key):
    values = payload.get(key)
    if not isinstance(values, list) or len(values) != 6:
        raise ValueError(f"{key} must contain exactly 6 numbers.")
    parsed = [float(value) for value in values]
    if not all(abs(value) < 1000 for value in parsed):
        raise ValueError(f"{key} contains an unreasonable value.")
    return parsed


def restore_latest_completed_context():
    """After a restart, show the newest theory output and the simulation run linked to it."""
    if runs.CURRENT_KINEMATICS_JOB:
        return True

    output_dir = latest_kinematics_output_dir()
    if not output_dir:
        return False

    experiment_prefix = output_dir.name.rsplit("_", 2)[0]
    metadata_path = output_dir / "metadata.txt"
    metadata_text = metadata_path.read_text(encoding="utf-8", errors="replace")[-12000:]
    failure_markers = (
        "运动/采集错误: Traceback",
        "实机运动或采集过程中出现错误",
        "伺服位置控制开始失败",
        "实机预检失败",
    )
    restored_return_code = 1 if any(marker in metadata_text for marker in failure_markers) else 0

    runs.CURRENT_KINEMATICS_JOB = new_kinematics_job(
        f"restored_{output_dir.name}", CompletedProcessProxy(restored_return_code), experiment_prefix,
        metadata_path, None, DEFAULT_SMOOTH_WINDOW,
    )
    runs.CURRENT_KINEMATICS_JOB["started_at"] = (output_dir / "theoretical_joint_centers.csv").stat().st_mtime
    runs.CURRENT_KINEMATICS_JOB["output_dir"] = output_dir
    frame_dir = linked_frame_dir_for_prefix(experiment_prefix)
    if frame_dir:
        runs.CURRENT_KINEMATICS_JOB["simulation_job_id"] = frame_dir.name
        if not runs.CURRENT_JOB:
            runs.CURRENT_JOB = completed_simulation_record(frame_dir)
    return True


def stop_kinematics_job():
    if not runs.CURRENT_KINEMATICS_JOB:
        return

    process = runs.CURRENT_KINEMATICS_JOB.get("process")
    if process and process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except PermissionError:
            process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except PermissionError:
                process.kill()
            process.wait(timeout=3)

    log_file = runs.CURRENT_KINEMATICS_JOB.get("log_file")
    if log_file:
        log_file.close()


def build_kinematics_command(payload, job_id):
    initial_values = parse_joint_list(payload, "initial")
    speeds = parse_joint_list(payload, "speeds")
    starts = parse_joint_list(payload, "starts")
    ends = parse_joint_list(payload, "ends")
    mode = payload.get("mode", "theory-only")
    if mode not in {"theory-only", "full"}:
        raise ValueError("mode must be theory-only or full.")
    if mode == "full" and not REAL_ROBOT_ENABLED:
        raise ValueError(REAL_ROBOT_DISABLED_MESSAGE)
    if mode == "full" and not payload.get("confirmRealRobot"):
        raise ValueError("Real robot execution requires confirmRealRobot=true.")
    if payload.get("chrono") and mode != "theory-only":
        raise ValueError("“同时用 Chrono 求解”只用于理论计算（Chrono 求解在运动之前，会错开实机与仿真的同步）。")

    experiment_prefix = safe_experiment_name(payload.get("experimentName"))
    experiment_prefix = safe_experiment_name(f"{experiment_prefix}_{job_id[:8]}")
    duration = duration_from_motion_ends(ends)
    speed_ramp = float(payload.get("speedRamp", 0.15))
    joint_limit_deg = float(payload.get("jointLimitDeg", 180.0))
    if duration <= 0 or duration > 3600:
        raise ValueError("duration must be in (0, 3600].")
    if any(value < 0 for value in starts):
        raise ValueError("starts must be non-negative.")
    if any(value < 0 for value in ends):
        raise ValueError("ends must be non-negative.")
    if any(end + 1e-12 < start for start, end in zip(starts, ends)):
        raise ValueError("each end time must be greater than or equal to its start time.")
    if any(value > duration for value in ends):
        raise ValueError("end times must not exceed duration.")
    if any(abs(value) > MAX_ABS_JOINT_SPEED for value in speeds):
        raise ValueError(f"joint speeds must be within +/-{MAX_ABS_JOINT_SPEED:g} rad/s.")
    if speed_ramp < 0 or speed_ramp > 2.0:
        raise ValueError("speedRamp must be in [0, 2].")
    if joint_limit_deg <= 0 or joint_limit_deg > 360:
        raise ValueError("jointLimitDeg must be in (0, 360].")

    command = [
        KINEMATICS_PYTHON,
        "-m",
        WEB_INPUT_KINEMATICS_MODULE,
        "--experiment-name",
        experiment_prefix,
        "--output-root",
        str(KINEMATICS_OUTPUT_ROOT),
        "--mode",
        mode,
        "--initial",
        ",".join(f"{value:.9g}" for value in initial_values),
        "--joint-speeds",
        ",".join(f"{value:.9g}" for value in speeds),
        "--start-times",
        ",".join(f"{value:.9g}" for value in starts),
        "--end-times",
        ",".join(f"{value:.9g}" for value in ends),
        "--duration",
        f"{duration:.9g}",
        "--speed-ramp",
        f"{speed_ramp:.9g}",
        "--joint-limit-deg",
        f"{joint_limit_deg:.9g}",
    ]

    if payload.get("globalSpeed") is not None:
        command.extend(["--global-speed", f"{float(payload['globalSpeed']):.9g}"])
    if payload.get("moveToStartSpeed") is not None:
        command.extend(["--move-to-start-speed", f"{float(payload['moveToStartSpeed']):.9g}"])
    if payload.get("skipStartMove"):
        command.append("--skip-start-move")
    if payload.get("skipToolConfig"):
        command.append("--skip-tool-config")
    if payload.get("waitForStartFile"):
        command.extend(["--wait-for-start-file", str(payload["waitForStartFile"])])
        command.extend(["--wait-timeout", f"{float(payload.get('waitTimeout', 30.0)):.9g}"])
    if payload.get("smoothWindow") is not None:
        command.extend(["--smooth-window", str(int(payload["smoothWindow"]))])
    if payload.get("chrono"):
        command.append("--chrono")
    if mode == "full":
        command.append("--yes-run")

    return command, experiment_prefix


def new_kinematics_job(job_id, process, experiment_prefix, log_path, log_file, smooth_window, command=()):
    return {
        "id": job_id,
        "process": process,
        "started_at": time.time(),
        "command": list(command),
        "experiment_prefix": experiment_prefix,
        "log_path": log_path,
        "log_file": log_file,
        "output_dir": None,
        "simulation_job_id": None,
        "smooth_window": smooth_window,
        "theory_unlocked": False,
        "theory_check": None,
        "theory_challenge": None,
        "theory_unlocks": {category: False for category in THEORY_CATEGORIES},
        "theory_checks": {category: None for category in THEORY_CATEGORIES},
        "theory_challenges": {category: None for category in THEORY_CATEGORIES},
    }


def simulation_job_id_from_payload(payload):
    """The simulation run a kinematics job should be compared with, if the page names one."""
    simulation_job_id = payload.get("simulationJobId")
    if simulation_job_id in (None, ""):
        return None
    if not isinstance(simulation_job_id, str) or not SIMULATION_JOB_ID_PATTERN.fullmatch(simulation_job_id):
        raise ValueError("simulationJobId 格式不对。")
    if not (JOB_ROOT / simulation_job_id).is_dir():
        raise ValueError(f"找不到虚拟仿真任务 {simulation_job_id}。")
    return simulation_job_id


def start_kinematics_job(payload):
    if runs.CURRENT_KINEMATICS_JOB and runs.CURRENT_KINEMATICS_JOB["process"].poll() is None:
        raise RuntimeError("A kinematics job is already running.")

    KINEMATICS_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    job_log_root = WORK_ROOT / "kinematics_job_logs"
    job_log_root.mkdir(parents=True, exist_ok=True)

    job_id = uuid.uuid4().hex
    command, experiment_prefix = build_kinematics_command(payload, job_id)
    simulation_job_id = simulation_job_id_from_payload(payload)
    log_path = job_log_root / f"{job_id}.log"
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        command,
        cwd=str(REPO_ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    job = new_kinematics_job(job_id, process, experiment_prefix, log_path, log_file,
                             int(payload.get("smoothWindow", DEFAULT_SMOOTH_WINDOW)), command)
    if simulation_job_id:
        link_simulation(job, simulation_job_id)
    runs.CURRENT_KINEMATICS_JOB = job
    return job


def summarize_kinematics_log(log_text, return_code):
    lines = [line.strip() for line in str(log_text or "").splitlines() if line.strip()]
    summary = []
    if return_code is None:
        summary.append("状态: 运行中")
    elif return_code == 0:
        summary.append("状态: 已完成")
    else:
        summary.append(f"状态: 失败，返回码 {return_code}")

    def append_latest(label, patterns):
        for line in reversed(lines):
            if any(pattern in line for pattern in patterns):
                summary.append(f"{label}: {line}")
                return

    append_latest("起点", ["轨迹起点"])
    append_latest("终点", ["轨迹终点"])
    append_latest("限位", ["软限位检查"])
    append_latest("机械臂", ["机械臂 IP", "未连接机械臂", "机械臂连接已关闭"])
    append_latest("连接", ["20004 状态连接成功", "工具坐标系配置成功", "伺服模式启动成功"])
    append_latest("执行", ["已收到仿真 ready 启动信号", "轨迹点发送完成", "运动学集合实验完成"])
    append_latest("同步", ["同步任务启动", "虚拟仿真首帧已生成", "MoveJ 到初始关节角完成"])
    append_latest("实机状态", ["实机预检状态", "控制器状态快照"])
    append_latest("阻断原因", ["实机预检失败", "可能原因"])

    if "工具坐标系配置失败" in str(log_text or ""):
        summary.append("提示: 工具坐标系配置被控制器拒绝，请检查机械臂使能、报警/急停/暂停状态。")
    if "控制器有主/子故障码" in str(log_text or ""):
        summary.append("提示: 控制器存在故障码，请先在示教器确认并清除报警。")

    for line in lines:
        has_error = any(pattern in line for pattern in ("ERROR", "失败", "错误"))
        is_zero_code = "错误码: 0" in line
        if has_error and not is_zero_code:
            summary.append(f"异常: {line}")

    compact = []
    seen = set()
    for line in summary:
        if line not in seen:
            compact.append(line)
            seen.add(line)
    return "\n".join(compact[:14])
