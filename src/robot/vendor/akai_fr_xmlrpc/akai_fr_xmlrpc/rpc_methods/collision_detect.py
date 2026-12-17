"""
碰撞检测与奇异点保护 RPC 方法

包含:
- 碰撞检测: SetCollisionStrategy, CustomCollisionDetectionStart/End
- 防碰撞: SetAnticollision, SetStaticCollisionOnOff
- 奇异点保护: SingularAvoidStart/End
"""

import socket
import time
from functools import wraps
from ..logging import log_call


def collision_method(func):
    """碰撞检测相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class CollisionDetectMethods:
    """碰撞检测与奇异点保护方法 mixin"""

    # ========== 碰撞检测 ==========

    @log_call
    def SetCollisionStrategy(self, strategy, safeTime=1000, safeDistance=100, safeVel=250, safetyMargin=[10,10,10,10,10,10]):
        """
        @brief 设置碰撞策略
        @param strategy: 策略类型
        @param safeTime: 安全时间 ms
        @param safeDistance: 安全距离 mm
        @param safeVel: 安全速度 mm/s
        @param safetyMargin: 安全边界
        @return 错误码 成功-0 失败-错误码
        """
        strategy = int(strategy)
        safeTime = int(safeTime)
        safeDistance = int(safeDistance)
        safeVel = int(safeVel)
        safetyMargin = list(map(int, safetyMargin))
        retry = True
        while retry:
            try:
                error = self.robot.SetCollisionStrategy(strategy, safeTime, safeDistance, safeVel, safetyMargin)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def CustomCollisionDetectionStart(self, flag, jointDetectionThreshould, tcpDetectionThreshould, block):
        """
        @brief 自定义碰撞检测开始
        @param flag: 使能标志
        @param jointDetectionThreshould: 关节碰撞阈值
        @param tcpDetectionThreshould: TCP碰撞阈值
        @param block: 阻塞标志
        @return 错误码 成功-0 失败-错误码
        """
        flag = int(flag)
        jointDetectionThreshould = list(map(float, jointDetectionThreshould))
        tcpDetectionThreshould = list(map(float, tcpDetectionThreshould))
        block = int(block)
        retry = True
        while retry:
            try:
                error = self.robot.CustomCollisionDetectionStart(flag, jointDetectionThreshould, tcpDetectionThreshould, block)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def CustomCollisionDetectionEnd(self):
        """
        @brief 自定义碰撞检测结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.CustomCollisionDetectionEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetCollisionDetectionMethod(self, method, thresholdMode):
        """
        @brief 设置碰撞检测方法
        @param method: 方法
        @param thresholdMode: 阈值模式
        @return 错误码 成功-0 失败-错误码
        """
        method = int(method)
        thresholdMode = int(thresholdMode)
        retry = True
        while retry:
            try:
                error = self.robot.SetCollisionDetectionMethod(method, thresholdMode)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetAnticollision(self, mode, level, config):
        """
        @brief 设置防碰撞
        @param mode: 模式
        @param level: 等级
        @param config: 配置
        @return 错误码 成功-0 失败-错误码
        """
        mode = int(mode)
        level = list(map(float, level))
        config = int(config)
        retry = True
        while retry:
            try:
                error = self.robot.SetAnticollision(mode, level, config)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetStaticCollisionOnOff(self, status):
        """
        @brief 设置静态碰撞开关
        @param status: 状态 0-关 1-开
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        retry = True
        while retry:
            try:
                error = self.robot.SetStaticCollisionOnOff(status)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 奇异点 ==========

    @log_call
    def SingularAvoidStart(self, protectMode, minShoulderPos=100, minElbowPos=50, minWristPos=10):
        """
        @brief 奇异点保护开始
        @param protectMode: 保护模式 0-关节模式 1-笛卡尔模式
        @param minShoulderPos: 肩奇异调整范围 mm
        @param minElbowPos: 肘奇异调整范围 mm
        @param minWristPos: 腕奇异调整范围 °
        @return 错误码 成功-0 失败-错误码
        """
        protectMode = int(protectMode)
        minShoulderPos = float(minShoulderPos)
        minElbowPos = float(minElbowPos)
        minWristPos = float(minWristPos)
        retry = True
        while retry:
            try:
                error = self.robot.SingularAvoidStart(protectMode, minShoulderPos, minElbowPos, minWristPos)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SingularAvoidEnd(self):
        """
        @brief 奇异点保护结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.SingularAvoidEnd()
                retry = False
            except socket.error:
                retry = True
        return error
