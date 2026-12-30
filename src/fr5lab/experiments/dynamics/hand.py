"""The calculation a student does by hand for one push (机械臂理论力学实验.md, experiment 3).

It is the extended wedge of `wedge` with two shortcuts: the factors k (curved rupture surface) and
R (narrow plate) are read from a table with two decimals, and the force at the middle of the
stretch that is compared, 40 mm, stands for the mean over 20 to 60 mm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Sequence, Tuple

import numpy as np

from fr5lab.experiments.dynamics import wedge
from fr5lab.experiments.dynamics.presets import PushCase

STROKE_M = 0.040


@dataclass(frozen=True)
class HandResult:
    friction_deg: float         # phi_r, tan phi_r = sin phi
    curvature: float            # k, from the table
    width: float                # R, from the table
    flat: float                 # H0: flat surface, nothing swept up yet
    flat_beta_deg: float
    loaded: float               # H1: with the sand swept up over STROKE_M
    beta_deg: float
    horizontal: float
    vertical: float
    point_height: float         # of the resultant above the plate tip
    normal: float               # force square to the plate, H sin alpha - V cos alpha
    moment: float               # about the sensor origin
    work_forces: Tuple[float, float, float]    # H at the start, the middle and the end of the stroke
    work: float                 # Simpson's rule through them


def table_factors(case: PushCase) -> Tuple[float, float]:
    """k and R as the manual lists them. They change with the sand, so a new sand needs a new table."""
    friction = wedge.davis_friction_deg(case.sand.friction_deg)
    return round(wedge.curvature_factor(case, friction), 2), round(wedge.narrow_plate_factor(case, friction), 2)


@dataclass(frozen=True)
class _At:
    """What the formulas give at one push distance."""
    loaded: float
    beta: float
    horizontal: float
    vertical: float
    height: float
    normal: float
    moment: float


class _Formulas:
    """Eq. 4.4-5 to 4.4-11 of the manual for one case."""

    def __init__(self, case: PushCase):
        self.case = case
        self.friction = wedge.davis_friction_deg(case.sand.friction_deg)
        self.curvature, self.width = table_factors(case)
        self.flat, self.flat_beta = wedge.plane_push(case, self.friction, 0.0)

    def at(self, stroke: float) -> _At:
        case, rake = self.case, math.radians(self.case.rake_deg)
        loaded, beta = wedge.plane_push(case, self.friction, stroke)
        horizontal = self.curvature * (self.width * self.flat + loaded - self.flat)
        vertical = -horizontal / math.tan(rake + math.radians(case.sand.wall_friction_deg))
        height = (case.depth + stroke / (1.0 / math.tan(rake) + 1.0 / math.tan(beta))) / 3.0
        normal = horizontal * math.sin(rake) - vertical * math.cos(rake)
        return _At(loaded, beta, horizontal, vertical, height, normal,
                   normal * (case.plate.tip_to_sensor - height / math.sin(rake)))


def solve(case: PushCase) -> HandResult:
    formulas = _Formulas(case)
    there = formulas.at(STROKE_M)
    forces = tuple(formulas.at(share * case.stroke).horizontal for share in (0.0, 0.5, 1.0))
    return HandResult(
        friction_deg=formulas.friction, curvature=formulas.curvature, width=formulas.width,
        flat=formulas.flat, flat_beta_deg=math.degrees(formulas.flat_beta),
        loaded=there.loaded, beta_deg=math.degrees(there.beta),
        horizontal=there.horizontal, vertical=there.vertical, point_height=there.height,
        normal=there.normal, moment=there.moment,
        work_forces=forces, work=case.stroke / 6.0 * (forces[0] + 4.0 * forces[1] + forces[2]),
    )


def curves(case: PushCase, strokes_m: Sequence[float]) -> Dict[str, np.ndarray]:
    """H, V and M along the push by the same formulas."""
    formulas = _Formulas(case)
    results = [formulas.at(float(stroke)) for stroke in strokes_m]
    return {"H": np.array([item.horizontal for item in results]), "V": np.array([item.vertical for item in results]),
            "M": np.array([item.moment for item in results])}


def inertia_force(case: PushCase) -> float:
    """The largest m a of the plate while it starts, N."""
    return math.pi * case.plate.mass * case.speed / (2.0 * case.ramp_s)
