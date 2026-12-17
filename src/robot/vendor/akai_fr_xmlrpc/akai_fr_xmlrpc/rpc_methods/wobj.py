"""
工件/用户坐标系相关 RPC 方法

包含:
- 工件坐标系: SetUserCoord, GetWObjCoordWithID, GetCurWObjCoord
- 工件标定: ComputeWObjCoord, ComputeWObjCoordWithPoints
- 工件偏移: GetWObjOffset, SetWObjCoord, SetWObjCoordPoint, SetWObjList
"""

import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def wobj_method(func):
    """工件坐标系相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class WObjMethods:
    """工件坐标系相关方法 mixin"""

    # ========== 工件坐标系 ==========

    @log_call
    def SetUserCoord(self, id, u_coord, type):
        """
        @brief 设置工件坐标系
        @param id: 坐标系编号，范围 [1~15]
        @param u_coord: [x,y,z,rx,ry,rz] 工件原点相对基坐标系位姿，单位 [mm][°]
        @param type: 坐标系类型
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        u_coord = list(map(float, u_coord))
        type = int(type)

        flag = True
        while flag:
            try:
                error = self.robot.SetUserCoord(id, u_coord, type)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetWObjCoordWithID(self, id):
        """
        @brief 获取指定工件坐标系
        @param id: 坐标系编号
        @return (错误码, 工件坐标系数据)
        """
        id = int(id)
        flag = True
        while flag:
            try:
                result = self.robot.GetWObjCoordWithID(id)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetCurWObjCoord(self):
        """
        @brief 获取当前工件坐标系
        @return (错误码, [x, y, z, rx, ry, rz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            return 0, [self.robot_state_pkg.wobjCoord[0], self.robot_state_pkg.wobjCoord[1],
                       self.robot_state_pkg.wobjCoord[2], self.robot_state_pkg.wobjCoord[3],
                       self.robot_state_pkg.wobjCoord[4], self.robot_state_pkg.wobjCoord[5]]
        else:
            raise RobotError("UDP状态获取未启用或缓冲区已过期")

    # ========== 工件标定 ==========

    @log_call
    def ComputeWObjCoord(self, method, refFrame):
        """
        @brief 计算工件坐标系
        @param method: 计算方法 0-原点-x轴-z轴 1-原点-x轴-xy平面
        @param refFrame: 参考坐标系
        @return (错误码, 工件坐标系)
        """
        method = int(method)
        refFrame = int(refFrame)
        flag = True
        while flag:
            try:
                _error = self.robot.ComputeWObjCoord(method, refFrame)
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        else:
            return error, None

    @log_call
    def ComputeWObjCoordWithPoints(self, method, pos, refFrame):
        """
        @brief 根据点位信息计算工件坐标系
        @param method: 计算方法 0-原点-x轴-z轴 1-原点-x轴-xy平面
        @param pos: 三个TCP位置组
        @param refFrame: 参考坐标系
        @return (错误码, 工件坐标系)
        """
        method = int(method)
        pos = list(map(float, pos))
        refFrame = int(refFrame)
        flag = True
        while flag:
            try:
                _error = self.robot.ComputeWObjCoordWithPoints(method, pos[0], pos[1], pos[2], refFrame)
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        else:
            return error, None

    # ========== 工件偏移 ==========

    @log_call
    def GetWObjOffset(self):
        """
        @brief 获取工件坐标系偏移
        @return (错误码, 偏移量)
        """
        flag = True
        while flag:
            try:
                _error = self.robot.GetWObjOffset()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        else:
            return error, None

    @log_call
    def SetWObjCoord(self, id, offset):
        """
        @brief 设置工件坐标系偏移
        @param id: 工件坐标系ID
        @param offset: 偏移量
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        offset = list(map(float, offset))
        flag = True
        while flag:
            try:
                error = self.robot.SetWObjCoord(id, offset)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetWObjCoordPoint(self, id, point):
        """
        @brief 设置工件坐标系点
        @param id: 工件坐标系ID
        @param point: 点
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        point = list(map(float, point))
        flag = True
        while flag:
            try:
                error = self.robot.SetWObjCoordPoint(id, point)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetWObjList(self, id, u_coord, type):
        """
        @brief 设置工件坐标系列表
        @param id: 坐标系编号
        @param u_coord: 工件坐标
        @param type: 类型
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        u_coord = list(map(float, u_coord))
        type = int(type)
        flag = True
        while flag:
            try:
                error = self.robot.SetWObjList(id, u_coord, type)
                flag = False
            except socket.error:
                flag = True
        return error
