import argparse
import csv
from datetime import datetime
from math import cos, radians, sin, sqrt
from pathlib import Path
from typing import Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SAMPLE_PERIOD = 0.008
NUM_JOINTS = 6
OUTPUT_DIR_NAME = "运动学计算结果"

# Draft dimensions from 关节轴尺寸草稿.txt.
# Unit: mm. These values are not verified as final DH parameters.
BASE_TO_J1_Z = 152.0
J1_TO_J2_X = 138.0
J2_TO_J3_Z = 425.0
J3_TO_J4_Z = 395.0
J4_TO_J5_X = 102.0
J5_TO_J6_ALONG_J5_AXIS = 102.0
J5_TO_FLANGE = 100.0

JOINT_NAMES = [f"J{index}" for index in range(1, NUM_JOINTS + 1)]


Vector = Tuple[float, float, float]
Matrix = Tuple[Vector, Vector, Vector]


def matmul(left: Matrix, right: Matrix) -> Matrix:
    return tuple(
        tuple(sum(left[row][k] * right[k][col] for k in range(3)) for col in range(3))
        for row in range(3)
    )  # type: ignore[return-value]


def matvec(matrix: Matrix, vector: Vector) -> Vector:
    return tuple(sum(matrix[row][col] * vector[col] for col in range(3)) for row in range(3))  # type: ignore[return-value]


def vadd(left: Vector, right: Vector) -> Vector:
    return (left[0] + right[0], left[1] + right[1], left[2] + right[2])


def vsub(left: Vector, right: Vector) -> Vector:
    return (left[0] - right[0], left[1] - right[1], left[2] - right[2])


def norm(vector: Vector) -> float:
    return sqrt(vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2)


def rot_x(angle_deg: float) -> Matrix:
    angle = radians(angle_deg)
    c = cos(angle)
    s = sin(angle)
    return ((1.0, 0.0, 0.0), (0.0, c, -s), (0.0, s, c))


def rot_y(angle_deg: float) -> Matrix:
    angle = radians(angle_deg)
    c = cos(angle)
    s = sin(angle)
    return ((c, 0.0, s), (0.0, 1.0, 0.0), (-s, 0.0, c))


def rot_z(angle_deg: float) -> Matrix:
    angle = radians(angle_deg)
    c = cos(angle)
    s = sin(angle)
    return ((c, -s, 0.0), (s, c, 0.0), (0.0, 0.0, 1.0))


def calculate_joint_centers(joint_angles: List[float]) -> Dict[str, Vector]:
    """Calculate draft joint center positions.

    Draft frame convention:
    - World X points from J1 toward J2 when J1=0.
    - World Y is horizontal and perpendicular to X.
    - World Z points upward.
    - J1 rotates about world Z.
    - J2, J3, and J4 are modeled as parallel horizontal axes.
    - When J2/J3 are 0 deg, the following arm segments point along local -X.
    - Positive J2/J3 angles rotate the following arm segments downward.
    - When J4 is -90 deg, J4->J5 points along the same direction as J3->J4.
    - When J4 is 0 deg, J4->J5 is perpendicular to J3->J4.
    - J5 is modeled perpendicular to J4.
    - When all joints are 0 deg, J5 axis is coaxial with world Z.
    - J5->J6 is along the J5 axis.
    - When J5 is 0 deg, J6 axis points along local -Y.
    - Positive J5 rotates in the direction from world +Y toward world +X when J5 axis is +Z.
    """
    if len(joint_angles) != NUM_JOINTS:
        raise ValueError("必须提供6个关节角度。")

    q1, q2, q3, q4, q5, _q6 = joint_angles

    r_base = rot_z(q1)
    p1 = (0.0, 0.0, BASE_TO_J1_Z)
    p2 = vadd(p1, matvec(r_base, (J1_TO_J2_X, 0.0, 0.0)))

    r_j2 = matmul(r_base, rot_y(-q2))
    p3 = vadd(p2, matvec(r_j2, (-J2_TO_J3_Z, 0.0, 0.0)))

    r_j3 = matmul(r_j2, rot_y(-q3))
    p4 = vadd(p3, matvec(r_j3, (-J3_TO_J4_Z, 0.0, 0.0)))

    r_j4 = matmul(r_j3, rot_y(-(q4 + 90.0)))
    p5 = vadd(p4, matvec(r_j4, (-J4_TO_J5_X, 0.0, 0.0)))

    r_j5 = matmul(r_j4, rot_x(-q5))
    p6 = vadd(p5, matvec(r_j5, (J5_TO_J6_ALONG_J5_AXIS, 0.0, 0.0)))

    return {
        "J1": p1,
        "J2": p2,
        "J3": p3,
        "J4": p4,
        "J5": p5,
        "J6": p6,
    }


def calculate_joint_axes(joint_angles: List[float]) -> Dict[str, Vector]:
    """Return draft joint axis directions as unit vectors."""
    if len(joint_angles) != NUM_JOINTS:
        raise ValueError("必须提供6个关节角度。")

    q1, q2, q3, q4, q5, q6 = joint_angles
    r_base = rot_z(q1)
    r_j2 = matmul(r_base, rot_y(-q2))
    r_j3 = matmul(r_j2, rot_y(-q3))
    r_j4 = matmul(r_j3, rot_y(-(q4 + 90.0)))
    r_j5 = matmul(r_j4, rot_x(-q5))
    r_j6 = matmul(r_j5, rot_y(q6))

    return {
        "J1": (0.0, 0.0, 1.0),
        "J2": matvec(r_base, (0.0, 1.0, 0.0)),
        "J3": matvec(r_j2, (0.0, 1.0, 0.0)),
        "J4": matvec(r_j3, (0.0, 1.0, 0.0)),
        "J5": matvec(r_j4, (1.0, 0.0, 0.0)),
        "J6": matvec(r_j5, (0.0, -1.0, 0.0)),
    }


def parse_float_list(raw: str) -> List[float]:
    try:
        values = [float(item.strip()) for item in raw.split(",")]
    except ValueError as exc:
        raise ValueError("输入格式错误，请使用英文逗号分隔数字。") from exc
    if len(values) != NUM_JOINTS:
        raise ValueError("必须输入6个关节角度。")
    return values


def prompt_angles() -> List[float]:
    while True:
        raw = input("请输入六个关节角度 deg，例如 40,-100,90,10,10,0: ").strip()
        try:
            return parse_float_list(raw)
        except ValueError as exc:
            print(exc)


def read_trajectory(path: Path) -> List[List[float]]:
    trajectory = []
    with path.open("r", encoding="utf-8") as file_obj:
        for line_number, line in enumerate(file_obj, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                trajectory.append(parse_float_list(stripped))
            except ValueError as exc:
                raise ValueError(f"{path} 第 {line_number} 行格式错误: {exc}") from exc
    if not trajectory:
        raise ValueError(f"{path} 中没有有效轨迹点。")
    return trajectory


def calculate_velocity_rows(center_rows: List[Dict[str, Vector]], sample_period: float) -> List[Dict[str, Vector]]:
    velocity_rows = []
    previous = None
    for centers in center_rows:
        row = {}
        for joint_name in JOINT_NAMES:
            if previous is None:
                row[joint_name] = (0.0, 0.0, 0.0)
            else:
                displacement = vsub(centers[joint_name], previous[joint_name])
                row[joint_name] = (
                    displacement[0] / sample_period,
                    displacement[1] / sample_period,
                    displacement[2] / sample_period,
                )
        velocity_rows.append(row)
        previous = centers
    return velocity_rows


def calculate_speed_rows(velocity_rows: List[Dict[str, Vector]]) -> List[Dict[str, float]]:
    speed_rows = []
    for velocities in velocity_rows:
        row = {}
        for joint_name in JOINT_NAMES:
            row[joint_name] = norm(velocities[joint_name])
        speed_rows.append(row)
    return speed_rows


def ensure_output_dir() -> Path:
    output_dir = Path(__file__).resolve().parents[2] / "work" / OUTPUT_DIR_NAME
    output_dir.mkdir(parents=True, exist_ok=True)
    return output_dir


def timestamped_output_path(stem: str, suffix: str) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return ensure_output_dir() / f"{stem}_{timestamp}{suffix}"


def write_trajectory_csv(
    output_path: Path,
    trajectory: List[List[float]],
    center_rows: List[Dict[str, Vector]],
    velocity_rows: List[Dict[str, Vector]],
    speed_rows: List[Dict[str, float]],
    sample_period: float,
) -> None:
    fieldnames = ["time_s"]
    fieldnames.extend(f"q{index}_deg" for index in range(1, NUM_JOINTS + 1))
    for joint_name in JOINT_NAMES:
        fieldnames.extend([f"{joint_name}_x_mm", f"{joint_name}_y_mm", f"{joint_name}_z_mm"])
    for joint_name in JOINT_NAMES:
        fieldnames.extend(
            [
                f"{joint_name}_vx_mm_s",
                f"{joint_name}_vy_mm_s",
                f"{joint_name}_vz_mm_s",
            ]
        )
    for joint_name in JOINT_NAMES:
        fieldnames.append(f"{joint_name}_speed_mm_s")

    with output_path.open("w", encoding="utf-8", newline="") as file_obj:
        writer = csv.DictWriter(file_obj, fieldnames=fieldnames)
        writer.writeheader()
        for row_index, joint_angles in enumerate(trajectory):
            row = {"time_s": f"{row_index * sample_period:.6f}"}
            for joint_index, value in enumerate(joint_angles, start=1):
                row[f"q{joint_index}_deg"] = f"{value:.6f}"
            for joint_name in JOINT_NAMES:
                x_value, y_value, z_value = center_rows[row_index][joint_name]
                row[f"{joint_name}_x_mm"] = f"{x_value:.6f}"
                row[f"{joint_name}_y_mm"] = f"{y_value:.6f}"
                row[f"{joint_name}_z_mm"] = f"{z_value:.6f}"
            for joint_name in JOINT_NAMES:
                vx_value, vy_value, vz_value = velocity_rows[row_index][joint_name]
                row[f"{joint_name}_vx_mm_s"] = f"{vx_value:.6f}"
                row[f"{joint_name}_vy_mm_s"] = f"{vy_value:.6f}"
                row[f"{joint_name}_vz_mm_s"] = f"{vz_value:.6f}"
            for joint_name in JOINT_NAMES:
                row[f"{joint_name}_speed_mm_s"] = f"{speed_rows[row_index][joint_name]:.6f}"
            writer.writerow(row)


def save_speed_plot(output_path: Path, speed_rows: List[Dict[str, float]], sample_period: float) -> None:
    time_values = [index * sample_period for index in range(len(speed_rows))]

    fig, axes = plt.subplots(NUM_JOINTS, 1, figsize=(10, 12), sharex=True)
    axes_list = [axes] if NUM_JOINTS == 1 else list(axes)
    for joint_index, joint_name in enumerate(JOINT_NAMES):
        speeds = [row[joint_name] for row in speed_rows]
        axes_list[joint_index].plot(time_values, speeds, color="#1f77b4", linewidth=1.5)
        axes_list[joint_index].set_ylabel(f"{joint_name} mm/s")
        axes_list[joint_index].grid()

    axes_list[-1].set_xlabel("Time (s)")
    fig.suptitle("Draft Joint Center Speeds")
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def save_velocity_component_plots(
    output_dir: Path,
    velocity_rows: List[Dict[str, Vector]],
    sample_period: float,
) -> List[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    time_values = [index * sample_period for index in range(len(velocity_rows))]
    output_paths = []

    for joint_name in JOINT_NAMES:
        vx_values = [row[joint_name][0] for row in velocity_rows]
        vy_values = [row[joint_name][1] for row in velocity_rows]
        vz_values = [row[joint_name][2] for row in velocity_rows]

        fig, axis = plt.subplots(1, 1, figsize=(10, 4))
        axis.plot(time_values, vx_values, label="vx", color="#1f77b4", linewidth=1.5)
        axis.plot(time_values, vy_values, label="vy", color="#ff7f0e", linewidth=1.5)
        axis.plot(time_values, vz_values, label="vz", color="#2ca02c", linewidth=1.5)
        axis.set_xlabel("Time (s)")
        axis.set_ylabel("Velocity (mm/s)")
        axis.set_title(f"{joint_name} Draft Velocity Components")
        axis.grid()
        axis.legend()
        fig.tight_layout()

        output_path = output_dir / f"{joint_name}_velocity_components.png"
        fig.savefig(output_path, dpi=150)
        plt.close(fig)
        output_paths.append(output_path)

    return output_paths


def print_single_result(joint_angles: List[float]) -> None:
    centers = calculate_joint_centers(joint_angles)
    axes = calculate_joint_axes(joint_angles)
    print("草稿模型计算结果，单位：mm。该模型尚未经过实机或官方参数验证。")
    print("关节中心位置:")
    for joint_name in JOINT_NAMES:
        x_value, y_value, z_value = centers[joint_name]
        print(f"{joint_name}: x={x_value:.3f}, y={y_value:.3f}, z={z_value:.3f}")
    print("关节轴方向单位向量:")
    for joint_name in JOINT_NAMES:
        x_value, y_value, z_value = axes[joint_name]
        print(f"{joint_name}: ax={x_value:.6f}, ay={y_value:.6f}, az={z_value:.6f}")


def process_trajectory(path: Path, sample_period: float) -> Tuple[Path, Path, Path]:
    trajectory = read_trajectory(path)
    center_rows = [calculate_joint_centers(joint_angles) for joint_angles in trajectory]
    velocity_rows = calculate_velocity_rows(center_rows, sample_period)
    speed_rows = calculate_speed_rows(velocity_rows)

    csv_path = timestamped_output_path(f"{path.stem}_joint_centers", ".csv")
    plot_path = csv_path.with_suffix(".png")
    component_plot_dir = csv_path.with_suffix("")
    component_plot_dir = component_plot_dir.with_name(f"{component_plot_dir.name}_velocity_components")
    write_trajectory_csv(csv_path, trajectory, center_rows, velocity_rows, speed_rows, sample_period)
    save_speed_plot(plot_path, speed_rows, sample_period)
    save_velocity_component_plots(component_plot_dir, velocity_rows, sample_period)
    return csv_path, plot_path, component_plot_dir


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="基于草稿尺寸计算 FR5 各关节中心位置和速度。该模型尚未验证。",
    )
    parser.add_argument(
        "--angles",
        help="单组关节角度，单位 deg，例如 40,-100,90,10,10,0。",
    )
    parser.add_argument(
        "--trajectory",
        type=Path,
        help="六关节轨迹 txt 文件路径。无表头，每行6列，单位 deg。",
    )
    parser.add_argument(
        "--sample-period",
        type=float,
        default=SAMPLE_PERIOD,
        help=f"轨迹采样周期，默认 {SAMPLE_PERIOD} 秒。",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.sample_period <= 0:
        raise ValueError("采样周期必须大于0。")

    if args.angles and args.trajectory:
        raise ValueError("--angles 和 --trajectory 不能同时使用。")

    if args.trajectory:
        csv_path, plot_path, component_plot_dir = process_trajectory(args.trajectory, args.sample_period)
        print("草稿模型计算完成。该模型尚未经过实机或官方参数验证。")
        print(f"已生成关节中心与速度 CSV: {csv_path}")
        print(f"已生成关节中心合速度图片: {plot_path}")
        print(f"已生成关节中心 XYZ 速度分量图片文件夹: {component_plot_dir}")
        print(f"采样周期: {args.sample_period} 秒")
        return

    joint_angles = parse_float_list(args.angles) if args.angles else prompt_angles()
    print_single_result(joint_angles)


if __name__ == "__main__":
    main()
