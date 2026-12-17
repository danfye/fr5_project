"""
扩展轴与外部设备 RPC 方法

包含:
- 扩展轴: ExtAxis*, AuxServo*
- 传送带: Conveyor*
import socket
- 牵引: Tractor*
- 外部设备: ExtDev*
"""

import time
from functools import wraps
from ..logging import log_call


def ext_method(func):
    """扩展轴相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class ExtAxisMethods:
    """扩展轴与外部设备方法 mixin"""

    # ========== 扩展轴坐标系 ==========

    @log_call
    def SetExAxisCoord(self, id, exaxis_coord, type):
        """
        @brief 设置扩展轴坐标系
        @param id: 坐标系编号
        @param exaxis_coord: 扩展轴位姿
        @param type: 类型
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        exaxis_coord = list(map(float, exaxis_coord))
        type = int(type)

        flag = True
        while flag:
            try:
                error = self.robot.SetExAxisCoord(id, exaxis_coord, type)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetExAxisCoordWithID(self, id):
        """
        @brief 获取指定扩展轴坐标系
        @param id: 坐标系编号
        @return (错误码, 扩展轴坐标系数据)
        """
        id = int(id)
        flag = True
        while flag:
            try:
                result = self.robot.GetExAxisCoordWithID(id)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetCurExAxisCoord(self):
        """
        @brief 获取当前扩展轴坐标系
        @return (错误码, [x, y, z, rx, ry, rz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态包中获取扩展轴坐标系（与 Robot.py 一致）
            coord = list(self.robot_state_pkg.exAxisCoord)
            return 0, coord
        else:
            raise RobotError("UDP状态获取未启用或缓冲区已过期")

    
    # ========== 扩展轴 ==========
    
    @log_call
    def ExtAxisMove(self, pos, ovl, blend=-1):
        """
        @brief 扩展轴运动
        @param pos: 位置
        @param ovl: 速度比例
        @param blend: 过渡时间 -1为阻塞
        @return 错误码 成功-0 失败-错误码
        """
        pos = list(map(float, pos))
        ovl = float(ovl)
        blend = float(blend)
        flag = True
        while flag:
            try:
                # 与 Robot.py 一致，调用 ExtAxisMoveJ(0, pos[0], pos[1], pos[2], pos[3], ovl, blend)
                error = self.robot.ExtAxisMoveJ(0, pos[0], pos[1], pos[2], pos[3], ovl, blend)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisServoOn(self, axisID, status):
        """
        @brief 扩展轴伺服使能
        @param axisID: 轴ID
        @param status: 状态 0-下使能 1-上使能
        @return 错误码 成功-0 失败-错误码
        """
        axisID = int(axisID)
        status = int(status)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisServoOn(axisID, status)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisStartJog(self, axisID, direction, vel, acc, maxDistance):
        """
        @brief 扩展轴JOG开始
        @param axisID: 轴ID
        @param direction: 方向 0-负 1-正
        @param vel: 速度
        @param acc: 加速度
        @param maxDistance: 最大距离
        @return 错误码 成功-0 失败-错误码
        """
        axisID = int(axisID)
        direction = int(direction)
        vel = float(vel)
        acc = float(acc)
        maxDistance = float(maxDistance)
        flag = True
        while flag:
            try:
                # 与 Robot.py 一致，第一个参数固定为 6
                error = self.robot.ExtAxisStartJog(6, axisID, direction, vel, acc, maxDistance)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisStopJog(self, axisID):
        """
        @brief 扩展轴JOG停止
        @param axisID: 轴ID
        @return 错误码 成功-0 失败-错误码
        """
        axisID = int(axisID)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisStopJog(axisID)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisParamConfig(self, axisId, axisType, axisDirection, axisMax, axisMin, axisVel, axisAcc, axisLead,
                           encResolution=0, axisOffect=0.0, axisCompany=0, axisModel=0, axisEncType=0):
        """
        @brief 扩展轴参数配置
        @param axisId: 轴ID
        @param axisType: 轴类型
        @param axisDirection: 轴方向
        @param axisMax: 最大位置
        @param axisMin: 最小位置
        @param axisVel: 速度
        @param axisAcc: 加速度
        @param axisLead: 丝杆导程
        @param encResolution: 编码器分辨率
        @param axisOffect: 轴偏置
        @param axisCompany: 驱动器厂家
        @param axisModel: 驱动器型号
        @param axisEncType: 编码器类型
        @return 错误码 成功-0 失败-错误码
        """
        axisId = int(axisId)
        axisType = int(axisType)
        axisDirection = int(axisDirection)
        axisMax = float(axisMax)
        axisMin = float(axisMin)
        axisVel = float(axisVel)
        axisAcc = float(axisAcc)
        axisLead = float(axisLead)
        encResolution = int(encResolution)
        axisOffect = float(axisOffect)
        axisCompany = int(axisCompany)
        axisModel = int(axisModel)
        axisEncType = int(axisEncType)
        flag = True
        while flag:
            try:
                # 与 Robot.py 一致，共13个参数
                error = self.robot.ExtAxisParamConfig(axisId, axisType, axisDirection, axisMax, axisMin,
                                                      axisVel, axisAcc, axisLead, encResolution, axisOffect,
                                                      axisCompany, axisModel, axisEncType)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisSetHoming(self, axisID, mode, searchVel, latchVel):
        """
        @brief 扩展轴回零
        @param axisID: 轴ID
        @param mode: 模式
        @param searchVel: 搜索速度
        @param latchVel: 捕获速度
        @return 错误码 成功-0 失败-错误码
        """
        axisID = int(axisID)
        mode = int(mode)
        searchVel = float(searchVel)
        latchVel = float(latchVel)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisSetHoming(axisID, mode, searchVel, latchVel)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisSetRefPoint(self, pointNum):
        """
        @brief 扩展轴设置参考点
        @param pointNum: 点编号
        @return 错误码 成功-0 失败-错误码
        """
        pointNum = int(pointNum)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisSetRefPoint(pointNum)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisGetCoord(self):
        """
        @brief 获取扩展轴坐标系
        @return (错误码, 坐标系)
        """
        flag = True
        while flag:
            try:
                result = self.robot.ExtAxisGetCoord()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def ExtAxisActiveECoordSys(self, axisCoordNum, toolNum, coord, calibFlag):
        """
        @brief 扩展轴激活坐标系
        @return 错误码 成功-0 失败-错误码
        """
        axisCoordNum = int(axisCoordNum)
        toolNum = int(toolNum)
        coord = list(map(float, coord))
        calibFlag = int(calibFlag)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisActiveECoordSys(axisCoordNum, toolNum, coord, calibFlag)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisComputeECoordSys(self):
        """
        @brief 扩展轴计算坐标系
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisComputeECoordSys()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisSyncMoveJ(self, joint_pos, tool, user, exaxis_pos, desc_pos=[0.0]*6,
                         vel=20.0, acc=0.0, ovl=100.0, blendR=-1.0):
        """
        @brief 扩展轴同步关节运动
        @return 错误码 成功-0 失败-错误码
        """
        joint_pos = list(map(float, joint_pos))
        tool = int(tool)
        user = int(user)
        exaxis_pos = list(map(float, exaxis_pos))
        desc_pos = list(map(float, desc_pos))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        blendR = float(blendR)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisSyncMoveJ(joint_pos, tool, user, exaxis_pos, desc_pos,
                                                   vel, acc, ovl, blendR)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisSyncMoveL(self, desc_pos, tool, user, exaxis_pos, joint_pos=[0.0]*6,
                        vel=20.0, acc=0.0, ovl=100.0, blendR=-1.0):
        """
        @brief 扩展轴同步直线运动
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos = list(map(float, desc_pos))
        tool = int(tool)
        user = int(user)
        exaxis_pos = list(map(float, exaxis_pos))
        joint_pos = list(map(float, joint_pos))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        blendR = float(blendR)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisSyncMoveL(desc_pos, tool, user, exaxis_pos, joint_pos,
                                                   vel, acc, ovl, blendR)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtAxisSyncMoveC(self, desc_pos_p, tool_p, user_p, exaxis_pos_p, desc_pos_t, tool_t, user_t, exaxis_pos_t,
                        joint_pos_p=[0.0]*6, joint_pos_t=[0.0]*6, vel=20.0, acc=0.0, ovl=100.0, blendR=-1.0):
        """
        @brief 扩展轴同步圆弧运动
        @return 错误码 成功-0 失败-错误码
        """
        desc_pos_p = list(map(float, desc_pos_p))
        tool_p = int(tool_p)
        user_p = int(user_p)
        exaxis_pos_p = list(map(float, exaxis_pos_p))
        desc_pos_t = list(map(float, desc_pos_t))
        tool_t = int(tool_t)
        user_t = int(user_t)
        exaxis_pos_t = list(map(float, exaxis_pos_t))
        joint_pos_p = list(map(float, joint_pos_p))
        joint_pos_t = list(map(float, joint_pos_t))
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        blendR = float(blendR)
        flag = True
        while flag:
            try:
                error = self.robot.ExtAxisSyncMoveC(desc_pos_p, tool_p, user_p, exaxis_pos_p, desc_pos_t, tool_t,
                                                  user_t, exaxis_pos_t, joint_pos_p, joint_pos_t, vel, acc, ovl, blendR)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 辅助伺服 ==========

    @log_call
    def AuxServoEnable(self, servoId, status):
        """
        @brief 辅助伺服使能
        @param servoId: 伺服ID
        @param status: 状态
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        status = int(status)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoEnable(servoId, status)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoSetTargetPos(self, servoId, pos, speed, acc=100):
        """
        @brief 辅助伺服设置目标位置
        @param servoId: 伺服ID
        @param pos: 位置
        @param speed: 速度
        @param acc: 加速度
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        pos = float(pos)
        speed = float(speed)
        acc = float(acc)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoSetTargetPos(servoId, pos, speed, acc)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoSetTargetSpeed(self, servoId, speed, acc):
        """
        @brief 辅助伺服设置目标速度
        @param servoId: 伺服ID
        @param speed: 速度
        @param acc: 加速度
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        speed = float(speed)
        acc = float(acc)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoSetTargetSpeed(servoId, speed, acc)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoSetTargetTorque(self, servoId, torque):
        """
        @brief 辅助伺服设置目标扭矩
        @param servoId: 伺服ID
        @param torque: 扭矩
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        torque = float(torque)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoSetTargetTorque(servoId, torque)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoGetStatus(self, servoId):
        """
        @brief 获取辅助伺服状态
        @param servoId: 伺服ID
        @return (错误码, 状态)
        """
        servoId = int(servoId)
        flag = True
        while flag:
            try:
                result = self.robot.AuxServoGetStatus(servoId)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def AuxServoGetParam(self, servoId):
        """
        @brief 获取辅助伺服参数
        @param servoId: 伺服ID
        @return (错误码, 参数)
        """
        servoId = int(servoId)
        flag = True
        while flag:
            try:
                result = self.robot.AuxServoGetParam(servoId)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def AuxServoHoming(self, servoId, mode, searchVel, latchVel, acc=100):
        """
        @brief 辅助伺服回零
        @param servoId: 伺服ID
        @param mode: 模式
        @param searchVel: 搜索速度
        @param latchVel: 捕获速度
        @param acc: 加速度
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        mode = int(mode)
        searchVel = float(searchVel)
        latchVel = float(latchVel)
        acc = float(acc)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoHoming(servoId, mode, searchVel, latchVel, acc)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoClearError(self, servoId):
        """
        @brief 清除辅助伺服错误
        @param servoId: 伺服ID
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoClearError(servoId)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoSetControlMode(self, servoId, mode):
        """
        @brief 设置辅助伺服控制模式
        @param servoId: 伺服ID
        @param mode: 模式
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        mode = int(mode)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoSetControlMode(servoId, mode)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoGetAcc(self):
        """
        @brief 获取辅助伺服加速度
        @return (错误码, 加速度)
        """
        flag = True
        while flag:
            try:
                result = self.robot.AuxServoGetAcc()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def AuxServoSetAcc(self, acc, dec):
        """
        @brief 设置辅助伺服加速度
        @param acc: 加速度
        @param dec: 减速度
        @return 错误码 成功-0 失败-错误码
        """
        acc = float(acc)
        dec = float(dec)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoSetAcc(acc, dec)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServoGetEmergencyStopAcc(self):
        """
        @brief 获取辅助伺服急停加速度
        @return (错误码, 加速度)
        """
        flag = True
        while flag:
            try:
                result = self.robot.AuxServoGetEmergencyStopAcc()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def AuxServoSetEmergencyStopAcc(self, acc, dec):
        """
        @brief 设置辅助伺服急停加速度
        @return 错误码 成功-0 失败-错误码
        """
        acc = float(acc)
        dec = float(dec)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoSetEmergencyStopAcc(acc, dec)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AuxServosetStatusID(self, servoId):
        """
        @brief 设置辅助伺服状态ID
        @param servoId: 伺服ID
        @return 错误码 成功-0 失败-错误码
        """
        servoId = int(servoId)
        flag = True
        while flag:
            try:
                error = self.robot.AuxServoSetStatusID(servoId)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 变位机 ==========

    @log_call
    def PositionorSetRefPoint(self, pointNum):
        """
        @brief 变位机设置参考点
        @param pointNum: 点编号
        @return 错误码 成功-0 失败-错误码
        """
        pointNum = int(pointNum)
        flag = True
        while flag:
            try:
                error = self.robot.PositionorSetRefPoint(pointNum)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def PositionorComputeECoordSys(self):
        """
        @brief 变位机坐标系计算-四点法
        @return (错误码, coord) coord=[x,y,z,rx,ry,rz] 坐标系值
        """
        flag = True
        while flag:
            try:
                _error = self.robot.PositionorComputeECoordSys()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        else:
            return error, None

    # ========== 传送带 ==========

    @log_call
    def ConveyorTrackStart(self, status):
        """
        @brief 传送带跟踪开始
        @param status: 状态
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorTrackStart(status)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorTrackEnd(self):
        """
        @brief 传送带跟踪结束
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorTrackEnd()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorTrackMoveL(self, name, tool, wobj, vel=20, acc=100, ovl=100, blendR=-1.0):
        """
        @brief 传送带跟踪直线运动
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        tool = int(tool)
        wobj = int(wobj)
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        blendR = float(blendR)
        flag = True
        while flag:
            try:
                # 与 Robot.py 一致，最后两个参数为 0, 0
                error = self.robot.ConveyorTrackMoveL(name, tool, wobj, vel, acc, ovl, blendR, 0, 0)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorStartEnd(self, status):
        """
        @brief 传送带开始/结束
        @param status: 0-结束 1-开始
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorStartEnd(status)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorSetParam(self, param, followType, startDis=0, endDis=100):
        """
        @brief 传送带参数设置
        @param param: 参数
        @param followType: 跟随类型
        @param startDis: 开始距离
        @param endDis: 结束距离
        @return 错误码 成功-0 失败-错误码
        """
        param = list(map(float, param))
        followType = int(followType)
        startDis = int(startDis)
        endDis = int(endDis)
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorSetParam(param, followType, startDis, endDis)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorRefPointRecord(self):
        """
        @brief 传送带参考点记录
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorRefPointRecord()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorPointARecord(self):
        """
        @brief 传送买点A记录
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorPointARecord()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorPointBRecord(self):
        """
        @brief 传送买点B记录
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorPointBRecord()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorPointIORecord(self):
        """
        @brief 传送买点IO记录
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorPointIORecord()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorComDetect(self, timeout):
        """
        @brief 传送带通信检测
        @param timeout: 超时时间
        @return 错误码 成功-0 失败-错误码
        """
        timeout = int(timeout)
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorComDetect(timeout)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorComDetectTrigger(self):
        """
        @brief 传送带通信检测触发
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorComDetectTrigger()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorIODetect(self, max_t):
        """
        @brief 传送带IO检测
        @param max_t: 最大时间
        @return 错误码 成功-0 失败-错误码
        """
        max_t = int(max_t)
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorIODetect(max_t)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorCatchPointComp(self, cmp):
        """
        @brief 传送带捕获点补偿
        @param cmp: 补偿值
        @return 错误码 成功-0 失败-错误码
        """
        cmp = float(cmp)
        flag = True
        while flag:
            try:
                error = self.robot.ConveyorCatchPointComp(cmp)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ConveyorGetTrackData(self, mode):
        """
        @brief 获取传送带跟踪数据
        @param mode: 模式
        @return (错误码, 数据)
        """
        mode = int(mode)
        flag = True
        while flag:
            try:
                result = self.robot.ConveyorGetTrackData(mode)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    # ========== 牵引 ==========

    @log_call
    def TractorEnable(self, enable):
        """
        @brief 牵引使能
        @param enable: 0-禁用 1-使能
        @return 错误码 成功-0 失败-错误码
        """
        enable = int(enable)
        flag = True
        while flag:
            try:
                error = self.robot.TractorEnable(enable)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def TractorHoming(self):
        """
        @brief 牵引回零
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.TractorHoming()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def TractorMoveL(self, distance, vel):
        """
        @brief 牵引直线运动
        @param distance: 距离
        @param vel: 速度
        @return 错误码 成功-0 失败-错误码
        """
        distance = float(distance)
        vel = float(vel)
        flag = True
        while flag:
            try:
                error = self.robot.TractorMoveL(distance, vel)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def TractorMoveC(self, radio, angle, vel):
        """
        @brief 牵引圆弧运动
        @param radio: 半径
        @param angle: 角度
        @param vel: 速度
        @return 错误码 成功-0 失败-错误码
        """
        radio = float(radio)
        angle = float(angle)
        vel = float(vel)
        flag = True
        while flag:
            try:
                error = self.robot.TractorMoveC(radio, angle, vel)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def TractorStop(self):
        """
        @brief 牵引停止
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.TractorStop()
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 外部设备 UDP ==========

    @log_call
    def ExtDevLoadUDPDriver(self):
        """
        @brief 加载外部设备UDP驱动
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ExtDevLoadUDPDriver()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtDevUnloadUDPDriver(self):
        """
        @brief 卸载外部设备UDP驱动
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ExtDevUnloadUDPDriver()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtDevSetUDPComParam(self, ip, port, period, lossPkgTime, lossPkgNum, disconnectTime):
        """
        @brief 设置外部设备UDP通信参数
        @return 错误码 成功-0 失败-错误码
        """
        ip = str(ip)
        port = int(port)
        period = int(period)
        lossPkgTime = int(lossPkgTime)
        lossPkgNum = int(lossPkgNum)
        disconnectTime = int(disconnectTime)
        flag = True
        while flag:
            try:
                error = self.robot.ExtDevSetUDPComParam(ip, port, period, lossPkgTime, lossPkgNum, disconnectTime)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtDevGetUDPComParam(self):
        """
        @brief 获取外部设备UDP通信参数
        @return (错误码, 参数)
        """
        flag = True
        while flag:
            try:
                result = self.robot.ExtDevGetUDPComParam()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def ExtDevUDPClientComClose(self):
        """
        @brief 关闭外部设备UDP客户端通信
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ExtDevUDPClientComClose()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ExtDevUDPClientComReset(self):
        """
        @brief 重置外部设备UDP客户端通信
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.ExtDevUDPClientComReset()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetExDevProtocol(self):
        """
        @brief 获取外部设备协议
        @return (错误码, 协议)
        """
        flag = True
        while flag:
            try:
                result = self.robot.GetExDevProtocol()
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def SetExDevProtocol(self, protocol):
        """
        @brief 设置外部设备协议
        @param protocol: 协议
        @return 错误码 成功-0 失败-错误码
        """
        protocol = int(protocol)
        flag = True
        while flag:
            try:
                error = self.robot.SetExDevProtocol(protocol)
                flag = False
            except socket.error:
                flag = True
        return error
