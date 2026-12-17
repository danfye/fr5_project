import base64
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
# Runtime outputs (simulation frames, theory results, job logs) live in <repo>/work.
WORK_ROOT = ROOT.parents[1] / "work"
INDEX_PATH = ROOT / "templates" / "index.html"
STATIC_ROOT = ROOT / "static"
ASSETS_ROOT = ROOT / "assets"
JOB_ROOT = WORK_ROOT / "web_runs"
KINEMATICS_PROJECT_ROOT = Path(
    os.environ.get("FR5_KINEMATICS_PROJECT_ROOT", ROOT.parent / "kinematics")
).resolve()
KINEMATICS_OUTPUT_ROOT = WORK_ROOT / "kinematics_results"
KINEMATICS_SCRIPT = KINEMATICS_PROJECT_ROOT / "run_kinematics_experiment.py"
FR5_WEB_INPUT_KINEMATICS_SCRIPT = (
    KINEMATICS_PROJECT_ROOT / "run_fr5_web_input_kinematics_experiment_sync_ready.py"
)
KINEMATICS_PYTHON = os.environ.get("FR5_KINEMATICS_PYTHON", sys.executable)
CHRONO_PROJECT_ROOT = Path(
    os.environ.get("FR5_CHRONO_PROJECT_ROOT", ROOT.parents[1])
).resolve()
NOVNC_ROOT = Path("/usr/share/novnc")
DOCKER_IMAGE = os.environ.get("FR5_CHRONO_DOCKER_IMAGE", "chrono_gpu_ready:latest")
CHRONO_DISPLAY = os.environ.get("FR5_CHRONO_DISPLAY", ":104")
VNC_HOST = os.environ.get("FR5_VNC_HOST", "127.0.0.1")
VNC_PORT = int(os.environ.get("FR5_VNC_PORT", "5901"))
WEB_HOST = os.environ.get("FR5_WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.environ.get("FR5_WEB_PORT", "8094"))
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
SIMULATION_COMPARISON_VERSION = "2026-07-21_direct_chrono_joint_fields_v9"
STUDENT_OBSERVATION_VERSION = f"{SIMULATION_COMPARISON_VERSION}_student_observation_v10_actual_acceleration_axis_xz"
THEORY_STYLE = {"color": "#1f77b4", "linewidth": 1.5, "linestyle": "-"}
SIMULATION_STYLE = {"color": "#2ca02c", "linewidth": 1.35, "linestyle": "--"}
ACTUAL_RAW_STYLE = {"color": "#F2A6A6", "linewidth": 0.8, "alpha": 0.45, "linestyle": "-"}
ACTUAL_SMOOTH_STYLE = {"color": "#d62728", "linewidth": 1.4, "linestyle": "-"}
THEORY_CHALLENGE_MIN_SPEED_MM_S = 20.0
THEORY_CHALLENGE_MIN_PEAK_RATIO = 0.20
THEORY_CHALLENGE_EDGE_MARGIN_S = 0.5
THEORY_CHALLENGE_TARGET_JOINT = 4
THEORY_CHALLENGE_SPECIAL_ANGLES_DEG = tuple(float(value) for value in range(15, 181, 15))
THEORY_CHALLENGE_SPECIAL_ANGLE_TOLERANCE_DEG = 1.0
THEORY_CHALLENGE_SCHEMA_VERSION = "axis_xz_components_v6"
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
        "tolerancePolicy": "允许误差为 max(20 mm/s^2, 标准理论值的 5%)。",
    },
}
KINEMATICS_MODEL_METADATA_MARKER = "已确认关节中心模型"
LEGACY_KINEMATICS_MODEL_MARKERS = (
    "cad_face_probe",
    "Chrono cad-face",
    "chrono cad-face",
    "草稿运动学模型",
)
SIMULATION_COORDINATE_NOTE = (
    "Chrono angular/vector fields and direct joint-center point/velocity/acceleration fields are converted with the documented DH-to-Chrono frame transform; missing direct fields fall back to the calibrated angle-based model."
)
SIMULATION_JOINT_ANGLE_SIGNS = {3: -1.0}
CHRONO_DH_ORIGIN_X_MM = 17.017112
CHRONO_DH_ORIGIN_Y_MM = 722.390424
CHRONO_DH_ORIGIN_Z_MM = 39.200295
KINEMATICS_J1_Z_MM = 152.0
SIMULATION_DIRECT_NORM_TOLERANCE = 1e-4

if str(KINEMATICS_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(KINEMATICS_PROJECT_ROOT))

try:
    from calculate_fr5_joint_centers_chrono_cad import (
        calculate_speed_rows as calculate_calibrated_speed_rows,
        calculate_joint_axes as calculate_chrono_cad_joint_axes,
        calculate_joint_centers as calculate_chrono_cad_joint_centers,
        calculate_velocity_rows as calculate_calibrated_velocity_rows,
        read_trajectory as read_calibrated_trajectory,
        save_speed_plot as save_calibrated_speed_plot,
        save_velocity_component_plots as save_calibrated_velocity_component_plots,
        write_trajectory_csv as write_calibrated_trajectory_csv,
    )
except Exception:
    calculate_calibrated_speed_rows = None
    calculate_chrono_cad_joint_axes = None
    calculate_chrono_cad_joint_centers = None
    calculate_calibrated_velocity_rows = None
    read_calibrated_trajectory = None
    save_calibrated_speed_plot = None
    save_calibrated_velocity_component_plots = None
    write_calibrated_trajectory_csv = None


class CompletedProcessProxy:
    def __init__(self, return_code=0):
        self.return_code = return_code

    def poll(self):
        return self.return_code

    def wait(self, timeout=None):
        return self.return_code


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
    kinematics_csv_path = frame_dir / "kinematics.csv"
    legacy_csv_path = frame_dir / "joint_velocity.csv"
    csv_path = kinematics_csv_path if kinematics_csv_path.exists() else legacy_csv_path
    plot_path = frame_dir / "joint_velocity.png"
    if not csv_path.exists():
        return plot_path.exists()
    required_mtime_ns = max(csv_path.stat().st_mtime_ns, Path(__file__).stat().st_mtime_ns)
    if plot_path.exists() and plot_path.stat().st_mtime_ns >= required_mtime_ns:
        return True

    try:
        import csv

        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        if csv_path == kinematics_csv_path:
            data = read_simulation_kinematics_csv(csv_path)
            times = data["time_s"]
            speeds = [
                data[f"J{index}_speed_mm_s"]
                for index in range(1, NUM_JOINTS + 1)
            ]
        else:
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


def generate_acceleration_plot(frame_dir):
    kinematics_csv_path = frame_dir / "kinematics.csv"
    legacy_csv_path = frame_dir / "joint_acceleration.csv"
    csv_path = kinematics_csv_path if kinematics_csv_path.exists() else legacy_csv_path
    plot_path = frame_dir / "joint_acceleration.png"
    if not csv_path.exists():
        return plot_path.exists()
    required_mtime_ns = max(csv_path.stat().st_mtime_ns, Path(__file__).stat().st_mtime_ns)
    if plot_path.exists() and plot_path.stat().st_mtime_ns >= required_mtime_ns:
        return True

    try:
        import csv

        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        if csv_path == kinematics_csv_path:
            times, accelerations = simulation_acceleration_series(frame_dir)
        else:
            times = []
            accelerations = [[] for _ in range(6)]
            with csv_path.open("r", encoding="utf-8", newline="") as csv_file:
                reader = csv.DictReader(csv_file)
                for row in reader:
                    times.append(float(row["time_s"]))
                    for index in range(6):
                        mm_s2_key = f"J{index + 1}_mm_s2"
                        m_s2_key = f"J{index + 1}_m_s2"
                        legacy_key = f"J{index + 1}"
                        if mm_s2_key in row:
                            value = float(row[mm_s2_key])
                        elif m_s2_key in row:
                            value = float(row[m_s2_key]) * 1000.0
                        else:
                            value = float(row.get(legacy_key, 0.0)) * 1000.0
                        accelerations[index].append(value)

        if not times:
            return False

        fig, ax = plt.subplots(figsize=(10.5, 5.6), dpi=140)
        colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]
        for index, values in enumerate(accelerations):
            ax.plot(times, values, label=f"J{index + 1}", linewidth=1.8, color=colors[index])
        ax.axhline(0.0, color="#444", linewidth=0.8, alpha=0.45)
        ax.set_title("FR5 joint-center linear acceleration history", fontsize=13)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Joint-center acceleration (mm/s^2)")
        ax.grid(True, alpha=0.25)
        ax.legend(ncol=6, loc="upper center", bbox_to_anchor=(0.5, 1.12), frameon=False)
        fig.tight_layout()

        tmp_path = frame_dir / "joint_acceleration.tmp.png"
        fig.savefig(tmp_path)
        plt.close(fig)
        tmp_path.replace(plot_path)
        return True
    except Exception as exc:
        print(f"acceleration plot generation failed: {exc}")
        return False


def finite_difference_values(times, values):
    if len(times) != len(values) or len(times) < 2:
        return []

    derivatives = []
    last_index = len(values) - 1
    for index, value in enumerate(values):
        if index == 0:
            left_index = 0
            right_index = 1
        elif index == last_index:
            left_index = last_index - 1
            right_index = last_index
        else:
            left_index = index - 1
            right_index = index + 1

        dt = float(times[right_index]) - float(times[left_index])
        if abs(dt) < 1e-12:
            derivatives.append(0.0)
            continue
        derivatives.append((float(values[right_index]) - float(values[left_index])) / dt)
    return derivatives


def theoretical_acceleration_series(output_dir):
    csv_path = output_dir / "theoretical_joint_centers.csv"
    data = read_wide_kinematics_csv(csv_path, normalize_time=False)
    return wide_joint_center_acceleration_series(data, str(csv_path))


def suppress_velocity_boundary_acceleration_spikes(
    times,
    vx_values,
    vy_values,
    vz_values,
    acceleration_values,
    min_moving_speed=1.0,
    zero_speed=1e-6,
    max_interval_s=0.08,
):
    filtered = list(acceleration_values)
    count = min(len(times), len(vx_values), len(vy_values), len(vz_values), len(filtered))
    for index in range(count - 1):
        try:
            time_value = float(times[index])
            next_time = float(times[index + 1])
            speed = vector_norm((vx_values[index], vy_values[index], vz_values[index]))
            next_speed = vector_norm((vx_values[index + 1], vy_values[index + 1], vz_values[index + 1]))
        except (TypeError, ValueError):
            continue
        interval_s = next_time - time_value
        if not 0.0 <= interval_s <= max_interval_s:
            continue
        stops = speed >= min_moving_speed and next_speed <= zero_speed
        starts = speed <= zero_speed and next_speed >= min_moving_speed
        if stops or starts:
            filtered[index] = 0.0
            filtered[index + 1] = 0.0
    return filtered


def wide_joint_center_acceleration_series(data, source_name):
    times = data.get("time_s") or []
    if len(times) < 2:
        raise ValueError(f"{source_name} needs at least two time samples.")

    accelerations = []
    for joint_name in JOINT_NAMES:
        vx = data[f"{joint_name}_vx_mm_s"]
        vy = data[f"{joint_name}_vy_mm_s"]
        vz = data[f"{joint_name}_vz_mm_s"]
        ax_values = finite_difference_values(times, vx)
        ay_values = finite_difference_values(times, vy)
        az_values = finite_difference_values(times, vz)
        acceleration_values = [
            math.sqrt(ax_value * ax_value + ay_value * ay_value + az_value * az_value)
            for ax_value, ay_value, az_value in zip(ax_values, ay_values, az_values)
        ]
        accelerations.append(
            suppress_velocity_boundary_acceleration_spikes(
                times,
                vx,
                vy,
                vz,
                acceleration_values,
            )
        )
    return times, accelerations


def wide_joint_center_acceleration_component_series(data, source_name):
    times = data.get("time_s") or []
    if len(times) < 2:
        raise ValueError(f"{source_name} needs at least two time samples.")

    components = {}
    for joint_name in JOINT_NAMES:
        components[f"{joint_name}_ax_mm_s2"] = finite_difference_values(times, data[f"{joint_name}_vx_mm_s"])
        components[f"{joint_name}_ay_mm_s2"] = finite_difference_values(times, data[f"{joint_name}_vy_mm_s"])
        components[f"{joint_name}_az_mm_s2"] = finite_difference_values(times, data[f"{joint_name}_vz_mm_s"])
    return times, components


def simulation_acceleration_component_series(frame_dir):
    kinematics_path = frame_dir / "kinematics.csv"
    if not kinematics_path.is_file():
        times, accelerations = simulation_acceleration_series(frame_dir)
        return times, {f"{joint_name}_acceleration_mm_s2": values for joint_name, values in zip(JOINT_NAMES, accelerations)}

    data = read_simulation_kinematics_csv(kinematics_path)
    times = data.get("time_s") or []
    direct_fields = {}
    if times and all(
        data.get(f"{joint_name}_{component}_mm_s2")
        for joint_name in JOINT_NAMES
        for component in ("ax", "ay", "az")
    ):
        for joint_name in JOINT_NAMES:
            for component in ("ax", "ay", "az"):
                direct_fields[f"{joint_name}_{component}_mm_s2"] = data[f"{joint_name}_{component}_mm_s2"]
        return times, direct_fields
    return wide_joint_center_acceleration_component_series(data, str(kinematics_path))


def theoretical_acceleration_component_series(output_dir):
    csv_path = output_dir / "theoretical_joint_centers.csv"
    data = read_wide_kinematics_csv(csv_path, normalize_time=False)
    return wide_joint_center_acceleration_component_series(data, str(csv_path))


def simulation_acceleration_series(frame_dir):
    import csv

    kinematics_path = frame_dir / "kinematics.csv"
    if kinematics_path.is_file():
        data = read_simulation_kinematics_csv(kinematics_path)
        direct_series = direct_joint_center_acceleration_series(data)
        if direct_series is not None:
            return direct_series
        return wide_joint_center_acceleration_series(data, str(kinematics_path))

    csv_path = frame_dir / "joint_acceleration.csv"
    times = []
    accelerations = [[] for _ in range(NUM_JOINTS)]
    with csv_path.open("r", encoding="utf-8", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            times.append(float(row["time_s"]))
            for index in range(NUM_JOINTS):
                mm_s2_key = f"J{index + 1}_mm_s2"
                m_s2_key = f"J{index + 1}_m_s2"
                legacy_key = f"J{index + 1}"
                if mm_s2_key in row:
                    value = float(row[mm_s2_key])
                elif m_s2_key in row:
                    value = float(row[m_s2_key]) * 1000.0
                else:
                    value = float(row.get(legacy_key, 0.0)) * 1000.0
                accelerations[index].append(value)
    if not times:
        raise ValueError(f"{csv_path} has no rows.")
    return times, accelerations


def generate_acceleration_comparison_plot(output_dir, frame_dir):
    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    simulation_csv = frame_dir / "kinematics.csv"
    if not simulation_csv.exists():
        simulation_csv = frame_dir / "joint_acceleration.csv"
    plot_path = output_dir / "theoretical_virtual_joint_acceleration_compare.png"
    if not theoretical_csv.exists() or not simulation_csv.exists():
        return False
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        theoretical_times, theoretical_accelerations = theoretical_acceleration_series(output_dir)
        simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)

        fig, axes = plt.subplots(2, 3, figsize=(13.5, 7.2), dpi=140, sharex=True)
        axes_list = axes.flatten()
        for index, axis in enumerate(axes_list):
            joint_name = JOINT_NAMES[index]
            axis.plot(
                theoretical_times,
                theoretical_accelerations[index],
                label="theory finite difference",
                **THEORY_STYLE,
            )
            axis.plot(
                simulation_times,
                simulation_accelerations[index],
                label="virtual simulation",
                **SIMULATION_STYLE,
            )
            axis.axhline(0.0, color="#444", linewidth=0.7, alpha=0.35)
            axis.set_title(joint_name, fontsize=11)
            axis.grid(True, alpha=0.25)
            if index % 3 == 0:
                axis.set_ylabel("mm/s^2")
            if index >= 3:
                axis.set_xlabel("Time (s)")
        handles, labels = axes_list[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False)
        fig.suptitle("FR5 theoretical vs virtual simulation joint-center acceleration", fontsize=14, y=0.98)
        fig.tight_layout(rect=(0, 0, 1, 0.93))

        tmp_path = output_dir / "theoretical_virtual_joint_acceleration_compare.tmp.png"
        fig.savefig(tmp_path)
        plt.close(fig)
        tmp_path.replace(plot_path)
        return True
    except Exception as exc:
        print(f"acceleration comparison plot generation failed: {exc}")
        return False


def nearest_time_index(times, target_time_s, fallback_index=0):
    if not times:
        return 0
    if isinstance(fallback_index, int) and 0 <= fallback_index < len(times):
        return fallback_index
    target = float(target_time_s)
    return min(range(len(times)), key=lambda index: abs(float(times[index]) - target))


def theory_check_target_rel_path(category, passed):
    category = normalize_theory_category(category)
    if passed:
        if category == "position":
            return Path("simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png")
        if category == "acceleration":
            return Path("J4_theoretical_virtual_joint_acceleration_compare.png")
        return Path("simulation_comparison/J4_joint_center_speed_compare.png")
    if category == "position":
        return Path("student_observation/joint_center_position_components_observation/J4_position_components_observation.png")
    if category == "acceleration":
        return Path("student_observation/J4_joint_center_acceleration_observation.png")
    return Path("student_observation/J4_joint_center_speed_observation.png")


def theory_check_axis_rel_paths(category, passed):
    category = normalize_theory_category(category)
    if category == "position":
        base_dir = (
            Path("simulation_comparison/joint_center_position_axis_compare")
            if passed
            else Path("student_observation/joint_center_position_axis_observation")
        )
        suffix = "compare" if passed else "observation"
        return {
            "x": base_dir / f"J4_x_position_{suffix}.png",
            "z": base_dir / f"J4_z_position_{suffix}.png",
        }
    if category == "velocity":
        base_dir = (
            Path("simulation_comparison/joint_center_velocity_axis_compare")
            if passed
            else Path("student_observation/joint_center_velocity_axis_observation")
        )
        suffix = "compare" if passed else "observation"
        return {
            "x": base_dir / f"J4_vx_velocity_{suffix}.png",
            "z": base_dir / f"J4_vz_velocity_{suffix}.png",
        }
    base_dir = (
        Path("simulation_comparison/joint_center_acceleration_axis_compare")
        if passed
        else Path("student_observation/joint_center_acceleration_axis_observation")
    )
    suffix = "compare" if passed else "observation"
    return {
        "x": base_dir / f"J4_ax_acceleration_{suffix}.png",
        "z": base_dir / f"J4_az_acceleration_{suffix}.png",
    }


def add_student_marker(axis, time_s, value, unit):
    axis.axvline(time_s, color="#555", linewidth=0.9, alpha=0.45, linestyle=":")
    axis.scatter([time_s], [value], color="#d62728", marker="x", s=90, zorder=6, label="student input")
    axis.annotate(
        f"student {value:.3f} {unit}".strip(),
        xy=(time_s, value),
        xytext=(12, 20),
        textcoords="offset points",
        fontsize=8,
        arrowprops={"arrowstyle": "->", "color": "#555", "linewidth": 0.8},
    )


def theory_challenge_condition_label(challenge):
    trigger_joint = challenge.get("triggerJoint", "joint")
    try:
        trigger_angle = float(challenge.get("triggerAngleDeg") or 0.0)
    except (TypeError, ValueError):
        trigger_angle = 0.0
    parts = [f"{trigger_joint}={trigger_angle:.3f} deg"]
    angles = challenge.get("jointAnglesDeg") or {}
    try:
        j3_angle = float(angles.get("J3"))
    except (AttributeError, TypeError, ValueError):
        j3_angle = None
    if trigger_joint == "J2" and j3_angle is not None and math.isfinite(j3_angle):
        parts.append(f"J3={j3_angle:.3f} deg")
    return ", ".join(parts)


def load_theory_check_plot_sources(job, output_dir, include_theory):
    if not CURRENT_JOB:
        raise RuntimeError("缺少虚拟仿真结果目录，无法重绘结果图。")
    frame_dir = CURRENT_JOB["frame_dir"]
    simulation_csv = frame_dir / "kinematics.csv"
    if not simulation_csv.is_file():
        raise RuntimeError("缺少虚拟仿真 kinematics.csv，无法重绘结果图。")

    theoretical = None
    if include_theory:
        theoretical_csv = output_dir / "theoretical_joint_centers.csv"
        if not theoretical_csv.is_file():
            raise RuntimeError("缺少理论 CSV，无法重绘完整对比图。")
        theoretical = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
        ensure_joint_angle_velocity_fields(theoretical)

    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    actual = read_wide_kinematics_csv(actual_csv, normalize_time=True) if actual_csv.is_file() else None
    if actual:
        ensure_joint_angle_velocity_fields(actual)

    simulation = read_simulation_kinematics_csv(simulation_csv)
    ensure_joint_angle_velocity_fields(simulation)
    smooth_window = int(job.get("smooth_window", DEFAULT_SMOOTH_WINDOW))
    return frame_dir, theoretical, actual, simulation, smooth_window


def plot_marked_position_graph(
    output_path,
    theoretical,
    actual,
    simulation,
    smooth_window,
    student_position_mm,
    challenge,
    include_theory,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    components = ("x", "y", "z")

    fig, axes = plt.subplots(3, 1, figsize=(10, 9), dpi=150, sharex=True)
    axes_list = list(axes)
    for axis, component in zip(axes_list, components):
        fieldname = f"J4_{component}_mm"
        if include_theory and theoretical:
            axis.plot(theoretical["time_s"], theoretical[fieldname], label=f"theory {component}", **THEORY_STYLE)
        axis.plot(simulation["time_s"], simulation[fieldname], label=f"virtual simulation {component}", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label=f"actual raw {component}", **ACTUAL_RAW_STYLE)
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                label=f"actual smooth {component}",
                **ACTUAL_SMOOTH_STYLE,
            )
        add_student_marker(axis, time_s, float(student_position_mm[component]), "mm")
        axis.set_ylabel(f"{component} mm")
        axis.grid(True, alpha=0.35)
        axis.legend(fontsize=8)
    axes_list[-1].set_xlabel("Time (s)")
    title_prefix = (
        "J4 Theory vs Virtual Simulation vs Actual Position Components"
        if include_theory and actual
        else "J4 Theory vs Virtual Simulation Position Components"
        if include_theory
        else "J4 Observation: Virtual Simulation vs Actual Position Components"
        if actual
        else "J4 Observation: Virtual Simulation Position Components"
    )
    fig.suptitle(
        f"{title_prefix} | student mark at "
        f"{theory_challenge_condition_label(challenge)}"
    )
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_speed_graph(
    output_path,
    theoretical,
    actual,
    simulation,
    smooth_window,
    student_value,
    challenge,
    include_theory,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fieldname = "J4_speed_mm_s"
    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 4.8), dpi=150)
    if include_theory and theoretical:
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    add_student_marker(axis, time_s, float(student_value), "mm/s")
    axis.set_title(
        f"J4 Joint Center Speed | student mark at "
        f"{theory_challenge_condition_label(challenge)}"
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 speed (mm/s)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=5 if actual and include_theory else 4 if actual else 3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_acceleration_graph(output_path, output_dir, frame_dir, student_value, challenge, include_theory):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 4.8), dpi=150)
    if include_theory:
        theoretical_times, theoretical_accelerations = theoretical_acceleration_series(output_dir)
        axis.plot(
            theoretical_times,
            theoretical_accelerations[THEORY_CHALLENGE_TARGET_JOINT - 1],
            label="theory",
            **THEORY_STYLE,
        )
    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)
    axis.plot(
        simulation_times,
        simulation_accelerations[THEORY_CHALLENGE_TARGET_JOINT - 1],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    add_student_marker(axis, time_s, float(student_value), "mm/s^2")
    axis.set_title(
        f"J4 Joint Center Acceleration | student mark at "
        f"{theory_challenge_condition_label(challenge)}"
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 acceleration (mm/s^2)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_single_axis_graph(
    output_path,
    theoretical,
    actual,
    simulation,
    smooth_window,
    fieldname,
    student_value,
    challenge,
    include_theory,
    title,
    ylabel,
    unit,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 5.8), dpi=150)
    if include_theory and theoretical and fieldname in theoretical:
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual and fieldname in actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(
            actual["time_s"],
            smooth_series(actual[fieldname], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    add_student_marker(axis, time_s, float(student_value), unit)
    axis.set_title(f"{title} | student mark at {theory_challenge_condition_label(challenge)}")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=5 if actual and include_theory else 4 if actual else 3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def plot_marked_acceleration_axis_graph(
    output_path,
    output_dir,
    frame_dir,
    fieldname,
    student_value,
    challenge,
    include_theory,
    title,
    ylabel,
):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    time_s = float(challenge["timeS"])
    fig, axis = plt.subplots(figsize=(10, 5.8), dpi=150)
    if include_theory:
        theoretical_times, theoretical_components = theoretical_acceleration_component_series(output_dir)
        if fieldname in theoretical_components:
            axis.plot(theoretical_times, theoretical_components[fieldname], label="theory", **THEORY_STYLE)
    simulation_times, simulation_components = simulation_acceleration_component_series(frame_dir)
    if fieldname not in simulation_components:
        raise ValueError(f"{fieldname} is not available for simulation acceleration.")
    axis.plot(simulation_times, simulation_components[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    add_student_marker(axis, time_s, float(student_value), "mm/s^2")
    axis.set_title(f"{title} | student mark at {theory_challenge_condition_label(challenge)}")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if include_theory else 2, fontsize=8)
    fig.tight_layout()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp.png")
    fig.savefig(tmp_path)
    plt.close(fig)
    tmp_path.replace(output_path)


def generate_theory_check_marked_artifact(job, category, challenge, result):
    category = normalize_theory_category(category)
    if isinstance(challenge.get("expectedComponents"), dict) or isinstance(result.get("studentComponents"), dict):
        student_components = result.get("studentComponents")
        if not isinstance(student_components, dict):
            student_components = result.get("studentPositionMm")
        if not isinstance(student_components, dict):
            return None

        passed = bool(result.get("passed"))
        output_dir = discover_kinematics_output_dir(job)
        if not output_dir:
            return None

        if passed:
            generate_simulation_comparison_artifacts(job)
        else:
            generate_student_observation_artifacts(job)

        frame_dir, theoretical, actual, simulation, smooth_window = load_theory_check_plot_sources(
            job,
            output_dir,
            include_theory=passed,
        )

        rel_paths = theory_check_axis_rel_paths(category, passed)
        artifacts = []
        if category == "position":
            axis_configs = {
                "x": ("J4_x_mm", "J4 X Position Component", "J4 x (mm)", "mm"),
                "z": ("J4_z_mm", "J4 Z Position Component", "J4 z (mm)", "mm"),
            }
        elif category == "velocity":
            axis_configs = {
                "x": ("J4_vx_mm_s", "J4 X Velocity Component", "J4 vx (mm/s)", "mm/s"),
                "z": ("J4_vz_mm_s", "J4 Z Velocity Component", "J4 vz (mm/s)", "mm/s"),
            }
        else:
            axis_configs = {
                "x": ("J4_ax_mm_s2", "J4 X Acceleration Component", "J4 ax (mm/s^2)", "mm/s^2"),
                "z": ("J4_az_mm_s2", "J4 Z Acceleration Component", "J4 az (mm/s^2)", "mm/s^2"),
            }

        for component in ("x", "z"):
            if component not in student_components:
                continue
            rel_path = rel_paths[component]
            output_path = output_dir / rel_path
            fieldname, title, ylabel, unit = axis_configs[component]
            if category == "acceleration":
                plot_marked_acceleration_axis_graph(
                    output_path,
                    output_dir,
                    frame_dir,
                    fieldname,
                    student_components[component],
                    challenge,
                    include_theory=passed,
                    title=title,
                    ylabel=ylabel,
                )
            else:
                plot_marked_single_axis_graph(
                    output_path,
                    theoretical,
                    actual,
                    simulation,
                    smooth_window,
                    fieldname,
                    student_components[component],
                    challenge,
                    include_theory=passed,
                    title=title,
                    ylabel=ylabel,
                    unit=unit,
                )
            artifacts.append(
                {
                    "name": rel_path.as_posix(),
                    "url": kinematics_file_url(job["id"], rel_path, output_path),
                    "category": category,
                    "component": component,
                    "passed": passed,
                }
            )
        return artifacts or None

    passed = bool(result.get("passed"))
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return None

    rel_path = theory_check_target_rel_path(category, passed)
    output_path = output_dir / rel_path

    if passed:
        if category in {"position", "velocity"}:
            generate_simulation_comparison_artifacts(job)
        elif CURRENT_JOB:
            generate_acceleration_comparison_plot(output_dir, CURRENT_JOB["frame_dir"])
            plot_j4_center_acceleration_compare(
                output_dir / "J4_theoretical_virtual_joint_acceleration_compare.png",
                output_dir,
                CURRENT_JOB["frame_dir"],
            )
    else:
        generate_student_observation_artifacts(job)

    frame_dir, theoretical, actual, simulation, smooth_window = load_theory_check_plot_sources(
        job,
        output_dir,
        include_theory=passed,
    )

    if category == "position":
        student_position_mm = result.get("studentPositionMm")
        if not isinstance(student_position_mm, dict):
            return None
        plot_marked_position_graph(
            output_path,
            theoretical,
            actual,
            simulation,
            smooth_window,
            student_position_mm,
            challenge,
            include_theory=passed,
        )
    elif category == "acceleration":
        student_value = result.get("studentValue")
        if student_value is None:
            return None
        plot_marked_acceleration_graph(
            output_path,
            output_dir,
            frame_dir,
            student_value,
            challenge,
            include_theory=passed,
        )
    else:
        student_value = result.get("studentValue")
        if student_value is None:
            student_value = result.get("studentSpeedMmS")
        if student_value is None:
            return None
        plot_marked_speed_graph(
            output_path,
            theoretical,
            actual,
            simulation,
            smooth_window,
            student_value,
            challenge,
            include_theory=passed,
        )

    return {
        "name": rel_path.as_posix(),
        "url": kinematics_file_url(job["id"], rel_path, output_path),
        "category": category,
        "passed": passed,
    }


def reapply_passed_theory_check_markers(job):
    _, checks, _ = ensure_theory_state(job)
    for category in THEORY_CATEGORIES:
        result = checks.get(category)
        if not isinstance(result, dict) or not result.get("passed"):
            continue
        challenge = result.get("challenge")
        if not isinstance(challenge, dict):
            continue
        output_dir = discover_kinematics_output_dir(job)
        if not output_dir:
            continue
        marked_items = result.get("markedArtifacts")
        if not isinstance(marked_items, list):
            marked_item = result.get("markedArtifact")
            marked_items = [marked_item] if isinstance(marked_item, dict) else []
        markers_current = True
        if not marked_items:
            markers_current = False
        for item in marked_items:
            rel_name = item.get("name") if isinstance(item, dict) else None
            if not rel_name:
                markers_current = False
                break
            path = output_dir / rel_name
            expected_token = None
            url = item.get("url") if isinstance(item, dict) else None
            if isinstance(url, str) and "?v=" in url:
                expected_token = url.rsplit("?v=", 1)[-1]
            try:
                stat = path.stat()
            except OSError:
                markers_current = False
                break
            current_token = f"{stat.st_mtime_ns:x}-{stat.st_size:x}"
            if expected_token and current_token != expected_token:
                markers_current = False
                break
        if markers_current:
            continue
        try:
            marked_artifact = generate_theory_check_marked_artifact(job, category, challenge, result)
            if isinstance(marked_artifact, list):
                result["markedArtifacts"] = marked_artifact
                result["markedArtifact"] = marked_artifact[0] if marked_artifact else None
            elif marked_artifact:
                result["markedArtifact"] = marked_artifact
                result.pop("markedArtifacts", None)
            checks[category] = result
            job["theory_checks"] = checks
            if category == "velocity":
                job["theory_check"] = result
        except Exception as exc:
            job["theory_mark_error"] = str(exc)
            print(f"theory check mark reapply failed: {exc}")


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
        f"{JOB_ROOT}:{JOB_ROOT}",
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
        if marker in cmdline and (root_text in cmdline or str(JOB_ROOT) in cmdline):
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
    if CURRENT_SYNC_JOB and CURRENT_SYNC_JOB.get("running"):
        phase = CURRENT_SYNC_JOB.get("phase")
        if phase in {"queued", "move_to_start", "start_kinematics_waiting", "start_chrono"}:
            return {
                "running": True,
                "jobId": CURRENT_SYNC_JOB["id"],
                "returnCode": None,
                "startedAt": CURRENT_SYNC_JOB["started_at"],
                "latestFrame": False,
                "latestFrameUrl": None,
                "syncPhase": phase,
                "state": {"sync_phase": phase},
            }

    if not CURRENT_JOB:
        restore_latest_completed_context()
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
    acceleration_csv_path = frame_dir / "joint_acceleration.csv"
    kinematics_csv_path = frame_dir / "kinematics.csv"
    velocity_plot_path = frame_dir / "joint_velocity.png"
    acceleration_plot_path = frame_dir / "joint_acceleration.png"
    return_code = process.poll()
    if return_code is not None and velocity_csv_path.exists() and not velocity_plot_path.exists():
        generate_velocity_plot(frame_dir)
    if return_code is not None and acceleration_csv_path.exists() and not acceleration_plot_path.exists():
        generate_acceleration_plot(frame_dir)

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
        "accelerationPlot": acceleration_plot_path.exists(),
        "accelerationPlotUrl": f"/api/acceleration_plot/{CURRENT_JOB['id']}?t={time.time():.6f}"
        if acceleration_plot_path.exists()
        else None,
        "accelerationCsv": acceleration_csv_path.exists(),
        "accelerationCsvUrl": f"/api/acceleration_csv/{CURRENT_JOB['id']}"
        if acceleration_csv_path.exists()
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


def kinematics_file_url(job_id, rel_path, file_path=None):
    url = f"/api/kinematics/artifact/{job_id}/{quote(rel_path.as_posix())}"
    if file_path:
        try:
            stat = Path(file_path).stat()
            url = f"{url}?v={stat.st_mtime_ns:x}-{stat.st_size:x}"
        except OSError:
            pass
    return url


def run_time_from_output_dir(output_dir):
    parts = output_dir.name.rsplit("_", 2)
    if len(parts) < 3:
        return output_dir.name
    date_part, time_part = parts[-2], parts[-1]
    if len(date_part) == 8 and len(time_part) == 6 and date_part.isdigit() and time_part.isdigit():
        return f"{date_part[:4]}-{date_part[4:6]}-{date_part[6:8]} {time_part[:2]}:{time_part[2:4]}:{time_part[4:6]}"
    return output_dir.name


def metadata_value(metadata_text, label, default=None):
    prefix = f"{label}:"
    for line in metadata_text.splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip()
    return default


def metadata_float(metadata_text, label, default):
    value = metadata_value(metadata_text, label)
    if value in (None, "", "(无)"):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def output_dir_needs_joint_center_migration(output_dir):
    metadata_path = output_dir / "metadata.txt"
    for csv_path in (
        output_dir / "theoretical_joint_centers.csv",
        output_dir / "actual_joint_centers_and_velocities.csv",
    ):
        if kinematics_csv_uses_legacy_joint_centers(csv_path):
            return True
    if not metadata_path.is_file():
        return False
    metadata_text = metadata_path.read_text(encoding="utf-8", errors="replace")
    if KINEMATICS_MODEL_METADATA_MARKER in metadata_text:
        return False
    return any(marker in metadata_text for marker in LEGACY_KINEMATICS_MODEL_MARKERS)


def kinematics_csv_uses_legacy_joint_centers(path):
    import csv

    if not path.is_file() or calculate_chrono_cad_joint_centers is None:
        return False
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            row = next(reader, None)
        if not row:
            return False
        joint_angles = [float(row[f"q{index}_deg"]) for index in range(1, NUM_JOINTS + 1)]
        expected = calculate_chrono_cad_joint_centers(joint_angles)
        for joint_name in JOINT_NAMES:
            for component, value_index in (("x", 0), ("y", 1), ("z", 2)):
                fieldname = f"{joint_name}_{component}_mm"
                if fieldname not in row:
                    return False
                if abs(float(row[fieldname]) - expected[joint_name][value_index]) > 1e-3:
                    return True
        return False
    except Exception:
        return False


def load_actual_joint_angle_samples(path):
    import csv

    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    samples = []
    for row in rows:
        samples.append(
            (
                float(row["time_s"]),
                [float(row[f"j{index}_deg"]) for index in range(1, NUM_JOINTS + 1)],
            )
        )
    return samples


def calculate_joint_angle_velocity_samples(samples):
    velocity_samples = []
    previous_time = None
    previous_angles = None
    for current_time, joint_angles in samples:
        if previous_time is None or previous_angles is None:
            velocities = [0.0] * NUM_JOINTS
        else:
            dt = float(current_time) - float(previous_time)
            if dt <= 0:
                velocities = [0.0] * NUM_JOINTS
            else:
                velocities = [
                    (float(joint_angles[index]) - float(previous_angles[index])) / dt
                    for index in range(NUM_JOINTS)
                ]
        velocity_samples.append((current_time, velocities))
        previous_time = current_time
        previous_angles = joint_angles
    return velocity_samples


def calculate_center_velocity_rows_from_samples(samples, center_rows):
    velocity_rows = []
    previous_time = None
    previous_centers = None
    for row_index, (current_time, _joint_angles) in enumerate(samples):
        current_centers = center_rows[row_index]
        row = {}
        if previous_time is None or previous_centers is None:
            row = {joint_name: (0.0, 0.0, 0.0) for joint_name in JOINT_NAMES}
        else:
            dt = float(current_time) - float(previous_time)
            for joint_name in JOINT_NAMES:
                if dt <= 0:
                    row[joint_name] = (0.0, 0.0, 0.0)
                else:
                    current_center = current_centers[joint_name]
                    previous_center = previous_centers[joint_name]
                    row[joint_name] = (
                        (current_center[0] - previous_center[0]) / dt,
                        (current_center[1] - previous_center[1]) / dt,
                        (current_center[2] - previous_center[2]) / dt,
                    )
        velocity_rows.append(row)
        previous_time = current_time
        previous_centers = current_centers
    return velocity_rows


def calculate_speed_rows_from_velocity_rows(velocity_rows):
    return [
        {
            joint_name: vector_norm(velocity_row[joint_name])
            for joint_name in JOINT_NAMES
        }
        for velocity_row in velocity_rows
    ]


def calculate_absolute_omega_rows_from_samples(samples, angle_velocity_samples):
    rows = []
    for row_index, (_current_time, joint_angles) in enumerate(samples):
        axes = calculate_fallback_joint_axes(joint_angles)
        omega = [0.0, 0.0, 0.0]
        row = {}
        for joint_name, joint_velocity_deg_s in zip(JOINT_NAMES, angle_velocity_samples[row_index][1]):
            joint_velocity_rad_s = float(joint_velocity_deg_s) * math.pi / 180.0
            axis = axes[joint_name]
            omega[0] += axis[0] * joint_velocity_rad_s
            omega[1] += axis[1] * joint_velocity_rad_s
            omega[2] += axis[2] * joint_velocity_rad_s
            row[joint_name] = (
                omega[0],
                omega[1],
                omega[2],
                vector_norm(omega),
            )
        rows.append(row)
    return rows


def write_actual_joint_angle_velocity_csv(path, angle_velocity_samples):
    import csv

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", *[f"j{index}_deg_s" for index in range(1, NUM_JOINTS + 1)]])
        for current_time, velocities in angle_velocity_samples:
            writer.writerow([f"{current_time:.6f}", *[f"{value:.6f}" for value in velocities]])


def write_actual_kinematics_csv(
    path,
    samples,
    angle_velocity_samples,
    center_rows,
    center_velocity_rows,
    center_speed_rows,
):
    import csv

    omega_rows = calculate_absolute_omega_rows_from_samples(samples, angle_velocity_samples)
    fieldnames = ["time_s"]
    fieldnames.extend(f"q{index}_deg" for index in range(1, NUM_JOINTS + 1))
    fieldnames.extend(f"q{index}_deg_s" for index in range(1, NUM_JOINTS + 1))
    for joint_name in JOINT_NAMES:
        fieldnames.extend([f"{joint_name}_x_mm", f"{joint_name}_y_mm", f"{joint_name}_z_mm"])
    for joint_name in JOINT_NAMES:
        fieldnames.extend([f"{joint_name}_vx_mm_s", f"{joint_name}_vy_mm_s", f"{joint_name}_vz_mm_s"])
    for joint_name in JOINT_NAMES:
        fieldnames.append(f"{joint_name}_speed_mm_s")
    for joint_name in JOINT_NAMES:
        fieldnames.extend(
            [
                f"{joint_name}_absolute_omega_x_rad_s",
                f"{joint_name}_absolute_omega_y_rad_s",
                f"{joint_name}_absolute_omega_z_rad_s",
                f"{joint_name}_absolute_omega_norm_rad_s",
            ]
        )

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row_index, (current_time, joint_angles) in enumerate(samples):
            row = {"time_s": f"{current_time:.6f}"}
            for joint_index, value in enumerate(joint_angles, start=1):
                row[f"q{joint_index}_deg"] = f"{value:.6f}"
            for joint_index, value in enumerate(angle_velocity_samples[row_index][1], start=1):
                row[f"q{joint_index}_deg_s"] = f"{value:.6f}"
            for joint_name in JOINT_NAMES:
                x_value, y_value, z_value = center_rows[row_index][joint_name]
                row[f"{joint_name}_x_mm"] = f"{x_value:.6f}"
                row[f"{joint_name}_y_mm"] = f"{y_value:.6f}"
                row[f"{joint_name}_z_mm"] = f"{z_value:.6f}"
            for joint_name in JOINT_NAMES:
                vx_value, vy_value, vz_value = center_velocity_rows[row_index][joint_name]
                row[f"{joint_name}_vx_mm_s"] = f"{vx_value:.6f}"
                row[f"{joint_name}_vy_mm_s"] = f"{vy_value:.6f}"
                row[f"{joint_name}_vz_mm_s"] = f"{vz_value:.6f}"
            for joint_name in JOINT_NAMES:
                row[f"{joint_name}_speed_mm_s"] = f"{center_speed_rows[row_index][joint_name]:.6f}"
            for joint_name in JOINT_NAMES:
                omega_x, omega_y, omega_z, omega_norm = omega_rows[row_index][joint_name]
                row[f"{joint_name}_absolute_omega_x_rad_s"] = f"{omega_x:.9f}"
                row[f"{joint_name}_absolute_omega_y_rad_s"] = f"{omega_y:.9f}"
                row[f"{joint_name}_absolute_omega_z_rad_s"] = f"{omega_z:.9f}"
                row[f"{joint_name}_absolute_omega_norm_rad_s"] = f"{omega_norm:.9f}"
            writer.writerow(row)


def write_actual_live_speed_summary(output_dir, samples, center_speed_rows):
    if not samples or not center_speed_rows:
        return
    last_time, _ = samples[-1]
    values = [center_speed_rows[-1][joint_name] for joint_name in JOINT_NAMES]
    payload = {
        "timeS": float(last_time),
        "actualMmS": values,
        "model": KINEMATICS_MODEL_METADATA_MARKER,
    }
    (output_dir / "actual_live_speed.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def rewrite_metadata_for_joint_center_migration(metadata_path, original_text, actual_rebuilt):
    lines = []
    replaced_model_line = False
    source_lines = original_text.splitlines()
    if "模型迁移" in source_lines:
        source_lines = source_lines[:source_lines.index("模型迁移")]
        while source_lines and source_lines[-1] == "":
            source_lines.pop()
    for line in source_lines:
        if line.startswith("运动学模型:"):
            lines.append(
                "运动学模型: calculate_fr5_joint_centers_chrono_cad.py 已确认关节中心模型；"
                "关节中心采用旋转轴与连杆中心线交点，J3 符号约定与 Chrono web-control 保持一致。"
            )
            replaced_model_line = True
        else:
            lines.append(line)
    if not replaced_model_line:
        lines.extend(
            [
                "",
                "运动学模型: calculate_fr5_joint_centers_chrono_cad.py 已确认关节中心模型；"
                "关节中心采用旋转轴与连杆中心线交点，J3 符号约定与 Chrono web-control 保持一致。",
            ]
        )
    lines.extend(
        [
            "",
            "模型迁移",
            f"迁移时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            "迁移说明: 已从旧 cad_face_probe 关节中心切换为已确认关节中心模型。",
            "迁移输出: theoretical_joint_centers.csv 已按同目录 trajectory.txt 重算。",
            "迁移输出: actual_joint_centers_and_velocities.csv 已按同目录 actual_joint_angles.csv 重算。"
            if actual_rebuilt
            else "迁移输出: 未发现有效 actual_joint_angles.csv，未重算实际关节中心 CSV。",
        ]
    )
    metadata_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def reset_theory_state_after_model_migration(job):
    job["theory_unlocked"] = False
    job["theory_check"] = None
    job["theory_challenge"] = None
    job["theory_unlocks"] = {category: False for category in THEORY_CATEGORIES}
    job["theory_checks"] = {category: None for category in THEORY_CATEGORIES}
    job["theory_challenges"] = {category: None for category in THEORY_CATEGORIES}


def migrate_kinematics_output_to_current_joint_centers(job, output_dir):
    if not output_dir_needs_joint_center_migration(output_dir):
        return False
    if not all(
        item is not None
        for item in (
            read_calibrated_trajectory,
            calculate_chrono_cad_joint_centers,
            calculate_calibrated_velocity_rows,
            calculate_calibrated_speed_rows,
            write_calibrated_trajectory_csv,
            save_calibrated_speed_plot,
            save_calibrated_velocity_component_plots,
        )
    ):
        raise RuntimeError("缺少已确认关节中心计算函数，无法迁移旧结果目录。")

    metadata_path = output_dir / "metadata.txt"
    original_metadata = metadata_path.read_text(encoding="utf-8", errors="replace")
    trajectory_path = output_dir / "trajectory.txt"
    if not trajectory_path.is_file():
        return False

    trajectory = read_calibrated_trajectory(trajectory_path)
    center_rows = [calculate_chrono_cad_joint_centers(joint_angles) for joint_angles in trajectory]
    velocity_rows = calculate_calibrated_velocity_rows(center_rows, 0.008)
    speed_rows = calculate_calibrated_speed_rows(velocity_rows)
    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    write_calibrated_trajectory_csv(
        theoretical_csv,
        trajectory,
        center_rows,
        velocity_rows,
        speed_rows,
        0.008,
    )
    save_calibrated_speed_plot(output_dir / "theoretical_joint_center_speeds.png", speed_rows, 0.008)
    save_calibrated_velocity_component_plots(
        output_dir / "theoretical_joint_center_velocity_components",
        velocity_rows,
        0.008,
    )

    actual_rebuilt = False
    actual_joint_csv = output_dir / "actual_joint_angles.csv"
    if actual_joint_csv.is_file():
        samples = load_actual_joint_angle_samples(actual_joint_csv)
        if samples:
            angle_velocity_samples = calculate_joint_angle_velocity_samples(samples)
            actual_center_rows = [
                calculate_chrono_cad_joint_centers(joint_angles)
                for _current_time, joint_angles in samples
            ]
            actual_velocity_rows = calculate_center_velocity_rows_from_samples(samples, actual_center_rows)
            actual_speed_rows = calculate_speed_rows_from_velocity_rows(actual_velocity_rows)
            write_actual_joint_angle_velocity_csv(
                output_dir / "actual_joint_angle_velocities.csv",
                angle_velocity_samples,
            )
            write_actual_kinematics_csv(
                output_dir / "actual_joint_centers_and_velocities.csv",
                samples,
                angle_velocity_samples,
                actual_center_rows,
                actual_velocity_rows,
                actual_speed_rows,
            )
            write_actual_live_speed_summary(output_dir, samples, actual_speed_rows)
            actual_rebuilt = True

    rewrite_metadata_for_joint_center_migration(metadata_path, original_metadata, actual_rebuilt)
    reset_theory_state_after_model_migration(job)
    return True


def latest_kinematics_output_dir():
    if not KINEMATICS_OUTPUT_ROOT.exists():
        return None
    candidates = [
        path
        for path in KINEMATICS_OUTPUT_ROOT.iterdir()
        if path.is_dir() and (path / "theoretical_joint_centers.csv").is_file()
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda path: (path / "theoretical_joint_centers.csv").stat().st_mtime_ns)


def latest_completed_frame_dir():
    if not JOB_ROOT.exists():
        return None
    candidates = [
        path
        for path in JOB_ROOT.iterdir()
        if path.is_dir() and (path / "kinematics.csv").is_file()
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda path: (path / "kinematics.csv").stat().st_mtime_ns)


def restore_latest_completed_context():
    global CURRENT_JOB, CURRENT_KINEMATICS_JOB
    if CURRENT_KINEMATICS_JOB:
        return True

    output_dir = latest_kinematics_output_dir()
    if not output_dir:
        return False

    frame_dir = latest_completed_frame_dir()
    output_mtime = (output_dir / "theoretical_joint_centers.csv").stat().st_mtime
    experiment_prefix = output_dir.name.rsplit("_", 2)[0]
    restored_id = f"restored_{output_dir.name}"
    metadata_path = output_dir / "metadata.txt"
    restored_return_code = 0
    if metadata_path.exists():
        metadata_text = metadata_path.read_text(encoding="utf-8", errors="replace")[-12000:]
        failure_markers = (
            "运动/采集错误: Traceback",
            "实机运动或采集过程中出现错误",
            "伺服位置控制开始失败",
            "实机预检失败",
        )
        if any(marker in metadata_text for marker in failure_markers):
            restored_return_code = 1

    if frame_dir and not CURRENT_JOB:
        CURRENT_JOB = {
            "id": frame_dir.name,
            "process": CompletedProcessProxy(0),
            "frame_dir": frame_dir,
            "log_path": frame_dir / "chrono.log",
            "started_at": (frame_dir / "kinematics.csv").stat().st_mtime,
            "command": [],
            "log_file": None,
        }

    CURRENT_KINEMATICS_JOB = {
        "id": restored_id,
        "process": CompletedProcessProxy(restored_return_code),
        "started_at": output_mtime,
        "command": [],
        "experiment_prefix": experiment_prefix,
        "log_path": metadata_path,
        "log_file": None,
        "output_dir": output_dir,
        "smooth_window": DEFAULT_SMOOTH_WINDOW,
        "theory_unlocked": False,
        "theory_check": None,
        "theory_challenge": None,
        "theory_unlocks": {category: False for category in THEORY_CATEGORIES},
        "theory_checks": {category: None for category in THEORY_CATEGORIES},
        "theory_challenges": {category: None for category in THEORY_CATEGORIES},
    }
    try:
        migrate_kinematics_output_to_current_joint_centers(CURRENT_KINEMATICS_JOB, output_dir)
    except Exception as exc:
        CURRENT_KINEMATICS_JOB["joint_center_migration_error"] = str(exc)
        print(f"joint-center migration failed: {exc}")
    return True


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


def normalize_theory_category(value):
    category = str(value or "velocity").strip().lower()
    return category if category in THEORY_CATEGORIES else "velocity"


def ensure_theory_state(job):
    legacy_unlocked = bool(job.get("theory_unlocked"))
    unlocks = job.get("theory_unlocks")
    if not isinstance(unlocks, dict):
        unlocks = {category: legacy_unlocked for category in THEORY_CATEGORIES}
    else:
        unlocks = {
            category: bool(unlocks.get(category, legacy_unlocked and category == "velocity"))
            for category in THEORY_CATEGORIES
        }

    checks = job.get("theory_checks")
    if not isinstance(checks, dict):
        checks = {category: None for category in THEORY_CATEGORIES}
        if job.get("theory_check"):
            checks["velocity"] = job.get("theory_check")
    else:
        checks = {category: checks.get(category) for category in THEORY_CATEGORIES}

    challenges = job.get("theory_challenges")
    if not isinstance(challenges, dict):
        challenges = {category: None for category in THEORY_CATEGORIES}
        if job.get("theory_challenge"):
            challenges["velocity"] = job.get("theory_challenge")
    else:
        challenges = {category: challenges.get(category) for category in THEORY_CATEGORIES}

    job["theory_unlocks"] = unlocks
    job["theory_checks"] = checks
    job["theory_challenges"] = challenges
    job["theory_unlocked"] = all(unlocks.values())
    job["theory_check"] = checks.get("velocity")
    job["theory_challenge"] = challenges.get("velocity")
    return unlocks, checks, challenges


def all_theory_unlocked(job):
    unlocks, _, _ = ensure_theory_state(job)
    return all(unlocks.values())


def theory_category_unlocked(job, category):
    unlocks, _, _ = ensure_theory_state(job)
    return bool(unlocks.get(normalize_theory_category(category)))


def theory_tolerance(category, expected_value):
    category = normalize_theory_category(category)
    expected_abs = abs(float(expected_value))
    if category == "position":
        return max(1.0, expected_abs * 0.02)
    if category == "acceleration":
        return max(20.0, expected_abs * 0.05)
    return max(2.0, expected_abs * 0.05)


def theory_valid_time_indices(times):
    duration = max(times) if times else 0.0
    margin = min(THEORY_CHALLENGE_EDGE_MARGIN_S, max(0.0, duration * 0.10))
    if duration > margin * 2:
        return [
            index for index, value in enumerate(times)
            if margin <= value <= duration - margin
        ]
    return list(range(len(times)))


def dominant_joint_index_at_row(data, row_index):
    velocity_candidates = []
    range_candidates = []
    angle_candidates = []
    for joint_index in range(1, NUM_JOINTS + 1):
        velocity_values = data.get(f"q{joint_index}_deg_s") or []
        velocity = abs(velocity_values[row_index]) if row_index < len(velocity_values) else 0.0
        velocity_candidates.append((velocity, joint_index))

        angle_values = data.get(f"q{joint_index}_deg") or []
        angle_range = max(angle_values) - min(angle_values) if angle_values else 0.0
        range_candidates.append((abs(angle_range), joint_index))
        angle = abs(angle_values[row_index]) if row_index < len(angle_values) else 0.0
        angle_candidates.append((angle, joint_index))

    velocity, joint_index = max(velocity_candidates, key=lambda item: item[0])
    if velocity > 1e-9:
        return joint_index
    angle_range, joint_index = max(range_candidates, key=lambda item: item[0])
    if angle_range > 1e-9:
        return joint_index
    _, joint_index = max(angle_candidates, key=lambda item: item[0])
    return joint_index


def normalized_abs_angle_deg(angle_deg):
    try:
        angle = float(angle_deg)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(angle):
        return None
    return abs(((angle + 180.0) % 360.0) - 180.0)


def special_angle_distance_deg(angle_deg, include_zero=False):
    normalized = normalized_abs_angle_deg(angle_deg)
    if normalized is None:
        return float("inf")
    candidates = THEORY_CHALLENGE_SPECIAL_ANGLES_DEG
    if include_zero:
        candidates = (0.0,) + candidates
    return min(abs(normalized - special_angle) for special_angle in candidates)


def theory_trigger_angle_info(data, row_index, include_zero=False):
    joint_index = dominant_joint_index_at_row(data, row_index)
    angle_values = data.get(f"q{joint_index}_deg") or []
    angle_deg = angle_values[row_index] if row_index < len(angle_values) else None
    distance_deg = special_angle_distance_deg(angle_deg, include_zero=include_zero)
    return {
        "jointIndex": joint_index,
        "angleDeg": angle_deg,
        "specialAngleDistanceDeg": distance_deg,
        "isSpecialAngle": distance_deg <= THEORY_CHALLENGE_SPECIAL_ANGLE_TOLERANCE_DEG,
    }


def select_special_angle_challenge_candidate(data, candidates, include_zero=False):
    candidates = list(candidates)
    if not candidates:
        return None

    peak_value = max((abs(value) for value, _ in candidates), default=0.0)
    minimum_value = peak_value * THEORY_CHALLENGE_MIN_PEAK_RATIO if peak_value > 1e-9 else 0.0
    eligible = [
        (value, index)
        for value, index in candidates
        if abs(value) >= minimum_value
    ] or candidates

    def sort_key(item):
        value, index = item
        info = theory_trigger_angle_info(data, index, include_zero=include_zero)
        special_rank = 0 if info["isSpecialAngle"] else 1
        return (
            special_rank,
            info["specialAngleDistanceDeg"],
            -abs(value),
            index,
        )

    return min(eligible, key=sort_key)


def public_theory_challenge(challenge):
    if not challenge:
        return None
    category = normalize_theory_category(challenge.get("category"))
    meta = THEORY_CATEGORY_META[category]
    return {
        "id": challenge["id"],
        "category": category,
        "categoryLabel": meta["label"],
        "joint": challenge["joint"],
        "jointIndex": challenge["jointIndex"],
        "timeS": challenge["timeS"],
        "triggerJoint": challenge.get("triggerJoint"),
        "triggerAngleDeg": challenge.get("triggerAngleDeg"),
        "valueLabel": challenge.get("valueLabel", meta["valueLabel"]),
        "inputLabel": challenge.get("inputLabel", meta["inputLabel"]),
        "unit": challenge.get("unit", meta["unit"]),
        "targetComponent": challenge.get("targetComponent"),
        "targetComponents": challenge.get("targetComponents"),
        "formulaTitle": challenge.get("formulaTitle"),
        "formulaText": challenge.get("formulaText"),
        "jointAnglesDeg": challenge.get("jointAnglesDeg"),
        "jointAngularVelocitiesDegS": challenge.get("jointAngularVelocitiesDegS"),
        "jointAngularVelocitiesRadS": challenge.get("jointAngularVelocitiesRadS"),
        "jointCentersMm": challenge.get("jointCentersMm"),
        "jointAxes": challenge.get("jointAxes"),
        "positionVectorsToTargetMm": challenge.get("positionVectorsToTargetMm"),
        "simplifiedContributions": challenge.get("simplifiedContributions"),
        "armLengthReferenceMm": challenge.get("armLengthReferenceMm"),
        "tolerancePolicy": challenge.get("tolerancePolicy", meta["tolerancePolicy"]),
        "selectionNote": challenge.get("selectionNote", "题目自动避开实验起止边界附近时间点。"),
    }


def generate_theory_challenge(job, category="velocity"):
    category = normalize_theory_category(category)
    meta = THEORY_CATEGORY_META[category]
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return None

    theoretical_csv = output_dir / "theoretical_joint_centers.csv"
    if not theoretical_csv.is_file():
        return None

    source_mtime_ns = theoretical_csv.stat().st_mtime_ns
    _, _, challenges = ensure_theory_state(job)
    existing = challenges.get(category)
    if (
        existing
        and existing.get("sourceMtimeNs") == source_mtime_ns
        and existing.get("category") == category
        and existing.get("schemaVersion") == THEORY_CHALLENGE_SCHEMA_VERSION
        and isinstance(existing.get("expectedComponents"), dict)
    ):
        return existing

    data = read_wide_kinematics_csv(theoretical_csv, normalize_time=False)
    ensure_joint_angle_velocity_fields(data)
    times = data.get("time_s") or []
    if not times:
        return None

    valid_time_indices = theory_valid_time_indices(times)
    if not valid_time_indices:
        return None

    target_joint_index = THEORY_CHALLENGE_TARGET_JOINT
    target_joint_name = f"J{target_joint_index}"
    target_fieldname = None
    target_component = None
    target_components = ("x", "z")
    expected_components = None
    threshold = None
    target_peak = None
    selection = f"{category}_at_angle"

    if category == "position":
        component_values = {}
        for component in ("x", "y", "z"):
            fieldname = f"{target_joint_name}_{component}_mm"
            values = data.get(fieldname)
            if not values:
                return None
            component_values[component] = values
        reference_index = valid_time_indices[0]
        reference_center = (
            component_values["x"][reference_index],
            component_values["y"][reference_index],
            component_values["z"][reference_index],
        )
        if not component_values:
            return None
        position_candidates = [
            (
                vector_norm(
                    (
                        component_values["x"][index] - reference_center[0],
                        component_values["y"][index] - reference_center[1],
                        component_values["z"][index] - reference_center[2],
                    )
                ),
                index,
            )
            for index in valid_time_indices
        ]
        position_peak = max((value for value, _ in position_candidates), default=0.0)
        selected_candidate = select_special_angle_challenge_candidate(
            data,
            position_candidates,
            include_zero=position_peak <= 1e-9,
        )
        if selected_candidate is None:
            return None
        _, row_index = selected_candidate
        expected_value = None
        value_label = f"{target_joint_name} X/Z 位置分量"
        input_label = "计算位置 X/Z mm"
        formula_title = f"{target_joint_name} X/Z 位置分量"
        formula_text = "根据正运动学逐级变换得到目标关节中心坐标，并输入 X 和 Z 两个分量。"
        selection_note = "位置题优先选择 J4 空间位置变化明显、且触发关节接近 15° 整倍数特殊角的点，例如 30/45/60/90°。"
    elif category == "acceleration":
        _, acceleration_components = wide_joint_center_acceleration_component_series(data, str(theoretical_csv))
        ax_values = acceleration_components[f"{target_joint_name}_ax_mm_s2"]
        az_values = acceleration_components[f"{target_joint_name}_az_mm_s2"]
        target_values = [
            math.hypot(ax_value, az_value)
            for ax_value, az_value in zip(ax_values, az_values)
        ]
        target_peak = max((abs(value) for value in target_values), default=0.0)
        threshold = max(20.0, target_peak * THEORY_CHALLENGE_MIN_PEAK_RATIO)
        candidates = [
            (abs(target_values[index]), index)
            for index in valid_time_indices
            if abs(target_values[index]) >= threshold
        ]
        selected_peak_candidate = bool(candidates)
        if not candidates:
            candidates = [(abs(target_values[index]), index) for index in valid_time_indices]
        selected_candidate = select_special_angle_challenge_candidate(
            data,
            candidates,
            include_zero=target_peak <= 1e-9,
        )
        if selected_candidate is None:
            return None
        expected_value, row_index = selected_candidate
        value_label = f"{target_joint_name} X/Z 加速度分量"
        input_label = "计算加速度 ax/az mm/s^2"
        formula_title = f"{target_joint_name} X/Z 加速度分量"
        formula_text = "由理论速度分量曲线对时间做有限差分，并输入 J4 的 ax 和 az 两个分量。"
        if selected_peak_candidate:
            selection_note = "加速度题优先选择 J4 理论加速度较明显、且触发关节接近 15° 整倍数特殊角的点，并避开启动/停止边界伪峰。"
        else:
            selection_note = "当前轨迹有效区间内 J4 理论加速度较小，系统优先选择接近 15° 整倍数特殊角的有效点，并避开启动/停止边界伪峰。"
    else:
        vx_values = data.get(f"{target_joint_name}_vx_mm_s")
        vz_values = data.get(f"{target_joint_name}_vz_mm_s")
        if not vx_values or not vz_values:
            return None
        target_values = [
            math.hypot(vx_value, vz_value)
            for vx_value, vz_value in zip(vx_values, vz_values)
        ]
        target_peak = max((abs(value) for value in target_values), default=0.0)
        threshold = max(THEORY_CHALLENGE_MIN_SPEED_MM_S, target_peak * THEORY_CHALLENGE_MIN_PEAK_RATIO)
        candidates = []
        for candidate_index in valid_time_indices:
            speed = abs(target_values[candidate_index])
            if speed >= threshold:
                candidates.append((speed, candidate_index))
        if not candidates:
            candidates = [
                (abs(target_values[candidate_index]), candidate_index)
                for candidate_index in valid_time_indices
            ]
        selected_candidate = select_special_angle_challenge_candidate(
            data,
            candidates,
            include_zero=target_peak <= 1e-9,
        )
        if selected_candidate is None:
            return None
        expected_value, row_index = selected_candidate
        value_label = meta["valueLabel"]
        input_label = meta["inputLabel"]
        formula_title = "J4 X/Z 速度分量代入公式"
        formula_text = "v_P = omega x r；多关节运动时按各级关节贡献叠加，并输入 vx 和 vz 两个分量。"
        if target_peak <= 1e-9:
            selection_note = "当前轨迹 J4 理论速度全程为 0，本题允许输入 0 mm/s。"
        elif expected_value < threshold:
            selection_note = "当前轨迹 J4 理论速度低于常规出题阈值，系统优先选择接近 15° 整倍数特殊角的有效点出题。"
        else:
            selection_note = "速度题固定为 J4 关节中心，优先选择接近 15° 整倍数特殊角的有效点，并避开接近零速度点和实验起止边界附近时间点。"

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
    expected_position_mm = None
    if category == "position":
        expected_position_mm = {
            "x": target_center[0],
            "y": target_center[1],
            "z": target_center[2],
        }
        expected_value = vector_norm(target_center)
        expected_components = {
            "x": target_center[0],
            "z": target_center[2],
        }
    elif category == "velocity":
        expected_components = {
            "x": data[f"{target_joint_name}_vx_mm_s"][row_index],
            "z": data[f"{target_joint_name}_vz_mm_s"][row_index],
        }
        expected_value = math.hypot(expected_components["x"], expected_components["z"])
    elif category == "acceleration":
        _, acceleration_components = wide_joint_center_acceleration_component_series(data, str(theoretical_csv))
        expected_components = {
            "x": acceleration_components[f"{target_joint_name}_ax_mm_s2"][row_index],
            "z": acceleration_components[f"{target_joint_name}_az_mm_s2"][row_index],
        }
        expected_value = math.hypot(expected_components["x"], expected_components["z"])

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

    trigger_joint_index = dominant_joint_index_at_row(data, row_index)
    trigger_joint_name = f"J{trigger_joint_index}"
    trigger_angle_values = data.get(f"q{trigger_joint_index}_deg") or []
    trigger_angle_deg = (
        trigger_angle_values[row_index]
        if row_index < len(trigger_angle_values)
        else None
    )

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
        "id": f"{source_mtime_ns}-{category}-J{target_joint_index}-{row_index}",
        "schemaVersion": THEORY_CHALLENGE_SCHEMA_VERSION,
        "category": category,
        "joint": target_joint_name,
        "jointIndex": target_joint_index,
        "timeS": times[row_index],
        "rowIndex": row_index,
        "triggerJoint": trigger_joint_name,
        "triggerAngleDeg": trigger_angle_deg,
        "expectedValue": expected_value,
        "expectedPositionMm": expected_position_mm,
        "expectedComponents": expected_components,
        "expectedSpeedMmS": expected_value if category == "velocity" else None,
        "valueLabel": value_label,
        "inputLabel": input_label,
        "unit": meta["unit"],
        "targetFieldname": target_fieldname,
        "targetComponent": target_component,
        "targetComponents": target_components,
        "thresholdMmS": threshold,
        "peakSpeedMmS": target_peak,
        "selection": selection,
        "formulaTitle": formula_title,
        "formulaText": formula_text,
        "tolerancePolicy": meta["tolerancePolicy"],
        "selectionNote": selection_note,
        "jointAnglesDeg": joint_angles,
        "jointAngularVelocitiesDegS": joint_velocities_deg_s,
        "jointAngularVelocitiesRadS": joint_velocities_rad_s,
        "jointCentersMm": joint_centers,
        "jointAxes": joint_axes,
        "positionVectorsToTargetMm": position_vectors,
        "simplifiedContributions": simplified_contributions,
        "armLengthReferenceMm": {
            "calibratedJ1ToJ2": distance_between_points(all_joint_centers["J1"], all_joint_centers["J2"]),
            "calibratedJ2ToJ3": distance_between_points(all_joint_centers["J2"], all_joint_centers["J3"]),
            "calibratedJ3ToJ4": distance_between_points(all_joint_centers["J3"], all_joint_centers["J4"]),
            "calibratedJ4ToJ5": distance_between_points(all_joint_centers["J4"], all_joint_centers["J5"]),
            "calibratedJ5ToJ6": distance_between_points(all_joint_centers["J5"], all_joint_centers["J6"]),
            "drawingJ1Height": 152.0,
            "drawingJ1ToJ2Offset": 138.0,
            "drawingJ2ToJ3": 425.0,
            "drawingJ3ToJ4": 395.0,
            "drawingJ4ToJ5": 102.0,
            "drawingJ5ToJ6": 102.0,
        },
        "sourceMtimeNs": source_mtime_ns,
    }
    challenges[category] = challenge
    if category == "velocity":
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


def recalculate_joint_center_fields_from_angles(data):
    if calculate_chrono_cad_joint_centers is None:
        raise RuntimeError("calculate_fr5_joint_centers_chrono_cad.py is required for calibrated joint centers.")

    times = data.get("time_s") or []
    row_count = len(times)
    center_rows = []
    for row_index in range(row_count):
        joint_angles = [data[f"q{index}_deg"][row_index] for index in range(1, NUM_JOINTS + 1)]
        center_rows.append(calculate_chrono_cad_joint_centers(joint_angles))

    for joint_name in JOINT_NAMES:
        data[f"{joint_name}_x_mm"] = [row[joint_name][0] for row in center_rows]
        data[f"{joint_name}_y_mm"] = [row[joint_name][1] for row in center_rows]
        data[f"{joint_name}_z_mm"] = [row[joint_name][2] for row in center_rows]

        vx_values = []
        vy_values = []
        vz_values = []
        speed_values = []
        previous_center = None
        previous_time = None
        for row_index, centers in enumerate(center_rows):
            center = centers[joint_name]
            time_value = float(times[row_index])
            if previous_center is None or previous_time is None:
                velocity = (0.0, 0.0, 0.0)
            else:
                dt = time_value - previous_time
                if abs(dt) < 1e-12:
                    velocity = (0.0, 0.0, 0.0)
                else:
                    velocity = (
                        (center[0] - previous_center[0]) / dt,
                        (center[1] - previous_center[1]) / dt,
                        (center[2] - previous_center[2]) / dt,
                    )
            vx_values.append(velocity[0])
            vy_values.append(velocity[1])
            vz_values.append(velocity[2])
            speed_values.append(vector_norm(velocity))
            previous_center = center
            previous_time = time_value

        data[f"{joint_name}_vx_mm_s"] = vx_values
        data[f"{joint_name}_vy_mm_s"] = vy_values
        data[f"{joint_name}_vz_mm_s"] = vz_values
        data[f"{joint_name}_speed_mm_s"] = speed_values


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


def finite_float(value, field_name):
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"{field_name} is not finite.")
    return parsed


def has_direct_fields(joint_rows, fieldnames):
    return bool(joint_rows) and all(
        row.get(fieldname) not in (None, "")
        for row in joint_rows
        for fieldname in fieldnames
    )


def optional_norm_value(row, fieldname, computed_value):
    raw_value = row.get(fieldname)
    if raw_value in (None, ""):
        return computed_value, 0.0
    norm_value = finite_float(raw_value, fieldname)
    return norm_value, abs(norm_value - computed_value)


def apply_direct_simulation_joint_center_fields(data, grouped):
    point_fields = ("joint_point_x_mm", "joint_point_y_mm", "joint_point_z_mm")
    velocity_fields = ("joint_velocity_x_mm_s", "joint_velocity_y_mm_s", "joint_velocity_z_mm_s")
    required_fields = point_fields + velocity_fields
    if not all(has_direct_fields(grouped[joint_name], required_fields) for joint_name in JOINT_NAMES):
        data["_simulation_joint_center_source"] = "angle_recalculation"
        data["_simulation_velocity_source"] = "position_finite_difference"
        return False

    parsed_fields = {}
    max_speed_norm_error = 0.0
    for joint_name in JOINT_NAMES:
        x_values = []
        y_values = []
        z_values = []
        vx_values = []
        vy_values = []
        vz_values = []
        speed_values = []
        for row in grouped[joint_name]:
            x_value, y_value, z_value = chrono_point_to_kinematics_components(
                finite_float(row["joint_point_x_mm"], "joint_point_x_mm"),
                finite_float(row["joint_point_y_mm"], "joint_point_y_mm"),
                finite_float(row["joint_point_z_mm"], "joint_point_z_mm"),
            )
            vx_value, vy_value, vz_value = chrono_vector_to_kinematics_components(
                finite_float(row["joint_velocity_x_mm_s"], "joint_velocity_x_mm_s"),
                finite_float(row["joint_velocity_y_mm_s"], "joint_velocity_y_mm_s"),
                finite_float(row["joint_velocity_z_mm_s"], "joint_velocity_z_mm_s"),
            )
            speed_from_components = vector_norm((vx_value, vy_value, vz_value))
            speed_value, norm_error = optional_norm_value(
                row,
                "joint_velocity_norm_mm_s",
                speed_from_components,
            )
            max_speed_norm_error = max(max_speed_norm_error, norm_error)

            x_values.append(x_value)
            y_values.append(y_value)
            z_values.append(z_value)
            vx_values.append(vx_value)
            vy_values.append(vy_value)
            vz_values.append(vz_value)
            speed_values.append(speed_value)

        parsed_fields[f"{joint_name}_x_mm"] = x_values
        parsed_fields[f"{joint_name}_y_mm"] = y_values
        parsed_fields[f"{joint_name}_z_mm"] = z_values
        parsed_fields[f"{joint_name}_vx_mm_s"] = vx_values
        parsed_fields[f"{joint_name}_vy_mm_s"] = vy_values
        parsed_fields[f"{joint_name}_vz_mm_s"] = vz_values
        parsed_fields[f"{joint_name}_speed_mm_s"] = speed_values

    data.update(parsed_fields)
    data["_simulation_joint_center_source"] = "chrono_direct_joint_point"
    data["_simulation_velocity_source"] = "chrono_direct_joint_velocity"
    data["_simulation_direct_velocity_norm_max_error_mm_s"] = max_speed_norm_error
    if max_speed_norm_error > SIMULATION_DIRECT_NORM_TOLERANCE:
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct velocity norm mismatch max {max_speed_norm_error:.6g} mm/s"
        )
    return True


def apply_direct_simulation_acceleration_fields(data, grouped):
    acceleration_fields = (
        "joint_acceleration_x_mm_s2",
        "joint_acceleration_y_mm_s2",
        "joint_acceleration_z_mm_s2",
    )
    if not all(has_direct_fields(grouped[joint_name], acceleration_fields) for joint_name in JOINT_NAMES):
        data["_simulation_acceleration_source"] = "velocity_finite_difference"
        return False

    parsed_fields = {}
    max_acceleration_norm_error = 0.0
    for joint_name in JOINT_NAMES:
        ax_values = []
        ay_values = []
        az_values = []
        acceleration_values = []
        for row in grouped[joint_name]:
            ax_value, ay_value, az_value = chrono_vector_to_kinematics_components(
                finite_float(row["joint_acceleration_x_mm_s2"], "joint_acceleration_x_mm_s2"),
                finite_float(row["joint_acceleration_y_mm_s2"], "joint_acceleration_y_mm_s2"),
                finite_float(row["joint_acceleration_z_mm_s2"], "joint_acceleration_z_mm_s2"),
            )
            acceleration_from_components = vector_norm((ax_value, ay_value, az_value))
            acceleration_value, norm_error = optional_norm_value(
                row,
                "joint_acceleration_norm_mm_s2",
                acceleration_from_components,
            )
            max_acceleration_norm_error = max(max_acceleration_norm_error, norm_error)

            ax_values.append(ax_value)
            ay_values.append(ay_value)
            az_values.append(az_value)
            acceleration_values.append(acceleration_value)

        parsed_fields[f"{joint_name}_ax_mm_s2"] = ax_values
        parsed_fields[f"{joint_name}_ay_mm_s2"] = ay_values
        parsed_fields[f"{joint_name}_az_mm_s2"] = az_values
        parsed_fields[f"{joint_name}_acceleration_mm_s2"] = acceleration_values

    data.update(parsed_fields)
    data["_simulation_acceleration_source"] = "chrono_direct_joint_acceleration"
    data["_simulation_direct_acceleration_norm_max_error_mm_s2"] = max_acceleration_norm_error
    if max_acceleration_norm_error > SIMULATION_DIRECT_NORM_TOLERANCE:
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct acceleration norm mismatch max {max_acceleration_norm_error:.6g} mm/s^2"
        )
    return True


def direct_joint_center_acceleration_series(data):
    times = data.get("time_s") or []
    if not times:
        return None
    accelerations = []
    for joint_name in JOINT_NAMES:
        values = data.get(f"{joint_name}_acceleration_mm_s2")
        if not values or len(values) != len(times):
            return None
        accelerations.append(values)
    return times, accelerations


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
    try:
        used_direct_joint_centers = apply_direct_simulation_joint_center_fields(data, grouped)
    except Exception as exc:
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct joint point/velocity parse failed: {exc}"
        )
        used_direct_joint_centers = False

    if not used_direct_joint_centers:
        recalculate_joint_center_fields_from_angles(data)

    try:
        apply_direct_simulation_acceleration_fields(data, grouped)
    except Exception as exc:
        data["_simulation_acceleration_source"] = "velocity_finite_difference"
        data.setdefault("_simulation_direct_warnings", []).append(
            f"direct joint acceleration parse failed: {exc}"
        )
    return data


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
            label="theory",
            **THEORY_STYLE,
        )
        axis.plot(
            simulation["time_s"],
            simulation[fieldname],
            label="virtual simulation",
            **SIMULATION_STYLE,
        )
        if actual:
            axis.plot(
                actual["time_s"],
                actual[fieldname],
                label="actual raw",
                **ACTUAL_RAW_STYLE,
            )
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                label="actual smooth",
                **ACTUAL_SMOOTH_STYLE,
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
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
        axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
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


def plot_j4_center_speed_compare(output_path, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_name = "J4"
    fieldname = f"{joint_name}_speed_mm_s"
    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    axis.set_title("J4 Joint Center Speed")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 speed (mm/s)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=4 if actual else 2, fontsize=8)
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
        axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
        axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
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
    components = ["vx", "vy", "vz"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm_s"
            axis.plot(
                theoretical["time_s"],
                theoretical[fieldname],
                label=f"theory {component}",
                **THEORY_STYLE,
            )
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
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


def plot_three_way_center_position_comparison(output_dir, theoretical, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = ["x", "y", "z"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm"
            axis.plot(
                theoretical["time_s"],
                theoretical[fieldname],
                label=f"theory {component}",
                **THEORY_STYLE,
            )
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
                )
            axis.set_ylabel(f"{component} mm")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Theory vs Virtual Simulation vs Actual Position Components"
            if actual
            else f"{joint_name} Theory vs Virtual Simulation Position Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_position_components_compare.png", dpi=150)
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
            label="virtual simulation",
            **SIMULATION_STYLE,
        )
        if actual:
            axis.plot(
                actual["time_s"],
                actual[fieldname],
                label="actual raw",
                **ACTUAL_RAW_STYLE,
            )
            axis.plot(
                actual["time_s"],
                smooth_series(actual[fieldname], smooth_window),
                label="actual smooth",
                **ACTUAL_SMOOTH_STYLE,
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
        axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
        if actual:
            axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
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


def plot_observation_j4_center_speed(output_path, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_name = "J4"
    fieldname = f"{joint_name}_speed_mm_s"
    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    axis.set_title("J4 Observation: Joint Center Speed")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 speed (mm/s)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_center_component_comparison(output_dir, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = ["vx", "vy", "vz"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm_s"
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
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


def plot_observation_center_position_comparison(output_dir, actual, simulation, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    components = ["x", "y", "z"]

    for joint_name in JOINT_NAMES:
        fig, axes = plt.subplots(3, 1, figsize=(10, 9), sharex=True)
        axes_list = list(axes)
        for axis, component in zip(axes_list, components):
            fieldname = f"{joint_name}_{component}_mm"
            axis.plot(
                simulation["time_s"],
                simulation[fieldname],
                label=f"virtual simulation {component}",
                **SIMULATION_STYLE,
            )
            if actual:
                axis.plot(
                    actual["time_s"],
                    actual[fieldname],
                    label=f"actual raw {component}",
                    **ACTUAL_RAW_STYLE,
                )
                axis.plot(
                    actual["time_s"],
                    smooth_series(actual[fieldname], smooth_window),
                    label=f"actual smooth {component}",
                    **ACTUAL_SMOOTH_STYLE,
                )
            axis.set_ylabel(f"{component} mm")
            axis.grid(True, alpha=0.35)
            axis.legend(fontsize=8)

        axes_list[-1].set_xlabel("Time (s)")
        title = (
            f"{joint_name} Observation: Virtual Simulation vs Actual Position Components"
            if actual
            else f"{joint_name} Observation: Virtual Simulation Position Components"
        )
        fig.suptitle(title)
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_position_components_observation.png", dpi=150)
        plt.close(fig)


def plot_observation_single_axis(output_path, actual, simulation, fieldname, title, ylabel, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(
        simulation["time_s"],
        simulation[fieldname],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    if actual and fieldname in actual:
        axis.plot(
            actual["time_s"],
            actual[fieldname],
            label="actual raw",
            **ACTUAL_RAW_STYLE,
        )
        axis.plot(
            actual["time_s"],
            smooth_series(actual[fieldname], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual and fieldname in actual else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_three_way_single_axis(output_path, theoretical, actual, simulation, fieldname, title, ylabel, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(theoretical["time_s"], theoretical[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation["time_s"], simulation[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual and fieldname in actual:
        axis.plot(actual["time_s"], actual[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(actual["time_s"], smooth_series(actual[fieldname], smooth_window), label="actual smooth", **ACTUAL_SMOOTH_STYLE)
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=4 if actual and fieldname in actual else 2, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_acceleration_single_axis(output_path, actual, frame_dir, fieldname, title, ylabel, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    times, components = simulation_acceleration_component_series(frame_dir)
    if fieldname not in components:
        raise ValueError(f"{fieldname} is not available for simulation acceleration.")
    actual_times = []
    actual_components = {}
    if actual:
        actual_times, actual_components = wide_joint_center_acceleration_component_series(actual, "actual joint center velocities")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(times, components[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    if actual and fieldname in actual_components:
        axis.plot(actual_times, actual_components[fieldname], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(
            actual_times,
            smooth_series(actual_components[fieldname], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual and fieldname in actual_components else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_acceleration_grid(output_path, actual, frame_dir, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)
    actual_times = []
    actual_accelerations = []
    if actual:
        actual_times, actual_accelerations = wide_joint_center_acceleration_series(
            actual,
            "actual joint center velocities",
        )

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)

    for joint_index, joint_name in enumerate(JOINT_NAMES):
        axis = axes_list[joint_index]
        axis.plot(
            simulation_times,
            simulation_accelerations[joint_index],
            label="virtual simulation",
            **SIMULATION_STYLE,
        )
        if actual and joint_index < len(actual_accelerations):
            axis.plot(actual_times, actual_accelerations[joint_index], label="actual raw", **ACTUAL_RAW_STYLE)
            axis.plot(
                actual_times,
                smooth_series(actual_accelerations[joint_index], smooth_window),
                label="actual smooth",
                **ACTUAL_SMOOTH_STYLE,
            )
        axis.set_ylabel(f"{joint_name} mm/s^2")
        axis.grid(True, alpha=0.35)
        if joint_index == 0:
            axis.legend(ncol=3 if actual else 1, fontsize=8)

    axes_list[-1].set_xlabel("Time (s)")
    title = (
        "Observation: Virtual Simulation vs Actual Joint Center Accelerations"
        if actual
        else "Observation: Virtual Simulation Joint Center Accelerations"
    )
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_observation_j4_center_acceleration(output_path, actual, frame_dir, smooth_window):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_index = 3
    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)
    actual_times = []
    actual_accelerations = []
    if actual:
        actual_times, actual_accelerations = wide_joint_center_acceleration_series(
            actual,
            "actual joint center velocities",
        )

    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(
        simulation_times,
        simulation_accelerations[joint_index],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    if actual and joint_index < len(actual_accelerations):
        axis.plot(actual_times, actual_accelerations[joint_index], label="actual raw", **ACTUAL_RAW_STYLE)
        axis.plot(
            actual_times,
            smooth_series(actual_accelerations[joint_index], smooth_window),
            label="actual smooth",
            **ACTUAL_SMOOTH_STYLE,
        )
    axis.set_title(
        "J4 Observation: Virtual Simulation vs Actual Joint Center Acceleration"
        if actual
        else "J4 Observation: Joint Center Acceleration"
    )
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 acceleration (mm/s^2)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=3 if actual else 1, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_j4_center_acceleration_compare(output_path, output_dir, frame_dir):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    joint_index = 3
    theoretical_times, theoretical_accelerations = theoretical_acceleration_series(output_dir)
    simulation_times, simulation_accelerations = simulation_acceleration_series(frame_dir)

    fig, axis = plt.subplots(figsize=(10, 4.8))
    axis.plot(
        theoretical_times,
        theoretical_accelerations[joint_index],
        label="theory",
        **THEORY_STYLE,
    )
    axis.plot(
        simulation_times,
        simulation_accelerations[joint_index],
        label="virtual simulation",
        **SIMULATION_STYLE,
    )
    axis.set_title("J4 Joint Center Acceleration")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("J4 acceleration (mm/s^2)")
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_j4_acceleration_axis_compare(output_path, output_dir, frame_dir, fieldname, title, ylabel):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    theoretical_times, theoretical_components = theoretical_acceleration_component_series(output_dir)
    simulation_times, simulation_components = simulation_acceleration_component_series(frame_dir)
    if fieldname not in theoretical_components or fieldname not in simulation_components:
        raise ValueError(f"{fieldname} is not available for acceleration comparison.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, axis = plt.subplots(figsize=(10, 5.8))
    axis.plot(theoretical_times, theoretical_components[fieldname], label="theory", **THEORY_STYLE)
    axis.plot(simulation_times, simulation_components[fieldname], label="virtual simulation", **SIMULATION_STYLE)
    axis.set_title(title)
    axis.set_xlabel("Time (s)")
    axis.set_ylabel(ylabel)
    axis.grid(True, alpha=0.35)
    axis.legend(ncol=2, fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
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
        "说明：观察图包含关节中心位置、速度、加速度分量；实际实验完成后，未解锁理论前的观察图也会显示实际曲线。",
        "说明：虚拟仿真关节角来自 web-control 输出的 kinematics.csv；关节中心位置/速度/加速度优先使用 Chrono 直接输出字段，缺失时回退到已确认中心点模型重算或差分。",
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
    simulation_acceleration_csv = CURRENT_JOB["frame_dir"] / "joint_acceleration.csv"
    actual_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    has_actual = actual_csv.is_file()
    has_acceleration = simulation_csv.is_file()
    if not simulation_csv.is_file():
        return None

    observation_dir = output_dir / "student_observation"
    metadata_path = observation_dir / "metadata.txt"
    inputs = [simulation_csv]
    if simulation_acceleration_csv.is_file():
        inputs.append(simulation_acceleration_csv)
    if has_actual:
        inputs.append(actual_csv)
    outputs = [
        observation_dir / "joint_angle_observation.png",
        observation_dir / "joint_angle_velocity_observation.png",
        observation_dir / "J4_joint_center_speed_observation.png",
        observation_dir / "joint_center_speed_observation.png",
        metadata_path,
    ]
    outputs.extend(
        observation_dir
        / "joint_center_velocity_components_observation"
        / f"{joint_name}_velocity_components_observation.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        observation_dir
        / "joint_center_position_components_observation"
        / f"{joint_name}_position_components_observation.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        [
            observation_dir / "joint_center_position_axis_observation" / "J4_x_position_observation.png",
            observation_dir / "joint_center_position_axis_observation" / "J4_z_position_observation.png",
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vx_velocity_observation.png",
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vz_velocity_observation.png",
        ]
    )
    if has_acceleration:
        outputs.extend(
            [
                observation_dir / "J4_joint_center_acceleration_observation.png",
                observation_dir / "joint_center_acceleration_observation.png",
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_ax_acceleration_observation.png",
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_az_acceleration_observation.png",
            ]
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
        plot_observation_j4_center_speed(
            observation_dir / "J4_joint_center_speed_observation.png",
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
        plot_observation_center_position_comparison(
            observation_dir / "joint_center_position_components_observation",
            actual,
            simulation,
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_position_axis_observation" / "J4_x_position_observation.png",
            actual,
            simulation,
            "J4_x_mm",
            "J4 Observation: X Position Component",
            "J4 x (mm)",
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_position_axis_observation" / "J4_z_position_observation.png",
            actual,
            simulation,
            "J4_z_mm",
            "J4 Observation: Z Position Component",
            "J4 z (mm)",
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vx_velocity_observation.png",
            actual,
            simulation,
            "J4_vx_mm_s",
            "J4 Observation: X Velocity Component",
            "J4 vx (mm/s)",
            smooth_window,
        )
        plot_observation_single_axis(
            observation_dir / "joint_center_velocity_axis_observation" / "J4_vz_velocity_observation.png",
            actual,
            simulation,
            "J4_vz_mm_s",
            "J4 Observation: Z Velocity Component",
            "J4 vz (mm/s)",
            smooth_window,
        )
        if has_acceleration:
            plot_observation_acceleration_grid(
                observation_dir / "joint_center_acceleration_observation.png",
                actual,
                CURRENT_JOB["frame_dir"],
                smooth_window,
            )
            plot_observation_j4_center_acceleration(
                observation_dir / "J4_joint_center_acceleration_observation.png",
                actual,
                CURRENT_JOB["frame_dir"],
                smooth_window,
            )
            plot_observation_acceleration_single_axis(
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_ax_acceleration_observation.png",
                actual,
                CURRENT_JOB["frame_dir"],
                "J4_ax_mm_s2",
                "J4 Observation: X Acceleration Component",
                "J4 ax (mm/s^2)",
                smooth_window,
            )
            plot_observation_acceleration_single_axis(
                observation_dir / "joint_center_acceleration_axis_observation" / "J4_az_acceleration_observation.png",
                actual,
                CURRENT_JOB["frame_dir"],
                "J4_az_mm_s2",
                "J4 Observation: Z Acceleration Component",
                "J4 az (mm/s^2)",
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
        "说明：虚拟仿真关节角来自 web-control 输出的 kinematics.csv；关节中心位置/速度/加速度优先使用 Chrono 直接输出字段，缺失时回退到已确认中心点模型重算或差分。",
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
            "说明：理论/实际连杆绝对角速度使用已确认关节中心模型的关节轴，虚拟仿真连杆绝对角速度直接读取 kinematics.csv 后做坐标变换。"
            if has_actual
            else "说明：理论连杆绝对角速度使用已确认关节中心模型的关节轴，虚拟仿真连杆绝对角速度直接读取 kinematics.csv 后做坐标变换。",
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
        comparison_dir / "J4_joint_center_speed_compare.png",
        comparison_dir / "joint_center_speed_compare.png",
        metadata_path,
    ]
    outputs.extend(
        comparison_dir
        / "joint_center_velocity_components_compare"
        / f"{joint_name}_velocity_components_compare.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        comparison_dir
        / "joint_center_position_components_compare"
        / f"{joint_name}_position_components_compare.png"
        for joint_name in JOINT_NAMES
    )
    outputs.extend(
        [
            comparison_dir / "joint_center_position_axis_compare" / "J4_x_position_compare.png",
            comparison_dir / "joint_center_position_axis_compare" / "J4_z_position_compare.png",
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vx_velocity_compare.png",
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vz_velocity_compare.png",
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_ax_acceleration_compare.png",
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_az_acceleration_compare.png",
        ]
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
        plot_j4_center_speed_compare(
            comparison_dir / "J4_joint_center_speed_compare.png",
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
        plot_three_way_center_position_comparison(
            comparison_dir / "joint_center_position_components_compare",
            theoretical,
            actual,
            simulation,
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_position_axis_compare" / "J4_x_position_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_x_mm",
            "J4 Theory vs Virtual Simulation vs Actual X Position Component" if actual else "J4 Theory vs Virtual Simulation X Position Component",
            "J4 x (mm)",
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_position_axis_compare" / "J4_z_position_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_z_mm",
            "J4 Theory vs Virtual Simulation vs Actual Z Position Component" if actual else "J4 Theory vs Virtual Simulation Z Position Component",
            "J4 z (mm)",
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vx_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_vx_mm_s",
            "J4 Theory vs Virtual Simulation vs Actual X Velocity Component" if actual else "J4 Theory vs Virtual Simulation X Velocity Component",
            "J4 vx (mm/s)",
            smooth_window,
        )
        plot_three_way_single_axis(
            comparison_dir / "joint_center_velocity_axis_compare" / "J4_vz_velocity_compare.png",
            theoretical,
            actual,
            simulation,
            "J4_vz_mm_s",
            "J4 Theory vs Virtual Simulation vs Actual Z Velocity Component" if actual else "J4 Theory vs Virtual Simulation Z Velocity Component",
            "J4 vz (mm/s)",
            smooth_window,
        )
        plot_j4_acceleration_axis_compare(
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_ax_acceleration_compare.png",
            output_dir,
            CURRENT_JOB["frame_dir"],
            "J4_ax_mm_s2",
            "J4 Theory vs Virtual Simulation X Acceleration Component",
            "J4 ax (mm/s^2)",
        )
        plot_j4_acceleration_axis_compare(
            comparison_dir / "joint_center_acceleration_axis_compare" / "J4_az_acceleration_compare.png",
            output_dir,
            CURRENT_JOB["frame_dir"],
            "J4_az_mm_s2",
            "J4 Theory vs Virtual Simulation Z Acceleration Component",
            "J4 az (mm/s^2)",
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
        output_dir = job["output_dir"]
        try:
            migrate_kinematics_output_to_current_joint_centers(job, output_dir)
        except Exception as exc:
            job["joint_center_migration_error"] = str(exc)
            print(f"joint-center migration failed: {exc}")
        return output_dir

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
    try:
        migrate_kinematics_output_to_current_joint_centers(job, output_dir)
    except Exception as exc:
        job["joint_center_migration_error"] = str(exc)
        print(f"joint-center migration failed: {exc}")
    return output_dir


def artifact_category_for_path(rel_name):
    lowered = str(rel_name).lower()
    if "acceleration" in lowered:
        return "acceleration"
    if "position" in lowered or "joint_angle" in lowered:
        return "position"
    if "velocity" in lowered or "speed" in lowered or "omega" in lowered:
        return "velocity"
    return "position"


def list_kinematics_artifacts(job, force_theory_unlocked=None):
    output_dir = discover_kinematics_output_dir(job)
    if not output_dir:
        return []

    if force_theory_unlocked is None:
        unlocks, _, _ = ensure_theory_state(job)
        if not any(unlocks.values()):
            return list_kinematics_artifacts(job, force_theory_unlocked=False)
        if all(unlocks.values()):
            return list_kinematics_artifacts(job, force_theory_unlocked=True)

        observation_artifacts = list_kinematics_artifacts(job, force_theory_unlocked=False)
        comparison_artifacts = list_kinematics_artifacts(job, force_theory_unlocked=True)
        artifacts = [
            item for item in observation_artifacts
            if not unlocks.get(artifact_category_for_path(item.get("name", "")), False)
        ]
        artifacts.extend(
            item for item in comparison_artifacts
            if unlocks.get(artifact_category_for_path(item.get("name", "")), False)
        )
        category_order = {category: index for index, category in enumerate(THEORY_CATEGORIES)}
        artifacts.sort(
            key=lambda item: (
                category_order.get(artifact_category_for_path(item.get("name", "")), 99),
                item.get("order", 0),
            )
        )
        return artifacts

    theory_unlocked = bool(force_theory_unlocked)
    if not theory_unlocked:
        observation_dir = generate_student_observation_artifacts(job)
        observation_paths = [
            "student_observation/joint_angle_observation.png",
            "student_observation/joint_angle_velocity_observation.png",
            "student_observation/joint_center_position_components_observation/J1_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J2_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J3_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J4_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J5_position_components_observation.png",
            "student_observation/joint_center_position_components_observation/J6_position_components_observation.png",
            "student_observation/joint_center_position_axis_observation/J4_x_position_observation.png",
            "student_observation/joint_center_position_axis_observation/J4_z_position_observation.png",
            "student_observation/J4_joint_center_speed_observation.png",
            "student_observation/joint_center_speed_observation.png",
            "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png",
            "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png",
            "student_observation/joint_center_velocity_axis_observation/J4_vx_velocity_observation.png",
            "student_observation/joint_center_velocity_axis_observation/J4_vz_velocity_observation.png",
            "student_observation/J4_joint_center_acceleration_observation.png",
            "student_observation/joint_center_acceleration_observation.png",
            "student_observation/joint_center_acceleration_axis_observation/J4_ax_acceleration_observation.png",
            "student_observation/joint_center_acceleration_axis_observation/J4_az_acceleration_observation.png",
        ]
        if not observation_dir:
            return []
        observation_order = {name: index for index, name in enumerate(observation_paths)}
        default_only_observation_paths = {
            "student_observation/J4_joint_center_speed_observation.png",
            "student_observation/J4_joint_center_acceleration_observation.png",
        }
        has_actual_observation = (output_dir / "actual_joint_centers_and_velocities.csv").is_file()
        observation_labels = {
            "student_observation/joint_angle_observation.png": "观察图：虚拟仿真/实际关节角度",
            "student_observation/joint_angle_velocity_observation.png": "观察图：虚拟仿真/实际关节角速度",
            "student_observation/joint_center_position_components_observation/J1_position_components_observation.png": "观察图：J1 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J2_position_components_observation.png": "观察图：J2 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J3_position_components_observation.png": "观察图：J3 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J4_position_components_observation.png": "观察图：J4 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J5_position_components_observation.png": "观察图：J5 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_components_observation/J6_position_components_observation.png": "观察图：J6 虚拟仿真/实际位置分量",
            "student_observation/joint_center_position_axis_observation/J4_x_position_observation.png": "观察图：J4 X 位置分量",
            "student_observation/joint_center_position_axis_observation/J4_z_position_observation.png": "观察图：J4 Z 位置分量",
            "student_observation/J4_joint_center_speed_observation.png": "观察图：J4 虚拟仿真/实际关节中心总速度",
            "student_observation/joint_center_speed_observation.png": "观察图：虚拟仿真/实际关节中心总速度",
            "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png": "观察图：J1 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png": "观察图：J2 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png": "观察图：J3 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png": "观察图：J4 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png": "观察图：J5 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png": "观察图：J6 虚拟仿真/实际速度分量",
            "student_observation/joint_center_velocity_axis_observation/J4_vx_velocity_observation.png": "观察图：J4 X 速度分量",
            "student_observation/joint_center_velocity_axis_observation/J4_vz_velocity_observation.png": "观察图：J4 Z 速度分量",
            "student_observation/J4_joint_center_acceleration_observation.png": "观察图：J4 虚拟仿真/实际关节中心加速度",
            "student_observation/joint_center_acceleration_observation.png": "观察图：虚拟仿真/实际关节中心加速度",
            "student_observation/joint_center_acceleration_axis_observation/J4_ax_acceleration_observation.png": "观察图：J4 X 虚拟仿真/实际加速度分量",
            "student_observation/joint_center_acceleration_axis_observation/J4_az_acceleration_observation.png": "观察图：J4 Z 虚拟仿真/实际加速度分量",
        }
        if not has_actual_observation:
            observation_labels.update(
                {
                    "student_observation/joint_angle_observation.png": "观察图：虚拟仿真关节角度",
                    "student_observation/joint_angle_velocity_observation.png": "观察图：虚拟仿真关节角速度",
                    "student_observation/joint_center_position_components_observation/J1_position_components_observation.png": "观察图：J1 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J2_position_components_observation.png": "观察图：J2 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J3_position_components_observation.png": "观察图：J3 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J4_position_components_observation.png": "观察图：J4 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J5_position_components_observation.png": "观察图：J5 虚拟仿真位置分量",
                    "student_observation/joint_center_position_components_observation/J6_position_components_observation.png": "观察图：J6 虚拟仿真位置分量",
                    "student_observation/joint_center_position_axis_observation/J4_x_position_observation.png": "观察图：J4 X 位置分量",
                    "student_observation/joint_center_position_axis_observation/J4_z_position_observation.png": "观察图：J4 Z 位置分量",
                    "student_observation/J4_joint_center_speed_observation.png": "观察图：J4 虚拟仿真关节中心总速度",
                    "student_observation/joint_center_speed_observation.png": "观察图：虚拟仿真关节中心总速度",
                    "student_observation/joint_center_velocity_components_observation/J1_velocity_components_observation.png": "观察图：J1 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J2_velocity_components_observation.png": "观察图：J2 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J3_velocity_components_observation.png": "观察图：J3 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J4_velocity_components_observation.png": "观察图：J4 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J5_velocity_components_observation.png": "观察图：J5 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_components_observation/J6_velocity_components_observation.png": "观察图：J6 虚拟仿真速度分量",
                    "student_observation/joint_center_velocity_axis_observation/J4_vx_velocity_observation.png": "观察图：J4 X 速度分量",
                    "student_observation/joint_center_velocity_axis_observation/J4_vz_velocity_observation.png": "观察图：J4 Z 速度分量",
                    "student_observation/J4_joint_center_acceleration_observation.png": "观察图：J4 虚拟仿真关节中心加速度",
                    "student_observation/joint_center_acceleration_observation.png": "观察图：虚拟仿真关节中心加速度",
                    "student_observation/joint_center_acceleration_axis_observation/J4_ax_acceleration_observation.png": "观察图：J4 X 加速度分量",
                    "student_observation/joint_center_acceleration_axis_observation/J4_az_acceleration_observation.png": "观察图：J4 Z 加速度分量",
                }
            )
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
                    "url": kinematics_file_url(job["id"], rel_path, path),
                    "type": "png",
                    "category": artifact_category_for_path(rel_name),
                    "order": observation_order[rel_name],
                    "requiresTheoryUnlock": False,
                    "defaultOnly": rel_name in default_only_observation_paths,
                }
            )
        artifacts.sort(key=lambda item: item["order"])
        return artifacts

    simulation_comparison_dir = generate_simulation_comparison_artifacts(job)
    acceleration_comparison_path = "theoretical_virtual_joint_acceleration_compare.png"
    j4_acceleration_comparison_path = "J4_theoretical_virtual_joint_acceleration_compare.png"
    acceleration_comparison_available = (
        bool(CURRENT_JOB)
        and CURRENT_JOB["process"].poll() is not None
        and generate_acceleration_comparison_plot(
            output_dir,
            CURRENT_JOB["frame_dir"],
        )
    )
    j4_acceleration_comparison_available = False
    if acceleration_comparison_available:
        j4_acceleration_output = output_dir / j4_acceleration_comparison_path
        acceleration_simulation_source = CURRENT_JOB["frame_dir"] / "kinematics.csv"
        if not acceleration_simulation_source.is_file():
            acceleration_simulation_source = CURRENT_JOB["frame_dir"] / "joint_acceleration.csv"
        try:
            if (
                not j4_acceleration_output.is_file()
                or j4_acceleration_output.stat().st_mtime_ns
                < max(
                    (output_dir / "theoretical_joint_centers.csv").stat().st_mtime_ns,
                    acceleration_simulation_source.stat().st_mtime_ns,
                )
            ):
                plot_j4_center_acceleration_compare(
                    j4_acceleration_output,
                    output_dir,
                    CURRENT_JOB["frame_dir"],
                )
            j4_acceleration_comparison_available = j4_acceleration_output.is_file()
        except Exception as exc:
            print(f"J4 acceleration comparison plot generation failed: {exc}")
    simulation_comparison_paths = [
        "simulation_comparison/joint_angle_compare.png",
        "simulation_comparison/joint_angle_velocity_compare.png",
        "simulation_comparison/link_absolute_angular_velocity_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J1_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J2_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J3_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J5_position_components_compare.png",
        "simulation_comparison/joint_center_position_components_compare/J6_position_components_compare.png",
        "simulation_comparison/joint_center_position_axis_compare/J4_x_position_compare.png",
        "simulation_comparison/joint_center_position_axis_compare/J4_z_position_compare.png",
        "simulation_comparison/J4_joint_center_speed_compare.png",
        "simulation_comparison/joint_center_speed_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vx_velocity_compare.png",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vz_velocity_compare.png",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_ax_acceleration_compare.png",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_az_acceleration_compare.png",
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
    simulation_comparison_available = any(
        (output_dir / rel_path).is_file() for rel_path in simulation_comparison_paths
    )
    comparison_available = any((output_dir / rel_path).is_file() for rel_path in comparison_paths)
    if simulation_comparison_available:
        preferred_paths = simulation_comparison_paths
    elif comparison_available:
        preferred_paths = comparison_paths
    else:
        preferred_paths = theoretical_paths
    if acceleration_comparison_available and acceleration_comparison_path not in preferred_paths:
        preferred_paths = [*preferred_paths, acceleration_comparison_path]
    if j4_acceleration_comparison_available and j4_acceleration_comparison_path not in preferred_paths:
        preferred_paths = [*preferred_paths, j4_acceleration_comparison_path]
    reapply_passed_theory_check_markers(job)
    preferred_order = {name: index for index, name in enumerate(preferred_paths)}
    default_only_paths = {
        "simulation_comparison/J4_joint_center_speed_compare.png",
        j4_acceleration_comparison_path,
    }
    has_actual_comparison = (output_dir / "actual_joint_centers_and_velocities.csv").is_file()
    labels = {
        "simulation_comparison/joint_angle_compare.png": "理论/虚拟仿真/实际关节角度对比",
        "simulation_comparison/joint_angle_velocity_compare.png": "理论/虚拟仿真/实际关节角速度对比",
        "simulation_comparison/link_absolute_angular_velocity_compare.png": "理论/虚拟仿真/实际力臂绝对角速度对比",
        "simulation_comparison/joint_center_position_components_compare/J1_position_components_compare.png": "J1 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J2_position_components_compare.png": "J2 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J3_position_components_compare.png": "J3 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png": "J4 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J5_position_components_compare.png": "J5 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_components_compare/J6_position_components_compare.png": "J6 理论/虚拟仿真/实际位置分量对比",
        "simulation_comparison/joint_center_position_axis_compare/J4_x_position_compare.png": "J4 X 位置分量对比",
        "simulation_comparison/joint_center_position_axis_compare/J4_z_position_compare.png": "J4 Z 位置分量对比",
        "simulation_comparison/J4_joint_center_speed_compare.png": "J4 理论/虚拟仿真/实际关节中心总速度对比",
        "simulation_comparison/joint_center_speed_compare.png": "理论/虚拟仿真/实际关节中心总速度对比",
        "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 理论/虚拟仿真/实际速度分量对比",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vx_velocity_compare.png": "J4 X 速度分量对比",
        "simulation_comparison/joint_center_velocity_axis_compare/J4_vz_velocity_compare.png": "J4 Z 速度分量对比",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_ax_acceleration_compare.png": "J4 X 加速度分量对比",
        "simulation_comparison/joint_center_acceleration_axis_compare/J4_az_acceleration_compare.png": "J4 Z 加速度分量对比",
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
        "theoretical_virtual_joint_acceleration_compare.png": "理论/虚拟仿真关节加速度对比",
        "J4_theoretical_virtual_joint_acceleration_compare.png": "J4 理论/虚拟仿真关节中心加速度对比",
    }
    if simulation_comparison_available and not has_actual_comparison:
        labels.update(
            {
                "simulation_comparison/joint_angle_compare.png": "理论/虚拟仿真关节角度对比",
                "simulation_comparison/joint_angle_velocity_compare.png": "理论/虚拟仿真关节角速度对比",
                "simulation_comparison/link_absolute_angular_velocity_compare.png": "理论/虚拟仿真力臂绝对角速度对比",
                "simulation_comparison/joint_center_position_components_compare/J1_position_components_compare.png": "J1 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J2_position_components_compare.png": "J2 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J3_position_components_compare.png": "J3 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J4_position_components_compare.png": "J4 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J5_position_components_compare.png": "J5 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_components_compare/J6_position_components_compare.png": "J6 理论/虚拟仿真位置分量对比",
                "simulation_comparison/joint_center_position_axis_compare/J4_x_position_compare.png": "J4 X 位置分量对比",
                "simulation_comparison/joint_center_position_axis_compare/J4_z_position_compare.png": "J4 Z 位置分量对比",
                "simulation_comparison/J4_joint_center_speed_compare.png": "J4 理论/虚拟仿真关节中心总速度对比",
                "simulation_comparison/joint_center_speed_compare.png": "理论/虚拟仿真关节中心总速度对比",
                "simulation_comparison/joint_center_velocity_components_compare/J1_velocity_components_compare.png": "J1 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J2_velocity_components_compare.png": "J2 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J3_velocity_components_compare.png": "J3 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J4_velocity_components_compare.png": "J4 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J5_velocity_components_compare.png": "J5 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_components_compare/J6_velocity_components_compare.png": "J6 理论/虚拟仿真速度分量对比",
                "simulation_comparison/joint_center_velocity_axis_compare/J4_vx_velocity_compare.png": "J4 X 速度分量对比",
                "simulation_comparison/joint_center_velocity_axis_compare/J4_vz_velocity_compare.png": "J4 Z 速度分量对比",
                "simulation_comparison/joint_center_acceleration_axis_compare/J4_ax_acceleration_compare.png": "J4 X 加速度分量对比",
                "simulation_comparison/joint_center_acceleration_axis_compare/J4_az_acceleration_compare.png": "J4 Z 加速度分量对比",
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
                "url": kinematics_file_url(job["id"], rel_path, path),
                "type": "png",
                "category": artifact_category_for_path(rel_name),
                "order": preferred_order[rel_name],
                "defaultOnly": rel_name in default_only_paths,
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


def duration_from_motion_ends(ends):
    finite_ends = [float(value) for value in ends if math.isfinite(float(value))]
    return (max(finite_ends) if finite_ends else 0.0) + 1.0


def verify_theory_calculation(payload):
    if not CURRENT_KINEMATICS_JOB:
        raise RuntimeError("请先运行实验并生成理论结果。")

    job = CURRENT_KINEMATICS_JOB
    category = normalize_theory_category(payload.get("category"))
    meta = THEORY_CATEGORY_META[category]
    challenge = generate_theory_challenge(job, category)
    if not challenge:
        raise RuntimeError(f"尚未生成可用于验证的{meta['label']}题目，请先运行实验或调整运动参数。")

    challenge_id = payload.get("challengeId")
    if challenge_id and str(challenge_id) != str(challenge["id"]):
        raise ValueError("当前理论计算题目已更新，请刷新状态后再提交。")

    expected_value = challenge["expectedValue"]
    student_value = None
    abs_error = None
    tolerance = None
    student_position_mm = None
    expected_position_mm = None
    student_components = None
    expected_components = challenge.get("expectedComponents")
    component_errors = None
    component_tolerances = None

    if isinstance(expected_components, dict):
        raw_components = payload.get("studentComponents")
        if not isinstance(raw_components, dict):
            raw_components = payload.get("studentPositionMm")
        if not isinstance(raw_components, dict):
            raw_components = {
                "x": payload.get("studentX"),
                "z": payload.get("studentZ"),
            }
        try:
            student_components = {
                component: float(raw_components.get(component))
                for component in ("x", "z")
            }
        except Exception as exc:
            raise ValueError(f"{meta['label']}计算结果必须同时包含 X/Z 两个数字。") from exc
        component_errors = {
            component: abs(student_components[component] - float(expected_components[component]))
            for component in ("x", "z")
        }
        component_tolerances = {
            component: theory_tolerance(category, float(expected_components[component]))
            for component in ("x", "z")
        }
        passed = all(
            component_errors[component] <= component_tolerances[component] + 1e-12
            for component in ("x", "z")
        )
        abs_error = max(component_errors.values())
        tolerance = max(component_tolerances.values())
        if category == "position":
            expected_position_mm = challenge.get("expectedPositionMm")
            student_position_mm = {
                "x": student_components["x"],
                "z": student_components["z"],
            }
    else:
        try:
            raw_student_value = payload.get("studentValue")
            if raw_student_value is None:
                raw_student_value = payload.get("studentSpeedMmS")
            student_value = float(raw_student_value)
        except Exception as exc:
            raise ValueError("学生计算结果必须是数字。") from exc
        if category in {"velocity", "acceleration"} and student_value < 0:
            raise ValueError(f"{meta['label']}大小不能为负数。")

        abs_error = abs(student_value - expected_value)
        tolerance = theory_tolerance(category, expected_value)
        passed = abs_error <= tolerance + 1e-12

    result = {
        "ok": True,
        "passed": passed,
        "category": category,
        "categoryLabel": meta["label"],
        "challenge": public_theory_challenge(challenge),
        "joint": challenge["joint"],
        "requestedTimeS": challenge["timeS"],
        "matchedTimeS": challenge["timeS"],
        "triggerJoint": challenge.get("triggerJoint"),
        "triggerAngleDeg": challenge.get("triggerAngleDeg"),
        "valueLabel": challenge.get("valueLabel", meta["valueLabel"]),
        "unit": meta["unit"],
        "tolerancePolicy": meta["tolerancePolicy"],
    }
    if category == "position":
        result["studentPositionMm"] = student_position_mm
        result["studentComponents"] = student_components
    else:
        if student_components is not None:
            result["studentComponents"] = student_components
        else:
            result["studentValue"] = student_value

    if passed:
        unlocks, checks, _ = ensure_theory_state(job)
        unlocks[category] = True
        job["theory_unlocked"] = all(unlocks.values())
        if isinstance(expected_components, dict):
            result.update(
                {
                    "expectedPositionMm": expected_position_mm,
                    "expectedComponents": expected_components,
                    "componentErrors": component_errors,
                    "componentTolerances": component_tolerances,
                    "componentErrorsMm": component_errors if category == "position" else None,
                    "componentTolerancesMm": component_tolerances if category == "position" else None,
                    "absError": abs_error,
                    "tolerance": tolerance,
                    "message": f"{meta['label']}计算通过，当前分类理论曲线已解锁。",
                }
            )
        else:
            result.update(
                {
                    "expectedValue": expected_value,
                    "absError": abs_error,
                    "tolerance": tolerance,
                    "message": f"{meta['label']}计算通过，当前分类理论曲线已解锁。",
                }
            )
    else:
        result.update(
            {
                "message": f"{meta['label']}计算未通过，当前分类理论曲线暂不解锁。",
                "hints": [
                    "检查题目分类、单位和输入框单位是否一致。",
                    "检查是否使用了题目给出的触发关节角度对应的理论点。",
                    "当前题目需要同时检查 J4 的 X/Z 两个分量；速度题检查 omega x r 叠加，加速度题检查速度分量曲线差分。",
                    f"当前允许误差：{meta['tolerancePolicy']}",
                ],
            }
        )

    if category == "velocity":
        result["studentSpeedMmS"] = student_value
        if passed:
            result.update(
                {
                    "expectedSpeedMmS": expected_value,
                    "absErrorMmS": abs_error,
                    "toleranceMmS": tolerance,
                }
            )
    try:
        marked_artifact = generate_theory_check_marked_artifact(job, category, challenge, result)
        if marked_artifact:
            if isinstance(marked_artifact, list):
                result["markedArtifacts"] = marked_artifact
                result["markedArtifact"] = marked_artifact[0] if marked_artifact else None
            else:
                result["markedArtifact"] = marked_artifact
    except Exception as exc:
        result["markError"] = str(exc)
        job["theory_mark_error"] = str(exc)
        print(f"theory check mark generation failed: {exc}")
    unlocks, checks, _ = ensure_theory_state(job)
    checks[category] = result
    job["theory_checks"] = checks
    if category == "velocity":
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

    script = ROOT.parent / "robot" / "move_to_joint_angle.py"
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
        "--skip-tool-config",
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
    if payload.get("skipToolConfig"):
        command.append("--skip-tool-config")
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
    job_log_root = WORK_ROOT / "kinematics_job_logs"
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
        "theory_unlocks": {category: False for category in THEORY_CATEGORIES},
        "theory_checks": {category: None for category in THEORY_CATEGORIES},
        "theory_challenges": {category: None for category in THEORY_CATEGORIES},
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
    append_latest("实机状态", ["实机预检状态", "控制器状态快照"])
    append_latest("阻断原因", ["实机预检失败", "可能原因"])

    if "工具坐标系配置失败，错误码: 14" in str(log_text or ""):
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


def kinematics_status():
    sync_payload = sync_status_payload()
    if sync_payload and (sync_payload.get("running") or sync_payload.get("returnCode")):
        return sync_payload

    if not CURRENT_KINEMATICS_JOB:
        if sync_payload:
            return sync_payload
        if not restore_latest_completed_context():
            return {"running": False, "jobId": None}

    job = CURRENT_KINEMATICS_JOB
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

        if parsed.path.startswith("/api/acceleration_plot/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            plot_path = CURRENT_JOB["frame_dir"] / "joint_acceleration.png"
            if not plot_path.exists():
                generate_acceleration_plot(CURRENT_JOB["frame_dir"])
            file_response(self, plot_path, "image/png", "no-cache, max-age=0")
            return

        if parsed.path.startswith("/api/acceleration_csv/"):
            job_id = parsed.path.rsplit("/", 1)[-1]
            if not CURRENT_JOB or CURRENT_JOB["id"] != job_id:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_response(
                self,
                CURRENT_JOB["frame_dir"] / "joint_acceleration.csv",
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
