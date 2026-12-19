"""The virtual simulation job: payload checks, src/sim/simulate.py, status and live speeds."""

import json
import math
import os
import signal
import subprocess
import sys
import time
import uuid

from . import runs
from .config import JOB_ROOT, MAX_ABS_JOINT_SPEED, NUM_JOINTS, SIM_ENGINE, SIM_ROOT
from .runs import discover_kinematics_output_dir


def validate_chrono_payload(payload):
    initial_angles = parse_six_numbers(payload, "initialAngles")
    speeds = parse_six_numbers(payload, "speeds")
    starts = parse_six_numbers(payload, "starts")
    ends = parse_six_numbers(payload, "ends")
    if any(value < 0 for value in starts):
        raise ValueError("starts must be non-negative.")
    if any(value < 0 for value in ends):
        raise ValueError("ends must be non-negative.")
    if any(end + 1e-12 < start for start, end in zip(starts, ends)):
        raise ValueError("each end time must be greater than or equal to its start time.")
    if any(abs(value) > MAX_ABS_JOINT_SPEED for value in speeds):
        raise ValueError(f"joint speeds must be within +/-{MAX_ABS_JOINT_SPEED:g} rad/s for stable web simulation.")

    for name in ("stepDt", "frameInterval", "renderFps", "speedRamp", "jointLimitDeg",
                 "collisionCheckInterval", "collisionClearance"):
        if name in payload and not math.isfinite(float(payload[name])):
            raise ValueError(f"{name} 必须是有限数值")
    duration = duration_from_motion_ends(ends)
    step_dt = float(payload.get("stepDt", 0.002))
    frame_interval = float(payload.get("frameInterval", 1.0 / 20.0))
    render_fps = float(payload.get("renderFps", 20.0))
    speed_ramp = float(payload.get("speedRamp", 0.15))
    joint_limit_deg = float(payload.get("jointLimitDeg", 180.0))
    collision_check_interval = float(payload.get("collisionCheckInterval", 0.10))
    collision_clearance = float(payload.get("collisionClearance", 0.0015))
    if duration <= 0 or duration > 3600:
        raise ValueError("duration must be in (0, 3600].")
    if any(value > duration for value in ends):
        raise ValueError("end times must not exceed duration.")
    if step_dt <= 0 or step_dt > 0.005:
        raise ValueError("stepDt must be in (0, 0.005] for stable joint constraints.")
    if frame_interval <= 0 or frame_interval > 2.0:
        raise ValueError("frameInterval must be in (0, 2].")
    if render_fps <= 0 or render_fps > 60:
        raise ValueError("renderFps must be in (0, 60].")
    if speed_ramp < 0 or speed_ramp > 2.0:
        raise ValueError("speedRamp must be in [0, 2].")
    if joint_limit_deg <= 0 or joint_limit_deg > 360:
        raise ValueError("jointLimitDeg must be in (0, 360].")
    if any(abs(value) > joint_limit_deg for value in initial_angles):
        raise ValueError("initialAngles must be within +/- jointLimitDeg.")
    if collision_check_interval <= 0 or collision_check_interval > 0.5:
        raise ValueError("collisionCheckInterval must be in (0, 0.5].")
    if collision_clearance < 0 or collision_clearance > 0.05:
        raise ValueError("collisionClearance must be in [0, 0.05].")

    return {
        "initial_angles": initial_angles,
        "speeds": speeds,
        "starts": starts,
        "ends": ends,
        "duration": duration,
        "step_dt": step_dt,
        "frame_interval": frame_interval,
        "render_fps": render_fps,
        "speed_ramp": speed_ramp,
        "joint_limit_deg": joint_limit_deg,
        "collision_check_interval": collision_check_interval,
        "collision_clearance": collision_clearance,
    }


def parse_six_numbers(payload, key):
    values = payload.get(key)
    if not isinstance(values, list) or len(values) != 6:
        raise ValueError(f"{key} must contain exactly 6 numbers.")
    parsed = [float(value) for value in values]
    if not all(abs(value) < 1000 for value in parsed):
        raise ValueError(f"{key} contains an unreasonable value.")
    return parsed


def build_chrono_command(frame_dir, validated):
    """Command line of src/sim/simulate.py for one virtual simulation."""
    def values(items):
        return ",".join(f"{value:.9g}" for value in items)

    return [
        sys.executable, str(SIM_ROOT / "simulate.py"), "--engine", SIM_ENGINE,
        "--initial-angles-deg=" + values(validated["initial_angles"]),
        "--joint-speeds=" + values(validated["speeds"]),
        "--start-times=" + values(validated["starts"]),
        "--end-times=" + values(validated["ends"]),
        "--duration", f"{validated['duration']:.9g}",
        "--step-dt", f"{validated['step_dt']:.9g}",
        "--frame-interval", f"{validated['frame_interval']:.9g}",
        "--render-fps", f"{validated['render_fps']:.9g}",
        "--speed-ramp", f"{validated['speed_ramp']:.9g}",
        "--joint-limit-deg", f"{validated['joint_limit_deg']:.9g}",
        "--collision-check-interval", f"{validated['collision_check_interval']:.9g}",
        "--collision-clearance", f"{validated['collision_clearance']:.9g}",
        "--frame-dir", str(frame_dir),
    ]


def stop_job():
    if not runs.CURRENT_JOB:
        return

    process = runs.CURRENT_JOB.get("process")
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

    log_file = runs.CURRENT_JOB.get("log_file")
    if log_file:
        log_file.close()
    runs.CURRENT_JOB = None


def start_job(payload):

    validated = validate_chrono_payload(payload)

    stop_job()
    JOB_ROOT.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex
    frame_dir = JOB_ROOT / job_id
    frame_dir.mkdir(parents=True, exist_ok=True)

    log_path = frame_dir / "chrono.log"
    log_file = log_path.open("w", encoding="utf-8")
    command = build_chrono_command(frame_dir, validated)

    process = subprocess.Popen(
        command,
        cwd=str(SIM_ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    runs.CURRENT_JOB = {
        "id": job_id,
        "process": process,
        "frame_dir": frame_dir,
        "log_path": log_path,
        "started_at": time.time(),
        "command": command,
        "log_file": log_file,
    }
    return runs.CURRENT_JOB


def job_status():
    if runs.CURRENT_SYNC_JOB and runs.CURRENT_SYNC_JOB.get("running"):
        phase = runs.CURRENT_SYNC_JOB.get("phase")
        if phase in {"queued", "move_to_start", "start_kinematics_waiting", "start_chrono"}:
            return {
                "running": True,
                "jobId": runs.CURRENT_SYNC_JOB["id"],
                "returnCode": None,
                "startedAt": runs.CURRENT_SYNC_JOB["started_at"],
                "latestFrame": False,
                "latestFrameUrl": None,
                "syncPhase": phase,
                "state": {"sync_phase": phase},
            }

    if not runs.CURRENT_JOB:
        return {"running": False, "jobId": None}

    process = runs.CURRENT_JOB["process"]
    frame_dir = runs.CURRENT_JOB["frame_dir"]
    state_path = frame_dir / "state.json"
    state = {}
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}

    latest_path = frame_dir / "latest.jpg"
    return_code = process.poll()
    if return_code not in (None, 0):
        state.setdefault("error", f"仿真进程异常退出（退出码 {return_code}），请查看运行日志")

    return {
        "running": return_code is None,
        "jobId": runs.CURRENT_JOB["id"],
        "returnCode": return_code,
        "startedAt": runs.CURRENT_JOB["started_at"],
        "latestFrame": latest_path.exists(),
        "latestFrameUrl": f"/api/frame/{runs.CURRENT_JOB['id']}?t={time.time():.6f}"
        if latest_path.exists()
        else None,
        "speedSummary": live_speed_summary(state.get("time_s")),
        "state": state,
    }


def current_virtual_time_s():
    if not runs.CURRENT_JOB:
        return None
    state_path = runs.CURRENT_JOB["frame_dir"] / "state.json"
    if not state_path.is_file():
        return None
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
        value = state.get("time_s")
        return float(value) if value is not None else None
    except Exception:
        return None


def speed_values_from_csv(path, at_time_s=None):
    import csv

    if not path or not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        if not rows:
            return None
        if at_time_s is None:
            row = rows[-1]
        else:
            target_time = float(at_time_s)
            row = min(rows, key=lambda item: abs(float(item.get("time_s", 0.0)) - target_time))
        return [float(row[f"J{index}_speed_mm_s"]) for index in range(1, NUM_JOINTS + 1)]
    except Exception:
        return None


def actual_live_speed_values(output_dir):
    if not output_dir:
        return None
    path = output_dir / "actual_live_speed.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        values = payload.get("actualMmS")
        if not isinstance(values, list) or len(values) != NUM_JOINTS:
            return None
        return [float(value) for value in values]
    except Exception:
        return None


def kinematics_speed_summary(output_dir, at_time_s=None):
    if not output_dir:
        return {}
    actual_values = actual_live_speed_values(output_dir)
    if actual_values is None:
        actual_values = speed_values_from_csv(output_dir / "actual_joint_centers_and_velocities.csv", at_time_s)
    return {
        "theoreticalMmS": speed_values_from_csv(output_dir / "theoretical_joint_centers.csv", at_time_s),
        "actualMmS": actual_values,
        "matchedTimeS": at_time_s,
    }


def live_speed_summary(at_time_s=None):
    if not runs.CURRENT_KINEMATICS_JOB:
        return {}
    try:
        output_dir = discover_kinematics_output_dir(runs.CURRENT_KINEMATICS_JOB)
    except Exception:
        output_dir = None
    return kinematics_speed_summary(output_dir, at_time_s)


def duration_from_motion_ends(ends):
    finite_ends = [float(value) for value in ends if math.isfinite(float(value))]
    return (max(finite_ends) if finite_ends else 0.0) + 1.0
