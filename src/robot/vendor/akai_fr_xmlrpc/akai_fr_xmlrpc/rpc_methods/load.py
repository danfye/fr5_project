"""
负载相关 RPC 方法

包含:
- 负载: SetToolPayload, GetTargetPayloadWithID, GetTargetPayload, GetTargetPayloadCog
- 负载设置: SetLoadWeight, SetLoadCoord
import socket
"""

import time
from functools import wraps
from ..logging import log_call


def load_method(func):
    """负载相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class LoadMethods:
    """负载相关方法 mixin"""

    # ========== 负载 ==========

    @log_call
    def SetToolPayload(self, id, load):
        """
        @brief 设置工具负载
        @param id: 负载编号
        @param load: [质量, 质心x, 质心y, 质心z]
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        load = list(map(float, load))

        retry = True
        while retry:
            try:
                error = self.robot.SetToolPayload(id, load)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetTargetPayloadWithID(self, id):
        """
        @brief 获取指定负载数据
        @param id: 负载编号
        @return (错误码, weight, [x, y, z]) 成功返回重量和质心
        """
        id = int(id)
        retry = True
        while retry:
            try:
                result = self.robot.GetTargetPayloadWithID(id)
                retry = False
            except socket.error:
                retry = True
        error = result[0]
        if error == 0:
            return error, result[1], [result[2], result[3], result[4]]
        return error, None, None

    @log_call
    def GetTargetPayload(self, flag=1):
        """
        @brief 获取当前负载质量
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, 质量)
        """
        flag = int(flag)
        flag_tmp = True
        while flag_tmp:
            try:
                _error = self.robot.GetTargetPayload(flag)
                flag_tmp = False
            except socket.error:
                flag_tmp = True
        error = _error[0]
        if error == 0:
            return error, _error[1]
        else:
            return error, None

    @log_call
    def GetTargetPayloadCog(self, flag=1):
        """
        @brief 获取当前负载的质心
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [x, y, z]) 质心坐标，单位 mm
        """
        flag = int(flag)
        flag_tmp = True
        while flag_tmp:
            try:
                _error = self.robot.GetTargetPayloadCog(flag)
                flag_tmp = False
            except socket.error:
                flag_tmp = True
        error = _error[0]
        if error == 0:
            return error, [_error[1], _error[2], _error[3]]
        else:
            return error, None

    @log_call
    def SetLoadWeight(self, loadNum, weight):
        """
        @brief 设置负载重量
        @param loadNum: 负载编号
        @param weight: 重量
        @return 错误码 成功-0 失败-错误码
        """
        loadNum = int(loadNum)
        weight = float(weight)
        retry = True
        while retry:
            try:
                error = self.robot.SetLoadWeight(loadNum, weight)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetLoadCoord(self, x, y, z, loadNum=0):
        """
        @brief 设置负载质心坐标
        @param x: X坐标
        @param y: Y坐标
        @param z: Z坐标
        @param loadNum: 负载编号
        @return 错误码 成功-0 失败-错误码
        """
        x = float(x)
        y = float(y)
        z = float(z)
        loadNum = int(loadNum)
        retry = True
        while retry:
            try:
                error = self.robot.SetLoadCoord(x, y, z, loadNum)
                retry = False
            except socket.error:
                retry = True
        return error
