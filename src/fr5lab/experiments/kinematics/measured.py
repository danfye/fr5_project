"""Measured joint-centre kinematics from 20004 frames, timed by the controller clock.

Joint angles and joint rates are the controller's readings (``jt_cur_pos``,
``actual_qd``). Joint-centre positions follow from the joint angles with fr5lab.model.
In the main CSV every derivative is a central difference on controller time, without
filtering: joint angular accelerations from ``actual_qd`` (guide eq. 4.2-8), joint-centre
velocities from the positions, and joint-centre accelerations from those velocities
(eq. 4.2-11b). The link angular velocities are built from ``actual_qd``. A second CSV
re-derives the motion by local quadratic fits on controller time (Savitzky–Golay,
``fr5lab.data.filtered_kinematics``): the double difference amplifies the encoder noise,
and the controller's own ``actual_qdd`` is a backward difference of ``actual_qd`` that is
noisier still (see docs/hardware/FR5实机物理量手册.md). Plots add a moving average for
display only.
"""
from __future__ import annotations

import csv
import json
import threading
import time
from pathlib import Path
from typing import List, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from fr5lab.data import (
    FILTER_HALF_WINDOW_S,
    KinematicsTable,
    central_difference,
    filtered_kinematics,
    smooth_series,
    write_kinematics_csv,
)
from fr5lab.experiments.kinematics.compare import FILTERED_KINEMATICS_CSV
from fr5lab.model import JOINT_NAMES, NUM_JOINTS, forward_kinematics
from fr5lab.rigid_body import link_angular_velocities, point_motion
from fr5lab.robot.state import StateFrame, StateReader, controller_seconds, increasing_in_time, write_state_csv

STATE_CSV = "actual_state_20004.csv"
JOINT_ANGLE_CSV = "actual_joint_angles.csv"
JOINT_RATE_CSV = "actual_joint_angle_velocities.csv"
KINEMATICS_CSV = "actual_joint_centers_and_velocities.csv"
LIVE_SPEED_JSON = "actual_live_speed.json"
COMPONENT_PLOT_DIR = "joint_center_velocity_components"

SAMPLING_DESCRIPTION = (
    "20004 实时状态，按控制器时间戳计时（零点为发出第一个 ServoJ 时收到的最新一帧）；"
    "关节角速度为控制器读数 actual_qd；关节角加速度、关节中心速度和加速度都是对控制器时间的中心差分"
    "（式 4.2-8、4.2-11b），该 CSV 不做滤波；另有对控制器时间做局部二次拟合（Savitzky–Golay）的 CSV，"
    "半窗口见“实测速度、加速度拟合半窗口”；图中平滑线只用于显示。"
)


def measured_table(frames: Sequence[StateFrame], origin: StateFrame) -> KinematicsTable:
    """Kinematics of every frame from ``origin`` on; repeated controller times are dropped."""
    frames = increasing_in_time([frame for frame in frames if frame.controller_time >= origin.controller_time])
    if len(frames) < 2:
        raise ValueError("ServoJ 开始后的 20004 状态帧少于 2 帧。")
    time_s = controller_seconds(frames, origin.controller_time)
    q_deg = np.array([frame.pkg.jt_cur_pos[:] for frame in frames], dtype=float)
    qd_deg_s = np.array([frame.pkg.actual_qd[:] for frame in frames], dtype=float)
    poses = [forward_kinematics(angles) for angles in q_deg]
    centers = np.array([pose.centers for pose in poses])
    velocities = central_difference(centers, time_s)
    return KinematicsTable(
        time_s=time_s,
        q_deg=q_deg,
        qd_deg_s=qd_deg_s,
        centers_mm=centers,
        velocities_mm_s=velocities,
        omegas_rad_s=np.array([link_angular_velocities(pose, rates) for pose, rates in zip(poses, qd_deg_s)]),
        qdd_deg_s2=central_difference(qd_deg_s, time_s),
        accelerations_mm_s2=central_difference(velocities, time_s),
    )


def center_speeds(frame: StateFrame) -> List[float]:
    """Joint-centre speeds of one frame from its joint angles and ``actual_qd`` (eq. 4.2-1c)."""
    pose = forward_kinematics(frame.pkg.jt_cur_pos[:])
    rates = np.array(frame.pkg.actual_qd[:], dtype=float)
    zeros = np.zeros(NUM_JOINTS)
    return [
        float(np.linalg.norm(point_motion(pose, rates, zeros, point=name).velocity)) for name in JOINT_NAMES
    ]


class LiveSpeedWriter:
    """Writes the latest joint-centre speeds to a JSON file for the web page while the arm moves."""

    def __init__(self, reader: StateReader, path: Path, interval_s: float = 0.1):
        self.reader = reader
        self.path = path
        self.interval_s = interval_s
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="fr5-live-speed", daemon=True)
        self._first_index = reader.mark()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)

    def _run(self) -> None:
        origin = None
        while not self._stop.wait(self.interval_s):
            frame = self.reader.latest()
            if frame is None:
                continue
            origin = origin or frame
            payload = {
                "time_s": (frame.controller_time - origin.controller_time).total_seconds(),
                "sample_count": self.reader.mark() - self._first_index,
                "actualMmS": center_speeds(frame),
                "updated_at": time.time(),
            }
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            temporary.replace(self.path)


def save_joint_series_csv(path: Path, time_s: np.ndarray, values: np.ndarray, suffix: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s"] + [f"j{index}_{suffix}" for index in range(1, NUM_JOINTS + 1)])
        for t, row in zip(time_s, values):
            writer.writerow([f"{t:.6f}", *[f"{value:.6f}" for value in row]])


def _save_series_figure(path: Path, time_s: np.ndarray, series: np.ndarray, labels: Sequence[str],
                        title: str, color: str, smooth_window: int) -> None:
    fig, axes = plt.subplots(len(labels), 1, figsize=(10, 12), sharex=True)
    for index, axis in enumerate(axes):
        axis.plot(time_s, series[:, index], color="#C9C9C9", linewidth=0.8, alpha=0.35)
        axis.plot(time_s, smooth_series(series[:, index], smooth_window), color=color, linewidth=1.8)
        axis.set_ylabel(labels[index])
        axis.grid()
    axes[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_center_velocity_component_plots(output_dir: Path, table: KinematicsTable, smooth_window: int) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    colors = (("#C9D8F0", "#1f77b4"), ("#F6D3B3", "#ff7f0e"), ("#C9E6C9", "#2ca02c"))
    for joint, name in enumerate(JOINT_NAMES):
        fig, axis = plt.subplots(1, 1, figsize=(10, 4))
        for component, (raw_color, smooth_color) in enumerate(colors):
            values = table.velocities_mm_s[:, joint, component]
            axis.plot(table.time_s, values, color=raw_color, linewidth=0.8, alpha=0.45)
            axis.plot(table.time_s, smooth_series(values, smooth_window),
                      label="v" + "xyz"[component], color=smooth_color, linewidth=1.6)
        axis.set_xlabel("Time (s)")
        axis.set_ylabel("Velocity (mm/s)")
        axis.set_title(f"{name} Actual Velocity Components")
        axis.grid()
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / f"{name}_velocity_components.png", dpi=150)
        plt.close(fig)


def write_measured_outputs(
    output_dir: Path,
    frames: Sequence[StateFrame],
    origin: Optional[StateFrame],
    smooth_window: int,
    plots: bool = True,
    accel_window_s: float = FILTER_HALF_WINDOW_S,
) -> Optional[Path]:
    """Write the raw 20004 CSV and, when the trajectory started, the measured tables and plots.

    Returns the measured kinematics CSV, or None if no ServoJ was sent. With ``plots`` (a run
    that was not stopped) the fitted CSV and the plots are written next to it; a stopped run
    keeps only the plain tables, since 8094 kills it 3 s after SIGTERM.
    """
    if not frames:
        return None
    write_state_csv(output_dir / STATE_CSV, frames, origin or frames[0])
    if origin is None:
        return None
    table = measured_table(frames, origin)
    save_joint_series_csv(output_dir / JOINT_ANGLE_CSV, table.time_s, table.q_deg, "deg")
    save_joint_series_csv(output_dir / JOINT_RATE_CSV, table.time_s, table.qd_deg_s, "deg_s")
    write_kinematics_csv(output_dir / KINEMATICS_CSV, table)
    if not plots:
        return output_dir / KINEMATICS_CSV
    try:
        write_kinematics_csv(output_dir / FILTERED_KINEMATICS_CSV, filtered_kinematics(table, accel_window_s))
    except ValueError as error:
        print(f"警告：没有写出拟合后的实测 CSV：{error}", flush=True)
    joint_labels = [f"J{index} " for index in range(1, NUM_JOINTS + 1)]
    _save_series_figure(output_dir / "actual_joint_angles.png", table.time_s, table.q_deg,
                        [label + "(deg)" for label in joint_labels], "Actual Joint Angles", "#1f77b4", smooth_window)
    _save_series_figure(output_dir / "actual_joint_angle_velocities.png", table.time_s, table.qd_deg_s,
                        [label + "(deg/s)" for label in joint_labels], "Actual Joint Angular Velocities",
                        "#1f77b4", smooth_window)
    _save_series_figure(output_dir / "actual_joint_center_speeds.png", table.time_s,
                        np.linalg.norm(table.velocities_mm_s, axis=2), [f"{name} mm/s" for name in JOINT_NAMES],
                        "Actual Joint Center Speeds", "#2ca02c", smooth_window)
    save_center_velocity_component_plots(output_dir / COMPONENT_PLOT_DIR, table, smooth_window)
    return output_dir / KINEMATICS_CSV
