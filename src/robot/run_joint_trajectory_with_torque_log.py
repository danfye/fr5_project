import csv
import socket
import threading
import time
from pathlib import Path
from typing import List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from akai_fr_xmlrpc import AkaiFrXmlRPC
from akai_fr_xmlrpc.fr_status import RobotStatusPkg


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
STATUS_PERIOD_MS = 100
STATUS_SOCKET_TIMEOUT = 1.0
PLOT_SMOOTH_WINDOW = 15
OUTPUT_DIR_NAME = "力矩数据与图像"
ACTUAL_OUTPUT_DIR_NAME = "实际运动状况"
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


def make_output_paths(trajectory_path: Path, output_dir_name: str, suffix_label: str) -> Tuple[Path, Path]:
    base_name = f"{trajectory_path.stem}_{suffix_label}"
    output_dir = WORK_ROOT / output_dir_name
    output_dir.mkdir(parents=True, exist_ok=True)
    return (
        output_dir / (base_name + ".csv"),
        output_dir / (base_name + ".png"),
    )


def load_trajectory(path: Path) -> np.ndarray:
    trajectory = np.loadtxt(path, delimiter=",")
    if trajectory.ndim == 1:
        trajectory = trajectory.reshape(1, -1)
    if trajectory.shape[1] != 6:
        raise ValueError("轨迹文件必须是 6 列关节角数据。")
    return trajectory


class TorqueCollector:
    def __init__(self, robot_ip: str):
        log("TorqueCollector: 准备建立 8083 TCP 连接")
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(STATUS_SOCKET_TIMEOUT)
        self.sock.connect((robot_ip, 8083))
        log("TorqueCollector: 8083 TCP 连接成功")
        self.samples: List[Tuple[float, List[float]]] = []
        self.position_samples: List[Tuple[float, List[float]]] = []
        self.running = False
        self.start_time = 0.0
        self.thread = threading.Thread(target=self._worker, daemon=True)

    def start(self) -> None:
        log("TorqueCollector: 准备启动采集线程")
        self.start_time = time.perf_counter()
        self.running = True
        self.thread.start()
        log("TorqueCollector: 采集线程已启动")

    def _worker(self) -> None:
        while self.running:
            frame = self._recv_one_frame()
            if frame is None:
                continue

            current_t = time.perf_counter() - self.start_time
            _, _, payload = frame
            pkg = RobotStatusPkg.from_bytes(payload)
            self.samples.append((current_t, list(pkg.jt_cur_tor)))
            self.position_samples.append((current_t, [float(np.degrees(value)) for value in pkg.jt_cur_pos]))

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


def save_torque_csv(path: Path, samples: List[Tuple[float, List[float]]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", "j1_nm", "j2_nm", "j3_nm", "j4_nm", "j5_nm", "j6_nm"])
        for current_t, torque in samples:
            writer.writerow([f"{current_t:.6f}", *[f"{value:.6f}" for value in torque]])


def save_joint_position_csv(path: Path, samples: List[Tuple[float, List[float]]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s", "j1_deg", "j2_deg", "j3_deg", "j4_deg", "j5_deg", "j6_deg"])
        for current_t, joint_pos in samples:
            writer.writerow([f"{current_t:.6f}", *[f"{value:.6f}" for value in joint_pos]])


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


def save_torque_plot(
    path: Path,
    samples: List[Tuple[float, List[float]]],
    smooth_window: int,
) -> None:
    if not samples:
        raise RuntimeError("没有采集到力矩数据，无法生成图像。")

    time_list = [sample[0] for sample in samples]
    torque_history = [[] for _ in range(6)]
    for _, torque in samples:
        for i in range(6):
            torque_history[i].append(torque[i])

    fig, axes = plt.subplots(6, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if 6 == 1 else list(axes)
    for i, axis in enumerate(axes_list):
        smoothed = smooth_series(torque_history[i], smooth_window)
        axis.plot(time_list, torque_history[i], color="#C9C9C9", linewidth=0.8, alpha=0.35)
        axis.plot(time_list, smoothed, color="#1f77b4", linewidth=1.8)
        axis.set_ylabel(f"J{i + 1} (Nm)")
        axis.grid()
    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle("Joint Torque During Trajectory Execution")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def save_joint_position_plot(
    path: Path,
    samples: List[Tuple[float, List[float]]],
    smooth_window: int,
) -> None:
    if not samples:
        raise RuntimeError("没有采集到实际关节角度数据，无法生成图像。")

    time_list = [sample[0] for sample in samples]
    joint_history = [[] for _ in range(NUM_JOINTS)]
    for _, joint_pos in samples:
        for i in range(NUM_JOINTS):
            joint_history[i].append(joint_pos[i])

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)
    for i, axis in enumerate(axes_list):
        smoothed = smooth_series(joint_history[i], smooth_window)
        axis.plot(time_list, joint_history[i], color="#C9C9C9", linewidth=0.8, alpha=0.35)
        axis.plot(time_list, smoothed, color="#d62728", linewidth=1.8)
        axis.set_ylabel(f"J{i + 1} (deg)")
        axis.grid()
    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle("Actual Joint Trajectory")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main() -> None:
    trajectory_path = prompt_trajectory_path()
    robot_ip = prompt_with_default("机械臂IP", ROBOT_ARM_IP)
    global_speed = float(prompt_with_default("全局速度百分比", str(GLOBAL_SPEED)))
    plot_window = int(prompt_with_default("力矩图平滑窗口(奇数)", str(PLOT_SMOOTH_WINDOW)))
    if plot_window < 1:
        raise ValueError("力矩图平滑窗口必须大于 0。")

    trajectory = load_trajectory(trajectory_path)
    torque_csv_path, torque_plot_path = make_output_paths(trajectory_path, OUTPUT_DIR_NAME, "torque")
    actual_csv_path, actual_plot_path = make_output_paths(trajectory_path, ACTUAL_OUTPUT_DIR_NAME, "actual_joint")

    log(f"已读取轨迹文件: {trajectory_path}")
    log(f"轨迹点数量: {len(trajectory)}")
    log(f"轨迹起点: {trajectory[0].tolist()}")
    log(f"轨迹终点: {trajectory[-1].tolist()}")
    log(f"力矩数据将保存到: {torque_csv_path}")
    log(f"力矩图像将保存到: {torque_plot_path}")
    log(f"实际关节角数据将保存到: {actual_csv_path}")
    log(f"实际关节角图像将保存到: {actual_plot_path}")

    arm = AkaiFrXmlRPC(ip=robot_ip)
    torque_collector = None

    try:
        configure_tool(arm)

        arm.SetSpeed(global_speed)
        log(f"全局速度设置成功: {global_speed}%")

        target_joint_angle_deg = trajectory[0].tolist()
        vel = 30
        error_code = arm.MoveJ(target_joint_angle_deg, TOOL_ID, USER_ID, vel=vel)
        if error_code != 0:
            raise RuntimeError(f"移动到轨迹起点失败，错误码: {error_code}")
        log("已移动到轨迹起点")

        log("准备创建 TorqueCollector")
        torque_collector = TorqueCollector(robot_ip=robot_ip)
        log("TorqueCollector 创建成功")
        torque_collector.start()
        log("开始采集关节力矩")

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
        if torque_collector is not None:
            torque_collector.stop()
            log(f"力矩采集已停止，样本数: {len(torque_collector.samples)}")
            if torque_collector.samples:
                save_torque_csv(torque_csv_path, torque_collector.samples)
                save_torque_plot(torque_plot_path, torque_collector.samples, plot_window)
                log(f"力矩数据已保存: {torque_csv_path}")
                log(f"力矩图像已保存: {torque_plot_path}")
            if torque_collector.position_samples:
                save_joint_position_csv(actual_csv_path, torque_collector.position_samples)
                save_joint_position_plot(actual_plot_path, torque_collector.position_samples, plot_window)
                log(f"实际关节角数据已保存: {actual_csv_path}")
                log(f"实际关节角图像已保存: {actual_plot_path}")
        arm.CloseRPC()
        log("机械臂连接已关闭")


if __name__ == "__main__":
    main()
