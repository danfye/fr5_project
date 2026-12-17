from datetime import datetime
from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SAMPLE_PERIOD = 0.008
NUM_JOINTS = 6
IDEAL_OUTPUT_DIR_NAME = "理想运动状况"
JOINT_LIMITS_DEG = [
    (-175.0, 175.0),
    (-265.0, 85.0),
    (-160.0, 160.0),
    (-265.0, 85.0),
    (-175.0, 175.0),
    (-175.0, 175.0),
]


def prompt_float_list(label: str) -> List[float]:
    while True:
        raw = input(f"{label} (6个数, 用英文逗号分隔): ").strip()
        try:
            values = [float(item.strip()) for item in raw.split(",")]
        except ValueError:
            print("输入格式错误，请输入数字并使用英文逗号分隔。")
            continue
        if len(values) != NUM_JOINTS:
            print("必须输入6个数。")
            continue
        return values


def prompt_positive_float(label: str) -> float:
    while True:
        raw = input(f"{label}: ").strip()
        try:
            value = float(raw)
        except ValueError:
            print("输入格式错误，请输入数字。")
            continue
        if value <= 0:
            print("必须输入大于0的数。")
            continue
        return value


def prompt_output_path() -> Path:
    raw = input("输出文件名 (默认 joint_trajectory_sync_quintic.txt): ").strip()
    filename = raw or "joint_trajectory_sync_quintic.txt"
    output_dir = Path(__file__).resolve().parents[2] / "work" / IDEAL_OUTPUT_DIR_NAME
    output_dir.mkdir(parents=True, exist_ok=True)
    requested_path = output_dir / build_timestamped_filename(Path(filename).name)
    return make_unique_path(requested_path)


def build_timestamped_filename(filename: str) -> str:
    path = Path(filename)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = path.suffix or ".txt"
    return f"{path.stem}_{timestamp}{suffix}"


def make_unique_path(path: Path) -> Path:
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    index = 1
    while True:
        candidate = path.with_name(f"{stem}_{index}{suffix}")
        if not candidate.exists():
            return candidate
        index += 1


def add_lists(left: List[float], right: List[float]) -> List[float]:
    return [left[index] + right[index] for index in range(NUM_JOINTS)]


def validate_joint_values(label: str, values: List[float]) -> None:
    for joint_index, value in enumerate(values):
        min_limit, max_limit = JOINT_LIMITS_DEG[joint_index]
        if not min_limit <= value <= max_limit:
            raise ValueError(
                f"{label}中 J{joint_index + 1}={value} 超出范围，允许范围为 [{min_limit}, {max_limit}]。"
            )


def validate_trajectory(trajectory: List[List[float]]) -> None:
    for row_index, pose in enumerate(trajectory, start=1):
        for joint_index, value in enumerate(pose):
            min_limit, max_limit = JOINT_LIMITS_DEG[joint_index]
            if not min_limit <= value <= max_limit:
                raise ValueError(
                    f"轨迹第 {row_index} 行 J{joint_index + 1}={value} 超出范围，允许范围为 [{min_limit}, {max_limit}]。"
                )


def quintic_ratio(t: float, total_time: float) -> float:
    tau = max(0.0, min(t / total_time, 1.0))
    return 10.0 * tau**3 - 15.0 * tau**4 + 6.0 * tau**5


def build_quintic_trajectory(
    start_values: List[float],
    delta_values: List[float],
    total_time: float,
) -> List[List[float]]:
    step_count = max(1, round(total_time / SAMPLE_PERIOD))
    trajectory = []
    for step in range(step_count + 1):
        t = min(step * SAMPLE_PERIOD, total_time)
        ratio = quintic_ratio(t, total_time)
        pose = [
            start_values[joint_index] + delta_values[joint_index] * ratio
            for joint_index in range(NUM_JOINTS)
        ]
        trajectory.append(pose)

    trajectory[-1] = add_lists(start_values, delta_values)
    return trajectory


def save_trajectory(output_path: Path, trajectory: List[List[float]]) -> None:
    lines = [",".join(f"{value:.6f}" for value in row) for row in trajectory]
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def save_trajectory_plot(output_path: Path, trajectory: List[List[float]]) -> None:
    time_list = [index * SAMPLE_PERIOD for index in range(len(trajectory))]
    joint_history = [[] for _ in range(NUM_JOINTS)]
    for pose in trajectory:
        for joint_index in range(NUM_JOINTS):
            joint_history[joint_index].append(pose[joint_index])

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)
    for joint_index, axis in enumerate(axes_list):
        axis.plot(time_list, joint_history[joint_index], color="#1f77b4", linewidth=1.8)
        axis.set_ylabel(f"J{joint_index + 1} (deg)")
        axis.grid()
    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle("Ideal Time-Matched Quintic Joint Trajectory")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    print("生成多关节同步开始、同步结束的五次多项式轨迹文本。")
    print("输入角度变化量，变化量为0的关节保持不动。")
    start_values = prompt_float_list("初始值")
    delta_values = prompt_float_list("角度变化量")
    total_time = prompt_positive_float("总运动时间 秒")
    output_path = prompt_output_path()

    end_values = add_lists(start_values, delta_values)
    validate_joint_values("初始值", start_values)
    validate_joint_values("结束值", end_values)

    trajectory = build_quintic_trajectory(
        start_values=start_values,
        delta_values=delta_values,
        total_time=total_time,
    )
    validate_trajectory(trajectory)
    save_trajectory(output_path, trajectory)
    plot_path = output_path.with_suffix(".png")
    save_trajectory_plot(plot_path, trajectory)

    print(f"已生成五次多项式同步轨迹文件: {output_path}")
    print(f"已生成理想轨迹图像: {plot_path}")
    print(f"总行数: {len(trajectory)}")
    print(f"采样周期: {SAMPLE_PERIOD} 秒")
    print(f"总运动时间: {total_time} 秒")


if __name__ == "__main__":
    main()
