"""The synchronized real-arm run: MoveJ to the start pose, then theory and simulation released together."""

import subprocess
import threading
import time
import uuid

from fr5lab.robot import config as robot_config

from . import runs
from .config import (
    KINEMATICS_PYTHON,
    REAL_ROBOT_DISABLED_MESSAGE,
    REAL_ROBOT_ENABLED,
    REPO_ROOT,
    ROOT,
    WORK_ROOT,
)
from .runs import link_simulation, terminate_process
from .simulation import job_status, start_job, stop_job, validate_chrono_payload
from .kinematics import (
    build_kinematics_command,
    parse_joint_list,
    start_kinematics_job,
    stop_kinematics_job,
    summarize_kinematics_log,
)


def append_sync_log(job, message):
    log_path = job.get("log_path")
    if not log_path:
        return
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {message}\n")


def sync_log_tail():
    if not runs.CURRENT_SYNC_JOB:
        return ""
    log_path = runs.CURRENT_SYNC_JOB.get("log_path")
    if not log_path or not log_path.exists():
        return ""
    return log_path.read_text(encoding="utf-8", errors="replace")[-8000:]


def wait_for_chrono_ready(job, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = job_status()
        if status.get("latestFrame"):
            return True
        if not status.get("running"):
            return False
        time.sleep(0.05)
    return False


def build_move_to_start_command(payload):
    move_payload = payload.get("moveToStart") or {}
    initial_values = parse_joint_list(move_payload, "initial")
    if not move_payload.get("confirmRealRobot"):
        raise ValueError("Synchronized real-robot execution requires confirmRealRobot=true.")
    speed = float(move_payload.get("moveToStartSpeed", move_payload.get("globalSpeed", 20.0)))
    if speed < 0 or speed > 100:
        raise ValueError("moveToStartSpeed must be in [0, 100].")

    script = ROOT.parent / "robot" / "move_to_joint_angle.py"
    if not script.exists():
        raise FileNotFoundError(f"Move-to-start script not found: {script}")

    command = [
        KINEMATICS_PYTHON,
        str(script),
        "--target",
        ",".join(f"{value:.9g}" for value in initial_values),
        "--robot-ip",
        robot_config.robot_ip(),
        "--speed",
        f"{speed:.9g}",
        "--skip-tool-config",
    ]
    return command


def run_move_to_start(payload, job):
    command = build_move_to_start_command(payload)
    append_sync_log(job, "开始 MoveJ 到共用初始关节角。")
    with job["move_log_path"].open("w", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            command,
            cwd=str(REPO_ROOT),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        job["move_process"] = process
        process.wait()
    if process.returncode != 0:
        if job["move_log_path"].exists():
            move_log = job["move_log_path"].read_text(encoding="utf-8", errors="replace")[-4000:]
            append_sync_log(job, f"MoveJ 日志:\n{move_log}")
        raise RuntimeError(f"MoveJ 到初始角失败，返回码: {process.returncode}")
    append_sync_log(job, "MoveJ 到初始关节角完成。")


def start_kinematics_job_with_gate(payload, gate_path, wait_timeout):
    gated_payload = dict(payload)
    gated_payload["skipStartMove"] = True
    gated_payload["waitForStartFile"] = str(gate_path)
    gated_payload["waitTimeout"] = wait_timeout
    return start_kinematics_job(gated_payload)


def sync_worker(job, payload):
    try:
        job["phase"] = "move_to_start"
        append_sync_log(job, "同步任务启动。")
        run_move_to_start(payload, job)

        job["phase"] = "start_kinematics_waiting"
        append_sync_log(job, "启动实机轨迹任务，任务会等待仿真 ready 文件。")
        kinematics_job = start_kinematics_job_with_gate(
            payload["kinematics"],
            job["gate_path"],
            float(payload.get("readyTimeout", 30.0)),
        )
        job["kinematics_job_id"] = kinematics_job["id"]

        job["phase"] = "start_chrono"
        append_sync_log(job, "启动虚拟仿真。")
        chrono_job = start_job(payload["simulation"])
        job["chrono_job_id"] = chrono_job["id"]
        link_simulation(kinematics_job, chrono_job["id"])

        job["phase"] = "wait_chrono_ready"
        append_sync_log(job, "等待虚拟仿真首帧 ready。")
        ready = wait_for_chrono_ready(chrono_job, float(payload.get("readyTimeout", 30.0)))
        if not ready:
            job["phase"] = "failed"
            job["error"] = "虚拟仿真未能在超时时间内生成首帧，已停止实机等待任务。"
            append_sync_log(job, job["error"])
            stop_kinematics_job()
            return

        job["gate_path"].write_text("start\n", encoding="utf-8")
        job["phase"] = "released"
        append_sync_log(job, "虚拟仿真首帧已生成，已释放实机轨迹启动信号。")
    except Exception as exc:
        job["phase"] = "failed"
        job["error"] = str(exc)
        append_sync_log(job, f"同步任务失败: {exc}")
        stop_kinematics_job()
        stop_job()
    finally:
        job["running"] = False


def start_synchronized_job(payload):
    if not REAL_ROBOT_ENABLED:
        raise ValueError(REAL_ROBOT_DISABLED_MESSAGE)
    if runs.CURRENT_SYNC_JOB and runs.CURRENT_SYNC_JOB.get("running"):
        raise RuntimeError("A synchronized job is already running.")
    if runs.CURRENT_JOB and runs.CURRENT_JOB["process"].poll() is None:
        raise RuntimeError("A virtual simulation is already running.")
    if runs.CURRENT_KINEMATICS_JOB and runs.CURRENT_KINEMATICS_JOB["process"].poll() is None:
        raise RuntimeError("A kinematics job is already running.")

    simulation_payload = payload.get("simulation")
    kinematics_payload = payload.get("kinematics")
    if not isinstance(simulation_payload, dict) or not isinstance(kinematics_payload, dict):
        raise ValueError("synchronized payload must contain simulation and kinematics objects.")
    if kinematics_payload.get("mode") != "full":
        raise ValueError("Synchronized execution requires kinematics.mode=full.")
    if not kinematics_payload.get("confirmRealRobot"):
        raise ValueError("Synchronized execution requires real robot confirmation.")
    validate_chrono_payload(simulation_payload)
    build_kinematics_command({**kinematics_payload, "skipStartMove": True}, uuid.uuid4().hex)
    build_move_to_start_command(payload)

    job_id = uuid.uuid4().hex
    job_root = WORK_ROOT / "sync_job_logs"
    job_root.mkdir(parents=True, exist_ok=True)
    gate_path = job_root / f"{job_id}.start"
    if gate_path.exists():
        gate_path.unlink()

    job = {
        "id": job_id,
        "running": True,
        "phase": "queued",
        "started_at": time.time(),
        "gate_path": gate_path,
        "log_path": job_root / f"{job_id}.log",
        "move_log_path": job_root / f"{job_id}_move_to_start.log",
        "thread": None,
        "error": None,
        "chrono_job_id": None,
        "kinematics_job_id": None,
    }
    runs.CURRENT_SYNC_JOB = job
    thread = threading.Thread(target=sync_worker, args=(job, payload), daemon=True)
    job["thread"] = thread
    thread.start()
    return job


def stop_synchronized_job():
    if not runs.CURRENT_SYNC_JOB:
        return

    job = runs.CURRENT_SYNC_JOB
    job["running"] = False
    job["phase"] = "stopped"
    append_sync_log(job, "用户请求停止同步任务。")
    terminate_process(job.get("move_process"))
    stop_kinematics_job()
    stop_job()


def sync_status_payload():
    if not runs.CURRENT_SYNC_JOB:
        return None
    job = runs.CURRENT_SYNC_JOB
    log_text = sync_log_tail()
    return {
        "running": bool(job.get("running")),
        "jobId": job["id"],
        "returnCode": None if job.get("running") else (1 if job.get("error") else 0),
        "startedAt": job["started_at"],
        "experimentPrefix": None,
        "outputDir": None,
        "log": log_text,
        "logSummary": summarize_kinematics_log(log_text, None if job.get("running") else (1 if job.get("error") else 0)),
        "speedSummary": {},
        "artifacts": [],
        "syncPhase": job.get("phase"),
        "syncError": job.get("error"),
    }
