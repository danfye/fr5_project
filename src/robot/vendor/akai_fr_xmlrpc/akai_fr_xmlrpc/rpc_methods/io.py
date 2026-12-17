"""
IO 相关 RPC 方法

包含所有 IO 相关的 RPC 调用:
- 数字输入: GetDI, WaitDI, GetDIConfig
- 数字输出: GetDO, SetDO, WaitDO, GetDOConfig
- 模拟输入: GetAI, WaitAI
- 模拟输出: SetAO
- 工具 IO: GetToolDI, GetToolDO, SetToolDO
- 扩展 IO: GetExtDI, GetExtDO
- FieldBus: FieldBusSlaveReadDI, FieldBusSlaveWriteDO 等
"""

import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def io_method(func):
    """IO 相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class IoMethods:
    """IO 相关方法 mixin"""

    # ========== 数字输入 DI ==========

    @log_call
    def GetDI(self, id, block=0):
        """
        @brief 获取数字输入
        @param id: DI编号
        @param block: 0-非阻塞 1-阻塞
        @return (错误码, DI状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            id = int(id)
            block = int(block)
            if 0 <= id < 8:
                level = (self.robot_state_pkg.cl_dgt_input_l & (0x01 << id)) >> id
                return 0, level
            elif 8 <= id < 16:
                id -= 8
                level = (self.robot_state_pkg.cl_dgt_input_h & (0x01 << id)) >> id
                return 0, level
            else:
                return -1, None
        else:
            # 降级到 RPC 调用
            flag = True
            id = int(id)
            block = int(block)
            while flag:
                try:
                    result = self.robot.GetDI(id, block)
                    flag = False
                except socket.error:
                    flag = True
            return result[0], result[1] if result[0] == 0 else None

    @log_call
    def WaitDI(self, id, status, maxtime, opt):
        """
        @brief 等待数字输入满足条件
        @param id: DI编号
        @param status: 等待的状态 0或1
        @param maxtime: 最大等待时间 ms
        @param opt: 0-等于 1-大于 2-小于
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        status = int(status)
        maxtime = int(maxtime)
        opt = int(opt)
        flag = True
        while flag:
            try:
                error = self.robot.WaitDI(id, status, maxtime, opt)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetDIConfig(self):
        """
        @brief 获取DI配置
        @return (错误码, DI配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetDIConfig()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetDIConfig(self, config):
        """
        @brief 设置DI配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetDIConfig(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetDIConfigLevel(self):
        """
        @brief 获取DI电平配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetDIConfigLevel()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetDIConfigLevel(self, config):
        """
        @brief 设置DI电平配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetDIConfigLevel(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetStandardDILevel(self):
        """
        @brief 获取标准DI电平配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetStandardDILevel()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetStandardDILevel(self, config):
        """
        @brief 设置标准DI电平配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetStandardDILevel(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetToolDIConfig(self):
        """
        @brief 获取工具DI配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetToolDIConfig()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetToolDIConfig(self, config):
        """
        @brief 设置工具DI配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetToolDIConfig(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetToolDIConfigLevel(self):
        """
        @brief 获取工具DI电平配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetToolDIConfigLevel()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetToolDIConfigLevel(self, config):
        """
        @brief 设置工具DI电平配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetToolDIConfigLevel(config)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 数字输出 DO ==========

    @log_call
    def GetDO(self):
        """
        @brief 获取所有数字输出状态
        @return (错误码, DO状态列表)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.cl_dgt_output_h, self.robot_state_pkg.cl_dgt_output_l]
        else:
            raise RobotError(
                f"此函数 GetDO 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def SetDO(self, id, status, smooth=0, block=0):
        """
        @brief 设置数字输出
        @param id: DO编号
        @param status: 输出状态 0或1
        @param smooth: 平滑标志
        @param block: 0-非阻塞 1-阻塞
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        status = int(status)
        smooth = int(smooth)
        block = int(block)
        flag = True
        while flag:
            try:
                error = self.robot.SetDO(id, status, smooth, block)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetDOConfig(self):
        """
        @brief 获取DO配置
        @return (错误码, DO配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetDOConfig()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetDOConfig(self, config):
        """
        @brief 设置DO配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetDOConfig(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetDOConfigLevel(self):
        """
        @brief 获取DO电平配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetDOConfigLevel()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetDOConfigLevel(self, config):
        """
        @brief 设置DO电平配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetDOConfigLevel(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetStandardDOLevel(self):
        """
        @brief 获取标准DO电平配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetStandardDOLevel()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetStandardDOLevel(self, config):
        """
        @brief 设置标准DO电平配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetStandardDOLevel(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetToolDO(self):
        """
        @brief 获取工具数字输出
        @return (错误码, 工具DO状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.tl_dgt_output_l
        else:
            raise RobotError(
                f"此函数 GetToolDO 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def SetToolDO(self, id, status, smooth=0, block=0):
        """
        @brief 设置工具数字输出
        @param id: DO编号
        @param status: 输出状态
        @param smooth: 平滑标志
        @param block: 0-非阻塞 1-阻塞
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        status = int(status)
        smooth = int(smooth)
        block = int(block)
        flag = True
        while flag:
            try:
                error = self.robot.SetToolDO(id, status, smooth, block)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetToolDOConfig(self):
        """
        @brief 获取工具DO配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetToolDOConfig()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetToolDOConfig(self, config):
        """
        @brief 设置工具DO配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetToolDOConfig(config)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetToolDOConfigLevel(self):
        """
        @brief 获取工具DO电平配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetToolDOConfigLevel()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetToolDOConfigLevel(self, config):
        """
        @brief 设置工具DO电平配置
        @param config: 配置参数
        @return 错误码 成功-0 失败-错误码
        """
        config = list(map(int, config))
        flag = True
        while flag:
            try:
                error = self.robot.SetToolDOConfigLevel(config)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 模拟输入 AI ==========

    @log_call
    def GetAI(self, id, block=0):
        """
        @brief 获取模拟输入
        @param id: AI编号
        @param block: 0-非阻塞 1-阻塞
        @return (错误码, AI值)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            id = int(id)
            block = int(block)
            if 0 <= id < 2:
                return 0, self.robot_state_pkg.cl_analog_input[id] / 40.95
            else:
                return -1, None
        else:
            # 降级到 RPC 调用
            flag = True
            id = int(id)
            block = int(block)
            while flag:
                try:
                    result = self.robot.GetAI(id, block)
                    flag = False
                except socket.error:
                    flag = True

            return result[0], result[1] if result[0] == 0 else None
    @log_call
    def WaitAI(self, id, sign, value, maxtime, opt):
        """
        @brief 等待模拟输入满足条件
        @param id: AI编号
        @param sign: 比较符号 0-大于 1-小于 2-等于
        @param value: 目标值
        @param maxtime: 最大等待时间 ms
        @param opt: 选项
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        sign = int(sign)
        value = float(value)
        maxtime = int(maxtime)
        opt = int(opt)
        flag = True
        while flag:
            try:
                error = self.robot.WaitAI(id, sign, value, maxtime, opt)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 模拟输出 AO ==========

    @log_call
    def SetAO(self, id, value, block=0):
        """
        @brief 设置模拟输出
        @param id: AO编号
        @param value: 输出值
        @param block: 0-非阻塞 1-阻塞
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        value = float(value)
        block = int(block)
        flag = True
        while flag:
            try:
                error = self.robot.SetAO(id, value, block)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 工具模拟 IO ==========

    @log_call
    def GetToolAI(self, id, block=0):
        """
        @brief 获取工具模拟输入
        @param id: AI编号
        @param block: 0-非阻塞 1-阻塞
        @return (错误码, AI值)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            id = int(id)
            block = int(block)
            return 0, self.robot_state_pkg.tl_anglog_input / 40.95
        else:
            # 降级到 RPC 调用
            flag = True
            id = int(id)
            block = int(block)
            while flag:
                try:
                    result = self.robot.GetToolAI(id, block)
                    flag = False
                except socket.error:
                    flag = True

            return result[0], result[1] if result[0] == 0 else None
    @log_call
    def WaitToolAI(self, id, sign, value, maxtime, opt):
        """
        @brief 等待工具模拟输入满足条件
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        sign = int(sign)
        value = float(value)
        maxtime = int(maxtime)
        opt = int(opt)
        flag = True
        while flag:
            try:
                error = self.robot.WaitToolAI(id, sign, value, maxtime, opt)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetToolAO(self, id, value, block=0):
        """
        @brief 设置工具模拟输出
        @param id: AO编号
        @param value: 输出值
        @param block: 0-非阻塞 1-阻塞
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        value = float(value)
        block = int(block)
        flag = True
        while flag:
            try:
                error = self.robot.SetToolAO(id, value, block)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 扩展 IO ==========

    @log_call
    def GetAuxDI(self, DINum, isNoBlock):
        """
        @brief 获取扩展数字输入
        @param DINum: DI编号
        @param isNoBlock: 0-阻塞 1-非阻塞
        @return (错误码, DI状态)
        """
        DINum = int(DINum)
        isNoBlock = int(isNoBlock)
        flag = True
        while flag:
            try:
                result = self.robot.GetAuxDI(DINum, isNoBlock)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetAuxAI(self, AINum, isNoBlock):
        """
        @brief 获取扩展模拟输入
        @param AINum: AI编号
        @param isNoBlock: 0-阻塞 1-非阻塞
        @return (错误码, AI值)
        """
        AINum = int(AINum)
        isNoBlock = int(isNoBlock)
        flag = True
        while flag:
            try:
                result = self.robot.GetAuxAI(AINum, isNoBlock)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetAuxDO(self, DONum, bOpen, smooth, block):
        """
        @brief 设置扩展数字输出
        @param DONum: DO编号
        @param bOpen: 输出状态
        @param smooth: 平滑标志
        @param block: 0-非阻塞 1-阻塞
        @return 错误码 成功-0 失败-错误码
        """
        DONum = int(DONum)
        bOpen = int(bOpen)
        smooth = int(smooth)
        block = int(block)
        flag = True
        while flag:
            try:
                error = self.robot.SetAuxDO(DONum, bOpen, smooth, block)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetAuxAO(self, AONum, value, block):
        """
        @brief 设置扩展模拟输出
        @param AONum: AO编号
        @param value: 输出值
        @param block: 0-非阻塞 1-阻塞
        @return 错误码 成功-0 失败-错误码
        """
        AONum = int(AONum)
        value = float(value)
        block = int(block)
        flag = True
        while flag:
            try:
                error = self.robot.SetAuxAO(AONum, value, block)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def WaitAuxDI(self, DINum, bOpen, time, errorAlarm):
        """
        @brief 等待扩展数字输入
        @return 错误码 成功-0 失败-错误码
        """
        DINum = int(DINum)
        bOpen = int(bOpen)
        time = int(time)
        errorAlarm = int(errorAlarm)
        flag = True
        while flag:
            try:
                error = self.robot.WaitAuxDI(DINum, bOpen, time, errorAlarm)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def WaitAuxAI(self, AINum, sign, value, time, errorAlarm):
        """
        @brief 等待扩展模拟输入
        @return 错误码 成功-0 失败-错误码
        """
        AINum = int(AINum)
        sign = int(sign)
        value = float(value)
        time = int(time)
        errorAlarm = int(errorAlarm)
        flag = True
        while flag:
            try:
                error = self.robot.WaitAuxAI(AINum, sign, value, time, errorAlarm)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== FieldBus ==========

    @log_call
    def FieldBusSlaveReadDI(self, DOIndex, readeNum):
        """
        @brief FieldBus从站读DI
        @param DOIndex: 起始索引
        @param readeNum: 读取数量
        @return (错误码, 数据列表)
        """
        DOIndex = int(DOIndex)
        readeNum = int(readeNum)
        flag = True
        while flag:
            try:
                result = self.robot.FieldBusSlaveReadDI(DOIndex, readeNum)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def FieldBusSlaveWriteDO(self, DOIndex, wirteNum, status):
        """
        @brief FieldBus从站写DO
        @param DOIndex: 起始索引
        @param wirteNum: 写入数量
        @param status: 状态列表
        @return 错误码 成功-0 失败-错误码
        """
        DOIndex = int(DOIndex)
        wirteNum = int(wirteNum)
        status = list(map(int, status))
        flag = True
        while flag:
            try:
                error = self.robot.FieldBusSlaveWriteDO(DOIndex, wirteNum, status)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def FieldBusSlaveReadAI(self, AOIndex, readeNum):
        """
        @brief FieldBus从站读AI
        @param AOIndex: 起始索引
        @param readeNum: 读取数量
        @return (错误码, 数据列表)
        """
        AOIndex = int(AOIndex)
        readeNum = int(readeNum)
        flag = True
        while flag:
            try:
                result = self.robot.FieldBusSlaveReadAI(AOIndex, readeNum)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def FieldBusSlaveWriteAO(self, AOIndex, wirteNum, status):
        """
        @brief FieldBus从站写AO
        @param AOIndex: 起始索引
        @param wirteNum: 写入数量
        @param status: 状态列表
        @return 错误码 成功-0 失败-错误码
        """
        AOIndex = int(AOIndex)
        wirteNum = int(wirteNum)
        status = list(map(float, status))
        flag = True
        while flag:
            try:
                error = self.robot.FieldBusSlaveWriteAO(AOIndex, wirteNum, status)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def FieldBusSlaveWaitDI(self, DIIndex, status, waitMs):
        """
        @brief FieldBus等待DI
        @param DIIndex: DI索引
        @param status: 等待状态
        @param waitMs: 等待时间 ms
        @return 错误码 成功-0 失败-错误码
        """
        DIIndex = int(DIIndex)
        status = int(status)
        waitMs = int(waitMs)
        flag = True
        while flag:
            try:
                error = self.robot.FieldBusSlaveWaitDI(DIIndex, status, waitMs)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def FieldBusSlaveWaitAI(self, AIIndex, waitType, value, waitMs):
        """
        @brief FieldBus等待AI
        @param AIIndex: AI索引
        @param waitType: 等待类型
        @param value: 目标值
        @param waitMs: 等待时间 ms
        @return 错误码 成功-0 失败-错误码
        """
        AIIndex = int(AIIndex)
        waitType = int(waitType)
        value = float(value)
        waitMs = int(waitMs)
        flag = True
        while flag:
            try:
                error = self.robot.FieldBusSlaveWaitAI(AIIndex, waitType, value, waitMs)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetFieldBusConfig(self):
        """
        @brief 获取FieldBus配置
        @return (错误码, 配置)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetFieldBusConfig()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    # ========== 用户LED ==========

    @log_call
    def SetUserLEDColor(self, r, g, b):
        """
        @brief 设置用户LED颜色
        @param r: 红色 0-255
        @param g: 绿色 0-255
        @param b: 蓝色 0-255
        @return 错误码 成功-0 失败-错误码
        """
        r = int(r)
        g = int(g)
        b = int(b)
        flag = True
        while flag:
            try:
                error = self.robot.SetUserLEDColor(r, g, b)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 控制箱监控 ==========

    @log_call
    def GetWideBoxTempFanMonitorParam(self):
        """
        @brief 获取宽电压控制箱温度风扇监控参数
        @return (错误码, 参数)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetWideBoxTempFanMonitorParam()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def SetWideBoxTempFanMonitorParam(self, enable, period):
        """
        @brief 设置宽电压控制箱温度风扇监控参数
        @param enable: 使能
        @param period: 周期
        @return 错误码 成功-0 失败-错误码
        """
        enable = int(enable)
        period = int(period)
        flag = True
        while flag:
            try:
                error = self.robot.SetWideBoxTempFanMonitorParam(enable, period)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 输出复位 ==========

    @log_call
    def SetOutputResetCtlBoxDO(self, resetFlag, reloadFlag):
        """
        @brief 设置控制箱DO输出复位
        @param resetFlag: 复位标志
        @param reloadFlag: 重载标志
        @return 错误码 成功-0 失败-错误码
        """
        resetFlag = int(resetFlag)
        reloadFlag = int(reloadFlag)
        flag = True
        while flag:
            try:
                error = self.robot.SetOutputResetCtlBoxDO(resetFlag, reloadFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetOutputResetCtlBoxAO(self, resetFlag, reloadFlag):
        """
        @brief 设置控制箱AO输出复位
        @param resetFlag: 复位标志
        @param reloadFlag: 重载标志
        @return 错误码 成功-0 失败-错误码
        """
        resetFlag = int(resetFlag)
        reloadFlag = int(reloadFlag)
        flag = True
        while flag:
            try:
                error = self.robot.SetOutputResetCtlBoxAO(resetFlag, reloadFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetOutputResetAxleDO(self, resetFlag, reloadFlag):
        """
        @brief 设置扩展轴DO输出复位
        @param resetFlag: 复位标志
        @param reloadFlag: 重载标志
        @return 错误码 成功-0 失败-错误码
        """
        resetFlag = int(resetFlag)
        reloadFlag = int(reloadFlag)
        flag = True
        while flag:
            try:
                error = self.robot.SetOutputResetAxleDO(resetFlag, reloadFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetOutputResetAxleAO(self, resetFlag, reloadFlag):
        """
        @brief 设置扩展轴AO输出复位
        @param resetFlag: 复位标志
        @param reloadFlag: 重载标志
        @return 错误码 成功-0 失败-错误码
        """
        resetFlag = int(resetFlag)
        reloadFlag = int(reloadFlag)
        flag = True
        while flag:
            try:
                error = self.robot.SetOutputResetAxleAO(resetFlag, reloadFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetOutputResetExtDO(self, resetFlag, reloadFlag):
        """
        @brief 设置扩展DO输出复位
        @param resetFlag: 复位标志
        @param reloadFlag: 重载标志
        @return 错误码 成功-0 失败-错误码
        """
        resetFlag = int(resetFlag)
        reloadFlag = int(reloadFlag)
        flag = True
        while flag:
            try:
                error = self.robot.SetOutputResetExtDO(resetFlag, reloadFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetOutputResetExtAO(self, resetFlag, reloadFlag):
        """
        @brief 设置扩展AO输出复位
        @param resetFlag: 复位标志
        @param reloadFlag: 重载标志
        @return 错误码 成功-0 失败-错误码
        """
        resetFlag = int(resetFlag)
        reloadFlag = int(reloadFlag)
        flag = True
        while flag:
            try:
                error = self.robot.SetOutputResetExtAO(resetFlag, reloadFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetOutputResetSmartToolDO(self, resetFlag, reloadFlag):
        """
        @brief 设置SmartTool DO输出复位
        @param resetFlag: 复位标志
        @param reloadFlag: 重载标志
        @return 错误码 成功-0 失败-错误码
        """
        resetFlag = int(resetFlag)
        reloadFlag = int(reloadFlag)
        flag = True
        while flag:
            try:
                error = self.robot.SetOutputResetSmartToolDO(resetFlag, reloadFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 辅助IO滤波 ==========

    @log_call
    def SetAuxDIFilterTime(self, filterTime):
        """
        @brief 设置扩展DI滤波时间
        @param filterTime: 滤波时间
        @return 错误码 成功-0 失败-错误码
        """
        filterTime = float(filterTime)
        flag = True
        while flag:
            try:
                error = self.robot.SetAuxDIFilterTime(filterTime)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetAuxAIFilterTime(self, AINum, filterTime):
        """
        @brief 设置扩展AI滤波时间
        @param AINum: AI编号
        @param filterTime: 滤波时间
        @return 错误码 成功-0 失败-错误码
        """
        AINum = int(AINum)
        filterTime = float(filterTime)
        flag = True
        while flag:
            try:
                error = self.robot.SetAuxAIFilterTime(AINum, filterTime)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetAirControlExtDoNum(self, DONum):
        """
        @brief 设置气控扩展DO编号
        @param DONum: DO编号
        @return 错误码 成功-0 失败-错误码
        """
        DONum = int(DONum)
        flag = True
        while flag:
            try:
                error = self.robot.SetAirControlExtDoNum(DONum)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 辅助方法 ==========

    @log_call
    def WaitMs(self, t_ms):
        """
        @brief 等待指定毫秒
        @param t_ms: 等待时间 ms
        @return 0
        """
        t_ms = int(t_ms)
        time.sleep(t_ms / 1000.0)
        return 0

    @log_call
    def WaitMultiDI(self, mode, id, status, maxtime, opt):
        """
        @brief 等待多个数字输入
        @param mode: 模式 0-与 1-或
        @param id: DI编号列表
        @param status: 状态列表
        @param maxtime: 最大等待时间 ms
        @param opt: 选项
        @return 错误码 成功-0 失败-错误码
        """
        mode = int(mode)
        id = list(map(int, id))
        status = list(map(int, status))
        maxtime = int(maxtime)
        opt = int(opt)
        flag = True
        while flag:
            try:
                error = self.robot.WaitMultiDI(mode, id, status, maxtime, opt)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetToolDI(self, id, block=0):
        """
        @brief 获取工具数字输入
        @param id: DI编号 [0-1]
        @param block: 0-阻塞 1-非阻塞
        @return (错误码, 状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            id = int(id)
            block = int(block)
            if 0 <= id < 2:
                id += 1
                level = (self.robot_state_pkg.tl_dgt_input_l & (0x01 << id)) >> id
                return 0, level
            else:
                return -1, None
        else:
            # 降级到 RPC 调用
            flag = True
            id = int(id)
            block = int(block)
            while flag:
                try:
                    result = self.robot.GetToolAI(id, block)
                    flag = False
                except socket.error:
                    flag = True

            return result[0], result[1] if result[0] == 0 else None
    
    @log_call
    def WaitToolDI(self, id, status, maxtime, opt):
        """
        @brief 等待工具数字输入
        @param id: DI编号 [0-1]
        @param status: 0-关 1-开
        @param maxtime: 最大等待时间 ms
        @param opt: 0-停止并提示 1-忽略继续 2-一直等待
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        id = id + 1
        status = int(status)
        maxtime = int(maxtime)
        opt = int(opt)
        flag = True
        while flag:
            try:
                error = self.robot.WaitToolDI(id, status, maxtime, opt)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetAxlePointRecordBtnState(self):
        """
        @brief 获取机器人末端点记录按钮状态
        @return (错误码, 按钮状态)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, (self.robot_state_pkg.tl_dgt_input_l & 0x10) >> 4
        else:
            raise RobotError(
                f"此函数 GetAxlePointRecordBtnState 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )
