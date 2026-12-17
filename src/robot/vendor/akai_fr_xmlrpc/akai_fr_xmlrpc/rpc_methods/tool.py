"""
工具/TCP/工件相关 RPC 方法

包含:
- TCP状态: GetActualTCPCompositeSpeed, GetActualTCPSpeed, GetActualTCPPose
- 法兰位姿: GetActualToolFlangePose
- TCP/工件编号: GetActualTCPNum, GetActualWObjNum
- 工具坐标系: SetToolCoord, SetToolList, GetToolCoordWithID, GetCurToolCoord
- 外部工具坐标系: SetExToolCoord, GetExToolCoordWithID, GetCurExToolCoord
- 扩展轴坐标系: SetExAxisCoord, GetExAxisCoordWithID, GetCurExAxisCoord
- TCP标定: SetToolPoint, ComputeTool, SetTcp4RefPoint, ComputeTcp4, ComputeToolCoordWithPoints
- TCP计算: ComputeExTCF, TCPComputeRPY, TCPComputeXYZ, TCPRecordFlangePosStart/End, TCPGetRecordFlangePos
"""

import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def tool_method(func):
    """工具/TCP相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class ToolMethods:
    """工具/TCP/工件相关方法 mixin"""

    # ========== TCP状态 ==========

    @log_call
    def GetActualTCPCompositeSpeed(self, flag=1):
        """
        @brief 获取TCP合成速度
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, 速度值)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.actual_TCP_CmpSpeed[0], self.robot_state_pkg.actual_TCP_CmpSpeed[1]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualTCPCompositeSpeed(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None


    @log_call
    def GetActualTCPSpeed(self, flag=1):
        """
        @brief 获取TCP各轴速度
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [vx, vy, vz, vrx, vry, vrz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.actual_TCP_Speed[0], self.robot_state_pkg.actual_TCP_Speed[1],
                       self.robot_state_pkg.actual_TCP_Speed[2], self.robot_state_pkg.actual_TCP_Speed[3],
                       self.robot_state_pkg.actual_TCP_Speed[4], self.robot_state_pkg.actual_TCP_Speed[5]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualTCPSpeed(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetActualTCPPose(self, flag=1):
        """
        @brief 获取TCP位姿
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [x, y, z, rx, ry, rz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.tl_cur_pos[0], self.robot_state_pkg.tl_cur_pos[1],
                       self.robot_state_pkg.tl_cur_pos[2], self.robot_state_pkg.tl_cur_pos[3],
                       self.robot_state_pkg.tl_cur_pos[4], self.robot_state_pkg.tl_cur_pos[5]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualTCPPose(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetActualToolFlangePose(self, flag=1):
        """
        @brief 获取工具法兰位姿
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [x, y, z, rx, ry, rz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.flange_cur_pos[0], self.robot_state_pkg.flange_cur_pos[1],
                       self.robot_state_pkg.flange_cur_pos[2], self.robot_state_pkg.flange_cur_pos[3],
                       self.robot_state_pkg.flange_cur_pos[4], self.robot_state_pkg.flange_cur_pos[5]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualToolFlangePose(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetActualTCPNum(self, flag=1):
        """
        @brief 获取当前TCP编号
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, TCP编号)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.tool
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualTCPNum(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1] if result[0] == 0 else None

    @log_call
    def GetActualWObjNum(self, flag=1):
        """
        @brief 获取当前工件编号
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, 工件编号)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, self.robot_state_pkg.user
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetActualWObjNum(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1] if result[0] == 0 else None

    # ========== Target TCP状态 ==========

    @log_call
    def GetTargetTCPCompositeSpeed(self, flag=1):
        """
        @brief 获取TCP合成指令速度
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, 速度值)
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.target_TCP_CmpSpeed[0], self.robot_state_pkg.target_TCP_CmpSpeed[1]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetTargetTCPCompositeSpeed(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetTargetTCPSpeed(self, flag=1):
        """
        @brief 获取TCP指令速度
        @param flag: 0-所有轴 1-机器人轴
        @return (错误码, [vx, vy, vz, vrx, vry, vrz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.target_TCP_Speed[0], self.robot_state_pkg.target_TCP_Speed[1],
                       self.robot_state_pkg.target_TCP_Speed[2], self.robot_state_pkg.target_TCP_Speed[3],
                       self.robot_state_pkg.target_TCP_Speed[4], self.robot_state_pkg.target_TCP_Speed[5]]
        else:
            # 降级到 RPC 调用
            retry_flag = True
            flag = int(flag)
            while retry_flag:
                try:
                    result = self.robot.GetTargetTCPSpeed(flag)
                    retry_flag = False
                except socket.error:
                    retry_flag = True

            return result[0], result[1:] if result[0] == 0 else None


    # ========== 工具坐标系 ==========

    @log_call
    def SetToolCoord(self, id, t_coord, type, install, toolID, loadNum):
        """
        @brief 设置工具坐标系
        @param id: 坐标系编号，范围 [1~15]
        @param t_coord: [x,y,z,rx,ry,rz] 工具中心点相对末端法兰中心位姿，单位 [mm][°]
        @param type: 0-工具坐标系 1-传感器坐标系
        @param install: 安装位置 0-机器人末端 1-机器人外部
        @param toolID: 工具ID
        @param loadNum: 负载编号
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        t_coord = list(map(float, t_coord))
        type = int(type)
        install = int(install)
        toolID = int(toolID)
        loadNum = int(loadNum)

        flag = True
        while flag:
            try:
                error = self.robot.SetToolCoord(id, t_coord, type, install, toolID, loadNum)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetToolList(self, id, t_coord, type, install, loadNum):
        """
        @brief 设置工具坐标系列表
        @param id: 坐标系编号，范围 [1~15]
        @param t_coord: [x,y,z,rx,ry,rz] 工具中心点相对末端法兰中心位姿
        @param type: 0-工具坐标系 1-传感器坐标系
        @param install: 安装位置 0-机器人末端 1-机器人外部
        @param loadNum: 负载编号
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        t_coord = list(map(float, t_coord))
        type = int(type)
        install = int(install)
        loadNum = int(loadNum)

        flag = True
        while flag:
            try:
                error = self.robot.SetToolList(id, t_coord, type, install, loadNum)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetToolCoordWithID(self, id):
        """
        @brief 获取指定工具坐标系
        @param id: 坐标系编号
        @return (错误码, 工具坐标系数据)
        """
        id = int(id)
        flag = True
        while flag:
            try:
                result = self.robot.GetToolCoordWithID(id)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetCurToolCoord(self):
        """
        @brief 获取当前工具坐标系
        @return (错误码, [x, y, z, rx, ry, rz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.toolCoord[0], self.robot_state_pkg.toolCoord[1],
                       self.robot_state_pkg.toolCoord[2], self.robot_state_pkg.toolCoord[3],
                       self.robot_state_pkg.toolCoord[4], self.robot_state_pkg.toolCoord[5]]
        else:
            raise RobotError(
                f"此函数 GetCurToolCoord 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    # ========== 外部工具坐标系 ==========

    @log_call
    def SetExToolCoord(self, id, etcp, etool):
        """
        @brief 设置外部工具坐标系
        @param id: 坐标系编号，范围 [0~14]
        @param etcp: [x,y,z,rx,ry,zx] 外部工具坐标系，单位 [mm][°]
        @param etool: [x,y,z,rx,ry,zx] 末端工具坐标系，单位 [mm][°]
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        etcp = list(map(float, etcp))
        etool = list(map(float, etool))

        flag = True
        while flag:
            try:
                error = self.robot.SetExToolCoord(id, etcp, etool)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetExToolCoordWithID(self, id):
        """
        @brief 获取指定外部工具坐标系
        @param id: 坐标系编号
        @return (错误码, 外部工具坐标系数据)
        """
        id = int(id)
        flag = True
        while flag:
            try:
                result = self.robot.GetExToolCoordWithID(id)
                flag = False
            except socket.error:
                flag = True
        return result[0], result[1:] if result[0] == 0 else None

    @log_call
    def GetCurExToolCoord(self):
        """
        @brief 获取当前外部工具坐标系
        @return (错误码, [x, y, z, rx, ry, rz])
        """
        # ========== 缓冲区过期检查 ==========
        is_expired = True
        if self.enable_robot_state_socket:
            is_expired = self.CheckRobotStateIsExpired()

        if self.enable_robot_state_socket and not is_expired:
            # 从 UDP 状态缓存读取，与 Robot.py 行为一致
            return 0, [self.robot_state_pkg.extoolCoord[0], self.robot_state_pkg.extoolCoord[1],
                       self.robot_state_pkg.extoolCoord[2], self.robot_state_pkg.extoolCoord[3],
                       self.robot_state_pkg.extoolCoord[4], self.robot_state_pkg.extoolCoord[5]]
        else:
            raise RobotError(
                f"此函数 GetCurExToolCoord 依赖 UDP 状态缓存，"
                "当前 UDP 状态信息更新线程未启用或缓冲区已过期。"
                "如需使用此 API，请在 AkaiFrXmlRPC 初始化时设置 enable_robot_state_socket=True"
            )

    # ========== TCP标定 ==========

    @log_call
    def SetToolPoint(self, point_num):
        """
        @brief 设置工具参考点-六点法
        @param point_num: 点编号,范围[1~6]
        @return 错误码 成功-0 失败-错误码
        """
        point_num = int(point_num)
        flag = True
        while flag:
            try:
                error = self.robot.SetToolPoint(point_num)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ComputeTool(self):
        """
        @brief 计算工具坐标系-六点法
        @return (错误码, tcp_pose) tcp_pose=[x,y,z,rx,ry,rz] 工具坐标系
        """
        flag = True
        while flag:
            try:
                _error = self.robot.ComputeTool()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        else:
            return error, None

    @log_call
    def SetTcp4RefPoint(self, point_num):
        """
        @brief 设置工具参考点-四点法
        @param point_num: 点编号,范围[1~4]
        @return 错误码 成功-0 失败-错误码
        """
        point_num = int(point_num)
        flag = True
        while flag:
            try:
                error = self.robot.SetTcp4RefPoint(point_num)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def ComputeTcp4(self):
        """
        @brief 计算工具坐标系-四点法
        @return (错误码, tcp_pose) tcp_pose=[x,y,z,rx,ry,rz] 工具坐标系
        """
        flag = True
        while flag:
            try:
                _error = self.robot.ComputeTcp4()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        else:
            return error, None

    @log_call
    def ComputeToolCoordWithPoints(self, method, pos):
        """
        @brief 根据点位信息计算工具坐标系
        @param method: 计算方法 0-四点法 1-六点法
        @param pos: 关节位置组，四点法时数组长度为4个，六点法时数组长度为6个
        @return (错误码, tcp_offset) tcp_offset=[x,y,z,rx,ry,rz] 工具坐标系
        """
        method = int(method)
        param = {}
        param[0] = pos[0]
        param[1] = pos[1]
        param[2] = pos[2]
        param[3] = pos[3]

        if method == 0:  # 四点法
            param[4] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
            param[5] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        else:  # 六点法
            param[4] = pos[4]
            param[5] = pos[5]

        flag = True
        while flag:
            try:
                _error = self.robot.ComputeToolCoordWithPoints(method, param[0], param[1], param[2], param[3], param[4], param[5])
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        return error, None

    # ========== TCP计算 ==========

    @log_call
    def ComputeExTCF(self):
        """
        @brief 计算外部工具坐标系
        @return (错误码, tcp_offset) tcp_offset=[x,y,z,rx,ry,rz] 外部工具TCP
        """
        flag = True
        while flag:
            try:
                _error = self.robot.ComputeExTCF()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, [_error[1], _error[2], _error[3], _error[4], _error[5], _error[6]]
        else:
            return error, None

    @log_call
    def TCPComputeRPY(self, Btool, Etool, sensor, radius, dz):
        """
        @brief 光电传感器TCP标定-计算RPY
        @param Btool: 基工具
        @param Etool: 末端工具
        @param sensor: 传感器
        @param radius: 半径
        @param dz: Z偏移
        @return (错误码, [rx, ry, rz])
        """
        Btool = list(map(float, Btool))
        Etool = list(map(float, Etool))
        sensor = list(map(float, sensor))
        radius = float(radius)
        dz = float(dz)
        flag = True
        while flag:
            try:
                _error = self.robot.TCPComputeRPY([Btool[0],Btool[1],Btool[2],Btool[3],Btool[4],Btool[5],
                                                   Etool[0],Etool[1],Etool[2],Etool[3],Etool[4],Etool[5],
                                                   sensor[0],sensor[1],sensor[2],sensor[3],sensor[4],sensor[5],
                                                   radius,dz,0.0,0.0,0.0,0.0])
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, [float(_error[1]), float(_error[2]), float(_error[3])]
        return error, None

    @log_call
    def TCPComputeXYZ(self, select, originDirection, pos1, pos2, pos3, pos4):
        """
        @brief 光电传感器TCP标定-计算XYZ
        @param select: 0-计算工具TCP；1-计算传感器原点；2-计算传感器姿态
        @param originDirection: 0-X方向；1-Y方向；2-Z方向
        @param pos1-pos4: 机器人笛卡尔位置1-4
        @return (错误码, [x, y, z])
        """
        select = int(select)
        originDirection = float(originDirection)
        pos1 = list(map(float, pos1))
        pos2 = list(map(float, pos2))
        pos3 = list(map(float, pos3))
        pos4 = list(map(float, pos4))
        flag = True
        while flag:
            try:
                _error = self.robot.TCPComputeXYZ([select, originDirection,
                                                   pos1[0],pos1[1],pos1[2],
                                                   pos2[0],pos2[1],pos2[2],
                                                   pos3[0],pos3[1],pos3[2],
                                                   pos4[0],pos4[1],pos4[2]])
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, [float(_error[1]), float(_error[2]), float(_error[3])]
        return error, None

    @log_call
    def TCPRecordFlangePosStart(self):
        """
        @brief 光电传感器TCP标定-开始记录末端法兰中心位置
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.TCPRecordFlangePosStart()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def TCPRecordFlangePosEnd(self):
        """
        @brief 光电传感器TCP标定-停止记录末端法兰中心位置
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.TCPRecordFlangePosEnd()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def TCPGetRecordFlangePos(self):
        """
        @brief 光电传感器TCP标定-获取末端工具中心点位置
        @return (错误码, [x, y, z])
        """
        flag = True
        while flag:
            try:
                _error = self.robot.TCPGetRecordFlangePos()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if error == 0:
            return error, [float(_error[1]), float(_error[2]), float(_error[3])]
        return error, None
