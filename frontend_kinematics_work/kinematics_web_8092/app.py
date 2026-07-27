import base64
import bisect
import hashlib
import json
import math
import os
import select
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse


ROOT = Path(__file__).resolve().parent
INDEX_PATH = ROOT / "templates" / "index.html"
STATIC_ROOT = ROOT / "static"
ASSETS_ROOT = ROOT / "assets"
JOB_ROOT = ROOT / "web_runs"
KINEMATICS_PROJECT_ROOT = Path(
    os.environ.get("FR5_KINEMATICS_PROJECT_ROOT", ROOT.parents[1])
).resolve()
KINEMATICS_OUTPUT_ROOT = ROOT / "kinematics_results"
KINEMATICS_SCRIPT = KINEMATICS_PROJECT_ROOT / "run_kinematics_experiment.py"
FR5_WEB_INPUT_KINEMATICS_SCRIPT = (
    KINEMATICS_PROJECT_ROOT / "run_fr5_web_input_kinematics_experiment_sync_ready.py"
)
KINEMATICS_PYTHON = os.environ.get("FR5_KINEMATICS_PYTHON", "/home/fengyeshan/swzoo/bin/python")
CHRONO_PROJECT_ROOT = Path(
    os.environ.get("FR5_CHRONO_PROJECT_ROOT", "/home/fengyeshan/fr5_project")
).resolve()
NOVNC_ROOT = Path("/usr/share/novnc")
DOCKER_IMAGE = os.environ.get("FR5_CHRONO_DOCKER_IMAGE", "chrono_gpu_ready:latest")
CHRONO_DISPLAY = os.environ.get("FR5_CHRONO_DISPLAY", ":104")
VNC_HOST = os.environ.get("FR5_VNC_HOST", "127.0.0.1")
VNC_PORT = int(os.environ.get("FR5_VNC_PORT", "5901"))
WEB_HOST = os.environ.get("FR5_WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.environ.get("FR5_WEB_PORT", "8092"))
MAX_ABS_JOINT_SPEED = float(os.environ.get("FR5_MAX_ABS_JOINT_SPEED", "1.0"))
FALLBACK_EXECUTABLE = (
    CHRONO_PROJECT_ROOT
    / "build"
    / "base_and_arm_7bodies_revolute_sensor_right"
    / "base_and_arm_7bodies_revolute_sensor_right"
)
EXECUTABLE = (
    CHRONO_PROJECT_ROOT
    / "build_web"
    / "base_and_arm_7bodies_revolute_sensor_right"
    / "base_and_arm_7bodies_revolute_sensor_right"
)

CURRENT_JOB = None
CURRENT_KINEMATICS_JOB = None
CURRENT_SYNC_JOB = None
NUM_JOINTS = 6
JOINT_NAMES = [f"J{index}" for index in range(1, NUM_JOINTS + 1)]
DEFAULT_SMOOTH_WINDOW = 15
SIMULATION_COMPARISON_VERSION = "2026-06-04_chrono_cad_face_model_v5"
STUDENT_OBSERVATION_VERSION = f"{SIMULATION_COMPARISON_VERSION}_student_observation_v1"
TEACHING_ANALYSIS_VERSION = f"{SIMULATION_COMPARISON_VERSION}_teaching_analysis_v1"
THEORY_CHALLENGE_MIN_SPEED_MM_S = 20.0
THEORY_CHALLENGE_MIN_PEAK_RATIO = 0.20
THEORY_CHALLENGE_EDGE_MARGIN_S = 0.5
THEORY_CHALLENGE_TARGET_JOINT = 4
SIMULATION_COORDINATE_NOTE = (
    "Chrono point/vector fields are converted with the inverse of the documented DH-to-Chrono frame transform."
)
SIMULATION_JOINT_ANGLE_SIGNS = {3: -1.0}
CHRONO_DH_ORIGIN_X_MM = 17.017112
CHRONO_DH_ORIGIN_Y_MM = 722.390424
CHRONO_DH_ORIGIN_Z_MM = 39.200295
KINEMATICS_J1_Z_MM = 152.0

if str(KINEMATICS_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(KINEMATICS_PROJECT_ROOT))

try:
    from calculate_fr5_joint_centers_chrono_cad import calculate_joint_axes as calculate_chrono_cad_joint_axes
except Exception:
    calculate_chrono_cad_joint_axes = None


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

    duration = float(payload.get("duration", 60.0))
    step_dt = float(payload.get("stepDt", 0.002))
    frame_interval = float(payload.get("frameInterval", 1.0 / 20.0))
    render_fps = float(payload.get("renderFps", 20.0))
    speed_ramp = float(payload.get("speedRamp", 0.20))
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

    exe = active_executable()
    if not exe.exists():
        raise FileNotFoundError("Chrono executable not found. Build it first under build_web or build.")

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
        "exe": exe,
    }


def generate_velocity_plot(frame_dir):
    csv_path = frame_dir / "joint_velocity.csv"
    plot_path = frame_dir / "joint_velocity.png"
    if not csv_path.exists() or plot_path.exists():
        return plot_path.exists()

    try:
        import csv

        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        times = []
        speeds = [[] for _ in range(6)]
        with csv_path.open("r", encoding="utf-8", newline="") as csv_file:
            reader = csv.DictReader(csv_file)
            for row in reader:
                times.append(float(row["time_s"]))
                for index in range(6):
                    mm_s_key = f"J{index + 1}_mm_s"
                    m_s_key = f"J{index + 1}_m_s"
                    legacy_key = f"J{index + 1}"
                    if mm_s_key in row:
                        value = float(row[mm_s_key])
                    elif m_s_key in row:
                        value = float(row[m_s_key]) * 1000.0
                    else:
                        value = float(row.get(legacy_key, 0.0)) * 1000.0
                    speeds[index].append(value)

        if not times:
            return False

        fig, ax = plt.subplots(figsize=(10.5, 5.6), dpi=140)
        colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]
        for index, values in enumerate(speeds):
            ax.plot(times, values, label=f"J{index + 1}", linewidth=1.8, color=colors[index])
        ax.axhline(0.0, color="#444", linewidth=0.8, alpha=0.45)
        ax.set_title("FR5 joint-endpoint linear speed history", fontsize=13)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Joint-endpoint speed (mm/s)")
        ax.grid(True, alpha=0.25)
        ax.legend(ncol=6, loc="upper center", bbox_to_anchor=(0.5, 1.12), frameon=False)
        fig.tight_layout()

        tmp_path = frame_dir / "joint_velocity.tmp.png"
        fig.savefig(tmp_path)
        plt.close(fig)
        tmp_path.replace(plot_path)
        return True
    except Exception as exc:
        print(f"velocity plot generation failed: {exc}")
        return False


def json_response(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def file_response(handler, path, content_type, cache_control="no-store"):
    try:
        file_path = Path(path)
        stat = file_path.stat()
        etag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"'
        if handler.headers.get("If-None-Match") == etag:
            handler.send_response(HTTPStatus.NOT_MODIFIED)
            handler.send_header("ETag", etag)
            handler.send_header("Cache-Control", cache_control)
            handler.end_headers()
            return
        data = file_path.read_bytes()
    except FileNotFoundError:
        handler.send_error(HTTPStatus.NOT_FOUND)
        return

    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", cache_control)
    handler.send_header("ETag", etag)
    handler.end_headers()
    handler.wfile.write(data)


def mjpeg_stream(handler, job_id):
    if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
        handler.send_error(HTTPStatus.NOT_FOUND)
        return

    frame_path = CURRENT_JOB["frame_dir"] / "latest.jpg"
    boundary = "fr5frame"
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={boundary}")
    handler.send_header("Cache-Control", "no-cache, no-store, max-age=0")
    handler.send_header("Pragma", "no-cache")
    handler.end_headers()

    last_etag = None
    process = CURRENT_JOB["process"]
    try:
        while True:
            try:
                stat = frame_path.stat()
            except FileNotFoundError:
                if process.poll() is not None:
                    break
                time.sleep(0.03)
                continue

            etag = (stat.st_mtime_ns, stat.st_size)
            if etag != last_etag:
                data = frame_path.read_bytes()
                handler.wfile.write(
                    f"--{boundary}\r\n"
                    "Content-Type: image/jpeg\r\n"
                    f"Content-Length: {len(data)}\r\n\r\n".encode("ascii")
                )
                handler.wfile.write(data)
                handler.wfile.write(b"\r\n")
                handler.wfile.flush()
                last_etag = etag

            if process.poll() is not None:
                time.sleep(0.25)
                try:
                    stat = frame_path.stat()
                except FileNotFoundError:
                    break
                if (stat.st_mtime_ns, stat.st_size) == last_etag:
                    break
            time.sleep(0.03)
    except (BrokenPipeError, ConnectionResetError, OSError):
        return


def content_type_for(path):
    suffix = Path(path).suffix.lower()
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".svg": "image/svg+xml",
        ".ico": "image/x-icon",
        ".wasm": "application/wasm",
    }.get(suffix, "application/octet-stream")


def novnc_response(handler, request_path):
    if not NOVNC_ROOT.exists():
        handler.send_error(HTTPStatus.NOT_FOUND, "noVNC is not installed")
        return

    rel_path = request_path[len("/novnc") :].lstrip("/")
    if not rel_path:
        rel_path = "vnc_lite.html"

    target = (NOVNC_ROOT / rel_path).resolve()
    root = NOVNC_ROOT.resolve()
    if not str(target).startswith(str(root) + os.sep) and target != root:
        handler.send_error(HTTPStatus.FORBIDDEN)
        return
    if target.is_dir():
        target = target / "vnc_lite.html"

    file_response(handler, target, content_type_for(target), "no-cache, max-age=0")


def recvall(conn, size):
    chunks = []
    remaining = size
    while remaining:
        chunk = conn.recv(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def read_ws_frame(conn):
    header = recvall(conn, 2)
    if not header:
        return None, None

    first, second = header
    opcode = first & 0x0F
    masked = bool(second & 0x80)
    length = second & 0x7F
    if length == 126:
        ext = recvall(conn, 2)
        if not ext:
            return None, None
        length = int.from_bytes(ext, "big")
    elif length == 127:
        ext = recvall(conn, 8)
        if not ext:
            return None, None
        length = int.from_bytes(ext, "big")

    mask = recvall(conn, 4) if masked else b""
    if masked and not mask:
        return None, None

    payload = recvall(conn, length) if length else b""
    if payload is None:
        return None, None
    if masked:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return opcode, payload


def write_ws_frame(conn, payload, opcode=2):
    first = 0x80 | opcode
    length = len(payload)
    if length < 126:
        header = bytes([first, length])
    elif length <= 0xFFFF:
        header = bytes([first, 126]) + length.to_bytes(2, "big")
    else:
        header = bytes([first, 127]) + length.to_bytes(8, "big")
    conn.sendall(header + payload)


def websocket_vnc_proxy(handler):
    key = handler.headers.get("Sec-WebSocket-Key")
    if not key:
        handler.send_error(HTTPStatus.BAD_REQUEST, "Missing Sec-WebSocket-Key")
        return

    accept = base64.b64encode(
        hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
    ).decode("ascii")

    try:
        vnc = socket.create_connection((VNC_HOST, VNC_PORT), timeout=5)
    except OSError as exc:
        handler.send_error(HTTPStatus.BAD_GATEWAY, f"Cannot connect to VNC: {exc}")
        return

    handler.send_response(HTTPStatus.SWITCHING_PROTOCOLS)
    handler.send_header("Upgrade", "websocket")
    handler.send_header("Connection", "Upgrade")
    handler.send_header("Sec-WebSocket-Accept", accept)
    requested_protocols = handler.headers.get("Sec-WebSocket-Protocol", "")
    if "binary" in [item.strip() for item in requested_protocols.split(",")]:
        handler.send_header("Sec-WebSocket-Protocol", "binary")
    handler.end_headers()

    client = handler.connection
    client.setblocking(False)
    vnc.setblocking(False)

    try:
        while True:
            readable, _, _ = select.select([client, vnc], [], [], 30)
            if not readable:
                continue

            if client in readable:
                client.setblocking(True)
                opcode, payload = read_ws_frame(client)
                client.setblocking(False)
                if opcode in (None, 8):
                    break
                if opcode == 9:
                    write_ws_frame(client, payload, opcode=10)
                elif opcode in (1, 2, 0):
                    if payload:
                        vnc.sendall(payload)

            if vnc in readable:
                data = vnc.recv(65536)
                if not data:
                    break
                write_ws_frame(client, data, opcode=2)
    except OSError:
        pass
    finally:
        vnc.close()


def read_json_body(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    return json.loads(raw.decode("utf-8"))


def parse_six_numbers(payload, key):
    values = payload.get(key)
    if not isinstance(values, list) or len(values) != 6:
        raise ValueError(f"{key} must contain exactly 6 numbers.")
    parsed = [float(value) for value in values]
    if not all(abs(value) < 1000 for value in parsed):
        raise ValueError(f"{key} contains an unreasonable value.")
    return parsed


def active_executable():
    if EXECUTABLE.exists():
        return EXECUTABLE
    return FALLBACK_EXECUTABLE


def container_path(path):
    return str(Path(path))


def build_chrono_command(
    exe,
    frame_dir,
    initial_angles,
    speeds,
    starts,
    ends,
    duration,
    step_dt,
    frame_interval,
    render_fps,
    speed_ramp,
    joint_limit_deg,
    collision_check_interval,
    collision_clearance,
):
    chrono_args = [
        container_path(exe),
        "--web-control",
        "--initial-angles-deg",
        ",".join(f"{value:.9g}" for value in initial_angles),
        "--joint-speeds",
        ",".join(f"{value:.9g}" for value in speeds),
        "--start-times",
        ",".join(f"{value:.9g}" for value in starts),
        "--end-times",
        ",".join(f"{value:.9g}" for value in ends),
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
        f"{collision_check_interval:.9g}",
        "--collision-clearance",
        f"{collision_clearance:.9g}",
        "--frame-dir",
        container_path(frame_dir),
    ]

    return [
        "docker",
        "run",
        "--rm",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{ROOT}:{ROOT}",
        "-v",
        f"{CHRONO_PROJECT_ROOT}:{CHRONO_PROJECT_ROOT}:ro",
        "-v",
        "/tmp/.X11-unix:/tmp/.X11-unix",
        "-w",
        str(CHRONO_PROJECT_ROOT),
        "-e",
        f"DISPLAY={CHRONO_DISPLAY}",
        "-e",
        f"LD_LIBRARY_PATH={CHRONO_PROJECT_ROOT / 'install' / 'occt_jammy' / 'lib'}:{CHRONO_PROJECT_ROOT / 'install' / 'chrono_jammy' / 'lib'}",
        "-e",
        "LIBGL_ALWAYS_SOFTWARE=1",
        "-e",
        "MESA_LOADER_DRIVER_OVERRIDE=llvmpipe",
        DOCKER_IMAGE,
        *chrono_args,
    ]


def stop_job():
    global CURRENT_JOB
    if not CURRENT_JOB:
        return

    process = CURRENT_JOB.get("process")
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

    log_file = CURRENT_JOB.get("log_file")
    if log_file:
        log_file.close()
    CURRENT_JOB = None


def cleanup_orphan_chrono_processes():
    """Remove stale Chrono runs left behind after server restarts."""
    targets = []
    marker = "base_and_arm_7bodies_revolute_sensor_right"
    root_text = str(ROOT)
    self_pid = os.getpid()

    for proc_dir in Path("/proc").iterdir():
        if not proc_dir.name.isdigit():
            continue
        pid = int(proc_dir.name)
        if pid == self_pid:
            continue
        try:
            raw = (proc_dir / "cmdline").read_bytes()
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
        cmdline = raw.replace(b"\0", b" ").decode("utf-8", errors="replace")
        if marker in cmdline and root_text in cmdline:
            targets.append(pid)

    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in targets:
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
            except PermissionError:
                continue
        if sig == signal.SIGTERM and targets:
            time.sleep(1.0)


def start_job(payload):
    global CURRENT_JOB

    validated = validate_chrono_payload(payload)

    stop_job()
    cleanup_orphan_chrono_processes()
    JOB_ROOT.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex
    frame_dir = JOB_ROOT / job_id
    frame_dir.mkdir(parents=True, exist_ok=True)

    log_path = frame_dir / "chrono.log"
    log_file = log_path.open("w", encoding="utf-8")
    command = build_chrono_command(
        validated["exe"],
        frame_dir,
        validated["initial_angles"],
        validated["speeds"],
        validated["starts"],
        validated["ends"],
        validated["duration"],
        validated["step_dt"],
        validated["frame_interval"],
        validated["render_fps"],
        validated["speed_ramp"],
        validated["joint_limit_deg"],
        validated["collision_check_interval"],
        validated["collision_clearance"],
    )

    process = subprocess.Popen(
        command,
        cwd=str(ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    CURRENT_JOB = {
        "id": job_id,
        "process": process,
        "frame_dir": frame_dir,
        "log_path": log_path,
        "started_at": time.time(),
        "command": command,
        "log_file": log_file,
    }
    return CURRENT_JOB


def job_status():
    if not CURRENT_JOB:
        return {"running": False, "jobId": None}

    process = CURRENT_JOB["process"]
    frame_dir = CURRENT_JOB["frame_dir"]
    state_path = frame_dir / "state.json"
    state = {}
    if state_path.exists():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}

    latest_path = frame_dir / "latest.jpg"
    velocity_csv_path = frame_dir / "joint_velocity.csv"
    kinematics_csv_path = frame_dir / "kinematics.csv"
    velocity_plot_path = frame_dir / "joint_velocity.png"
    return_code = process.poll()
    if return_code is not None and velocity_csv_path.exists() and not velocity_plot_path.exists():
        generate_velocity_plot(frame_dir)

    return {
        "running": return_code is None,
        "jobId": CURRENT_JOB["id"],
        "returnCode": return_code,
        "startedAt": CURRENT_JOB["started_at"],
        "latestFrame": latest_path.exists(),
        "latestFrameUrl": f"/api/frame/{CURRENT_JOB['id']}?t={time.time():.6f}"
        if latest_path.exists()
        else None,
        "velocityPlot": velocity_plot_path.exists(),
        "velocityPlotUrl": f"/api/velocity_plot/{CURRENT_JOB['id']}?t={time.time():.6f}"
        if velocity_plot_path.exists()
        else None,
        "velocityCsv": velocity_csv_path.exists(),
        "velocityCsvUrl": f"/api/velocity_csv/{CURRENT_JOB['id']}"
        if velocity_csv_path.exists()
        else None,
        "kinematicsCsv": kinematics_csv_path.exists(),
        "kinematicsCsvUrl": f"/api/kinematics_csv/{CURRENT_JOB['id']}"
        if kinematics_csv_path.exists()
        else None,
        "speedSummary": live_speed_summary(state.get("time_s")),
        "state": state,
    }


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


def kinematics_file_url(job_id, rel_path):
    return f"/api/kinematics/artifact/{job_id}/{quote(rel_path.as_posix())}"


def run_time_from_output_dir(output_dir):
    parts = output_dir.name.rsplit("_", 2)
    if len(parts) < 3:
        return output_dir.name
    date_part, time_part = parts[-2], parts[-1]
    if len(date_part) == 8 and len(time_part) == 6 and date_part.isdigit() and time_part.isdigit():
        return f"{date_part[:4]}-{date_part[4:6]}-{date_part[6:8]} {time_part[:2]}:{time_part[2:4]}:{time_part[4:6]}"
    return output_dir.name


def smooth_series(values, window_size):
    if window_size <= 1 or len(values) <= 2:
        return values[:]

    window_size = min(window_size, len(values))
    if window_size % 2 == 0:
        window_size -= 1
    if window_size < 3:
        return values[:]

    half_window = window_size // 2
    smoothed = []
    for index in range(len(values)):
        left = max(0, index - half_window)
        right = min(len(values), index + half_window + 1)
        smoothed.append(sum(values[left:right]) / (right - left))
    return smoothed


def read_wide_kinematics_csv(path, normalize_time=False):
    import csv

    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{path} has no rows.")

    data = {key: [] for key in rows[0].keys()}
    for row in rows:
        for key, value in row.items():
            data[key].append(float(value))

    if normalize_time and data.get("time_s"):
        start_time = data["time_s"][0]
        data["time_s"] = [value - start_time for value in data["time_s"]]
    return data


def current_virtual_time_s():
    if not CURRENT_JOB:
        return None
    state_path = CURRENT_JOB["frame_dir"] / "state.json"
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


def distance_between_points(first, second):
    return vector_norm((
        float(second["x"]) - float(first["x"]),
        float(second["y"]) - float(first["y"]),
        float(second["z"]) - float(first["z"]),
    ))


def dot_product(first, second):
    return sum(float(first[index]) * float(second[index]) for index in range(3))


def cross_product(first, second):
    return (
        float(first[1]) * float(second[2]) - float(first[2]) * float(second[1]),
        float(first[2]) * float(second[0]) - float(first[0]) * float(second[2]),
        float(first[0]) * float(second[1]) - float(first[1]) * float(second[0]),
    )


def public_theory_challenge(challenge):
    if not challenge:
        return None
    return {
        "id": challenge["id"],
        "joint": challenge["joint"],
        "jointIndex": challenge["jointIndex"],
        "timeS": challenge["timeS"],
        "jointAnglesDeg": challenge.get("jointAnglesDeg"),
        "jointAngularVelocitiesDegS": challenge.get("jointAngularVelocitiesDegS"),
        "jointAngularVelocitiesRadS": challenge.get("jointAngularVelocitiesRadS"),
        "jointCentersMm": challenge.get("jointCentersMm"),
        "jointAxes": challenge.get("jointAxes"),
        "positionVectorsToTargetMm": challenge.get("positionVectorsToTargetMm"),
        "simplifiedContributions": challenge.get("simplifiedContributions"),
        "armLengthReferenceMm": challenge.get("armLengthReferenceMm"),
        "tolerancePolicy": "允许误差为 max(2 mm/s, 标准理论值的 5%)。",
        "selectionNote": "题目固定为 J4 关节中心，并自动避开接近零速度点和实验起止边界附近时间点。",
    }


def generate_theory_challenge(job):
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return None

    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    if not theoretical_csv.is_file():
        return None

    source_mtime_ns = theoretical_csv.stat().st_mtime_ns
    existing = job.get("theory_challenge")
    if existing and existing.get("sourceMtimeNs") == source_mtime_ns:
        return existing

    data = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
    times = data.get("time_s") or []
    if not times:
        return None

    duration = max(times) if times else 0.0
    margin = min(THEORY_CHALLENGE_EDGE_MARGIN_S, max(0.0, duration * 0.10))
    if duration > margin * 2:
        valid_time_indices = [
            index for index, value in enumerate(times)
            if margin <= value <= duration - margin
        ]
    else:
        valid_time_indices = list(range(len(times)))

    target_joint_index = THEORY_CHALLENGE_TARGET_JOINT
    target_joint_name = f"J{target_joint_index}"
    target_fieldname = f"{target_joint_name}_speed_mm_s"
    target_values = data.get(target_fieldname)
    if not target_values:
        return None

    target_peak = max((abs(value) for value in target_values), default=0.0)
    threshold = max(THEORY_CHALLENGE_MIN_SPEED_MM_S, target_peak * THEORY_CHALLENGE_MIN_PEAK_RATIO)
    candidates = []
    for row_index in valid_time_indices:
        speed = abs(target_values[row_index])
        if speed >= threshold:
            candidates.append((speed, row_index))

    if not candidates:
        return None

    speed, row_index = max(candidates, key=lambda item: item[0])
    if speed <= 1e-9:
        return None

    active_joint_indices = tuple(range(1, target_joint_index))
    joint_centers = {}
    all_joint_centers = {}
    joint_axes = {}
    position_vectors = {}
    simplified_contributions = []
    joint_angles = {}
    joint_velocities_deg_s = {}
    joint_velocities_rad_s = {}

    target_center = (
        data[f"{target_joint_name}_x_mm"][row_index],
        data[f"{target_joint_name}_y_mm"][row_index],
        data[f"{target_joint_name}_z_mm"][row_index],
    )

    for joint_index in range(1, NUM_JOINTS + 1):
        joint_name = f"J{joint_index}"
        all_joint_centers[joint_name] = {
            "x": data[f"{joint_name}_x_mm"][row_index],
            "y": data[f"{joint_name}_y_mm"][row_index],
            "z": data[f"{joint_name}_z_mm"][row_index],
        }

    for joint_index in range(1, target_joint_index + 1):
        joint_name = f"J{joint_index}"
        joint_centers[joint_name] = all_joint_centers[joint_name]
        joint_angles[joint_name] = data[f"q{joint_index}_deg"][row_index]

    axes_source_angles = [data[f"q{index}_deg"][row_index] for index in range(1, NUM_JOINTS + 1)]
    try:
        axes = calculate_fallback_joint_axes(axes_source_angles)
    except Exception:
        axes = {}

    for joint_index in active_joint_indices:
        joint_name = f"J{joint_index}"
        center = joint_centers[joint_name]
        r_vector = (
            target_center[0] - center["x"],
            target_center[1] - center["y"],
            target_center[2] - center["z"],
        )
        position_vectors[f"{joint_name}->J4"] = {
            "x": r_vector[0],
            "y": r_vector[1],
            "z": r_vector[2],
            "norm": vector_norm(r_vector),
        }
        axis = axes.get(joint_name)
        if axis:
            joint_axes[joint_name] = {
                "x": axis[0],
                "y": axis[1],
                "z": axis[2],
            }
        velocity_deg_s = data[f"q{joint_index}_deg_s"][row_index]
        joint_velocities_deg_s[joint_name] = velocity_deg_s
        velocity_rad_s = velocity_deg_s * 3.141592653589793 / 180.0
        joint_velocities_rad_s[joint_name] = velocity_rad_s
        if axis:
            r_norm = vector_norm(r_vector)
            cross_axis_r = cross_product(axis, r_vector)
            cross_norm = vector_norm(cross_axis_r)
            sin_theta = cross_norm / r_norm if r_norm > 1e-12 else 0.0
            direction_unit = (
                cross_axis_r[0] / cross_norm,
                cross_axis_r[1] / cross_norm,
                cross_axis_r[2] / cross_norm,
            ) if cross_norm > 1e-12 else (0.0, 0.0, 0.0)
            simplified_contributions.append(
                {
                    "joint": joint_name,
                    "omegaRadS": velocity_rad_s,
                    "rNormMm": r_norm,
                    "sinTheta": sin_theta,
                    "directionUnit": {
                        "x": direction_unit[0],
                        "y": direction_unit[1],
                        "z": direction_unit[2],
                    },
                    "thetaDeg": math.degrees(math.asin(max(-1.0, min(1.0, sin_theta)))),
                }
            )

    challenge = {
        "id": f"{source_mtime_ns}-J{target_joint_index}-{row_index}",
        "joint": target_joint_name,
        "jointIndex": target_joint_index,
        "timeS": times[row_index],
        "rowIndex": row_index,
        "expectedSpeedMmS": speed,
        "thresholdMmS": threshold,
        "peakSpeedMmS": target_peak,
        "selection": "fixed_j4_nonzero",
        "jointAnglesDeg": joint_angles,
        "jointAngularVelocitiesDegS": joint_velocities_deg_s,
        "jointAngularVelocitiesRadS": joint_velocities_rad_s,
        "jointCentersMm": joint_centers,
        "jointAxes": joint_axes,
        "positionVectorsToTargetMm": position_vectors,
        "simplifiedContributions": simplified_contributions,
        "armLengthReferenceMm": {
            "cadFaceJ1ToJ2": distance_between_points(all_joint_centers["J1"], all_joint_centers["J2"]),
            "cadFaceJ2ToJ3": distance_between_points(all_joint_centers["J2"], all_joint_centers["J3"]),
            "cadFaceJ3ToJ4": distance_between_points(all_joint_centers["J3"], all_joint_centers["J4"]),
            "cadFaceJ4ToJ5": distance_between_points(all_joint_centers["J4"], all_joint_centers["J5"]),
            "cadFaceJ5ToJ6": distance_between_points(all_joint_centers["J5"], all_joint_centers["J6"]),
            "drawingJ1Height": 152.0,
            "drawingJ1ToJ2Offset": 138.0,
            "drawingJ2ToJ3": 425.0,
            "drawingJ3ToJ4": 395.0,
            "drawingJ4ToJ5": 102.0,
            "drawingJ5ToJ6": 102.0,
        },
        "sourceMtimeNs": source_mtime_ns,
    }
    job["theory_challenge"] = challenge
    return challenge


def live_speed_summary(at_time_s=None):
    if not CURRENT_KINEMATICS_JOB:
        return {}
    try:
        output_dir = discover_kinematics_output_dir(CURRENT_KINEMATICS_JOB)
    except Exception:
        output_dir = None
    return kinematics_speed_summary(output_dir, at_time_s)


def ensure_joint_angle_velocity_fields(data):
    for joint_index in range(1, NUM_JOINTS + 1):
        velocity_field = f"q{joint_index}_deg_s"
        angle_field = f"q{joint_index}_deg"
        if velocity_field in data:
            continue

        velocities = [0.0]
        for row_index in range(1, len(data["time_s"])):
            dt = data["time_s"][row_index] - data["time_s"][row_index - 1]
            if dt <= 0:
                velocities.append(0.0)
            else:
                velocities.append((data[angle_field][row_index] - data[angle_field][row_index - 1]) / dt)
        data[velocity_field] = velocities


def matrix_multiply(left, right):
    return tuple(
        tuple(sum(left[row][k] * right[k][col] for k in range(3)) for col in range(3))
        for row in range(3)
    )


def matrix_vector_multiply(matrix, vector):
    return tuple(sum(matrix[row][col] * vector[col] for col in range(3)) for row in range(3))


def rotation_x(angle_deg):
    from math import cos, radians, sin

    angle = radians(angle_deg)
    c = cos(angle)
    s = sin(angle)
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def rotation_y(angle_deg):
    from math import cos, radians, sin

    angle = radians(angle_deg)
    c = cos(angle)
    s = sin(angle)
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def rotation_z(angle_deg):
    from math import cos, radians, sin

    angle = radians(angle_deg)
    c = cos(angle)
    s = sin(angle)
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def vector_norm(vector):
    return (vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2) ** 0.5


def calculate_fallback_joint_axes(joint_angles):
    if calculate_chrono_cad_joint_axes is not None:
        return calculate_chrono_cad_joint_axes(joint_angles)
    raise RuntimeError("calculate_fr5_joint_centers_chrono_cad.py is required for absolute omega fallback.")


def ensure_absolute_omega_fields(data):
    required_field = "J1_absolute_omega_norm_rad_s"
    if required_field in data:
        return

    fields = {}
    for joint_name in JOINT_NAMES:
        for component in ("x", "y", "z", "norm"):
            fields[f"{joint_name}_absolute_omega_{component}_rad_s"] = []

    row_count = len(data.get("time_s", []))
    for row_index in range(row_count):
        joint_angles = [data[f"q{index}_deg"][row_index] for index in range(1, NUM_JOINTS + 1)]
        joint_velocities_rad_s = [
            data[f"q{index}_deg_s"][row_index] * 3.141592653589793 / 180.0
            for index in range(1, NUM_JOINTS + 1)
        ]
        axes = calculate_fallback_joint_axes(joint_angles)
        omega = [0.0, 0.0, 0.0]
        for joint_name, joint_velocity_rad_s in zip(JOINT_NAMES, joint_velocities_rad_s):
            axis = axes[joint_name]
            omega[0] += axis[0] * joint_velocity_rad_s
            omega[1] += axis[1] * joint_velocity_rad_s
            omega[2] += axis[2] * joint_velocity_rad_s
            fields[f"{joint_name}_absolute_omega_x_rad_s"].append(omega[0])
            fields[f"{joint_name}_absolute_omega_y_rad_s"].append(omega[1])
            fields[f"{joint_name}_absolute_omega_z_rad_s"].append(omega[2])
            fields[f"{joint_name}_absolute_omega_norm_rad_s"].append(vector_norm(omega))

    data.update(fields)


def chrono_point_to_kinematics_components(x_value, y_value, z_value):
    x_chrono = float(x_value)
    y_chrono = float(y_value)
    z_chrono = float(z_value)
    return (
        CHRONO_DH_ORIGIN_Z_MM - z_chrono,
        CHRONO_DH_ORIGIN_X_MM - x_chrono,
        y_chrono - CHRONO_DH_ORIGIN_Y_MM + KINEMATICS_J1_Z_MM,
    )


def chrono_vector_to_kinematics_components(x_value, y_value, z_value):
    x_chrono = float(x_value)
    y_chrono = float(y_value)
    z_chrono = float(z_value)
    return (-z_chrono, -x_chrono, y_chrono)


def read_simulation_kinematics_csv(path):
    import csv

    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise ValueError(f"{path} has no rows.")

    grouped = {joint_name: [] for joint_name in JOINT_NAMES}
    for row in rows:
        joint_name = row.get("joint")
        if joint_name in grouped:
            grouped[joint_name].append(row)

    data = {"time_s": []}
    for joint_name in JOINT_NAMES:
        if not grouped[joint_name]:
            raise ValueError(f"{path} is missing {joint_name} samples.")

    data["time_s"] = [float(row["time_s"]) for row in grouped["J1"]]
    for joint_index, joint_name in enumerate(JOINT_NAMES, start=1):
        joint_rows = grouped[joint_name]
        joint_sign = SIMULATION_JOINT_ANGLE_SIGNS.get(joint_index, 1.0)
        data[f"q{joint_index}_deg"] = [joint_sign * float(row["q_deg"]) for row in joint_rows]
        data[f"q{joint_index}_deg_s"] = [joint_sign * float(row["qd_deg_s"]) for row in joint_rows]
        data[f"{joint_name}_speed_mm_s"] = [float(row["joint_velocity_norm_mm_s"]) for row in joint_rows]

        for source_prefix, x_key, y_key, z_key in (
            ("joint_point", "joint_point_x_mm", "joint_point_y_mm", "joint_point_z_mm"),
            ("joint_velocity", "joint_velocity_x_mm_s", "joint_velocity_y_mm_s", "joint_velocity_z_mm_s"),
        ):
            x_values = []
            y_values = []
            z_values = []
            for row in joint_rows:
                if source_prefix == "joint_point":
                    x_value, y_value, z_value = chrono_point_to_kinematics_components(
                        row[x_key],
                        row[y_key],
                        row[z_key],
                    )
                else:
                    x_value, y_value, z_value = chrono_vector_to_kinematics_components(
                        row[x_key],
                        row[y_key],
                        row[z_key],
                    )
                x_values.append(x_value)
                y_values.append(y_value)
                z_values.append(z_value)
            if source_prefix == "joint_point":
                data[f"{joint_name}_x_mm"] = x_values
                data[f"{joint_name}_y_mm"] = y_values
                data[f"{joint_name}_z_mm"] = z_values
            else:
                data[f"{joint_name}_vx_mm_s"] = x_values
                data[f"{joint_name}_vy_mm_s"] = y_values
                data[f"{joint_name}_vz_mm_s"] = z_values

        if all(
            row.get(source) not in (None, "")
            for row in joint_rows
            for source in ("absolute_omega_x_rad_s", "absolute_omega_y_rad_s", "absolute_omega_z_rad_s")
        ):
            x_values = []
            y_values = []
            z_values = []
            for row in joint_rows:
                x_value, y_value, z_value = chrono_vector_to_kinematics_components(
                    row["absolute_omega_x_rad_s"],
                    row["absolute_omega_y_rad_s"],
                    row["absolute_omega_z_rad_s"],
                )
                x_values.append(x_value)
                y_values.append(y_value)
                z_values.append(z_value)
            data[f"{joint_name}_absolute_omega_x_rad_s"] = x_values
            data[f"{joint_name}_absolute_omega_y_rad_s"] = y_values
            data[f"{joint_name}_absolute_omega_z_rad_s"] = z_values
            data[f"{joint_name}_absolute_omega_norm_rad_s"] = [
                float(row["absolute_omega_norm_rad_s"]) for row in joint_rows
            ]
    return data


def sorted_time_series(times, values):
    pairs = sorted(
        (float(time_value), float(series_value))
        for time_value, series_value in zip(times, values)
    )
    cleaned = []
    for time_value, series_value in pairs:
        if cleaned and abs(cleaned[-1][0] - time_value) < 1e-12:
            cleaned[-1] = (time_value, series_value)
        else:
            cleaned.append((time_value, series_value))
    return cleaned


def interpolate_time_series(series, target_time):
    if not series:
        return None
    if len(series) == 1:
        return series[0][1]

    times = [item[0] for item in series]
    target = float(target_time)
    if target <= times[0]:
        return series[0][1]
    if target >= times[-1]:
        return series[-1][1]

    right = bisect.bisect_left(times, target)
    if right < len(series) and abs(times[right] - target) < 1e-12:
        return series[right][1]
    left = max(0, right - 1)
    left_time, left_value = series[left]
    right_time, right_value = series[right]
    dt = right_time - left_time
    if dt <= 1e-12:
        return right_value
    ratio = (target - left_time) / dt
    return left_value + (right_value - left_value) * ratio


def speed_error_rows(reference, candidate, smooth_window=None):
    reference_times = reference.get("time_s") or []
    candidate_times = candidate.get("time_s") or []
    if not reference_times or not candidate_times:
        return []

    common_start = max(min(reference_times), min(candidate_times))
    common_end = min(max(reference_times), max(candidate_times))
    if common_end + 1e-12 < common_start:
        return []

    sample_indices = [
        index
        for index, time_value in enumerate(reference_times)
        if common_start - 1e-12 <= time_value <= common_end + 1e-12
    ]
    if not sample_indices:
        return []

    rows = []
    for joint_name in JOINT_NAMES:
        fieldname = f"{joint_name}_speed_mm_s"
        reference_values = reference.get(fieldname)
        candidate_values = candidate.get(fieldname)
        if not reference_values or not candidate_values:
            continue

        compare_values = list(candidate_values)
        if smooth_window and smooth_window > 1:
            compare_values = smooth_series(compare_values, smooth_window)

        candidate_series = sorted_time_series(candidate_times, compare_values)
        errors = []
        samples = []
        for index in sample_indices:
            reference_value = float(reference_values[index])
            candidate_value = interpolate_time_series(candidate_series, reference_times[index])
            if candidate_value is None:
                continue
            error = candidate_value - reference_value
            errors.append(error)
            samples.append((reference_times[index], reference_value, candidate_value, error))

        if not errors:
            continue

        rms_error = math.sqrt(sum(error * error for error in errors) / len(errors))
        mean_abs_error = sum(abs(error) for error in errors) / len(errors)
        max_time, max_reference, max_candidate, max_error = max(
            samples,
            key=lambda item: abs(item[3]),
        )
        reference_peak = max((abs(reference_values[index]) for index in sample_indices), default=0.0)
        candidate_peak = max((abs(item[2]) for item in samples), default=0.0)
        rows.append(
            {
                "joint": joint_name,
                "sampleCount": len(errors),
                "rmsErrorMmS": rms_error,
                "meanAbsErrorMmS": mean_abs_error,
                "maxAbsErrorMmS": abs(max_error),
                "maxErrorSignedMmS": max_error,
                "maxAbsErrorTimeS": max_time,
                "referenceAtMaxMmS": max_reference,
                "candidateAtMaxMmS": max_candidate,
                "referencePeakMmS": reference_peak,
                "candidatePeakMmS": candidate_peak,
                "rmsPercentOfReferencePeak": (
                    (rms_error / reference_peak) * 100.0 if reference_peak > 1e-9 else None
                ),
            }
        )
    return rows


def generate_teaching_analysis_metrics(job):
    if not job.get("theory_unlocked"):
        return None

    output_dir = discover_kinematics_output_dir(job)
    if not output_dir or not CURRENT_JOB:
        return None
    if CURRENT_JOB["process"].poll() is None:
        return None

    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    simulation_csv = CURRENT_JOB["frame_dir"] / "kinematics.csv"
    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    if not theoretical_csv.is_file() or not simulation_csv.is_file():
        return None

    smooth_window = int(job.get("smooth_window", DEFAULT_SMOOTH_WINDOW))
    inputs = [theoretical_csv, simulation_csv]
    has_actual = actual_csv.is_file()
    if has_actual:
        inputs.append(actual_csv)
    cache_key = (
        tuple(path.stat().st_mtime_ns for path in inputs),
        smooth_window,
        bool(has_actual),
        TEACHING_ANALYSIS_VERSION,
    )
    cached = job.get("teaching_analysis_cache")
    if cached and cached.get("key") == cache_key:
        return cached.get("payload")

    try:
        theoretical = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
        simulation = read_simulation_kinematics_csv(simulation_csv)
        ensure_joint_angle_velocity_fields(theoretical)
        ensure_joint_angle_velocity_fields(simulation)

        comparisons = []
        simulation_rows = speed_error_rows(theoretical, simulation)
        if simulation_rows:
            comparisons.append(
                {
                    "id": "simulation",
                    "label": "理论 vs 虚拟仿真",
                    "candidateLabel": "虚拟仿真",
                    "referenceLabel": "理论",
                    "smoothWindow": None,
                    "rows": simulation_rows,
                }
            )

        if has_actual:
            actual = read_wide_kinematics_csv(actual_csv, normalize_time=True)
            ensure_joint_angle_velocity_fields(actual)
            actual_rows = speed_error_rows(theoretical, actual, smooth_window=smooth_window)
            if actual_rows:
                comparisons.append(
                    {
                        "id": "actual",
                        "label": "理论 vs 实际",
                        "candidateLabel": "实际",
                        "referenceLabel": "理论",
                        "smoothWindow": smooth_window,
                        "rows": actual_rows,
                    }
                )

        worst = None
        for comparison in comparisons:
            for row in comparison["rows"]:
                item = {
                    "comparisonId": comparison["id"],
                    "comparisonLabel": comparison["label"],
                    "joint": row["joint"],
                    "maxAbsErrorMmS": row["maxAbsErrorMmS"],
                    "maxAbsErrorTimeS": row["maxAbsErrorTimeS"],
                }
                if worst is None or item["maxAbsErrorMmS"] > worst["maxAbsErrorMmS"]:
                    worst = item

        payload = {
            "version": TEACHING_ANALYSIS_VERSION,
            "hasActual": has_actual,
            "comparisons": comparisons,
            "summary": {
                "worstByMaxError": worst,
                "comparisonCount": len(comparisons),
            },
            "notes": [
                "误差指标以理论关节中心速度大小为参考。",
                "虚拟仿真曲线按理论时间点做线性插值后计算误差。",
                f"实际曲线如存在，则使用 {smooth_window} 点移动平均后计算误差。",
            ],
        }
        metrics_path = output_dir / "teaching_analysis_metrics.json"
        metrics_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        job["teaching_analysis_cache"] = {"key": cache_key, "payload": payload}
        return payload
    except Exception as exc:
        job["teaching_analysis_error"] = str(exc)
        print(f"teaching analysis generation failed: {exc}")
        return None


def fit_rigid_registration(source_points, target_points):
    import math

    import numpy as np

    source = np.asarray(source_points, dtype=float)
    target = np.asarray(target_points, dtype=float)
    if source.shape != target.shape or source.ndim != 2 or source.shape[1] != 3:
        raise ValueError("registration point arrays must both be Nx3.")
    if source.shape[0] < 3:
        raise ValueError("registration requires at least three joint points.")

    source_centroid = source.mean(axis=0)
    target_centroid = target.mean(axis=0)
    source_centered = source - source_centroid
    target_centered = target - target_centroid
    covariance = source_centered.T @ target_centered
    u_matrix, _singular_values, vt_matrix = np.linalg.svd(covariance)
    rotation = vt_matrix.T @ u_matrix.T
    if np.linalg.det(rotation) < 0:
        vt_matrix[-1, :] *= -1
        rotation = vt_matrix.T @ u_matrix.T

    translation = target_centroid - rotation @ source_centroid
    aligned = (rotation @ source.T).T + translation
    residuals = aligned - target
    residual_norms = np.linalg.norm(residuals, axis=1)
    trace_value = float(np.trace(rotation))
    angle_rad = math.acos(max(-1.0, min(1.0, (trace_value - 1.0) * 0.5)))

    return {
        "applied": True,
        "rotation": rotation.tolist(),
        "translation_mm": translation.tolist(),
        "rms_residual_mm": float(np.sqrt(np.mean(residual_norms**2))),
        "max_residual_mm": float(np.max(residual_norms)),
        "rotation_angle_deg": math.degrees(angle_rad),
        "joint_residuals_mm": {
            joint_name: float(residual_norms[index])
            for index, joint_name in enumerate(JOINT_NAMES)
        },
    }


def simulation_registration_diagnostics(simulation, theoretical):
    try:
        source_points = []
        target_points = []
        for joint_name in JOINT_NAMES:
            source_points.append(
                [
                    simulation[f"{joint_name}_x_mm"][0],
                    simulation[f"{joint_name}_y_mm"][0],
                    simulation[f"{joint_name}_z_mm"][0],
                ]
            )
            target_points.append(
                [
                    theoretical[f"{joint_name}_x_mm"][0],
                    theoretical[f"{joint_name}_y_mm"][0],
                    theoretical[f"{joint_name}_z_mm"][0],
                ]
            )

        return fit_rigid_registration(source_points, target_points)
    except Exception as exc:
        return {
            "applied": False,
            "error": str(exc),
        }


def plot_three_way_joint_grid(
    output_path,
    theoretical,
    actual,
    simulation,
    field_template,
    title,
    ylabel_suffix,
    smooth_window,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, axis in enumerate(axes_list, start=1):
        fieldname = field_template.format(joint_index=joint_index)
        axis.plot(
            theoretical["time_s"],
            theoretical[fieldname],
            color="#1f77b4",
            linewidth=1.5,
            label="theory",
        )
        axis.plot(
            simulation["time_s"],
            simulation[fieldname],
            color="#2ca02c",
            linewidth=1.35,
            label="virtual simulation",
        )
        if actual:
            axis.plot(
                actual["time_s"],
                actual[fieldname],
                color="#F2A6A6",
                linewidth=0.8,
                alpha=0.45,
                label="actual raw",
            )
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                color="#d62728",
                linewidth=1.4,
                label="actual smooth",
            )
        axis.set_ylabel(f"J{joint_index} {ylabel_suffix}")
        axis.grid(True, alpha=0.35)
        if joint_index == 1:
            axis.legend(ncol=4 if actual else 2, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_center_speed_grid(output_path, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        fieldname = f"{joint_name}_speed_mm_s"
        axis = axes_list[joint_index]
        axis.plot(theoretical["time_s"], theoretical[fieldname], color="#1f77b4", linewidth=1.5, label="theory")
        axis.plot(simulation["time_s"], simulation[fieldname], color="#2ca02c", linewidth=1.35, label="virtual simulation")
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], color="#F2A6A6", linewidth=0.8, alpha=0.45, label="actual raw")
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), color="#d62728", linewidth=1.4, label="actual smooth")
        axis.set_ylabel(f"{joint_name} mm/s")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=4 if actual else 2, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = "Theory vs Virtual Simulation vs Actual Joint Center Speeds" if actual else "Theory vs Virtual Simulation Joint Center Speeds"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_absolute_omega_grid(output_path, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        fieldname = f"{joint_name}_absolute_omega_norm_rad_s"
        axis = axes_list[joint_index]
        axis.plot(theoretical["time_s"], theoretical[fieldname], color="#1f77b4", linewidth=1.5, label="theory")
        axis.plot(simulation["time_s"], simulation[fieldname], color="#2ca02c", linewidth=1.35, label="virtual simulation")
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], color="#F2A6A6", linewidth=0.8, alpha=0.45, label="actual raw")
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), color="#d62728", linewidth=1.4, label="actual smooth")
        axis.set_ylabel(f"Link {joint_name} rad/s")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=4 if actual else 2, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = "Theory vs Virtual Simulation vs Actual Link Absolute Angular Speeds" if actual else "Theory vs Virtual Simulation Link Absolute Angular Speeds"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_center_component_comparison(output_dir, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = [
        ("vx", "#1f77b4", "#aec7e8"),
        ("vy", "#ff7f0e", "#ffbb78"),
        ("vz", "#2ca02c", "#98df8a"),
    ]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, (component, theoretical_color, actual_color) in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm_s"
            axis.plot(
                theoretical["time_s"],
                theoretical[fieldname],
                color=theoretical_color,
                linewidth=1.45,
                label=f"theory {component}",
            )
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                color="#2ca02c",
                linewidth=1.25,
                linestyle="--",
                label=f"virtual simulation {component}",
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    color=actual_color,
                    linewidth=0.8,
                    alpha=0.45,
                    label=f"actual raw {component}",
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    color="#d62728",
                    linewidth=1.35,
                    label=f"actual smooth {component}",
                )
            axis.set_ylabel(f"{component} mm/s")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Theory vs Virtual Simulation vs Actual Velocity Components"
            if actual
            else f"{joint_name} Theory vs Virtual Simulation Velocity Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_velocity_components_compare.png", dpi=150)
        plt.close(fig)


def plot_observation_joint_grid(output_path, actual, simulation, field_template, title, ylabel_suffix, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, axis in enumerate(axes_list, start=1):
        fieldname = field_template.format(joint_index=joint_index)
        axis.plot(
            simulation["time_s"],
            simulation[fieldname],
            color="#2ca02c",
            linewidth=1.45,
            label="virtual simulation",
        )
        if actual:
            axis.plot(
                actual["time_s"],
                actual[fieldname],
                color="#F2A6A6",
                linewidth=0.8,
                alpha=0.45,
                label="actual raw",
            )
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                color="#d62728",
                linewidth=1.4,
                label="actual smooth",
            )
        axis.set_ylabel(f"J{joint_index} {ylabel_suffix}")
        axis.grid(True, alpha=0.35)
        if joint_index == 1:
            axis.legend(ncol=3 if actual else 1, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_center_speed_grid(output_path, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        fieldname = f"{joint_name}_speed_mm_s"
        axis = axes_list[joint_index]
        axis.plot(simulation["time_s"], simulation[fieldname], color="#2ca02c", linewidth=1.45, label="virtual simulation")
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], color="#F2A6A6", linewidth=0.8, alpha=0.45, label="actual raw")
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), color="#d62728", linewidth=1.4, label="actual smooth")
        axis.set_ylabel(f"{joint_name} mm/s")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=3 if actual else 1, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = "Observation: Virtual Simulation vs Actual Joint Center Speeds" if actual else "Observation: Virtual Simulation Joint Center Speeds"
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_center_component_comparison(output_dir, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = [
        ("vx", "#2ca02c", "#98df8a"),
        ("vy", "#2ca02c", "#98df8a"),
        ("vz", "#2ca02c", "#98df8a"),
    ]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, (component, simulation_color, actual_color) in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm_s"
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                color=simulation_color,
                linewidth=1.3,
                linestyle="--",
                label=f"virtual simulation {component}",
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    color=actual_color,
                    linewidth=0.8,
                    alpha=0.45,
                    label=f"actual raw {component}",
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    color="#d62728",
                    linewidth=1.35,
                    label=f"actual smooth {component}",
                )
            axis.set_ylabel(f"{component} mm/s")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Observation: Virtual Simulation vs Actual Velocity Components"
            if actual
            else f"{joint_name} Observation: Virtual Simulation Velocity Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_velocity_components_observation.png", dpi=150)
        plt.close(fig)


def write_student_observation_metadata(output_dir, actual_csv, simulation_csv, smooth_window):
    has_actual = bool(actual_csv and actual_csv.is_file())
    lines = [
        "学生理论计算验证前观察图",
        "",
        f"版本: {STUDENT_OBSERVATION_VERSION}",
        f"虚拟仿真 CSV: {simulation_csv}",
        f"实际 CSV: {actual_csv}" if has_actual else "实际 CSV: 未生成，当前只显示虚拟仿真观察图。",
        "说明：本目录图像不包含理论曲线，用于学生完成理论计算前观察实验现象。",
        "说明：理论曲线和理论/仿真/实际完整对比图需要通过理论计算验证后在页面解锁。",
        f"说明：{SIMULATION_COORDINATE_NOTE}",
    ]
    if has_actual:
        lines.append(f"说明：图中实际曲线包含原始线和移动平均平滑线，平滑窗口为 {smooth_window}。")
    (output_dir / "metadata.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def generate_student_observation_artifacts(job):
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir or not CURRENT_JOB:
        return None

    if CURRENT_JOB["process"].poll() is None:
        return None

    simulation_csv = CURRENT_JOB["frame_dir"] / "kinematics.csv"
    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    has_actual = actual_csv.is_file()
    if not simulation_csv.is_file():
        return None

    observation_dir = output_dir / "student_observation"
    metadata_path = observation_dir / "metadata.txt"
    inputs = [simulation_csv]
    if has_actual:
        inputs.append(actual_csv)
    outputs = [
        observation_dir / "joint_angle_observation.png",
        observation_dir / "joint_angle_velocity_observation.png",
        observation_dir / "joint_center_speed_observation.png",
        metadata_path,
    ]
    outputs.extend(
        observation_dir
        / "joint_center_velocity_components_observation"
        / f"{joint_name}_velocity_components_observation.png"
        for joint_name in JOINT_NAMES
    )
    if all(path.is_file() for path in outputs):
        newest_output = min(path.stat().st_mtime_ns for path in outputs)
        newest_input = max(path.stat().st_mtime_ns for path in inputs)
        metadata_text = metadata_path.read_text(encoding="utf-8", errors="replace") if metadata_path.is_file() else ""
        if newest_output >= newest_input and STUDENT_OBSERVATION_VERSION in metadata_text:
            return observation_dir

    try:
        observation_dir.mkdir(parents=True, exist_ok=True)
        actual = read_wide_kinematics_csv(actual_csv, normalize_time=True) if has_actual else None
        simulation = read_simulation_kinematics_csv(simulation_csv)
        if actual:
            ensure_joint_angle_velocity_fields(actual)
        ensure_joint_angle_velocity_fields(simulation)
        smooth_window = int(job.get("smooth_window", DEFAULT_SMOOTH_WINDOW))

        plot_observation_joint_grid(
            observation_dir / "joint_angle_observation.png",
            actual,
            simulation,
            "q{joint_index}_deg",
            "Observation: Virtual Simulation vs Actual Joint Angles" if actual else "Observation: Virtual Simulation Joint Angles",
            "(deg)",
            smooth_window,
        )
        plot_observation_joint_grid(
            observation_dir / "joint_angle_velocity_observation.png",
            actual,
            simulation,
            "q{joint_index}_deg_s",
            "Observation: Virtual Simulation vs Actual Joint Angular Velocities" if actual else "Observation: Virtual Simulation Joint Angular Velocities",
            "(deg/s)",
            smooth_window,
        )
        plot_observation_center_speed_grid(
            observation_dir / "joint_center_speed_observation.png",
            actual,
            simulation,
            smooth_window,
        )
        plot_observation_center_component_comparison(
            observation_dir / "joint_center_velocity_components_observation",
            actual,
            simulation,
            smooth_window,
        )
        write_student_observation_metadata(observation_dir, actual_csv, simulation_csv, smooth_window)
        return observation_dir
    except Exception as exc:
        job["student_observation_error"] = str(exc)
        print(f"student observation generation failed: {exc}")
        return None


def write_simulation_comparison_metadata(
    output_dir,
    theoretical_csv,
    actual_csv,
    simulation_csv,
    smooth_window,
    simulation_registration=None,
):
    has_actual = bool(actual_csv and actual_csv.is_file())
    lines = [
        "理论-虚拟仿真-实际运动学对比结果" if has_actual else "理论-虚拟仿真运动学对比结果",
        "",
        f"版本: {SIMULATION_COMPARISON_VERSION}",
        f"理论 CSV: {theoretical_csv}",
        f"虚拟仿真 CSV: {simulation_csv}",
        f"实际 CSV: {actual_csv}" if has_actual else "实际 CSV: 未生成，当前为 theory-only 两曲线对比。",
        "说明：实际数据时间轴已平移，使第一帧为 0 秒。" if has_actual else "说明：当前没有实际数据曲线。",
        "说明：虚拟仿真数据来自 web-control 输出的 kinematics.csv。",
        f"说明：{SIMULATION_COORDINATE_NOTE}",
        "说明：Chrono J3 关节角/角速度符号与理论侧相反，后处理已对 J3 取反后再绘图。",
    ]

    if simulation_registration and simulation_registration.get("applied"):
        residuals = simulation_registration.get("joint_residuals_mm") or {}
        residual_text = ", ".join(
            f"{joint_name}={residuals[joint_name]:.3f}"
            for joint_name in JOINT_NAMES
            if joint_name in residuals
        )
        translation = simulation_registration.get("translation_mm") or []
        translation_text = ", ".join(f"{value:.3f}" for value in translation)
        lines.extend(
            [
                "说明：下面的刚体拟合只用于诊断坐标变换后剩余几何差异，不再二次修改仿真曲线。",
                f"诊断刚体拟合旋转角 deg: {simulation_registration.get('rotation_angle_deg', 0.0):.6f}",
                f"诊断刚体拟合平移 mm: [{translation_text}]",
                f"坐标变换后首帧 RMS 残差 mm: {simulation_registration.get('rms_residual_mm', 0.0):.6f}",
                f"坐标变换后首帧最大残差 mm: {simulation_registration.get('max_residual_mm', 0.0):.6f}",
                f"坐标变换后首帧各关节残差 mm: {residual_text}",
            ]
        )
    elif simulation_registration:
        lines.append(f"警告：虚拟仿真坐标注册失败: {simulation_registration.get('error')}")

    lines.extend(
        [
            "说明：理论/实际连杆绝对角速度使用 Chrono cad-face 运动学模型，虚拟仿真连杆绝对角速度直接读取 kinematics.csv 后做坐标变换。"
            if has_actual
            else "说明：理论连杆绝对角速度使用 Chrono cad-face 运动学模型，虚拟仿真连杆绝对角速度直接读取 kinematics.csv 后做坐标变换。",
            f"说明：图中实际曲线包含原始线和移动平均平滑线，平滑窗口为 {smooth_window}。" if has_actual else "说明：连接真实机械臂完成 full 实验后会升级为三方对比。",
        ]
    )
    (output_dir / "metadata.txt").write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )


def generate_simulation_comparison_artifacts(job):
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir or not CURRENT_JOB:
        return None

    if CURRENT_JOB["process"].poll() is None:
        return None

    simulation_csv = CURRENT_JOB["frame_dir"] / "kinematics.csv"
    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    has_actual = actual_csv.is_file()
    if not simulation_csv.is_file() or not theoretical_csv.is_file():
        return None

    comparison_dir = output_dir / "simulation_comparison"
    metadata_path = comparison_dir / "metadata.txt"
    inputs = [simulation_csv, theoretical_csv]
    if has_actual:
        inputs.append(actual_csv)
    outputs = [
        comparison_dir / "joint_angle_compare.png",
        comparison_dir / "joint_angle_velocity_compare.png",
        comparison_dir / "link_absolute_angular_velocity_compare.png",
        comparison_dir / "joint_center_speed_compare.png",
        metadata_path,
    ]
    outputs.extend(
        comparison_dir
        / "joint_center_velocity_components_compare"
        / f"{joint_name}_velocity_components_compare.png"
        for joint_name in JOINT_NAMES
    )
    if all(path.is_file() for path in outputs):
        newest_output = min(path.stat().st_mtime_ns for path in outputs)
        newest_input = max(path.stat().st_mtime_ns for path in inputs)
        metadata_text = metadata_path.read_text(encoding="utf-8", errors="replace") if metadata_path.is_file() else ""
        if newest_output >= newest_input and SIMULATION_COMPARISON_VERSION in metadata_text:
            return comparison_dir

    try:
        comparison_dir.mkdir(parents=True, exist_ok=True)
        theoretical = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
        actual = read_wide_kinematics_csv(actual_csv, normalize_time=True) if has_actual else None
        simulation = read_simulation_kinematics_csv(simulation_csv)
        ensure_joint_angle_velocity_fields(theoretical)
        if actual:
            ensure_joint_angle_velocity_fields(actual)
        ensure_joint_angle_velocity_fields(simulation)
        ensure_absolute_omega_fields(theoretical)
        if actual:
            ensure_absolute_omega_fields(actual)
        ensure_absolute_omega_fields(simulation)
        simulation_registration = simulation_registration_diagnostics(
            simulation,
            theoretical,
        )
        smooth_window = int(job.get("smooth_window", DEFAULT_SMOOTH_WINDOW))

        plot_three_way_joint_grid(
            comparison_dir / "joint_angle_compare.png",
            theoretical,
            actual,
            simulation,
            "q{joint_index}_deg",
            "Theory vs Virtual Simulation vs Actual Joint Angles" if actual else "Theory vs Virtual Simulation Joint Angles",
            "(deg)",
            smooth_window,
        )
        plot_three_way_joint_grid(
            comparison_dir / "joint_angle_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            "q{joint_index}_deg_s",
            "Theory vs Virtual Simulation vs Actual Joint Angular Velocities" if actual else "Theory vs Virtual Simulation Joint Angular Velocities",
            "(deg/s)",
            smooth_window,
        )
        plot_three_way_center_speed_grid(
            comparison_dir / "joint_center_speed_compare.png",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_three_way_absolute_omega_grid(
            comparison_dir / "link_absolute_angular_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_three_way_center_component_comparison(
            comparison_dir / "joint_center_velocity_components_compare",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        write_simulation_comparison_metadata(
            comparison_dir,
            theoretical_csv,
            actual_csv,
            simulation_csv,
            smooth_window,
            simulation_registration,
        )
        return comparison_dir
    except Exception as exc:
        job["simulation_comparison_error"] = str(exc)
        print(f"simulation comparison generation failed: {exc}")
        return None


def discover_kinematics_output_dir(job):
    if job.get("output_dir") and job["output_dir"].exists():
        return job["output_dir"]

    prefix = job["experiment_prefix"]
    if not KINEMATICS_OUTPUT_ROOT.exists():
        return None

    candidates = [
        path
        for path in KINEMATICS_OUTPUT_ROOT.iterdir()
        if path.is_dir() and (path.name == prefix or path.name.startswith(f"{prefix}_"))
    ]
    if not candidates:
        return None

    output_dir = max(candidates, key=lambda path: path.stat().st_mtime_ns)
    job["output_dir"] = output_dir
    return output_dir


def list_kinematics_artifacts(job):
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return []

    theory_unlocked = bool(job.get("theory_unlocked"))
    if not theory_unlocked:
        observation_dir = generate_student_observation_artifacts(job)
        observation_paths = [
            "student_observation/joint_angle_observation.png",
            "student_observation/joint_angle_velocity_observation.png",
            "student_observation/joint_center_speed_observation.png",
            "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png",
        ]
        if not observation_dir:
            return []
        observation_order = {name: index for index, name in enumerate(observation_paths)}
        observation_labels = {
            "student_observation/joint_angle_observation.png": "观察图：虚拟仿真/实际关节角度",
            "student_observation/joint_angle_velocity_observation.png": "观察图：虚拟仿真/实际关节角速度",
            "student_observation/joint_center_speed_observation.png": "观察图：虚拟仿真/实际关节中心总速度",
            "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png": "观察图：J1 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png": "观察图：J2 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png": "观察图：J3 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png": "观察图：J4 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png": "观察图：J5 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png": "观察图：J6 虚拟仿真/实际速度分量",
        }
        run_time = run_time_from_output_dir(output_dir)
        artifacts = []
        for path in sorted(output_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() != ".png":
                continue
            rel_path = path.relative_to(output_dir)
            rel_name = rel_path.as_posix()
            if rel_name not in observation_order:
                continue
            artifacts.append(
                {
                    "name": rel_name,
                    "label": observation_labels.get(rel_name, rel_name),
                    "runTime": run_time,
                    "url": kinematics_file_url(job["id"], rel_path),
                    "type": "png",
                    "order": observation_order[rel_name],
                    "requiresTheoryUnlock": False,
                }
            )
        artifacts.sort(key=lambda item: item["order"])
        return artifacts

    simulation_comparison_dir = generate_simulation_comparison_artifacts(job)
    simulation_comparison_paths = [
        "simulation_comparison/joint_angle_compare.png",
        "simulation_comparison/joint_angle_velocity_compare.png",
        "simulation_comparison/link_absolute_angular_velocity_compare.png",
        "simulation_comparison/joint_center_speed_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png",
    ]
    comparison_paths = [
        "comparison/joint_angle_compare.png",
        "comparison/joint_angle_velocity_compare.png",
        "comparison/joint_center_speed_compare.png",
        "comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png",
        "comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png",
    ]
    theoretical_paths = [
        "theoretical_joint_center_speeds.png",
        "theoretical_joint_center_velocity_components/J1_velocity_components.png",
        "theoretical_joint_center_velocity_components/J2_velocity_components.png",
        "theoretical_joint_center_velocity_components/J3_velocity_components.png",
        "theoretical_joint_center_velocity_components/J4_velocity_components.png",
        "theoretical_joint_center_velocity_components/J5_velocity_components.png",
        "theoretical_joint_center_velocity_components/J6_velocity_components.png",
    ]
    simulation_comparison_available = bool(simulation_comparison_dir) and any(
        (output_dir / rel_path).is_file() for rel_path in simulation_comparison_paths
    )
    comparison_available = any((output_dir / rel_path).is_file() for rel_path in comparison_paths)
    if simulation_comparison_available:
        preferred_paths = simulation_comparison_paths
    elif comparison_available:
        preferred_paths = comparison_paths
    else:
        preferred_paths = theoretical_paths
    preferred_order = {name: index for index, name in enumerate(preferred_paths)}
    has_actual_comparison = (output_dir / "actual_joint_centers_and_velocities.csv").is_file()
    labels = {
        "simulation_comparison/joint_angle_compare.png": "理论/虚拟仿真/实际关节角度对比",
        "simulation_comparison/joint_angle_velocity_compare.png": "理论/虚拟仿真/实际关节角速度对比",
        "simulation_comparison/link_absolute_angular_velocity_compare.png": "理论/虚拟仿真/实际力臂绝对角速度对比",
        "simulation_comparison/joint_center_speed_compare.png": "理论/虚拟仿真/实际关节中心总速度对比",
        "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 理论/虚拟仿真/实际速度分量对比",
        "comparison/joint_angle_compare.png": "关节角度对比",
        "comparison/joint_angle_velocity_compare.png": "关节角速度对比",
        "comparison/joint_center_speed_compare.png": "关节中心总速度对比",
        "comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 速度分量对比",
        "comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 速度分量对比",
        "theoretical_joint_center_speeds.png": "理论关节中心总速度",
        "theoretical_joint_center_velocity_components/J1_velocity_components.png": "J1 理论速度分量",
        "theoretical_joint_center_velocity_components/J2_velocity_components.png": "J2 理论速度分量",
        "theoretical_joint_center_velocity_components/J3_velocity_components.png": "J3 理论速度分量",
        "theoretical_joint_center_velocity_components/J4_velocity_components.png": "J4 理论速度分量",
        "theoretical_joint_center_velocity_components/J5_velocity_components.png": "J5 理论速度分量",
        "theoretical_joint_center_velocity_components/J6_velocity_components.png": "J6 理论速度分量",
    }
    if simulation_comparison_available and not has_actual_comparison:
        labels.update(
            {
                "simulation_comparison/joint_angle_compare.png": "理论/虚拟仿真关节角度对比",
                "simulation_comparison/joint_angle_velocity_compare.png": "理论/虚拟仿真关节角速度对比",
                "simulation_comparison/link_absolute_angular_velocity_compare.png": "理论/虚拟仿真力臂绝对角速度对比",
                "simulation_comparison/joint_center_speed_compare.png": "理论/虚拟仿真关节中心总速度对比",
                "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 理论/虚拟仿真速度分量对比",
            }
        )
    run_time = run_time_from_output_dir(output_dir)

    artifacts = []
    for path in sorted(output_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() != ".png":
            continue
        rel_path = path.relative_to(output_dir)
        rel_name = rel_path.as_posix()
        if rel_name not in preferred_order:
            continue
        artifacts.append(
            {
                "name": rel_name,
                "label": labels.get(rel_name, rel_name),
                "runTime": run_time,
                "url": kinematics_file_url(job["id"], rel_path),
                "type": "png",
                "order": preferred_order[rel_name],
            }
        )
    artifacts.sort(key=lambda item: item["order"])
    return artifacts


def parse_joint_index(value):
    if isinstance(value, str):
        text = value.strip().upper()
        if text.startswith("J"):
            text = text[1:]
        value = text
    try:
        joint_index = int(value)
    except Exception as exc:
        raise ValueError("target joint must be J1-J6.") from exc
    if joint_index < 1 or joint_index > NUM_JOINTS:
        raise ValueError("target joint must be J1-J6.")
    return joint_index


def verify_theory_calculation(payload):
    if not CURRENT_KINEMATICS_JOB:
        raise RuntimeError("请先运行实验并生成理论结果。")

    job = CURRENT_KINEMATICS_JOB
    challenge = generate_theory_challenge(job)
    if not challenge:
        raise RuntimeError("尚未生成可用于验证的非零速度题目，请先运行实验或调整运动参数。")

    challenge_id = payload.get("challengeId")
    if challenge_id and str(challenge_id) != str(challenge["id"]):
        raise ValueError("当前理论计算题目已更新，请刷新状态后再提交。")

    try:
        student_speed_mm_s = float(payload.get("studentSpeedMmS"))
    except Exception as exc:
        raise ValueError("学生计算结果必须是数字。") from exc
    if student_speed_mm_s < 0:
        raise ValueError("速度大小不能为负数。")

    expected_speed_mm_s = challenge["expectedSpeedMmS"]
    abs_error_mm_s = abs(student_speed_mm_s - expected_speed_mm_s)
    tolerance_mm_s = max(2.0, abs(expected_speed_mm_s) * 0.05)
    passed = abs_error_mm_s <= tolerance_mm_s + 1e-12

    result = {
        "ok": True,
        "passed": passed,
        "challenge": public_theory_challenge(challenge),
        "joint": challenge["joint"],
        "requestedTimeS": challenge["timeS"],
        "matchedTimeS": challenge["timeS"],
        "studentSpeedMmS": student_speed_mm_s,
        "tolerancePolicy": "允许误差为 max(2 mm/s, 标准理论值的 5%)。",
    }

    if passed:
        job["theory_unlocked"] = True
        result.update(
            {
                "expectedSpeedMmS": expected_speed_mm_s,
                "absErrorMmS": abs_error_mm_s,
                "toleranceMmS": tolerance_mm_s,
                "message": "计算通过，理论曲线已解锁。",
            }
        )
    else:
        result.update(
            {
                "message": "计算未通过，理论曲线暂不解锁。",
                "hints": [
                    "检查角速度单位是否已从 rad/s 正确用于计算。",
                    "检查位置矢量方向和长度是否与目标关节中心一致。",
                    "检查是否漏掉前一级关节对目标点速度的贡献。",
                    "检查最终速度单位是否为 mm/s。",
                ],
            }
        )

    job["theory_check"] = result
    return result


def stop_kinematics_job():
    global CURRENT_KINEMATICS_JOB
    if not CURRENT_KINEMATICS_JOB:
        return

    process = CURRENT_KINEMATICS_JOB.get("process")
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

    log_file = CURRENT_KINEMATICS_JOB.get("log_file")
    if log_file:
        log_file.close()


def terminate_process(process, timeout=3):
    if not process or process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError:
        process.terminate()
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            process.kill()
        process.wait(timeout=timeout)


def append_sync_log(job, message):
    log_path = job.get("log_path")
    if not log_path:
        return
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {message}\n")


def sync_log_tail():
    if not CURRENT_SYNC_JOB:
        return ""
    log_path = CURRENT_SYNC_JOB.get("log_path")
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

    script = KINEMATICS_PROJECT_ROOT / "move_to_joint_angle.py"
    if not script.exists():
        raise FileNotFoundError(f"Move-to-start script not found: {script}")

    command = [
        KINEMATICS_PYTHON,
        str(script),
        "--target",
        ",".join(f"{value:.9g}" for value in initial_values),
        "--robot-ip",
        os.environ.get("FR5_ROBOT_IP", "192.168.58.2"),
        "--speed",
        f"{speed:.9g}",
    ]
    return command


def run_move_to_start(payload, job):
    command = build_move_to_start_command(payload)
    append_sync_log(job, "开始 MoveJ 到共用初始关节角。")
    with job["move_log_path"].open("w", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            command,
            cwd=str(KINEMATICS_PROJECT_ROOT),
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
    global CURRENT_SYNC_JOB
    if CURRENT_SYNC_JOB and CURRENT_SYNC_JOB.get("running"):
        raise RuntimeError("A synchronized job is already running.")
    if CURRENT_JOB and CURRENT_JOB["process"].poll() is None:
        raise RuntimeError("A virtual simulation is already running.")
    if CURRENT_KINEMATICS_JOB and CURRENT_KINEMATICS_JOB["process"].poll() is None:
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
    job_root = ROOT / "sync_job_logs"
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
    CURRENT_SYNC_JOB = job
    thread = threading.Thread(target=sync_worker, args=(job, payload), daemon=True)
    job["thread"] = thread
    thread.start()
    return job


def stop_synchronized_job():
    if not CURRENT_SYNC_JOB:
        return

    job = CURRENT_SYNC_JOB
    job["running"] = False
    job["phase"] = "stopped"
    append_sync_log(job, "用户请求停止同步任务。")
    terminate_process(job.get("move_process"))
    stop_kinematics_job()
    stop_job()


def sync_status_payload():
    if not CURRENT_SYNC_JOB:
        return None
    job = CURRENT_SYNC_JOB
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


def build_kinematics_command(payload, job_id):
    if not FR5_WEB_INPUT_KINEMATICS_SCRIPT.exists():
        raise FileNotFoundError(f"Kinematics script not found: {FR5_WEB_INPUT_KINEMATICS_SCRIPT}")

    initial_values = parse_joint_list(payload, "initial")
    speeds = parse_joint_list(payload, "speeds")
    starts = parse_joint_list(payload, "starts")
    ends = parse_joint_list(payload, "ends")
    mode = payload.get("mode", "theory-only")
    if mode not in {"theory-only", "full"}:
        raise ValueError("mode must be theory-only or full.")
    if mode == "full" and not payload.get("confirmRealRobot"):
        raise ValueError("Real robot execution requires confirmRealRobot=true.")

    experiment_prefix = safe_experiment_name(payload.get("experimentName"))
    experiment_prefix = safe_experiment_name(f"{experiment_prefix}_{job_id[:8]}")
    duration = float(payload.get("duration", 14.0))
    speed_ramp = float(payload.get("speedRamp", 0.2))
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
        str(FR5_WEB_INPUT_KINEMATICS_SCRIPT),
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
    if payload.get("waitForStartFile"):
        command.extend(["--wait-for-start-file", str(payload["waitForStartFile"])])
        command.extend(["--wait-timeout", f"{float(payload.get('waitTimeout', 30.0)):.9g}"])
    if payload.get("smoothWindow") is not None:
        command.extend(["--smooth-window", str(int(payload["smoothWindow"]))])
    if mode == "full":
        command.append("--yes-run")

    return command, experiment_prefix


def start_kinematics_job(payload):
    global CURRENT_KINEMATICS_JOB
    if CURRENT_KINEMATICS_JOB and CURRENT_KINEMATICS_JOB["process"].poll() is None:
        raise RuntimeError("A kinematics job is already running.")

    KINEMATICS_OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    job_log_root = ROOT / "kinematics_job_logs"
    job_log_root.mkdir(parents=True, exist_ok=True)

    job_id = uuid.uuid4().hex
    command, experiment_prefix = build_kinematics_command(payload, job_id)
    log_path = job_log_root / f"{job_id}.log"
    log_file = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(
        command,
        cwd=str(KINEMATICS_PROJECT_ROOT),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )

    CURRENT_KINEMATICS_JOB = {
        "id": job_id,
        "process": process,
        "started_at": time.time(),
        "command": command,
        "experiment_prefix": experiment_prefix,
        "log_path": log_path,
        "log_file": log_file,
        "output_dir": None,
        "smooth_window": int(payload.get("smoothWindow", DEFAULT_SMOOTH_WINDOW)),
        "theory_unlocked": False,
        "theory_check": None,
        "theory_challenge": None,
        "teaching_analysis_cache": None,
    }
    return CURRENT_KINEMATICS_JOB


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
    append_latest("连接", ["8083 TCP 连接成功", "工具坐标系配置成功", "伺服模式启动成功"])
    append_latest("执行", ["已收到仿真 ready 启动信号", "轨迹点发送完成", "运动学集合实验完成"])
    append_latest("同步", ["同步任务启动", "虚拟仿真首帧已生成", "MoveJ 到初始关节角完成"])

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


def kinematics_status():
    if not CURRENT_KINEMATICS_JOB:
        sync_payload = sync_status_payload()
        if sync_payload:
            return sync_payload
        return {"running": False, "jobId": None}

    job = CURRENT_KINEMATICS_JOB
    process = job["process"]
    return_code = process.poll()
    if return_code is not None and job.get("log_file"):
        job["log_file"].close()
        job["log_file"] = None

    output_dir = discover_kinematics_output_dir(job)
    try:
        theory_challenge = generate_theory_challenge(job)
    except Exception:
        theory_challenge = None
    log_path = job["log_path"]
    log_text = log_path.read_text(encoding="utf-8", errors="replace")[-12000:] if log_path.exists() else ""
    sync_text = sync_log_tail()
    if sync_text:
        log_text = f"{sync_text}\n--- 运动学任务日志 ---\n{log_text}"[-12000:]
    return {
        "running": return_code is None,
        "jobId": job["id"],
        "returnCode": return_code,
        "startedAt": job["started_at"],
        "experimentPrefix": job["experiment_prefix"],
        "outputDir": str(output_dir) if output_dir else None,
        "log": log_text,
        "logSummary": summarize_kinematics_log(log_text, return_code),
        "speedSummary": kinematics_speed_summary(output_dir, current_virtual_time_s()),
        "artifacts": list_kinematics_artifacts(job),
        "theoryUnlocked": bool(job.get("theory_unlocked")),
        "theoryCheck": job.get("theory_check"),
        "theoryChallenge": public_theory_challenge(theory_challenge),
        "analysisMetrics": generate_teaching_analysis_metrics(job),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "FR5Web/1.0"

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} - {fmt % args}")

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            file_response(self, INDEX_PATH, "text/html; charset=utf-8")
            return

        if parsed.path.startswith("/static/"):
            rel_path = parsed.path[len("/static/") :].lstrip("/")
            target = (STATIC_ROOT / rel_path).resolve()
            root = STATIC_ROOT.resolve()
            if target != root and not str(target).startswith(str(root) + os.sep):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            file_response(self, target, content_type_for(target), "no-cache, max-age=0")
            return

        if parsed.path == "/assets/sjtu_logo.png":
            file_response(self, ASSETS_ROOT / "sjtu_logo.png", "image/png", "public, max-age=86400")
            return

        if parsed.path == "/websockify":
            websocket_vnc_proxy(self)
            return

        if parsed.path == "/novnc" or parsed.path.startswith("/novnc/"):
            novnc_response(self, parsed.path)
            return

        if parsed.path == "/api/status":
            json_response(self, HTTPStatus.OK, job_status())
            return

        if parsed.path == "/api/kinematics/status":
            json_response(self, HTTPStatus.OK, kinematics_status())
            return

        if parsed.path.startswith("/api/frame/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_response(
                self,
                CURRENT_JOB["frame_dir"] / "latest.jpg",
                "image/jpeg",
                "no-cache, max-age=0",
            )
            return

        if parsed.path.startswith("/api/stream/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            mjpeg_stream(self, job_id)
            return

        if parsed.path.startswith("/api/velocity_plot/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            plot_path = CURRENT_JOB["frame_dir"] / "joint_velocity.png"
            if not plot_path.exists():
                generate_velocity_plot(CURRENT_JOB["frame_dir"])
            file_response(self, plot_path, "image/png", "no-cache, max-age=0")
            return

        if parsed.path.startswith("/api/velocity_csv/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_response(
                self,
                CURRENT_JOB["frame_dir"] / "joint_velocity.csv",
                "text/csv; charset=utf-8",
                "no-cache, max-age=0",
            )
            return

        if parsed.path.startswith("/api/kinematics_csv/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_response(
                self,
                CURRENT_JOB["frame_dir"] / "kinematics.csv",
                "text/csv; charset=utf-8",
                "no-cache, max-age=0",
            )
            return

        if parsed.path == "/api/log":
            if not CURRENT_JOB:
                json_response(self, HTTPStatus.OK, {"log": ""})
                return
            log_path = CURRENT_JOB["log_path"]
            log = log_path.read_text(encoding="utf-8", errors="replace")[-8000:] if log_path.exists() else ""
            json_response(self, HTTPStatus.OK, {"log": log})
            return

        if parsed.path.startswith("/api/kinematics/artifact/"):
            parts = parsed.path.split("/", 5)
            if len(parts) != 6:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            job_id = parts[4]
            rel_path_text = unquote(parts[5])
            if not CURRENT_KINEMATICS_JOB or CURRENT_KINEMATICS_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            output_dir = discover_kinematics_output_dir(CURRENT_KINEMATICS_JOB)
            if not output_dir:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            target = (output_dir / rel_path_text).resolve()
            root = output_dir.resolve()
            if target != root and not str(target).startswith(str(root) + os.sep):
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            file_response(self, target, content_type_for(target), "no-cache, max-age=0")
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/start":
                job = start_job(read_json_body(self))
                json_response(self, HTTPStatus.OK, {"ok": True, "jobId": job["id"]})
                return

            if parsed.path == "/api/stop":
                stop_job()
                json_response(self, HTTPStatus.OK, {"ok": True})
                return

            if parsed.path == "/api/kinematics/start":
                job = start_kinematics_job(read_json_body(self))
                json_response(self, HTTPStatus.OK, {"ok": True, "jobId": job["id"]})
                return

            if parsed.path == "/api/sync/start":
                job = start_synchronized_job(read_json_body(self))
                json_response(self, HTTPStatus.OK, {"ok": True, "jobId": job["id"]})
                return

            if parsed.path == "/api/theory/check":
                result = verify_theory_calculation(read_json_body(self))
                json_response(self, HTTPStatus.OK, result)
                return

            if parsed.path == "/api/kinematics/stop":
                if CURRENT_SYNC_JOB and CURRENT_SYNC_JOB.get("running"):
                    stop_synchronized_job()
                else:
                    stop_kinematics_job()
                json_response(self, HTTPStatus.OK, {"ok": True})
                return

            self.send_error(HTTPStatus.NOT_FOUND)
        except Exception as exc:
            json_response(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})


def main():
    server = ThreadingHTTPServer((WEB_HOST, WEB_PORT), Handler)
    print(f"FR5 web controller listening on http://{WEB_HOST}:{WEB_PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_job()
        server.server_close()


if __name__ == "__main__":
    main()
