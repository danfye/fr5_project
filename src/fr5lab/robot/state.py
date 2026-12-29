"""Reader for the controller's 20004 realtime state stream.

A frame is ``0x5A 0x5A``, a frame counter (uint8), ``data_len`` (uint16, little endian),
``data_len`` payload bytes and a checksum (uint16, little endian): the low 16 bits of the
byte sum of everything before it. The payload layout is the vendored SDK's
``RobotStatePkg`` (controller v3.9.4: 1229 payload bytes, 1236 bytes per frame). Each
frame carries the controller clock to the millisecond, so samples are timed by the
controller instead of by when the PC happened to receive them.

The SDK's own 20004 thread is not used (connect the SDK with
``enable_robot_state_socket=False``): it decodes the struct from the start of its receive
buffer instead of from the frame, and writes zeros into J1-J3 when a checksum fails.

Read-only capture: ``python3 -m fr5lab.robot.state --seconds 10``.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import json
import socket
import threading
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
from akai_fr_xmlrpc.state import RobotStatePkg

from fr5lab.robot.config import STATE_PORT, robot_ip

FRAME_HEAD = b"\x5a\x5a"
HEADER_BYTES = 5
CHECKSUM_BYTES = 2
FRAME_BYTES = ctypes.sizeof(RobotStatePkg)
PAYLOAD_BYTES = FRAME_BYTES - HEADER_BYTES - CHECKSUM_BYTES

WORK_ROOT = Path(__file__).resolve().parents[3] / "work"

_JOINTS = range(1, 7)
_POSE = ("x_mm", "y_mm", "z_mm", "rx_deg", "ry_deg", "rz_deg")
_WRENCH = ("fx_n", "fy_n", "fz_n", "mx_nm", "my_nm", "mz_nm")
SCALAR_COLUMNS = (
    ("frame_count", "frame_cnt"),
    ("servoj_cmd_num", "servoJCmdNum"),
    ("robot_state", "robot_state"),
    ("robot_mode", "robot_mode"),
    ("motion_done", "motion_done"),
    ("main_code", "main_code"),
    ("sub_code", "sub_code"),
    ("motion_queue", "mc_queue_len"),
    ("ft_sensor_active", "ft_sensor_active"),
)
ARRAY_COLUMNS = (
    ("jt_cur_pos", tuple(f"q{i}_deg" for i in _JOINTS)),
    ("actual_qd", tuple(f"q{i}_deg_s" for i in _JOINTS)),
    ("actual_qdd", tuple(f"q{i}_deg_s2" for i in _JOINTS)),
    ("jt_cur_tor", tuple(f"tau{i}_raw" for i in _JOINTS)),
    ("jt_tgt_tor", tuple(f"tau{i}_cmd_raw" for i in _JOINTS)),
    ("tl_cur_pos", tuple(f"tcp_{name}" for name in _POSE)),
    ("flange_cur_pos", tuple(f"flange_{name}" for name in _POSE)),
    ("ft_sensor_data", tuple(f"ft_{name}" for name in _WRENCH)),
    ("ft_sensor_raw_data", tuple(f"ft_raw_{name}" for name in _WRENCH)),
)
STATE_HEADER = (
    ["time_s", "controller_time", "pc_time_s"]
    + [column for column, _ in SCALAR_COLUMNS]
    + [column for _, columns in ARRAY_COLUMNS for column in columns]
)


class LayoutMismatch(RuntimeError):
    """The controller sends frames of another length than the SDK struct describes."""


def frame_checksum(body) -> int:
    return sum(body) & 0xFFFF


class FrameParser:
    """Splits the 20004 byte stream into frames whose length and checksum are right."""

    def __init__(self) -> None:
        self._buffer = bytearray()
        self.checksum_errors = 0
        self.discarded_bytes = 0
        # data_len values other than PAYLOAD_BYTES seen after a frame head.
        self.foreign_lengths: Counter = Counter()

    def feed(self, data: bytes) -> List[bytes]:
        buffer = self._buffer
        buffer += data
        frames = []
        while True:
            start = buffer.find(FRAME_HEAD)
            if start < 0:
                keep = 1 if buffer[-1:] == FRAME_HEAD[:1] else 0
                self._discard(len(buffer) - keep)
                return frames
            self._discard(start)
            if len(buffer) < HEADER_BYTES:
                return frames
            data_len = int.from_bytes(buffer[3:5], "little")
            if data_len != PAYLOAD_BYTES:
                self.foreign_lengths[data_len] += 1
                self._discard(1)
                continue
            if len(buffer) < FRAME_BYTES:
                return frames
            body_end = FRAME_BYTES - CHECKSUM_BYTES
            if frame_checksum(buffer[:body_end]) != int.from_bytes(buffer[body_end:FRAME_BYTES], "little"):
                self.checksum_errors += 1
                self._discard(1)
                continue
            frames.append(bytes(buffer[:FRAME_BYTES]))
            del buffer[:FRAME_BYTES]

    def _discard(self, count: int) -> None:
        if count > 0:
            del self._buffer[:count]
            self.discarded_bytes += count


@dataclass(frozen=True)
class StateFrame:
    """One decoded frame: the PC receive time, the controller clock and the SDK struct."""

    pc_time_s: float
    controller_time: datetime
    pkg: RobotStatePkg

    @property
    def frame_count(self) -> int:
        return int(self.pkg.frame_cnt)

    def value(self, name: str):
        """A scalar field as int/float, an array field as a list of floats."""
        value = getattr(self.pkg, name)
        if isinstance(value, (int, float)):
            return value
        return [float(item) for item in value]


def decode_frame(raw: bytes, pc_time_s: float) -> StateFrame:
    """Decode a checked frame; raises ValueError if its controller time is not a valid date."""
    pkg = RobotStatePkg.from_buffer_copy(raw)
    stamp = datetime(pkg.year, pkg.mouth, pkg.day, pkg.hour, pkg.minute, pkg.second, pkg.millisecond * 1000)
    return StateFrame(pc_time_s, stamp, pkg)


class StateReader:
    """Reads 20004 in a background thread and keeps the frames it decodes.

    Use as a context manager. ``mark()`` returns the number of frames so far, so
    ``frames(mark)`` later returns everything received after that point. A frame costs
    about 1.5 kB (0.54 GB per hour at 100 Hz), so a reader that stays open passes
    ``keep_frames``: older frames are then dropped in chunks, marks stay absolute, and
    asking for a dropped frame raises IndexError instead of returning a shorter record.
    """

    def __init__(self, ip: Optional[str] = None, port: int = STATE_PORT, timeout_s: float = 3.0,
                 keep_frames: Optional[int] = None):
        self.address = (ip or robot_ip(), port)
        self.timeout_s = timeout_s
        self.keep_frames = keep_frames
        self.parser = FrameParser()
        self.invalid_time_frames = 0
        self.error: Optional[str] = None
        self._frames: List[StateFrame] = []
        self._dropped = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._sock: Optional[socket.socket] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> "StateReader":
        self._sock = socket.create_connection(self.address, timeout=self.timeout_s)
        self._sock.settimeout(0.2)
        self._thread = threading.Thread(target=self._run, name="fr5-state-20004", daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    def __enter__(self) -> "StateReader":
        return self.start()

    def __exit__(self, *exc_info) -> None:
        self.stop()

    def _run(self) -> None:
        try:
            self._receive()
        except Exception as exc:  # keep the reason; a silent thread death would look like a stall
            self.error = f"20004 读取线程异常: {type(exc).__name__}: {exc}"

    def _receive(self) -> None:
        last_data = time.monotonic()
        while not self._stop.is_set():
            try:
                data = self._sock.recv(65536)
            except socket.timeout:
                if time.monotonic() - last_data > self.timeout_s:
                    self.error = f"20004 没有数据超过 {self.timeout_s} s"
                    return
                continue
            except OSError as exc:
                if not self._stop.is_set():
                    self.error = f"20004 连接异常: {type(exc).__name__}: {exc}"
                return
            if not data:
                self.error = "控制器关闭了 20004 连接"
                return
            last_data = time.monotonic()
            received = time.perf_counter()
            # The parser counters are read by other threads, so parse under the lock too.
            with self._lock:
                for raw in self.parser.feed(data):
                    try:
                        self._frames.append(decode_frame(raw, received))
                    except ValueError:
                        self.invalid_time_frames += 1
                self._trim()

    def _trim(self) -> None:
        """Drop the oldest frames beyond keep_frames, a tenth of it at a time; called under the lock."""
        if self.keep_frames is None or len(self._frames) <= self.keep_frames + max(1, self.keep_frames // 10):
            return
        excess = len(self._frames) - self.keep_frames
        del self._frames[:excess]
        self._dropped += excess

    def mark(self) -> int:
        with self._lock:
            return self._dropped + len(self._frames)

    def frames(self, start: Optional[int] = None, stop: Optional[int] = None) -> List[StateFrame]:
        """Frames with absolute indices start <= i < stop; start None means the oldest kept."""
        with self._lock:
            if start is None:
                start = self._dropped
            if start < self._dropped:
                raise IndexError(f"20004 帧 #{start} 已丢弃（只保留最近 {self.keep_frames} 帧，最早 #{self._dropped}）")
            return self._frames[start - self._dropped:None if stop is None else max(0, stop - self._dropped)]

    def recent(self, count: int) -> List[StateFrame]:
        """The last ``count`` frames kept."""
        with self._lock:
            return self._frames[-count:] if count > 0 else []

    def latest(self) -> Optional[StateFrame]:
        with self._lock:
            return self._frames[-1] if self._frames else None

    def wait_for_frame(self, after: int = 0, timeout_s: Optional[float] = None) -> StateFrame:
        """Return the latest frame once more than ``after`` frames have arrived."""
        timeout_s = self.timeout_s if timeout_s is None else timeout_s
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self.mark() > after:
                return self.latest()
            if self.error:
                raise ConnectionError(self.error)
            time.sleep(0.005)
        counters = self.counters()
        if counters["foreign_lengths"]:
            raise LayoutMismatch(
                f"控制器 20004 帧长与 SDK 结构体不符：SDK 数据段 {PAYLOAD_BYTES} 字节，"
                f"收到 {counters['foreign_lengths']}；请用 scripts/install_robot_sdk.sh 安装仓库内的 SDK"
            )
        raise TimeoutError(
            f"{self.address[0]}:{self.address[1]} 在 {timeout_s} s 内没有收到新的 20004 状态帧"
            f"（校验失败 {counters['checksum_errors']} 帧，控制器时间无效 {counters['invalid_time_frames']} 帧）"
        )

    def counters(self) -> Dict[str, object]:
        """Parser and decoder counters, read consistently with the receiving thread."""
        with self._lock:
            return {
                "checksum_errors": self.parser.checksum_errors,
                "discarded_bytes": self.parser.discarded_bytes,
                "foreign_lengths": dict(self.parser.foreign_lengths),
                "invalid_time_frames": self.invalid_time_frames,
            }

    def stats(self, frames: Optional[Sequence[StateFrame]] = None) -> Dict[str, object]:
        """Parser counters plus the spacing of ``frames`` (default: all frames so far)."""
        result = self.counters()
        result["reader_error"] = self.error
        result.update(stream_stats(self.frames() if frames is None else frames))
        return result


def controller_seconds(frames: Sequence[StateFrame], origin: Optional[datetime] = None) -> np.ndarray:
    """Controller time of each frame in seconds after ``origin`` (default: the first frame)."""
    if not frames:
        return np.zeros(0)
    origin = frames[0].controller_time if origin is None else origin
    return np.array([(frame.controller_time - origin).total_seconds() for frame in frames])


def increasing_in_time(frames: Sequence[StateFrame]) -> List[StateFrame]:
    """Drop frames whose controller time does not advance (a repeated sample)."""
    kept: List[StateFrame] = []
    for frame in frames:
        if not kept or frame.controller_time > kept[-1].controller_time:
            kept.append(frame)
    return kept


def stream_stats(frames: Sequence[StateFrame]) -> Dict[str, object]:
    """Histogram of consecutive controller-time and frame-counter steps, and PC spacing."""
    if len(frames) < 2:
        return {"frames": len(frames)}
    controller_ms = np.rint(np.diff(controller_seconds(frames)) * 1000).astype(int)
    count_steps = np.diff([frame.frame_count for frame in frames]) % 256
    pc_ms = np.diff([frame.pc_time_s for frame in frames]) * 1000
    return {
        "frames": len(frames),
        "controller_span_s": round(float(controller_ms.sum()) / 1000, 3),
        "controller_step_ms": {int(k): int(v) for k, v in sorted(Counter(controller_ms.tolist()).items())},
        "frame_count_step": {int(k): int(v) for k, v in sorted(Counter(count_steps.tolist()).items())},
        "pc_step_ms_mean": round(float(pc_ms.mean()), 3),
        "pc_step_ms_max": round(float(pc_ms.max()), 3),
    }


def write_state_csv(path: Path, frames: Sequence[StateFrame], origin: StateFrame) -> None:
    """Raw 20004 samples; ``time_s`` and ``pc_time_s`` count from ``origin``."""
    times = controller_seconds(frames, origin.controller_time)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(STATE_HEADER)
        for frame, time_s in zip(frames, times):
            row = [
                f"{time_s:.3f}",
                frame.controller_time.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
                f"{frame.pc_time_s - origin.pc_time_s:.6f}",
            ]
            row += [int(getattr(frame.pkg, name)) for _, name in SCALAR_COLUMNS]
            for name, _ in ARRAY_COLUMNS:
                row += [f"{value:.6f}" for value in getattr(frame.pkg, name)]
            writer.writerow(row)


def main() -> int:
    parser = argparse.ArgumentParser(description="只读采集 20004 状态帧，输出 CSV 和帧间隔统计。")
    parser.add_argument("--ip", default=None, help="控制器 IP，默认读环境变量 FR5_ROBOT_IP 或 192.168.58.2")
    parser.add_argument("--seconds", type=float, default=10.0, help="采集时长 s")
    parser.add_argument("--out-dir", type=Path, default=None, help="默认 work/robot_state/<时间戳>/")
    args = parser.parse_args()

    out_dir = args.out_dir or WORK_ROOT / "robot_state" / datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    with StateReader(args.ip) as reader:
        first = reader.mark()
        reader.wait_for_frame(first)
        time.sleep(args.seconds)
        frames = reader.frames(first)
        stats = reader.stats(frames)
    write_state_csv(out_dir / "state_20004.csv", frames, frames[0])
    stats["address"] = f"{reader.address[0]}:{reader.address[1]}"
    stats["frame_bytes"] = FRAME_BYTES
    (out_dir / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("输出:", out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
