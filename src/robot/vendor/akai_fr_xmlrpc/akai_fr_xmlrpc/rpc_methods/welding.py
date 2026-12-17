"""
焊接相关 RPC 方法

包含所有焊接相关的 RPC 调用:
- 激光焊: LaserTracking*, LaserSensor*
- 弧焊: Welding*, Arc*
- 点焊: SpotWeld*
- 焊丝: WireSearch*, SetWire*, SetForwardWireFeed
"""

import socket
import time
from functools import wraps
from ..logging import log_call


def welding_method(func):
    """焊接相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class WeldingMethods:
    """焊接相关方法 mixin"""

    # ========== 激光跟踪 ==========

    @log_call
    def LaserTrackingLaserOn(self, weldId=0):
        """
        @brief 激光跟踪激光开启
        @param weldId: 焊接ID
        @return 错误码 成功-0 失败-错误码
        """
        weldId = int(weldId)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingLaserOn(weldId)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingLaserOff(self):
        """
        @brief 激光跟踪激光关闭
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingLaserOff()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingLaserOnOff(self, OnOff, weldId=0):
        """
        @brief 激光跟踪激光开关
        @param OnOff: 0-关 1-开
        @param weldId: 焊接ID
        @return 错误码 成功-0 失败-错误码
        """
        OnOff = int(OnOff)
        weldId = int(weldId)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingLaserOnOff(OnOff, weldId)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingTrackOn(self, coordId):
        """
        @brief 激光跟踪开启
        @param coordId: 坐标系ID
        @return 错误码 成功-0 失败-错误码
        """
        coordId = int(coordId)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingTrackOn(coordId)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingTrackOff(self):
        """
        @brief 激光跟踪关闭
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingTrackOff()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingTrackOnOff(self, OnOff, coordId):
        """
        @brief 激光跟踪开关
        @param OnOff: 0-关 1-开
        @param coordId: 坐标系ID
        @return 错误码 成功-0 失败-错误码
        """
        OnOff = int(OnOff)
        coordId = int(coordId)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingTrackOnOff(OnOff, coordId)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingSearchStart(self, direction, directionPoint, vel, distance, timeout, posSensorNum):
        """
        @brief 激光跟踪搜索开始
        @param direction: 方向
        @param directionPoint: 方向点
        @param vel: 速度
        @param distance: 距离
        @param timeout: 超时时间
        @param posSensorNum: 位置传感器编号
        @return 错误码 成功-0 失败-错误码
        """
        direction = int(direction)
        directionPoint = list(map(float, directionPoint))
        vel = float(vel)
        distance = float(distance)
        timeout = int(timeout)
        posSensorNum = int(posSensorNum)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingSearchStart(direction, directionPoint, vel, distance, timeout, posSensorNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingSearchStart_xyz(self, direction, vel, distance, timeout, posSensorNum):
        """
        @brief 激光跟踪搜索开始XYZ
        @param direction: 方向
        @param vel: 速度
        @param distance: 距离
        @param timeout: 超时时间
        @param posSensorNum: 位置传感器编号
        @return 错误码 成功-0 失败-错误码
        """
        direction = int(direction)
        vel = float(vel)
        distance = float(distance)
        timeout = int(timeout)
        posSensorNum = int(posSensorNum)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingSearchStart_xyz(direction, vel, distance, timeout, posSensorNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingSearchStart_point(self, directionPoint, vel, distance, timeout, posSensorNum):
        """
        @brief 激光跟踪搜索开始点
        @param directionPoint: 方向点
        @param vel: 速度
        @param distance: 距离
        @param timeout: 超时时间
        @param posSensorNum: 位置传感器编号
        @return 错误码 成功-0 失败-错误码
        """
        directionPoint = list(map(float, directionPoint))
        vel = float(vel)
        distance = float(distance)
        timeout = int(timeout)
        posSensorNum = int(posSensorNum)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingSearchStart_point(directionPoint, vel, distance, timeout, posSensorNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingSearchStop(self):
        """
        @brief 激光跟踪搜索停止
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingSearchStop()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingSensorConfig(self, ip, port):
        """
        @brief 激光跟踪传感器配置
        @param ip: IP地址
        @param port: 端口
        @return 错误码 成功-0 失败-错误码
        """
        ip = str(ip)
        port = int(port)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingSensorConfig(ip, port)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserTrackingSensorSamplePeriod(self, period):
        """
        @brief 激光跟踪传感器采样周期
        @param period: 周期
        @return 错误码 成功-0 失败-错误码
        """
        period = int(period)
        retry = True
        while retry:
            try:
                error = self.robot.LaserTrackingSensorSamplePeriod(period)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 激光传感 ==========

    @log_call
    def LoadPosSensorDriver(self, type):
        """
        @brief 加载位置传感器驱动
        @param type: 类型
        @return 错误码 成功-0 失败-错误码
        """
        type = int(type)
        retry = True
        while retry:
            try:
                error = self.robot.LoadPosSensorDriver(type)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def UnLoadPosSensorDriver(self):
        """
        @brief 卸载位置传感器驱动
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.UnLoadPosSensorDriver()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserSensorRecord(self, status, delayMode, delayTime, delayDisExAxisNum, delayDis, sensitivePara, speed):
        """
        @brief 激光传感器记录
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        delayMode = int(delayMode)
        delayTime = float(delayTime)
        delayDisExAxisNum = list(map(float, delayDisExAxisNum))
        delayDis = float(delayDis)
        sensitivePara = float(sensitivePara)
        speed = float(speed)
        retry = True
        while retry:
            try:
                error = self.robot.LaserSensorRecord(status, delayMode, delayTime, delayDisExAxisNum, delayDis, sensitivePara, speed)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserSensorRecord1(self, status, delayTime):
        """
        @brief 激光传感器记录1
        @param status: 状态
        @param delayTime: 延迟时间
        @return 错误码 成功-0 失败-错误码
        """
        status = int(status)
        delayTime = float(delayTime)
        retry = True
        while retry:
            try:
                error = self.robot.LaserSensorRecord1(status, delayTime)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserSensorReplay(self, delayTime, speed):
        """
        @brief 激光传感器回放
        @param delayTime: 延迟时间
        @param speed: 速度
        @return 错误码 成功-0 失败-错误码
        """
        delayTime = float(delayTime)
        speed = float(speed)
        retry = True
        while retry:
            try:
                error = self.robot.LaserSensorReplay(delayTime, speed)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserSensorRecordandReplay(self, delayMode, delayTime, delayDisExAxisNum, delayDis, sensitivePara,
                                  trackMode, triggerMode, runTime, speed):
        """
        @brief 激光传感器记录和回放
        @return 错误码 成功-0 失败-错误码
        """
        delayMode = int(delayMode)
        delayTime = float(delayTime)
        delayDisExAxisNum = list(map(float, delayDisExAxisNum))
        delayDis = float(delayDis)
        sensitivePara = float(sensitivePara)
        trackMode = int(trackMode)
        triggerMode = int(triggerMode)
        runTime = float(runTime)
        speed = float(speed)
        retry = True
        while retry:
            try:
                error = self.robot.LaserSensorRecordandReplay(delayMode, delayTime, delayDisExAxisNum, delayDis,
                                                          sensitivePara, trackMode, triggerMode, runTime, speed)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 激光焊接相关 ==========

    @log_call
    def MoveToLaserRecordStart(self, moveType, ovl):
        """
        @brief 移动到激光记录开始位置
        @param moveType: 移动类型
        @param ovl: 速度比例
        @return 错误码 成功-0 失败-错误码
        """
        moveType = int(moveType)
        ovl = float(ovl)
        retry = True
        while retry:
            try:
                error = self.robot.MoveToLaserRecordStart(moveType, ovl)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def MoveToLaserRecordEnd(self, moveType, ovl):
        """
        @brief 移动到激光记录结束位置
        @param moveType: 移动类型
        @param ovl: 速度比例
        @return 错误码 成功-0 失败-错误码
        """
        moveType = int(moveType)
        ovl = float(ovl)
        retry = True
        while retry:
            try:
                error = self.robot.MoveToLaserRecordEnd(moveType, ovl)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def MoveToLaserSeamPos(self, moveFlag, ovl, dataFlag, plateType, trackOffectType, offset):
        """
        @brief 移动到激光焊缝位置
        @return 错误码 成功-0 失败-错误码
        """
        moveFlag = int(moveFlag)
        ovl = float(ovl)
        dataFlag = int(dataFlag)
        plateType = int(plateType)
        trackOffectType = int(trackOffectType)
        offset = list(map(float, offset))
        retry = True
        while retry:
            try:
                error = self.robot.MoveToLaserSeamPos(moveFlag, ovl, dataFlag, plateType, trackOffectType, offset)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetLaserSeamPos(self, trackOffectType, offset):
        """
        @brief 获取激光焊缝位置
        @param trackOffectType: 跟踪偏移类型
        @param offset: 偏移量
        @return (错误码, 位置)
        """
        trackOffectType = int(trackOffectType)
        offset = list(map(float, offset))
        retry = True
        while retry:
            try:
                result = self.robot.GetLaserSeamPos(trackOffectType, offset)
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def MoveLTR(self):
        """
        @brief LTR运动
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.MoveLTR()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LaserRecordPoint(self, coordID):
        """
        @brief 激光记录点
        @param coordID: 坐标系ID
        @return 错误码 成功-0 失败-错误码
        """
        coordID = int(coordID)
        retry = True
        while retry:
            try:
                error = self.robot.LaserRecordPoint(coordID)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 弧焊 ==========

    @log_call
    def ArcWeldTraceControl(self, flag, delaytime, isLeftRight, klr, tStartLr, stepMaxLr, sumMaxLr,
                            isUpLow, kud, tStartUd, stepMaxUd, sumMaxUd, axisSelect, referenceType,
                            referSampleStartUd, referSampleCountUd, referenceCurrent, offsetType, offsetParameter):
        """
        @brief 弧焊跟踪控制
        @param flag: 控制标志
        @param delaytime: 延迟时间
        @param isLeftRight: 左右方向标志
        @param klr: 左右方向增益
        @param tStartLr: 左右方向起始阈值
        @param stepMaxLr: 左右方向最大步长
        @param sumMaxLr: 左右方向最大累积
        @param isUpLow: 上下方向标志
        @param kud: 上下方向增益
        @param tStartUd: 上下方向起始阈值
        @param stepMaxUd: 上下方向最大步长
        @param sumMaxUd: 上下方向最大累积
        @param axisSelect: 轴选择
        @param referenceType: 参考类型
        @param referSampleStartUd: 参考采样起始
        @param referSampleCountUd: 参考采样计数
        @param referenceCurrent: 参考电流
        @param offsetType: 偏移类型
        @param offsetParameter: 偏移参数
        @return 错误码 成功-0 失败-错误码
        """
        flag = int(flag)
        delaytime = float(delaytime)
        isLeftRight = int(isLeftRight)
        klr = float(klr)
        tStartLr = float(tStartLr)
        stepMaxLr = float(stepMaxLr)
        sumMaxLr = float(sumMaxLr)
        isUpLow = int(isUpLow)
        kud = float(kud)
        tStartUd = float(tStartUd)
        stepMaxUd = float(stepMaxUd)
        sumMaxUd = float(sumMaxUd)
        axisSelect = int(axisSelect)
        referenceType = int(referenceType)
        referSampleStartUd = float(referSampleStartUd)
        referSampleCountUd = float(referSampleCountUd)
        referenceCurrent = float(referenceCurrent)
        offsetType = int(offsetType)
        offsetParameter = int(offsetParameter)
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceControl(flag, delaytime, isLeftRight, [klr, tStartLr, stepMaxLr, sumMaxLr], isUpLow, [kud, tStartUd, stepMaxUd, sumMaxUd], axisSelect, referenceType, referSampleStartUd, referSampleCountUd, referenceCurrent, offsetType, offsetParameter)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ArcWeldTraceAIChannelCurrent(self, channel):
        """
        @brief 弧焊跟踪AI通道电流
        @param channel: 通道
        @return 错误码 成功-0 失败-错误码
        """
        channel = int(channel)
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceAIChannelCurrent(channel)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ArcWeldTraceAIChannelVoltage(self, channel):
        """
        @brief 弧焊跟踪AI通道电压
        @param channel: 通道
        @return 错误码 成功-0 失败-错误码
        """
        channel = int(channel)
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceAIChannelVoltage(channel)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ArcWeldTraceCurrentPara(self, AILow=0, AIHigh=10, currentLow=0, currentHigh=100):
        """
        @brief 弧焊跟踪电流参数
        @param AILow: AI下限
        @param AIHigh: AI上限
        @param currentLow: 电流下限
        @param currentHigh: 电流上限
        @return 错误码 成功-0 失败-错误码
        """
        AILow = float(AILow)
        AIHigh = float(AIHigh)
        currentLow = float(currentLow)
        currentHigh = float(currentHigh)
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceCurrentPara(AILow, AIHigh, currentLow, currentHigh)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ArcWeldTraceVoltagePara(self, AILow=0, AIHigh=10, voltageLow=0, voltageHigh=100):
        """
        @brief 弧焊跟踪电压参数
        @param AILow: AI下限
        @param AIHigh: AI上限
        @param voltageLow: 电压下限
        @param voltageHigh: 电压上限
        @return 错误码 成功-0 失败-错误码
        """
        AILow = float(AILow)
        AIHigh = float(AIHigh)
        voltageLow = float(voltageLow)
        voltageHigh = float(voltageHigh)
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceVoltagePara(AILow, AIHigh, voltageLow, voltageHigh)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ArcWeldTraceExtAIChannelConfig(self, channel):
        """
        @brief 弧焊跟踪扩展AI通道配置
        @param channel: 通道
        @return 错误码 成功-0 失败-错误码
        """
        channel = int(channel)
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceExtAIChannelConfig(channel)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ArcWeldTraceReplayStart(self):
        """
        @brief 弧焊跟踪回放开始
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceReplayStart()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ArcWeldTraceReplayEnd(self):
        """
        @brief 弧焊跟踪回放结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.ArcWeldTraceReplayEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ARCStart(self, ioType, arcNum, timeout):
        """
        @brief 弧焊开始
        @param ioType: IO类型
        @param arcNum: 弧焊编号
        @param timeout: 超时时间
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        arcNum = int(arcNum)
        timeout = int(timeout)
        retry = True
        while retry:
            try:
                error = self.robot.ARCStart(ioType, arcNum, timeout)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def ARCEnd(self, ioType, arcNum, timeout):
        """
        @brief 弧焊结束
        @param ioType: IO类型
        @param arcNum: 弧焊编号
        @param timeout: 超时时间
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        arcNum = int(arcNum)
        timeout = int(timeout)
        retry = True
        while retry:
            try:
                error = self.robot.ARCEnd(ioType, arcNum, timeout)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SegmentWeldStart(self, startDesePos, endDesePos, startJPos, endJPos, weldLength, noWeldLength,
                        weldIOType, weldCurrent, weldVoltage, moveVel, arcTime):
        """
        @brief 段焊开始
        @return 错误码 成功-0 失败-错误码
        """
        startDesePos = list(map(float, startDesePos))
        endDesePos = list(map(float, endDesePos))
        startJPos = list(map(float, startJPos))
        endJPos = list(map(float, endJPos))
        weldLength = float(weldLength)
        noWeldLength = float(noWeldLength)
        weldIOType = int(weldIOType)
        weldCurrent = float(weldCurrent)
        weldVoltage = float(weldVoltage)
        moveVel = float(moveVel)
        arcTime = float(arcTime)
        retry = True
        while retry:
            try:
                error = self.robot.SegmentWeldStart(startDesePos, endDesePos, startJPos, endJPos,
                                                 weldLength, noWeldLength, weldIOType, weldCurrent,
                                                 weldVoltage, moveVel, arcTime)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SegmentWeldEnd(self, ioType, arcNum, timeout):
        """
        @brief 段焊结束
        @param ioType: IO类型
        @param arcNum: 弧焊编号
        @param timeout: 超时时间
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        arcNum = int(arcNum)
        timeout = int(timeout)
        retry = True
        while retry:
            try:
                error = self.robot.SegmentWeldEnd(ioType, arcNum, timeout)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 焊丝 ==========

    @log_call
    def WireSearchStart(self, refPos, searchVel, searchDis, autoBackFlag, autoBackVel, autoBackDis, ofectFlag):
        """
        @brief 焊丝搜索开始
        @param refPos: 参考位置
        @param searchVel: 搜索速度
        @param searchDis: 搜索距离
        @param autoBackFlag: 自动返回标志
        @param autoBackVel: 自动返回速度
        @param autoBackDis: 自动返回距离
        @param ofectFlag: 偏移标志
        @return 错误码 成功-0 失败-错误码
        """
        refPos = list(map(float, refPos))
        searchVel = float(searchVel)
        searchDis = float(searchDis)
        autoBackFlag = int(autoBackFlag)
        autoBackVel = float(autoBackVel)
        autoBackDis = float(autoBackDis)
        ofectFlag = int(ofectFlag)
        retry = True
        while retry:
            try:
                error = self.robot.WireSearchStart(refPos, searchVel, searchDis, autoBackFlag,
                                                autoBackVel, autoBackDis, ofectFlag)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WireSearchEnd(self, refPos, searchVel, searchDis, autoBackFlag, autoBackVel, autoBackDis, ofectFlag):
        """
        @brief 焊丝搜索结束
        @return 错误码 成功-0 失败-错误码
        """
        refPos = list(map(float, refPos))
        searchVel = float(searchVel)
        searchDis = float(searchDis)
        autoBackFlag = int(autoBackFlag)
        autoBackVel = float(autoBackVel)
        autoBackDis = float(autoBackDis)
        ofectFlag = int(ofectFlag)
        retry = True
        while retry:
            try:
                error = self.robot.WireSearchEnd(refPos, searchVel, searchDis, autoBackFlag,
                                                autoBackVel, autoBackDis, ofectFlag)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WireSearchWait(self, varname):
        """
        @brief 等待焊丝搜索完成
        @param varname: 变量名
        @return 错误码 成功-0 失败-错误码
        """
        varname = str(varname)
        retry = True
        while retry:
            try:
                error = self.robot.WireSearchWait(varname)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetForwardWireFeed(self, ioType, wireFeed):
        """
        @brief 设置前进焊丝送丝
        @param ioType: IO类型
        @param wireFeed: 送丝速度
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        wireFeed = float(wireFeed)
        retry = True
        while retry:
            try:
                error = self.robot.SetForwardWireFeed(ioType, wireFeed)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetReverseWireFeed(self, ioType, wireFeed):
        """
        @brief 设置后退焊丝送丝
        @param ioType: IO类型
        @param wireFeed: 送丝速度
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        wireFeed = float(wireFeed)
        retry = True
        while retry:
            try:
                error = self.robot.SetReverseWireFeed(ioType, wireFeed)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetWireSearchOffset(self, seamType, method, varNameRef, varNameRes):
        """
        @brief 获取焊丝搜索偏移
        @param seamType: 焊缝类型
        @param method: 方法
        @param varNameRef: 参考变量名
        @param varNameRes: 结果变量名
        @return (错误码, 偏移)
        """
        seamType = int(seamType)
        method = int(method)
        varNameRef = str(varNameRef)
        varNameRes = str(varNameRes)
        retry = True
        while retry:
            try:
                result = self.robot.GetWireSearchOffset(seamType, method, varNameRef, varNameRes)
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    # ========== 焊接工艺 ==========

    @log_call
    def WeldingSetCurrent(self, ioType, current, AOIndex, blend=0):
        """
        @brief 设置焊接电流
        @param ioType: IO类型
        @param current: 电流值
        @param AOIndex: AO索引
        @param blend: 渐变标志
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        current = float(current)
        AOIndex = int(AOIndex)
        blend = float(blend)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetCurrent(ioType, current, AOIndex, blend)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingSetVoltage(self, ioType, voltage, AOIndex, blend=0):
        """
        @brief 设置焊接电压
        @param ioType: IO类型
        @param voltage: 电压值
        @param AOIndex: AO索引
        @param blend: 渐变标志
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        voltage = float(voltage)
        AOIndex = int(AOIndex)
        blend = float(blend)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetVoltage(ioType, voltage, AOIndex, blend)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingSetCurrentGradualChangeStart(self, IOType, currentStart, currentEnd, AOIndex, blend):
        """
        @brief 焊接电流渐变开始
        @return 错误码 成功-0 失败-错误码
        """
        IOType = int(IOType)
        currentStart = float(currentStart)
        currentEnd = float(currentEnd)
        AOIndex = int(AOIndex)
        blend = float(blend)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetCurrentGradualChangeStart(IOType, currentStart, currentEnd, AOIndex, blend)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingSetCurrentGradualChangeEnd(self):
        """
        @brief 焊接电流渐变结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetCurrentGradualChangeEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingSetVoltageGradualChangeStart(self, IOType, voltageStart, voltageEnd, AOIndex, blend):
        """
        @brief 焊接电压渐变开始
        @return 错误码 成功-0 失败-错误码
        """
        IOType = int(IOType)
        voltageStart = float(voltageStart)
        voltageEnd = float(voltageEnd)
        AOIndex = int(AOIndex)
        blend = float(blend)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetVoltageGradualChangeStart(IOType, voltageStart, voltageEnd, AOIndex, blend)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingSetVoltageGradualChangeEnd(self):
        """
        @brief 焊接电压渐变结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetVoltageGradualChangeEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingSetCurrentRelation(self, currentMin, currentMax, outputVoltageMin, outputVoltageMax, AOIndex):
        """
        @brief 设置焊接电流关系
        @return 错误码 成功-0 失败-错误码
        """
        currentMin = float(currentMin)
        currentMax = float(currentMax)
        outputVoltageMin = float(outputVoltageMin)
        outputVoltageMax = float(outputVoltageMax)
        AOIndex = int(AOIndex)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetCurrentRelation(currentMin, currentMax, outputVoltageMin,
                                                          outputVoltageMax, AOIndex)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingSetVoltageRelation(self, weldVoltageMin, weldVoltageMax, outputVoltageMin, outputVoltageMax, AOIndex):
        """
        @brief 设置焊接电压关系
        @return 错误码 成功-0 失败-错误码
        """
        weldVoltageMin = float(weldVoltageMin)
        weldVoltageMax = float(weldVoltageMax)
        outputVoltageMin = float(outputVoltageMin)
        outputVoltageMax = float(outputVoltageMax)
        AOIndex = int(AOIndex)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetVoltageRelation(weldVoltageMin, weldVoltageMax,
                                                           outputVoltageMin, outputVoltageMax, AOIndex)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingGetCurrentRelation(self):
        """
        @brief 获取焊接电流关系
        @return (错误码, 关系参数)
        """
        retry = True
        while retry:
            try:
                result = self.robot.WeldingGetCurrentRelation()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def WeldingGetVoltageRelation(self):
        """
        @brief 获取焊接电压关系
        @return (错误码, 关系参数)
        """
        retry = True
        while retry:
            try:
                result = self.robot.WeldingGetVoltageRelation()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def WeldingSetProcessParam(self, id, startCurrent, startVoltage, startTime, weldCurrent, weldVoltage,
                               endCurrent, endTime, endDelayTime, preWeldDelayTime):
        """
        @brief 设置焊接工艺参数
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        startCurrent = float(startCurrent)
        startVoltage = float(startVoltage)
        startTime = float(startTime)
        weldCurrent = float(weldCurrent)
        weldVoltage = float(weldVoltage)
        endCurrent = float(endCurrent)
        endTime = float(endTime)
        endDelayTime = float(endDelayTime)
        preWeldDelayTime = float(preWeldDelayTime)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetProcessParam(id, startCurrent, startVoltage, startTime,
                                                        weldCurrent, weldVoltage, endCurrent, endTime,
                                                        endDelayTime, preWeldDelayTime)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingGetProcessParam(self, id):
        """
        @brief 获取焊接工艺参数
        @param id: 工艺参数ID
        @return (错误码, 工艺参数)
        """
        id = int(id)
        retry = True
        while retry:
            try:
                result = self.robot.WeldingGetProcessParam(id)
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    # ========== 焊接中断与恢复 ==========

    @log_call
    def WeldingSetCheckArcInterruptionParam(self, checkEnable, arcInterruptTimeLength):
        """
        @brief 设置焊接断弧检测参数
        @param checkEnable: 检测使能
        @param arcInterruptTimeLength: 断弧时间长度
        @return 错误码 成功-0 失败-错误码
        """
        checkEnable = int(checkEnable)
        arcInterruptTimeLength = float(arcInterruptTimeLength)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetCheckArcInterruptionParam(checkEnable, arcInterruptTimeLength)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingGetCheckArcInterruptionParam(self):
        """
        @brief 获取焊接断弧检测参数
        @return (错误码, 参数)
        """
        retry = True
        while retry:
            try:
                result = self.robot.WeldingGetCheckArcInterruptionParam()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def WeldingSetReWeldAfterBreakOffParam(self, enable, length, velocity, moveType):
        """
        @brief 设置断弧后补焊参数
        @param enable: 使能
        @param length: 补焊长度
        @param velocity: 补焊速度
        @param moveType: 移动类型
        @return 错误码 成功-0 失败-错误码
        """
        enable = int(enable)
        length = float(length)
        velocity = float(velocity)
        moveType = int(moveType)
        retry = True
        while retry:
            try:
                error = self.robot.WeldingSetReWeldAfterBreakOffParam(enable, length, velocity, moveType)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingGetReWeldAfterBreakOffParam(self):
        """
        @brief 获取断弧后补焊参数
        @return (错误码, 参数)
        """
        retry = True
        while retry:
            try:
                result = self.robot.WeldingGetReWeldAfterBreakOffParam()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def WeldingStartReWeldAfterBreakOff(self):
        """
        @brief 开始断弧后补焊
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.WeldingStartReWeldAfterBreakOff()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeldingAbortWeldAfterBreakOff(self):
        """
        @brief 中止断弧后补焊
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.WeldingAbortWeldAfterBreakOff()
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 焊接设备控制 ==========

    @log_call
    def SetWeldMachineCtrlMode(self, mode, ioType=1):
        """
        @brief 设置焊接机控制模式
        @param mode: 模式
        @param ioType: IO类型
        @return 错误码 成功-0 失败-错误码
        """
        mode = int(mode)
        ioType = int(ioType)
        retry = True
        while retry:
            try:
                error = self.robot.SetWeldMachineCtrlMode(mode, ioType)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetWeldReadyExtDiNum(self, DINum):
        """
        @brief 设置焊接准备完成DI编号
        @param DINum: DI编号
        @return 错误码 成功-0 失败-错误码
        """
        DINum = int(DINum)
        retry = True
        while retry:
            try:
                error = self.robot.SetWeldReadyExtDiNum(DINum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetArcStartExtDoNum(self, DONum):
        """
        @brief 设置起弧DO编号
        @param DONum: DO编号
        @return 错误码 成功-0 失败-错误码
        """
        DONum = int(DONum)
        retry = True
        while retry:
            try:
                error = self.robot.SetArcStartExtDoNum(DONum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetArcDoneExtDiNum(self, DINum):
        """
        @brief 设置收弧DI编号
        @param DINum: DI编号
        @return 错误码 成功-0 失败-错误码
        """
        DINum = int(DINum)
        retry = True
        while retry:
            try:
                error = self.robot.SetArcDoneExtDiNum(DINum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetWireSearchExtDIONum(self, searchDoneDINum, searchStartDONum):
        """
        @brief 设置焊丝搜索IO编号
        @param searchDoneDINum: 搜索完成DI编号
        @param searchStartDONum: 搜索开始DO编号
        @return 错误码 成功-0 失败-错误码
        """
        searchDoneDINum = int(searchDoneDINum)
        searchStartDONum = int(searchStartDONum)
        retry = True
        while retry:
            try:
                error = self.robot.SetWireSearchExtDIONum(searchDoneDINum, searchStartDONum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetWireForwardFeedExtDoNum(self, DONum):
        """
        @brief 设置前进焊丝DO编号
        @param DONum: DO编号
        @return 错误码 成功-0 失败-错误码
        """
        DONum = int(DONum)
        retry = True
        while retry:
            try:
                error = self.robot.SetWireForwardFeedExtDoNum(DONum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetWireReverseFeedExtDoNum(self, DONum):
        """
        @brief 设置后退焊丝DO编号
        @param DONum: DO编号
        @return 错误码 成功-0 失败-错误码
        """
        DONum = int(DONum)
        retry = True
        while retry:
            try:
                error = self.robot.SetWireReverseFeedExtDoNum(DONum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetAspirated(self, ioType, airControl):
        """
        @brief 设置吸气
        @param ioType: IO类型
        @param airControl: 吸气控制
        @return 错误码 成功-0 失败-错误码
        """
        ioType = int(ioType)
        airControl = int(airControl)
        retry = True
        while retry:
            try:
                error = self.robot.SetAspirated(ioType, airControl)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetWeldMachineCtrlModeExtDoNum(self, DONum):
        """
        @brief 设置焊接机控制模式DO编号
        @param DONum: DO编号
        @return 错误码 成功-0 失败-错误码
        """
        DONum = int(DONum)
        retry = True
        while retry:
            try:
                error = self.robot.SetWeldMachineCtrlModeExtDoNum(DONum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetExtDIWeldBreakOffRecover(self, reWeldDINum, abortWeldDINum):
        """
        @brief 设置断弧恢复DI
        @param reWeldDINum: 补焊DI编号
        @param abortWeldDINum: 中止补焊DI编号
        @return 错误码 成功-0 失败-错误码
        """
        reWeldDINum = int(reWeldDINum)
        abortWeldDINum = int(abortWeldDINum)
        retry = True
        while retry:
            try:
                error = self.robot.SetExtDIWeldBreakOffRecover(reWeldDINum, abortWeldDINum)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 摆焊 ==========

    @log_call
    def WeaveStart(self, weaveNum):
        """
        @brief 摆焊开始
        @param weaveNum: 摆焊编号
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveStart(weaveNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveEnd(self, weaveNum):
        """
        @brief 摆焊结束
        @param weaveNum: 摆焊编号
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveEnd(weaveNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveSetPara(self, weaveNum, weaveType, weaveFrequency, weaveIncStayTime, weaveRange,
                    weaveLeftStayTime):
        """
        @brief 设置摆焊参数
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        weaveType = int(weaveType)
        weaveFrequency = float(weaveFrequency)
        weaveIncStayTime = float(weaveIncStayTime)
        weaveRange = float(weaveRange)
        weaveLeftStayTime = float(weaveLeftStayTime)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveSetPara(weaveNum, weaveType, weaveFrequency, weaveIncStayTime,
                                                weaveRange, weaveLeftStayTime)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveOnlineSetPara(self, weaveNum, weaveType, weaveFrequency, weaveIncStayTime, weaveRange,
                         weaveLeftStayTime):
        """
        @brief 在线设置摆焊参数
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        weaveType = int(weaveType)
        weaveFrequency = float(weaveFrequency)
        weaveIncStayTime = float(weaveIncStayTime)
        weaveRange = float(weaveRange)
        weaveLeftStayTime = float(weaveLeftStayTime)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveOnlineSetPara(weaveNum, weaveType, weaveFrequency, weaveIncStayTime,
                                                      weaveRange, weaveLeftStayTime)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveInspectStart(self, weaveNum):
        """
        @brief 摆焊检测开始
        @param weaveNum: 摆焊编号
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveInspectStart(weaveNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveInspectEnd(self, weaveNum):
        """
        @brief 摆焊检测结束
        @param weaveNum: 摆焊编号
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveInspectEnd(weaveNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveStartSim(self, weaveNum):
        """
        @brief 摆焊仿真开始
        @param weaveNum: 摆焊编号
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveStartSim(weaveNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveEndSim(self, weaveNum):
        """
        @brief 摆焊仿真结束
        @param weaveNum: 摆焊编号
        @return 错误码 成功-0 失败-错误码
        """
        weaveNum = int(weaveNum)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveEndSim(weaveNum)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveChangeStart(self, weaveChangeFlag, weaveNum, velStart, velEnd):
        """
        @brief 摆焊切换开始
        @return 错误码 成功-0 失败-错误码
        """
        weaveChangeFlag = int(weaveChangeFlag)
        weaveNum = int(weaveNum)
        velStart = float(velStart)
        velEnd = float(velEnd)
        retry = True
        while retry:
            try:
                error = self.robot.WeaveChangeStart(weaveChangeFlag, weaveNum, velStart, velEnd)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def WeaveChangeEnd(self):
        """
        @brief 摆焊切换结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.WeaveChangeEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== CustomWeave ==========

    @log_call
    def CustomWeaveSetPara(self, id, pointNum, point, stayTime, frequency, incStayType, stationary):
        """
        @brief 自定义摆焊参数设置
        @param id: 摆焊ID
        @param pointNum: 点数
        @param point: 点位
        @param stayTime: 停留时间
        @param frequency: 频率
        @param incStayType: 递增停留类型
        @param stationary: 静止时间
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        pointNum = int(pointNum)
        point = list(map(float, point))
        stayTime = float(stayTime)
        frequency = float(frequency)
        incStayType = int(incStayType)
        stationary = float(stationary)
        retry = True
        while retry:
            try:
                error = self.robot.CustomWeaveSetPara(id, pointNum, point, stayTime, frequency, incStayType, stationary)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def CustomWeaveGetPara(self, id):
        """
        @brief 自定义摆焊参数获取
        @param id: 摆焊ID
        @return (错误码, 参数)
        """
        id = int(id)
        retry = True
        while retry:
            try:
                result = self.robot.CustomWeaveGetPara(id)
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None
