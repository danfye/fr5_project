"""
UDP 通信客户端

提供 FR 机器人 UDP 透传功能
"""

import socket
import threading
import time
from typing import Optional, Callable, List
from dataclasses import dataclass


@dataclass
class UdpFrame:
    """UDP帧数据结构"""
    head: str = "/f/b"
    tail: str = "/b/f"
    count: int = 0
    cmd_id: int = 0
    content_len: int = 0
    content: str = ""


UdpFrameCallback = Callable[[int, int, int, int, str], int]


def split_frame(data: str) -> List[str]:
    """从数据流中分割出完整的帧"""
    result = []
    pos = 0

    while pos < len(data):
        start = data.find("/f/b", pos)
        if start == -1:
            break
        end = data.find("/b/f", start)
        if end == -1:
            break
        result.append(data[start:end + 4])
        pos = end + 4

    return result


def unpack_frame(frame_str: str) -> UdpFrame:
    """解析帧字符串为UdpFrame结构"""
    frame = UdpFrame()

    if len(frame_str) < 27:
        return frame

    if frame_str[:4] != "/f/b" or frame_str[-4:] != "/b/f":
        return frame

    data = frame_str[4:-4]
    parts = data.split("III")

    if len(parts) < 6:
        return frame

    frame.head = "/f/b"
    frame.tail = "/b/f"

    try:
        frame.count = int(parts[1]) if parts[1] else 0
        frame.cmd_id = int(parts[2]) if parts[2] else 0
        frame.content_len = int(parts[3]) if parts[3] else 0
        frame.content = parts[4] if len(parts) > 4 else ""
    except ValueError:
        return frame

    return frame


class FrUdpClient:
    """
    FR UDP通信客户端类

    通过20007端口创建UDP套接字
    发送：透传，不封装
    接收：解析成帧结构，通过回调返回给上层
    """

    def __init__(self, ip: str, port: int = 20007):
        """
        初始化FR UDP客户端

        Args:
            ip: 机器人IP地址
            port: UDP端口，默认20007
        """
        self.ip = ip
        self.port = port
        self.callback: Optional[UdpFrameCallback] = None
        self.udp_socket: Optional[socket.socket] = None
        self.stop_event = threading.Event()
        self.recv_thread: Optional[threading.Thread] = None
        self.recv_buffer = ""
        self.buffer_lock = threading.Lock()
        self._create_socket()

    def _create_socket(self):
        """创建UDP套接字"""
        try:
            self.udp_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            # 添加 SO_REUSEPORT 支持多实例绑定同一端口
            try:
                self.udp_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except (AttributeError, OSError):
                pass
            self.udp_socket.settimeout(1.0)
            self.udp_socket.bind(('0.0.0.0', 0))
        except Exception:
            self.udp_socket = None

    def start_recv_thread(self):
        """启动接收线程"""
        if self.recv_thread and self.recv_thread.is_alive():
            return
        self.stop_event.clear()
        self.recv_thread = threading.Thread(
            target=self._recv_thread_func,
            name="RobotUdpDataRecvThread",
            daemon=True
        )
        self.recv_thread.start()

    def stop_recv_thread(self):
        """停止接收线程"""
        self.stop_event.set()
        if self.recv_thread:
            self.recv_thread.join(timeout=3.0)

    def _recv_thread_func(self):
        """UDP接收线程函数"""
        while not self.stop_event.is_set():
            try:
                if not self.udp_socket:
                    time.sleep(1)
                    continue

                data, addr = self.udp_socket.recvfrom(65535)

                try:
                    received_str = data.decode('utf-8')
                except UnicodeDecodeError:
                    continue

                with self.buffer_lock:
                    self.recv_buffer += received_str
                    self._process_buffer()

            except socket.timeout:
                continue
            except Exception:
                if not self.stop_event.is_set():
                    time.sleep(0.1)

    def _process_buffer(self):
        """处理接收缓冲区中的帧数据"""
        frames = split_frame(self.recv_buffer)
        if frames:
            last_frame_end = self.recv_buffer.rfind("/b/f")
            if last_frame_end != -1:
                self.recv_buffer = self.recv_buffer[last_frame_end + 4:]
            else:
                self.recv_buffer = ""
            for frame_str in frames:
                frame = unpack_frame(frame_str)
                self._process_frame(frame)

    def _process_frame(self, frame: UdpFrame):
        """处理单个帧"""
        if self.callback and frame.content:
            self.callback(frame.count, frame.cmd_id, frame.content_len, 0, frame.content)

    def _verify_frame(self, frame: UdpFrame) -> bool:
        """验证帧的完整性"""
        return frame.head == "/f/b" and frame.tail == "/b/f"

    def send_data(self, data: str) -> bool:
        """
        发送UDP数据 - 透传，不封装

        Args:
            data: 要发送的字符串数据

        Returns:
            bool: 是否发送成功
        """
        if not self.udp_socket:
            return False
        try:
            self.udp_socket.sendto(data.encode('utf-8'), (self.ip, self.port))
            return True
        except Exception:
            return False

    def set_callback(self, callback: UdpFrameCallback):
        """设置帧接收回调函数"""
        self.callback = callback

    def close(self):
        """关闭UDP套接字"""
        self.stop_recv_thread()
        if self.udp_socket:
            try:
                self.udp_socket.close()
            except Exception:
                pass
            finally:
                self.udp_socket = None

    def __del__(self):
        """析构函数"""
        self.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False
