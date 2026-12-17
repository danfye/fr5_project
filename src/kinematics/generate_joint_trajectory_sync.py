from datetime import datetime
from math import ceil, sqrt
from pathlib import Path
from typing import Dict, List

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


def prompt_output_path() -> Path:
    raw = input("输出文件名 (默认 joint_trajectory_sync.txt): ").strip()
    filename = raw or "joint_trajectory_sync.txt"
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


def validate_motion_parameters(
    start_values: List[float],
    end_values: List[float],
    velocities: List[float],
    accelerations: List[float],
    decelerations: List[float],
) -> None:
    for joint_index in range(NUM_JOINTS):
        if abs(end_values[joint_index] - start_values[joint_index]) <= 1e-12:
            continue
        if velocities[joint_index] <= 0:
            raise ValueError(f"J{joint_index + 1} 发生运动时，角速度必须大于0。")
        if accelerations[joint_index] <= 0:
            raise ValueError(f"J{joint_index + 1} 发生运动时，加速度必须大于0。")
        if decelerations[joint_index] <= 0:
            raise ValueError(f"J{joint_index + 1} 发生运动时，减速度必须大于0。")


def validate_trajectory(trajectory: List[List[float]]) -> None:
    for row_index, pose in enumerate(trajectory, start=1):
        for joint_index, value in enumerate(pose):
            min_limit, max_limit = JOINT_LIMITS_DEG[joint_index]
            if not min_limit <= value <= max_limit:
                raise ValueError(
                    f"轨迹第 {row_index} 行 J{joint_index + 1}={value} 超出范围，允许范围为 [{min_limit}, {max_limit}]。"
                )


def build_joint_profile(
    start_value: float,
    target_value: float,
    max_velocity: float,
    acceleration: float,
    deceleration: float,
) -> Dict[str, float]:
    distance = target_value - start_value
    direction = 1.0 if distance >= 0 else -1.0
    total_distance = abs(distance)

    if total_distance <= 1e-12:
        return {
            "start_value": start_value,
            "target_value": target_value,
            "direction": direction,
            "total_distance": 0.0,
            "acceleration": acceleration,
            "deceleration": deceleration,
            "peak_velocity": 0.0,
            "accel_distance": 0.0,
            "accel_time": 0.0,
            "cruise_time": 0.0,
            "total_time": 0.0,
        }

    accel_distance = (max_velocity ** 2) / (2.0 * acceleration)
    decel_distance = (max_velocity ** 2) / (2.0 * deceleration)

    if accel_distance + decel_distance <= total_distance:
        peak_velocity = max_velocity
        accel_time = peak_velocity / acceleration
        decel_time = peak_velocity / deceleration
        cruise_distance = total_distance - accel_distance - decel_distance
        cruise_time = cruise_distance / peak_velocity
    else:
        peak_velocity = sqrt(2.0 * total_distance * acceleration * deceleration / (acceleration + deceleration))
        accel_time = peak_velocity / acceleration
        decel_time = peak_velocity / deceleration
        cruise_time = 0.0
        accel_distance = (peak_velocity ** 2) / (2.0 * acceleration)

    total_time = accel_time + cruise_time + decel_time

    return {
        "start_value": start_value,
        "target_value": target_value,
        "direction": direction,
        "total_distance": total_distance,
        "acceleration": acceleration,
        "deceleration": deceleration,
        "peak_velocity": peak_velocity,
        "accel_distance": accel_distance,
        "accel_time": accel_time,
        "cruise_time": cruise_time,
        "total_time": total_time,
    }


def joint_value_at_time(profile: Dict[str, float], t: float) -> float:
    if profile["total_distance"] <= 1e-12 or t >= profile["total_time"]:
        return profile["target_value"]

    t = max(0.0, min(t, profile["total_time"]))
    accel_time = profile["accel_time"]
    cruise_time = profile["cruise_time"]
    peak_velocity = profile["peak_velocity"]

    if t <= accel_time:
        traveled = 0.5 * profile["acceleration"] * (t ** 2)
    elif t <= accel_time + cruise_time:
        traveled = profile["accel_distance"] + peak_velocity * (t - accel_time)
    else:
        t_decel = t - accel_time - cruise_time
        traveled = (
            profile["accel_distance"]
            + peak_velocity * cruise_time
            + peak_velocity * t_decel
            - 0.5 * profile["deceleration"] * (t_decel ** 2)
        )

    return profile["start_value"] + profile["direction"] * traveled


def build_synchronized_trajectory(
    start_values: List[float],
    end_values: List[float],
    velocities: List[float],
    accelerations: List[float],
    decelerations: List[float],
) -> List[List[float]]:
    profiles = [
        build_joint_profile(
            start_value=start_values[joint_index],
            target_value=end_values[joint_index],
            max_velocity=velocities[joint_index],
            acceleration=accelerations[joint_index],
            deceleration=decelerations[joint_index],
        )
        for joint_index in range(NUM_JOINTS)
    ]

    total_time = max(profile["total_time"] for profile in profiles)
    if total_time <= 1e-12:
        return [start_values.copy()]

    step_count = max(1, ceil(total_time / SAMPLE_PERIOD))
    trajectory = []
    for step in range(step_count + 1):
        t = min(step * SAMPLE_PERIOD, total_time)
        pose = [joint_value_at_time(profile, t) for profile in profiles]
        trajectory.append(pose)

    trajectory[-1] = end_values.copy()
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
    fig.suptitle("Ideal Synchronized Joint Trajectory")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def main() -> None:
    print("生成机械臂多关节同步运动轨迹文本，输出格式与 joint_trajectory_8ms.txt 保持一致。")
    print("所有发生变化的关节从 t=0 同时开始运动，先到目标的关节会保持目标角度。")
    start_values = prompt_float_list("初始值")
    end_values = prompt_float_list("结束值")
    velocities = prompt_float_list("角速度")
    accelerations = prompt_float_list("加速度")
    decelerations = prompt_float_list("减速度")
    output_path = prompt_output_path()

    validate_joint_values("初始值", start_values)
    validate_joint_values("结束值", end_values)
    validate_motion_parameters(
        start_values=start_values,
        end_values=end_values,
        velocities=velocities,
        accelerations=accelerations,
        decelerations=decelerations,
    )

    trajectory = build_synchronized_trajectory(
        start_values=start_values,
        end_values=end_values,
        velocities=velocities,
        accelerations=accelerations,
        decelerations=decelerations,
    )
    validate_trajectory(trajectory)
    save_trajectory(output_path, trajectory)
    plot_path = output_path.with_suffix(".png")
    save_trajectory_plot(plot_path, trajectory)

    print(f"已生成同步轨迹文件: {output_path}")
    print(f"已生成理想同步轨迹图像: {plot_path}")
    print(f"总行数: {len(trajectory)}")
    print(f"采样周期: {SAMPLE_PERIOD} 秒")


if __name__ == "__main__":
    main()
