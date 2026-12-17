"""
夹爪与工具类 RPC 方法

包含:
- 夹爪: Gripper*, ActGripper, MoveGripper
- 吸盘: Sucker*, WaitSuckerState
import socket
"""
import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def gripper_method(func):
    """夹爪相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class GripperMethods:
    """夹爪与工具方法 mixin"""

    # ========== 夹爪 ==========

    @log_call
    def ActGripper(self, index, action):
        """
        @brief 执行夹爪动作
        @param index: 夹爪索引
        @param action: 动作 0-张开 1-闭合
        @return 错误码 成功-0 失败-错误码
        """
        index = int(index)
        action = int(action)
        flag = True
        while flag:
            try:
                error = self.robot.ActGripper(index, action)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetGripperActivateStatus(self):
        """
        @brief 获取夹爪激活状态
        @return (错误码, fault, 状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripper_active
        else:
            raise RobotError(
                "此函数 GetGripperActivateStatus 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def GetGripperConfig(self):
        """
        @brief 获取夹爪配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetGripperConfig()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def SetGripperConfig(self, company, device, softversion=0, bus=0):
        """
        @brief 设置夹爪配置
        @param company: 厂商
        @param device: 设备型号
        @param softversion: 软件版本
        @param bus: 总线类型
        @return 错误码 成功-0 失败-错误码
        """
        company = int(company)
        device = int(device)
        softversion = int(softversion)
        bus = int(bus)
        flag = True
        while flag:
            try:
                error = self.robot.SetGripperConfig(company, device, softversion, bus)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetGripperMotionDone(self):
        """
        @brief 获取夹爪运动完成状态
        @return (错误码, [fault, status])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            fault = self.robot_state_pkg.gripper_fault
            status = self.robot_state_pkg.gripper_motiondone
            return 0, [fault, status]
        # 降级到 RPC 调用
        flag = True
        while flag:
            try:
                result = self.robot.GetGripperMotionDone()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else [None, None]

    @log_call
    def GetGripperCurPosition(self):
        """
        @brief 获取夹爪当前位置
        @return (错误码, fault, 位置)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripper_position
        # 降级到 RPC 调用
        flag = True
        while flag:
            try:
                result = self.robot.GetGripperCurPosition()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else [None, None]

    @log_call
    def GetGripperCurSpeed(self):
        """
        @brief 获取夹爪当前速度
        @return (错误码, fault, 速度)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripper_speed
        # 降级到 RPC 调用
        flag = True
        while flag:
            try:
                result = self.robot.GetGripperCurSpeed()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetGripperCurCurrent(self):
        """
        @brief 获取夹爪当前电流
        @return (错误码, fault, 电流)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripper_current
        # 降级到 RPC 调用
        flag = True
        while flag:
            try:
                result = self.robot.GetGripperCurCurrent()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else [None, None]

    @log_call
    def GetGripperTemp(self):
        """
        @brief 获取夹爪温度
        @return (错误码, fault, 温度)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripper_tmp
        # 降级到 RPC 调用
        flag = True
        while flag:
            try:
                result = self.robot.GetGripperTemp()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else [None, None]

    @log_call
    def GetGripperVoltage(self):
        """
        @brief 获取夹爪电压
        @return (错误码, fault, 电压)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripper_voltage
        # 降级到 RPC 调用
        flag = True
        while flag:
            try:
                result = self.robot.GetGripperVoltage()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else [None, None]

    @log_call
    def GetGripperRotNum(self):
        """
        @brief 获取旋转夹爪圈数
        @return (错误码, fault, 圈数)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripperRotNum
        else:
            raise RobotError(
                "此函数 GetGripperRotNum 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def GetGripperRotSpeed(self):
        """
        @brief 获取旋转夹爪速度
        @return (错误码, fault, 速度)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripperRotSpeed
        else:
            raise RobotError(
                "此函数 GetGripperRotSpeed 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def GetGripperRotTorque(self):
        """
        @brief 获取旋转夹爪扭矩
        @return (错误码, fault, 扭矩)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.gripper_fault, self.robot_state_pkg.gripperRotTorque
        else:
            raise RobotError(
                "此函数 GetGripperRotTorque 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def MoveGripper(self, index, pos, vel, force, maxtime, block, type, rotNum, rotVel, rotTorque):
        """
        @brief 移动夹爪
        @param index: 夹爪索引
        @param pos: 位置
        @param vel: 速度
        @param force: 力
        @param maxtime: 最大时间
        @param block: 阻塞标志
        @param type: 类型
        @param rotNum: 旋转圈数
        @param rotVel: 旋转速度
        @param rotTorque: 旋转扭矩
        @return 错误码 成功-0 失败-错误码
        """
        index = int(index)
        pos = int(pos)
        vel = int(vel)
        force = int(force)
        maxtime = int(maxtime)
        block = int(block)
        type = int(type)
        rotNum = float(rotNum)
        rotVel = int(rotVel)
        rotTorque = int(rotTorque)
        flag = True
        while flag:
            try:
                error = self.robot.MoveGripper(index, pos, vel, force, maxtime, block, type, rotNum, rotVel, rotTorque)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 吸盘 ==========

    @log_call
    def GetSuckerState(self, slaveID):
        """
        @brief 获取吸盘状态
        @param slaveID: 从站ID
        @return (错误码, 状态)
        """
        slaveID = int(slaveID)
        flag = True
        while flag:
            try:
                result = self.robot.GetSuckerState(slaveID)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetSuckerCtrl(self, slaveID, len, ctrlValue):
        """
        @brief 设置吸盘控制
        @param slaveID: 从站ID
        @param len: 长度
        @param ctrlValue: 控制值
        @return 错误码 成功-0 失败-错误码
        """
        slaveID = int(slaveID)
        len = int(len)
        ctrlValue = int(ctrlValue)
        flag = True
        while flag:
            try:
                error = self.robot.SetSuckerCtrl(slaveID, len, ctrlValue)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def WaitSuckerState(self, slaveID, state, ms):
        """
        @brief 等待吸盘状态
        @param slaveID: 从站ID
        @param state: 目标状态
        @param ms: 超时时间 ms
        @return 错误码 成功-0 失败-错误码
        """
        slaveID = int(slaveID)
        state = int(state)
        ms = int(ms)
        flag = True
        while flag:
            try:
                error = self.robot.WaitSuckerState(slaveID, state, ms)
                flag = False
            except socket.error:
                flag = True
        return error
