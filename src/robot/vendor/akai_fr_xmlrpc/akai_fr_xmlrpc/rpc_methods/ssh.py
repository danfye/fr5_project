"""
网络/SSH相关 RPC 方法

包含:
- SSH: GetSSHKeygen, SetSSHScpCmd
- 智能工具: GetSmarttoolBtnState
- 从机: SlaveFileWrite, SlavePortErrCounterClear
"""

import socket
import time
from functools import wraps
from ..logging import log_call
from ..errors import RobotError


def ssh_method(func):
    """网络/SSH相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class SSHMethods:
    """网络/SSH相关方法 mixin"""

    # ========== SSH ==========

    @log_call
    def GetSSHKeygen(self):
        """
        @brief 获取SSH密钥
        @return (错误码, SSH密钥)
        """
        flag = True
        while flag:
            try:
                _error = self.robot.GetSSHKeygen()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, _error[1]
        else:
            return error, None

    @log_call
    def SetSSHScpCmd(self, mode, sshname, sship, usr_file_url, robot_file_url):
        """
        @brief 设置SSH SCP命令
        @param mode: 模式
        @param sshname: SSH名称
        @param sship: SSH IP
        @param usr_file_url: 用户文件URL
        @param robot_file_url: 机器人文件URL
        @return 错误码 成功-0 失败-错误码
        """
        mode = int(mode)
        sshname = str(sshname)
        sship = str(sship)
        usr_file_url = str(usr_file_url)
        robot_file_url = str(robot_file_url)
        flag = True
        while flag:
            try:
                error = self.robot.SetSSHScpCmd(mode, sshname, sship, usr_file_url, robot_file_url)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 从机 ==========

    @log_call
    def SlaveFileWrite(self, type, slaveID, fileName):
        """
        @brief 从机文件写入
        @param type: 类型
        @param slaveID: 从机ID
        @param fileName: 文件名
        @return 错误码 成功-0 失败-错误码
        """
        type = int(type)
        slaveID = int(slaveID)
        fileName = str(fileName)
        flag = True
        while flag:
            try:
                error = self.robot.SlaveFileWrite(type, slaveID, fileName)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SlavePortErrCounterClear(self, port):
        """
        @brief 清除从机端口错误计数器
        @param port: 端口
        @return 错误码 成功-0 失败-错误码
        """
        port = int(port)
        flag = True
        while flag:
            try:
                error = self.robot.SlavePortErrCounterClear(port)
                flag = False
            except socket.error:
                flag = True
        return error
