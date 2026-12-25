"""
连接管理模块

提供与法奥机器人控制器的连接管理、状态接收、XML-RPC 调用等功能

核心改进:
1. 实例变量替代类变量，避免多实例状态污染
2. 完善的资源清理（close 方法）
3. XML-RPC 调用添加超时保护
4. 支持上下文管理器
"""

import http.client
import re
import socket
import threading
import time
import xmlrpc.client
from typing import Optional, Callable, Any
from functools import wraps

from .errors import RobotError
from .state import RobotStatePkg, RobotState
from .udp import FrUdpClient, UdpFrameCallback
from .logging import Logger, log_call
from .rpc_methods import (
    MotionMethods, LoadMethods, IoMethods, SystemMethods,
    ForceMethods, WeldingMethods, ExtAxisMethods, GripperMethods,
    TrajectoryMethods, IKMethods, CollisionDetectMethods, JointMethods,
    ToolMethods, WObjMethods, LuaMethods, FocusMethods,
    LoggerMethods, FileMethods, SSHMethods, AxleMethods
)


# FR5 vendor patch: XML-RPC 调用的重试次数与超时。rpc_methods 中的每个方法都写成
# `while flag: try: self.robot.X(...) except socket.error: flag = True`, 遇到 socket.error
# 不等待地无限重试; 原实现的 XML-RPC 连接又没有超时 (_verify_connection 把默认超时设回 None),
# 控制器断线时调用方会卡死。这里不逐个修改这些循环, 而由 _BoundedTransport 自己有限次重试,
# 放弃时抛出 RobotError (不是 socket.error), 它会穿过这些循环交给调用方。
# 这些值在每次调用时读取, 调用方可在建立连接前后修改。
XMLRPC_ATTEMPTS = 3            # 连接类错误 (拒绝、复位、不可达) 最多尝试的次数
XMLRPC_RETRY_PAUSE_S = 0.5     # 两次尝试之间的间隔
XMLRPC_TIMEOUT_S = 5.0         # 一般调用的连接与应答超时; 控制器正常应答在毫秒级
# 控制器把以下前缀的调用一直挂到运动到位或等待结束 (MoveJ/MoveL 的 blendT/blendR=-1、
# Wait* 的 maxtime), 所以给长超时: 600 s 足够在 1% 有效速度 (约 1.8 °/s) 下走完一个关节的
# 全行程 (约 350°, 195 s) 并留 3 倍余量。设为 None 则不限时。
XMLRPC_BLOCKING_TIMEOUT_S = 600.0
XMLRPC_BLOCKING_PREFIXES = ("Move", "Circle", "Wait", "ExtAxisMove", "ExtAxisSyncMove", "ConveyorTrackMove")

# 只发一次的调用: MoveJ 的应答丢失时控制器可能已经开始运动, 重发会让机械臂在操作者松开按钮
# 之后又动起来。标准库的 Transport.request 在连接断开时自己也会再发一次, 所以这些调用绕过它,
# 每次都用新建的连接 (复用的 keep-alive 连接可能早已被控制器关闭)。建立连接和等应答合用一个时限。
XMLRPC_SEND_ONCE = ("MoveJ",)
# FR5 vendor patch: 每次改动本文件的发送行为就加一, fr5lab.robot.arm.sdk_problem 据此认出装的是旧副本。
FR5_PATCH = 2

_METHOD_NAME = re.compile(rb"<methodName>([^<]*)</methodName>")


class _BoundedTransport(xmlrpc.client.Transport):
    """FR5 vendor patch: 每次调用有超时、连接错误有限次重试的 XML-RPC 传输层。

    超时不重试: 请求可能已被控制器执行 (重发运动指令不安全), 再等一轮也只会再超时一次。
    XMLRPC_SEND_ONCE 中的调用在任何错误下都只发一次。
    Ctrl+C 打断请求后的 http.client.CannotSendRequest 不是 OSError, 与原实现一样直接抛出。
    """

    _timeout = XMLRPC_TIMEOUT_S

    def make_connection(self, host):
        connection = super().make_connection(host)
        connection.timeout = self._timeout          # 新建或重连时使用
        if connection.sock is not None:             # 复用的 keep-alive 连接
            connection.sock.settimeout(self._timeout)
        return connection

    def request(self, host, handler, request_body, verbose=False):
        match = _METHOD_NAME.search(request_body)
        method = match.group(1).decode("ascii", "replace") if match else "?"
        blocking = method.startswith(XMLRPC_BLOCKING_PREFIXES)
        self._timeout = XMLRPC_BLOCKING_TIMEOUT_S if blocking else XMLRPC_TIMEOUT_S
        if method in XMLRPC_SEND_ONCE:
            self.close()
            limit, started = self._timeout, time.monotonic()
            try:
                self.make_connection(host).connect()
                if limit is not None:       # single_request 再调用 make_connection 时把剩下的时间设给套接字
                    self._timeout = max(limit - (time.monotonic() - started), 0.001)
                return self.single_request(host, handler, request_body, verbose)
            except socket.timeout as exc:
                raise RobotError(f"XML-RPC {method} 在 {limit} s 内没有应答: {exc}") from exc
            except (OSError, http.client.HTTPException) as exc:
                raise RobotError(f"XML-RPC {method} 通信失败, 没有重发: {exc}") from exc
        attempt = 0
        while True:
            attempt += 1
            try:
                return super().request(host, handler, request_body, verbose)
            except socket.timeout as exc:
                raise RobotError(f"XML-RPC {method} 在 {self._timeout} s 内没有应答: {exc}") from exc
            except OSError as exc:
                if attempt >= XMLRPC_ATTEMPTS:
                    raise RobotError(f"XML-RPC {method} 连续 {attempt} 次通信失败: {exc}") from exc
                time.sleep(XMLRPC_RETRY_PAUSE_S)


def xmlrpc_timeout(func):
    """
    XML-RPC 调用超时装饰器

    支持 socket 超时检测和最大重试次数
    """
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        if not self.is_connect:
            return RobotError.ERR_RPC_ERROR

        max_retries = getattr(self, '_max_retries', 3)
        retry_count = 0

        while retry_count < max_retries:
            try:
                result = func(self, *args, **kwargs)
                return result
            except socket.timeout:
                retry_count += 1
                if retry_count >= max_retries:
                    return RobotError.ERR_SOCKET_COM_FAILED
                time.sleep(0.1)
            except socket.error:
                retry_count += 1
                if retry_count >= max_retries:
                    return RobotError.ERR_SOCKET_COM_FAILED
                time.sleep(0.1)
            except Exception:
                return RobotError.ERR_RPC_ERROR

        return RobotError.ERR_RPC_ERROR

    return wrapper


class AkaiFrXmlRPC(MotionMethods, LoadMethods, IoMethods, SystemMethods,
                      ForceMethods, WeldingMethods, ExtAxisMethods, GripperMethods,
                      TrajectoryMethods, IKMethods, CollisionDetectMethods, JointMethods,
                      ToolMethods, WObjMethods, LuaMethods, FocusMethods,
                      LoggerMethods, FileMethods, SSHMethods, AxleMethods):
    """
    法奥机器人 XML-RPC SDK

    重构自 Robot.py 的 RPC 类，主要改进：
    1. 实例变量替代类变量，避免多实例状态污染
    2. 完善的资源清理（close 方法）
    3. XML-RPC 真正的超时保护
    4. 支持上下文管理器
    5. 多脚本同时调用支持

    使用示例:

        # 基本使用
        robot = AkaiFrXmlRPC("192.168.58.2")
        robot.MoveJ([0,0,0,0,0,0], 50, 0)
        robot.close()

        # 上下文管理器
        with AkaiFrXmlRPC("192.168.58.2") as robot:
            robot.MoveJ([0,0,0,0,0,0], 50, 0)

        # 多脚本同时使用
        # 脚本A: 负责控制
        # 脚本B: 负责采集可视化
    """

    # 端口定义
    ROBOT_XMLRPC_PORT = 20003
    ROBOT_REALTIME_PORT = 20004
    ROBOT_UDP_PORT = 20007
    BUFFER_SIZE = 1024 * 1024

    # ========== 状态接收线程配置 ==========
    ROBOT_STATE_SOCKET_TIMEOUT = 0.01       # 10ms，socket接收超时（及时检测断开）
    ROBOT_STATE_MAX_WAIT_TIME = 0.032       # 32ms，最大等待新数据帧时间
    ROBOT_STATE_RECONNECT_MAX_RETRIES = 5   # 最大重连次数
    ROBOT_STATE_RECONNECT_INTERVAL = 1.0    # 重连间隔（秒）

    def __init__(self, ip: str = "192.168.58.2", max_retries: int = 3, enable_robot_state_socket: bool = True):
        """
        初始化连接

        Args:
            ip: 机器人 IP 地址
            max_retries: XML-RPC 调用最大重试次数
            enable_robot_state_socket: 是否启用 TCP 状态缓存（默认 True）
                                   启用后，gripper 等状态查询从本地缓存读取，
                                   与 Robot.py 行为一致，性能更好
                                   注意：状态信息通过 20004 端口 TCP 协议接收
        """
        # ========== 实例变量（替代原类变量）==========
        self.ip_address = ip
        self._max_retries = max_retries
        self.enable_robot_state_socket = enable_robot_state_socket

        # 连接状态（实例级别）
        self.is_connect = True
        self.SDK_state = True
        self.sock_cli_state_state = False
        self.closeRPC_state = False
        self.reconnect_lock = False
        self.reconnect_flag = False
        self.g_sock_com_err = RobotError.ERROR_RECONN

        # Socket 和 RPC
        self.robot: Optional[xmlrpc.client.ServerProxy] = None
        self.sock_cli_state: Optional[socket.socket] = None

        # 线程和事件
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread = threading.Thread()
        self.UDPthread: threading.Thread = threading.Thread()
        self.robot_realstate_exit = False

        # 状态数据
        self.robot_state_pkg = RobotStatePkg()
        self._last_state_update_time = time.time()  # 上次状态更新时间
        self._state_received = False  # 是否已接收过有效数据

        # UDP 客户端
        self._udp_client: Optional[FrUdpClient] = None
        self._udp_count = 0
        self._udp_count_lock = threading.Lock()

        # 日志系统
        self._logger = Logger("AkaiFrXmlRPC")

        # ========== 创建连接 ==========
        self._connect()

    def _connect(self):
        """建立连接"""
        # 创建 XML-RPC 连接
        link = f'http://{self.ip_address}:{self.ROBOT_XMLRPC_PORT}'
        # FR5 vendor patch: 用有超时、有限次重试的传输层 (见 _BoundedTransport)。
        self.robot = xmlrpc.client.ServerProxy(link, transport=_BoundedTransport())

        # 启动状态接收线程（仅当启用 UDP 缓存时）
        if self.enable_robot_state_socket:
            # 创建 TCP 状态连接
            # FR5 vendor patch: 原实现无论是否启用都连接 20004, 关闭时这个连接无人读取, 却仍占用
            # 控制器的状态推送; 关闭缓存时改由调用方自己读取 20004 (fr5lab.robot.state)。
            self._connect_to_robot()
            self.thread = threading.Thread(
                target=self._robot_state_routine_thread,
                daemon=True
            )
            self.thread.start()
            # 等待状态接收线程初始化
            time.sleep(1.0)
            # 验证状态接收是否正常
            if not self._state_received or self.CheckRobotStateIsExpired():
                raise RobotError(
                    f"RobotState 状态接收线程启动失败: "
                    f"_state_received={self._state_received}, "
                    f"enable_robot_state_socket={self.enable_robot_state_socket}\n"
                    f"提示: 20004端口仅允许单个客户端连接，可能有其他脚本占用了该端口。"
                    f"请关闭其他占用20004端口的脚本或Jupyter Kernel后重试，"
                    f"或者在初始化时设置 enable_robot_state_socket=False"
                )

        # 创建 UDP 客户端
        self._udp_client = FrUdpClient(self.ip_address)
        self._udp_client.start_recv_thread()

        # 验证连接
        self._verify_connection()

    def _connect_to_robot(self):
        """连接到机器人的实时端口"""
        self.sock_cli_state = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock_cli_state.settimeout(self.ROBOT_STATE_SOCKET_TIMEOUT)
        try:
            self.sock_cli_state.connect((self.ip_address, self.ROBOT_REALTIME_PORT))
            self.sock_cli_state_state = True
        except socket.timeout:
            self.sock_cli_state_state = False
            return False
        except Exception:
            self.sock_cli_state_state = False
            return False
        return True

    def _verify_connection(self):
        """验证连接"""
        # FR5 vendor patch: 原实现临时改进程级 socket.setdefaulttimeout(2), 结束时再设回 None,
        # 会影响同一进程其他线程新建的 socket; 超时现在由 _BoundedTransport 按连接设置。
        try:
            self.robot.GetControllerIP()
        except socket.timeout:
            self.is_connect = False
        except socket.error:
            self.is_connect = False
        except Exception:
            self.is_connect = False

    # ========== 连接管理方法 ==========

    def _handle_connection_lost(self, reason: str):
        """
        处理连接断开

        1. 关闭 socket
        2. 更新状态标志
        3. 尝试重连
        4. 如果重连成功，恢复接收；如果重连失败，标记降级

        Args:
            reason: 断开原因描述
        """
        self._logger.warning(f"RobotState 连接断开: {reason}")

        # 1. 关闭 socket
        if self.sock_cli_state:
            try:
                self.sock_cli_state.close()
            except Exception:
                pass
            self.sock_cli_state = None
        self.sock_cli_state_state = False

        # 2. 尝试重连（带超时）
        for attempt in range(self.ROBOT_STATE_RECONNECT_MAX_RETRIES):
            self._logger.info(f"尝试重连... ({attempt + 1}/{self.ROBOT_STATE_RECONNECT_MAX_RETRIES})")

            if self._connect_to_robot():
                self._logger.info("重连成功，恢复状态接收")
                self.SDK_state = True
                # 恢复短超时
                self.sock_cli_state.settimeout(self.ROBOT_STATE_SOCKET_TIMEOUT)
                return  # 成功恢复，继续循环

            time.sleep(self.ROBOT_STATE_RECONNECT_INTERVAL)

        # 3. 重连失败，标记降级
        self._logger.error(
            "重连失败，启用降级模式: "
            "enable_robot_state_socket=False，API将使用XMLRPC请求"
        )
        self.enable_robot_state_socket = False
        self.SDK_state = False

    def reconnect(self) -> bool:
        """
        自动重连（兼容旧API，内部调用 _handle_connection_lost）

        Returns:
            bool: 是否重连成功
        """
        self._handle_connection_lost("手动重连")
        return self.sock_cli_state is not None and self.sock_cli_state_state

    def CheckRobotStateIsExpired(self) -> bool:
        """
        检查 robot_state_pkg 缓冲区是否过期

        当缓冲区超过 ROBOT_STATE_MAX_WAIT_TIME (32ms) 未更新时，
        判定为过期，并自动将 enable_robot_state_socket 设为 False。

        Returns:
            bool: True 表示数据过期/无效，False 表示数据有效
        """
        if not self.enable_robot_state_socket:
            return True

        # 如果从未接收过有效数据，判定为过期（缓冲区数据无效，必须回退到RPC）
        if not self._state_received:
            self._logger.warning("RobotState 缓冲区未初始化，使用RPC调用")
            return True

        current_time = time.time()
        if current_time - self._last_state_update_time > self.ROBOT_STATE_MAX_WAIT_TIME:
            self._logger.warning(
                f"RobotState 缓冲区已过期: "
                f"距离上次更新 {(current_time - self._last_state_update_time)*1000:.1f}ms "
                f"超过阈值 {self.ROBOT_STATE_MAX_WAIT_TIME*1000:.1f}ms"
            )
            self.enable_robot_state_socket = False
            return True

        return False

    def close(self) -> int:
        """
        关闭连接，释放所有资源

        Returns:
            int: 0 成功
        """
        # 1. 通知状态线程停止
        self.stop_event.set()

        # 2. 关闭 XML-RPC
        if self.robot is not None:
            self.robot = None

        # 3. 关闭 TCP 状态 socket
        if self.sock_cli_state:
            try:
                self.sock_cli_state.close()
            except Exception:
                pass
            self.sock_cli_state = None

        # 4. 关闭 UDP 客户端
        if self._udp_client:
            self._udp_client.close()
            self._udp_client = None

        # 5. 停止状态线程
        self.robot_realstate_exit = True
        self.closeRPC_state = True

        # 6. 等待线程结束
        if self.thread.is_alive():
            self.thread.join(timeout=2.0)

        if self.UDPthread.is_alive():
            self.UDPthread.join(timeout=2.0)

        # 7. 停止日志线程
        self._logger.stop()

        print("AkaiFrXmlRPC connection closed.")
        return 0

    def CloseRPC(self):
        """
        关闭 RPC 连接（与 Robot.py API 兼容）

        等同于 close() 方法
        """
        return self.close()

    # ========== 上下文管理器支持 ==========

    def __enter__(self):
        """进入上下文"""
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出上下文，自动关闭连接"""
        self.close()
        return False

    def __del__(self):
        """析构函数"""
        try:
            self.close()
        except Exception:
            pass

    # ========== 连接状态属性 ==========

    @property
    def is_connected(self) -> bool:
        """返回当前连接是否活跃"""
        return self.is_connect and self.sock_cli_state is not None

    @property
    def connection_state(self) -> str:
        """返回详细状态: 'connected', 'reconnecting', 'disconnected'"""
        if self.reconnect_flag:
            return 'reconnecting'
        elif self.is_connect and self.sock_cli_state:
            return 'connected'
        else:
            return 'disconnected'

    @property
    def state(self) -> RobotState:
        """返回机器人状态访问接口"""
        return RobotState(self.robot_state_pkg)

    # ========== UDP 相关方法 ==========

    def SetUDPCmdRpyCallback(self, callback: UdpFrameCallback):
        """设置UDP帧接收回调函数"""
        if self._udp_client:
            self._udp_client.set_callback(callback)

    def SendUDPFrame(self, data: str) -> bool:
        """发送UDP数据"""
        if self._udp_client:
            return self._udp_client.send_data(data)
        return False

    def _get_next_udp_count(self) -> int:
        """获取下一个UDP帧计数"""
        with self._udp_count_lock:
            current = self._udp_count
            self._udp_count = (self._udp_count + 1) % 65536
            return current

    # ========== 状态接收线程 ==========

    def _robot_state_routine_thread(self):
        """处理机器人状态数据包的线程例程"""
        recvbuf = bytearray(self.BUFFER_SIZE)
        tmp_recvbuf = bytearray(self.BUFFER_SIZE)
        state_pkg = bytearray(self.BUFFER_SIZE)
        find_head_flag = False
        index = 0
        length = 0
        tmp_len = 0

        # ========== 新增：超时检测配置 ==========
        last_update_time = time.time()

        while not self.closeRPC_state and not self.stop_event.is_set():
            try:
                if not self.sock_cli_state or not self.sock_cli_state_state:
                    time.sleep(0.1)
                    continue

                recvbyte = self.sock_cli_state.recv_into(recvbuf)

                if recvbyte <= 0:
                    # 连接断开
                    self._handle_connection_lost("recvbyte <= 0")
                    continue  # 继续循环，不要 return
                else:
                    if tmp_len > 0:
                        if tmp_len + recvbyte <= self.BUFFER_SIZE:
                            recvbuf = tmp_recvbuf[:tmp_len] + recvbuf[:recvbyte]
                            recvbyte += tmp_len
                            tmp_len = 0
                        else:
                            tmp_len = 0

                    for i in range(recvbyte):
                        if format(recvbuf[i], '02X') == "5A" and not find_head_flag:
                            if i + 4 < recvbyte:
                                if format(recvbuf[i+1], '02X') == "5A":
                                    find_head_flag = True
                                    state_pkg[0] = recvbuf[i]
                                    index += 1
                                    length = length | recvbuf[i + 4]
                                    length = length << 8
                                    length = length | recvbuf[i + 3]
                                else:
                                    continue
                            else:
                                tmp_recvbuf[:recvbyte - i] = recvbuf[i:recvbyte]
                                tmp_len = recvbyte - i
                                break
                        elif find_head_flag and index < length + 5:
                            state_pkg[index] = recvbuf[i]
                            index += 1
                        elif find_head_flag and index >= length + 5:
                            if i + 1 < recvbyte:
                                checksum = sum(state_pkg[:index])
                                checkdata = 0
                                checkdata = checkdata | recvbuf[i + 1]
                                checkdata = checkdata << 8
                                checkdata = checkdata | recvbuf[i]
                                if checksum == checkdata:
                                    self.robot_state_pkg = RobotStatePkg.from_buffer_copy(recvbuf)
                                    self._last_state_update_time = time.time()  # 更新实例变量
                                    self._state_received = True  # 标记已接收过有效数据
                                    last_update_time = time.time()  # 同步更新局部变量（供超时检测用）
                                    find_head_flag = False
                                    index = 0
                                    length = 0
                                    i += 1
                                else:
                                    self.robot_state_pkg.jt_cur_pos[0] = 0
                                    self.robot_state_pkg.jt_cur_pos[1] = 0
                                    self.robot_state_pkg.jt_cur_pos[2] = 0
                                    find_head_flag = False
                                    index = 0
                                    length = 0
                                    i += 1
                            else:
                                tmp_recvbuf[:recvbyte - i] = recvbuf[i:recvbyte]
                                tmp_len = recvbyte - i
                                break
            except socket.timeout:
                # ========== 新增：超时检测 ==========
                current_time = time.time()
                if current_time - last_update_time > self.ROBOT_STATE_MAX_WAIT_TIME:
                    self._logger.warning(
                        f"RobotState 数据帧超时: "
                        f"距离上次更新 {(current_time - last_update_time)*1000:.1f}ms "
                        f"超过配置阈值 {self.ROBOT_STATE_MAX_WAIT_TIME*1000:.1f}ms"
                    )
                    self._handle_connection_lost("数据帧超时")
                continue
            except Exception as ex:
                if not self.closeRPC_state and not self.stop_event.is_set():
                    self._logger.error(f"状态接收异常: {ex}")
                    self._handle_connection_lost(f"异常: {ex}")
                time.sleep(0.1)

    # ========== 日志相关方法 ==========

    def setup_logging(self, output_model=1, file_path="", file_num=5) -> int:
        """设置日志系统"""
        return self._logger.setup(output_model, file_path, file_num)

    def set_log_level(self, lvl: int):
        """设置日志级别"""
        self._logger.set_level(lvl)

    def log_debug(self, message: str):
        self._logger.debug(message)

    def log_info(self, message: str):
        self._logger.info(message)

    def log_warning(self, message: str):
        self._logger.warning(message)

    def log_error(self, message: str):
        self._logger.error(message)

    # ========== 辅助方法 ==========

    def GetSafetyCode(self) -> int:
        """获取安全代码"""
        if (self.robot_state_pkg.safety_stop0_state == 1) or \
           (self.robot_state_pkg.safety_stop1_state == 1):
            return 99
        return 0

    def send_message(self, message: str) -> int:
        """创建TCP连接发送消息（端口8080）"""
        sock1 = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock1.connect((self.ip_address, 8080))
            sock1.sendall(message.encode('utf-8'))
            response = sock1.recv(1024).decode('utf-8')
            value = response.split('III')
            if len(value) == 6:
                return 0 if value[4] == "1" else -1
            return -1
        except Exception:
            return -1
        finally:
            sock1.close()
