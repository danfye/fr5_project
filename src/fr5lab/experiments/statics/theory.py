"""Reduction of the weights on the plate to a point: principal vector, principal moment, resultant.

A weight of mass m in the hole (x, y) pulls with ``F = m g_s`` along the direction of gravity in the
sensor frame S; the force may slide along its line, so its point is taken as (x, y, 0) (manual 4.3,
eqs. 4.3-1 to 4.3-9). Points are in mm, wrenches ``(Fx, Fy, Fz, Mx, My, Mz)`` in N and N·m about O_s.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence, Tuple

import numpy as np

from fr5lab import ft

LEVEL = (0.0, 0.0, ft.GRAVITY_M_S2)        # gravity in S with the plate level


@dataclass(frozen=True)
class Load:
    """One weight in one hole; ``mass_kg`` includes the hook."""

    mass_kg: float
    x_mm: float
    y_mm: float

    @property
    def point_mm(self) -> Tuple[float, float, float]:
        return (self.x_mm, self.y_mm, 0.0)

    def force(self, gravity: Sequence[float] = LEVEL) -> np.ndarray:
        return self.mass_kg * np.asarray(gravity, dtype=float)


def resultant(loads: Sequence[Load], gravity: Sequence[float] = LEVEL, centre_mm: Sequence[float] = (0.0, 0.0, 0.0)) -> np.ndarray:
    """Principal vector and principal moment about ``centre_mm`` of all weights, from each of them."""
    wrench = np.zeros(6)
    for load in loads:
        force = load.force(gravity)
        wrench[:3] += force
        wrench[3:] += np.cross((np.asarray(load.point_mm) - np.asarray(centre_mm, dtype=float)) / 1000.0, force)
    return wrench


def about(wrench: Sequence[float], centre_mm: Sequence[float]) -> np.ndarray:
    """The same system reduced to another centre: the force stays, ``M' = M + O'O × F``."""
    wrench = np.array(wrench, dtype=float)
    wrench[3:] += np.cross(-np.asarray(centre_mm, dtype=float) / 1000.0, wrench[:3])
    return wrench


def action_point(wrench: Sequence[float]) -> Optional[Tuple[float, float]]:
    """Where the resultant meets the plate, mm; None without a vertical force."""
    fz = float(wrench[2])
    if abs(fz) < 1e-9:
        return None
    return (-1000.0 * float(wrench[4]) / fz, 1000.0 * float(wrench[3]) / fz)
