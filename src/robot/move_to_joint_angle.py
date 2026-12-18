"""Move the FR5 to a joint pose with one MoveJ. This MOVES THE REAL ARM.

The 8094 page calls it before a synchronized run (``--target ... --skip-tool-config``).
"""
import argparse
from typing import List

from fr5lab.model import JOINT_LIMITS_DEG, NUM_JOINTS
from fr5lab.robot import arm as robot_arm
from fr5lab.robot import config
from fr5lab.robot.state import StateReader


def parse_float_list(raw: str, label: str) -> List[float]:
    try:
        values = [float(item.strip()) for item in raw.split(",")]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"{label} 必须是 6 个数字，用英文逗号分隔。") from exc
    if len(values) != NUM_JOINTS:
        raise argparse.ArgumentTypeError(f"{label} 必须包含 6 个数字。")
    return values


def validate_joint_values(values: List[float]) -> None:
    for joint_index, value in enumerate(values):
        low, high = JOINT_LIMITS_DEG[joint_index]
        if not low <= value <= high:
            raise ValueError(f"J{joint_index + 1}={value} 超出范围，允许范围为 [{low}, {high}]。")


def prompt_float_list(label: str) -> List[float]:
    while True:
        try:
            return parse_float_list(input(f"{label} (6个数, 用英文逗号分隔): "), label)
        except argparse.ArgumentTypeError as exc:
            print(exc)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="移动 FR5 机械臂到指定六关节角度。")
    parser.add_argument("--target", default=None, help="目标关节角度 deg，6 个数字用英文逗号分隔；不填则交互输入。")
    parser.add_argument(
        "--robot-ip", default=None, help=f"机械臂 IP，默认读环境变量 {config.ROBOT_IP_ENV} 或 {config.DEFAULT_ROBOT_IP}。"
    )
    parser.add_argument("--speed", type=float, default=config.DEFAULT_GLOBAL_SPEED, help="全局速度百分比。")
    parser.add_argument("--position-tolerance-deg", type=float, default=0.25, help="当前位置已接近目标时跳过 MoveJ 的角度阈值。")
    parser.add_argument("--skip-tool-config", action="store_true", help="跳过 SetToolCoord，沿用控制器当前的工具。")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    target = parse_float_list(args.target, "--target") if args.target else prompt_float_list("目标关节角度")
    validate_joint_values(target)
    if not 0 <= args.speed <= 100:
        raise ValueError("全局速度百分比必须在 0 到 100 之间。")
    if args.position_tolerance_deg < 0:
        raise ValueError("位置容差不能小于 0。")

    ip = args.robot_ip or config.robot_ip()
    with StateReader(ip) as reader:
        reader.wait_for_frame()
        arm = robot_arm.connect(ip)
        try:
            robot_arm.ensure_ready(reader, "MoveJ 前")
            if args.skip_tool_config:
                print("已按参数跳过工具坐标系配置")
            else:
                robot_arm.configure_tool(arm)
            robot_arm.check(arm.SetSpeed(args.speed), f"SetSpeed({args.speed})")
            before = robot_arm.read_joint_positions(arm)
            print(f"运动前关节角 deg: {before}")
            if all(abs(a - b) <= args.position_tolerance_deg for a, b in zip(before, target)):
                print(f"当前位置已在目标容差 {args.position_tolerance_deg} deg 内，跳过 MoveJ")
            else:
                robot_arm.check(arm.MoveJ(target, config.TOOL_ID, config.USER_ID, vel=args.speed), "MoveJ")
                print("已运动到目标关节角度")
            print(f"运动后关节角 deg: {robot_arm.read_joint_positions(arm)}")
        finally:
            arm.CloseRPC()
            print("机械臂连接已关闭")


if __name__ == "__main__":
    main()
