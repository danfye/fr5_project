"""
传感器/轴相关 RPC 方法

包含:
- 轴传感器: AxleSensorActivate, AxleSensorConfig, AxleSensorConfigGet, AxleSensorRegWrite
"""
import socket

import time
from functools import wraps
from ..logging import log_call


def axle_method(func):
    """轴/传感器相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class AxleMethods:
    """轴/传感器相关方法 mixin"""

    # ========== 轴传感器 ==========

    @log_call
    def AxleSensorActivate(self, actFlag):
        """
        @brief 末端传感器激活
        @param actFlag: 激活标志 0-复位 1-激活
        @return 错误码 成功-0 失败-错误码
        """
        actFlag = int(actFlag)
        flag = True
        while flag:
            try:
                error = self.robot.AxleSensorActivate(actFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AxleSensorConfig(self, idCompany, idDevice, idSoftware, idBus):
        """
        @brief 末端传感器配置
        @param idCompany: 厂商
        @param idDevice: 设备型号
        @param idSoftware: 软件版本
        @param idBus: 总线类型
        @return 错误码 成功-0 失败-错误码
        """
        idCompany = int(idCompany)
        idDevice = int(idDevice)
        idSoftware = int(idSoftware)
        idBus = int(idBus)
        flag = True
        while flag:
            try:
                error = self.robot.AxleSensorConfig(idCompany, idDevice, idSoftware, idBus)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AxleSensorConfigGet(self):
        """
        @brief 获取末端传感器配置
        @return (错误码, idCompany, idDevice) idCompany: 厂商, idDevice: 类型
        """
        flag = True
        while flag:
            try:
                _error = self.robot.AxleSensorConfigGet()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, _error[1], _error[2]
        else:
            return error, None, None

    @log_call
    def AxleSensorRegWrite(self, devAddr, regHAddr, regLAddr, regNum, data1, data2, isNoBlock):
        """
        @brief 末端传感器寄存器写入
        @param devAddr: 设备地址 0-255
        @param regHAddr: 寄存器地址高8位
        @param regLAddr: 寄存器地址低8位
        @param regNum: 寄存器个数 0-255
        @param data1: 写入寄存器数值1
        @param data2: 写入寄存器数值2
        @param isNoBlock: 是否阻塞 0-阻塞 1-非阻塞
        @return 错误码 成功-0 失败-错误码
        """
        devAddr = int(devAddr)
        regHAddr = int(regHAddr)
        regLAddr = int(regLAddr)
        regNum = int(regNum)
        data1 = int(data1)
        data2 = int(data2)
        isNoBlock = int(isNoBlock)
        flag = True
        while flag:
            try:
                error = self.robot.AxleSensorRegWrite(devAddr, regHAddr, regLAddr, regNum, data1, data2, isNoBlock)
                flag = False
            except socket.error:
                flag = True
        return error
