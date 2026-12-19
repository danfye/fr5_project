"""Paths, environment settings and constants of the 8094 page."""

import os
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]  # src/web

# Runtime outputs (simulation frames, theory results, job logs) live in <repo>/work.
WORK_ROOT = ROOT.parents[1] / "work"
INDEX_PATH = ROOT / "templates" / "index.html"
STATIC_ROOT = ROOT / "static"
ASSETS_ROOT = ROOT / "assets"
JOB_ROOT = WORK_ROOT / "web_runs"
REPO_ROOT = ROOT.parents[1]
KINEMATICS_OUTPUT_ROOT = WORK_ROOT / "kinematics_results"
WEB_INPUT_KINEMATICS_MODULE = "fr5lab.experiments.kinematics.web_input"
KINEMATICS_PYTHON = os.environ.get("FR5_KINEMATICS_PYTHON", sys.executable)
WEB_HOST = os.environ.get("FR5_WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.environ.get("FR5_WEB_PORT", "8094"))
SIM_ROOT = REPO_ROOT / "src" / "sim"

# Run the page's "完整实机实验" only where the arm is meant to be driven from it.
REAL_ROBOT_ENABLED = os.environ.get("FR5_ENABLE_REAL_ROBOT", "0").strip() == "1"
REAL_ROBOT_DISABLED_MESSAGE = "本服务未开启实机控制；在连接机械臂的主机上设置 FR5_ENABLE_REAL_ROBOT=1 后重启网页服务。"
SIMULATION_LINK_FILE = "theory_link.json"
SIMULATION_JOB_ID_PATTERN = re.compile(r"[0-9a-f]{32}")
MAX_ABS_JOINT_SPEED = float(os.environ.get("FR5_MAX_ABS_JOINT_SPEED", "1.0"))


def resolve_sim_engine(requested):
    """``auto`` picks Chrono when the bundled PyChrono imports here, otherwise the analytic preview."""
    requested = (requested or "auto").strip().lower()
    if requested not in {"auto", "preview", "chrono"}:
        raise SystemExit(f"FR5_SIM_ENGINE 只能是 auto、preview 或 chrono，现在是 {requested!r}")
    if requested == "preview":
        return "preview"
    sys.path.insert(0, str(SIM_ROOT))
    from chrono_env import pychrono_available

    available = pychrono_available()
    if requested == "chrono" and not available:
        raise SystemExit("FR5_SIM_ENGINE=chrono 需要能导入随仓库的 PyChrono（src/sim/vendor/chrono8）；"
                         "改用 FR5_SIM_ENGINE=preview，或按 docs/sim_render/仿真模块说明.md 处理。")
    return "chrono" if available else "preview"


SIM_ENGINE = resolve_sim_engine(os.environ.get("FR5_SIM_ENGINE"))
SIM_ENGINE_LABELS = {
    "chrono": "Chrono 8 运动学求解",
    "preview": "基点法解析预览（未检测到 PyChrono）",
}
NUM_JOINTS = 6
JOINT_NAMES = [f"J{index}" for index in range(1, NUM_JOINTS + 1)]
DEFAULT_SMOOTH_WINDOW = 15

# Changing a version makes the page redraw the cached comparison and observation figures.
SIMULATION_COMPARISON_VERSION = "20261219_linked_simulation_run"
STUDENT_OBSERVATION_VERSION = f"{SIMULATION_COMPARISON_VERSION}_student_observation"
THEORY_STYLE = {"color": "#1f77b4", "linewidth": 1.5, "linestyle": "-"}
SIMULATION_STYLE = {"color": "#2ca02c", "linewidth": 1.35, "linestyle": "--"}
ACTUAL_RAW_STYLE = {"color": "#F2A6A6", "linewidth": 0.8, "alpha": 0.45, "linestyle": "-"}
ACTUAL_SMOOTH_STYLE = {"color": "#d62728", "linewidth": 1.4, "linestyle": "-"}
THEORY_CHALLENGE_MIN_SPEED_MM_S = 20.0

# Analytic J4 accelerations are a few mm/s^2 while a joint cruises (scheme 1: 1.59 mm/s^2),
# so the acceleration floor must sit well below that.
THEORY_ACCELERATION_FLOOR_MM_S2 = 0.1
THEORY_CHALLENGE_MIN_PEAK_RATIO = 0.20
THEORY_CHALLENGE_EDGE_MARGIN_S = 0.5
THEORY_CHALLENGE_TARGET_JOINT = 4
THEORY_CHALLENGE_SPECIAL_ANGLES_DEG = tuple(float(value) for value in range(15, 181, 15))
THEORY_CHALLENGE_SPECIAL_ANGLE_TOLERANCE_DEG = 1.0
THEORY_CHALLENGE_SCHEMA_VERSION = "axis_xz_components_v7"
THEORY_CATEGORIES = ("position", "velocity", "acceleration")
THEORY_CATEGORY_META = {
    "position": {
        "label": "位置",
        "valueLabel": "J4 X/Z 位置分量",
        "inputLabel": "计算位置 X/Z mm",
        "unit": "mm",
        "tolerancePolicy": "允许误差为 max(1 mm, 标准理论值绝对值的 2%)。",
    },
    "velocity": {
        "label": "速度",
        "valueLabel": "J4 X/Z 速度分量",
        "inputLabel": "计算速度 vx/vz mm/s",
        "unit": "mm/s",
        "tolerancePolicy": "允许误差为 max(2 mm/s, 标准理论值的 5%)。",
    },
    "acceleration": {
        "label": "加速度",
        "valueLabel": "J4 X/Z 加速度分量",
        "inputLabel": "计算加速度 ax/az mm/s^2",
        "unit": "mm/s^2",
        "tolerancePolicy": "允许误差为 max(0.1 mm/s^2, 标准理论值的 5%)。",
    },
}
KINEMATICS_MODEL_METADATA_MARKER = "已确认关节中心模型"
SIMULATION_COORDINATE_NOTE = (
    "Chrono angular/vector fields and direct joint-center point/velocity/acceleration fields are converted with the documented DH-to-Chrono frame transform; missing direct fields fall back to the calibrated angle-based model."
)
SIMULATION_JOINT_ANGLE_SIGNS = {3: -1.0}
CHRONO_DH_ORIGIN_X_MM = 17.017112
CHRONO_DH_ORIGIN_Y_MM = 722.390424
CHRONO_DH_ORIGIN_Z_MM = 39.200295
KINEMATICS_J1_Z_MM = 152.0
SIMULATION_DIRECT_NORM_TOLERANCE = 1e-4
