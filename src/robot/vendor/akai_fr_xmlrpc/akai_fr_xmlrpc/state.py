"""
状态数据结构

定义机器人状态相关的数据结构
"""

import ctypes
from ctypes import Structure, c_uint8, c_int, c_double, c_float, c_uint16


class ROBOT_AUX_STATE(Structure):
    """伺服驱动器状态"""
    _pack_ = 1
    _fields_ = [
        ("servoId", c_uint8),         # 伺服驱动器ID号
        ("servoErrCode", c_int),     # 伺服驱动器故障码
        ("servoState", c_int),       # 伺服驱动器状态
        ("servoPos", c_double),      # 伺服当前位置
        ("servoVel", c_float),       # 伺服当前速度
        ("servoTorque", c_float),    # 伺服当前转矩
    ]


class EXT_AXIS_STATUS(Structure):
    """扩展轴状态"""
    _pack_ = 1
    _fields_ = [
        ("pos", c_double),        # 扩展轴位置
        ("vel", c_double),        # 扩展轴速度
        ("errorCode", c_int),     # 扩展轴故障码
        ("ready", c_uint8),        # 伺服准备好
        ("inPos", c_uint8),        # 伺服到位
        ("alarm", c_uint8),        # 伺服报警
        ("flerr", c_uint8),        # 跟随误差
        ("nlimit", c_uint8),       # 到负限位
        ("pLimit", c_uint8),       # 到正限位
        ("mdbsOffLine", c_uint8),  # 驱动器485总线掉线
        ("mdbsTimeout", c_uint8),  # 控制卡与控制箱485通信超时
        ("homingStatus", c_uint8), # 扩展轴回零状态
    ]


class WELDING_BREAKOFF_STATE(Structure):
    """焊接中断状态"""
    _pack_ = 1
    _fields_ = [
        ("breakOffState", ctypes.c_uint8),        # 焊接中断状态
        ("weldArcState", ctypes.c_uint8),        # 焊接电弧中断状态
    ]


class RobotStatePkg(Structure):
    """机器人状态反馈数据包"""
    _pack_ = 1
    _fields_ = [
        ("frame_head", ctypes.c_uint16),      # 帧头 0x5A5A
        ("frame_cnt", ctypes.c_uint8),         # 帧计数
        ("data_len", ctypes.c_uint16),        # 数据长度
        ("program_state", ctypes.c_uint8),     # 程序运行状态，1-停止；2-运行；3-暂停
        ("robot_state", ctypes.c_uint8),       # 机器人运动状态，1-停止；2-运行；3-暂停；4-拖动
        ("main_code", ctypes.c_int),          # 主故障码
        ("sub_code", ctypes.c_int),           # 子故障码
        ("robot_mode", ctypes.c_uint8),        # 机器人模式，0-自动模式；1-手动模式
        ("jt_cur_pos", ctypes.c_double * 6),  # 机器人当前关节位置
        ("tl_cur_pos", ctypes.c_double * 6),  # 工具当前位姿
        ("flange_cur_pos", ctypes.c_double * 6),  # 末端法兰当前位姿
        ("actual_qd", ctypes.c_double * 6),  # 机器人当前关节速度
        ("actual_qdd", ctypes.c_double * 6),  # 机器人当前关节加速度
        ("target_TCP_CmpSpeed", ctypes.c_double * 2),  # TCP合成指令速度
        ("target_TCP_Speed", ctypes.c_double * 6),  # TCP指令速度
        ("actual_TCP_CmpSpeed", ctypes.c_double * 2),  # TCP合成实际速度
        ("actual_TCP_Speed", ctypes.c_double * 6),  # TCP实际速度
        ("jt_cur_tor", ctypes.c_double * 6),  # 当前扭矩
        ("tool", ctypes.c_int),  # 工具号
        ("user", ctypes.c_int),  # 工件号
        ("cl_dgt_output_h", ctypes.c_uint8),  # 数字输出15-8
        ("cl_dgt_output_l", ctypes.c_uint8),  # 数字输出7-0
        ("tl_dgt_output_l", ctypes.c_uint8),  # 工具数字输出7-0
        ("cl_dgt_input_h", ctypes.c_uint8),  # 数字输入15-8
        ("cl_dgt_input_l", ctypes.c_uint8),  # 数字输入7-0
        ("tl_dgt_input_l", ctypes.c_uint8),  # 工具数字输入7-0
        ("cl_analog_input", ctypes.c_uint16 * 2),  # 控制箱模拟量输入
        ("tl_anglog_input", ctypes.c_uint16),  # 工具模拟量输入
        ("ft_sensor_raw_data", ctypes.c_double * 6),  # 力/扭矩传感器原始数据
        ("ft_sensor_data", ctypes.c_double * 6),  # 力/扭矩传感器数据
        ("ft_sensor_active", ctypes.c_uint8),  # 力/扭矩传感器激活状态
        ("EmergencyStop", ctypes.c_uint8),  # 急停标志
        ("motion_done", ctypes.c_int),  # 到位信号
        ("gripper_motiondone", ctypes.c_uint8),  # 夹爪运动完成信号
        ("mc_queue_len", ctypes.c_int),  # 运动队列长度
        ("collisionState", ctypes.c_uint8),  # 碰撞检测
        ("trajectory_pnum", ctypes.c_int),  # 轨迹点编号
        ("safety_stop0_state", ctypes.c_uint8),  # 安全停止信号SI0
        ("safety_stop1_state", ctypes.c_uint8),  # 安全停止信号SI1
        ("gripper_fault_id", ctypes.c_uint8),  # 错误夹爪号
        ("gripper_fault", ctypes.c_uint16),  # 夹爪故障
        ("gripper_active", ctypes.c_uint16),  # 夹爪激活状态
        ("gripper_position", ctypes.c_uint8),  # 夹爪位置
        ("gripper_speed", ctypes.c_int8),  # 夹爪速度
        ("gripper_current", ctypes.c_int8),  # 夹爪电流
        ("gripper_tmp", ctypes.c_int),  # 夹爪温度
        ("gripper_voltage", ctypes.c_int),  # 夹爪电压
        ("auxState", ROBOT_AUX_STATE),  # 485扩展轴状态
        ("extAxisStatus", EXT_AXIS_STATUS * 4),  # UDP扩展轴状态
        ("extDIState", ctypes.c_uint16 * 8),  # 扩展DI输入
        ("extDOState", ctypes.c_uint16 * 8),  # 扩展DO输出
        ("extAIState", ctypes.c_uint16 * 4),  # 扩展AI输入
        ("extAOState", ctypes.c_uint16 * 4),  # 扩展AO输出
        ("rbtEnableState", ctypes.c_int),  # 机器人使能状态
        ("jointDriverTorque", ctypes.c_double * 6),  # 关节驱动器当前扭矩
        ("jointDriverTemperature", ctypes.c_double * 6),  # 关节驱动器当前温度
        ("year", ctypes.c_uint16),  # 年
        ("mouth", ctypes.c_uint8),  # 月
        ("day", ctypes.c_uint8),  # 日
        ("hour", ctypes.c_uint8),  # 小时
        ("minute", ctypes.c_uint8),  # 分
        ("second", ctypes.c_uint8),  # 秒
        ("millisecond", ctypes.c_uint16),  # 毫秒
        ("softwareUpgradeState", ctypes.c_int),  # 机器人软件升级状态
        ("endLuaErrCode", ctypes.c_uint16),  # 末端LUA运行状态
        ("cl_analog_output", ctypes.c_uint16 * 2),  # 控制箱模拟量输出
        ("tl_analog_output", ctypes.c_uint16),  # 工具模拟量输出
        ("gripperRotNum", ctypes.c_float),  # 旋转夹爪当前旋转圈数
        ("gripperRotSpeed", ctypes.c_uint8),  # 旋转夹爪当前旋转速度百分比
        ("gripperRotTorque", ctypes.c_uint8),  # 旋转夹爪当前旋转力矩百分比
        ("weldingBreakOffState", WELDING_BREAKOFF_STATE),  # 焊接中断状态
        ("jt_tgt_tor", ctypes.c_double * 6),  # 关节指令力矩
        ("smartToolState", ctypes.c_int),  # SmartTool手柄按钮状态
        ("wideVoltageCtrlBoxTemp", ctypes.c_float),  # 宽电压控制箱温度
        ("wideVoltageCtrlBoxFanCurrent", ctypes.c_uint16),  # 宽电压控制箱风扇电流
        ("toolCoord", ctypes.c_double * 6),  # 工具坐标系
        ("wobjCoord", ctypes.c_double * 6),  # 工件坐标系
        ("extoolCoord", ctypes.c_double * 6),  # 外部工具坐标系
        ("exAxisCoord", ctypes.c_double * 6),  # 扩展轴坐标系
        ("load", ctypes.c_double),  # 负载质量
        ("loadCog", ctypes.c_double * 3),  # 负载质心
        ("lastServoTarget", ctypes.c_double * 6),  # 队列中最后一个ServoJ目标位置
        ("servoJCmdNum", ctypes.c_int),  # ServoJ指令计数
        ("check_sum", ctypes.c_uint16),  # 校验和
    ]


class RobotState:
    """机器人状态访问接口"""

    def __init__(self, state_pkg: RobotStatePkg):
        self._pkg = state_pkg

    @property
    def joint_positions(self) -> list:
        """获取关节位置 [j1, j2, j3, j4, j5, j6]"""
        return list(self._pkg.jt_cur_pos)

    @property
    def tcp_position(self) -> list:
        """获取TCP位置 [x, y, z, rx, ry, rz]"""
        return list(self._pkg.tl_cur_pos)

    @property
    def flange_position(self) -> list:
        """获取法兰位置 [x, y, z, rx, ry, rz]"""
        return list(self._pkg.flange_cur_pos)

    @property
    def joint_velocities(self) -> list:
        """获取关节速度"""
        return list(self._pkg.actual_qd)

    @property
    def joint_torques(self) -> list:
        """获取关节扭矩"""
        return list(self._pkg.jt_cur_tor)

    @property
    def tcp_velocity(self) -> list:
        """获取TCP速度 [vx, vy, vz, vrx, vry, vrz]"""
        return list(self._pkg.actual_TCP_Speed)

    @property
    def program_state(self) -> int:
        """获取程序运行状态 1-停止；2-运行；3-暂停"""
        return self._pkg.program_state

    @property
    def robot_state(self) -> int:
        """获取机器人运动状态 1-停止；2-运行；3-暂停；4-拖动"""
        return self._pkg.robot_state

    @property
    def robot_mode(self) -> int:
        """获取机器人模式 0-自动模式；1-手动模式"""
        return self._pkg.robot_mode

    @property
    def is_motion_done(self) -> bool:
        """运动是否完成"""
        return self._pkg.motion_done == 1

    @property
    def is_collision(self) -> bool:
        """是否碰撞"""
        return self._pkg.collisionState == 1

    @property
    def is_emergency_stop(self) -> bool:
        """是否急停"""
        return self._pkg.EmergencyStop == 1

    @property
    def tool_number(self) -> int:
        """获取当前工具号"""
        return self._pkg.tool

    @property
    def user_number(self) -> int:
        """获取当前工件号"""
        return self._pkg.user

    @property
    def error_code(self) -> tuple:
        """获取错误码 (主故障码, 子故障码)"""
        return (self._pkg.main_code, self._pkg.sub_code)
