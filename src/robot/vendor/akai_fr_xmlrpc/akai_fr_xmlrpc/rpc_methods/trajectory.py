"""
轨迹与高级运动 RPC 方法

包含:
- 点位: PointTable*, TPD*
- 轨迹文件: LoadTrajectory*, MoveTrajectory*
- 轨迹辅助: IntersectLine*, FIR*, AccSmooth*
- 其他: PointsOffset*, MoveStationary, StopMove
"""

import socket
import time
from functools import wraps
from ..logging import log_call


def trajectory_method(func):
    """轨迹相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class TrajectoryMethods:
    """轨迹与高级运动方法 mixin"""

    # ========== 点表 ==========

    @log_call
    def PointTableUpLoad(self, point_table_file_path):
        """
        @brief 点表上传
        @param point_table_file_path: 点表文件路径
        @return 错误码 成功-0 失败-错误码
        """
        point_table_file_path = str(point_table_file_path)
        retry = True
        while retry:
            try:
                error = self.robot.PointTableUpLoad(point_table_file_path)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def PointTableDownLoad(self, point_table_name, save_file_path):
        """
        @brief 点表下载
        @param point_table_name: 点表名称
        @param save_file_path: 保存路径
        @return 错误码 成功-0 失败-错误码
        """
        point_table_name = str(point_table_name)
        save_file_path = str(save_file_path)
        retry = True
        while retry:
            try:
                error = self.robot.PointTableDownLoad(point_table_name, save_file_path)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def PointTableSwitch(self, point_table_name):
        """
        @brief 点表切换
        @param point_table_name: 点表名称
        @return 错误码 成功-0 失败-错误码
        """
        point_table_name = str(point_table_name)
        retry = True
        while retry:
            try:
                error = self.robot.PointTableSwitch(point_table_name)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def PointTableUpdateLua(self, point_table_name, lua_file_name):
        """
        @brief 点表更新Lua
        @param point_table_name: 点表名称
        @param lua_file_name: Lua文件名
        @return 错误码 成功-0 失败-错误码
        """
        point_table_name = str(point_table_name)
        lua_file_name = str(lua_file_name)
        retry = True
        while retry:
            try:
                error = self.robot.PointTableUpdateLua(point_table_name, lua_file_name)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== TPD 点位 ==========

    @log_call
    def LoadTPD(self, name):
        """
        @brief 加载TPD点位
        @param name: 点位名称
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        retry = True
        while retry:
            try:
                error = self.robot.LoadTPD(name)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def MoveTPD(self, name, blend, ovl):
        """
        @brief 移动到TPD点位
        @param name: 点位名称
        @param blend: 过渡时间
        @param ovl: 速度比例
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        blend = int(blend)
        ovl = float(ovl)
        retry = True
        while retry:
            try:
                error = self.robot.MoveTPD(name, blend, ovl)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetTPDStartPose(self, name):
        """
        @brief 获取TPD起始姿态
        @param name: 点位名称
        @return (错误码, 位置)
        """
        name = str(name)
        retry = True
        while retry:
            try:
                result = self.robot.GetTPDStartPose(name)
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def MoveToTPDStart(self, name, moveType, ovl):
        """
        @brief 移动到TPD开始
        @param name: 点位名称
        @param moveType: 移动类型
        @param ovl: 速度比例
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        moveType = int(moveType)
        ovl = float(ovl)
        retry = True
        while retry:
            try:
                error = self.robot.MoveToTPDStart(name, moveType, ovl)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTPDParam(self, name, period_ms, type=1, di_choose=0, do_choose=0):
        """
        @brief 设置TPD参数
        @param name: 点位名称
        @param period_ms: 周期 ms
        @param type: 类型
        @param di_choose: DI选择
        @param do_choose: DO选择
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        period_ms = int(period_ms)
        type = int(type)
        di_choose = int(di_choose)
        do_choose = int(do_choose)
        retry = True
        while retry:
            try:
                error = self.robot.SetTPDParam(type, name, period_ms, di_choose, do_choose)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTPDStart(self, name, period_ms, type=1, di_choose=0, do_choose=0):
        """
        @brief 设置TPD开始
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        period_ms = int(period_ms)
        type = int(type)
        di_choose = int(di_choose)
        do_choose = int(do_choose)
        retry = True
        while retry:
            try:
                error = self.robot.SetTPDStart(type, name, period_ms, di_choose, do_choose)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetTPDDelete(self, name):
        """
        @brief 删除TPD点位
        @param name: 点位名称
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        retry = True
        while retry:
            try:
                error = self.robot.SetTPDDelete(name)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def SetWebTPDStop(self):
        """
        @brief 停止Web TPD
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.SetWebTPDStop()
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 轨迹文件 ==========

    @log_call
    def LoadTrajectoryJ(self, name, ovl, opt=1):
        """
        @brief 加载关节轨迹
        @param name: 轨迹名称
        @param ovl: 速度比例
        @param opt: 选项
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        ovl = float(ovl)
        opt = int(opt)
        retry = True
        while retry:
            try:
                error = self.robot.LoadTrajectoryJ(name, ovl, opt)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LoadTrajectoryLA(self, name, mode, errorLim, type, precision, vamx, amax, jmax, flag):
        """
        @brief 加载线性轨迹
        @return 错误码 成功-0 失败-错误码
        """
        name = str(name)
        mode = int(mode)
        errorLim = float(errorLim)
        type = int(type)
        precision = float(precision)
        vamx = float(vamx)
        amax = float(amax)
        jmax = float(jmax)
        flag = int(flag)
        retry = True
        while retry:
            try:
                error = self.robot.LoadTrajectoryLA(name, mode, errorLim, type, precision, vamx, amax, jmax, flag)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def MoveTrajectoryJ(self):
        """
        @brief 执行关节轨迹
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.MoveTrajectoryJ()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def MoveTrajectoryLA(self):
        """
        @brief 执行线性轨迹
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.MoveTrajectoryLA()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def GetTrajectoryPointNum(self):
        """
        @brief 获取轨迹点数
        @return (错误码, 点数)
        """
        retry = True
        while retry:
            try:
                result = self.robot.GetTrajectoryPointNum()
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetTrajectoryStartPose(self, name):
        """
        @brief 获取轨迹起始姿态
        @param name: 轨迹名称
        @return (错误码, 位置)
        """
        name = str(name)
        retry = True
        while retry:
            try:
                result = self.robot.GetTrajectoryStartPose(name)
                retry = False
            except socket.error:
                retry = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def TrajectoryJUpLoad(self, filePath):
        """
        @brief 上传关节轨迹
        @param filePath: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        filePath = str(filePath)
        retry = True
        while retry:
            try:
                error = self.robot.TrajectoryJUpLoad(filePath)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def TrajectoryJDelete(self, fileName):
        """
        @brief 删除关节轨迹
        @param fileName: 文件名
        @return 错误码 成功-0 失败-错误码
        """
        fileName = str(fileName)
        retry = True
        while retry:
            try:
                error = self.robot.TrajectoryJDelete(fileName)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== 轨迹辅助 ==========

    @log_call
    def PointsOffsetEnable(self, flag, offset_pos):
        """
        @brief 点位偏移使能
        @param flag: 使能标志
        @param offset_pos: 偏移位置
        @return 错误码 成功-0 失败-错误码
        """
        flag = int(flag)
        offset_pos = list(map(float, offset_pos))
        retry = True
        while retry:
            try:
                error = self.robot.PointsOffsetEnable(flag, offset_pos)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def PointsOffsetDisable(self):
        """
        @brief 点位偏移禁用
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.PointsOffsetDisable()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def MoveStationary(self):
        """
        @brief 固定位置移动
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.MoveStationary()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def StopMove(self):
        """
        @brief 停止移动
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.StopMove()
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== IntersectLine ==========

    @log_call
    def MoveToIntersectLineStart(self, mainPoint, piecePoint, tool, wobj, vel, acc, ovl, oacc, moveType,
                                 mainExaxisPos=[[0.0]*4]*6):
        """
        @brief 移动到相交线开始
        @return 错误码 成功-0 失败-错误码
        """
        mainPoint = list(map(float, mainPoint))
        piecePoint = list(map(float, piecePoint))
        tool = int(tool)
        wobj = int(wobj)
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        oacc = float(oacc)
        moveType = int(moveType)
        mainExaxisPos = [list(map(float, ex)) for ex in mainExaxisPos]
        retry = True
        while retry:
            try:
                error = self.robot.MoveToIntersectLineStart(mainPoint, piecePoint, tool, wobj, vel, acc, ovl, oacc, moveType, mainExaxisPos)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def MoveIntersectLine(self, mainPoint, piecePoint, tool, wobj, vel, acc, ovl, oacc, moveDirection,
                         mainExaxisPos=[[0.0]*4]*6):
        """
        @brief 相交线运动
        @return 错误码 成功-0 失败-错误码
        """
        mainPoint = list(map(float, mainPoint))
        piecePoint = list(map(float, piecePoint))
        tool = int(tool)
        wobj = int(wobj)
        vel = float(vel)
        acc = float(acc)
        ovl = float(ovl)
        oacc = float(oacc)
        moveDirection = int(moveDirection)
        mainExaxisPos = [list(map(float, ex)) for ex in mainExaxisPos]
        retry = True
        while retry:
            try:
                error = self.robot.MoveIntersectLine(mainPoint, piecePoint, tool, wobj, vel, acc, ovl, oacc, moveDirection, mainExaxisPos)
                retry = False
            except socket.error:
                retry = True
        return error

    # ========== FIR ==========

    @log_call
    def PtpFIRPlanningStart(self, maxAcc, maxJek):
        """
        @brief PTP FIR规划开始
        @param maxAcc: 最大加速度
        @param maxJek: 最大加加速度
        @return 错误码 成功-0 失败-错误码
        """
        maxAcc = float(maxAcc)
        maxJek = float(maxJek)
        retry = True
        while retry:
            try:
                error = self.robot.PtpFIRPlanningStart(maxAcc, maxJek)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def PtpFIRPlanningEnd(self):
        """
        @brief PTP FIR规划结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.PtpFIRPlanningEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LinArcFIRPlanningStart(self, maxAccLin, maxAccDeg, maxJerkLin, maxJerkDeg):
        """
        @brief 线性弧焊FIR规划开始
        @return 错误码 成功-0 失败-错误码
        """
        maxAccLin = float(maxAccLin)
        maxAccDeg = float(maxAccDeg)
        maxJerkLin = float(maxJerkLin)
        maxJerkDeg = float(maxJerkDeg)
        retry = True
        while retry:
            try:
                error = self.robot.LinArcFIRPlanningStart(maxAccLin, maxAccDeg, maxJerkLin, maxJerkDeg)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def LinArcFIRPlanningEnd(self):
        """
        @brief 线性弧焊FIR规划结束
        @return 错误码 成功-0 失败-错误码
        """
        retry = True
        while retry:
            try:
                error = self.robot.LinArcFIRPlanningEnd()
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def AccSmoothStart(self, saveFlag):
        """
        @brief 加速度平滑开始
        @param saveFlag: 保存标志
        @return 错误码 成功-0 失败-错误码
        """
        saveFlag = int(saveFlag)
        retry = True
        while retry:
            try:
                error = self.robot.AccSmoothStart(saveFlag)
                retry = False
            except socket.error:
                retry = True
        return error

    @log_call
    def AccSmoothEnd(self, saveFlag):
        """
        @brief 加速度平滑结束
        @param saveFlag: 保存标志
        @return 错误码 成功-0 失败-错误码
        """
        saveFlag = int(saveFlag)
        retry = True
        while retry:
            try:
                error = self.robot.AccSmoothEnd(saveFlag)
                retry = False
            except socket.error:
                retry = True
        return error
