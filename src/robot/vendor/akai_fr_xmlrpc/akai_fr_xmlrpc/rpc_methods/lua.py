"""
Lua脚本相关 RPC 方法

包含:
- Lua文件操作: LuaDownLoad, LuaUpload, LuaDelete, GetLuaList
- 控制器Lua: LoadCtrlOpenLUA, UnloadCtrlOpenLUA, GetCtrlOpenLUAName, SetCtrlOpenLUAName, SetCtrlOpenLuaErrCode
- 扩展轴Lua: AxleLuaUpload
- 开放Lua: OpenLuaUpload, OpenLuaDownload, OpenLuaDelete, AllOpenLuaDelete
"""

import socket
import os
import time
from functools import wraps
from ..logging import log_call


def lua_method(func):
    """Lua相关方法的装饰器"""
    @wraps(func)
    def wrapper(self, *args, **kwargs):
        while self.reconnect_flag:
            time.sleep(0.1)
        return func(self, *args, **kwargs)
    return wrapper


class LuaMethods:
    """Lua脚本相关方法 mixin"""

    # ========== Lua文件操作 ==========

    @log_call
    def LuaDownLoad(self, fileName, savePath):
        """
        @brief 下载Lua文件
        @param fileName: 文件名
        @param savePath: 保存路径
        @return 错误码 成功-0 失败-错误码
        """
        fileName = str(fileName)
        savePath = str(savePath)
        flag = True
        while flag:
            try:
                error = self.__FileDownLoad(0, fileName, savePath)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def LuaUpload(self, filePath):
        """
        @brief 上传Lua文件
        @param filePath: 上传文件的全路径名
        @return 错误码 成功-0 失败-错误码
        """
        filePath = str(filePath)
        flag = True
        while flag:
            try:
                error = self.__FileUpLoad(0, filePath)
                if error == 0:
                    file_name = os.path.basename(filePath)
                    _error = self.robot.LuaUpLoadUpdate(file_name)
                    tmp_error = _error[0]
                    if tmp_error == 0:
                        return tmp_error
                    else:
                        return tmp_error, _error[1]
                else:
                    return error
            except socket.error:
                flag = True

    @log_call
    def LuaDelete(self, fileName):
        """
        @brief 删除Lua文件
        @param fileName: 要删除的lua文件名
        @return 错误码 成功-0 失败-错误码
        """
        fileName = str(fileName)
        flag = True
        while flag:
            try:
                error = self.__FileDelete(0, fileName)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def GetLuaList(self):
        """
        @brief 获取当前所有lua文件名称
        @return (错误码, lua_num, luaNames) luaNames为文件名列表
        """
        flag = True
        while flag:
            try:
                _error = self.robot.GetLuaList()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            lua_num = _error[1]
            lua_name = _error[2].split(';')
            return error, lua_num, lua_name
        else:
            return error, None, None

    # ========== 控制器Lua ==========

    @log_call
    def GetCtrlOpenLUAName(self):
        """
        @brief 获取控制器开放Lua名称
        @return (错误码, 名称)
        """
        flag = True
        while flag:
            try:
                _error = self.robot.GetCtrlOpenLUAName()
                flag = False
            except socket.error:
                flag = True
        error = _error[0]
        if _error[0] == 0:
            return error, _error[1]
        else:
            return error, None

    @log_call
    def LoadCtrlOpenLUA(self, id):
        """
        @brief 加载控制器开放Lua
        @param id: Lua ID
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        flag = True
        while flag:
            try:
                error = self.robot.LoadCtrlOpenLUA(id)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def UnloadCtrlOpenLUA(self, id):
        """
        @brief 卸载控制器开放Lua
        @param id: Lua ID
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        flag = True
        while flag:
            try:
                error = self.robot.UnloadCtrlOpenLUA(id)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetCtrlOpenLUAName(self, id, name):
        """
        @brief 设置控制器开放Lua名称
        @param id: Lua ID
        @param name: 名称
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        name = str(name)
        flag = True
        while flag:
            try:
                error = self.robot.SetCtrlOpenLUAName(id, name)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def SetCtrlOpenLuaErrCode(self, id):
        """
        @brief 设置控制器开放Lua错误码
        @param id: Lua ID
        @return 错误码 成功-0 失败-错误码
        """
        id = int(id)
        flag = True
        while flag:
            try:
                error = self.robot.SetCtrlOpenLuaErrCode(id)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 扩展轴Lua ==========

    @log_call
    def AxleLuaUpload(self, filePath):
        """
        @brief 扩展轴Lua上传
        @param filePath: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        filePath = str(filePath)
        flag = True
        while flag:
            try:
                error = self.robot.AxleLuaUpload(filePath)
                flag = False
            except socket.error:
                flag = True
        return error

    # ========== 开放Lua ==========

    @log_call
    def OpenLuaUpload(self, filePath):
        """
        @brief 开放Lua上传
        @param filePath: 文件路径
        @return 错误码 成功-0 失败-错误码
        """
        filePath = str(filePath)
        flag = True
        while flag:
            try:
                error = self.robot.OpenLuaUpload(filePath)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def OpenLuaDownload(self, fileName, savePath):
        """
        @brief 开放Lua下载
        @param fileName: 文件名
        @param savePath: 保存路径
        @return 错误码 成功-0 失败-错误码
        """
        fileName = str(fileName)
        savePath = str(savePath)
        flag = True
        while flag:
            try:
                error = self.robot.OpenLuaDownload(fileName, savePath)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def OpenLuaDelete(self, fileName):
        """
        @brief 开放Lua删除
        @param fileName: 文件名
        @return 错误码 成功-0 失败-错误码
        """
        fileName = str(fileName)
        flag = True
        while flag:
            try:
                error = self.robot.OpenLuaDelete(fileName)
                flag = False
            except socket.error:
                flag = True
        return error

    @log_call
    def AllOpenLuaDelete(self):
        """
        @brief 删除所有开放Lua
        @return 错误码 成功-0 失败-错误码
        """
        flag = True
        while flag:
            try:
                error = self.robot.AllOpenLuaDelete()
                flag = False
            except socket.error:
                flag = True
        return error
