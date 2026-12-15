"""Connect the original 8094 UI to the restored virtual-only FR5 backend."""

import importlib.util
import json
import math
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from chrono_env import pychrono_available, use_vendored_chrono
from recovery_history import matching_frame


ROOT = Path(__file__).resolve().parent
DEFAULT_PROJECT = ROOT.parent
PROJECT = Path(
    os.environ.get("FR5_KINEMATICS_PROJECT_ROOT", DEFAULT_PROJECT)
).expanduser().resolve()
ENGINE = os.environ.get(
    "FR5_SIM_ENGINE",
    os.environ.get("FR5_RECOVERY_ENGINE", "auto"),
).strip().lower()
if ENGINE in {"", "auto"}:
    ENGINE = "chrono" if pychrono_available() else "preview"
else:
    use_vendored_chrono()
if ENGINE not in {"preview", "chrono"}:
    raise ValueError("FR5_SIM_ENGINE must be 'preview' or 'chrono'.")
os.environ["FR5_SIM_ENGINE"] = ENGINE
os.environ["FR5_KINEMATICS_PYTHON"] = sys.executable
os.environ["PYTHONPATH"] = os.pathsep.join([str(ROOT), str(PROJECT), os.environ.get("PYTHONPATH", "")])
sys.path[:0] = [str(ROOT), str(PROJECT)]
source = PROJECT / "frontend_kinematics_work" / "kinematics_web_8094" / "app.py"
spec = importlib.util.spec_from_file_location("original_fr5_web", source)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)


def build_command(exe, frame_dir, initial_angles, speeds, starts, ends, duration, step_dt,
                  frame_interval, render_fps, speed_ramp, joint_limit_deg,
                  collision_check_interval, collision_clearance):
    def values(items):
        return ",".join(str(value) for value in items)

    return [
        sys.executable, str(ROOT / "simulate.py"), "--engine", ENGINE,
        "--initial-angles-deg=" + values(initial_angles),
        "--joint-speeds=" + values(speeds),
        "--start-times=" + values(starts),
        "--end-times=" + values(ends),
        "--duration", str(duration), "--step-dt", str(step_dt),
        "--frame-interval", str(frame_interval), "--render-fps", str(render_fps),
        "--speed-ramp", str(speed_ramp), "--joint-limit-deg", str(joint_limit_deg),
        "--collision-check-interval", str(collision_check_interval),
        "--collision-clearance", str(collision_clearance), "--frame-dir", str(frame_dir),
    ]


def virtual_kinematics(payload):
    if payload.get("mode", "theory-only") != "theory-only":
        raise ValueError("当前恢复环境只支持虚拟仿真和理论计算")
    job = original_kinematics(payload)
    if app.CURRENT_JOB:
        frame_dir = app.CURRENT_JOB["frame_dir"]
        temporary = frame_dir / "recovery_theory.tmp"
        temporary.write_text(json.dumps({"experiment_prefix": job["experiment_prefix"]}), encoding="utf-8")
        temporary.replace(frame_dir / "recovery_theory.json")
    return job


def reject_sync(payload):
    raise ValueError("当前恢复环境不支持同步实机控制")


def validate_payload(payload):
    for name in ("stepDt", "frameInterval", "renderFps", "speedRamp", "jointLimitDeg",
                 "collisionCheckInterval", "collisionClearance"):
        if name in payload and not math.isfinite(float(payload[name])):
            raise ValueError("%s 必须是有限数值" % name)
    return original_validate(payload)


def restored_job_status():
    status = original_job_status()
    return_code = status.get("returnCode")
    if not status.get("running") and return_code not in (None, 0):
        state = status.setdefault("state", {})
        state.setdefault("error", "仿真进程异常退出（退出码 %s），请查看运行日志" % return_code)
    return status


def restored_kinematics_csv(path):
    data = original_csv_reader(path)
    if data.get("_simulation_joint_center_source") == "chrono_direct_joint_point":
        data["_simulation_joint_center_source"] = "restored_fk_joint_point"
        data["_simulation_velocity_source"] = "restored_fk_analytic_velocity"
    if data.get("_simulation_acceleration_source") == "chrono_direct_joint_acceleration":
        data["_simulation_acceleration_source"] = "restored_fk_analytic_acceleration"
    return data


class RecoveryHandler(app.Handler):
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            html = app.INDEX_PATH.read_text(encoding="utf-8")
            engine_label = (
                "Chrono 8 刚体/FK" if ENGINE == "chrono"
                else "PyBullet 预览（未检测到 PyChrono）"
            )
            html = html.replace("<h3>虚拟仿真画面</h3>",
                                "<h3>虚拟仿真画面 · " + engine_label + "</h3>")
            html = html.replace("实际实验参数", "理论计算参数")
            html = html.replace("<h3>实际实验</h3>", "<h3>理论计算</h3>")
            html = html.replace('<option value="full">完整实际实验</option>', "")
            html = html.replace('<input id="skipStartMove" type="checkbox">',
                                '<input id="skipStartMove" type="checkbox" disabled>')
            html = html.replace('<input id="confirmRealRobot" type="checkbox">',
                                '<input id="confirmRealRobot" type="checkbox" disabled>')
            return self.send_text(html, "text/html; charset=utf-8")
        if path == "/static/app.js":
            script = (app.STATIC_ROOT / "app.js").read_text(encoding="utf-8")
            script = script.replace("实际实验完成", "理论计算完成")
            script = script.replace("实际实验运行中", "理论计算运行中")
            script = script.replace("虚拟仿真/实际观察图", "虚拟仿真观察图")
            script = script.replace("未检测到碰撞干涉", "保守包围盒检查未发现新增重叠")
            script = script.replace("正在启动容器并构建 FR5/Cascade 可视模型", "正在载入 FR5 模型")
            script = script.replace(
                "        if (state.invalid) {",
                "        if (state.error) {\n"
                "            statusText.textContent = '仿真失败';\n"
                "            statusText.className = 'invalid-text';\n"
                "            log.textContent = state.error;\n"
                "            setViewerOverlay('仿真失败', state.error);\n"
                "            return;\n"
                "        }\n"
                "        if (state.invalid) {",
                1,
            )
            return self.send_text(script, "application/javascript; charset=utf-8")
        return super().do_GET()

    def send_text(self, text, content_type):
        data = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


original_kinematics = app.start_kinematics_job
original_csv_reader = app.read_simulation_kinematics_csv
original_validate = app.validate_chrono_payload
original_job_status = app.job_status
app.start_kinematics_job = virtual_kinematics
app.start_synchronized_job = reject_sync
app.active_executable = lambda: ROOT / "simulate.py"
app.build_chrono_command = build_command
app.validate_chrono_payload = validate_payload
app.job_status = restored_job_status
app.read_simulation_kinematics_csv = restored_kinematics_csv
app.latest_completed_frame_dir = lambda: matching_frame(app.latest_kinematics_output_dir(), app.JOB_ROOT, ENGINE)
app.SIMULATION_COMPARISON_VERSION = "restored_fk_confirmed_centers_20261124"
app.STUDENT_OBSERVATION_VERSION = "restored_fk_confirmed_centers_20261124_student"
app.Handler = RecoveryHandler

if __name__ == "__main__":
    app.main()
