"""
akai_fr_xmlrpc - 法奥机器人 XML-RPC SDK

重构自 Robot.py，支持多脚本同时调用机械臂 SDK。

主要改进：
1. 实例变量替代类变量，避免多实例状态污染
2. 完善的资源清理（close 方法）
3. XML-RPC 调用添加超时保护
4. 支持上下文管理器
5. 可安装的包结构

使用示例:
    # 基本使用
    from akai_fr_xmlrpc import AkaiFrXmlRPC

    robot = AkaiFrXmlRPC("192.168.58.2")
    robot.MoveJ([0,0,0,0,0,0], 50, 0)
    robot.close()

    # 上下文管理器
    with AkaiFrXmlRPC("192.168.58.2") as robot:
        robot.MoveJ([0,0,0,0,0,0], 50, 0)

    # 多脚本同时使用
    # 脚本A: 负责控制
    # 脚本B: 负责采集可视化
"""

__version__ = "1.0.0"
__author__ = "akai"

from .connection import AkaiFrXmlRPC
from .errors import RobotError
from .state import RobotStatePkg, RobotState, ROBOT_AUX_STATE, EXT_AXIS_STATUS

from .fr_status import AkaiFrStatus

__all__ = [
    "AkaiFrXmlRPC",
    "RobotError",
    "RobotStatePkg",
    "RobotState",
    "ROBOT_AUX_STATE",
    "EXT_AXIS_STATUS",
    "AkaiFrStatus",
]
