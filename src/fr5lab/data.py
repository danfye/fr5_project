"""Finite differences and the joint-centre kinematics CSV.

The kinematics CSV is shared by the theory, the measured data and the 8094 page:
one row per sample with joint angles and rates, joint-centre positions and
velocities, speeds and link angular velocities. Acceleration columns follow when
the table has them.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np

from fr5lab.model import JOINT_NAMES, NUM_JOINTS


def central_difference(values: np.ndarray, time_s: np.ndarray) -> np.ndarray:
    """First derivative along axis 0 (式 4.2-8): (x[k+1] - x[k-1]) / (t[k+1] - t[k-1]).

    The first and last samples use a one-sided difference. Time steps may be uneven,
    as with controller timestamps.
    """
    values = np.asarray(values, dtype=float)
    time_s = np.asarray(time_s, dtype=float)
    result = np.zeros_like(values)
    if len(values) < 2:
        return result
    shape = (-1,) + (1,) * (values.ndim - 1)
    result[1:-1] = (values[2:] - values[:-2]) / (time_s[2:] - time_s[:-2]).reshape(shape)
    result[0] = (values[1] - values[0]) / (time_s[1] - time_s[0])
    result[-1] = (values[-1] - values[-2]) / (time_s[-1] - time_s[-2])
    return result


def second_difference(values: np.ndarray, time_s: np.ndarray) -> np.ndarray:
    """Second derivative along axis 0 (式 4.2-11b); equals (x[k+1] - 2x[k] + x[k-1]) / dt^2 for even steps.

    The first and last samples repeat their neighbour's value.
    """
    values = np.asarray(values, dtype=float)
    time_s = np.asarray(time_s, dtype=float)
    result = np.zeros_like(values)
    if len(values) < 3:
        return result
    shape = (-1,) + (1,) * (values.ndim - 1)
    before = np.diff(time_s)[:-1].reshape(shape)
    after = np.diff(time_s)[1:].reshape(shape)
    result[1:-1] = 2.0 * ((values[2:] - values[1:-1]) / after - (values[1:-1] - values[:-2]) / before) / (
        before + after
    )
    result[0] = result[1]
    result[-1] = result[-2]
    return result


@dataclass(frozen=True)
class KinematicsTable:
    """Joint-centre kinematics along a sample sequence; arrays are indexed [sample, joint, axis]."""

    time_s: np.ndarray                                  # (N,)
    q_deg: np.ndarray                                   # (N, 6)
    qd_deg_s: np.ndarray                                # (N, 6)
    centers_mm: np.ndarray                              # (N, 6, 3)
    velocities_mm_s: np.ndarray                         # (N, 6, 3)
    omegas_rad_s: np.ndarray                            # (N, 6, 3) angular velocity of the link turned by each joint
    qdd_deg_s2: Optional[np.ndarray] = None             # (N, 6)
    accelerations_mm_s2: Optional[np.ndarray] = None    # (N, 6, 3)

    @property
    def has_acceleration(self) -> bool:
        return self.qdd_deg_s2 is not None and self.accelerations_mm_s2 is not None


def kinematics_header(with_acceleration: bool) -> List[str]:
    joints = range(1, NUM_JOINTS + 1)
    header = ["time_s"]
    header += [f"q{index}_deg" for index in joints]
    header += [f"q{index}_deg_s" for index in joints]
    header += [f"{name}_{axis}_mm" for name in JOINT_NAMES for axis in "xyz"]
    header += [f"{name}_v{axis}_mm_s" for name in JOINT_NAMES for axis in "xyz"]
    header += [f"{name}_speed_mm_s" for name in JOINT_NAMES]
    header += [
        f"{name}_absolute_omega_{part}_rad_s" for name in JOINT_NAMES for part in ("x", "y", "z", "norm")
    ]
    if with_acceleration:
        header += [f"q{index}_deg_s2" for index in joints]
        header += [f"{name}_a{axis}_mm_s2" for name in JOINT_NAMES for axis in "xyz"]
        header += [f"{name}_acceleration_mm_s2" for name in JOINT_NAMES]
    return header


def write_kinematics_csv(path: Path, table: KinematicsTable) -> None:
    """Write the table with six decimals (nine for angular velocities)."""
    speeds = np.linalg.norm(table.velocities_mm_s, axis=2)
    omega_norms = np.linalg.norm(table.omegas_rad_s, axis=2)
    if table.has_acceleration:
        accel_norms = np.linalg.norm(table.accelerations_mm_s2, axis=2)
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(kinematics_header(table.has_acceleration))
        for row in range(len(table.time_s)):
            values = [f"{table.time_s[row]:.6f}"]
            values += [f"{value:.6f}" for value in table.q_deg[row]]
            values += [f"{value:.6f}" for value in table.qd_deg_s[row]]
            values += [f"{value:.6f}" for value in table.centers_mm[row].ravel()]
            values += [f"{value:.6f}" for value in table.velocities_mm_s[row].ravel()]
            values += [f"{value:.6f}" for value in speeds[row]]
            for joint in range(NUM_JOINTS):
                values += [f"{value:.9f}" for value in table.omegas_rad_s[row, joint]]
                values.append(f"{omega_norms[row, joint]:.9f}")
            if table.has_acceleration:
                values += [f"{value:.6f}" for value in table.qdd_deg_s2[row]]
                values += [f"{value:.6f}" for value in table.accelerations_mm_s2[row].ravel()]
                values += [f"{value:.6f}" for value in accel_norms[row]]
            writer.writerow(values)
