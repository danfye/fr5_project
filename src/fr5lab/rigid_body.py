"""Base-point method of 实验指导书 v14 §4.2: velocity and acceleration of a point on the arm.

A point P moved by joints J1..Jn gets one contribution per joint (式 4.2-1c):

    v_P = sum_i  qd_i e_i x (P - C_i)

where C_i and e_i are the centre and axis of joint i. Differentiating gives the
multi-joint acceleration (式 4.2-9):

    a_P = J qdd + Jdot qd
    J qdd    = sum_i qdd_i e_i x (P - C_i)
    Jdot qd  = sum_i qd_i [ (w_(i-1) x e_i) x (P - C_i) + e_i x (v_P - v_Ci) ]

w_(i-1) is the angular velocity of the link that carries axis i, and v_Ci is the
velocity of centre C_i. When only joint k moves, J qdd is the tangential term
qdd e x r and Jdot qd reduces to the normal term qd^2 e x (e x r) (式 4.2-6/4.2-7).

Inputs are in the units of the experiment: mm, deg/s and deg/s^2. Outputs are in
mm/s, mm/s^2 and rad/s.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from fr5lab.model import NUM_JOINTS, Pose, moving_joint_count


@dataclass(frozen=True)
class PointMotion:
    """Kinematics of one point at one instant."""

    position: np.ndarray        # mm
    velocity: np.ndarray        # mm/s
    acceleration: np.ndarray    # mm/s^2
    velocity_terms: np.ndarray  # (n, 3) mm/s, contribution of each moving joint, 式 4.2-1c
    tangential: np.ndarray      # J qdd, mm/s^2
    bias: np.ndarray            # Jdot qd, mm/s^2


@dataclass(frozen=True)
class SingleJointTerms:
    """Tangential and normal acceleration of a point turned by one joint (式 4.2-6/4.2-7)."""

    radius: float               # distance from the point to the joint axis, mm
    tangential: np.ndarray      # qdd e x r, mm/s^2
    normal: np.ndarray          # qd^2 e x (e x r), points towards the axis, mm/s^2


def _rates_rad(rates_deg: Sequence[float]) -> np.ndarray:
    values = np.radians(np.asarray(rates_deg, dtype=float))
    if values.shape != (NUM_JOINTS,):
        raise ValueError("必须提供 6 个关节的角速度/角加速度。")
    return values


def link_angular_velocities(pose: Pose, qd_deg_s: Sequence[float]) -> np.ndarray:
    """Angular velocity (rad/s) of the link turned by each joint: row i = sum_(j<=i) qd_j e_j."""
    relative = _rates_rad(qd_deg_s)[:, None] * pose.axes
    return np.cumsum(relative, axis=0)


def point_motion(
    pose: Pose,
    qd_deg_s: Sequence[float],
    qdd_deg_s2: Sequence[float],
    point: str = "J4",
) -> PointMotion:
    """Velocity and acceleration of a joint centre, the flange or the TCP (default J4 centre)."""
    count = moving_joint_count(point)
    position = pose.point(point)
    qd = _rates_rad(qd_deg_s)[:count]
    qdd = _rates_rad(qdd_deg_s2)[:count]
    axes = pose.axes[:count]
    centers = pose.centers[:count]

    relative = qd[:, None] * axes                        # qd_i e_i
    carrier_omega = np.cumsum(relative, axis=0) - relative  # w_(i-1)
    arms = position - centers                            # P - C_i
    velocity_terms = np.cross(relative, arms)
    velocity = velocity_terms.sum(axis=0)
    center_velocities = np.array(
        [np.cross(relative[:index], centers[index] - centers[:index]).sum(axis=0) for index in range(count)]
    ).reshape(count, 3)
    tangential = np.cross(qdd[:, None] * axes, arms).sum(axis=0)
    bias = (
        np.cross(np.cross(carrier_omega, relative), arms)
        + np.cross(relative, velocity - center_velocities)
    ).sum(axis=0)
    return PointMotion(
        position=position,
        velocity=velocity,
        acceleration=tangential + bias,
        velocity_terms=velocity_terms,
        tangential=tangential,
        bias=bias,
    )


def single_joint_terms(
    pose: Pose,
    joint_index: int,
    qd_deg_s: float,
    qdd_deg_s2: float,
    point: str = "J4",
) -> SingleJointTerms:
    """Tangential and normal acceleration of a point when only joint joint_index (0-based) moves."""
    if not 0 <= joint_index < moving_joint_count(point):
        raise ValueError(f"J{joint_index + 1} 不带动目标点 {point}。")
    axis = pose.axes[joint_index]
    arm = pose.point(point) - pose.centers[joint_index]
    qd = np.radians(qd_deg_s)
    qdd = np.radians(qdd_deg_s2)
    return SingleJointTerms(
        radius=float(np.linalg.norm(np.cross(axis, arm))),
        tangential=qdd * np.cross(axis, arm),
        normal=qd * qd * np.cross(axis, np.cross(axis, arm)),
    )
