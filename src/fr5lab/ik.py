"""Inverse kinematics: joint angles that put the flange at a wanted place with a wanted orientation.

Newton's method on the model of :mod:`fr5lab.model` with the geometric Jacobian, so nothing has to be asked
of the controller. The flange frame is that of ``ft.flange_rotation``. :func:`solve` finds one pose from a
start; :func:`follow` a whole path, each point from the one before it, so the arm never changes its branch.
"""
from __future__ import annotations

from typing import Sequence, Tuple

import numpy as np

from fr5lab import ft
from fr5lab.model import JOINT_LIMITS_DEG, NUM_JOINTS, ZERO_AXES, ZERO_CENTERS_MM, forward_kinematics

# A turn by one radian counts like this many millimetres.
_ARM_MM = 200.0
POSITION_MM, ANGLE_RAD = 1e-6, 1e-9         # solved this closely
_ZERO_POINT_MM = forward_kinematics([0.0] * NUM_JOINTS).point("flange")
_ZERO_ROTATION = ft.flange_rotation([0.0] * NUM_JOINTS)
_CROSS = np.array([[[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]] for x, y, z in ZERO_AXES])
LOW_DEG, HIGH_DEG = np.array(JOINT_LIMITS_DEG).T


def flange(q_deg: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Points (N, 3) in mm, axes as columns (N, 3, 3) and Jacobians (N, 6, 6) of the flange at N poses.

    The Jacobian takes joint rates in rad/s to the velocity of the flange centre (mm/s) and the angular velocity.
    """
    q = np.radians(np.atleast_2d(np.asarray(q_deg, dtype=float)))
    count = len(q)
    rotation, translation = np.tile(np.eye(3), (count, 1, 1)), np.zeros((count, 3))
    centers, axes = np.empty((count, NUM_JOINTS, 3)), np.empty((count, NUM_JOINTS, 3))
    for joint in range(NUM_JOINTS):
        center = ZERO_CENTERS_MM[joint]
        centers[:, joint] = rotation @ center + translation
        axes[:, joint] = rotation @ ZERO_AXES[joint]
        sine, cosine = np.sin(q[:, joint])[:, None, None], np.cos(q[:, joint])[:, None, None]
        turn = np.eye(3) + sine * _CROSS[joint] + (1.0 - cosine) * (_CROSS[joint] @ _CROSS[joint])
        translation = np.einsum("nij,nj->ni", rotation, center - turn @ center) + translation
        rotation = rotation @ turn
    points = rotation @ _ZERO_POINT_MM + translation
    jacobian = np.concatenate([np.cross(axes, points[:, None, :] - centers), axes], axis=2).transpose(0, 2, 1)
    return points, rotation @ _ZERO_ROTATION, jacobian


def _turn_between(have: np.ndarray, want: np.ndarray) -> np.ndarray:
    """Rotation vectors (N, 3) that take the frames ``have`` into ``want``."""
    relative = want @ have.transpose(0, 2, 1)
    vector = 0.5 * np.stack([relative[:, 2, 1] - relative[:, 1, 2], relative[:, 0, 2] - relative[:, 2, 0],
                             relative[:, 1, 0] - relative[:, 0, 1]], axis=1)
    sine = np.linalg.norm(vector, axis=1)
    angle = np.arctan2(sine, 0.5 * (np.trace(relative, axis1=1, axis2=2) - 1.0))
    return vector * np.where(sine > 1e-12, angle / np.maximum(sine, 1e-12), 1.0)[:, None]


def _errors(q_deg: np.ndarray, points: np.ndarray, rotations: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    have, axes, jacobian = flange(q_deg)
    return np.concatenate([points - have, _turn_between(axes, rotations)], axis=1), jacobian


def _solved(errors: np.ndarray) -> np.ndarray:
    return (np.linalg.norm(errors[:, :3], axis=1) < POSITION_MM) & (np.linalg.norm(errors[:, 3:], axis=1) < ANGLE_RAD)


def solve(point_mm: Sequence[float], rotation: np.ndarray, start_deg: Sequence[float], tries: int = 60) -> np.ndarray:
    """Joint angles of one flange pose, looked for from ``start_deg``; ValueError when none is found.

    Damped steps, kept inside the soft limits. Far from the start the solution may be on another branch.
    """
    points, rotations = np.atleast_2d(np.asarray(point_mm, dtype=float)), np.asarray(rotation, dtype=float)[None]
    scale = np.array([1.0] * 3 + [_ARM_MM] * 3)
    q = np.clip(np.asarray(start_deg, dtype=float), LOW_DEG, HIGH_DEG)
    errors, jacobian = _errors(q, points, rotations)
    damping = 1.0
    for _ in range(tries):
        if _solved(errors)[0]:
            return q
        slopes, wanted = jacobian[0] * scale[:, None], errors[0] * scale
        step = np.linalg.solve(slopes.T @ slopes + damping * np.eye(NUM_JOINTS), slopes.T @ wanted)
        trial = np.clip(q + np.degrees(step), LOW_DEG, HIGH_DEG)
        found, slopes_there = _errors(trial, points, rotations)
        if np.linalg.norm(found * scale) < np.linalg.norm(errors * scale):
            q, errors, jacobian, damping = trial, found, slopes_there, 0.1 * damping
        else:
            damping = max(damping, 1e-3) * 10.0
            if damping > 1e12:
                break
    if _solved(errors)[0]:
        return q
    raise ValueError("机械臂到不了这个位置")


def follow(points_mm: np.ndarray, rotations: np.ndarray, start_deg: Sequence[float], stride: int = 25) -> np.ndarray:
    """Joint angles (N, 6) along a path of flange poses that begins near ``start_deg``.

    Every ``stride``-th point is solved from the one before it, the others are refined from the angles between them.
    ValueError where the arm cannot follow, or would have to jump to another branch.
    """
    points, rotations = np.asarray(points_mm, dtype=float), np.asarray(rotations, dtype=float)
    count = len(points)
    if rotations.ndim == 2:
        rotations = np.tile(rotations, (count, 1, 1))
    knots = np.unique(np.append(np.arange(0, count, stride), count - 1))
    solved = np.empty((len(knots), NUM_JOINTS))
    here = np.asarray(start_deg, dtype=float)
    for row, index in enumerate(knots):
        solved[row] = here = solve(points[index], rotations[index], here)
    q = np.stack([np.interp(np.arange(count), knots, solved[:, joint]) for joint in range(NUM_JOINTS)], axis=1)
    for _ in range(8):
        errors, jacobian = _errors(q, points, rotations)
        if _solved(errors).all():
            break
        q = q + np.degrees(np.linalg.solve(jacobian, errors[:, :, None])[:, :, 0])
    else:
        raise ValueError("机械臂不能连续地走完这条路径")
    if count > 1 and np.abs(np.diff(q, axis=0)).max() > 5.0:
        raise ValueError("机械臂走这条路径时关节角会突变")
    if (q < LOW_DEG).any() or (q > HIGH_DEG).any():
        raise ValueError("这条路径超出了关节角的允许范围")
    return q


def joint_rates(q_deg: np.ndarray, velocity_mm_s: np.ndarray) -> np.ndarray:
    """Joint rates (N, 6) in °/s that move the flange centre with ``velocity_mm_s`` (N, 3) and do not turn it."""
    _, _, jacobian = flange(q_deg)
    wanted = np.concatenate([np.asarray(velocity_mm_s, dtype=float), np.zeros((len(jacobian), 3))], axis=1)
    return np.degrees(np.linalg.solve(jacobian, wanted[:, :, None])[:, :, 0])


def reach_deg(q_deg: np.ndarray) -> float:
    """The smallest distance of any joint from its soft limits along the poses."""
    q = np.atleast_2d(q_deg)
    return float(min((q - LOW_DEG).min(), (HIGH_DEG - q).min()))
