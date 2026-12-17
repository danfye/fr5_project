"""
错误码定义

定义法奥机器人 SDK 中使用的所有错误码
"""


class RobotError(Exception):
    """机器人错误码异常"""

    # 错误码常量
    ERR_SUCCESS = 0                    # 成功
    ERR_OTHER = -1                      # 其他错误
    ERR_SOCKET_COM_FAILED = -2          # socket 通信失败
    ERR_NOT_FOUND_LUA_FILE = -5         # LUA 文件不存在
    ERR_POINTTABLE_NOTFOUND = -7        # 点表文件不存在
    ERR_RPC_ERROR = -4                  # RPC 错误
    ERROR_RECONN = -8                   # 重连错误

    # 文件相关错误
    ERR_SOCKET_RECV_FAILED = -16        # socket 接收失败
    ERR_SOCKET_SEND_FAILED = -15        # socket 发送失败
    ERR_FILE_OPEN_FAILED = -14           # 文件打开失败
    ERR_FILE_TOO_LARGE = -13            # 文件大小超限
    ERR_UPLOAD_FILE_ERROR = -12         # 上传文件异常
    ERR_FILE_NAME = -11                 # 文件名称异常
    ERR_DOWN_LOAD_FILE_WRITE_FAILED = -10  # 下载文件写入失败
    ERR_DOWN_LOAD_FILE_CHECK_FAILED = -9   # 文件下载校验失败
    ERR_DOWN_LOAD_FILE_FAILED = -8      # 文件下载失败
    ERR_UPLOAD_FILE_NOT_FOUND = -7      # 上传文件不存在
    ERR_SAVE_FILE_PATH_NOT_FOUND = -6   # 保存文件路径不存在

    # 参数错误
    ERR_PARAM_VALUE = 4                 # 参数值不在合理范围内

    # TCP状态缓存相关错误
    ERR_TCP_STATE_DISABLED = -100      # TCP状态缓存未启用，需要enable_robot_state_socket=True

    def __init__(self, message=None, code=None):
        """
        初始化 RobotError

        Args:
            message: 错误消息（可选）
            code: 错误码（可选）
        """
        if message is not None:
            super().__init__(message)
            self.message = message
        elif code is not None:
            super().__init__(self.get_message(code))
            self.message = self.get_message(code)
            self.code = code
        else:
            super().__init__()
            self.message = None

    def __str__(self):
        if self.message:
            return self.message
        return super().__str__()

    @classmethod
    def is_error(cls, code: int) -> bool:
        """判断是否为错误码"""
        return code != cls.ERR_SUCCESS

    @classmethod
    def get_message(cls, code: int) -> str:
        """获取错误码对应的消息"""
        messages = {
            cls.ERR_SUCCESS: "成功",
            cls.ERR_OTHER: "其他错误",
            cls.ERR_SOCKET_COM_FAILED: "Socket 通信失败",
            cls.ERR_NOT_FOUND_LUA_FILE: "LUA 文件不存在",
            cls.ERR_POINTTABLE_NOTFOUND: "点表文件不存在",
            cls.ERR_RPC_ERROR: "RPC 错误",
            cls.ERROR_RECONN: "重连错误",
            cls.ERR_SOCKET_RECV_FAILED: "Socket 接收失败",
            cls.ERR_SOCKET_SEND_FAILED: "Socket 发送失败",
            cls.ERR_FILE_OPEN_FAILED: "文件打开失败",
            cls.ERR_FILE_TOO_LARGE: "文件大小超限",
            cls.ERR_UPLOAD_FILE_ERROR: "上传文件异常",
            cls.ERR_FILE_NAME: "文件名称异常",
            cls.ERR_DOWN_LOAD_FILE_WRITE_FAILED: "下载文件写入失败",
            cls.ERR_DOWN_LOAD_FILE_CHECK_FAILED: "文件下载校验失败",
            cls.ERR_DOWN_LOAD_FILE_FAILED: "文件下载失败",
            cls.ERR_UPLOAD_FILE_NOT_FOUND: "上传文件不存在",
            cls.ERR_SAVE_FILE_PATH_NOT_FOUND: "保存文件路径不存在",
            cls.ERR_PARAM_VALUE: "参数值不在合理范围内",
            cls.ERR_TCP_STATE_DISABLED: "TCP状态缓存未启用，需要enable_robot_state_socket=True",
        }
        return messages.get(code, f"未知错误码: {code}")
