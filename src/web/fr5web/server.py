"""HTTP routes of the 8094 page and the server entry point."""

import json
import os
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import runs
from .config import (
    ASSETS_ROOT,
    INDEX_PATH,
    REAL_ROBOT_ENABLED,
    SIM_ENGINE,
    SIM_ENGINE_LABELS,
    STATIC_ROOT,
    THEORY_CATEGORIES,
    WEB_HOST,
    WEB_PORT,
)
from .runs import discover_kinematics_output_dir
from .theory_check import (
    ensure_theory_state,
    generate_theory_challenge,
    public_theory_challenge,
    verify_theory_calculation,
)
from .artifacts import list_kinematics_artifacts
from .simulation import current_virtual_time_s, job_status, kinematics_speed_summary, start_job, stop_job
from .kinematics import (
    restore_latest_completed_context,
    start_kinematics_job,
    stop_kinematics_job,
    summarize_kinematics_log,
)
from .synchronized import start_synchronized_job, stop_synchronized_job, sync_log_tail, sync_status_payload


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


def text_response(handler, text, content_type):
    body = text.encode("utf-8")
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def render_index():
    """The page with this server's simulation engine and whether it may drive the real arm."""
    html = INDEX_PATH.read_text(encoding="utf-8")
    real_robot_option = '                            <option value="full">完整实机实验</option>\n'
    replacements = {
        "{{SIM_ENGINE_LABEL}}": SIM_ENGINE_LABELS[SIM_ENGINE],
        "{{CHRONO_DISABLED}}": "" if SIM_ENGINE == "chrono" else " disabled",
        "{{REAL_ROBOT_OPTION}}": real_robot_option if REAL_ROBOT_ENABLED else "",
        "{{REAL_ROBOT_DISABLED}}": "" if REAL_ROBOT_ENABLED else " disabled",
        "{{REAL_ROBOT_NOTE}}": "" if REAL_ROBOT_ENABLED else "（本服务未开启实机控制）",
    }
    for marker, value in replacements.items():
        html = html.replace(marker, value)
    return html


def mjpeg_stream(handler, job_id):
    if not runs.CURRENT_JOB or runs.CURRENT_JOB["id"] != job_id:
        handler.send_error(HTTPStatus.NOT_FOUND)
        return

    frame_path = runs.CURRENT_JOB["frame_dir"] / "latest.jpg"
    boundary = "fr5frame"
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={boundary}")
    handler.send_header("Cache-Control", "no-cache, no-store, max-age=0")
    handler.send_header("Pragma", "no-cache")
    handler.end_headers()

    last_etag = None
    process = runs.CURRENT_JOB["process"]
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


def read_json_body(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    return json.loads(raw.decode("utf-8"))


def kinematics_status():
    sync_payload = sync_status_payload()
    if sync_payload and (sync_payload.get("running") or sync_payload.get("returnCode")):
        return sync_payload

    if not runs.CURRENT_KINEMATICS_JOB:
        if sync_payload:
            return sync_payload
        if not restore_latest_completed_context():
            return {"running": False, "jobId": None}

    job = runs.CURRENT_KINEMATICS_JOB
    process = job["process"]
    return_code = process.poll()
    if return_code is not None and job.get("log_file"):
        job["log_file"].close()
        job["log_file"] = None

    output_dir = discover_kinematics_output_dir(job)
    theory_challenges = {category: None for category in THEORY_CATEGORIES}
    for category in THEORY_CATEGORIES:
        try:
            theory_challenges[category] = generate_theory_challenge(job, category)
        except Exception:
            theory_challenges[category] = None
    unlocks, checks, _ = ensure_theory_state(job)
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
        "theoryUnlocked": all(unlocks.values()),
        "theoryUnlocks": unlocks,
        "theoryCheck": checks.get("velocity"),
        "theoryChecks": checks,
        "theoryChallenge": public_theory_challenge(theory_challenges.get("velocity")),
        "theoryChallenges": {
            category: public_theory_challenge(theory_challenges.get(category))
            for category in THEORY_CATEGORIES
        },
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "FR5Web/1.0"

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} - {fmt % args}")

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            text_response(self, render_index(), "text/html; charset=utf-8")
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

        if parsed.path == "/api/status":
            if not runs.CURRENT_JOB:
                restore_latest_completed_context()
            json_response(self, HTTPStatus.OK, job_status())
            return

        if parsed.path == "/api/kinematics/status":
            json_response(self, HTTPStatus.OK, kinematics_status())
            return

        if parsed.path.startswith("/api/frame/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not runs.CURRENT_JOB or runs.CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_response(
                self,
                runs.CURRENT_JOB["frame_dir"] / "latest.jpg",
                "image/jpeg",
                "no-cache, max-age=0",
            )
            return

        if parsed.path.startswith("/api/stream/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            mjpeg_stream(self, job_id)
            return

        if parsed.path == "/api/log":
            if not runs.CURRENT_JOB:
                json_response(self, HTTPStatus.OK, {"log": ""})
                return
            log_path = runs.CURRENT_JOB["log_path"]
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
            if not runs.CURRENT_KINEMATICS_JOB or runs.CURRENT_KINEMATICS_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            output_dir = discover_kinematics_output_dir(runs.CURRENT_KINEMATICS_JOB)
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
                json_response(
                    self,
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "jobId": job["id"],
                        "running": bool(job.get("running")),
                        "syncPhase": job.get("phase"),
                    },
                )
                return

            if parsed.path == "/api/theory/check":
                result = verify_theory_calculation(read_json_body(self))
                json_response(self, HTTPStatus.OK, result)
                return

            if parsed.path == "/api/kinematics/stop":
                if runs.CURRENT_SYNC_JOB and runs.CURRENT_SYNC_JOB.get("running"):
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
    real_robot = "开启" if REAL_ROBOT_ENABLED else "关闭"
    print(f"FR5 web controller listening on http://{WEB_HOST}:{WEB_PORT}（仿真引擎 {SIM_ENGINE}，实机控制{real_robot}）")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_job()
        server.server_close()
