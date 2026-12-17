"""
日志相关 RPC 方法

包含:
- 日志控制: LoggerInit, SetLoggerLevel, RbLogDownload
"""
import socket

import time
from functools import wraps
from ..logging import log_call


def logger_method(func):
    """日志相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class LoggerMethods:
    """日志相关方法 mixin"""

    # ========== 日志控制 ==========

    @log_call
    def LoggerInit(self, logLevel, logPath):
        """
        @brief 初始化日志
        @param logLevel: 日志级别
        @param logPath: 日志路径
        @return 错误码 成功-0 失败-错误码
        """
        logLevel = int(logLevel)
        logPath = str(logPath)
        flag = True
        while flag:
            try:
                error = self.robot.LoggerInit(logLevel, logPath)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetLoggerLevel(self, level):
        """
        @brief 设置日志级别
        @param level: 日志级别
        @return 错误码 成功-0 失败-错误码
        """
        level = int(level)
        flag = True
        while flag:
            try:
                error = self.robot.SetLoggerLevel(level)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def RbLogDownload(self, fileName, savePath):
        """
        @brief 下载机器人日志
        @param fileName: 文件名
        @param savePath: 保存路径
        @return 错误码 成功-0 失败-错误码
        """
        fileName = str(fileName)
        savePath = str(savePath)
        flag = True
        while flag:
            try:
                error = self.robot.RbLogDownload(fileName, savePath)
                flag = False
            except socket.error:
                flag = True
        return error
