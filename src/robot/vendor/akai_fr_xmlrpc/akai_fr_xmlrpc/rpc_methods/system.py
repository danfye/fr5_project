"""
系统相关 RPC 方法

包含所有系统相关的 RPC 调用:
- 系统信息: GetSoftwareVersion, GetHardwareversion, GetRobotSN, GetFirmwareVersion
- 程序控制: ProgramRun, ProgramStop, ProgramPause, ProgramResume
- 机器人控制: Mode, DragTeachSwitch, IsInDragTeach, RobotEnable
- 安装信息: GetRobotInstallAngle, SetRobotInstallAngle, GetRobotInstallPos, SetRobotInstallPos
- 其他系统: RebootController, ShutDownRobotOS, GetSystemClock
"""

import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def system_method(func):
    """系统相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class SystemMethods:
    """系统相关方法 mixin"""

    # ========== 模式与控制 ==========

    @log_call
    def Mode(self, state):
        """
        @brief 控制机器人手自动模式切换
        @param state: 0-自动模式 1-手动模式
        @return 错误码 成功-0 失败-错误码
        """
        state = int(state)
        flag = True
        while flag:
            try:
                error = self.robot.Mode(state)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def DragTeachSwitch(self, state):
        """
        @brief 控制机器人进入或退出拖动示教模式
        @param state: 0-退出拖动示教模式 1-进入拖动示教模式
        @return 错误码 成功-0 失败-错误码
        """
        state = int(state)
        flag = True
        while flag:
            try:
                error = self.robot.DragTeachSwitch(state)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def IsInDragTeach(self):
        """
        @brief 查询机器人是否处于拖动示教模式
        @return (错误码, 状态) 状态: 0-非拖动示教模式 1-拖动示教模式
        """
        flag = True
        while flag:
            try:
                _error = self.robot.IsInDragTeach()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, _error[1]
        else:
            return error, None

    @log_call
    def RobotEnable(self, state):
        """
        @brief 控制机器人上使能或下使能
        @param state: 0-下使能 1-上使能
        @return 错误码 成功-0 失败-错误码
        """
        state = int(state)
        flag = True
        while flag:
            try:
                error = self.robot.RobotEnable(state)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== SDK版本信息 ==========

    @log_call
    def GetSDKVersion(self):
        """
        @brief 查询SDK版本号
        @return (错误码, SDK版本信息)
        """
        return 0, ["SDK:V2.2.4", "Robot:V3.9.4"]

    @log_call
    def GetControllerIP(self):
        """
        @brief 查询控制器IP
        @return (错误码, IP地址)
        """
        while self.reconnect_flag:
            time.sleep(0.1)
        flag = True
        while flag:
            try:
                _error = self.robot.GetControllerIP()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, _error[1]
        else:
            return error, 0

    # ========== 速度加速度 ==========

    # ========== 系统信息 ==========

    @log_call
    def GetSoftwareVersion(self):
        """
        @brief 获取软件版本
        @return (错误码, 机械臂型号, Web版本, 运动控制器版本)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetSoftwareVersion()
                flag = False
            except socket.error:
                flag = True
        error = result[0]
        if error == 0:
            return error, result[1], result[2], result[3]
        else:
            return error, None, None, None

    @log_call
    def GetHardwareversion(self):
        """
        @brief 获取硬件版本
        @return (错误码, 控制箱版本, 驱动1版本, 驱动2版本, 驱动3版本, 驱动4版本, 驱动5版本, 驱动6版本, 末端版本)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetSlaveHardVersion()
                flag = False
            except socket.error:
                flag = True
        error = result[0]
        if error == 0:
            return error, result[1], result[2], result[3], result[4], result[5], result[6], result[7], result[8]
        else:
            return error, None, None, None, None, None, None, None, None

    @log_call
    def GetFirmwareVersion(self):
        """
        @brief 获取固件版本
        @return (错误码, 控制箱固件版本, 驱动1固件版本, 驱动2固件版本, 驱动3固件版本, 驱动4固件版本, 驱动5固件版本, 驱动6固件版本, 末端固件版本)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetSlaveFirmVersion()
                flag = False
            except socket.error:
                flag = True
        error = result[0]
        if error == 0:
            return error, result[1], result[2], result[3], result[4], result[5], result[6], result[7], result[8]
        else:
            return error, None, None, None, None, None, None, None, None

    @log_call
    def GetRobotSN(self):
        """
        @brief 获取机器人序列号
        @return (错误码, 序列号)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetRobotSN()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetSystemClock(self):
        """
        @brief 获取系统时钟
        @return (错误码, 系统时钟值)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetSystemClock()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetRobotInstallAngle(self):
        """
        @brief 获取机器人安装角度
        @return (错误码, [Y轴角度, Z轴角度])
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetRobotInstallAngle()
                flag = False
            except socket.error:
                flag = True
        error = result[0]
        if error == 0:
            return error, [result[1], result[2]]
        else:
            return error, None

    @log_call
    def SetRobotInstallAngle(self, yangle, zangle):
        """
        @brief 设置机器人安装角度
        @param yangle: Y轴角度
        @param zangle: Z轴角度
        @return 错误码 成功-0 失败-错误码
        """
        yangle = float(yangle)
        zangle = float(zangle)
        flag = True
        while flag:
            try:
                error = self.robot.SetRobotInstallAngle(yangle, zangle)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetRobotInstallPos(self):
        """
        @brief 获取机器人安装位置
        @return (错误码, 安装位置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetRobotInstallPos()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetRobotInstallPos(self, method):
        """
        @brief 设置机器人安装位置
        @param method: 安装方法
        @return 错误码 成功-0 失败-错误码
        """
        method = int(method)
        flag = True
        while flag:
            try:
                error = self.robot.SetRobotInstallPos(method)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 程序控制 ==========

    @log_call
    def ProgramRun(self):
        """
        @brief 运行程序
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ProgramRun()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ProgramStop(self):
        """
        @brief 停止程序
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ProgramStop()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ProgramPause(self):
        """
        @brief 暂停程序
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ProgramPause()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ProgramResume(self):
        """
        @brief 恢复程序
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ProgramResume()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetProgramState(self):
        """
        @brief 获取程序状态
        @return (错误码, 状态) 1-停止 2-运行 3-暂停
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, self.robot_state_pkg.robot_state
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetProgramState(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1] if result[0] == 0 else None



    @log_call
    def GetMotionQueueLength(self):
        """
        @brief 获取运动队列长度
        @return (错误码, 队列长度)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, self.robot_state_pkg.mc_queue_len
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetMotionQueueLength(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetLoadedProgram(self):
        """
        @brief 获取已加载程序
        @return (错误码, 程序名)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetLoadedProgram()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def ProgramLoad(self, program_name):
        """
        @brief 加载程序
        @param program_name: 程序名称
        @return 错误码 成功-0 失败-错误码
        """
        program_name = str(program_name)
        flag = True
        while flag:
            try:
                error = self.robot.ProgramLoad(program_name)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 其他 ==========

    @log_call
    def GetRobotMotionDone(self):
        """
        @brief 获取运动完成状态
        @return (错误码, 状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, self.robot_state_pkg.motion_done
        else:
            # 降级到 RPC 调用
            # FR5 vendor patch: 原实现引用未定义的 flag 变量 (UnboundLocalError);
            # 控制器 v3.9.4 的 XMLRPC GetRobotMotionDone() 不需要参数, 返回 [0, done]。
            retry_flag = True
            while retry_flag:
                try:
                    result = self.robot.GetRobotMotionDone()
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetRobotRealTimeState(self):
        """
        @brief 获取机器人实时状态
        @return (错误码, 状态)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetRobotRealTimeState()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetSafetyStopState(self):
        """
        @brief 获取安全停止状态
        @return (错误码, 安全停止状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, [self.robot_state_pkg.safety_stop0_state, self.robot_state_pkg.safety_stop1_state]
        else:
            raise RobotError("UDP状态获取未启用或缓冲区已过期")

    @log_call
    def GetRobotEmergencyStopState(self):
        """
        @brief 获取急停状态
        @return (错误码, 急停状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, self.robot_state_pkg.EmergencyStop
        else:
            raise RobotError("UDP状态获取未启用或缓冲区已过期")

    @log_call
    def GetRobotErrorCode(self):
        """
        @brief 获取机器人错误码
        @return (错误码, [主错误码, 子错误码])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, [self.robot_state_pkg.main_code, self.robot_state_pkg.sub_code]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetRobotErrorCode(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None
        
    @log_call
    def ResetAllError(self):
        """
        @brief 复位所有错误
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ResetAllError()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetSysVarValue(self, id):
        """
        @brief 获取系统变量值
        @param id: 变量ID
        @return (错误码, 值)
        """
        id = int(id)
        flag = True
        while flag:
            try:
                _error = self.robot.GetSysVarValue(id)
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, _error[1]
        else:
            return error, None

    @log_call
    def SetSysVarValue(self, id, value):
        """
        @brief 设置系统变量值
        @param id: 变量ID
        @param value: 值
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        value = float(value)
        flag = True
        while flag:
            try:
                error = self.robot.SetSysVarValue(id, value)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def RebootController(self):
        """
        @brief 重启控制器
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.RebootController()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ShutDownRobotOS(self):
        """
        @brief 关闭机器人系统
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ShutDownRobotOS()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetSDKComState(self):
        """
        @brief 获取SDK通信状态
        @return (错误码, 状态) 0-正常 1-异常
        """
        # 与 Robot.py 行为一致，直接读取实例变量 SDK_state
        if self.SDK_state is True:
            return 0, 0
        else:
            return 0, 1

    @log_call
    def GetSoftwareUpgradeState(self):
        """
        @brief 获取软件升级状态
        @return (错误码, 状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, self.robot_state_pkg.softwareUpgradeState
        else:
            raise RobotError("UDP状态获取未启用或缓冲区已过期")

    @log_call
    def SoftwareUpgrade(self, filePath, block):
        """
        @brief 软件升级
        @param filePath: 文件路径
        @param block: 0-非阻塞 1-阻塞
        @return 错误码 成功-0 失败-错误码
        """
        filePath = str(filePath)
        block = int(block)
        flag = True
        while flag:
            try:
                error = self.robot.SoftwareUpgrade(filePath, block)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def JointAllParamUpgrade(self, path):
        """
        @brief 关节全部参数升级
        @param path: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        path = str(path)
        flag = True
        while flag:
            try:
                error = self.robot.JointAllParamUpgrade(path)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetEncoderUpgrade(self, path):
        """
        @brief 设置编码器升级
        @param path: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        path = str(path)
        flag = True
        while flag:
            try:
                error = self.robot.SetEncoderUpgrade(path)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetJointFirmwareUpgrade(self, type, path):
        """
        @brief 设置关节固件升级
        @param type: 类型
        @param path: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        type = int(type)
        path = str(path)
        flag = True
        while flag:
            try:
                error = self.robot.SetJointFirmwareUpgrade(type, path)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetCtrlFirmwareUpgrade(self, type, path):
        """
        @brief 设置控制箱固件升级
        @param type: 类型
        @param path: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        type = int(type)
        path = str(path)
        flag = True
        while flag:
            try:
                error = self.robot.SetCtrlFirmwareUpgrade(type, path)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetEndFirmwareUpgrade(self, type, path):
        """
        @brief 设置末端固件升级
        @param type: 类型
        @param path: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        type = int(type)
        path = str(path)
        flag = True
        while flag:
            try:
                error = self.robot.SetEndFirmwareUpgrade(type, path)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def KernelUpgrade(self, filePath):
        """
        @brief 内核升级
        @param filePath: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        filePath = str(filePath)
        flag = True
        while flag:
            try:
                error = self.robot.KernelUpgrade(filePath)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetKernelUpgradeResult(self):
        """
        @brief 获取内核升级结果
        @return (错误码, 结果)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetKernelUpgradeResult()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetDHCompensation(self):
        """
        @brief 获取DH补偿
        @return (错误码, 补偿值)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetDHCompensation()
                flag = False
            except socket.error:
                flag = True
        return result[0], [result[1], result[2], result[3], result[4], result[5], result[6]] if result[0] == 0 else None
    
    @log_call
    def SetSysServoBootMode(self):
        """
        @brief 设置系统伺服启动模式
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.SetSysServoBootMode()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetRobotRealtimeStateSamplePeriod(self):
        """
        @brief 获取机器人实时状态采样周期
        @return (错误码, 周期值)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetRobotRealtimeStateSamplePeriod()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetRobotRealtimeStateSamplePeriod(self, period):
        """
        @brief 设置机器人实时状态采样周期
        @param period: 周期值
        @return 错误码 成功-0 失败-错误码
        """
        period = int(period)
        flag = True
        while flag:
            try:
                error = self.robot.SetRobotRealtimeStateSamplePeriod(period)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetCurrentLine(self):
        """
        @brief 获取当前行号
        @return (错误码, 行号)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetCurrentLine()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetRobotTeachingPoint(self, name):
        """
        @brief 获取示教点
        @param name: 点名称
        @return (错误码, 点位置)
        """
        name = str(name)
        flag = True
        while flag:
            try:
                result = self.robot.GetRobotTeachingPoint(name)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetSmarttoolBtnState(self):
        """
        @brief 获取SmartTool手柄按钮状态
        @return (错误码, 按钮状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, self.robot_state_pkg.smartToolState
        else:
            raise RobotError("UDP状态获取未启用或缓冲区已过期")
