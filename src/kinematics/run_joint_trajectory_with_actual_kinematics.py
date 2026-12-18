"""Real-arm side of the kinematics runner: 8083 joint-angle collection and the measured results.

The ServoJ loop itself lives in run_kinematics_experiment_sync_ready.py. This module
reads joint angles from the controller's 8083 status port while the trajectory runs,
derives joint-centre positions and velocities from them with fr5lab.model, and saves
the measured CSV files and plots.
"""

import csv
import socket
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

try:
    from akai_fr_xmlrpc import AkaiFrXmlRPC
    from akai_fr_xmlrpc.fr_status import RobotStatusPkg
except ImportError:
    # Vendor SDK absent: fall back to the in-repo stub under src/sim/akai_fr_xmlrpc.
    import sys

    sys.path.append(str(Path(__file__).resolve().parents[1] / "sim"))
    from akai_fr_xmlrpc import AkaiFrXmlRPC
    from akai_fr_xmlrpc.fr_status import RobotStatusPkg

from fr5lab.data import KinematicsTable, write_kinematics_csv
from fr5lab.model import JOINT_NAMES, NUM_JOINTS, TOOL_LENGTH_MM, forward_kinematics
from fr5lab.rigid_body import link_angular_velocities

ROBOT_ARM_IP = "192.168.58.2"
GLOBAL_SPEED = 30.0

AXES_ID = 1
TCP = [0, 0, TOOL_LENGTH_MM, 0.0, 0.0, -90.0]
AXES_TYPE = 0
INSTALL_TYPE = 0
TOOL_ID = AXES_ID
LOAD_NUM = 0
USER_ID = 0

CMD_TYPE = 1
CMD_T = 0.008
AXIS_POS = [0, 0, 0, 0]
STATUS_SOCKET_TIMEOUT = 1.0

Samples = List[Tuple[float, List[float]]]


def log(message: str) -> None:
    print(message, flush=True)


class ActualJointCollector:
    def __init__(self, robot_ip: str):
        log("ActualJointCollector: 准备建立 8083 TCP 连接")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(STATUS_SOCKET_TIMEOUT)
        self.sock.connect((robot_ip, 8083))
        log("ActualJointCollector: 8083 TCP 连接成功")
        self.position_samples: Samples = []
        self.last_status_pkg = None
        self.running = False
        self.start_time = 0.0
        self.thread = threading.Thread(target=self._worker, daemon=True)

    def start(self) -> None:
        log("ActualJointCollector: 准备启动采集线程")
        self.start_time = time.perf_counter()
        self.running = True
        self.thread.start()
        log("ActualJointCollector: 采集线程已启动")

    def _worker(self) -> None:
        while self.running:
            frame = self._recv_one_frame()
            if frame is None:
                continue

            current_t = time.perf_counter() - self.start_time
            _, _, payload = frame
            pkg = RobotStatusPkg.from_bytes(payload)
            self.last_status_pkg = pkg
            # 8083 reports joint positions in degrees already; converting again would scale them by 57.3.
            self.position_samples.append((current_t, [float(value) for value in pkg.jt_cur_pos]))

    def _recv_exact(self, n: int) -> bytes:
        data = b""
        while len(data) < n and self.running:
            chunk = self.sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError("8083 连接已关闭。")
            data += chunk
        return data

    def _find_frame_header(self) -> bytes:
        while self.running:
            byte1 = self._recv_exact(1)
            if not byte1:
                return b""
            if byte1[0] != 0x5A:
                continue
            byte2 = self._recv_exact(1)
            if byte2 and byte2[0] == 0x5A:
                return b"\x5A\x5A"
        return b""

    def _recv_one_frame(self):
        try:
            header = self._find_frame_header()
            if header != b"\x5A\x5A":
                return None
            frame_cnt = self._recv_exact(1)
            len_bytes = self._recv_exact(2)
            data_len = int.from_bytes(len_bytes, "little")
            payload = self._recv_exact(data_len)
            checksum = self._recv_exact(1)[0]

            checksum_calculated = sum(header + frame_cnt + len_bytes + payload) & 0xFF
            if checksum_calculated != checksum:
                return None
            return frame_cnt[0], data_len, payload
        except (socket.timeout, socket.error, OSError, ConnectionError):
            return None

    def stop(self) -> None:
        self.running = False
        try:
            self.sock.close()
        except OSError:
            pass
        if self.thread.is_alive():
            self.thread.join(timeout=2.0)


def configure_tool(arm: AkaiFrXmlRPC) -> None:
    error_code = arm.SetToolCoord(AXES_ID, TCP, AXES_TYPE, INSTALL_TYPE, TOOL_ID, LOAD_NUM)
    log(f"错误码: {error_code}")
    if error_code != 0:
        raise RuntimeError(f"工具坐标系配置失败，错误码: {error_code}")
    log("工具坐标系配置成功")


def smooth_series(values: np.ndarray, window_size: int) -> np.ndarray:
    """Centred moving average with edge padding; windows are forced odd."""
    values = np.asarray(values, dtype=float)
    window_size = min(window_size, len(values))
    if window_size % 2 == 0:
        window_size -= 1
    if window_size < 3:
        return values.copy()
    pad = window_size // 2
    padded = np.pad(values, (pad, pad), mode="edge")
    return np.convolve(padded, np.ones(window_size) / window_size, mode="valid")


def backward_difference(values: np.ndarray, time_s: np.ndarray) -> np.ndarray:
    """(x[k] - x[k-1]) / (t[k] - t[k-1]) along axis 0; zero for the first sample and for non-increasing time."""
    result = np.zeros_like(values)
    dt = np.diff(time_s)
    valid = dt > 0
    shape = (-1,) + (1,) * (values.ndim - 1)
    steps = np.where(valid, dt, 1.0).reshape(shape)
    result[1:] = np.where(valid.reshape(shape), np.diff(values, axis=0) / steps, 0.0)
    return result


def measured_table(samples: Samples) -> KinematicsTable:
    """Joint-centre kinematics from sampled joint angles; rates are backward differences on PC time."""
    time_s = np.array([sample[0] for sample in samples])
    q_deg = np.array([sample[1] for sample in samples], dtype=float)
    qd_deg_s = backward_difference(q_deg, time_s)
    poses = [forward_kinematics(angles) for angles in q_deg]
    centers = np.array([pose.centers for pose in poses])
    return KinematicsTable(
        time_s=time_s,
        q_deg=q_deg,
        qd_deg_s=qd_deg_s,
        centers_mm=centers,
        velocities_mm_s=backward_difference(centers, time_s),
        omegas_rad_s=np.array([link_angular_velocities(pose, rates) for pose, rates in zip(poses, qd_deg_s)]),
    )


def save_joint_series_csv(path: Path, time_s: np.ndarray, values: np.ndarray, suffix: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s"] + [f"j{index}_{suffix}" for index in range(1, NUM_JOINTS + 1)])
        for t, row in zip(time_s, values):
            writer.writerow([f"{t:.6f}", *[f"{value:.6f}" for value in row]])


def save_joint_series_plot(
    path: Path,
    time_s: np.ndarray,
    values: np.ndarray,
    title: str,
    ylabel_suffix: str,
    smooth_window: int,
) -> None:
    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    for index, axis in enumerate(axes):
        axis.plot(time_s, values[:, index], color="#C9C9C9", linewidth=0.8, alpha=0.35)
        axis.plot(time_s, smooth_series(values[:, index], smooth_window), color="#1f77b4", linewidth=1.8)
        axis.set_ylabel(f"J{index + 1} {ylabel_suffix}")
        axis.grid()
    axes[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_center_speed_plot(path: Path, table: KinematicsTable, smooth_window: int) -> None:
    speeds = np.linalg.norm(table.velocities_mm_s, axis=2)
    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    for joint, axis in enumerate(axes):
        axis.plot(table.time_s, speeds[:, joint], color="#C9C9C9", linewidth=0.8, alpha=0.35)
        axis.plot(table.time_s, smooth_series(speeds[:, joint], smooth_window), color="#2ca02c", linewidth=1.8)
        axis.set_ylabel(f"{JOINT_NAMES[joint]} mm/s")
        axis.grid()
    axes[-1].set_xlabel("Time (s)")
    fig.suptitle("Actual Joint Center Speeds")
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


def save_metadata(
    path: Path,
    trajectory_path: Path,
    robot_ip: str,
    global_speed: float,
    trajectory: np.ndarray,
    sample_count: int,
) -> None:
    path.write_text(
        "\n".join(
            [
                "运动学实际结果元数据",
                "",
                "说明：关节中心位置和速度基于 fr5lab.model 已确认关节中心模型，由 8083 关节角按 PC 时间后向差分得到。",
                f"轨迹文件: {trajectory_path}",
                f"机械臂 IP: {robot_ip}",
                f"全局速度百分比: {global_speed}",
                f"轨迹点数量: {len(trajectory)}",
                f"采集样本数: {sample_count}",
                f"轨迹起点: {trajectory[0].tolist()}",
                f"轨迹终点: {trajectory[-1].tolist()}",
                f"ServoJ cmdT: {CMD_T}",
                f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def save_all_results(
    output_dir: Path,
    trajectory_path: Path,
    robot_ip: str,
    global_speed: float,
    trajectory: np.ndarray,
    samples: Samples,
    plot_window: int,
) -> None:
    if not samples:
        raise RuntimeError("没有采集到实际关节角度数据。")

    table = measured_table(samples)
    actual_joint_csv = output_dir / "actual_joint_angles.csv"
    actual_joint_velocity_csv = output_dir / "actual_joint_angle_velocities.csv"
    actual_kinematics_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    actual_joint_plot = output_dir / "actual_joint_angles.png"
    actual_joint_velocity_plot = output_dir / "actual_joint_angle_velocities.png"
    center_speed_plot = output_dir / "actual_joint_center_speeds.png"
    component_dir = output_dir / "joint_center_velocity_components"
    metadata_path = output_dir / "metadata.txt"

    save_joint_series_csv(actual_joint_csv, table.time_s, table.q_deg, "deg")
    save_joint_series_csv(actual_joint_velocity_csv, table.time_s, table.qd_deg_s, "deg_s")
    write_kinematics_csv(actual_kinematics_csv, table)
    save_joint_series_plot(actual_joint_plot, table.time_s, table.q_deg, "Actual Joint Angles", "(deg)", plot_window)
    save_joint_series_plot(
        actual_joint_velocity_plot,
        table.time_s,
        table.qd_deg_s,
        "Actual Joint Angular Velocities",
        "(deg/s)",
        plot_window,
    )
    save_center_speed_plot(center_speed_plot, table, plot_window)
    save_center_velocity_component_plots(component_dir, table, plot_window)
    save_metadata(metadata_path, trajectory_path, robot_ip, global_speed, trajectory, len(samples))

    log(f"实际关节角 CSV: {actual_joint_csv}")
    log(f"实际关节角速度 CSV: {actual_joint_velocity_csv}")
    log(f"实际关节中心与速度 CSV: {actual_kinematics_csv}")
    log(f"实际关节角图片: {actual_joint_plot}")
    log(f"实际关节角速度图片: {actual_joint_velocity_plot}")
    log(f"实际关节中心合速度图片: {center_speed_plot}")
    log(f"实际关节中心 XYZ 速度分量图片目录: {component_dir}")
    log(f"元数据文件: {metadata_path}")
