import argparse
import socket
import sys
import time
from datetime import datetime
from typing import List, Optional, Tuple

from akai_fr_xmlrpc.fr_status import RobotStatusPkg


DEFAULT_ROBOT_IP = "192.168.58.2"
DEFAULT_ROBOT_PORT = 8083
DEFAULT_SOCKET_TIMEOUT = 1.0
DEFAULT_REFRESH_INTERVAL = 0.1
NUM_JOINTS = 6


def recv_exact(sock: socket.socket, n: int) -> bytes:
    data = b""
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError("8083 连接已关闭，未接收到完整数据帧。")
        data += chunk
    return data


def find_frame_header(sock: socket.socket) -> bytes:
    while True:
        byte1 = recv_exact(sock, 1)
        if byte1[0] != 0x5A:
            continue

        byte2 = recv_exact(sock, 1)
        if byte2[0] == 0x5A:
            return b"\x5A\x5A"


def recv_one_status_payload(sock: socket.socket) -> Optional[bytes]:
    header = find_frame_header(sock)
    frame_count = recv_exact(sock, 1)
    length_bytes = recv_exact(sock, 2)
    data_len = int.from_bytes(length_bytes, "little")
    payload = recv_exact(sock, data_len)
    checksum = recv_exact(sock, 1)[0]

    checksum_calculated = sum(header + frame_count + length_bytes + payload) & 0xFF
    if checksum_calculated != checksum:
        return None
    return payload


def clear_screen() -> None:
    sys.stdout.write("\033[2J\033[H")


def format_torque_table(torque: List[float]) -> str:
    lines = []
    for index, value in enumerate(torque[:NUM_JOINTS], start=1):
        lines.append(f"J{index}: {value:>14.6f}")
    return "\n".join(lines)


def render(
    robot_ip: str,
    robot_port: int,
    torque: Optional[List[float]],
    status_line: str,
    frame_count: int,
) -> None:
    clear_screen()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    sys.stdout.write("FR5 实时关节力矩监视器\n")
    sys.stdout.write(f"IP: {robot_ip}:{robot_port}\n")
    sys.stdout.write(f"更新时间: {now}\n")
    sys.stdout.write(f"已接收有效帧: {frame_count}\n")
    sys.stdout.write(f"状态: {status_line}\n\n")

    if torque is None:
        sys.stdout.write("等待力矩数据...\n")
    else:
        sys.stdout.write(format_torque_table(torque))
        sys.stdout.write("\n")

    sys.stdout.write("\nCtrl+C 退出\n")
    sys.stdout.flush()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="实时显示 FR5 机械臂 8083 状态反馈中的六关节力矩。")
    parser.add_argument("--ip", default=DEFAULT_ROBOT_IP, help=f"机械臂 IP，默认 {DEFAULT_ROBOT_IP}")
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_ROBOT_PORT,
        help=f"8083 状态反馈端口，默认 {DEFAULT_ROBOT_PORT}",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_SOCKET_TIMEOUT,
        help=f"socket 超时时间，默认 {DEFAULT_SOCKET_TIMEOUT} s",
    )
    parser.add_argument(
        "--refresh",
        type=float,
        default=DEFAULT_REFRESH_INTERVAL,
        help=f"界面刷新间隔，默认 {DEFAULT_REFRESH_INTERVAL} s",
    )
    return parser.parse_args()


def open_status_socket(robot_ip: str, robot_port: int, timeout: float) -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    sock.connect((robot_ip, robot_port))
    return sock


def read_torque(sock: socket.socket) -> Optional[List[float]]:
    payload = recv_one_status_payload(sock)
    if payload is None:
        return None
    pkg = RobotStatusPkg.from_bytes(payload)
    return [float(value) for value in pkg.jt_cur_tor]


def run_monitor(robot_ip: str, robot_port: int, timeout: float, refresh_interval: float) -> None:
    if refresh_interval <= 0:
        raise ValueError("界面刷新间隔必须大于 0。")

    torque: Optional[List[float]] = None
    frame_count = 0
    next_render_t = 0.0

    render(robot_ip, robot_port, torque, "正在连接 8083 状态反馈端口", frame_count)
    sock = open_status_socket(robot_ip, robot_port, timeout)

    try:
        render(robot_ip, robot_port, torque, "已连接，正在读取数据", frame_count)
        while True:
            try:
                current_torque = read_torque(sock)
            except socket.timeout:
                current_torque = None
                status_line = "等待数据"
            else:
                if current_torque is None:
                    status_line = "校验失败，已丢弃当前帧"
                else:
                    torque = current_torque
                    frame_count += 1
                    status_line = "正常"

            now = time.perf_counter()
            if now >= next_render_t:
                render(robot_ip, robot_port, torque, status_line, frame_count)
                next_render_t = now + refresh_interval
    finally:
        sock.close()


def main() -> None:
    args = parse_args()
    try:
        run_monitor(args.ip, args.port, args.timeout, args.refresh)
    except KeyboardInterrupt:
        clear_screen()
        print("已退出实时关节力矩监视器。")
    except Exception as exc:
        print(f"实时关节力矩监视器异常退出: {exc}", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
