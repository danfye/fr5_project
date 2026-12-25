"""Passive force of dry sand when the rupture surface is curved.

The surface is a logarithmic spiral from the plate tip, continued by a straight Rankine zone up
to the sand surface (Terzaghi's construction). The force follows from the moments about the pole
of the spiral, through which the unknown reaction on the spiral passes. For a rough plate this
gives less than the plane rupture surface of the Coulomb wedge.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

_COUNT = 1201                       # points of the numerical integrals
_MAX_REACH, _MAX_RADIUS = 4.0, 14.0  # search range, in plate depths


def _integral(values: np.ndarray, x: np.ndarray) -> float:
    return float(np.sum((values[1:] + values[:-1]) / 2 * np.diff(x)))


@lru_cache(maxsize=256)
def horizontal_factor(friction_deg: float, wall_friction_deg: float, rake_deg: float) -> float:
    """H / (gamma d^2 w) of a wide plate at depth d under a flat surface."""
    phi, delta, alpha = (math.radians(v) for v in (friction_deg, wall_friction_deg, rake_deg))
    growth = math.tan(phi)
    exit_angle = math.pi / 4 - phi / 2
    passive = math.tan(math.pi / 4 + phi / 2) ** 2
    lean = math.cos(alpha) / math.sin(alpha)        # the plate top lies this far behind the tip
    lift = -math.cos(alpha + delta) / math.sin(alpha + delta)   # V / H of the sand on the plate
    on_plate = np.linspace(-lean, 0.0, _COUNT)
    radius = np.linspace(1e-3, _MAX_RADIUS, 1500)

    def force(reach: float) -> float:
        """Depth 1, unit weight 1; the Rankine zone begins at x = reach ahead of the tip."""
        corner = 1.0 - (reach + lean) * math.tan(exit_angle)    # its lower corner

        def pole(r):
            return reach - r * math.cos(exit_angle), corner + r * math.sin(exit_angle)

        def miss(r):
            x, z = pole(r)
            turn = np.arctan2(corner - z, reach - x) - np.arctan2(-z, -x)
            return r - np.hypot(x, z) * np.exp(turn * growth)

        errors = miss(radius)
        lowest = math.inf
        for i in np.nonzero(errors[1:] * errors[:-1] < 0.0)[0]:
            low, high = radius[i], radius[i + 1]
            for _ in range(60):
                middle = (low + high) / 2
                low, high = (middle, high) if miss(middle) * miss(low) > 0.0 else (low, middle)
            x0, z0 = pole(low)
            start, end = math.atan2(-z0, -x0), math.atan2(corner - z0, reach - x0)
            if end <= start:
                continue
            angle = np.linspace(start, end, _COUNT)
            r = math.hypot(x0, z0) * np.exp((angle - start) * growth)
            x, z = x0 + r * np.cos(angle), z0 + r * np.sin(angle)
            weight_moment = _integral((1.0 - z) * (x - x0), x)
            if lean > 0.0:
                weight_moment += _integral((1.0 + on_plate / lean) * (on_plate - x0), on_plate)
            height = 1.0 - corner
            thrust_moment = passive * height ** 2 / 2 * (z0 - corner - height / 3)
            plate_arm = (z0 - 1 / 3) - lift * (-lean / 3 - x0)
            push = (weight_moment + thrust_moment) / plate_arm
            if push > 0.0:
                lowest = min(lowest, push)
        return lowest

    grid = np.linspace(0.05, _MAX_REACH, 80)
    values = [force(float(reach)) for reach in grid]
    best = int(np.argmin(values))
    fine = np.linspace(grid[max(best - 1, 0)], grid[min(best + 1, len(grid) - 1)], 25)
    return min(force(float(reach)) for reach in fine)
