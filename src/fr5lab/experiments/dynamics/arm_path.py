"""From the path of the plate tip to joint angles: where the box stands, and how the arm holds the plate.

The box frame B (`presets`) stands level beside the arm: its origin is the point of the flat sand above the
tip when a push begins, its x axis the direction of the push. The sensor frame S has z along the plate
towards the tip and x square to the front face, on the side the plate is pushed to; the sensor sits on the
flange turned by psi0 (`fr5lab.ft`). Base-frame lengths are in mm, those in B in m.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np

from fr5lab import ft, ik
from fr5lab.experiments.dynamics import motion
from fr5lab.experiments.dynamics.presets import PushCase
from fr5lab.experiments.statics.presets import MEASURE_POSE_DEG
from fr5lab.model import rotation_matrix
from fr5lab.trajectory import SAMPLE_PERIOD_S, JointTrajectory

WALL_THICKNESS_M = 0.010
MARGIN_DEG = 5.0                # kept from the soft limits along the whole path
_UPRIGHT = np.array([0.0, 0.0, 1.0])


@dataclass(frozen=True)
class Place:
    """Where the box stands and how the plate is bolted to the flange."""
    start_mm: Tuple[float, float, float]
    push_deg: float             # direction of the push in the base frame, from x towards y
    psi0_deg: float
    thickness_mm: float = ft.THICKNESS_MM

    @property
    def axes(self) -> np.ndarray:
        """x, y, z of B as columns, in the base frame."""
        return rotation_matrix(_UPRIGHT, math.radians(self.push_deg))

    def to_base(self, points_m: np.ndarray) -> np.ndarray:
        """Points of B (m) in the base frame (mm)."""
        return np.asarray(self.start_mm) + 1e3 * np.asarray(points_m, dtype=float) @ self.axes.T

    def to_box(self, points_mm: np.ndarray) -> np.ndarray:
        return (np.asarray(points_mm, dtype=float) - np.asarray(self.start_mm)) @ self.axes / 1e3


# The box on the table the arm stands on, 0.70 m from the axis of J1, pushed across the line to it: every depth and
# rake is within reach there, at least 55° from the soft limits, and the plate faces as in experiment 1.
DEFAULT_PLACE = Place((-663.0, -229.0, 130.0), 105.0, 0.0)


def up_the_plate(case: PushCase) -> np.ndarray:
    """Unit vector in B from the tip along the front face to the sensor."""
    rake = math.radians(case.rake_deg)
    return np.array([-math.cos(rake), 0.0, math.sin(rake)])


def sensor_axes(case: PushCase) -> np.ndarray:
    """x, y, z of S as columns, in B."""
    down = -up_the_plate(case)
    front = np.array([math.sin(math.radians(case.rake_deg)), 0.0, math.cos(math.radians(case.rake_deg))])
    return np.column_stack([front, np.cross(down, front), down])


def flange_axes(case: PushCase, place: Place) -> np.ndarray:
    """Orientation of the flange during the whole push, as columns in the base frame."""
    return place.axes @ sensor_axes(case) @ rotation_matrix(_UPRIGHT, math.radians(-place.psi0_deg))


def flange_points(case: PushCase, place: Place, x_m: np.ndarray, z_m: np.ndarray) -> np.ndarray:
    """Flange centres (N, 3) in the base frame, mm, for tip positions in B."""
    tips = np.stack([np.asarray(x_m, dtype=float), np.zeros(np.shape(x_m)), np.asarray(z_m, dtype=float)], axis=-1)
    return place.to_base(tips + (case.plate.tip_to_sensor + place.thickness_mm / 1e3) * up_the_plate(case))


def tips(case: PushCase, place: Place, q_deg: np.ndarray) -> np.ndarray:
    """Tip positions (N, 3) in B, m, of the plate held as the joint angles say."""
    points, axes, _ = ik.flange(q_deg)
    return place.to_box(points + (1e3 * case.plate.tip_to_sensor + place.thickness_mm) * axes[:, :, 2])


def lean_error_deg(case: PushCase, place: Place, q_deg: Sequence[float]) -> float:
    """How far the plate is from the orientation of the push."""
    _, axes, _ = ik.flange(np.asarray(q_deg, dtype=float))
    return ft.angle_between_deg(axes[0], flange_axes(case, place))


@dataclass(frozen=True)
class ArmPush:
    """One motion of the plate: joint angles and tip path at the same times."""
    trajectory: JointTrajectory
    path: motion.PlatePath


def start_pose(case: PushCase, place: Place, near_deg: Optional[Sequence[float]] = None) -> np.ndarray:
    """Joint angles above the box where a push begins; the solution closest to ``near_deg``.

    Without it the arm works like in the measuring pose of experiment 1, turned to where the box stands.
    """
    path = motion.arm_tip_path(case)
    point = flange_points(case, place, path.x[:1], path.z[:1])[0]
    axes = flange_axes(case, place)
    if near_deg is not None:
        return ik.solve(point, axes, near_deg)
    first = np.array(MEASURE_POSE_DEG)
    seen, _, _ = ik.flange(first)
    first[0] += math.degrees(math.atan2(point[1], point[0]) - math.atan2(seen[0, 1], seen[0, 0]))
    first[0] = (first[0] + 180.0) % 360.0 - 180.0
    found = []
    for turn in (0.0, 90.0, 180.0, 270.0):
        guess = first.copy()
        guess[5] = (guess[5] + turn + 180.0) % 360.0 - 180.0
        try:
            q = ik.solve(point, axes, guess)
        except ValueError:
            continue
        if np.abs((q - first)[:5]).max() < 90.0:        # the elbow and the wrist as they were
            found.append(q)
    if not found:
        raise ValueError("机械臂到不了沙箱上方的起点")
    return min(found, key=lambda q: float(np.abs((q - first)[:5]).max()) + 0.01 * abs(q[5]))


def _joints(case: PushCase, place: Place, path: motion.PlatePath, start_deg: Sequence[float], axes: np.ndarray) -> ArmPush:
    q = ik.follow(flange_points(case, place, path.x, path.z), axes, start_deg)
    if ik.reach_deg(q) < MARGIN_DEG:
        raise ValueError("推沙路径离关节的软限位太近")
    ahead, _, up = place.axes.T
    rates = ik.joint_rates(q, 1e3 * (path.vx[:, None] * ahead + path.vz[:, None] * up))
    return ArmPush(JointTrajectory(q, rates, np.gradient(rates, SAMPLE_PERIOD_S, axis=0)), path)


def push(case: PushCase, place: Place) -> ArmPush:
    """The whole push, down from above the box and back up; ValueError when the arm cannot do it."""
    return _joints(case, place, motion.arm_tip_path(case), start_pose(case, place), flange_axes(case, place))


def lift(case: PushCase, place: Place, q_deg: Sequence[float]) -> ArmPush:
    """Out of the sand from where the arm stands, along the plate as it is held now."""
    here = tips(case, place, np.asarray(q_deg, dtype=float))[0]
    path = motion.lift_path(case, float(here[0]), float(here[2]))
    points, axes, _ = ik.flange(np.asarray(q_deg, dtype=float))
    offset = points[0] - flange_points(case, place, path.x[:1], path.z[:1])[0]      # the arm follows within a fraction of a mm
    shifted = Place(tuple(np.asarray(place.start_mm) + offset), place.push_deg, place.psi0_deg, place.thickness_mm)
    return _joints(case, shifted, path, q_deg, axes[0])
