"""
对焦/激光相关 RPC 方法

包含:
- 对焦控制: FocusStart, FocusEnd, SetFocusCalibPoint, SetFocusPosition, ComputeFocusCalib
"""
import socket

import time
from functools import wraps
from ..logging import log_call


def focus_method(func):
    """对焦相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class FocusMethods:
    """对焦相关方法 mixin"""

    # ========== 对焦控制 ==========

    @log_call
    def FocusStart(self, kp=50.0, kpredic=19.0, aMax=1440, vMax=180, type=0):
        """
        @brief 对焦开始
        @param kp: 比例参数
        @param kpredic: 前馈参数
        @param aMax: 最大角加速度
        @param vMax: 最大角速度
        @param type: 类型
        @return 错误码 成功-0 失败-错误码
        """
        kp = float(kp)
        kpredic = float(kpredic)
        aMax = float(aMax)
        vMax = float(vMax)
        type = int(type)
        flag = True
        while flag:
            try:
                error = self.robot.FocusStart(kp, kpredic, aMax, vMax, type)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def FocusEnd(self):
        """
        @brief 对焦结束
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.FocusEnd()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetFocusCalibPoint(self, pointNum, point):
        """
        @brief 设置对焦标定点
        @param pointNum: 点编号
        @param point: 位姿 [x,y,z,rx,ry,rz]
        @return 错误码 成功-0 失败-错误码
        """
        pointNum = int(pointNum)
        point = list(map(float, point))
        flag = True
        while flag:
            try:
                error = self.robot.SetFocusCalibPoint(pointNum, point[0], point[1], point[2], point[3], point[4], point[5])
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetFocusPosition(self, pos):
        """
        @brief 设置对焦位置
        @param pos: 位置 [x, y, z]
        @return 错误码 成功-0 失败-错误码
        """
        pos = list(map(float, pos))
        flag = True
        while flag:
            try:
                error = self.robot.SetFocusPosition(pos[0], pos[1], pos[2])
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ComputeFocusCalib(self, pointNum):
        """
        @brief 计算对焦标定
        @param pointNum: 标定点个数
        @return (错误码, [x, y, z], accuracy) 成功返回标定结果和精度
        """
        pointNum = int(pointNum)
        flag = True
        while flag:
            try:
                _error = self.robot.ComputeFocusCalib(pointNum)
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, [_error[1], _error[2], _error[3]], _error[4]
        return error, None, None
