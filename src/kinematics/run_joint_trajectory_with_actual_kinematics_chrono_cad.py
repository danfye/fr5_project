#!/usr/bin/env python3
"""Actual kinematics pipeline aligned with the calibrated joint-center model."""

from datetime import datetime
from math import radians
from pathlib import Path

import run_joint_trajectory_with_actual_kinematics as _base

from calculate_fr5_joint_centers_chrono_cad import (
    JOINT_NAMES,
    calculate_joint_axes,
    calculate_joint_centers,
    norm,
)


def _save_metadata(
    path: Path,
    trajectory_path: Path,
    robot_ip: str,
    global_speed: float,
    trajectory,
    sample_count: int,
) -> None:
    path.write_text(
        "\n".join(
            [
                "运动学实际结果元数据",
                "",
                "说明：关节中心位置和速度基于 calculate_fr5_joint_centers_chrono_cad.py 已确认关节中心模型。",
                f"轨迹文件: {trajectory_path}",
                f"机械臂 IP: {robot_ip}",
                f"全局速度百分比: {global_speed}",
                f"轨迹点数量: {len(trajectory)}",
                f"采集样本数: {sample_count}",
                f"轨迹起点: {trajectory[0].tolist()}",
                f"轨迹终点: {trajectory[-1].tolist()}",
                f"ServoJ cmdT: {_base.CMD_T}",
                f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )


def _calculate_absolute_omega_rows(samples, angle_velocity_samples):
    omega_rows = []
    for row_index, (_, joint_angles) in enumerate(samples):
        axes = calculate_joint_axes(joint_angles)
        row = {}
        omega = [0.0, 0.0, 0.0]
        for joint_index, joint_name in enumerate(JOINT_NAMES):
            joint_velocity_rad_s = radians(angle_velocity_samples[row_index][1][joint_index])
            axis = axes[joint_name]
            omega[0] += axis[0] * joint_velocity_rad_s
            omega[1] += axis[1] * joint_velocity_rad_s
            omega[2] += axis[2] * joint_velocity_rad_s
            row[joint_name] = (omega[0], omega[1], omega[2], norm((omega[0], omega[1], omega[2])))
        omega_rows.append(row)
    return omega_rows


def _save_actual_kinematics_csv(
    path: Path,
    samples,
    angle_velocity_samples,
    center_rows,
    center_velocity_rows,
    center_speed_rows,
) -> None:
    fieldnames = ["time_s"]
    fieldnames.extend(f"q{index}_deg" for index in range(1, _base.NUM_JOINTS + 1))
    fieldnames.extend(f"q{index}_deg_s" for index in range(1, _base.NUM_JOINTS + 1))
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

    omega_rows = _calculate_absolute_omega_rows(samples, angle_velocity_samples)

    import csv

    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row_index, (current_t, joint_angles) in enumerate(samples):
            row = {"time_s": f"{current_t:.6f}"}
            for joint_index, value in enumerate(joint_angles, start=1):
                row[f"q{joint_index}_deg"] = f"{value:.6f}"
            for joint_index, value in enumerate(angle_velocity_samples[row_index][1], start=1):
                row[f"q{joint_index}_deg_s"] = f"{value:.6f}"
            for joint_name in JOINT_NAMES:
                x_value, y_value, z_value = center_rows[row_index][joint_name]
                row[f"{joint_name}_x_mm"] = f"{x_value:.6f}"
                row[f"{joint_name}_y_mm"] = f"{y_value:.6f}"
                row[f"{joint_name}_z_mm"] = f"{z_value:.6f}"
            for joint_name in JOINT_NAMES:
                vx_value, vy_value, vz_value = center_velocity_rows[row_index][joint_name]
                row[f"{joint_name}_vx_mm_s"] = f"{vx_value:.6f}"
                row[f"{joint_name}_vy_mm_s"] = f"{vy_value:.6f}"
                row[f"{joint_name}_vz_mm_s"] = f"{vz_value:.6f}"
            for joint_name in JOINT_NAMES:
                row[f"{joint_name}_speed_mm_s"] = f"{center_speed_rows[row_index][joint_name]:.6f}"
            for joint_name in JOINT_NAMES:
                omega_x, omega_y, omega_z, omega_norm = omega_rows[row_index][joint_name]
                row[f"{joint_name}_absolute_omega_x_rad_s"] = f"{omega_x:.9f}"
                row[f"{joint_name}_absolute_omega_y_rad_s"] = f"{omega_y:.9f}"
                row[f"{joint_name}_absolute_omega_z_rad_s"] = f"{omega_z:.9f}"
                row[f"{joint_name}_absolute_omega_norm_rad_s"] = f"{omega_norm:.9f}"
            writer.writerow(row)


_base.calculate_joint_centers = calculate_joint_centers
_base.calculate_joint_axes = calculate_joint_axes
_base.save_metadata = _save_metadata
_base.save_actual_kinematics_csv = _save_actual_kinematics_csv

AXIS_POS = _base.AXIS_POS
AXES_ID = _base.AXES_ID
AXES_TYPE = _base.AXES_TYPE
CMD_T = _base.CMD_T
CMD_TYPE = _base.CMD_TYPE
GLOBAL_SPEED = _base.GLOBAL_SPEED
INSTALL_TYPE = _base.INSTALL_TYPE
LOAD_NUM = _base.LOAD_NUM
ROBOT_ARM_IP = _base.ROBOT_ARM_IP
TCP = _base.TCP
TOOL_ID = _base.TOOL_ID
USER_ID = _base.USER_ID
ActualJointCollector = _base.ActualJointCollector
configure_tool = _base.configure_tool
save_all_results = _base.save_all_results
