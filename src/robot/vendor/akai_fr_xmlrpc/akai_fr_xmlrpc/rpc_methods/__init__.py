"""
RPC 方法包

按功能分组的所有 RPC 调用方法

分组:
- motion: 运动相关 (MoveJ, MoveL, MoveC, JOG, ServoJ 等)
- load: 负载相关 (SetToolPayload, GetTargetPayload 等)
- io: IO相关 (DI, DO, AI, AO, FieldBus, GetToolDI, WaitToolDI 等)
- system: 系统相关 (GetSDKVersion, GetControllerIP, GetSysVarValue 等)
- force: 力控相关 (ForceControl, ImpedanceControl 等)
- welding: 焊接相关 (LaserTracking, Welding 等)
- ext_axis: 扩展轴相关 (ExtAxisMove, Servo, Conveyor, Positionor 等)
- gripper: 夹爪与工具相关 (Gripper, Sucker, LED 等)
- trajectory: 轨迹相关 (Spline, NewSpline, Weave 等)
- ik: 运动学相关 (GetForwardKin, GetInverseKin 等)
- collision_detect: 碰撞检测与奇异点保护
- joint: 关节相关 (GetActualJointPosDegree, GetJointTorques 等)
- tool: 工具/TCP相关 (GetActualTCPPose, SetToolCoord, TCP标定 等)
- wobj: 工件坐标系相关 (SetUserCoord, ComputeWObjCoord 等)
- lua: Lua脚本相关 (LuaDownLoad, LoadCtrlOpenLUA 等)
- focus: 对焦/激光相关 (FocusStart, ComputeFocusCalib 等)
- logger: 日志相关 (LoggerInit, RbLogDownload 等)
- file: 文件/数据相关 (LoadDefaultProgConfig, DataPackageDownload 等)
- ssh: 网络/SSH相关 (GetSSHKeygen, GetSmarttoolBtnState 等)
- axle: 轴/传感器相关 (AxleSensorActivate, AxleSensorConfig 等)
"""

from .motion import MotionMethods
from .load import LoadMethods
from .io import IoMethods
from .system import SystemMethods
from .force import ForceMethods
from .welding import WeldingMethods
from .ext_axis import ExtAxisMethods
from .gripper import GripperMethods
from .trajectory import TrajectoryMethods
from .ik import IKMethods
from .collision_detect import CollisionDetectMethods
from .joint import JointMethods
from .tool import ToolMethods
from .wobj import WObjMethods
from .lua import LuaMethods
from .focus import FocusMethods
from .logger import LoggerMethods
from .file import FileMethods
from .ssh import SSHMethods
from .axle import AxleMethods

__all__ = [
    "MotionMethods",
    "LoadMethods",
    "IoMethods",
    "SystemMethods",
    "ForceMethods",
    "WeldingMethods",
    "ExtAxisMethods",
    "GripperMethods",
    "TrajectoryMethods",
    "IKMethods",
    "CollisionDetectMethods",
    "JointMethods",
    "ToolMethods",
    "WObjMethods",
    "LuaMethods",
    "FocusMethods",
    "LoggerMethods",
    "FileMethods",
    "SSHMethods",
    "AxleMethods",
]
