"""Six-axis force/torque sensor at the flange: frames, conversion of readings, and calibration fits.

Definitions and thresholds: docs/hardware/六维力传感器标定规程.md. The sensor frame S has its origin
O_s at the centre of the sensor's tool-side face, z_s along the J6 axis (pointing out of the arm) and
x_s turned by ψ0 from the flange x axis. A wrench is ``(Fx, Fy, Fz, Mx, My, Mz)`` in N and N·m: what
the load does to the sensor, moments about O_s, axes of S. Points on the plate are in mm, in S.

Readings come from the raw channel (``ft_sensor_raw_data`` of a 20004 frame). How its axes, sign and
reference point relate to S is found once by the teacher and kept in :class:`SensorFrame`.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5lab.model import forward_kinematics, rotation_matrix

GRAVITY_M_S2 = 9.80
THICKNESS_MM = 28.0
COMPONENTS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
UNITS = ("N", "N", "N", "N·m", "N·m", "N·m")
# Resolution of the raw channel, and the standard deviation of a value rounded to it.
FORCE_STEP_N, MOMENT_STEP_NM = 0.1, 0.01
FORCE_ROUNDING_N, MOMENT_ROUNDING_NM = FORCE_STEP_N / math.sqrt(12), MOMENT_STEP_NM / math.sqrt(12)
VENDOR_CODES = (23, 24)             # 24 is what is set; the controller reads back 23

# Reading rule (section 5.1): the arm stands, the load no longer swings, then a mean over READ_FOR_S.
QUIET_FOR_S = 1.0
READ_FOR_S = 2.0
STILL_MEAN_DEG_S = 0.01             # |mean of actual_qd| over QUIET_FOR_S, per joint
QUIET_FORCE_STD_N = 0.05            # standard deviation of raw Fz over QUIET_FOR_S
HINT_AFTER_S = 10.0


# --- frames ----------------------------------------------------------------------------------------

def flange_rotation(q_deg: Sequence[float]) -> np.ndarray:
    """Flange axes as columns, in the base frame; equals the controller's ``flange_cur_pos``."""
    pose = forward_kinematics(q_deg)
    z_axis = pose.axes[5]
    x_axis = rotation_matrix(z_axis, math.radians(pose.q_deg[5] + 90.0)) @ pose.axes[4]
    return np.column_stack([x_axis, np.cross(z_axis, x_axis), z_axis])


def rotation_from_rpy(rx_deg: float, ry_deg: float, rz_deg: float) -> np.ndarray:
    """The controller's orientation angles: R = Rz(rz) Ry(ry) Rx(rx)."""
    x, y, z = np.eye(3)
    return (rotation_matrix(z, math.radians(rz_deg)) @ rotation_matrix(y, math.radians(ry_deg))
            @ rotation_matrix(x, math.radians(rx_deg)))


def angle_between_deg(first: np.ndarray, second: np.ndarray) -> float:
    """The angle of the rotation that takes one frame into the other."""
    return math.degrees(math.acos(max(-1.0, min(1.0, (float(np.trace(first.T @ second)) - 1.0) / 2.0))))


def sensor_rotation(q_deg: Sequence[float], psi0_deg: float = 0.0) -> np.ndarray:
    return flange_rotation(q_deg) @ rotation_matrix((0.0, 0.0, 1.0), math.radians(psi0_deg))


def gravity_in_sensor(q_deg: Sequence[float], psi0_deg: float = 0.0, gravity: float = GRAVITY_M_S2) -> np.ndarray:
    """The acceleration of gravity along the axes of S, m/s²."""
    return sensor_rotation(q_deg, psi0_deg).T @ np.array([0.0, 0.0, -gravity])


def tilt_deg(q_deg: Sequence[float]) -> float:
    """Angle between the flange axis and straight down; 0 when the plate is level below the arm."""
    axis = forward_kinematics(q_deg).axes[5]
    return math.degrees(math.atan2(math.hypot(axis[0], axis[1]), -axis[2]))


def point_in_sensor(q_deg: Sequence[float], point: str, psi0_deg: float = 0.0,
                    thickness_mm: float = THICKNESS_MM) -> np.ndarray:
    """A point of the arm (``fr5lab.model.POINT_NAMES``) in S, mm."""
    pose = forward_kinematics(q_deg)
    origin = pose.point("flange") + thickness_mm * pose.axes[5]
    return sensor_rotation(q_deg, psi0_deg).T @ (pose.point(point) - origin)


@dataclass(frozen=True)
class SensorFrame:
    """How the raw channel relates to S: ``F = ε C F_raw``, ``M = ε C M_raw + (0, 0, d_z) × F``.

    ``flipped``: the raw z axis points to the flange, C is a half turn about x (else C is the identity).
    ``sign``: ε, +1 when the raw channel already gives the action of the load on the sensor.
    """

    flipped: bool = False
    sign: int = 1
    psi0_deg: float = 0.0
    dz_mm: float = 0.0
    thickness_mm: float = THICKNESS_MM

    @property
    def _signs(self) -> np.ndarray:
        turned = np.array([1.0, -1.0, -1.0]) if self.flipped else np.ones(3)
        return self.sign * np.concatenate([turned, turned])

    def to_sensor(self, raw: np.ndarray) -> np.ndarray:
        wrench = np.asarray(raw, dtype=float) * self._signs
        return moved_reference(wrench, -self.dz_mm)

    def to_raw(self, wrench: np.ndarray) -> np.ndarray:
        """The inverse of :meth:`to_sensor`."""
        return moved_reference(np.asarray(wrench, dtype=float), self.dz_mm) * self._signs

    def as_dict(self) -> Dict[str, object]:
        return asdict(self)


def moved_reference(wrench: np.ndarray, z_mm: float) -> np.ndarray:
    """The same action with its moments about the point ``(0, 0, z_mm)`` instead of the present one."""
    wrench = np.array(wrench, dtype=float)
    offset = np.array([0.0, 0.0, z_mm / 1000.0])
    wrench[..., 3:] -= np.cross(offset, wrench[..., :3])
    return wrench


# --- fits ------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Line:
    """``y = slope·x + intercept`` by least squares."""

    slope: float
    intercept: float
    residuals: Tuple[float, ...]

    @property
    def largest(self) -> float:
        return max(abs(value) for value in self.residuals)

    def at(self, x: float) -> float:
        return self.slope * x + self.intercept


def fit_line(x: Sequence[float], y: Sequence[float]) -> Line:
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.shape != y.shape or len(np.unique(x)) < 2:
        raise ValueError("拟合直线至少需要两个不同的载荷")
    centred = x - x.mean()
    slope = float(centred @ (y - y.mean()) / (centred @ centred))
    intercept = float(y.mean() - slope * x.mean())
    return Line(slope, intercept, tuple(float(value) for value in y - slope * x - intercept))


@dataclass(frozen=True)
class HoleFit:
    """How the points of action found from the readings lie on the nominal holes."""

    shift_mm: Tuple[float, float]
    turn_deg: float
    scale: float                    # of the moment channels relative to the force channel
    residuals_mm: Tuple[float, ...]


def fit_holes(holes_mm: Sequence[Sequence[float]], points_mm: Sequence[Sequence[float]]) -> HoleFit:
    """Similarity transform (shift, turn, scale) that takes the nominal holes to the points found."""
    holes = np.asarray(holes_mm, dtype=float) @ np.array([1.0, 1.0j])
    points = np.asarray(points_mm, dtype=float) @ np.array([1.0, 1.0j])
    centred = holes - holes.mean()
    if len(holes) < 2 or not np.abs(centred).max() > 0:
        raise ValueError("至少需要两个不同的孔位")
    factor = np.vdot(centred, points - points.mean()) / np.vdot(centred, centred).real
    shift = points.mean() - factor * holes.mean()
    left = np.abs(points - factor * holes - shift)
    return HoleFit((float(shift.real), float(shift.imag)), math.degrees(float(np.angle(factor))), float(abs(factor)),
                   tuple(float(value) for value in left))


@dataclass(frozen=True)
class PlateFit:
    """Zero of the sensor and weight of what hangs on it, from readings in several poses (section 3.3)."""

    psi0_deg: float
    force_zero: Tuple[float, float, float]
    moment_zero: Tuple[float, float, float]
    mass_kg: float
    centroid_mm: Tuple[float, float, float]
    horizontal_mass_kg: float               # the same mass from the x and y channels alone
    residuals: Tuple[Tuple[float, ...], ...]    # one wrench per pose
    force_std: float                        # of one force component, N
    moment_std: float
    force_condition: float
    moment_condition: float
    mass_std_kg: float
    centroid_std_mm: Tuple[float, float, float]
    psi0_std_deg: float

    def weight(self, q_deg: Sequence[float], gravity: float = GRAVITY_M_S2) -> np.ndarray:
        """What the plate itself does to the sensor in a pose."""
        pull = self.mass_kg * gravity_in_sensor(q_deg, self.psi0_deg, gravity)
        return np.concatenate([pull, np.cross(np.asarray(self.centroid_mm) / 1000.0, pull)])

    def zero_change(self, q_deg: Sequence[float], unloaded: Sequence[float], gravity: float = GRAVITY_M_S2) -> np.ndarray:
        """How far a reading without weights is from the one this fit predicts."""
        return np.asarray(unloaded, dtype=float) - self.weight(q_deg, gravity) - np.array([*self.force_zero, *self.moment_zero])

    def as_dict(self) -> Dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "PlateFit":
        values = {name: data[name] for name in cls.__dataclass_fields__}
        for name in ("force_zero", "moment_zero", "centroid_mm", "centroid_std_mm"):
            values[name] = tuple(float(value) for value in values[name])
        values["residuals"] = tuple(tuple(float(value) for value in row) for row in values["residuals"])
        return cls(**values)


def _skew(vector: np.ndarray) -> np.ndarray:
    x, y, z = vector
    return np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])


def _solve(matrix: np.ndarray, values: np.ndarray, rounding: float) -> Tuple[np.ndarray, np.ndarray, float, np.ndarray]:
    """Least squares: solution, residuals, standard deviation of a residual (not below rounding), covariance."""
    solution = np.linalg.lstsq(matrix, values, rcond=None)[0]
    residuals = values - matrix @ solution
    freedom = max(1, len(values) - matrix.shape[1])
    std = max(math.sqrt(float(residuals @ residuals) / freedom), rounding)
    return solution, residuals, std, std ** 2 * np.linalg.inv(matrix.T @ matrix)


def pose_matrices(poses_deg: Sequence[Sequence[float]], psi0_deg: float = 0.0) -> Tuple[np.ndarray, np.ndarray]:
    """The force and moment matrices of the plate fit, with unit gravity directions."""
    directions = [gravity_in_sensor(q, psi0_deg, 1.0) for q in poses_deg]
    force = np.vstack([np.column_stack([np.eye(3), direction]) for direction in directions])
    moment = np.vstack([np.column_stack([np.eye(3), -_skew(direction)]) for direction in directions])
    return force, moment


def pose_conditions(poses_deg: Sequence[Sequence[float]]) -> Tuple[float, float]:
    """Condition numbers of the two problems; large when the directions of gravity differ too little."""
    force, moment = pose_matrices(poses_deg)
    return float(np.linalg.cond(force)), float(np.linalg.cond(moment))


def fit_plate(poses_deg: Sequence[Sequence[float]], wrenches: Sequence[Sequence[float]],
              gravity: float = GRAVITY_M_S2) -> PlateFit:
    """Zero, mass and centroid of the plate and ψ0 from unloaded readings (wrenches in S) in several poses.

    At least three different directions of gravity are needed; ValueError when the poses cannot tell the
    unknowns apart.
    """
    wrenches = np.asarray(wrenches, dtype=float)
    if len(poses_deg) != len(wrenches) or len(poses_deg) < 3:
        raise ValueError("至少需要三个不同位形的读数")
    if pose_conditions(poses_deg)[1] > 1e3:
        raise ValueError("各位形的重力方向太接近，求不出质心")
    # ψ0 first: with gravity along the flange axes the force rows are linear in (F0, A, B, m).
    rows, values = [], []
    for q, wrench in zip(poses_deg, wrenches):
        x, y, z = gravity_in_sensor(q, 0.0, 1.0)
        rows += [[1, 0, 0, x, y, 0], [0, 1, 0, y, -x, 0], [0, 0, 1, 0, 0, z]]
        values += list(wrench[:3])
    solution, _, _, covariance = _solve(np.array(rows, dtype=float), np.array(values), FORCE_ROUNDING_N)
    along, across = solution[3], solution[4]
    psi0 = math.degrees(math.atan2(across, along))
    horizontal = math.hypot(across, along)
    gradient = np.array([-across, along]) / horizontal ** 2
    psi0_std = math.degrees(math.sqrt(float(gradient @ covariance[3:5, 3:5] @ gradient)))

    force_matrix, moment_matrix = pose_matrices(poses_deg, psi0)
    force, force_left, force_std, force_cov = _solve(force_matrix, wrenches[:, :3].ravel(), FORCE_ROUNDING_N)
    moment, moment_left, moment_std, moment_cov = _solve(moment_matrix, wrenches[:, 3:].ravel(), MOMENT_ROUNDING_NM)
    weight = float(force[3])
    if weight <= 0:
        raise ValueError("求得的板质量不是正数，请检查读数的符号")
    centroid = moment[3:] / weight
    centroid_std = np.sqrt((np.diag(moment_cov)[3:] + centroid ** 2 * force_cov[3, 3]) / weight ** 2)
    residuals = np.hstack([force_left.reshape(-1, 3), moment_left.reshape(-1, 3)])
    return PlateFit(
        psi0_deg=psi0, psi0_std_deg=psi0_std,
        force_zero=tuple(force[:3].tolist()), moment_zero=tuple(moment[:3].tolist()),
        mass_kg=weight / gravity, mass_std_kg=math.sqrt(force_cov[3, 3]) / gravity,
        centroid_mm=tuple((1000 * centroid).tolist()), centroid_std_mm=tuple((1000 * centroid_std).tolist()),
        horizontal_mass_kg=horizontal / gravity,
        residuals=tuple(tuple(row) for row in residuals.tolist()), force_std=force_std, moment_std=moment_std,
        force_condition=float(np.linalg.cond(force_matrix)), moment_condition=float(np.linalg.cond(moment_matrix)))


def turning_steps_deg(raw_forces: Sequence[Sequence[float]]) -> List[float]:
    """How the horizontal raw force turns between successive J6 angles with the flange level (section 3.2, 4a).

    The four readings are 90° of J6 apart; their mean is taken for the zero. About −90° per step: the raw z
    axis points to the tool. About +90°: it points to the flange (``SensorFrame.flipped``).
    """
    forces = np.asarray(raw_forces, dtype=float)[:, :2]
    angles = np.arctan2(*(forces - forces.mean(axis=0)).T[::-1])
    return [float((math.degrees(step) + 180.0) % 360.0 - 180.0) for step in np.diff(angles)]


def reference_offset_mm(point_mm: Sequence[float], wrenches: Sequence[Sequence[float]]) -> float:
    """d_z from a horizontal load at a known point: the shift along z that makes ``r × F`` fit.

    ``wrenches`` are the changes of reading converted with ``dz_mm = 0``.
    """
    rows, values = [], []
    for wrench in np.asarray(wrenches, dtype=float):
        force = wrench[:3]
        wanted = np.cross(np.asarray(point_mm, dtype=float) / 1000.0, force) - wrench[3:]
        # (0, 0, d) × F = d (−Fy, Fx, 0)
        rows += [-force[1], force[0]]
        values += [wanted[0], wanted[1]]
    rows, values = np.array(rows), np.array(values)
    return float(1000.0 * (rows @ values) / (rows @ rows))


# --- readings --------------------------------------------------------------------------------------

def unsettled(joint_rates_deg_s: np.ndarray, raw_fz: np.ndarray) -> Optional[str]:
    """Why a window of samples may not be used: "moving", "swinging" or None."""
    if np.abs(np.mean(np.asarray(joint_rates_deg_s, dtype=float), axis=0)).max() >= STILL_MEAN_DEG_S:
        return "moving"
    if float(np.std(np.asarray(raw_fz, dtype=float))) >= QUIET_FORCE_STD_N:
        return "swinging"
    return None
