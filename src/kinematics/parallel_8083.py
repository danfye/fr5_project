"""Temporary 8083 joint-angle collector for the one parallel check against 20004.

This is the collector the kinematics runner used before switching to 20004, kept unchanged
(PC receive time, 1-byte checksum read) so the parallel run in stage 3 of
docs/planning/正式研究准备_重构计划.md compares against the old sampling. Delete it after that run.
"""

import csv
import socket
import threading
import time
from pathlib import Path
from typing import List, Tuple

from akai_fr_xmlrpc.fr_status import RobotStatusPkg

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


def write_samples(path: Path, collector: ActualJointCollector, origin_pc_time_s: float) -> None:
    """8083 joint angles; ``time_s`` is PC time after the PC time of the 20004 origin frame."""
    offset = collector.start_time - origin_pc_time_s
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s"] + [f"j{index}_deg" for index in range(1, 7)])
        for t, angles in collector.position_samples:
            writer.writerow([f"{t + offset:.6f}", *[f"{value:.6f}" for value in angles]])
