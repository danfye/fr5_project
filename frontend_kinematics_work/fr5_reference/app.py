import base64
import hashlib
import json
import os
import select
import signal
import socket
import subprocess
import time
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parent
INDEX_PATH = ROOT / "index.html"
JOB_ROOT = ROOT / "web_runs"
NOVNC_ROOT = Path("/usr/share/novnc")
DOCKER_IMAGE = os.environ.get("FR5_CHRONO_DOCKER_IMAGE", "chrono_gpu_ready:latest")
CHRONO_DISPLAY = os.environ.get("FR5_CHRONO_DISPLAY", ":102")
VNC_HOST = os.environ.get("FR5_VNC_HOST", "127.0.0.1")
VNC_PORT = int(os.environ.get("FR5_VNC_PORT", "5901"))
WEB_HOST = os.environ.get("FR5_WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.environ.get("FR5_WEB_PORT", "8080"))
MAX_ABS_JOINT_SPEED = float(os.environ.get("FR5_MAX_ABS_JOINT_SPEED", "1.0"))
EXECUTABLE = ROOT / "build_web" / "base_and_arm_7bodies_revolute_sensor_right" / "base_and_arm_7bodies_revolute_sensor_right"
FALLBACK_EXECUTABLE = (
    ROOT
    / "build"
    / "base_and_arm_7bodies_revolute_sensor_right"
    / "base_and_arm_7bodies_revolute_sensor_right"
)

CURRENT_JOB = None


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
                    speeds[index].append(float(row[f"J{index + 1}"]))

        if not times:
            return False

        fig, ax = plt.subplots(figsize=(10.5, 5.6), dpi=140)
        colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]
        for index, values in enumerate(speeds):
            ax.plot(times, values, label=f"J{index + 1}", linewidth=1.8, color=colors[index])
        ax.axhline(0.0, color="#444", linewidth=0.8, alpha=0.45)
        ax.set_title("FR5 joint velocity history", fontsize=13)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Joint velocity (rad/s)")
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
        "/tmp/.X11-unix:/tmp/.X11-unix",
        "-w",
        str(ROOT),
        "-e",
        f"DISPLAY={CHRONO_DISPLAY}",
        "-e",
        f"LD_LIBRARY_PATH={ROOT / 'install' / 'occt_jammy' / 'lib'}:{ROOT / 'install' / 'chrono_jammy' / 'lib'}",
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
    step_dt = float(payload.get("stepDt", 0.001))
    frame_interval = float(payload.get("frameInterval", 1.0))
    render_fps = float(payload.get("renderFps", 24.0))
    speed_ramp = float(payload.get("speedRamp", 0.20))
    joint_limit_deg = float(payload.get("jointLimitDeg", 180.0))
    collision_check_interval = float(payload.get("collisionCheckInterval", 0.02))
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
    if collision_check_interval <= 0 or collision_check_interval > 0.5:
        raise ValueError("collisionCheckInterval must be in (0, 0.5].")
    if collision_clearance < 0 or collision_clearance > 0.05:
        raise ValueError("collisionClearance must be in [0, 0.05].")

    exe = active_executable()
    if not exe.exists():
        raise FileNotFoundError("Chrono executable not found. Build it first under build_web or build.")

    stop_job()
    cleanup_orphan_chrono_processes()
    JOB_ROOT.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex
    frame_dir = JOB_ROOT / job_id
    frame_dir.mkdir(parents=True, exist_ok=True)

    log_path = frame_dir / "chrono.log"
    log_file = log_path.open("w", encoding="utf-8")
    command = build_chrono_command(
        exe,
        frame_dir,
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

    latest_path = frame_dir / "latest.png"
    velocity_csv_path = frame_dir / "joint_velocity.csv"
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
        "state": state,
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

        if parsed.path == "/websockify":
            websocket_vnc_proxy(self)
            return

        if parsed.path == "/novnc" or parsed.path.startswith("/novnc/"):
            novnc_response(self, parsed.path)
            return

        if parsed.path == "/api/status":
            json_response(self, HTTPStatus.OK, job_status())
            return

        if parsed.path.startswith("/api/frame/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_response(
                self,
                CURRENT_JOB["frame_dir"] / "latest.png",
                "image/png",
                "no-cache, max-age=0",
            )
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

        if parsed.path == "/api/log":
            if not CURRENT_JOB:
                json_response(self, HTTPStatus.OK, {"log": ""})
                return
            log_path = CURRENT_JOB["log_path"]
            log = log_path.read_text(encoding="utf-8", errors="replace")[-8000:] if log_path.exists() else ""
            json_response(self, HTTPStatus.OK, {"log": log})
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
