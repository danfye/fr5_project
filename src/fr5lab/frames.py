"""The controller base frame and the CAD assembly frame of the STL meshes.

The base frame is fr5lab's (mm, z up along the J1 axis). The CAD frame is the one of the
STEP assembly and the STL meshes in ``src/sim/assets`` (m, y up), which the 3D views and the
Chrono model use. The base origin sits at the arm mount ``ARM_ORIGIN_M`` and the base x, y, z
axes run along CAD −z, −x, +y. With this map the confirmed joint centres lie on the CAD joint
axes to within 3e-5 mm, and the Chrono solve agrees with the base-point theory to 1e-5 mm
(src/sim/chrono_solve.py).

``ARM_ORIGIN_M`` equals ``src/sim/kinematics.ARM_ORIGIN``; a test keeps the two equal.
"""
from __future__ import annotations

from typing import Sequence

import numpy as np

ARM_ORIGIN_M = np.array([0.017017112, 0.622, 0.039200295])

# Columns are the base x, y, z axes written in CAD coordinates.
BASE_TO_CAD = np.array([
    [0.0, -1.0, 0.0],
    [0.0, 0.0, 1.0],
    [-1.0, 0.0, 0.0],
])


def base_point_to_cad(point_mm: Sequence[float]) -> np.ndarray:
    """Base-frame point(s) in mm → CAD-frame point(s) in m; accepts (3,) or (N, 3)."""
    point = np.asarray(point_mm, dtype=float)
    return ARM_ORIGIN_M + point @ BASE_TO_CAD.T / 1000.0


def cad_point_to_base(point_m: Sequence[float]) -> np.ndarray:
    """CAD-frame point(s) in m → base-frame point(s) in mm."""
    point = np.asarray(point_m, dtype=float)
    return 1000.0 * (point - ARM_ORIGIN_M) @ BASE_TO_CAD


def base_vector_to_cad(vector: Sequence[float]) -> np.ndarray:
    """A base-frame vector in CAD axes, same unit."""
    return np.asarray(vector, dtype=float) @ BASE_TO_CAD.T


def cad_vector_to_base(vector: Sequence[float]) -> np.ndarray:
    """A CAD-frame vector in base axes, same unit."""
    return np.asarray(vector, dtype=float) @ BASE_TO_CAD
