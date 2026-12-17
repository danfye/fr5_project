"""
运动控制 RPC 方法

包含所有运动相关的 RPC 调用:
- 关节空间运动: MoveJ, ServoJ
- 笛卡尔空间运动: MoveL, MoveC, Circle
- 点动控制: StartJOG, StopJOG, ImmStopJOG
- 轨迹控制: Spline, Spiral
- 运动停止: StopMotion, PauseMotion, ResumeMotion
"""

import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def motion_method(func):
    """运动控制方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        # 检查重连标志
        while self.reconnect_flag:
            time.sleep(0.1)
        # 检查安全代码
        if hasattr(self, 'GetSafetyCode') and 'safety_check' not in kwargs:
            if kwargs.pop('safety_check', True) and self.GetSafetyCode() != 0:
                return self.GetSafetyCode()
        return func(self, *args, **kwargs)
    return wrapper


class MotionMethods:
    """运动控制方法 mixin"""

    @log_call
    def StartJOG(self, ref, nb, dir, max_dis, vel=20.0, acc=100.0):
        """
        @brief jog点动
        @param ref: 0-关节点动, 2-基坐标系点动, 4-工具坐标系点动, 8-工件坐标系点动
        @param nb: 1-关节1(x轴), 2-关节2(y轴), 3-关节3(z轴), 4-关节4(rx), 5-关节5(ry), 6-关节6(rz)
        @param dir: 0-负方向, 1-正方向
        @param max_dis: 单次点动最大角度/距离，单位 ° 或 mm
        @param vel: 速度百分比，[0~100] 默认20
        @param acc: 加速度百分比，[0~100] 默认100
        @return 错误码 成功-0 失败-错误码
        """
        ref = int(ref)
        nb = int(nb)
        dir = int(dir)
        max_dis = float(max_dis)
        vel = float(vel)
        acc = float(acc)
        flag = True
        while flag:
            try:
                error = self.robot.StartJOG(ref, nb, dir, vel, acc, max_dis)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def StopJOG(self, ref):
        """
        @brief jog点动减速停止
        @param ref: 1-关节点动停止, 3-基坐标系点动停止, 5-工具坐标系点动停止, 9-工件坐标系点动停止
        @return 错误码 成功-0 失败-错误码
        """
        ref = int(ref)
        flag = True
        while flag:
            try:
                error = self.robot.StopJOG(ref)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ImmStopJOG(self):
        """
        @brief jog点动立即停止
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ImmStopJOG()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def MoveJ(self, joint_pos, tool, user, desc_pos=[0.0]*6, vel=20.0, acc=0.0, ovl=100.0,
              exaxis_pos=[0.0]*4, blendT=-1.0, offset_flag=0, offset_pos=[0.0]*6):
        """
        @brief 关节空间运动(自动正/逆运动学计算)
        @param joint_pos: 目标关节位置，单位 [°]
        @param tool: 工具号，[0~14]
        @param user: 工件号，[0~14]
        @param desc_pos: 目标笛卡尔位姿，单位 [mm][°] 默认调用正运动学求解
        @param vel: 速度百分比，[0~100] 默认20.0
        @param acc: 加速度百分比，[0~100] 默认0.0
        @param ovl: 速度缩放因子，[0~100] 默认100.0
        @param exaxis_pos: 外部轴位置 默认[0,0,0,0]
        @param blendT: [-1.0]运动到位(阻塞)，[0~500.0]平滑时间(非阻塞) 默认-1.0
        @param offset_flag: [0]不偏移，[1]工件/基坐标系下偏移，[2]工具坐标系下偏移 默认0
        @param offset_pos: 位姿偏移量，单位 [mm][°] 默认[0,0,0,0,0,0]
        @return 错误码 成功-0 失败-错误码
        """
        joint_pos = list(map(float, joint_pos))
        tool = int(tool)
        user = int(user)
        desc_pos = list(map(float, desc_pos))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        exaxis_pos = list(map(float, exaxis_pos))
        blendT = float(blendT)
        offset_flag = int(offset_flag)
        offset_pos = list(map(float, offset_pos))

        if all(v == 0.0 for v in desc_pos):
            ret = self.robot.GetForwardKin(joint_pos)
            if ret[0] == 0:
                desc_pos = [ret[1], ret[2], ret[3], ret[4], ret[5], ret[6]]
            else:
                return ret[0]

        flag = True
        while flag:
            try:
                error = self.robot.MoveJ(joint_pos, desc_pos, tool, user, vel, acc, ovl,
                                        exaxis_pos, blendT, offset_flag, offset_pos)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def MoveL(self, desc_pos, tool, user, joint_pos=[0.0]*6, vel=20.0, acc=0.0, ovl=100.0,
              blendR=-1.0, blendMode=0, exaxis_pos=[0.0]*4, search=0, offset_flag=0,
              offset_pos=[0.0]*6, oacc=100.0, config=-1, velAccParamMode=0,
              overSpeedStrategy=0, speedPercent=10):
        """
        @brief 笛卡尔空间直线运动(自动正/逆运动学计算)
        @param desc_pos: 目标笛卡尔位姿，单位 [mm][°]
        @param tool: 工具号，[0~14]
        @param user: 工件号，[0~14]
        @param joint_pos: 目标关节位置，默认调用逆运动学求解
        @param vel: 速度百分比，[0~100] 默认20.0
        @param acc: 加速度百分比，[0~100] 默认0.0
        @param ovl: 速度缩放因子，[0~100] 默认100.0
        @param blendR: [-1.0]运动到位(阻塞)，[0~1000]平滑半径(非阻塞) 默认-1.0
        @param blendMode: 过渡方式 0-内切过渡 1-角点过渡
        @param exaxis_pos: 外部轴位置
        @param search: [0]不焊丝寻位，[1]焊丝寻位
        @param offset_flag: [0]不偏移，[1]工件/基坐标系下偏移，[2]工具坐标系下偏移
        @param offset_pos: 位姿偏移量
        @param oacc: 加速度缩放因子，[0~100] 默认100
        @param config: 逆解关节空间配置，[-1]参考当前关节位置解算，[0~7]依据特定关节空间配置求解
        @param velAccParamMode: 速度加速度参数模式 0-百分比 1-物理速度
        @param overSpeedStrategy: 超速处理策略 0-关闭 1-标准 2-超速时报错停止 3-自适应降速
        @param speedPercent: 允许降速阈值百分比，[0-100] 默认10%
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos = list(map(float, desc_pos))
        tool = int(tool)
        user = int(user)
        joint_pos = list(map(float, joint_pos))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        blendR = float(blendR)
        blendMode = int(blendMode)
        exaxis_pos = list(map(float, exaxis_pos))
        search = int(search)
        offset_flag = int(offset_flag)
        offset_pos = list(map(float, offset_pos))
        oacc = float(oacc)
        config = int(config)
        velAccParamMode = int(velAccParamMode)
        overSpeedStrategy = int(overSpeedStrategy)
        speedPercent = int(speedPercent)

        if overSpeedStrategy > 0:
            error = self.robot.JointOverSpeedProtectStart(overSpeedStrategy, speedPercent)
            if error != 0:
                return error

        if all(v == 0.0 for v in joint_pos):
            ret = self.robot.GetInverseKin(0, desc_pos, config)
            if ret[0] == 0:
                joint_pos = [ret[1], ret[2], ret[3], ret[4], ret[5], ret[6]]
            else:
                return ret[0]

        flag = True
        while flag:
            try:
                error = self.robot.MoveL([
                    joint_pos[0], joint_pos[1], joint_pos[2], joint_pos[3], joint_pos[4], joint_pos[5],
                    desc_pos[0], desc_pos[1], desc_pos[2], desc_pos[3], desc_pos[4], desc_pos[5],
                    tool, user, vel, acc, ovl, blendR, blendMode,
                    exaxis_pos[0], exaxis_pos[1], exaxis_pos[2], exaxis_pos[3],
                    search, offset_flag,
                    offset_pos[0], offset_pos[1], offset_pos[2], offset_pos[3], offset_pos[4], offset_pos[5],
                    oacc, velAccParamMode
                ])
                flag = False
            except socket.error:
                flag = True

        if overSpeedStrategy > 0:
            self.robot.JointOverSpeedProtectEnd()

        return error

    @log_call
    def MoveC(self, desc_pos_p, tool_p, user_p, desc_pos_t, tool_t, user_t,
              joint_pos_p=[0.0]*6, joint_pos_t=[0.0]*6,
              vel_p=20.0, acc_p=100.0, exaxis_pos_p=[0.0]*4, offset_flag_p=0,
              offset_pos_p=[0.0]*6, vel_t=20.0, acc_t=100.0, exaxis_pos_t=[0.0]*4,
              offset_flag_t=0, offset_pos_t=[0.0]*6, ovl=100.0, blendR=-1.0,
              oacc=100.0, config=-1, velAccParamMode=0):
        """
        @brief 笛卡尔空间圆弧运动(自动正/逆运动学计算)
        @param desc_pos_p: 路径点笛卡尔位姿，单位 [mm][°]
        @param tool_p: 路径点工具号
        @param user_p: 路径点工件号
        @param desc_pos_t: 目标点笛卡尔位姿
        @param tool_t: 目标点工具号
        @param user_t: 目标点工件号
        @param joint_pos_p: 路径点关节位置，默认调用逆运动学求解
        @param joint_pos_t: 目标点关节位置，默认调用逆运动学求解
        @param vel_p: 路径点速度百分比
        @param acc_p: 路径点加速度百分比
        @param exaxis_pos_p: 路径点外部轴位置
        @param offset_flag_p: 路径点是否偏移
        @param offset_pos_p: 路径点位姿偏移量
        @param vel_t: 目标点速度百分比
        @param acc_t: 目标点加速度百分比
        @param exaxis_pos_t: 目标点外部轴位置
        @param offset_flag_t: 目标点是否偏移
        @param offset_pos_t: 目标点位姿偏移量
        @param ovl: 速度缩放因子
        @param blendR: 平滑半径 -1阻塞 0~1000非阻塞
        @param oacc: 加速度缩放因子
        @param config: 逆解关节空间配置
        @param velAccParamMode: 速度加速度参数模式
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos_p = list(map(float, desc_pos_p))
        tool_p = int(tool_p)
        user_p = int(user_p)
        joint_pos_p = list(map(float, joint_pos_p))
        vel_p = float(vel_p)
        acc_p = float(acc_p)
        exaxis_pos_p = list(map(float, exaxis_pos_p))
        offset_flag_p = int(offset_flag_p)
        offset_pos_p = list(map(float, offset_pos_p))

        desc_pos_t = list(map(float, desc_pos_t))
        tool_t = int(tool_t)
        user_t = int(user_t)
        joint_pos_t = list(map(float, joint_pos_t))
        vel_t = float(vel_t)
        acc_t = float(acc_t)
        exaxis_pos_t = list(map(float, exaxis_pos_t))
        offset_flag_t = int(offset_flag_t)
        offset_pos_t = list(map(float, offset_pos_t))

        ovl = float(ovl)
        blendR = float(blendR)
        oacc = float(oacc)
        config = int(config)
        velAccParamMode = int(velAccParamMode)

        if all(v == 0.0 for v in joint_pos_p):
            retp = self.robot.GetInverseKin(0, desc_pos_p, config)
            if retp[0] == 0:
                joint_pos_p = [retp[1], retp[2], retp[3], retp[4], retp[5], retp[6]]
            else:
                return retp[0]

        if all(v == 0.0 for v in joint_pos_t):
            rett = self.robot.GetInverseKin(0, desc_pos_t, config)
            if rett[0] == 0:
                joint_pos_t = [rett[1], rett[2], rett[3], rett[4], rett[5], rett[6]]
            else:
                return rett[0]

        flag = True
        while flag:
            try:
                error = self.robot.MoveC([
                    joint_pos_p[0], joint_pos_p[1], joint_pos_p[2], joint_pos_p[3], joint_pos_p[4], joint_pos_p[5],
                    desc_pos_p[0], desc_pos_p[1], desc_pos_p[2], desc_pos_p[3], desc_pos_p[4], desc_pos_p[5],
                    tool_p, user_p, vel_p, acc_p,
                    exaxis_pos_p[0], exaxis_pos_p[1], exaxis_pos_p[2], exaxis_pos_p[3],
                    offset_flag_p,
                    offset_pos_p[0], offset_pos_p[1], offset_pos_p[2], offset_pos_p[3], offset_pos_p[4], offset_pos_p[5],
                    joint_pos_t[0], joint_pos_t[1], joint_pos_t[2], joint_pos_t[3], joint_pos_t[4], joint_pos_t[5],
                    desc_pos_t[0], desc_pos_t[1], desc_pos_t[2], desc_pos_t[3], desc_pos_t[4], desc_pos_t[5],
                    tool_t, user_t, vel_t, acc_t,
                    exaxis_pos_t[0], exaxis_pos_t[1], exaxis_pos_t[2], exaxis_pos_t[3],
                    offset_flag_t,
                    offset_pos_t[0], offset_pos_t[1], offset_pos_t[2], offset_pos_t[3], offset_pos_t[4], offset_pos_t[5],
                    ovl, blendR, oacc, velAccParamMode
                ])
                flag = False
            except socket.error:
                flag = True

        return error

    @log_call
    def Circle(self, desc_pos_p, tool_p, user_p, desc_pos_t, tool_t, user_t,
               joint_pos_p=[0.0]*6, joint_pos_t=[0.0]*6,
               vel_p=20.0, acc_p=0.0, exaxis_pos_p=[0.0]*4, vel_t=20.0, acc_t=0.0,
               exaxis_pos_t=[0.0]*4, ovl=100.0, offset_flag=0, offset_pos=[0.0]*6,
               oacc=100.0, blendR=-1, config=-1, velAccParamMode=0):
        """
        @brief 笛卡尔空间整圆运动(自动正/逆运动学计算)
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos_p = list(map(float, desc_pos_p))
        tool_p = int(tool_p)
        user_p = int(user_p)
        joint_pos_p = list(map(float, joint_pos_p))
        vel_p = float(vel_p)
        acc_p = float(acc_p)
        exaxis_pos_p = list(map(float, exaxis_pos_p))

        desc_pos_t = list(map(float, desc_pos_t))
        tool_t = int(tool_t)
        user_t = int(user_t)
        joint_pos_t = list(map(float, joint_pos_t))
        vel_t = float(vel_t)
        acc_t = float(acc_t)
        exaxis_pos_t = list(map(float, exaxis_pos_t))

        ovl = float(ovl)
        offset_flag = int(offset_flag)
        offset_pos = list(map(float, offset_pos))
        oacc = float(oacc)
        blendR = float(blendR)
        config = int(config)
        velAccParamMode = int(velAccParamMode)

        if all(v == 0.0 for v in joint_pos_p):
            retp = self.robot.GetInverseKin(0, desc_pos_p, config)
            if retp[0] == 0:
                joint_pos_p = [retp[1], retp[2], retp[3], retp[4], retp[5], retp[6]]
            else:
                return retp[0]

        if all(v == 0.0 for v in joint_pos_t):
            rett = self.robot.GetInverseKin(0, desc_pos_t, config)
            if rett[0] == 0:
                joint_pos_t = [rett[1], rett[2], rett[3], rett[4], rett[5], rett[6]]
            else:
                return rett[0]

        flag = True
        while flag:
            try:
                error = self.robot.Circle([
                    joint_pos_p[0], joint_pos_p[1], joint_pos_p[2], joint_pos_p[3], joint_pos_p[4], joint_pos_p[5],
                    desc_pos_p[0], desc_pos_p[1], desc_pos_p[2], desc_pos_p[3], desc_pos_p[4], desc_pos_p[5],
                    tool_p, user_p, vel_p, acc_p,
                    exaxis_pos_p[0], exaxis_pos_p[1], exaxis_pos_p[2], exaxis_pos_p[3],
                    joint_pos_t[0], joint_pos_t[1], joint_pos_t[2], joint_pos_t[3], joint_pos_t[4], joint_pos_t[5],
                    desc_pos_t[0], desc_pos_t[1], desc_pos_t[2], desc_pos_t[3], desc_pos_t[4], desc_pos_t[5],
                    tool_t, user_t, vel_t, acc_t,
                    exaxis_pos_t[0], exaxis_pos_t[1], exaxis_pos_t[2], exaxis_pos_t[3],
                    ovl, offset_flag,
                    offset_pos[0], offset_pos[1], offset_pos[2], offset_pos[3], offset_pos[4], offset_pos[5],
                    oacc, blendR, config, velAccParamMode
                ])
                flag = False
            except socket.error:
                flag = True

        return error

    @log_call
    def ServoJ(self, joint_pos, axisPos, acc=0.0, vel=0.0, cmdT=0.008, filterT=0.0, gain=0.0, id=0, cmdType=0):
        """
        @brief 关节空间Servo控制
        @param joint_pos: 目标关节位置
        @param axisPos: 关节位置
        @param acc: 加速度
        @param vel: 速度
        @param cmdT: 命令周期 默认0.008
        @param filterT: 滤波器时间常数 默认0.0
        @param gain: 增益 默认0.0
        @param id: ID 默认0
        @param cmdType: 命令类型 默认0
        @return 错误码 成功-0 失败-错误码
        """
        joint_pos = list(map(float, joint_pos))
        axisPos = list(map(float, axisPos))
        acc = float(acc)
        vel = float(vel)
        cmdT = float(cmdT)
        filterT = float(filterT)
        gain = float(gain)
        id = int(id)
        cmdType = int(cmdType)

        flag = True
        while flag:
            try:
                if cmdType == 0:
                    # XML-RPC接口，不传cmdType参数
                    error = self.robot.ServoJ(joint_pos, axisPos, acc, vel, cmdT, filterT, gain, id)
                elif cmdType == 1:
                    # UDP透传接口
                    count = self._get_next_udp_count()

                    # 构建ServoJ命令字符串
                    joint_str = ",".join(["{:.4f}".format(j) for j in joint_pos])
                    axis_str = ",".join(["{:.4f}".format(a) for a in axisPos])

                    # 构建完整命令
                    cmd_str = "ServoJ({},{},{},{},{},{},{},{})".format(
                        joint_str, axis_str,
                        "{:.4f}".format(acc),
                        "{:.4f}".format(vel),
                        "{:.4f}".format(cmdT),
                        "{:.4f}".format(filterT),
                        "{:.4f}".format(gain),
                        id
                    )

                    # 构建UDP帧数据
                    content_len = len(cmd_str)
                    udp_data = "/f/bIII{}III{}III{}III{}III/b/f".format(
                        count, 376, content_len, cmd_str
                    )

                    # 通过UDP发送
                    success = self.SendUDPFrame(udp_data)
                    error = 0 if success else -1
                else:
                    error = -1
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ServoMoveStart(self, cmdType=0):
        """
        @brief Servo运动开始
        @param cmdType: 命令类型 默认0
        @return 错误码 成功-0 失败-错误码
        """
        cmdType = int(cmdType)
        flag = True
        while flag:
            try:
                error = self.robot.ServoMoveStart(cmdType)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ServoMoveEnd(self, cmdType=0):
        """
        @brief Servo运动结束
        @param cmdType: 命令类型 默认0
        @return 错误码 成功-0 失败-错误码
        """
        cmdType = int(cmdType)
        flag = True
        while flag:
            try:
                error = self.robot.ServoMoveEnd(cmdType)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def StopMotion(self):
        """
        @brief 停止运动
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.StopMotion()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def PauseMotion(self):
        """
        @brief 暂停运动
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.PauseMotion()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ResumeMotion(self):
        """
        @brief 恢复运动
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ResumeMotion()
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 速度加速度 ==========

    @log_call
    def SetSpeed(self, vel):
        """
        @brief 设置全局速度
        @param vel: 速度百分比 [0~100]
        @return 错误码 成功-0 失败-错误码
        """
        vel = int(vel)
        flag = True
        while flag:
            try:
                error = self.robot.SetSpeed(vel)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetOaccScale(self, acc):
        """
        @brief 设置全局加速度缩放
        @param acc: 加速度百分比 [0~100]
        @return 错误码 成功-0 失败-错误码
        """
        acc = float(acc)
        flag = True
        while flag:
            try:
                error = self.robot.SetOaccScale(acc)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetDefaultTransVel(self):
        """
        @brief 获取默认平移速度
        @return (错误码, 速度值)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetDefaultTransVel()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def AngularSpeedStart(self, ratio):
        """
        @brief 关节速度比例开始
        @param ratio: 速度比例
        @return 错误码 成功-0 失败-错误码
        """
        ratio = float(ratio)
        flag = True
        while flag:
            try:
                error = self.robot.AngularSpeedStart(ratio)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AngularSpeedEnd(self):
        """
        @brief 关节速度比例结束
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.AngularSpeedEnd()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def MotionQueueClear(self):
        """
        @brief 清空运动队列
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.MotionQueueClear()
                flag = False
            except socket.error:
                flag = True
        return error
        """
        @brief 恢复运动
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ResumeMotion()
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== Spline 轨迹 ==========

    @log_call
    def SplineStart(self):
        """
        @brief 样条轨迹开始
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.SplineStart()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SplinePTP(self, joint_pos, tool, user, desc_pos=[0.0]*6, vel=20.0, acc=100.0, ovl=100.0):
        """
        @brief 样条轨迹PTP点
        @param joint_pos: 关节位置
        @param tool: 工具号
        @param user: 工件号
        @param desc_pos: 笛卡尔位置
        @param vel: 速度
        @param acc: 加速度
        @param ovl: 速度比例
        @return 错误码 成功-0 失败-错误码
        """
        joint_pos = list(map(float, joint_pos))
        tool = int(tool)
        user = int(user)
        desc_pos = list(map(float, desc_pos))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        flag = True
        while flag:
            try:
                error = self.robot.SplinePTP(joint_pos, tool, user, desc_pos, vel, acc, ovl)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SplineEnd(self):
        """
        @brief 样条轨迹结束
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.SplineEnd()
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== NewSpline 轨迹 ==========

    @log_call
    def NewSplineStart(self, type, averageTime=2000):
        """
        @brief 新样条轨迹开始
        @param type: 类型
        @param averageTime: 平均时间
        @return 错误码 成功-0 失败-错误码
        """
        type = int(type)
        averageTime = int(averageTime)
        flag = True
        while flag:
            try:
                error = self.robot.NewSplineStart(type, averageTime)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def NewSplinePoint(self, desc_pos, tool, user, lastFlag, joint_pos=[0.0]*6, vel=0.0,
                      acc=0.0, ovl=100.0, radius=0.0):
        """
        @brief 新样条轨迹点
        @param desc_pos: 笛卡尔位置
        @param tool: 工具号
        @param user: 工件号
        @param lastFlag: 最后点标志
        @param joint_pos: 关节位置
        @param vel: 速度
        @param acc: 加速度
        @param ovl: 速度比例
        @param radius: 过渡半径
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos = list(map(float, desc_pos))
        tool = int(tool)
        user = int(user)
        lastFlag = int(lastFlag)
        joint_pos = list(map(float, joint_pos))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        radius = float(radius)
        flag = True
        while flag:
            try:
                error = self.robot.NewSplinePoint(desc_pos, tool, user, lastFlag, joint_pos,
                                                 vel, acc, ovl, radius)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def NewSplineEnd(self):
        """
        @brief 新样条轨迹结束
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.NewSplineEnd()
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== Spiral 轨迹 ==========

    @log_call
    def NewSpiral(self, desc_pos, tool, user, param, joint_pos=[0.0]*6, vel=20.0, acc=0.0,
                 ovl=100.0, exaxis_pos=[0.0]*4):
        """
        @brief 螺旋轨迹
        @param desc_pos: 笛卡尔位置
        @param tool: 工具号
        @param user: 工件号
        @param param: 螺旋参数
        @param joint_pos: 关节位置
        @param vel: 速度
        @param acc: 加速度
        @param ovl: 速度比例
        @param exaxis_pos: 扩展轴位置
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos = list(map(float, desc_pos))
        tool = int(tool)
        user = int(user)
        param = list(map(float, param))
        joint_pos = list(map(float, joint_pos))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        exaxis_pos = list(map(float, exaxis_pos))
        flag = True
        while flag:
            try:
                error = self.robot.NewSpiral(desc_pos, tool, user, param, joint_pos,
                                            vel, acc, ovl, exaxis_pos)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== MoveCart ==========

    @log_call
    def MoveCart(self, desc_pos, tool, user, vel=20.0, acc=0.0, ovl=100.0, blendT=-1.0, config=-1):
        """
        @brief 笛卡尔空间运动
        @param desc_pos: 笛卡尔位置
        @param tool: 工具号
        @param user: 工件号
        @param vel: 速度
        @param acc: 加速度
        @param ovl: 速度比例
        @param blendT: 过渡时间 -1阻塞
        @param config: 关节配置
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos = list(map(float, desc_pos))
        tool = int(tool)
        user = int(user)
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        blendT = float(blendT)
        config = int(config)
        flag = True
        while flag:
            try:
                error = self.robot.MoveCart(desc_pos, tool, user, vel, acc, ovl, blendT, config)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== MoveAO ==========

    @log_call
    def MoveAOStart(self, AONum, maxTCPSpeed=1000, maxAOPercent=100, zeroZoneCmp=20):
        """
        @brief AO运动开始
        @param AONum: AO编号
        @param maxTCPSpeed: 最大TCP速度
        @param maxAOPercent: 最大AO百分比
        @param zeroZoneCmp: 零区补偿
        @return 错误码 成功-0 失败-错误码
        """
        AONum = int(AONum)
        maxTCPSpeed = float(maxTCPSpeed)
        maxAOPercent = float(maxAOPercent)
        zeroZoneCmp = float(zeroZoneCmp)
        flag = True
        while flag:
            try:
                error = self.robot.MoveAOStart(AONum, maxTCPSpeed, maxAOPercent, zeroZoneCmp)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def MoveAOStop(self):
        """
        @brief AO运动停止
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.MoveAOStop()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def MoveToolAOStart(self, AONum, maxTCPSpeed=1000, maxAOPercent=100, zeroZoneCmp=20):
        """
        @brief 工具AO运动开始
        @param AONum: AO编号
        @param maxTCPSpeed: 最大TCP速度
        @param maxAOPercent: 最大AO百分比
        @param zeroZoneCmp: 零区补偿
        @return 错误码 成功-0 失败-错误码
        """
        AONum = int(AONum)
        maxTCPSpeed = float(maxTCPSpeed)
        maxAOPercent = float(maxAOPercent)
        zeroZoneCmp = float(zeroZoneCmp)
        flag = True
        while flag:
            try:
                error = self.robot.MoveToolAOStart(AONum, maxTCPSpeed, maxAOPercent, zeroZoneCmp)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def MoveToolAOStop(self):
        """
        @brief 工具AO运动停止
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.MoveToolAOStop()
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== ServoCart ==========

    @log_call
    def ServoCart(self, mode, desc_pos, exaxis=[0.0]*4, pos_gain=[1.0]*6, acc=0.0, vel=0.0, cmdT=0.008,
                  filterT=0.0, gain=0.0, cmdType=0):
        """
        @brief 笛卡尔空间Servo控制
        @param mode: 模式 0-绝对位姿(基坐标系)，1-相对位姿(基坐标系)，2-相对位姿(工具坐标系)
        @param desc_pos: 笛卡尔位置 [x, y, z, rx, ry, rz]
        @param exaxis: 扩展轴位置
        @param pos_gain: 位置增益
        @param acc: 加速度
        @param vel: 速度
        @param cmdT: 命令周期
        @param filterT: 滤波时间
        @param gain: 增益
        @param cmdType: 命令传输类型 0=XML-RPC, 1=UDP透传
        @return 错误码 成功-0 失败-错误码
        """
        mode = int(mode)
        desc_pos = list(map(float, desc_pos))
        exaxis = list(map(float, exaxis))
        pos_gain = list(map(float, pos_gain))
        acc = float(acc)
        vel = float(vel)
        cmdT = float(cmdT)
        filterT = float(filterT)
        gain = float(gain)
        cmdType = int(cmdType)

        flag = True
        while flag:
            try:
                if cmdType == 0:
                    # XML-RPC接口
                    error = self.robot.ServoCart(mode, desc_pos, pos_gain, exaxis, acc, vel, cmdT, filterT, gain)
                elif cmdType == 1:
                    # UDP透传接口
                    count = self._get_next_udp_count()

                    # 构建ServoCart命令字符串
                    pos_str = ",".join(["{:.4f}".format(p) for p in desc_pos])
                    exaxis_str = ",".join(["{:.4f}".format(a) for a in exaxis])
                    gain_str = ",".join(["{:.4f}".format(g) for g in pos_gain])

                    # 构建完整命令
                    cmd_str = "ServoCart({},{},{},{},{},{},{},{},{})".format(
                        mode, pos_str, gain_str, exaxis_str,
                        "{:.4f}".format(acc),
                        "{:.4f}".format(vel),
                        "{:.4f}".format(cmdT),
                        "{:.4f}".format(filterT),
                        "{:.4f}".format(gain)
                    )

                    # 构建UDP帧数据
                    content_len = len(cmd_str)
                    udp_data = "/f/bIII{}III{}III{}III{}III/b/f".format(
                        count, 376, content_len, cmd_str
                    )

                    # 通过UDP发送
                    success = self.SendUDPFrame(udp_data)
                    error = 0 if success else -1
                else:
                    error = -1
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ServoJTStart(self, cmdType=0):
        """
        @brief 关节扭矩Servo开始
        @param cmdType: 命令类型
        @return 错误码 成功-0 失败-错误码
        """
        cmdType = int(cmdType)
        flag = True
        while flag:
            try:
                error = self.robot.ServoJTStart(cmdType)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ServoJT(self, torque, interval, checkFlag=0, jPowerLimit=[0.0]*6):
        """
        @brief 关节扭矩Servo控制
        @param torque: 扭矩
        @param interval: 间隔
        @param checkFlag: 检查标志
        @param jPowerLimit: 功率限制
        @return 错误码 成功-0 失败-错误码
        """
        torque = list(map(float, torque))
        interval = float(interval)
        checkFlag = int(checkFlag)
        jPowerLimit = list(map(float, jPowerLimit))
        flag = True
        while flag:
            try:
                error = self.robot.ServoJT(torque, interval, checkFlag, jPowerLimit)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ServoJTEnd(self, cmdType=0):
        """
        @brief 关节扭矩Servo结束
        @param cmdType: 命令类型
        @return 错误码 成功-0 失败-错误码
        """
        cmdType = int(cmdType)
        flag = True
        while flag:
            try:
                error = self.robot.ServoJTEnd(cmdType)
                flag = False
            except socket.error:
                flag = True
        return error
