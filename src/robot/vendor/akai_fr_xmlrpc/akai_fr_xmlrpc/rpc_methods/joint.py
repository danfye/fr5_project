"""
关节相关 RPC 方法

包含所有关节状态查询与设定接口:
- 关节位置: GetActualJointPosDegree, GetActualJointPosRadian
- 关节速度: GetActualJointSpeedsDegree, GetActualJointAccDegree
- 关节限制: GetJointSoftLimitDeg, SetLimitPositive, SetLimitNegative, GetJointMaxMinPos
- 关节扭矩温度: GetJointTorques, GetJointDriverTemperature, GetJointDriverTorque
- 关节配置: GetRobotCurJointsConfig
"""

import socket
import time
from functools import wraps
from ..errors import RobotError
from ..logging import log_call


def joint_method(func):
    """关节相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class JointMethods:
    """关节相关方法 mixin"""

    # ========== 关节位置 ==========

    @log_call
    def GetActualJointPosDegree(self, flag=1):
        """
        @brief 获取关节位置（角度）
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [j1, j2, j3, j4, j5, j6])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.jt_cur_pos[0], self.robot_state_pkg.jt_cur_pos[1],
                       self.robot_state_pkg.jt_cur_pos[2], self.robot_state_pkg.jt_cur_pos[3],
                       self.robot_state_pkg.jt_cur_pos[4], self.robot_state_pkg.jt_cur_pos[5]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualJointPosDegree(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetActualJointPosRadian(self, flag=1):
        """
        @brief 获取关节位置（弧度）
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [j1, j2, j3, j4, j5, j6])
        """
        flag = int(flag)
        retry = True
        while retry:
            try:
                result = self.robot.GetActualJointPosRadian(flag)
                retry = False
            except socket.error:
                retry = True
        return result[0], list(result[1:7]) if result[0] == 0 else None

    # ========== 关节速度加速度 ==========

    @log_call
    def GetActualJointSpeedsDegree(self, flag=1):
        """
        @brief 获取关节速度（角度）
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [v1, v2, v3, v4, v5, v6])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.actual_qd[0], self.robot_state_pkg.actual_qd[1],
                       self.robot_state_pkg.actual_qd[2], self.robot_state_pkg.actual_qd[3],
                       self.robot_state_pkg.actual_qd[4], self.robot_state_pkg.actual_qd[5]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualJointSpeedsDegree(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetActualJointAccDegree(self, flag=1):
        """
        @brief 获取关节加速度（角度）
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [a1, a2, a3, a4, a5, a6])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.actual_qdd[0], self.robot_state_pkg.actual_qdd[1],
                       self.robot_state_pkg.actual_qdd[2], self.robot_state_pkg.actual_qdd[3],
                       self.robot_state_pkg.actual_qdd[4], self.robot_state_pkg.actual_qdd[5]]
        else:
            raise RobotError(
                f"此函数 GetActualJointAccDegree 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    # ========== 关节限制 ==========

    @log_call
    def GetJointSoftLimitDeg(self, flag=1):
        """
        @brief 获取关节软限位（角度）
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [正限位, 负限位])
        """
        flag = int(flag)
        retry = True
        while retry:
            try:
                result = self.robot.GetJointSoftLimitDeg(flag)
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def SetLimitPositive(self, p_limit):
        """
        @brief 设置关节正限位
        @param p_limit: 正限位列表
        @return 错误码 成功-0 失败-错误码
        """
        p_limit = list(map(float, p_limit))
        retry = True
        while retry:
            try:
                error = self.robot.SetLimitPositive(p_limit)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetLimitNegative(self, n_limit):
        """
        @brief 设置关节负限位
        @param n_limit: 负限位列表
        @return 错误码 成功-0 失败-错误码
        """
        n_limit = list(map(float, n_limit))
        retry = True
        while retry:
            try:
                error = self.robot.SetLimitNegative(n_limit)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetJointMaxMinPos(self):
        """
        @brief 获取关节最大最小位置
        @return (错误码, [pos_max, pos_min])
        """
        retry = True
        while retry:
            try:
                result = self.robot.GetJointMaxMinPos()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    # ========== 关节扭矩温度 ==========

    @log_call
    def GetJointTorques(self, flag=1):
        """
        @brief 获取关节扭矩
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [t1, t2, t3, t4, t5, t6])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.jt_cur_tor[0], self.robot_state_pkg.jt_cur_tor[1],
                       self.robot_state_pkg.jt_cur_tor[2], self.robot_state_pkg.jt_cur_tor[3],
                       self.robot_state_pkg.jt_cur_tor[4], self.robot_state_pkg.jt_cur_tor[5]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetJointTorques(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetJointDriverTemperature(self):
        """
        @brief 获取关节驱动器温度
        @return (错误码, [t1, t2, t3, t4, t5, t6])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.jointDriverTemperature[0], self.robot_state_pkg.jointDriverTemperature[1],
                       self.robot_state_pkg.jointDriverTemperature[2], self.robot_state_pkg.jointDriverTemperature[3],
                       self.robot_state_pkg.jointDriverTemperature[4], self.robot_state_pkg.jointDriverTemperature[5]]
        else:
            raise RobotError(
                f"此函数 GetJointDriverTemperature 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def GetJointDriverTorque(self):
        """
        @brief 获取关节驱动器扭矩
        @return (错误码, [t1, t2, t3, t4, t5, t6])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.jointDriverTorque[0], self.robot_state_pkg.jointDriverTorque[1],
                       self.robot_state_pkg.jointDriverTorque[2], self.robot_state_pkg.jointDriverTorque[3],
                       self.robot_state_pkg.jointDriverTorque[4], self.robot_state_pkg.jointDriverTorque[5]]
        else:
            raise RobotError(
                f"此函数 GetJointDriverTorque 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    # ========== 关节配置 ==========

    @log_call
    def GetRobotCurJointsConfig(self):
        """
        @brief 获取当前关节配置
        @return (错误码, 配置)
        """
        retry = True
        while retry:
            try:
                result = self.robot.GetRobotCurJointsConfig()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None
