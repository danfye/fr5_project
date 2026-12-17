'''
法奥状态反馈 (8083端口)
----------------------------------------------------------------
作者: 阿凯爱玩机器人 | 微信: xingshunkai  | QQ: 244561792
官网: deepsenserobot.com
B站: https://space.bilibili.com/40344504
淘宝店铺: https://shop140985627.taobao.com
法奥机械臂购买链接: https://item.taobao.com/item.htm?id=730461065093

基于 V3.9.3 协议文档，使用 ctypes.Structure 进行高效解析

协议说明:
- 帧头: 2字节 (0x5A5A)
- 帧计数: 1字节
- 数据长度: 2字节 (小端序)
- 数据内容: 650字节 (76个字段)
- 校验和: 1字节

字段定义: 按 PDF V3.9.3 文档 表2-2 数据内容总表
参考: doc/8083端口数据/8083数据端口通信协议说明.md
'''
import socket
import ctypes
import time
import threading


# ============================================================================
# 数据结构定义
# ============================================================================

class ExtAxisStatus(ctypes.Structure):
    """外部轴状态结构体 (表2-3)

    每个外部轴29字节，支持最多4个轴

    偏移  字段名              类型      字节数
    0     exaxis_pos_back    double    8
    8     exaxis_speed_back  double    8
    16    exaxis_error_code  int       4
    20    exaxis_rdy         uint8_t   1
    21    exaxis_inpos       uint8_t   1
    22    exaxis_alm        uint8_t   1
    23    exaxis_flerr      uint8_t   1
    24    exaxis_nlimit     uint8_t   1
    25    exaxis_plimit     uint8_t   1
    26    exaxis_absofln    uint8_t   1
    27    exaxis_oflin      uint8_t   1
    28    exaxis_home_status uint8_t   1
    """
    _pack_ = 1
    _fields_ = [
        ("exaxis_pos_back", ctypes.c_double),
        ("exaxis_speed_back", ctypes.c_double),
        ("exaxis_error_code", ctypes.c_int),
        ("exaxis_rdy", ctypes.c_uint8),
        ("exaxis_inpos", ctypes.c_uint8),
        ("exaxis_alm", ctypes.c_uint8),
        ("exaxis_flerr", ctypes.c_uint8),
        ("exaxis_nlimit", ctypes.c_uint8),
        ("exaxis_plimit", ctypes.c_uint8),
        ("exaxis_absofln", ctypes.c_uint8),
        ("exaxis_oflin", ctypes.c_uint8),
        ("exaxis_home_status", ctypes.c_uint8),
    ]


class WeldState(ctypes.Structure):
    """焊接状态结构体 (表2-4)"""
    _pack_ = 1
    _fields_ = [
        ("breakOffState", ctypes.c_uint8),  # 焊接中断状态
        ("weldArcState", ctypes.c_uint8),   # 焊接电弧状态
    ]


class RobotStatusPkg(ctypes.Structure):
    """机器人状态反馈数据包 (8083端口)

    协议版本: V3.9.3
    数据长度: 650 字节 (76个字段)

    按 PDF V3.9.3 表2-2 数据内容总表 定义
    参考: doc/8083端口数据/8083数据端口通信协议说明.md
    """
    _pack_ = 1
    _fields_ = [
        # ========== 基本信息 (序号 1-3) ==========
        ("program_state", ctypes.c_uint8),        # 1: 程序运行状态 1-停止；2-运行；3-暂停；4-拖动
        ("error_code", ctypes.c_uint8),           # 2: 错误码
        ("robot_mode", ctypes.c_uint8),           # 3: 机器人模式 0-自动；1-手动；2-拖动

        # ========== 关节角度 (序号 4-9) ==========
        ("jt_cur_pos", ctypes.c_double * 6),      # 4-9: 关节角度 [j1,j2,j3,j4,j5,j6] 单位: rad

        # ========== 工具末端位姿 (序号 10-15) ==========
        ("tool_pose", ctypes.c_double * 6),      # 10-15: 工具末端位姿 [x,y,z,rx,ry,rz]

        # ========== 工具ID (序号 16) ==========
        ("tool_id", ctypes.c_int),                # 16: 工具ID

        # ========== 关节力矩 (序号 17-22) ==========
        ("jt_cur_tor", ctypes.c_double * 6),     # 17-22: 关节力矩 [t1,t2,t3,t4,t5,t6] 单位: N·m

        # ========== 程序信息 (序号 23-25) ==========
        ("program_name", ctypes.c_char * 20),      # 23: 运行程序名称
        ("program_all_line_num", ctypes.c_uint8),   # 24: 程序总行数
        ("program_cur_line", ctypes.c_uint8),       # 25: 程序当前行号

        # ========== 数字输出 (序号 26-28) ==========
        ("ctlbox_do_15_8", ctypes.c_uint8),       # 26: 控制箱数字输出 15-8
        ("ctlbox_do_7_0", ctypes.c_uint8),        # 27: 控制箱数字输出 7-0
        ("tool_do_1_0", ctypes.c_uint8),           # 28: 工具末端数字输出 1-0 (仅 bit0-1 有效)

        # ========== 数字输入 (序号 29-31) ==========
        ("ctlbox_di_15_8", ctypes.c_uint8),       # 29: 控制箱数字输入 15-8
        ("ctlbox_di_7_0", ctypes.c_uint8),        # 30: 控制箱数字输入 7-0
        ("tool_di_1_0", ctypes.c_uint8),           # 31: 工具末端数字输入 1-0 (仅 bit0-1 有效)

        # ========== 六维力传感器 (序号 32-37) ==========
        ("FT_data", ctypes.c_double * 6),          # 32-37: 力/扭矩传感器数据 [fx,fy,fz,tx,ty,tz]

        # ========== 传感器状态 (序号 38-39) ==========
        ("FT_ActStatus", ctypes.c_uint8),           # 38: 力传感器激活状态 0-复位；1-激活
        ("EmergencyStop", ctypes.c_uint8),          # 39: 急停标志位 1-急停；0-无

        # ========== 运动状态 (序号 40-41) ==========
        ("robot_motion_done", ctypes.c_int),       # 40: 机器人运动到位信号 1-到位；0-未到位
        ("gripper_motion_done", ctypes.c_uint8),   # 41: 夹爪运动到位信号

        # ========== 外部伺服 (序号 42-48) ==========
        ("servo_id", ctypes.c_uint8),              # 42: 外部伺服驱动器ID
        ("servo_errcode", ctypes.c_int32),         # 43: 外部伺服驱动器故障码
        ("servo_state", ctypes.c_int32),           # 44: 外部伺服驱动器状态
        ("servo_actual_pos", ctypes.c_double),     # 45: 外部伺服当前位置
        ("servo_actual_speed", ctypes.c_float),   # 46: 外部伺服当前速度
        ("servo_actual_torque", ctypes.c_float),  # 47: 外部伺服当前转矩
        ("exaxis_out_slimit_error", ctypes.c_uint8), # 48: 外部轴超出软限位错误

        # ========== 外部轴状态 (序号 49) ==========
        ("exaxis_status", ExtAxisStatus * 4),       # 49: 外部轴(UDP)状态 (4×29=116字节)

        # ========== 外部轴状态标志 (序号 50-51) ==========
        ("exaxis_act_flag", ctypes.c_uint8),       # 50: 外部轴激活标志
        ("exaxis_motion_state", ctypes.c_uint8),   # 51: 外部轴运动状态

        # ========== 模拟输入 (序号 52-53) ==========
        ("ctlbox_ai", ctypes.c_uint16 * 2),        # 52: 控制箱模拟量输入 [0-1]
        ("tool_ai", ctypes.c_uint16),               # 53: 末端模拟量输入

        # ========== 模拟输出 (序号 54-55) ==========
        ("ctlbox_ao", ctypes.c_uint16 * 2),        # 54: 控制箱模拟量输出 [0-1]
        ("tool_ao", ctypes.c_uint16),               # 55: 末端模拟量输出

        # ========== 夹爪数据 (序号 56-66) ==========
        ("gripper_fault_id", ctypes.c_uint8),      # 56: 错误夹爪号
        ("gripper_fault", ctypes.c_uint16),         # 57: 夹爪故障
        ("gripper_active", ctypes.c_uint16),       # 58: 夹爪激活状态
        ("gripper_position", ctypes.c_uint8),      # 59: 夹爪位置
        ("gripper_speed", ctypes.c_int8),          # 60: 夹爪速度
        ("gripper_current", ctypes.c_int8),        # 61: 夹爪电流
        ("gripper_tmp", ctypes.c_int),              # 62: 夹爪温度
        ("gripper_voltage", ctypes.c_int),          # 63: 夹爪电压
        ("gripper_rot_num", ctypes.c_float),        # 64: 旋转夹爪当前圈数
        ("gripper_rot_speed", ctypes.c_uint8),    # 65: 旋转夹爪当前速度
        ("gripper_rot_torque", ctypes.c_uint8),   # 66: 旋转夹爪当前力矩

        # ========== 故障码 (序号 67-68) ==========
        ("main_err_code", ctypes.c_int),            # 67: 主故障码
        ("sub_err_code", ctypes.c_int),             # 68: 子故障码

        # ========== 焊接状态 (序号 69) ==========
        ("weld_state", WeldState),                  # 69: 焊接状态

        # ========== SmartTool (序号 70) ==========
        ("smarttool_btn_state", ctypes.c_int),      # 70: SmartTool按钮状态

        # ========== 坐标系 (序号 71-74) ==========
        ("tool_coord", ctypes.c_double * 6),        # 71: 当前工具坐标系数值 [x,y,z,rx,ry,rz]
        ("wobj_coord", ctypes.c_double * 6),        # 72: 当前工件坐标系数值 [x,y,z,rx,ry,rz]
        ("extool_coord", ctypes.c_double * 6),     # 73: 当前外部工具坐标系数值 [x,y,z,rx,ry,rz]
        ("exAxis_coord", ctypes.c_double * 6),    # 74: 当前扩展轴坐标系数值 [x,y,z,rx,ry,rz]

        # ========== 负载 (序号 75-76) ==========
        ("load_weight", ctypes.c_double),           # 75: 当前机器人负载重量 (kg)
        ("load_cog", ctypes.c_double * 3),         # 76: 当前机器人负载质心 [x,y,z] (mm)
    ]

    @classmethod
    def from_bytes(cls, data: bytes) -> "RobotStatusPkg":
        """从字节数组创建结构体"""
        if len(data) > 650:
            data = data[:650]
        elif len(data) < 650:
            data = data + b'\x00' * (650 - len(data))
        return cls.from_buffer_copy(data)


class RobotStatus:
    """机器人状态访问接口

    提供友好的属性访问方式
    """

    # 程序状态字典
    PROGRAM_STATE_DICT = {
        1: "STOP",
        2: "RUNNING",
        3: "PAUSE",
        4: "DRAG"
    }

    # 错误码字典
    ERROR_CODE_DICT = {
        0: "NO_ERROR",
        1: "ERROR_DRIVER",
        2: "ERROR_JOINT_POSI_OUT_RANGE",
        3: "ERROR_COLLISION",
        4: "ERROR_SINGULAR_POINT",
        5: "ERROR_SLAVE_STATION",
        6: "ERROR_COMMAND_POINT",
        7: "ERROR_IO",
        8: "ERROR_GRIPPER",
        9: "ERROR_FILE",
        10: "ERROR_PARAM",
        11: "ERROR_EXP_AXIS_OUT_RANGE",
        12: "WARN_JOINT_CONFIG"
    }

    # 机器人模式字典
    ROBOT_MODE_DICT = {
        0: "MODE_AUTO",
        1: "MODE_MANUAL",
        2: "MODE_DRAG"
    }

    def __init__(self, pkg: RobotStatusPkg):
        self._pkg = pkg

    # ========================================================================
    # 基本状态
    # ========================================================================
    @property
    def program_state(self) -> int:
        """获取程序运行状态 1-停止；2-运行；3-暂停；4-拖动"""
        return self._pkg.program_state

    @property
    def program_state_msg(self) -> str:
        """获取程序运行状态描述"""
        return self.PROGRAM_STATE_DICT.get(self._pkg.program_state, "UNKNOWN")

    @property
    def error_code(self) -> int:
        """获取错误码"""
        return self._pkg.error_code

    @property
    def error_code_msg(self) -> str:
        """获取错误码描述"""
        return self.ERROR_CODE_DICT.get(self._pkg.error_code, "UNKNOWN")

    @property
    def robot_mode(self) -> int:
        """获取机器人模式 0-自动模式；1-手动模式；2-拖动模式"""
        return self._pkg.robot_mode

    @property
    def robot_mode_msg(self) -> str:
        """获取机器人模式描述"""
        return self.ROBOT_MODE_DICT.get(self._pkg.robot_mode, "UNKNOWN")

    # ========================================================================
    # 位置数据
    # ========================================================================
    @property
    def joint_positions(self) -> list:
        """获取关节角度 [j1, j2, j3, j4, j5, j6] 单位: rad"""
        return list(self._pkg.jt_cur_pos)

    @property
    def tcp_position(self) -> list:
        """获取工具末端位姿 [x, y, z, rx, ry, rz]"""
        return list(self._pkg.tool_pose)

    @property
    def tool_id(self) -> int:
        """获取工具ID"""
        return self._pkg.tool_id

    @property
    def joint_torques(self) -> list:
        """获取关节力矩 [t1, t2, t3, t4, t5, t6] 单位: N·m"""
        return list(self._pkg.jt_cur_tor)

    # ========================================================================
    # 程序信息
    # ========================================================================
    @property
    def program_name(self) -> str:
        """获取运行程序名称"""
        return self._pkg.program_name.decode('utf-8').rstrip('\x00')

    @property
    def program_all_line_num(self) -> int:
        """获取程序总行数"""
        return self._pkg.program_all_line_num

    @property
    def program_cur_line(self) -> int:
        """获取程序当前行号"""
        return self._pkg.program_cur_line

    # ========================================================================
    # 数字IO
    # ========================================================================
    @property
    def ctlbox_do(self) -> tuple:
        """获取控制箱数字输出 (15-8, 7-0)"""
        return (self._pkg.ctlbox_do_15_8, self._pkg.ctlbox_do_7_0)

    @property
    def tool_do(self) -> int:
        """获取工具末端数字输出 (仅 bit0-1 有效)"""
        return self._pkg.tool_do_1_0 & 0x03

    @property
    def ctlbox_di(self) -> tuple:
        """获取控制箱数字输入 (15-8, 7-0)"""
        return (self._pkg.ctlbox_di_15_8, self._pkg.ctlbox_di_7_0)

    @property
    def tool_di(self) -> int:
        """获取工具末端数字输入 (仅 bit0-1 有效)"""
        return self._pkg.tool_di_1_0 & 0x03

    # ========================================================================
    # 六维力传感器
    # ========================================================================
    @property
    def force_sensor(self) -> list:
        """获取六维力传感器数据 [fx, fy, fz, tx, ty, tz]"""
        return list(self._pkg.FT_data)

    @property
    def force_sensor_active(self) -> bool:
        """获取力传感器激活状态"""
        return bool(self._pkg.FT_ActStatus)

    # ========================================================================
    # 运动状态
    # ========================================================================
    @property
    def emergency_stop(self) -> bool:
        """获取急停标志位"""
        return bool(self._pkg.EmergencyStop)

    @property
    def motion_done(self) -> bool:
        """获取机器人运动到位信号"""
        return bool(self._pkg.robot_motion_done)

    @property
    def gripper_motion_done(self) -> int:
        """获取夹爪运动到位信号"""
        return self._pkg.gripper_motion_done

    # ========================================================================
    # 外部伺服
    # ========================================================================
    @property
    def servo_id(self) -> int:
        """获取外部伺服驱动器ID"""
        return self._pkg.servo_id

    @property
    def servo_errcode(self) -> int:
        """获取外部伺服驱动器故障码"""
        return self._pkg.servo_errcode

    @property
    def servo_state(self) -> int:
        """获取外部伺服驱动器状态"""
        return self._pkg.servo_state

    @property
    def servo_actual_pos(self) -> float:
        """获取外部伺服当前位置"""
        return self._pkg.servo_actual_pos

    @property
    def servo_actual_speed(self) -> float:
        """获取外部伺服当前速度"""
        return self._pkg.servo_actual_speed

    @property
    def servo_actual_torque(self) -> float:
        """获取外部伺服当前转矩"""
        return self._pkg.servo_actual_torque

    @property
    def exaxis_out_slimit_error(self) -> int:
        """获取外部轴超出软限位错误"""
        return self._pkg.exaxis_out_slimit_error

    # ========================================================================
    # 外部轴状态
    # ========================================================================
    @property
    def exaxis_status(self) -> list:
        """获取外部轴(UDP)状态列表"""
        return list(self._pkg.exaxis_status)

    @property
    def exaxis_act_flag(self) -> int:
        """获取外部轴激活标志"""
        return self._pkg.exaxis_act_flag

    @property
    def exaxis_motion_state(self) -> int:
        """获取外部轴运动状态"""
        return self._pkg.exaxis_motion_state

    # ========================================================================
    # 模拟IO
    # ========================================================================
    @property
    def ctlbox_ai(self) -> list:
        """获取控制箱模拟输入 [ai0, ai1]"""
        return list(self._pkg.ctlbox_ai)

    @property
    def tool_ai(self) -> int:
        """获取工具模拟输入"""
        return self._pkg.tool_ai

    @property
    def ctlbox_ao(self) -> list:
        """获取控制箱模拟输出 [ao0, ao1]"""
        return list(self._pkg.ctlbox_ao)

    @property
    def tool_ao(self) -> int:
        """获取工具模拟输出"""
        return self._pkg.tool_ao

    # ========================================================================
    # 夹爪数据
    # ========================================================================
    @property
    def gripper_fault_id(self) -> int:
        """获取错误夹爪号"""
        return self._pkg.gripper_fault_id

    @property
    def gripper_fault(self) -> int:
        """获取夹爪故障"""
        return self._pkg.gripper_fault

    @property
    def gripper_active(self) -> int:
        """获取夹爪激活状态"""
        return self._pkg.gripper_active

    @property
    def gripper_position(self) -> int:
        """获取夹爪位置"""
        return self._pkg.gripper_position

    @property
    def gripper_speed(self) -> int:
        """获取夹爪速度"""
        return self._pkg.gripper_speed

    @property
    def gripper_current(self) -> int:
        """获取夹爪电流"""
        return self._pkg.gripper_current

    @property
    def gripper_tmp(self) -> int:
        """获取夹爪温度"""
        return self._pkg.gripper_tmp

    @property
    def gripper_voltage(self) -> int:
        """获取夹爪电压"""
        return self._pkg.gripper_voltage

    @property
    def gripper_rot_num(self) -> float:
        """获取旋转夹爪当前圈数"""
        return self._pkg.gripper_rot_num

    @property
    def gripper_rot_speed(self) -> int:
        """获取旋转夹爪当前速度"""
        return self._pkg.gripper_rot_speed

    @property
    def gripper_rot_torque(self) -> int:
        """获取旋转夹爪当前力矩"""
        return self._pkg.gripper_rot_torque

    # ========================================================================
    # 故障码
    # ========================================================================
    @property
    def main_err_code(self) -> int:
        """获取主故障码"""
        return self._pkg.main_err_code

    @property
    def sub_err_code(self) -> int:
        """获取子故障码"""
        return self._pkg.sub_err_code

    # ========================================================================
    # 焊接状态
    # ========================================================================
    @property
    def weld_state(self) -> tuple:
        """获取焊接状态 (breakOffState, weldArcState)"""
        return (self._pkg.weld_state.breakOffState, self._pkg.weld_state.weldArcState)

    # ========================================================================
    # SmartTool
    # ========================================================================
    @property
    def smarttool_btn_state(self) -> int:
        """获取SmartTool按钮状态"""
        return self._pkg.smarttool_btn_state

    # ========================================================================
    # 坐标系
    # ========================================================================
    @property
    def tool_coord(self) -> list:
        """获取当前工具坐标系数值 [x,y,z,rx,ry,rz]"""
        return list(self._pkg.tool_coord)

    @property
    def wobj_coord(self) -> list:
        """获取当前工件坐标系数值 [x,y,z,rx,ry,rz]"""
        return list(self._pkg.wobj_coord)

    @property
    def extool_coord(self) -> list:
        """获取当前外部工具坐标系数值 [x,y,z,rx,ry,rz]"""
        return list(self._pkg.extool_coord)

    @property
    def exAxis_coord(self) -> list:
        """获取当前扩展轴坐标系数值 [x,y,z,rx,ry,rz]"""
        return list(self._pkg.exAxis_coord)

    # ========================================================================
    # 负载
    # ========================================================================
    @property
    def load_weight(self) -> float:
        """获取当前机器人负载重量 (kg)"""
        return self._pkg.load_weight

    @property
    def load_cog(self) -> list:
        """获取当前机器人负载质心 [x,y,z] (mm)"""
        return list(self._pkg.load_cog)

# ============================================================================
# AkaiFrStatus 主类
# ============================================================================

class AkaiFrStatus:
    """法奥机器人状态采集客户端 (8083端口)

    主要改进:
    1. 使用 ctypes.Structure 高效解析数据
    2. RobotStatus 包装类提供友好的属性访问
    3. 完善的连接管理和重连机制
    4. 支持上下文管理器

    使用示例:
        with AkaiFrStatus() as robot:
            robot.update()
            print(robot.status.joint_positions)
    """

    # ========== 连接稳定性配置 ==========
    RECONNECT_MAX_RETRIES = 3
    RECONNECT_INTERVAL = 1.0
    RECV_TIMEOUT = 0.5
    MAX_RECV_RETRIES = 3

    def __init__(self, ip_address: str = "192.168.58.2", port: int = 8083, period_ms: int = 8):
        """
        初始化状态采集客户端

        Args:
            ip_address: 机械臂 IP 地址
            port: 状态反馈端口号 (默认 8083)
            period_ms: 状态反馈周期 (毫秒)
        """
        self.ip_address = ip_address
        self.port = port
        self.period_ms = period_ms

        self.is_connect = False
        self._close_flag = False
        self._stop_event = threading.Event()
        self._update_thread = threading.Thread()

        self.point_record_btn_press_callback = None
        self.point_record_btn_release_callback = None

        self._status_pkg: RobotStatusPkg = RobotStatusPkg()
        self._last_tool_di = 0

        self._init_socket_with_retry()
        if not self._receive_with_retry():
            self._close_socket()
            raise ConnectionError(
                f"无法接收 {self.ip_address}:{self.port} 的状态数据。\n"
                f"提示: 8083端口同时只允许单个客户端连接。\n"
                f"请检查是否有其他脚本或Jupyter Kernel占用了8083端口，"
                f"关闭其他占用端口的程序后重试。"
            )

    def _init_socket_with_retry(self):
        """初始化 Socket 客户端，带重连机制

        连接失败时抛出明确的错误提示，提示用户检查端口占用情况
        """
        for attempt in range(self.RECONNECT_MAX_RETRIES):
            try:
                self._init_socket()
                self.is_connect = True
                return
            except (socket.timeout, socket.error, ConnectionRefusedError) as e:
                if attempt < self.RECONNECT_MAX_RETRIES - 1:
                    time.sleep(self.RECONNECT_INTERVAL)
        raise ConnectionError(
            f"无法连接到 {self.ip_address}:{self.port}，"
            f"请确认机器人已开机且网络正常。\n"
            f"提示: 8083端口同时只允许单个客户端连接。\n"
            f"请检查是否有其他脚本或Jupyter Kernel占用了8083端口，"
            f"关闭其他占用端口的程序后重试。"
        )

    def _init_socket(self):
        """初始化 Socket"""
        self.client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.client.connect((self.ip_address, self.port))
        self.client.settimeout(self.RECV_TIMEOUT)

    def _receive_with_retry(self):
        """接收内容帧，带重试机制"""
        for attempt in range(self.MAX_RECV_RETRIES):
            try:
                if self._recv_frame():
                    return True
            except (socket.timeout, socket.error, OSError):
                if not self._reconnect():
                    break
            time.sleep(0.1)
        return False

    def _recv_frame(self) -> bool:
        """接收一帧数据

        帧格式:
        - 帧头: 2字节 (0x5A5A)
        - 帧计数: 1字节
        - 数据长度: 2字节 (小端序)
        - 数据内容: N字节
        - 校验和: 2字节 (小端序, 帧头到数据内容所有字节之和)
          FR5 vendor patch: 原实现只读 1 字节; 控制器 v3.9.4 实测相邻帧头相距 657 字节 (650 字节数据)

        自动跳过帧头之前的残留数据,确保读取最新有效帧
        """
        # 清空缓冲区,确保读取的是最新帧
        self.empty_cache()

        # 查找帧头 0x5A5A
        header = self._find_frame_header()
        if header is None:
            return False

        # 接收帧计数
        frame_cnt = self._recv_exact(1)
        self.frame_count = frame_cnt[0]

        # 接收数据长度
        len_bytes = self._recv_exact(2)
        data_len = int.from_bytes(len_bytes, 'little')

        # 接收数据内容
        data_bytes = self._recv_exact(data_len)

        # 接收校验和 (FR5 vendor patch: 2 字节小端)
        checksum_received = int.from_bytes(self._recv_exact(2), 'little')

        # 校验
        checksum_calculated = sum(header + frame_cnt + len_bytes + data_bytes) & 0xFFFF

        if checksum_calculated != checksum_received:
            return False

        self._status_pkg = RobotStatusPkg.from_bytes(data_bytes)
        return True

    def _find_frame_header(self) -> bytes:
        """查找帧头 0x5A5A, 跳过中间可能存在的残留数据

        按字节搜索,直到找到连续的 0x5A 0x5A
        """
        while True:
            byte1 = self._recv_exact(1)
            if byte1[0] == 0x5A:
                # 可能是帧头,再读一个字节确认
                byte2 = self._recv_exact(1)
                if byte2[0] == 0x5A:
                    return b'\x5A\x5A'
                # byte2 不是 0x5A, 继续往后找 (byte2 被跳过,但已读过的数据不会影响后续)
                continue

    def _recv_exact(self, n: int) -> bytes:
        """接收精确 n 字节"""
        data = b''
        while len(data) < n:
            chunk = self.client.recv(n - len(data))
            if not chunk:
                raise socket.error("Connection closed")
            data += chunk
        return data

    def _reconnect(self) -> bool:
        """尝试重连 Socket"""
        self._close_socket()
        for attempt in range(self.RECONNECT_MAX_RETRIES):
            try:
                self._init_socket()
                self.is_connect = True
                return True
            except (socket.timeout, socket.error, ConnectionRefusedError):
                time.sleep(self.RECONNECT_INTERVAL)
        self.is_connect = False
        return False

    def _close_socket(self):
        """关闭 Socket"""
        try:
            if hasattr(self, 'client') and self.client:
                self.client.close()
        except Exception:
            pass
        self.is_connect = False

    def update(self) -> bool:
        """更新状态数据"""
        try:
            ret = self._recv_frame()
        except (socket.timeout, socket.error, OSError):
            if self._reconnect():
                try:
                    ret = self._recv_frame()
                except Exception:
                    return False
            else:
                return False

        self._handle_point_record_callback()
        return ret

    def _handle_point_record_callback(self):
        """处理示教点位按钮回调"""
        current_tool_di = self._status_pkg.tool_di_1_0
        is_press = ((current_tool_di & 0x10) >> 4) == 0

        if is_press != self._last_tool_di:
            if is_press and self.point_record_btn_press_callback:
                self.point_record_btn_press_callback()
            elif not is_press and self.point_record_btn_release_callback:
                self.point_record_btn_release_callback()
        self._last_tool_di = is_press

    @property
    def status(self) -> RobotStatus:
        """获取机器人状态访问接口"""
        return RobotStatus(self._status_pkg)

    def empty_cache(self):
        """清空 socket 缓冲区

        FR5 vendor patch: 原实现以 0.1 s 超时循环 recv, 直到连接空闲 0.1 s 才返回;
        控制器每 10 ms 推送一帧, 连接永远不会空闲, 导致 update() 卡死。
        现改为非阻塞读取, 只丢弃调用时已在缓冲区中的数据。
        """
        if self.client:
            try:
                self.client.setblocking(False)
                while True:
                    data = self.client.recv(65536)
                    if not data:
                        break
            except (BlockingIOError, InterruptedError):
                pass
            except Exception:
                pass
            finally:
                self.client.settimeout(self.RECV_TIMEOUT)

    def reconnect(self) -> bool:
        """手动重连"""
        return self._reconnect()

    def close(self) -> int:
        """关闭连接，释放资源"""
        self._close_flag = True
        self._stop_event.set()

        if self._update_thread.is_alive():
            self._update_thread.join(timeout=2.0)

        self._close_socket()
        self.is_connect = False

        print("AkaiFrStatus connection closed.")
        return 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    @property
    def is_connected(self) -> bool:
        """返回连接是否活跃"""
        return self.is_connect


# ============================================================================
# 兼容性别名
# ============================================================================

def read_uint8(data_bytes, start):
    value_bytes = data_bytes[start:start+1]
    return int.from_bytes(value_bytes, 'little')

def read_uint16(data_bytes, start):
    value_bytes = data_bytes[start:start+2]
    return int.from_bytes(value_bytes, 'little')

def read_uint32(data_bytes, start):
    value_bytes = data_bytes[start:start+4]
    return int.from_bytes(value_bytes, 'little')

def read_double(data_bytes, start):
    value_bytes = data_bytes[start:start+8]
    return float.from_bytes(value_bytes, 'little')

def read_double_list(data_bytes, start, num):
    value_list_bytes = data_bytes[start:start+8*num]
    return list(float.from_bytes(value_list_bytes[i:i+8], 'little') for i in range(0, len(value_list_bytes), 8))

def read_string(data_bytes, start, length):
    return data_bytes[start: start + length].decode("utf-8")
