import csv
import threading
import time
from pathlib import Path
from typing import List

import matplotlib.pyplot as plt
from akai_fr_xmlrpc import AkaiFrStatus, AkaiFrXmlRPC


SAMPLE_PERIOD = 0.008
NUM_JOINTS = 6
DEFAULT_ROBOT_IP = "192.168.58.2"
DEFAULT_GLOBAL_SPEED = 30.0
DEFAULT_OUTPUT_AXIS_POS = [0.0, 0.0, 0.0, 0.0]
STATUS_PERIOD_MS = 8

AXES_ID = 1
TCP = [0, 0, 195.36, 0.0, 0.0, -90.0]
AXES_TYPE = 0
INSTALL_TYPE = 0
TOOL_ID = AXES_ID
LOAD_NUM = 0
USER_ID = 0
CMD_TYPE = 1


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


def load_trajectory(path: Path) -> List[List[float]]:
    trajectory = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        for line_no, row in enumerate(reader, start=1):
            if not row:
                continue
            if len(row) != NUM_JOINTS:
                raise ValueError(f"第 {line_no} 行列数不是 {NUM_JOINTS}: {row}")
            try:
                values = [float(item) for item in row]
            except ValueError as exc:
                raise ValueError(f"第 {line_no} 行包含非数字内容: {row}") from exc
            trajectory.append(values)

    if not trajectory:
        raise ValueError("轨迹文件为空。")
    return trajectory


def configure_tool(arm: AkaiFrXmlRPC) -> None:
    error_code = arm.SetToolCoord(AXES_ID, TCP, AXES_TYPE, INSTALL_TYPE, TOOL_ID, LOAD_NUM)
    if error_code != 0:
        raise RuntimeError(f"工具坐标系配置失败，错误码: {error_code}")


def move_to_start_pose(arm: AkaiFrXmlRPC, start_pose: List[float]) -> None:
    error_code = arm.MoveJ(start_pose, TOOL_ID, USER_ID, vel=0)
    if error_code != 0:
        raise RuntimeError(f"移动到轨迹起点失败，错误码: {error_code}")


class TorquePlotter:
    def __init__(self, robot_ip: str):
        self.robot_status = AkaiFrStatus(ip_address=robot_ip, period_ms=STATUS_PERIOD_MS)
        self.robot_status.empty_cache()

        if not self.robot_status.update():
            raise RuntimeError("初始化力矩状态失败。")

        self.num_joints = len(self.robot_status.status.joint_torques)
        self.start_time = time.time()
        self.time_list: List[float] = []
        self.torque_history = [[] for _ in range(self.num_joints)]
        self.running = False
        self.thread = threading.Thread(target=self._worker, daemon=True)

        plt.ion()
        self.fig, axes = plt.subplots(self.num_joints, 1, figsize=(8, 10), sharex=True)
        self.axes = [axes] if self.num_joints == 1 else list(axes)
        self.lines = []
        for i, axis in enumerate(self.axes):
            line, = axis.plot([], [])
            axis.set_ylabel(f"J{i + 1} (Nm)")
            axis.grid()
            self.lines.append(line)
        self.axes[-1].set_xlabel("Time (s)")

    def start(self) -> None:
        self.running = True
        self.thread.start()

    def _worker(self) -> None:
        while self.running:
            if not self.robot_status.update():
                continue

            status = self.robot_status.status
            torque = status.joint_torques
            current_t = time.time() - self.start_time
            self.time_list.append(current_t)

            for i in range(self.num_joints):
                self.torque_history[i].append(torque[i])
                self.lines[i].set_data(self.time_list, self.torque_history[i])
                self.axes[i].relim()
                self.axes[i].autoscale_view()

            plt.pause(0.001)
            time.sleep(STATUS_PERIOD_MS / 1000.0)

    def stop(self) -> None:
        self.running = False
        if self.thread.is_alive():
            self.thread.join(timeout=2.0)
        self.robot_status.close()
        plt.ioff()
        plt.show()


def execute_servo_trajectory(arm: AkaiFrXmlRPC, trajectory: List[List[float]]) -> None:
    servo_started = False
    try:
        error_code = arm.ServoMoveStart(cmdType=CMD_TYPE)
        if error_code != 0:
            raise RuntimeError(f"伺服模式启动失败，错误码: {error_code}")
        servo_started = True

        for cmd_id, joint_angle_deg in enumerate(trajectory):
            error_code = arm.ServoJ(
                joint_angle_deg,
                DEFAULT_OUTPUT_AXIS_POS,
                cmdT=SAMPLE_PERIOD,
                id=cmd_id,
                cmdType=CMD_TYPE,
            )
            if error_code != 0:
                raise RuntimeError(f"第 {cmd_id + 1} 个轨迹点执行失败，错误码: {error_code}")
            time.sleep(SAMPLE_PERIOD)
    finally:
        if servo_started:
            end_error = arm.ServoMoveEnd(cmdType=CMD_TYPE)
            if end_error != 0:
                print(f"伺服模式结束失败，错误码: {end_error}")


def main() -> None:
    trajectory_path = prompt_trajectory_path()
    robot_ip = prompt_with_default("机械臂IP", DEFAULT_ROBOT_IP)
    global_speed_raw = prompt_with_default("全局速度百分比", str(DEFAULT_GLOBAL_SPEED))

    try:
        global_speed = float(global_speed_raw)
    except ValueError as exc:
        raise ValueError("全局速度必须是数字。") from exc
    if not 0 <= global_speed <= 100:
        raise ValueError("全局速度百分比必须在 0 到 100 之间。")

    trajectory = load_trajectory(trajectory_path)
    print(f"已读取轨迹文件: {trajectory_path}")
    print(f"轨迹点数量: {len(trajectory)}")
    print(f"轨迹起点: {trajectory[0]}")
    print(f"轨迹终点: {trajectory[-1]}")

    torque_plotter = TorquePlotter(robot_ip=robot_ip)
    arm = AkaiFrXmlRPC(ip=robot_ip)

    try:
        configure_tool(arm)
        print("工具坐标系配置成功")

        error_code = arm.SetSpeed(global_speed)
        if error_code != 0:
            raise RuntimeError(f"全局速度设置失败，错误码: {error_code}")
        print(f"全局速度设置成功: {global_speed}%")

        move_to_start_pose(arm, trajectory[0])
        print("已移动到轨迹起点")

        torque_plotter.start()
        print("开始实时读取并绘制关节力矩")

        execute_servo_trajectory(arm, trajectory)
        print("轨迹执行完成")
    finally:
        torque_plotter.stop()
        arm.CloseRPC()
        print("机械臂连接已关闭")


if __name__ == "__main__":
    main()
