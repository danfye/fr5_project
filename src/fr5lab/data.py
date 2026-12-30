"""Finite differences, the joint-centre kinematics CSV, resampling and error measures.

The kinematics CSV is shared by the theory, the simulation, the measured data and the desktop software:
one row per sample with joint angles and rates, joint-centre positions and
velocities, speeds and link angular velocities. Acceleration columns follow when
the table has them.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from fr5lab.model import JOINT_NAMES, NUM_JOINTS, forward_kinematics
from fr5lab.rigid_body import link_angular_velocities

# Half-width of the local fit for measured accelerations (see local_polynomial_fit). On the real
# arm (2026-12-19) each joint-angle reading is taken up to about 1 ms off its controller timestamp
# (0.6 ms RMS, broadband), so the noise grows with joint speed; for the J1 cycloid (+15 deg in
# 2 s) the error against theory was smallest at 0.144 s: 8.5 mm/s^2 RMS against 55-62 at 0.048 s.
FILTER_HALF_WINDOW_S = 0.144


def central_difference(values: np.ndarray, time_s: np.ndarray) -> np.ndarray:
    """First derivative along axis 0 from three samples (式 4.2-8 for even steps).

    With even steps this is (x[k+1] - x[k-1]) / 2Δt. Controller timestamps step unevenly
    (6 or 12 ms), where that quotient is the slope at the midpoint of t[k-1] and t[k+1]
    rather than at t[k]; the three-point formula used instead (``numpy.gradient``) is exact
    for quadratics on any spacing. The first and last samples use a one-sided difference.
    """
    values = np.asarray(values, dtype=float)
    if len(values) < 2:
        return np.zeros_like(values)
    return np.gradient(values, np.asarray(time_s, dtype=float), axis=0)


def second_difference(values: np.ndarray, time_s: np.ndarray) -> np.ndarray:
    """Second derivative along axis 0 from three samples; (x[k+1] - 2x[k] + x[k-1]) / dt^2 for even steps.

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


def local_polynomial_fit(
    values: np.ndarray, time_s: np.ndarray, half_window_s: float, degree: int = 2
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Value, first and second derivative along axis 0 from a local least-squares polynomial.

    At each sample a polynomial of ``degree`` (at least 2) is fitted to the samples within
    ``t ± half_window_s`` and evaluated there: the Savitzky–Golay filter, on uneven sample
    times. Near the ends the window holds only the samples that exist, so the fit is
    one-sided there. For a smooth signal the second derivative is biased by about
    ``half_window_s² / 14`` times its fourth derivative (degree 2, dense samples); a step in the second
    derivative is spread over ``± half_window_s``.
    """
    if degree < 2:
        raise ValueError("拟合多项式至少为 2 次，才能给出二阶导数。")
    values = np.asarray(values, dtype=float)
    time_s = np.asarray(time_s, dtype=float)
    flat = values.reshape(len(values), -1)
    result = np.zeros((3,) + flat.shape)
    lows = np.searchsorted(time_s, time_s - half_window_s - 1e-9, side="left")
    highs = np.searchsorted(time_s, time_s + half_window_s + 1e-9, side="right")
    for index, (low, high) in enumerate(zip(lows, highs)):
        if high - low <= degree:
            raise ValueError(
                f"t = {time_s[index]:.3f} s 处 ±{half_window_s * 1e3:.0f} ms 内只有 {high - low} 个样本，"
                f"不够拟合 {degree} 次多项式；请加大窗口。"
            )
        design = np.vander(time_s[low:high] - time_s[index], degree + 1, increasing=True)
        coefficients = np.linalg.lstsq(design, flat[low:high], rcond=None)[0]
        result[:, index] = coefficients[0], coefficients[1], 2.0 * coefficients[2]
    return tuple(part.reshape(values.shape) for part in result)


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


def read_kinematics_csv(path: Path) -> KinematicsTable:
    """Read a CSV written by :func:`write_kinematics_csv` (79 or 109 columns)."""
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        rows = np.array([[float(value) for value in row] for row in reader if row], dtype=float)
    columns = {name: index for index, name in enumerate(header)}
    with_acceleration = header == kinematics_header(True)
    if not with_acceleration and header != kinematics_header(False):
        raise ValueError(f"{path} 不是关节中心运动学 CSV（表头与 kinematics_header 不一致）。")
    if rows.size == 0:
        raise ValueError(f"{path} 没有数据。")
    if np.any(np.diff(rows[:, columns["time_s"]]) <= 0):
        raise ValueError(f"{path} 的 time_s 不是严格递增，不能插值或差分。")

    def block(names: Sequence[str], shape) -> np.ndarray:
        return rows[:, [columns[name] for name in names]].reshape((len(rows),) + shape)

    joints = range(1, NUM_JOINTS + 1)
    xyz = [f"{name}_{axis}" for name in JOINT_NAMES for axis in "xyz"]
    return KinematicsTable(
        time_s=rows[:, columns["time_s"]],
        q_deg=block([f"q{index}_deg" for index in joints], (NUM_JOINTS,)),
        qd_deg_s=block([f"q{index}_deg_s" for index in joints], (NUM_JOINTS,)),
        centers_mm=block([f"{name}_mm" for name in xyz], (NUM_JOINTS, 3)),
        velocities_mm_s=block([f"{name}_v{axis}_mm_s" for name in JOINT_NAMES for axis in "xyz"], (NUM_JOINTS, 3)),
        omegas_rad_s=block(
            [f"{name}_absolute_omega_{axis}_rad_s" for name in JOINT_NAMES for axis in "xyz"], (NUM_JOINTS, 3)
        ),
        qdd_deg_s2=block([f"q{index}_deg_s2" for index in joints], (NUM_JOINTS,)) if with_acceleration else None,
        accelerations_mm_s2=(
            block([f"{name}_a{axis}_mm_s2" for name in JOINT_NAMES for axis in "xyz"], (NUM_JOINTS, 3))
            if with_acceleration
            else None
        ),
    )


def filtered_kinematics(table: KinematicsTable, half_window_s: float = FILTER_HALF_WINDOW_S) -> KinematicsTable:
    """The table's motion re-derived by local quadratic fits over ``± half_window_s``.

    Joint angles, rates and accelerations come from the fit of the joint angles; joint-centre
    positions, velocities and accelerations from the fit of the positions; link angular
    velocities from the fitted angles and rates. Used for measured data, whose plain
    differences (eq. 4.2-8, 4.2-11b) amplify the encoder noise.
    """
    q_deg, qd_deg_s, qdd_deg_s2 = local_polynomial_fit(table.q_deg, table.time_s, half_window_s)
    centers, velocities, accelerations = local_polynomial_fit(table.centers_mm, table.time_s, half_window_s)
    omegas = np.array([link_angular_velocities(forward_kinematics(angles), rates)
                       for angles, rates in zip(q_deg, qd_deg_s)])
    return KinematicsTable(table.time_s, q_deg, qd_deg_s, centers, velocities, omegas, qdd_deg_s2, accelerations)


def interpolate(time_s: np.ndarray, values: np.ndarray, at_s) -> np.ndarray:
    """Linear interpolation along axis 0; NaN outside [time_s[0], time_s[-1]]."""
    values = np.asarray(values, dtype=float)
    at_s = np.atleast_1d(np.asarray(at_s, dtype=float))
    flat = values.reshape(len(values), -1)
    result = np.column_stack(
        [np.interp(at_s, time_s, column, left=np.nan, right=np.nan) for column in flat.T]
    )
    return result.reshape((len(at_s),) + values.shape[1:])


def estimate_lag(
    reference_time_s: np.ndarray,
    reference_q_deg: np.ndarray,
    time_s: np.ndarray,
    q_deg: np.ndarray,
    max_lag_s: float = 1.0,
    step_s: float = 0.001,
) -> Optional[float]:
    """Delay of ``q_deg`` behind the reference joint angles.

    Returns the shift tau (s) that minimises the RMS of q(t + tau) - q_ref(t) over the
    joints that move in the reference, taken over the reference samples that
    ``time_s`` covers after the shift (at least half of them); positive tau means
    ``q_deg`` lags. Returns 0.0 if no joint moves and None if no shift overlaps enough.
    """
    moving = np.ptp(reference_q_deg, axis=0) > 1e-6
    if not moving.any():
        return 0.0
    reference = np.asarray(reference_q_deg, dtype=float)[:, moving]
    measured = np.asarray(q_deg, dtype=float)[:, moving]
    best_lag, best_rms = 0.0, np.inf
    for lag in np.arange(-max_lag_s, max_lag_s + step_s / 2, step_s):
        shifted = interpolate(time_s, measured, reference_time_s + lag)
        valid = ~np.isnan(shifted).any(axis=1)
        if valid.sum() < max(10, len(reference_time_s) // 2):
            continue
        rms = float(np.sqrt(np.mean((shifted[valid] - reference[valid]) ** 2)))
        if rms < best_rms:
            best_lag, best_rms = float(lag), rms
    return round(best_lag, 6) if np.isfinite(best_rms) else None


def vector_errors(reference: np.ndarray, other: np.ndarray) -> Dict[str, float]:
    """RMS and maximum of |other - reference| over the rows where both are defined (vectors on the last axis)."""
    difference = np.linalg.norm(np.asarray(other, dtype=float) - np.asarray(reference, dtype=float), axis=-1)
    difference = difference[~np.isnan(difference)]
    if difference.size == 0:
        return {"rms": float("nan"), "max": float("nan"), "samples": 0}
    return {"rms": float(np.sqrt(np.mean(difference ** 2))), "max": float(difference.max()), "samples": int(difference.size)}


def smooth_series(values: np.ndarray, window_size: int) -> np.ndarray:
    """Centred moving average with edge padding, for plots only; windows are forced odd."""
    values = np.asarray(values, dtype=float)
    window_size = min(window_size, len(values))
    if window_size % 2 == 0:
        window_size -= 1
    if window_size < 3:
        return values.copy()
    pad = window_size // 2
    padded = np.pad(values, (pad, pad), mode="edge")
    return np.convolve(padded, np.ones(window_size) / window_size, mode="valid")
