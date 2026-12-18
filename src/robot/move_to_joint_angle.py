import argparse
import time
from typing import List

from akai_fr_xmlrpc import AkaiFrXmlRPC

from fr_state import layout_matches


ROBOT_ARM_IP = "192.168.58.2"
GLOBAL_SPEED = 30.0
NUM_JOINTS = 6

AXES_ID = 1
TCP = [0, 0, 195.36, 0.0, 0.0, -90.0]
AXES_TYPE = 0
INSTALL_TYPE = 0
TOOL_ID = AXES_ID
LOAD_NUM = 0
USER_ID = 0

JOINT_LIMITS_DEG = [
    (-175.0, 175.0),
    (-265.0, 85.0),
    (-160.0, 160.0),
    (-265.0, 85.0),
    (-175.0, 175.0),
    (-175.0, 175.0),
]

PROGRAM_STATE_MSG = {
    1: "STOP",
    2: "RUNNING",
    3: "PAUSE",
    4: "DRAG",
}
ROBOT_STATE_MSG = {
    1: "STOP",
    2: "RUNNING",
    3: "PAUSE",
    4: "DRAG",
}
ROBOT_MODE_MSG = {
    0: "AUTO",
    1: "MANUAL",
    2: "DRAG",
}


def prompt_with_default(label: str, default: str) -> str:
    raw = input(f"{label} (默认 {default}): ").strip()
    return raw or default


def prompt_float_list(label: str) -> List[float]:
    while True:
        raw = input(f"{label} (6个数, 用英文逗号分隔): ").strip()
        try:
            values = [float(item.strip()) for item in raw.split(",")]
        except ValueError:
            print("输入格式错误，请输入数字并使用英文逗号分隔。")
            continue
        if len(values) != NUM_JOINTS:
            print("必须输入 6 个数。")
            continue
        return values


def validate_joint_values(values: List[float]) -> None:
    for joint_index, value in enumerate(values):
        min_limit, max_limit = JOINT_LIMITS_DEG[joint_index]
        if not min_limit <= value <= max_limit:
            raise ValueError(
                f"J{joint_index + 1}={value} 超出范围，允许范围为 [{min_limit}, {max_limit}]。"
            )


def parse_float_list(raw: str, label: str) -> List[float]:
    try:
        values = [float(item.strip()) for item in raw.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{label} 必须是 6 个数字，用英文逗号分隔。") from exc
    if len(values) != NUM_JOINTS:
        raise argparse.ArgumentTypeError(f"{label} 必须包含 6 个数字。")
    return values


def configure_tool(arm: AkaiFrXmlRPC) -> None:
    error_code = arm.SetToolCoord(AXES_ID, TCP, AXES_TYPE, INSTALL_TYPE, TOOL_ID, LOAD_NUM)
    print(f"工具坐标系配置错误码: {error_code}")
    if error_code != 0:
        raise RuntimeError(f"工具坐标系配置失败，错误码: {error_code}")
    print("工具坐标系配置成功")


def validate_external_control_ready(arm: AkaiFrXmlRPC) -> None:
    if not getattr(arm, "_state_received", False):
        print("实机预检: 未取得 20004 状态帧，继续依赖 SDK 命令返回码。")
        return

    pkg = arm.robot_state_pkg
    if not layout_matches(pkg):
        # An SDK built for another controller version misreads every field after the
        # first layout change, so none of the checks below could be trusted.
        raise RuntimeError(
            "实机预检失败: SDK 状态结构与控制器版本不匹配，请用 scripts/install_robot_sdk.sh 安装仓库内的 SDK"
        )
    age_ms = (time.time() - float(getattr(arm, "_last_state_update_time", time.time()))) * 1000.0
    program_state = int(getattr(pkg, "program_state", -1))
    robot_state = int(getattr(pkg, "robot_state", -1))
    robot_mode = int(getattr(pkg, "robot_mode", -1))
    main_code = int(getattr(pkg, "main_code", 0))
    sub_code = int(getattr(pkg, "sub_code", 0))
    emergency = int(getattr(pkg, "EmergencyStop", 0))
    collision = int(getattr(pkg, "collisionState", 0))
    safety0 = int(getattr(pkg, "safety_stop0_state", 0))
    safety1 = int(getattr(pkg, "safety_stop1_state", 0))
    queue_len = int(getattr(pkg, "mc_queue_len", 0))
    enable = int(getattr(pkg, "rbtEnableState", 1))

    print(
        "实机预检状态: "
        f"age={age_ms:.1f}ms | "
        f"program_state={program_state}({PROGRAM_STATE_MSG.get(program_state, 'UNKNOWN')}) | "
        f"robot_state={robot_state}({ROBOT_STATE_MSG.get(robot_state, 'UNKNOWN')}) | "
        f"robot_mode={robot_mode}({ROBOT_MODE_MSG.get(robot_mode, 'UNKNOWN')}) | "
        f"error=({main_code},{sub_code}) | "
        f"emergency={emergency} | queue={queue_len} | collision={collision} | "
        f"safety=({safety0},{safety1}) | enable={enable}"
    )

    reasons = []
    if program_state in (2, 3, 4):
        reasons.append(f"程序状态不是停止(program_state={program_state})")
    if robot_state in (2, 3, 4):
        reasons.append(f"机器人运动状态不是停止(robot_state={robot_state})")
    if main_code != 0 or sub_code != 0:
        reasons.append(f"控制器有主/子故障码({main_code},{sub_code})")
    if emergency:
        reasons.append(f"急停有效(EmergencyStop={emergency})")
    if collision:
        reasons.append(f"碰撞状态有效(collisionState={collision})")
    if safety0 or safety1:
        reasons.append(f"安全停止有效(safety0={safety0}, safety1={safety1})")
    if queue_len > 0:
        reasons.append(f"运动队列未清空(queue={queue_len})")
    if enable == 0:
        reasons.append(f"机器人未使能(enable={enable})")
    if reasons:
        raise RuntimeError("实机预检失败，控制器当前不允许外部 MoveJ 控制: " + "；".join(reasons))


def read_joint_position(arm: AkaiFrXmlRPC, label: str) -> List[float]:
    error_code, joint_angle_deg = arm.GetActualJointPosDegree()
    print(f"{label}读取错误码: {error_code}")
    if error_code != 0:
        raise RuntimeError(f"{label}读取关节角度失败，错误码: {error_code}")
    print(f"{label}关节角度(单位: 度): {joint_angle_deg}")
    return [float(value) for value in joint_angle_deg]


def is_at_target(current: List[float], target: List[float], tolerance_deg: float) -> bool:
    return all(abs(current_value - target_value) <= tolerance_deg for current_value, target_value in zip(current, target))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="移动 FR5 机械臂到指定六关节角度。")
    parser.add_argument("--target", default=None, help="目标关节角度 deg，6 个数字用英文逗号分隔。")
    parser.add_argument("--robot-ip", default=None, help=f"机械臂 IP，默认 {ROBOT_ARM_IP}。")
    parser.add_argument("--speed", type=float, default=None, help=f"全局速度百分比，默认 {GLOBAL_SPEED}。")
    parser.add_argument("--position-tolerance-deg", type=float, default=0.25, help="当前位置已接近目标时跳过 MoveJ 的角度阈值。")
    parser.add_argument(
        "--skip-tool-config",
        action="store_true",
        help="跳过 SetToolCoord 工具坐标系写入；用于控制器拒绝重复写工具坐标时的关节空间 MoveJ。",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()

    if args.target:
        target_joint_angle_deg = parse_float_list(args.target, "--target")
    else:
        target_joint_angle_deg = prompt_float_list("目标关节角度")
    validate_joint_values(target_joint_angle_deg)

    robot_ip = args.robot_ip or prompt_with_default("机械臂IP", ROBOT_ARM_IP)
    global_speed = args.speed if args.speed is not None else float(prompt_with_default("全局速度百分比", str(GLOBAL_SPEED)))
    if not 0 <= global_speed <= 100:
        raise ValueError("全局速度百分比必须在 0 到 100 之间。")
    if args.position_tolerance_deg < 0:
        raise ValueError("位置容差不能小于 0。")

    arm = AkaiFrXmlRPC(ip=robot_ip)
    try:
        validate_external_control_ready(arm)
        if args.skip_tool_config:
            print("已按参数跳过工具坐标系配置")
        else:
            configure_tool(arm)

        error_code = arm.SetSpeed(global_speed)
        print(f"全局速度设置错误码: {error_code}")
        if error_code != 0:
            raise RuntimeError(f"全局速度设置失败，错误码: {error_code}")
        print(f"全局速度设置成功: {global_speed}%")

        before_joint_angle_deg = read_joint_position(arm, "运动前")

        if is_at_target(before_joint_angle_deg, target_joint_angle_deg, args.position_tolerance_deg):
            print(f"当前位置已在目标容差 {args.position_tolerance_deg} deg 内，跳过 MoveJ")
        else:
            error_code = arm.MoveJ(target_joint_angle_deg, TOOL_ID, USER_ID, vel=global_speed)
            print(f"MoveJ 错误码: {error_code}")
            if error_code != 0:
                raise RuntimeError(f"MoveJ 运动失败，错误码: {error_code}")
            print("已运动到目标关节角度")

        read_joint_position(arm, "运动后")
    finally:
        arm.CloseRPC()
        print("机械臂连接已关闭")


if __name__ == "__main__":
    main()
