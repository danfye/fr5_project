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
        raw = input(f"{label} (6个数, 用逗号分隔): ").strip()
        try:
            values = [float(item.strip()) for item in raw.split(",")]
        except ValueError:
            print("输入格式错误，请输入数字并使用英文逗号分隔。")
            continue
        if len(values) != NUM_JOINTS:
            print("必须输入6个数。")
            continue
        return values


def prompt_joint_order() -> List[int]:
    while True:
        raw = input("顺序 (例如 J1,J2,J3,J4,J5,J6): ").strip()
        parts = [item.strip().upper() for item in raw.split(",") if item.strip()]
        if len(parts) != NUM_JOINTS:
            print("必须输入6个关节编号。")
            continue

        order = []
        valid = True
        for part in parts:
            if not part.startswith("J"):
                valid = False
                break
            try:
                joint_index = int(part[1:]) - 1
            except ValueError:
                valid = False
                break
            if joint_index < 0 or joint_index >= NUM_JOINTS or joint_index in order:
                valid = False
                break
            order.append(joint_index)

        if valid:
            return order
        print("顺序输入无效，请按 J1,J2,J3,J4,J5,J6 这种格式输入且不要重复。")


def prompt_output_path() -> Path:
    raw = input("输出文件名 (默认 joint_trajectory_generated.txt): ").strip()
    filename = raw or "joint_trajectory_generated.txt"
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


def generate_joint_segment(
    current_pose: List[float],
    joint_index: int,
    target_value: float,
    max_velocity: float,
    acceleration: float,
    deceleration: float,
) -> List[List[float]]:
    start_value = current_pose[joint_index]
    distance = target_value - start_value
    direction = 1.0 if distance >= 0 else -1.0
    total_distance = abs(distance)

    if total_distance == 0:
        return []

    if max_velocity <= 0 or acceleration <= 0 or deceleration <= 0:
        raise ValueError("角速度、加速度、减速度必须大于0。")

    accel_distance = (max_velocity ** 2) / (2.0 * acceleration)
    decel_distance = (max_velocity ** 2) / (2.0 * deceleration)

    if accel_distance + decel_distance <= total_distance:
        peak_velocity = max_velocity
        accel_time = peak_velocity / acceleration
        decel_time = peak_velocity / deceleration
        cruise_distance = total_distance - accel_distance - decel_distance
        cruise_time = cruise_distance / peak_velocity
    else:
        peak_velocity = (2.0 * total_distance * acceleration * deceleration / (acceleration + deceleration)) ** 0.5
        accel_time = peak_velocity / acceleration
        decel_time = peak_velocity / deceleration
        cruise_time = 0.0
        accel_distance = (peak_velocity ** 2) / (2.0 * acceleration)
        decel_distance = (peak_velocity ** 2) / (2.0 * deceleration)

    total_time = accel_time + cruise_time + decel_time
    step_count = max(1, int(total_time / SAMPLE_PERIOD))

    segment = []
    for step in range(1, step_count + 1):
        t = min(step * SAMPLE_PERIOD, total_time)

        if t <= accel_time:
            traveled = 0.5 * acceleration * (t ** 2)
        elif t <= accel_time + cruise_time:
            traveled = accel_distance + peak_velocity * (t - accel_time)
        else:
            t_decel = t - accel_time - cruise_time
            traveled = accel_distance + cruise_time * peak_velocity + peak_velocity * t_decel - 0.5 * deceleration * (t_decel ** 2)

        pose = current_pose.copy()
        pose[joint_index] = start_value + direction * traveled
        segment.append(pose)

    final_pose = current_pose.copy()
    final_pose[joint_index] = target_value
    if not segment or any(abs(segment[-1][i] - final_pose[i]) > 1e-9 for i in range(NUM_JOINTS)):
        segment.append(final_pose)

    return segment


def build_trajectory(
    start_values: List[float],
    end_values: List[float],
    velocities: List[float],
    accelerations: List[float],
    decelerations: List[float],
    order: List[int],
) -> List[List[float]]:
    trajectory = [start_values.copy()]
    current_pose = start_values.copy()

    for joint_index in order:
        segment = generate_joint_segment(
            current_pose=current_pose,
            joint_index=joint_index,
            target_value=end_values[joint_index],
            max_velocity=velocities[joint_index],
            acceleration=accelerations[joint_index],
            deceleration=decelerations[joint_index],
        )
        trajectory.extend(segment)
        current_pose[joint_index] = end_values[joint_index]

    if any(abs(trajectory[-1][i] - end_values[i]) > 1e-9 for i in range(NUM_JOINTS)):
        trajectory.append(end_values.copy())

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
    fig.suptitle("Ideal Joint Trajectory")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    print("生成机械臂关节轨迹文本，输出格式与 joint_trajectory_8ms.txt 保持一致。")
    start_values = prompt_float_list("初始值")
    end_values = prompt_float_list("结束值")
    velocities = prompt_float_list("角速度")
    accelerations = prompt_float_list("加速度")
    decelerations = prompt_float_list("减速度")
    order = prompt_joint_order()
    output_path = prompt_output_path()

    validate_joint_values("初始值", start_values)
    validate_joint_values("结束值", end_values)

    trajectory = build_trajectory(
        start_values=start_values,
        end_values=end_values,
        velocities=velocities,
        accelerations=accelerations,
        decelerations=decelerations,
        order=order,
    )
    validate_trajectory(trajectory)
    save_trajectory(output_path, trajectory)
    plot_path = output_path.with_suffix(".png")
    save_trajectory_plot(plot_path, trajectory)

    print(f"已生成轨迹文件: {output_path}")
    print(f"已生成理想轨迹图像: {plot_path}")
    print(f"总行数: {len(trajectory)}")
    print(f"采样周期: {SAMPLE_PERIOD} 秒")


if __name__ == "__main__":
    main()
