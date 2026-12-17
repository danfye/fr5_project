import argparse
import csv
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

import numpy as np

from run_joint_trajectory_with_actual_kinematics import save_all_results


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WORK_ROOT = PROJECT_ROOT / "work"
DEFAULT_ACTUAL_JOINT_CSV = (
    WORK_ROOT
    / "运动学实际结果"
    / "j1_zero_sync_trapezoid_20260510_153254_20260510_153401"
    / "actual_joint_angles.csv"
)
DEFAULT_TRAJECTORY = WORK_ROOT / "理想运动状况" / "j1_zero_sync_trapezoid_20260510_153254.txt"
DEFAULT_ROBOT_IP = "192.168.58.2"
DEFAULT_GLOBAL_SPEED = 20.0
OUTPUT_DIR_NAME = "运动学实际结果"


def read_actual_joint_angles(path: Path) -> List[Tuple[float, List[float]]]:
    samples = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            current_t = float(row["time_s"])
            joint_angles = [float(row[f"j{index}_deg"]) for index in range(1, 7)]
            samples.append((current_t, joint_angles))
    if not samples:
        raise ValueError(f"{path} 中没有实际关节角数据。")
    return samples


def load_trajectory(path: Path) -> np.ndarray:
    trajectory = np.loadtxt(path, delimiter=",")
    if trajectory.ndim == 1:
        trajectory = trajectory.reshape(1, -1)
    return trajectory


def create_output_dir(source_csv: Path, tag: str) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = WORK_ROOT / OUTPUT_DIR_NAME / f"{source_csv.parent.name}_{tag}_{timestamp}"
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="用已有实际关节角 CSV 重新计算实际运动学结果。")
    parser.add_argument("--actual-joint-csv", type=Path, default=DEFAULT_ACTUAL_JOINT_CSV)
    parser.add_argument("--trajectory", type=Path, default=DEFAULT_TRAJECTORY)
    parser.add_argument("--robot-ip", default=DEFAULT_ROBOT_IP)
    parser.add_argument("--global-speed", type=float, default=DEFAULT_GLOBAL_SPEED)
    parser.add_argument("--plot-window", type=int, default=15)
    parser.add_argument("--tag", default="recomputed")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    actual_joint_csv = args.actual_joint_csv.expanduser()
    trajectory_path = args.trajectory.expanduser()
    if not actual_joint_csv.is_file():
        raise FileNotFoundError(f"实际关节角 CSV 不存在: {actual_joint_csv}")
    if not trajectory_path.is_file():
        raise FileNotFoundError(f"轨迹文件不存在: {trajectory_path}")

    samples = read_actual_joint_angles(actual_joint_csv)
    trajectory = load_trajectory(trajectory_path)
    output_dir = create_output_dir(actual_joint_csv, args.tag)
    save_all_results(
        output_dir,
        trajectory_path,
        args.robot_ip,
        args.global_speed,
        trajectory,
        samples,
        args.plot_window,
    )
    (output_dir / "rebuild_note.txt").write_text(
        "本目录由已有实际关节角 CSV 重新计算生成，没有重新运行机械臂。\n"
        f"来源实际关节角 CSV: {actual_joint_csv}\n"
        "关节中心位置和速度使用当前版本 calculate_fr5_joint_centers_draft.py 计算。\n",
        encoding="utf-8",
    )
    print(f"已重新生成实际运动学结果目录: {output_dir}")


if __name__ == "__main__":
    main()
