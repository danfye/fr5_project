#!/usr/bin/env python3
"""FR5 joint-center kinematics aligned with the calibrated web model.

The teaching CSV and the 8093 web-control Chrono binary now report calibrated
joint centers: each point is the intersection between the joint rotation axis
and the link centerline.  J3 is still flipped from the web/controller
convention to the Chrono internal convention.
"""

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime
from math import acos, cos, degrees, radians, sin, sqrt
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SAMPLE_PERIOD = 0.008
NUM_JOINTS = 6
OUTPUT_DIR_NAME = "运动学计算结果"
JOINT_NAMES = [f"J{index}" for index in range(1, NUM_JOINTS + 1)]
Vector = Tuple[float, float, float]
Quaternion = Tuple[float, float, float, float]

CHRONO_DH_ORIGIN_X_MM = 17.017112
CHRONO_DH_ORIGIN_Y_MM = 722.390424
CHRONO_DH_ORIGIN_Z_MM = 39.200295
KINEMATICS_J1_Z_MM = 152.0
UI_TO_CHRONO_JOINT_SIGNS = (1.0, 1.0, -1.0, 1.0, 1.0, 1.0)

KINEMATICS_CONFIRMED_ZERO_CENTERS_MM: Dict[str, Vector] = {
    "J1": (0.0, 0.0, 152.0),
    "J2": (0.0, -138.0, 152.0),
    "J3": (-425.0, -138.0, 152.0),
    "J4": (-820.0, 0.0, 152.0),
    "J5": (-820.0, -102.0, 152.0),
    "J6": (-820.0, -102.0, 50.0),
}


@dataclass(frozen=True)
class JointSeed:
    name: str
    parent_child: int
    child_child: int
    point_mm: Vector
    rotation: Quaternion


def vadd(left: Vector, right: Vector) -> Vector:
    return (left[0] + right[0], left[1] + right[1], left[2] + right[2])


def vsub(left: Vector, right: Vector) -> Vector:
    return (left[0] - right[0], left[1] - right[1], left[2] - right[2])


def vmul(vector: Vector, scalar: float) -> Vector:
    return (vector[0] * scalar, vector[1] * scalar, vector[2] * scalar)


def norm(vector: Vector) -> float:
    return sqrt(vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2)


def normalize_vector(vector: Vector) -> Vector:
    value = norm(vector)
    if value < 1e-14:
        raise ValueError("Cannot normalize near-zero vector.")
    return (vector[0] / value, vector[1] / value, vector[2] / value)


def quat_normalize(quat: Quaternion) -> Quaternion:
    value = sqrt(quat[0] ** 2 + quat[1] ** 2 + quat[2] ** 2 + quat[3] ** 2)
    if value < 1e-14:
        raise ValueError("Cannot normalize near-zero quaternion.")
    return (quat[0] / value, quat[1] / value, quat[2] / value, quat[3] / value)


def quat_multiply(left: Quaternion, right: Quaternion) -> Quaternion:
    lw, lx, ly, lz = left
    rw, rx, ry, rz = right
    return quat_normalize(
        (
            lw * rw - lx * rx - ly * ry - lz * rz,
            lw * rx + lx * rw + ly * rz - lz * ry,
            lw * ry - lx * rz + ly * rw + lz * rx,
            lw * rz + lx * ry - ly * rx + lz * rw,
        )
    )


def quat_conjugate(quat: Quaternion) -> Quaternion:
    return (quat[0], -quat[1], -quat[2], -quat[3])


def quat_rotate(quat: Quaternion, vector: Vector) -> Vector:
    quat = quat_normalize(quat)
    pure = (0.0, vector[0], vector[1], vector[2])
    rotated = quat_multiply_no_normalize(quat_multiply_no_normalize(quat, pure), quat_conjugate(quat))
    return (rotated[1], rotated[2], rotated[3])


def quat_multiply_no_normalize(left: Quaternion, right: Quaternion) -> Quaternion:
    lw, lx, ly, lz = left
    rw, rx, ry, rz = right
    return (
        lw * rw - lx * rx - ly * ry - lz * rz,
        lw * rx + lx * rw + ly * rz - lz * ry,
        lw * ry - lx * rz + ly * rw + lz * rx,
        lw * rz + lx * ry - ly * rx + lz * rw,
    )


def quat_from_axis_angle(axis: Vector, angle_rad: float) -> Quaternion:
    axis = normalize_vector(axis)
    half = 0.5 * angle_rad
    scale = sin(half)
    return quat_normalize((cos(half), axis[0] * scale, axis[1] * scale, axis[2] * scale))


def rotate_point_around_world_axis(point: Vector, pivot: Vector, delta_rot: Quaternion) -> Vector:
    return vadd(pivot, quat_rotate(delta_rot, vsub(point, pivot)))


def joint_axis_world(seed: JointSeed) -> Vector:
    return normalize_vector(quat_rotate(seed.rotation, (0.0, 0.0, 1.0)))


def kinematics_point_to_chrono(point_mm: Vector) -> Vector:
    return (
        CHRONO_DH_ORIGIN_X_MM - point_mm[1],
        point_mm[2] - KINEMATICS_J1_Z_MM + CHRONO_DH_ORIGIN_Y_MM,
        CHRONO_DH_ORIGIN_Z_MM - point_mm[0],
    )


def make_legacy_cad_face_probe_joint_seeds() -> List[JointSeed]:
    h = 0.7071067811865476
    return [
        JointSeed("J1", 1, 2, (17.017112, 722.390424, 39.200295), (h, -h, 0.0, 0.0)),
        JointSeed("J2", 2, 3, (78.017127, 773.999994, 39.200295), (h, 0.0, h, 0.0)),
        JointSeed("J3", 3, 4, (216.017127, 773.999994, 464.200325), (h, 0.0, -h, 0.0)),
        JointSeed("J4", 4, 5, (70.017131, 773.999994, 859.200327), (h, 0.0, h, 0.0)),
        JointSeed("J5", 5, 6, (119.017132, 827.000000, 859.200323), (h, h, 0.0, 0.0)),
        JointSeed("J6", 6, 7, (66.017136, 672.000002, 859.200323), (h, 0.0, h, 0.0)),
    ]


def make_confirmed_joint_center_seeds() -> List[JointSeed]:
    h = 0.7071067811865476
    rotations = {
        "J1": (h, -h, 0.0, 0.0),
        "J2": (h, 0.0, h, 0.0),
        "J3": (h, 0.0, -h, 0.0),
        "J4": (h, 0.0, h, 0.0),
        "J5": (h, h, 0.0, 0.0),
        "J6": (h, 0.0, h, 0.0),
    }
    return [
        JointSeed(
            joint_name,
            index,
            index + 1,
            kinematics_point_to_chrono(KINEMATICS_CONFIRMED_ZERO_CENTERS_MM[joint_name]),
            rotations[joint_name],
        )
        for index, joint_name in enumerate(JOINT_NAMES, start=1)
    ]


def make_cad_face_probe_joint_seeds() -> List[JointSeed]:
    return make_confirmed_joint_center_seeds()


def web_angles_to_chrono_internal(joint_angles_deg: Sequence[float]) -> List[float]:
    if len(joint_angles_deg) != NUM_JOINTS:
        raise ValueError("必须提供6个关节角度。")
    return [
        float(joint_angles_deg[index]) * UI_TO_CHRONO_JOINT_SIGNS[index]
        for index in range(NUM_JOINTS)
    ]


def apply_chrono_joint_pose(joint_angles_deg: Sequence[float]) -> List[JointSeed]:
    seeds = make_cad_face_probe_joint_seeds()
    internal_angles = web_angles_to_chrono_internal(joint_angles_deg)

    for joint_index, angle_deg in enumerate(internal_angles):
        angle_rad = radians(angle_deg)
        if abs(angle_rad) < 1e-14:
            continue

        active = seeds[joint_index]
        pivot = active.point_mm
        axis = joint_axis_world(active)
        delta_rot = quat_from_axis_angle(axis, angle_rad)

        for downstream in range(joint_index + 1, NUM_JOINTS):
            seed = seeds[downstream]
            seeds[downstream] = JointSeed(
                seed.name,
                seed.parent_child,
                seed.child_child,
                rotate_point_around_world_axis(seed.point_mm, pivot, delta_rot),
                quat_multiply(delta_rot, seed.rotation),
            )

    return seeds


def chrono_point_to_kinematics(point_mm: Vector) -> Vector:
    return (
        CHRONO_DH_ORIGIN_Z_MM - point_mm[2],
        CHRONO_DH_ORIGIN_X_MM - point_mm[0],
        point_mm[1] - CHRONO_DH_ORIGIN_Y_MM + KINEMATICS_J1_Z_MM,
    )


def chrono_vector_to_kinematics(vector: Vector) -> Vector:
    return (-vector[2], -vector[0], vector[1])


def calculate_joint_centers(joint_angles: Sequence[float]) -> Dict[str, Vector]:
    seeds = apply_chrono_joint_pose(joint_angles)
    return {seed.name: chrono_point_to_kinematics(seed.point_mm) for seed in seeds}


def calculate_joint_axes(joint_angles: Sequence[float]) -> Dict[str, Vector]:
    seeds = apply_chrono_joint_pose(joint_angles)
    axes = {}
    for index, seed in enumerate(seeds):
        internal_axis = chrono_vector_to_kinematics(joint_axis_world(seed))
        axes[seed.name] = vmul(internal_axis, UI_TO_CHRONO_JOINT_SIGNS[index])
    return axes


def calculate_joint_angle_velocity_rows(
    trajectory: Sequence[Sequence[float]],
    sample_period: float,
) -> List[List[float]]:
    velocity_rows: List[List[float]] = []
    previous = None
    for joint_angles in trajectory:
        if previous is None:
            velocity_rows.append([0.0] * NUM_JOINTS)
        else:
            velocity_rows.append(
                [
                    (float(joint_angles[index]) - float(previous[index])) / sample_period
                    for index in range(NUM_JOINTS)
                ]
            )
        previous = joint_angles
    return velocity_rows


def calculate_absolute_omega_rows(
    trajectory: Sequence[Sequence[float]],
    joint_angle_velocity_rows: Sequence[Sequence[float]],
) -> List[Dict[str, Vector]]:
    omega_rows = []
    for joint_angles, joint_velocities_deg_s in zip(trajectory, joint_angle_velocity_rows):
        axes = calculate_joint_axes(joint_angles)
        omega = [0.0, 0.0, 0.0]
        row = {}
        for joint_index, joint_name in enumerate(JOINT_NAMES):
            joint_velocity_rad_s = radians(float(joint_velocities_deg_s[joint_index]))
            axis = axes[joint_name]
            omega[0] += axis[0] * joint_velocity_rad_s
            omega[1] += axis[1] * joint_velocity_rad_s
            omega[2] += axis[2] * joint_velocity_rad_s
            row[joint_name] = (omega[0], omega[1], omega[2])
        omega_rows.append(row)
    return omega_rows


def calculate_velocity_rows(
    center_rows: List[Dict[str, Vector]],
    sample_period: float,
) -> List[Dict[str, Vector]]:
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
    joint_angle_velocity_rows = calculate_joint_angle_velocity_rows(trajectory, sample_period)
    omega_rows = calculate_absolute_omega_rows(trajectory, joint_angle_velocity_rows)

    fieldnames = ["time_s"]
    fieldnames.extend(f"q{index}_deg" for index in range(1, NUM_JOINTS + 1))
    fieldnames.extend(f"q{index}_deg_s" for index in range(1, NUM_JOINTS + 1))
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
    for joint_name in JOINT_NAMES:
        fieldnames.extend(
            [
                f"{joint_name}_absolute_omega_x_rad_s",
                f"{joint_name}_absolute_omega_y_rad_s",
                f"{joint_name}_absolute_omega_z_rad_s",
                f"{joint_name}_absolute_omega_norm_rad_s",
            ]
        )

    with output_path.open("w", encoding="utf-8", newline="") as file_obj:
        writer = csv.DictWriter(file_obj, fieldnames=fieldnames)
        writer.writeheader()
        for row_index, joint_angles in enumerate(trajectory):
            row = {"time_s": f"{row_index * sample_period:.6f}"}
            for joint_index, value in enumerate(joint_angles, start=1):
                row[f"q{joint_index}_deg"] = f"{value:.6f}"
            for joint_index, value in enumerate(joint_angle_velocity_rows[row_index], start=1):
                row[f"q{joint_index}_deg_s"] = f"{value:.6f}"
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
            for joint_name in JOINT_NAMES:
                omega_x, omega_y, omega_z = omega_rows[row_index][joint_name]
                row[f"{joint_name}_absolute_omega_x_rad_s"] = f"{omega_x:.9f}"
                row[f"{joint_name}_absolute_omega_y_rad_s"] = f"{omega_y:.9f}"
                row[f"{joint_name}_absolute_omega_z_rad_s"] = f"{omega_z:.9f}"
                row[f"{joint_name}_absolute_omega_norm_rad_s"] = f"{norm((omega_x, omega_y, omega_z)):.9f}"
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
    fig.suptitle("Calibrated Joint Center Speeds")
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
        axis.set_title(f"{joint_name} Calibrated Joint Center Velocity Components")
        axis.grid()
        axis.legend()
        fig.tight_layout()

        output_path = output_dir / f"{joint_name}_velocity_components.png"
        fig.savefig(output_path, dpi=150)
        plt.close(fig)
        output_paths.append(output_path)

    return output_paths


def parse_float_list(raw: str) -> List[float]:
    try:
        values = [float(item.strip()) for item in raw.split(",")]
    except ValueError as exc:
        raise ValueError("输入格式错误，请使用英文逗号分隔数字。") from exc
    if len(values) != NUM_JOINTS:
        raise ValueError("必须输入6个关节角度。")
    return values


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


def process_trajectory(path: Path, sample_period: float) -> Tuple[Path, Path, Path]:
    trajectory = read_trajectory(path)
    center_rows = [calculate_joint_centers(joint_angles) for joint_angles in trajectory]
    velocity_rows = calculate_velocity_rows(center_rows, sample_period)
    speed_rows = calculate_speed_rows(velocity_rows)

    csv_path = timestamped_output_path(f"{path.stem}_chrono_cad_joint_centers", ".csv")
    plot_path = csv_path.with_suffix(".png")
    component_plot_dir = csv_path.with_suffix("")
    component_plot_dir = component_plot_dir.with_name(f"{component_plot_dir.name}_velocity_components")
    write_trajectory_csv(csv_path, trajectory, center_rows, velocity_rows, speed_rows, sample_period)
    save_speed_plot(plot_path, speed_rows, sample_period)
    save_velocity_component_plots(component_plot_dir, velocity_rows, sample_period)
    return csv_path, plot_path, component_plot_dir


def print_single_result(joint_angles: List[float]) -> None:
    centers = calculate_joint_centers(joint_angles)
    axes = calculate_joint_axes(joint_angles)
    print("Calibrated joint-center model result, unit: mm.")
    print("Joint centers:")
    for joint_name in JOINT_NAMES:
        x_value, y_value, z_value = centers[joint_name]
        print(f"{joint_name}: x={x_value:.3f}, y={y_value:.3f}, z={z_value:.3f}")
    print("Joint axes in web/controller positive direction:")
    for joint_name in JOINT_NAMES:
        x_value, y_value, z_value = axes[joint_name]
        print(f"{joint_name}: ax={x_value:.6f}, ay={y_value:.6f}, az={z_value:.6f}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="使用已确认关节中心点计算 FR5 关节中心和速度。",
    )
    parser.add_argument(
        "--angles",
        help="单组 web/controller 关节角度，单位 deg，例如 0,-90,90,0,0,0。",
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
        print("Calibrated joint-center model calculation finished.")
        print(f"CSV: {csv_path}")
        print(f"Speed plot: {plot_path}")
        print(f"Velocity component plot dir: {component_plot_dir}")
        return

    joint_angles = parse_float_list(args.angles) if args.angles else parse_float_list(input("angles deg: ").strip())
    print_single_result(joint_angles)


if __name__ == "__main__":
    main()
