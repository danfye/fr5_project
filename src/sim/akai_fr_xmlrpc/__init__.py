"""Import shim for theory-only calculations when the robot SDK is unavailable.

The real vendor package is never replaced: if it is installed, import it first.
Every class exported here raises as soon as real robot communication is attempted.
"""


class _RobotUnavailable:
    def __init__(self, *args, **kwargs):
        raise RuntimeError(
            "akai_fr_xmlrpc 机械臂 SDK 未安装；当前仅支持理论计算和虚拟仿真。"
        )


class AkaiFrXmlRPC(_RobotUnavailable):
    pass


class AkaiFrStatus(_RobotUnavailable):
    pass
