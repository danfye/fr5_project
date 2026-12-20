"""Theoretical joint-centre kinematics along a joint trajectory, by the base-point method.

For every sample the joint centres come from forward kinematics. Their velocities
and accelerations come from fr5lab.rigid_body with the trajectory's joint rates:
analytic for web-input and trapezoid trajectories, central differences otherwise.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from fr5lab.data import KinematicsTable, write_kinematics_csv
from fr5lab.model import JOINT_NAMES, NUM_JOINTS, forward_kinematics
from fr5lab.plotting.diagnostics import Panel, Series, save_single, save_stack
from fr5lab.rigid_body import link_angular_velocities, point_motion
from fr5lab.trajectory import JointTrajectory

THEORY_CSV = "theoretical_joint_centers.csv"
SPEED_PLOT = "theoretical_joint_center_speeds.png"
COMPONENT_PLOT_DIR = "theoretical_joint_center_velocity_components"
JOINT_ANGLE_PLOT = "ideal_joint_angles.png"


def joint_center_table(trajectory: JointTrajectory) -> KinematicsTable:
    count = len(trajectory.q_deg)
    centers = np.empty((count, NUM_JOINTS, 3))
    velocities = np.empty((count, NUM_JOINTS, 3))
    accelerations = np.empty((count, NUM_JOINTS, 3))
    omegas = np.empty((count, NUM_JOINTS, 3))
    for row, (q, qd, qdd) in enumerate(zip(trajectory.q_deg, trajectory.qd_deg_s, trajectory.qdd_deg_s2)):
        pose = forward_kinematics(q)
        for joint, name in enumerate(JOINT_NAMES):
            motion = point_motion(pose, qd, qdd, name)
            velocities[row, joint] = motion.velocity
            accelerations[row, joint] = motion.acceleration
        centers[row] = pose.centers
        omegas[row] = link_angular_velocities(pose, qd)
    return KinematicsTable(
        time_s=trajectory.time_s,
        q_deg=trajectory.q_deg,
        qd_deg_s=trajectory.qd_deg_s,
        centers_mm=centers,
        velocities_mm_s=velocities,
        omegas_rad_s=omegas,
        qdd_deg_s2=trajectory.qdd_deg_s2,
        accelerations_mm_s2=accelerations,
    )


def save_joint_angle_plot(path: Path, trajectory: JointTrajectory) -> None:
    save_stack(path, [Panel(f"{name} 关节角 (°)", [Series(trajectory.time_s, trajectory.q_deg[:, joint], "theory",
                                                      "规划关节角" if joint == 0 else "")])
                      for joint, name in enumerate(JOINT_NAMES)])


def save_speed_plot(path: Path, table: KinematicsTable) -> None:
    speeds = np.linalg.norm(table.velocities_mm_s, axis=2)
    save_stack(path, [Panel(f"{name} |v| (mm/s)", [Series(table.time_s, speeds[:, joint], "theory",
                                                           "理论（基点法）" if joint == 0 else "")])
                      for joint, name in enumerate(JOINT_NAMES)])


def save_velocity_component_plots(directory: Path, table: KinematicsTable) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for joint, name in enumerate(JOINT_NAMES):
        save_single(directory / f"{name}_velocity_components.png", f"{name} 理论速度分量 (mm/s)",
                    [Series(table.time_s, table.velocities_mm_s[:, joint, k], "series", f"{axis} 分量", k)
                     for k, axis in enumerate("xyz")], legend_ncol=3)


def write_theory_outputs(output_dir: Path, trajectory: JointTrajectory) -> Path:
    """Write the theory CSV and its plots into output_dir and return the CSV path."""
    table = joint_center_table(trajectory)
    csv_path = output_dir / THEORY_CSV
    write_kinematics_csv(csv_path, table)
    save_joint_angle_plot(output_dir / JOINT_ANGLE_PLOT, trajectory)
    save_speed_plot(output_dir / SPEED_PLOT, table)
    save_velocity_component_plots(output_dir / COMPONENT_PLOT_DIR, table)
    return csv_path
