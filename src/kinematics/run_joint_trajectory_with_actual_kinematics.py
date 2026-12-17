import csv
import socket
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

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

from calculate_fr5_joint_centers_draft import (
    JOINT_NAMES,
    Vector,
    calculate_joint_centers,
    norm,
    vsub,
)


ROBOT_ARM_IP = "192.168.58.2"
GLOBAL_SPEED = 30.0

AXES_ID = 1
TCP = [0, 0, 195.36, 0.0, 0.0, -90.0]
AXES_TYPE = 0
INSTALL_TYPE = 0
TOOL_ID = AXES_ID
LOAD_NUM = 0
USER_ID = 0

CMD_TYPE = 1
CMD_T = 0.008
AXIS_POS = [0, 0, 0, 0]
STATUS_SOCKET_TIMEOUT = 1.0
PLOT_SMOOTH_WINDOW = 15
OUTPUT_DIR_NAME = "运动学实际结果"
NUM_JOINTS = 6
PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"


def log(message: str) -> None:
    print(message, flush=True)


def prompt_with_default(label: str, default: str) -> str:
    raw = input(f"{label} (默认 {default}): ").strip()
    return raw or default


def prompt_trajectory_path() -> Path:
    while True:
        raw = input("轨迹文件路径: ").strip()
        if not raw:
            print("轨迹文件路径不能为空。")
            continue
        path = Path(raw).expanduser()
        if not path.is_file():
            print(f"文件不存在: {path}")
            continue
        return path


def load_trajectory(path: Path) -> np.ndarray:
    trajectory = np.loadtxt(path, delimiter=",")
    if trajectory.ndim == 1:
        trajectory = trajectory.reshape(1, -1)
    if trajectory.shape[1] != NUM_JOINTS:
        raise ValueError("轨迹文件必须是 6 列关节角数据。")
    return trajectory


def create_output_dir(trajectory_path: Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = WORK_ROOT / OUTPUT_DIR_NAME / f"{trajectory_path.stem}_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


class ActualJointCollector:
    def __init__(self, robot_ip: str):
        log("ActualJointCollector: 准备建立 8083 TCP 连接")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(STATUS_SOCKET_TIMEOUT)
        self.sock.connect((robot_ip, 8083))
        log("ActualJointCollector: 8083 TCP 连接成功")
        self.position_samples: List[Tuple[float, List[float]]] = []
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
            # Current FR5 8083 feedback returns joint positions in degrees in this project setup.
            # Do not apply np.degrees() here, or the actual angles become 57.2958x too large.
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


def smooth_series(values: List[float], window_size: int) -> List[float]:
    if window_size <= 1 or len(values) <= 2:
        return values[:]

    window_size = min(window_size, len(values))
    if window_size % 2 == 0:
        window_size -= 1
    if window_size < 3:
        return values[:]

    kernel = np.ones(window_size, dtype=float) / window_size
    pad_left = window_size // 2
    pad_right = window_size - 1 - pad_left
    padded = np.pad(np.asarray(values, dtype=float), (pad_left, pad_right), mode="edge")
    smoothed = np.convolve(padded, kernel, mode="valid")
    return smoothed.tolist()


def calculate_joint_angle_velocity_samples(
    samples: List[Tuple[float, List[float]]],
) -> List[Tuple[float, List[float]]]:
    velocity_samples = []
    previous_t = None
    previous_angles = None
    for current_t, joint_angles in samples:
        if previous_t is None or previous_angles is None:
            velocity_samples.append((current_t, [0.0] * NUM_JOINTS))
        else:
            dt = current_t - previous_t
            if dt <= 0:
                velocity_samples.append((current_t, [0.0] * NUM_JOINTS))
            else:
                velocity_samples.append(
                    (
                        current_t,
                        [
                            (joint_angles[index] - previous_angles[index]) / dt
                            for index in range(NUM_JOINTS)
                        ],
                    )
                )
        previous_t = current_t
        previous_angles = joint_angles
    return velocity_samples


def calculate_center_rows(samples: List[Tuple[float, List[float]]]) -> List[Dict[str, Vector]]:
    return [calculate_joint_centers(joint_angles) for _, joint_angles in samples]


def calculate_center_velocity_rows(
    samples: List[Tuple[float, List[float]]],
    center_rows: List[Dict[str, Vector]],
) -> List[Dict[str, Vector]]:
    velocity_rows = []
    previous_t = None
    previous_centers = None
    for sample_index, (current_t, _) in enumerate(samples):
        centers = center_rows[sample_index]
        row = {}
        for joint_name in JOINT_NAMES:
            if previous_t is None or previous_centers is None:
                row[joint_name] = (0.0, 0.0, 0.0)
            else:
                dt = current_t - previous_t
                if dt <= 0:
                    row[joint_name] = (0.0, 0.0, 0.0)
                else:
                    displacement = vsub(centers[joint_name], previous_centers[joint_name])
                    row[joint_name] = (
                        displacement[0] / dt,
                        displacement[1] / dt,
                        displacement[2] / dt,
                    )
        velocity_rows.append(row)
        previous_t = current_t
        previous_centers = centers
    return velocity_rows


def calculate_center_speed_rows(velocity_rows: List[Dict[str, Vector]]) -> List[Dict[str, float]]:
    speed_rows = []
    for velocities in velocity_rows:
        row = {}
        for joint_name in JOINT_NAMES:
            row[joint_name] = norm(velocities[joint_name])
        speed_rows.append(row)
    return speed_rows


def save_actual_joint_csv(path: Path, samples: List[Tuple[float, List[float]]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", "j1_deg", "j2_deg", "j3_deg", "j4_deg", "j5_deg", "j6_deg"])
        for current_t, joint_pos in samples:
            writer.writerow([f"{current_t:.6f}", *[f"{value:.6f}" for value in joint_pos]])


def save_joint_angle_velocity_csv(path: Path, samples: List[Tuple[float, List[float]]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", "j1_deg_s", "j2_deg_s", "j3_deg_s", "j4_deg_s", "j5_deg_s", "j6_deg_s"])
        for current_t, velocities in samples:
            writer.writerow([f"{current_t:.6f}", *[f"{value:.6f}" for value in velocities]])


def save_actual_kinematics_csv(
    path: Path,
    samples: List[Tuple[float, List[float]]],
    angle_velocity_samples: List[Tuple[float, List[float]]],
    center_rows: List[Dict[str, Vector]],
    center_velocity_rows: List[Dict[str, Vector]],
    center_speed_rows: List[Dict[str, float]],
) -> None:
    fieldnames = ["time_s"]
    fieldnames.extend(f"q{index}_deg" for index in range(1, NUM_JOINTS + 1))
    fieldnames.extend(f"q{index}_deg_s" for index in range(1, NUM_JOINTS + 1))
    for joint_name in JOINT_NAMES:
        fieldnames.extend([f"{joint_name}_x_mm", f"{joint_name}_y_mm", f"{joint_name}_z_mm"])
    for joint_name in JOINT_NAMES:
        fieldnames.extend(
            [
                f"{joint_name}_vx_mm_s",
                f"{joint_name}_vy_mm_s",
                f"{joint_name}_vz_mm_s",
            ]
        )
    for joint_name in JOINT_NAMES:
        fieldnames.append(f"{joint_name}_speed_mm_s")

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row_index, (current_t, joint_angles) in enumerate(samples):
            row = {"time_s": f"{current_t:.6f}"}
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
            writer.writerow(row)


def save_joint_series_plot(
    path: Path,
    samples: List[Tuple[float, List[float]]],
    title: str,
    ylabel_suffix: str,
    smooth_window: int,
) -> None:
    if not samples:
        raise RuntimeError("没有采集到数据，无法生成图像。")

    time_list = [sample[0] for sample in samples]
    history = [[] for _ in range(NUM_JOINTS)]
    for _, values in samples:
        for index in range(NUM_JOINTS):
            history[index].append(values[index])

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)
    for index, axis in enumerate(axes_list):
        smoothed = smooth_series(history[index], smooth_window)
        axis.plot(time_list, history[index], color="#C9C9C9", linewidth=0.8, alpha=0.35)
        axis.plot(time_list, smoothed, color="#1f77b4", linewidth=1.8)
        axis.set_ylabel(f"J{index + 1} {ylabel_suffix}")
        axis.grid()
    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle(title)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_center_speed_plot(
    path: Path,
    samples: List[Tuple[float, List[float]]],
    center_speed_rows: List[Dict[str, float]],
    smooth_window: int,
) -> None:
    time_values = [sample[0] for sample in samples]

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)
    for joint_index, joint_name in enumerate(JOINT_NAMES):
        speeds = [row[joint_name] for row in center_speed_rows]
        smoothed = smooth_series(speeds, smooth_window)
        axes_list[joint_index].plot(time_values, speeds, color="#C9C9C9", linewidth=0.8, alpha=0.35)
        axes_list[joint_index].plot(time_values, smoothed, color="#2ca02c", linewidth=1.8)
        axes_list[joint_index].set_ylabel(f"{joint_name} mm/s")
        axes_list[joint_index].grid()

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle("Actual Draft Joint Center Speeds")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_center_velocity_component_plots(
    output_dir: Path,
    samples: List[Tuple[float, List[float]]],
    center_velocity_rows: List[Dict[str, Vector]],
    smooth_window: int,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    time_values = [sample[0] for sample in samples]

    for joint_name in JOINT_NAMES:
        vx_values = [row[joint_name][0] for row in center_velocity_rows]
        vy_values = [row[joint_name][1] for row in center_velocity_rows]
        vz_values = [row[joint_name][2] for row in center_velocity_rows]

        fig, axis = plt.subplots(1, 1, figsize=(10, 4))
        axis.plot(time_values, vx_values, color="#C9D8F0", linewidth=0.8, alpha=0.45)
        axis.plot(time_values, vy_values, color="#F6D3B3", linewidth=0.8, alpha=0.45)
        axis.plot(time_values, vz_values, color="#C9E6C9", linewidth=0.8, alpha=0.45)
        axis.plot(time_values, smooth_series(vx_values, smooth_window), label="vx", color="#1f77b4", linewidth=1.6)
        axis.plot(time_values, smooth_series(vy_values, smooth_window), label="vy", color="#ff7f0e", linewidth=1.6)
        axis.plot(time_values, smooth_series(vz_values, smooth_window), label="vz", color="#2ca02c", linewidth=1.6)
        axis.set_xlabel("Time (s)")
        axis.set_ylabel("Velocity (mm/s)")
        axis.set_title(f"{joint_name} Actual Draft Velocity Components")
        axis.grid()
        axis.legend()
        fig.tight_layout()
        fig.savefig(output_dir / f"{joint_name}_velocity_components.png", dpi=150)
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
                "说明：关节中心位置和速度基于 calculate_fr5_joint_centers_draft.py 草稿运动学模型，尚未经过官方参数或实机验证。",
                f"轨迹文件: {trajectory_path}",
                f"机械臂 IP: {robot_ip}",
                f"全局速度百分比: {global_speed}",
                f"轨迹点数量: {len(trajectory)}",
                f"采集样本数: {sample_count}",
                f"轨迹起点: {trajectory[0].tolist()}",
                f"轨迹终点: {trajectory[-1].tolist()}",
                f"ServoJ cmdT: {CMD_T}",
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
    samples: List[Tuple[float, List[float]]],
    plot_window: int,
) -> None:
    if not samples:
        raise RuntimeError("没有采集到实际关节角度数据。")

    angle_velocity_samples = calculate_joint_angle_velocity_samples(samples)
    center_rows = calculate_center_rows(samples)
    center_velocity_rows = calculate_center_velocity_rows(samples, center_rows)
    center_speed_rows = calculate_center_speed_rows(center_velocity_rows)

    actual_joint_csv = output_dir / "actual_joint_angles.csv"
    actual_joint_velocity_csv = output_dir / "actual_joint_angle_velocities.csv"
    actual_kinematics_csv = output_dir / "actual_joint_centers_and_velocities.csv"
    actual_joint_plot = output_dir / "actual_joint_angles.png"
    actual_joint_velocity_plot = output_dir / "actual_joint_angle_velocities.png"
    center_speed_plot = output_dir / "actual_joint_center_speeds.png"
    component_dir = output_dir / "joint_center_velocity_components"
    metadata_path = output_dir / "metadata.txt"

    save_actual_joint_csv(actual_joint_csv, samples)
    save_joint_angle_velocity_csv(actual_joint_velocity_csv, angle_velocity_samples)
    save_actual_kinematics_csv(
        actual_kinematics_csv,
        samples,
        angle_velocity_samples,
        center_rows,
        center_velocity_rows,
        center_speed_rows,
    )
    save_joint_series_plot(actual_joint_plot, samples, "Actual Joint Angles", "(deg)", plot_window)
    save_joint_series_plot(
        actual_joint_velocity_plot,
        angle_velocity_samples,
        "Actual Joint Angular Velocities",
        "(deg/s)",
        plot_window,
    )
    save_center_speed_plot(center_speed_plot, samples, center_speed_rows, plot_window)
    save_center_velocity_component_plots(component_dir, samples, center_velocity_rows, plot_window)
    save_metadata(metadata_path, trajectory_path, robot_ip, global_speed, trajectory, len(samples))

    log(f"实际关节角 CSV: {actual_joint_csv}")
    log(f"实际关节角速度 CSV: {actual_joint_velocity_csv}")
    log(f"实际关节中心与速度 CSV: {actual_kinematics_csv}")
    log(f"实际关节角图片: {actual_joint_plot}")
    log(f"实际关节角速度图片: {actual_joint_velocity_plot}")
    log(f"实际关节中心合速度图片: {center_speed_plot}")
    log(f"实际关节中心 XYZ 速度分量图片目录: {component_dir}")
    log(f"元数据文件: {metadata_path}")


def main() -> None:
    trajectory_path = prompt_trajectory_path()
    robot_ip = prompt_with_default("机械臂IP", ROBOT_ARM_IP)
    global_speed = float(prompt_with_default("全局速度百分比", str(GLOBAL_SPEED)))
    plot_window = int(prompt_with_default("图像平滑窗口(奇数)", str(PLOT_SMOOTH_WINDOW)))
    if plot_window < 1:
        raise ValueError("图像平滑窗口必须大于 0。")

    trajectory = load_trajectory(trajectory_path)
    output_dir = create_output_dir(trajectory_path)

    log(f"已读取轨迹文件: {trajectory_path}")
    log(f"轨迹点数量: {len(trajectory)}")
    log(f"轨迹起点: {trajectory[0].tolist()}")
    log(f"轨迹终点: {trajectory[-1].tolist()}")
    log(f"运动学实际结果将保存到: {output_dir}")
    log("说明：关节中心位置和速度基于草稿运动学模型，尚未经过最终验证。")

    arm = AkaiFrXmlRPC(ip=robot_ip)
    collector = None

    try:
        configure_tool(arm)

        arm.SetSpeed(global_speed)
        log(f"全局速度设置成功: {global_speed}%")

        target_joint_angle_deg = trajectory[0].tolist()
        move_to_start_vel = 30
        error_code = arm.MoveJ(target_joint_angle_deg, TOOL_ID, USER_ID, vel=move_to_start_vel)
        if error_code != 0:
            raise RuntimeError(f"移动到轨迹起点失败，错误码: {error_code}")
        log("已移动到轨迹起点")

        collector = ActualJointCollector(robot_ip=robot_ip)
        collector.start()
        log("开始采集实际关节角度")

        error_code = arm.ServoMoveStart(cmdType=CMD_TYPE)
        if error_code != 0:
            raise RuntimeError(f"伺服位置控制开始失败，错误码: {error_code}")
        log("伺服模式启动成功")

        cmd_id = 0
        for joint_angle_deg in trajectory:
            error_code = arm.ServoJ(joint_angle_deg.tolist(), AXIS_POS, cmdT=CMD_T, id=cmd_id, cmdType=CMD_TYPE)
            if error_code != 0:
                raise RuntimeError(f"第 {cmd_id + 1} 个轨迹点执行失败，错误码: {error_code}")
            cmd_id += 1
            time.sleep(CMD_T)

        error_code = arm.ServoMoveEnd(cmdType=CMD_TYPE)
        if error_code != 0:
            raise RuntimeError(f"伺服位置控制结束失败，错误码: {error_code}")
        log("轨迹执行完成")
    finally:
        if collector is not None:
            collector.stop()
            log(f"实际关节角采集已停止，样本数: {len(collector.position_samples)}")
            if collector.position_samples:
                save_all_results(
                    output_dir,
                    trajectory_path,
                    robot_ip,
                    global_speed,
                    trajectory,
                    collector.position_samples,
                    plot_window,
                )
        arm.CloseRPC()
        log("机械臂连接已关闭")


if __name__ == "__main__":
    main()
