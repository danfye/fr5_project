"""
运动学相关 RPC 方法

包含:
- 正逆运动学: GetForwardKin, GetInverseKin, GetInverseKinExaxis
- 运动学辅助: GetInverseKinHasSolution, GetInverseKinRef
import socket
"""

import time
from functools import wraps
from ..logging import log_call


def ik_method(func):
    """运动学相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class IKMethods:
    """运动学相关方法 mixin"""

    # ========== 正运动学 ==========

    @log_call
    def GetForwardKin(self, joint_pos):
        """
        @brief 正运动学求解
        @param joint_pos: 关节位置 [j1, j2, j3, j4, j5, j6]
        @return (错误码, x, y, z, rx, ry, rz)
        """
        joint_pos = list(map(float, joint_pos))
        flag = True
        while flag:
            try:
                result = self.robot.GetForwardKin(joint_pos)
                flag = False
            except socket.error:
                flag = True
        if result[0] == 0:
            return result[0], [result[1], result[2], result[3], result[4], result[5], result[6]]
        return result[0], None

    # ========== 逆运动学 ==========

    @log_call
    def GetInverseKin(self, type, desc_pos, config=-1):
        """
        @brief 逆运动学求解
        @param type: 类型
        @param desc_pos: 笛卡尔位姿 [x, y, z, rx, ry, rz]
        @param config: 关节空间配置 -1-参考当前关节位置解算 0~7-特定配置
        @return (错误码, [j1, j2, j3, j4, j5, j6])
        """
        type = int(type)
        desc_pos = list(map(float, desc_pos))
        config = int(config)
        flag = True
        while flag:
            try:
                result = self.robot.GetInverseKin(type, desc_pos, config)
                flag = False
            except socket.error:
                flag = True
        if result[0] == 0:
            return result[0], [result[1], result[2], result[3], result[4], result[5], result[6]]
        return result[0], None

    @log_call
    def GetInverseKinExaxis(self, type, desc_pos, exaxis, tool, workPiece):
        """
        @brief 扩展轴逆运动学求解
        @return (错误码, 关节位置列表)
        """
        type = int(type)
        desc_pos = list(map(float, desc_pos))
        exaxis = list(map(float, exaxis))
        tool = int(tool)
        workPiece = int(workPiece)
        flag = True
        while flag:
            try:
                result = self.robot.GetInverseKinExaxis(type, desc_pos, exaxis, tool, workPiece)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetInverseKinHasSolution(self, type, desc_pos, joint_pos_ref):
        """
        @brief 检查逆运动学是否有解
        @return (错误码, 是否有解)
        """
        type = int(type)
        desc_pos = list(map(float, desc_pos))
        joint_pos_ref = list(map(float, joint_pos_ref))
        flag = True
        while flag:
            try:
                result = self.robot.GetInverseKinHasSolution(type, desc_pos, joint_pos_ref)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetInverseKinRef(self, type, desc_pos, joint_pos_ref):
        """
        @brief 参考关节位置求解逆运动学
        @return (错误码, 关节位置)
        """
        type = int(type)
        desc_pos = list(map(float, desc_pos))
        joint_pos_ref = list(map(float, joint_pos_ref))
        flag = True
        while flag:
            try:
                result = self.robot.GetInverseKinRef(type, desc_pos, joint_pos_ref)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None
