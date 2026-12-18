"""FR5 joint-centre model and forward kinematics.

Each joint centre is the point where the joint axis meets the link centre line
(实验指导书 v14 §4.2). The base frame is the controller base frame. Lengths are in
mm and joint angles in degrees with the controller sign convention: joint i turns
by +q_i about its axis e_i.

Forward kinematics is the product of exponentials. Joint i turns everything
downstream of it about its current axis through its current centre, applied from
J1 to J6.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

NUM_JOINTS = 6
JOINT_NAMES = tuple(f"J{index}" for index in range(1, NUM_JOINTS + 1))

# Joint centres (mm) and axes at q = 0.
ZERO_CENTERS_MM = np.array(
    [
        [0.0, 0.0, 152.0],
        [0.0, -138.0, 152.0],
        [-425.0, -138.0, 152.0],
        [-820.0, 0.0, 152.0],
        [-820.0, -102.0, 152.0],
        [-820.0, -102.0, 50.0],
    ]
)
ZERO_AXES = np.array(
    [
        [0.0, 0.0, 1.0],
        [0.0, -1.0, 0.0],
        [0.0, -1.0, 0.0],
        [0.0, -1.0, 0.0],
        [0.0, 0.0, -1.0],
        [0.0, -1.0, 0.0],
    ]
)

# Controller soft limits (deg); every pose sent to the arm must lie inside them.
JOINT_LIMITS_DEG = (
    (-175.0, 175.0),
    (-265.0, 85.0),
    (-160.0, 160.0),
    (-265.0, 85.0),
    (-175.0, 175.0),
    (-175.0, 175.0),
)

# The flange centre lies on the J6 axis 100 mm beyond the J6 centre. The tool centre
# point lies a further 195.36 mm out (the tool set with SetToolCoord). Both match the
# controller's flange_cur_pos and tl_cur_pos to 0.01 mm in
# work/verified/real_arm_20261217/probe_v394_layout/state_20004.csv.
J6_TO_FLANGE_MM = 100.0
TOOL_LENGTH_MM = 195.36

POINT_NAMES = JOINT_NAMES + ("flange", "tcp")


def rotation_matrix(axis: Sequence[float], angle_rad: float) -> np.ndarray:
    """Rotation by angle_rad about the unit vector axis (Rodrigues' formula)."""
    x, y, z = axis
    cross = np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])
    return np.eye(3) + np.sin(angle_rad) * cross + (1.0 - np.cos(angle_rad)) * (cross @ cross)


def moving_joint_count(point: str) -> int:
    """Number of joints, counted from J1, whose rotation moves the point.

    Joint centre Jk lies on the Jk axis, so it moves with J1..J(k-1) only. The flange
    and the tool centre point move with all six joints.
    """
    if point in JOINT_NAMES:
        return JOINT_NAMES.index(point)
    if point in ("flange", "tcp"):
        return NUM_JOINTS
    raise ValueError(f"未知的目标点 {point!r}，可选 {', '.join(POINT_NAMES)}。")


@dataclass(frozen=True)
class Pose:
    """Joint centres (mm) and joint axes (unit vectors) at one configuration, rows J1..J6."""

    q_deg: np.ndarray
    centers: np.ndarray
    axes: np.ndarray

    def point(self, name: str) -> np.ndarray:
        """Position (mm) of a joint centre, the flange centre or the tool centre point."""
        moving_joint_count(name)
        if name == "flange":
            return self.centers[5] + J6_TO_FLANGE_MM * self.axes[5]
        if name == "tcp":
            return self.centers[5] + (J6_TO_FLANGE_MM + TOOL_LENGTH_MM) * self.axes[5]
        return self.centers[JOINT_NAMES.index(name)]


def forward_kinematics(q_deg: Sequence[float]) -> Pose:
    """Joint centres and axes for joint angles q_deg (controller convention, degrees)."""
    q = np.asarray(q_deg, dtype=float)
    if q.shape != (NUM_JOINTS,):
        raise ValueError("必须提供 6 个关节角。")
    centers = np.empty((NUM_JOINTS, 3))
    axes = np.empty((NUM_JOINTS, 3))
    # Rigid motion x -> rotation @ x + translation produced by the joints before joint i.
    rotation = np.eye(3)
    translation = np.zeros(3)
    for index in range(NUM_JOINTS):
        centers[index] = rotation @ ZERO_CENTERS_MM[index] + translation
        axes[index] = rotation @ ZERO_AXES[index]
        joint_rotation = rotation_matrix(ZERO_AXES[index], np.radians(q[index]))
        translation = rotation @ (ZERO_CENTERS_MM[index] - joint_rotation @ ZERO_CENTERS_MM[index]) + translation
        rotation = rotation @ joint_rotation
    return Pose(q_deg=q, centers=centers, axes=axes)
