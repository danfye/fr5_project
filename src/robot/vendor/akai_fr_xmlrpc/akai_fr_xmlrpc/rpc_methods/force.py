"""
力控相关 RPC 方法

包含所有力控相关的 RPC 调用:
- 力传感器: FT_Activate, FT_SetZero, FT_SetConfig, FT_GetConfig
- 力拖动: StartForceDragControl, EndForceDragControl
- 柔顺控制: FT_ComplianceStart, FT_ComplianceStop
- 阻抗控制: ImpedanceControlStartStop
- 力阈值: SetForceThreshold, GetForceData
- 力传感器标定: ForceSensorComputeLoad, ForceSensorAutoComputeLoad
"""

import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def force_method(func):
    """力控相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class ForceMethods:
    """力控相关方法 mixin"""

    # ========== 力传感器基础 ==========

    @log_call
    def FT_Activate(self, state):
        """
        @brief 力传感器激活
        @param state: 0-复位 1-激活
        @return 错误码 成功-0 失败-错误码
        """
        state = int(state)
        retry = True
        while retry:
            try:
                error = self.robot.FT_Activate(state)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_SetZero(self, state):
        """
        @brief 力传感器清零
        @param state: 0-不清零 1-清零
        @return 错误码 成功-0 失败-错误码
        """
        state = int(state)
        retry = True
        while retry:
            try:
                error = self.robot.FT_SetZero(state)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_SetConfig(self, company, device, softversion=0, bus=0):
        """
        @brief 设置力传感器配置
        @param company: 厂商
        @param device: 设备型号
        @param softversion: 软件版本
        @param bus: 总线类型
        @return 错误码 成功-0 失败-错误码
        """
        company = int(company)
        device = int(device)
        softversion = int(softversion)
        bus = int(bus)
        retry = True
        while retry:
            try:
                error = self.robot.FT_SetConfig(company, device, softversion, bus)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_GetConfig(self):
        """
        @brief 获取力传感器配置
        @return (错误码, 配置列表)
        """
        retry = True
        while retry:
            try:
                result = self.robot.FT_GetConfig()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def FT_SetRCS(self, ref, coord=[0,0,0,0,0,0]):
        """
        @brief 设置力传感器参考坐标系
        @param ref: 参考类型
        @param coord: 坐标系
        @return 错误码 成功-0 失败-错误码
        """
        ref = int(ref)
        coord = list(map(float, coord))
        retry = True
        while retry:
            try:
                error = self.robot.FT_SetRCS(ref, coord)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_GetForceTorqueOrigin(self, sensor_id: int = 1):
        """
        @brief 获取力扭矩原点
        @return (错误码, 力扭矩原点)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.ft_sensor_raw_data[0],
                       self.robot_state_pkg.ft_sensor_raw_data[1],
                       self.robot_state_pkg.ft_sensor_raw_data[2],
                       self.robot_state_pkg.ft_sensor_raw_data[3],
                       self.robot_state_pkg.ft_sensor_raw_data[4],
                       self.robot_state_pkg.ft_sensor_raw_data[5]]
        else:
            # 通过 XMLRPC 直接获取实时数据
            _result = self.robot.FT_GetForceTorqueOrigin(sensor_id)
            error = _result[0]
            if error == 0:
                return 0, [_result[1], _result[2], _result[3], _result[4], _result[5], _result[6]]
            else:
                return error, None

    @log_call
    def FT_GetForceTorqueRCS(self,  sensor_id: int = 1):
        """
        @brief 获取力扭矩RCS
        @return (错误码, 力扭矩RCS)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.ft_sensor_data[0],
                       self.robot_state_pkg.ft_sensor_data[1],
                       self.robot_state_pkg.ft_sensor_data[2],
                       self.robot_state_pkg.ft_sensor_data[3],
                       self.robot_state_pkg.ft_sensor_data[4],
                       self.robot_state_pkg.ft_sensor_data[5]]
        else:
            # 通过 XMLRPC 直接获取实时数据
            _result = self.robot.FT_GetForceTorqueRCS(sensor_id)
            error = _result[0]
            if error == 0:
                return 0, [_result[1], _result[2], _result[3], _result[4], _result[5], _result[6]]
            else:
                return error, None



    # ========== 力传感器数据 ==========

    @log_call
    def GetFTData(self):
        """
        @brief 获取力/扭矩传感器数据
        @return (错误码, [fx, fy, fz, tx, ty, tz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.ft_sensor_data[0],
                       self.robot_state_pkg.ft_sensor_data[1],
                       self.robot_state_pkg.ft_sensor_data[2],
                       self.robot_state_pkg.ft_sensor_data[3],
                       self.robot_state_pkg.ft_sensor_data[4],
                       self.robot_state_pkg.ft_sensor_data[5]]
        else:
            raise RobotError(
                "此函数 GetFTData 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    @log_call
    def GetFTSensorRawData(self):
        """
        @brief 获取力/扭矩传感器原始数据
        @return (错误码, [fx, fy, fz, tx, ty, tz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.ft_sensor_raw_data[0],
                       self.robot_state_pkg.ft_sensor_raw_data[1],
                       self.robot_state_pkg.ft_sensor_raw_data[2],
                       self.robot_state_pkg.ft_sensor_raw_data[3],
                       self.robot_state_pkg.ft_sensor_raw_data[4],
                       self.robot_state_pkg.ft_sensor_raw_data[5]]
        else:
            raise RobotError(
                "此函数 GetFTSensorRawData 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    # ========== 柔顺控制 ==========

    @log_call
    def FT_ComplianceStart(self, p, force):
        """
        @brief 柔顺控制开始
        @param p: 位置
        @param force: 力阈值
        @return 错误码 成功-0 失败-错误码
        """
        p = float(p)
        force = float(force)
        retry = True
        while retry:
            try:
                error = self.robot.FT_ComplianceStart(p, force)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_ComplianceStop(self):
        """
        @brief 柔顺控制停止
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.FT_ComplianceStop()
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 力拖动 ==========

    @log_call
    def StartForceDragControl(self):
        """
        @brief 开始力拖动
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.StartForceDragControl()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def EndForceDragControl(self, status, asaptiveFlag, interfereDragFlag, ingularityConstraintsFlag,
                           forceCollisionFlag, M, B, K, F, Fmax, Vmax):
        """
        @brief 结束力拖动
        @param status: 状态
        @param asaptiveFlag: 自适应标志
        @param interfereDragFlag: 干涉拖动标志
        @param ingularityConstraintsFlag: 奇异约束标志
        @param forceCollisionFlag: 力碰撞标志
        @param M: 惯性矩阵
        @param B: 阻尼矩阵
        @param K: 刚度矩阵
        @param F: 力向量
        @param Fmax: 最大力
        @param Vmax: 最大速度
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        asaptiveFlag = int(asaptiveFlag)
        interfereDragFlag = int(interfereDragFlag)
        ingularityConstraintsFlag = int(ingularityConstraintsFlag)
        forceCollisionFlag = int(forceCollisionFlag)
        M = list(map(float, M))
        B = list(map(float, B))
        K = list(map(float, K))
        F = list(map(float, F))
        Fmax = float(Fmax)
        Vmax = float(Vmax)
        retry = True
        while retry:
            try:
                error = self.robot.EndForceDragControl(status, asaptiveFlag, interfereDragFlag,
                                                       ingularityConstraintsFlag, forceCollisionFlag,
                                                       M, B, K, F, Fmax, Vmax)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetForceAndTorqueDragState(self):
        """
        @brief 获取力和扭矩拖动状态
        @return (错误码, 状态1, 状态2)
        """
        retry = True
        while retry:
            try:
                result = self.robot.GetForceAndTorqueDragState()
                retry = False
            except socket.error:
                retry = True
        error = result[0]
        if error == 0:
            return error, result[1], result[2]
        else:
            return error, None, None

    # ========== 阻抗控制 ==========

    @log_call
    def ImpedanceControlStartStop(self, status, workSpace, forceThreshold, m, b, k, maxV, maxVA, maxW, maxWA):
        """
        @brief 阻抗控制开始/停止
        @param status: 0-停止 1-开始
        @param workSpace: 工作空间
        @param forceThreshold: 力阈值
        @param m: 质量
        @param b: 阻尼
        @param k: 刚度
        @param maxV: 最大速度
        @param maxVA: 最大角速度
        @param maxW: 最大角速度
        @param maxWA: 最大角加速度
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        workSpace = int(workSpace)
        forceThreshold = list(map(float, forceThreshold))
        m = list(map(float, m))
        b = list(map(float, b))
        k = list(map(float, k))
        maxV = float(maxV)
        maxVA = float(maxVA)
        maxW = float(maxW)
        maxWA = float(maxWA)
        retry = True
        while retry:
            try:
                error = self.robot.ImpedanceControlStartStop([status, workSpace,
                                                     forceThreshold[0], forceThreshold[1], forceThreshold[2], forceThreshold[3], forceThreshold[4], forceThreshold[5],
                                                     m[0], m[1], m[2], m[3], m[4], m[5],
                                                     b[0], b[1], b[2], b[3], b[4], b[5],
                                                     k[0], k[1], k[2], k[3], k[4], k[5],
                                                     maxV, maxVA, maxW, maxWA])
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetAdmittanceParams(self, M, B, K, threshold, sensitivity, setZeroFlag):
        """
        @brief 设置导纳参数
        @param M: 惯性参数
        @param B: 阻尼参数
        @param K: 刚度参数
        @param threshold: 力阈值
        @param sensitivity: 灵敏度
        @param setZeroFlag: 清零标志
        @return 错误码 成功-0 失败-错误码
        """
        M = list(map(float, M))
        B = list(map(float, B))
        K = list(map(float, K))
        threshold = list(map(float, threshold))
        sensitivity = list(map(float, sensitivity))
        setZeroFlag = int(setZeroFlag)
        retry = True
        while retry:
            try:
                error = self.robot.SetAdmittanceParams(
                    [M[0], M[1], M[2], M[3], M[4], M[5],
                     B[0], B[1], B[2], B[3], B[4], B[5],
                     K[0], K[1], K[2], K[3], K[4], K[5],
                     threshold[0], threshold[1], threshold[2], threshold[3], threshold[4], threshold[5],
                     sensitivity[0], sensitivity[1], sensitivity[2], sensitivity[3], sensitivity[4], sensitivity[5],
                     setZeroFlag])
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 力传感器负载 ==========

    @log_call
    def ForceSensorComputeLoad(self):
        """
        @brief 计算力传感器负载
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.ForceSensorComputeLoad()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ForceSensorAutoComputeLoad(self):
        """
        @brief 自动计算力传感器负载
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.ForceSensorAutoComputeLoad()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetForceSensorPayload(self):
        """
        @brief 获取力传感器负载
        @return (错误码, 负载)
        """
        retry = True
        while retry:
            try:
                result = self.robot.GetForceSensorPayload()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetForceSensorPayloadCog(self):
        """
        @brief 获取力传感器负载质心
        @return (错误码, x, y, z) 成功返回质心坐标
        """
        retry = True
        while retry:
            try:
                result = self.robot.GetForceSensorPayloadCog()
                retry = False
            except socket.error:
                retry = True
        error = result[0]
        if error == 0:
            return error, result[1], result[2], result[3]
        else:
            return error, None, None, None

    @log_call
    def SetForceSensorPayload(self, weight):
        """
        @brief 设置力传感器负载
        @param weight: 重量
        @return 错误码 成功-0 失败-错误码
        """
        weight = float(weight)
        retry = True
        while retry:
            try:
                error = self.robot.SetForceSensorPayload(weight)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetForceSensorPayloadCog(self, x, y, z):
        """
        @brief 设置力传感器负载质心
        @param x: X坐标
        @param y: Y坐标
        @param z: Z坐标
        @return 错误码 成功-0 失败-错误码
        """
        x = float(x)
        y = float(y)
        z = float(z)
        retry = True
        while retry:
            try:
                error = self.robot.SetForceSensorPayloadCog(x, y, z)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetForceSensorDragAutoFlag(self, status):
        """
        @brief 设置力传感器拖动自动标志
        @param status: 状态
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        retry = True
        while retry:
            try:
                error = self.robot.SetForceSensorDragAutoFlag(status)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 力传感器的其他高级功能 ==========

    @log_call
    def FT_Guard(self, flag, sensor_num, select, force_torque, max_threshold, min_threshold):
        """
        @brief 力传感器防护
        @param flag: 使能标志
        @param sensor_num: 传感器编号
        @param select: 选择
        @param force_torque: 力/扭矩
        @param max_threshold: 最大阈值
        @param min_threshold: 最小阈值
        @return 错误码 成功-0 失败-错误码
        """
        flag = int(flag)
        sensor_num = int(sensor_num)
        select = list(map(int, select))
        force_torque = list(map(float, force_torque))
        max_threshold = list(map(float, max_threshold))
        min_threshold = list(map(float, min_threshold))
        retry = True
        while retry:
            try:
                error = self.robot.FT_Guard(flag, sensor_num, select, force_torque, max_threshold, min_threshold)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_Control(self, flag, sensor_id, select, ft, ft_pid, adj_sign, ILC_sign, max_dis, max_ang,
                   M=None, B=None, threshold=[0.2,0.2], adjustCoeff=[1.0,1.0], polishRadio=0,
                   filter_Sign=0, posAdapt_sign=0, isNoBlock=0):
        """
        @brief 力控制
        @return 错误码 成功-0 失败-错误码
        """
        if M is None:
            M = [0, 0]
        if B is None:
            B = [0, 0]
        flag = int(flag)
        sensor_id = int(sensor_id)
        select = list(map(int, select))
        ft = list(map(float, ft))
        ft_pid = list(map(float, ft_pid))
        adj_sign = int(adj_sign)
        ILC_sign = int(ILC_sign)
        max_dis = float(max_dis)
        max_ang = float(max_ang)
        M = list(map(float, M))
        B = list(map(float, B))
        threshold = list(map(float, threshold))
        adjustCoeff = list(map(float, adjustCoeff))
        polishRadio = float(polishRadio)
        filter_Sign = int(filter_Sign)
        posAdapt_sign = int(posAdapt_sign)
        isNoBlock = int(isNoBlock)
        retry = True
        while retry:
            try:
                error = self.robot.FT_Control(flag, sensor_id, select, ft, ft_pid, adj_sign, ILC_sign,
                                             max_dis, max_ang, polishRadio, filter_Sign, posAdapt_sign,
                                             [M[0], M[1], B[0], B[0], threshold[0], threshold[1],
                                              adjustCoeff[0], adjustCoeff[1]], isNoBlock)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_FindSurface(self, rcs, dir, axis, disMax, ft, lin_v=3.0, lin_a=0.0):
        """
        @brief 寻面
        @param rcs: 参考坐标系
        @param dir: 方向
        @param axis: 轴
        @param disMax: 最大距离
        @param ft: 力/扭矩
        @param lin_v: 线性速度
        @param lin_a: 线性加速度
        @return 错误码 成功-0 失败-错误码
        """
        rcs = int(rcs)
        dir = int(dir)
        axis = int(axis)
        ft = float(ft)
        lin_v = float(lin_v)
        lin_a = float(lin_a)
        retry = True
        while retry:
            try:
                error = self.robot.FT_FindSurface(rcs, dir, axis, lin_v, lin_a, disMax, ft)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_LinInsertion(self, rcs, ft, disMax, linorn, lin_v=1.0, lin_a=1.0):
        """
        @brief 线性插入
        @param rcs: 参考坐标系
        @param ft: 力/扭矩
        @param disMax: 最大距离
        @param linorn: 线性/旋转
        @param lin_v: 线性速度
        @param lin_a: 线性加速度
        @return 错误码 成功-0 失败-错误码
        """
        rcs = int(rcs)
        ft = float(ft)
        disMax = float(disMax)
        linorn = int(linorn)
        lin_v = float(lin_v)
        lin_a = float(lin_a)
        retry = True
        while retry:
            try:
                error = self.robot.FT_LinInsertion(rcs, ft, lin_v, lin_a, disMax, linorn)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_RotInsertion(self, rcs, angVelRot, ft, max_angle, orn, max_angAcc=0, rotorn=1, strategy=0):
        """
        @brief 旋转插入
        @return 错误码 成功-0 失败-错误码
        """
        rcs = int(rcs)
        angVelRot = float(angVelRot)
        ft = float(ft)
        max_angle = float(max_angle)
        orn = int(orn)
        max_angAcc = float(max_angAcc)
        rotorn = int(rotorn)
        strategy = int(strategy)
        retry = True
        while retry:
            try:
                error = self.robot.FT_RotInsertion(rcs, angVelRot, ft, max_angle, orn, max_angAcc, rotorn, strategy)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_SpiralSearch(self, rcs, ft, dr=0.7, max_t_ms=60000, max_vel=5):
        """
        @brief 螺旋搜索
        @param rcs: 参考坐标系
        @param ft: 力/扭矩
        @param dr: 径向增量
        @param max_t_ms: 最大时间 ms
        @param max_vel: 最大速度
        @return 错误码 成功-0 失败-错误码
        """
        rcs = int(rcs)
        ft = float(ft)
        dr = float(dr)
        max_t_ms = float(max_t_ms)
        max_vel = float(max_vel)
        retry = True
        while retry:
            try:
                error = self.robot.FT_SpiralSearch(rcs, ft, dr, max_t_ms, max_vel)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_CalCenterStart(self):
        """
        @brief 标定中心开始
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.FT_CalCenterStart()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_CalCenterEnd(self):
        """
        @brief 标定中心结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.FT_CalCenterEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_PdIdenRecord(self, tool_id):
        """
        @brief PD辨识记录
        @param tool_id: 工具ID
        @return 错误码 成功-0 失败-错误码
        """
        tool_id = int(tool_id)
        retry = True
        while retry:
            try:
                error = self.robot.FT_PdIdenRecord(tool_id)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_PdIdenCompute(self):
        """
        @brief PD辨识计算
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.FT_PdIdenCompute()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_PdCogIdenRecord(self, tool_id, index):
        """
        @brief PD质心辨识记录
        @param tool_id: 工具ID
        @param index: 索引
        @return 错误码 成功-0 失败-错误码
        """
        tool_id = int(tool_id)
        index = int(index)
        retry = True
        while retry:
            try:
                error = self.robot.FT_PdCogIdenRecord(tool_id, index)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def FT_PdCogIdenCompute(self):
        """
        @brief PD质心辨识计算
        @return (错误码, [cogx, cogy, cogz]) 成功返回质心坐标
        """
        retry = True
        while retry:
            try:
                result = self.robot.FT_PdCogIdenCompute()
                retry = False
            except socket.error:
                retry = True
        error = result[0]
        if error == 0:
            return error, [result[1], result[2], result[3]]
        else:
            return error, None

    # ========== 力位混合控制 ==========

    @log_call
    def ForceAndJointImpedanceStartStop(self, status, impedanceFlag, lamdeDain, KGain, BGain,
                                         dragMaxTcpVel, dragMaxTcpOriVel):
        """
        @brief 力/关节阻抗控制开始/停止
        @param status: 状态 0-停止 1-开始
        @param impedanceFlag: 阻抗标志
        @param lamdeDain: 阻尼
        @param KGain: 刚度增益
        @param BGain: 阻尼增益
        @param dragMaxTcpVel: 最大TCP速度
        @param dragMaxTcpOriVel: 最大TCP角速度
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        impedanceFlag = int(impedanceFlag)
        lamdeDain = float(lamdeDain)
        KGain = float(KGain)
        BGain = float(BGain)
        dragMaxTcpVel = float(dragMaxTcpVel)
        dragMaxTcpOriVel = float(dragMaxTcpOriVel)
        retry = True
        while retry:
            try:
                error = self.robot.ForceAndJointImpedanceStartStop(status, impedanceFlag, lamdeDain,
                                                                   KGain, BGain, dragMaxTcpVel, dragMaxTcpOriVel)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 摩擦补偿 ==========

    @log_call
    def FrictionCompensationOnOff(self, state):
        """
        @brief 摩擦补偿开关
        @param state: 0-关闭 1-开启
        @return 错误码 成功-0 失败-错误码
        """
        state = int(state)
        retry = True
        while retry:
            try:
                error = self.robot.FrictionCompensationOnOff(state)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetFrictionValue_ceiling(self, coeff):
        """
        @brief 设置顶面摩擦系数
        @param coeff: 摩擦系数
        @return 错误码 成功-0 失败-错误码
        """
        coeff = float(coeff)
        retry = True
        while retry:
            try:
                error = self.robot.SetFrictionValue_ceiling(coeff)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetFrictionValue_freedom(self, coeff):
        """
        @brief 设置自由面摩擦系数
        @param coeff: 摩擦系数
        @return 错误码 成功-0 失败-错误码
        """
        coeff = float(coeff)
        retry = True
        while retry:
            try:
                error = self.robot.SetFrictionValue_freedom(coeff)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetFrictionValue_level(self, coeff):
        """
        @brief 设置水平面摩擦系数
        @param coeff: 摩擦系数
        @return 错误码 成功-0 失败-错误码
        """
        coeff = float(coeff)
        retry = True
        while retry:
            try:
                error = self.robot.SetFrictionValue_level(coeff)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetFrictionValue_wall(self, coeff):
        """
        @brief 设置墙面摩擦系数
        @param coeff: 摩擦系数
        @return 错误码 成功-0 失败-错误码
        """
        coeff = float(coeff)
        retry = True
        while retry:
            try:
                error = self.robot.SetFrictionValue_wall(coeff)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 关节灵敏度 ==========

    @log_call
    def JointSensitivityEnable(self, status):
        """
        @brief 关节灵敏度使能
        @param status: 0-关闭 1-开启
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        retry = True
        while retry:
            try:
                error = self.robot.JointSensitivityEnable(status)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def JointSensitivityCalibration(self):
        """
        @brief 关节灵敏度标定
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.JointSensitivityCalibration()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def JointSensitivityCollect(self):
        """
        @brief 关节灵敏度采集
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.JointSensitivityCollect()
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 关节误差补偿 ==========

    @log_call
    def JointHysteresisError(self):
        """
        @brief 关节磁滞误差补偿
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.JointHysteresisError()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def JointRepeatability(self):
        """
        @brief 关节重复性补偿
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.JointRepeatability()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SerCoderCompenParams(self, status, torqueCoeff):
        """
        @brief 编码器补偿参数
        @param status: 状态
        @param torqueCoeff: 扭矩系数
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        torqueCoeff = list(map(float, torqueCoeff))
        retry = True
        while retry:
            try:
                error = self.robot.SerCoderCompenParams(status, torqueCoeff)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 轨迹力控 ==========

    @log_call
    def SetTrajectoryJSpeed(self, ovl):
        """
        @brief 设置轨迹J速度
        @param ovl: 速度比例
        @return 错误码 成功-0 失败-错误码
        """
        ovl = float(ovl)
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJSpeed(ovl)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTrajectoryJForceFx(self, fx):
        """
        @brief 设置轨迹J力Fx
        @param fx: 力
        @return 错误码 成功-0 失败-错误码
        """
        fx = float(fx)
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJForceFx(fx)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTrajectoryJForceFy(self, fy):
        """
        @brief 设置轨迹J力Fy
        @param fy: 力
        @return 错误码 成功-0 失败-错误码
        """
        fy = float(fy)
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJForceFy(fy)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTrajectoryJForceFz(self, fz):
        """
        @brief 设置轨迹J力Fz
        @param fz: 力
        @return 错误码 成功-0 失败-错误码
        """
        fz = float(fz)
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJForceFz(fz)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTrajectoryJForceTorque(self, ft):
        """
        @brief 设置轨迹J力矩
        @param ft: 力矩
        @return 错误码 成功-0 失败-错误码
        """
        ft = list(map(float, ft))
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJForceTorque(ft)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTrajectoryJTorqueTx(self, tx):
        """
        @brief 设置轨迹J扭矩Tx
        @param tx: 扭矩
        @return 错误码 成功-0 失败-错误码
        """
        tx = float(tx)
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJTorqueTx(tx)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTrajectoryJTorqueTy(self, ty):
        """
        @brief 设置轨迹J扭矩Ty
        @param ty: 扭矩
        @return 错误码 成功-0 失败-错误码
        """
        ty = float(ty)
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJTorqueTy(ty)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTrajectoryJTorqueTz(self, tz):
        """
        @brief 设置轨迹J扭矩Tz
        @param tz: 扭矩
        @return 错误码 成功-0 失败-错误码
        """
        tz = float(tz)
        retry = True
        while retry:
            try:
                error = self.robot.SetTrajectoryJTorqueTz(tz)
                retry = False
            except socket.error:
                retry = True
        return error

