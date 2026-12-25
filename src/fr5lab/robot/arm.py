"""Commands to the FR5 over XMLRPC, checked against the 20004 state.

The vendor SDK sends the commands only (``enable_robot_state_socket=False``); the state
comes from :class:`fr5lab.robot.state.StateReader`.
"""
from __future__ import annotations

import time
from typing import Callable, List, Optional, Sequence, Tuple

from fr5lab.robot import config
from fr5lab.robot.state import StateFrame, StateReader

# SDK error 14: the controller refused the call (SDK 与课程要点 section 8.3).
ERROR_REFUSED = 14

ROBOT_STATES = {1: "停止", 2: "运行", 3: "暂停", 4: "拖动"}
PROGRAM_STATES = {1: "停止", 2: "运行", 3: "暂停"}
ROBOT_MODES = {0: "自动", 1: "手动"}

# A state frame older than this is not taken as the current state.
FRESH_FRAME_S = 0.1
START_POSE_TOLERANCE_DEG = config.START_POSE_TOLERANCE_DEG
# The two blocking reasons that enabling and switching to auto mode clear.
NOT_ENABLED = "机械臂未使能"
NOT_AUTO = "机械臂不在自动模式"
SDK_PATCH = 2      # connection.FR5_PATCH of the copy in src/robot/vendor
WRONG_SDK = "已安装的 akai_fr_xmlrpc 不是仓库内打过补丁的版本，请运行 scripts/install_robot_sdk.sh 重新安装"


def sdk_problem() -> Optional[str]:
    """Why the installed vendor SDK must not move the arm: a copy without the FR5 patches may send a MoveJ twice,
    an older one may wait for its reply longer than it was told to."""
    try:
        from akai_fr_xmlrpc import connection
    except ImportError:
        return WRONG_SDK
    return None if getattr(connection, "FR5_PATCH", 0) >= SDK_PATCH else WRONG_SDK


def connect(ip: Optional[str] = None):
    """XMLRPC client of the vendor SDK without its own 20004 connection."""
    from akai_fr_xmlrpc import AkaiFrXmlRPC

    client = AkaiFrXmlRPC(ip=ip or config.robot_ip(), enable_robot_state_socket=False)
    if getattr(client, "sock_cli_state", None) is not None:
        # An SDK without the FR5 vendor patch opens 20004 anyway and never reads it.
        client.CloseRPC()
        raise RuntimeError(WRONG_SDK)
    return client


def check(result, label: str):
    """Raise unless the SDK call returned error code 0; return the payload of (code, value) results."""
    code = result[0] if isinstance(result, (list, tuple)) else result
    if code != 0:
        raise RuntimeError(f"{label} 失败，错误码 {code}")
    return result[1] if isinstance(result, (list, tuple)) and len(result) > 1 else None


def describe(frame: StateFrame) -> str:
    """One line with the state the preflight checks look at."""
    pkg = frame.pkg
    stamp = frame.controller_time.strftime("%H:%M:%S.%f")[:-3]
    joints = ", ".join(f"{value:.3f}" for value in pkg.jt_cur_pos)
    return (
        f"控制器时间 {stamp}"
        f" | 程序 {PROGRAM_STATES.get(pkg.program_state, pkg.program_state)}"
        f" | 运动 {ROBOT_STATES.get(pkg.robot_state, pkg.robot_state)}"
        f" | 模式 {ROBOT_MODES.get(pkg.robot_mode, pkg.robot_mode)}"
        f" | 使能 {pkg.rbtEnableState} | 故障 ({pkg.main_code},{pkg.sub_code})"
        f" | 急停 {pkg.EmergencyStop} | 碰撞 {pkg.collisionState}"
        f" | 安全停止 ({pkg.safety_stop0_state},{pkg.safety_stop1_state}) | 队列 {pkg.mc_queue_len}"
        f" | 工具 {pkg.tool} | ServoJ 计数 {pkg.servoJCmdNum} | 关节 [{joints}]"
    )


def blocking_reasons(frame: StateFrame) -> List[str]:
    """Why the controller would refuse external motion commands now (empty when ready)."""
    pkg = frame.pkg
    reasons = []
    if pkg.program_state in (2, 3, 4):
        reasons.append(f"程序不是停止状态(program_state={pkg.program_state})")
    if pkg.robot_state in (2, 3, 4):
        reasons.append(f"机械臂不是停止状态(robot_state={pkg.robot_state})")
    if pkg.main_code or pkg.sub_code:
        reasons.append(f"控制器有主/子故障码({pkg.main_code},{pkg.sub_code})")
    if pkg.EmergencyStop:
        reasons.append("急停被按下")
    if pkg.collisionState:
        reasons.append("碰撞检测被触发")
    if pkg.safety_stop0_state or pkg.safety_stop1_state:
        reasons.append(f"安全停止有效({pkg.safety_stop0_state},{pkg.safety_stop1_state})")
    if pkg.mc_queue_len > 0:
        reasons.append(f"运动队列未清空(queue={pkg.mc_queue_len})")
    if pkg.rbtEnableState == 0:
        reasons.append(NOT_ENABLED)
    if pkg.robot_mode != 0:
        reasons.append(NOT_AUTO)
    return reasons


def latest_frame(reader: StateReader, max_age_s: float = FRESH_FRAME_S, timeout_s: float = 0.5) -> StateFrame:
    """The newest frame; waits for the next one if the newest is older than ``max_age_s``."""
    if reader.error:
        raise ConnectionError(reader.error)
    frame = reader.latest()
    if frame is not None and time.perf_counter() - frame.pc_time_s <= max_age_s:
        return frame
    return reader.wait_for_frame(reader.mark(), timeout_s)


def ensure_ready(reader: StateReader, label: str, settle_s: float = 1.0) -> StateFrame:
    """Print the current state and raise if the controller would refuse motion.

    Right after a blocking MoveJ the stream can show the arm running for a few more
    frames, so the check is repeated for up to ``settle_s`` before it fails.
    """
    deadline = time.monotonic() + settle_s
    while True:
        frame = latest_frame(reader)
        reasons = blocking_reasons(frame)
        if not reasons or time.monotonic() >= deadline:
            break
        time.sleep(0.02)
    print(f"实机预检状态（{label}）: {describe(frame)}", flush=True)
    if reasons:
        raise RuntimeError(f"实机预检失败（{label}）: " + "；".join(reasons))
    return frame


def check_start_pose(frame: StateFrame, start_deg: Sequence[float],
                     tolerance_deg: float = START_POSE_TOLERANCE_DEG) -> None:
    """Raise unless every joint is within ``tolerance_deg`` of the trajectory's first point."""
    errors = [actual - target for actual, target in zip(frame.pkg.jt_cur_pos, start_deg)]
    worst = max(range(len(errors)), key=lambda index: abs(errors[index]))
    if abs(errors[worst]) > tolerance_deg:
        raise RuntimeError(
            f"实机预检失败（轨迹起点）: J{worst + 1} 实际 {frame.pkg.jt_cur_pos[worst]:.3f}°，"
            f"轨迹起点 {start_deg[worst]:.3f}°，相差 {errors[worst]:+.3f}°，超过 {tolerance_deg}°"
        )


def wait_enable_state(reader: StateReader, value: int, timeout_s: float) -> bool:
    """Wait for ``rbtEnableState`` to reach ``value``.

    ``RobotEnable()`` returns at once, but the state follows only about 1.6 s (enable) or
    0.8 s (disable) later on controller v3.9.4.
    """
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        frame = reader.latest()
        if frame is not None and frame.pkg.rbtEnableState == value:
            return True
        time.sleep(0.02)
    return False


def configure_tool(arm) -> None:
    """Write tool 1; error 14 means the controller keeps the tool it already has."""
    code = arm.SetToolCoord(
        config.TOOL_ID,
        list(config.TOOL_COORD),
        config.TOOL_TYPE,
        config.TOOL_INSTALL,
        config.TOOL_ID,
        config.TOOL_LOAD_NUM,
    )
    if code == ERROR_REFUSED:
        print("SetToolCoord 返回 14，沿用控制器中已有的工具 1。", flush=True)
    elif code != 0:
        raise RuntimeError(f"工具坐标系配置失败，错误码: {code}")
    else:
        print("工具坐标系配置成功", flush=True)


def read_joint_positions(arm) -> List[float]:
    return [float(value) for value in check(arm.GetActualJointPosDegree(), "GetActualJointPosDegree")]


def start_servo(arm) -> None:
    """ServoMoveStart; after error 14 end a servo session left open and try once more."""
    code = arm.ServoMoveStart(cmdType=config.SERVO_CMD_TYPE)
    if code == ERROR_REFUSED:
        print(f"ServoMoveStart 返回 14，先 ServoMoveEnd 再重试（ServoMoveEnd: {arm.ServoMoveEnd(cmdType=config.SERVO_CMD_TYPE)}）",
              flush=True)
        time.sleep(0.2)
        code = arm.ServoMoveStart(cmdType=config.SERVO_CMD_TYPE)
    if code != 0:
        raise RuntimeError(f"ServoMoveStart 失败，错误码 {code}")
    print("伺服模式启动成功", flush=True)


def end_servo(arm) -> int:
    return arm.ServoMoveEnd(cmdType=config.SERVO_CMD_TYPE)


def stop_motion(arm) -> int:
    """StopMotion: the controller decelerates and ends whatever motion it is executing."""
    return arm.StopMotion()


def send_servo_trajectory(
    arm,
    trajectory_deg: Sequence[Sequence[float]],
    send_times: List[float],
    period_s: float = config.SERVO_PERIOD_S,
    before_first: Optional[Callable[[], None]] = None,
    clock: Callable[[], float] = time.perf_counter,
    sleep: Callable[[float], None] = time.sleep,
    stalls: Optional[List[Tuple[int, float]]] = None,
    should_continue: Optional[Callable[[int], bool]] = None,
    first_id: int = 0,
) -> Optional[int]:
    """Send one ServoJ per trajectory row at ``start + k * period_s``.

    Deadlines are fixed from the first command, so the time a call takes does not add up
    over the run (sleeping a full period after each call made the arm run about 3 % slow).
    A call late by up to one period is sent at once; after a longer stall the remaining
    deadlines move back by the stall, so missed points are never sent back to back.
    Returns None after the last point's period has elapsed. The PC time of each call is
    appended to ``send_times`` and each such move to ``stalls`` as (index, seconds), so
    both keep what happened if a call fails.

    ``should_continue(index)`` is called when a point is due, right before it would be sent;
    if it returns False that point is not sent and its index is returned at once (no wait),
    so the caller can send a stop ramp from it on the same 8 ms cadence. ServoJ ids are
    ``first_id + index``, so a ramp sent next can continue the ids of the points before it.
    """
    if before_first is not None:
        before_first()
    start = clock()
    for index, row in enumerate(trajectory_deg):
        late = clock() - (start + index * period_s)
        if late < 0:
            sleep(-late)
        elif late > period_s:
            start += late
            if stalls is not None:
                stalls.append((index, late))
        if should_continue is not None and not should_continue(index):
            return index
        send_times.append(clock())
        code = arm.ServoJ(
            [float(value) for value in row],
            list(config.SERVO_AXIS_POS),
            cmdT=period_s,
            id=first_id + index,
            cmdType=config.SERVO_CMD_TYPE,
        )
        if code != 0:
            raise RuntimeError(f"第 {index + 1} 个轨迹点 ServoJ 失败，错误码 {code}")
    remaining = start + len(trajectory_deg) * period_s - clock()
    if remaining > 0:
        sleep(remaining)
    return None
