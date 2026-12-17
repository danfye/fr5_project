"""
文件/数据相关 RPC 方法

包含:
- 配置文件: LoadDefaultProgConfig
- 辨识: LoadIdentifyDynFilterInit, LoadIdentifyDynVarInit, LoadIdentifyGetResult, LoadIdentifyMain
- 数据下载: DataPackageDownload, AllDataSourceDownload
"""

import socket
import time
from functools import wraps
from ..logging import log_call


def file_method(func):
    """文件/数据相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class FileMethods:
    """文件/数据相关方法 mixin"""

    # ========== 配置文件 ==========

    @log_call
    def LoadDefaultProgConfig(self, flag, program_name):
        """
        @brief 加载默认程序配置
        @param flag: 标志
        @param program_name: 程序名称
        @return 错误码 成功-0 失败-错误码
        """
        flag = int(flag)
        program_name = str(program_name)
        flag_tmp = True
        while flag_tmp:
            try:
                error = self.robot.LoadDefaultProgConfig(flag, program_name)
                flag_tmp = False
            except socket.error:
                flag_tmp = True
        return error

    # ========== 辨识 ==========

    @log_call
    def LoadIdentifyDynFilterInit(self):
        """
        @brief 加载辨识动力学滤波器初始化
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.LoadIdentifyDynFilterInit()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def LoadIdentifyDynVarInit(self):
        """
        @brief 加载辨识动力学变量初始化
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.LoadIdentifyDynVarInit()
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def LoadIdentifyGetResult(self):
        """
        @brief 获取辨识结果
        @return (错误码, 辨识结果)
        """
        flag = True
        while flag:
            try:
                _error = self.robot.LoadIdentifyGetResult()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, _error[1:]
        else:
            return error, None

    @log_call
    def LoadIdentifyMain(self):
        """
        @brief 辨识主程序
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.LoadIdentifyMain()
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 数据下载 ==========

    @log_call
    def DataPackageDownload(self, savePath):
        """
        @brief 数据包下载
        @param savePath: 保存路径
        @return 错误码 成功-0 失败-错误码
        """
        savePath = str(savePath)
        flag = True
        while flag:
            try:
                error = self.robot.DataPackageDownloadPrepare()
                if error == 0:
                    try:
                        error = self.robot.DataPackageDownload(savePath)
                    except socket.error:
                        error = -1
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AllDataSourceDownload(self, savePath):
        """
        @brief 所有数据源下载
        @param savePath: 保存路径
        @return 错误码 成功-0 失败-错误码
        """
        savePath = str(savePath)
        flag = True
        while flag:
            try:
                error = self.robot.AllDataSourceDownloadPrepare()
                if error == 0:
                    try:
                        error = self.robot.AllDataSourceDownload(savePath)
                    except socket.error:
                        error = -1
                flag = False
            except socket.error:
                flag = True
        return error
