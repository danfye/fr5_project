"""The calculation a student does by hand for one push (机械臂理论力学实验.md, experiment 3).

It is the extended wedge of `wedge` with two shortcuts: the factors k (curved rupture surface) and
R (narrow plate) are read from a table with two decimals, and the force at the middle of the
stretch that is compared, 40 mm, stands for the mean over 20 to 60 mm.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple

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


def solve(case: PushCase) -> HandResult:
    friction = wedge.davis_friction_deg(case.sand.friction_deg)
    curvature, width = table_factors(case)
    flat, flat_beta = wedge.plane_push(case, friction, 0.0)

    def push(stroke: float) -> Tuple[float, float, float]:
        loaded, beta = wedge.plane_push(case, friction, stroke)
        return curvature * (width * flat + loaded - flat), loaded, beta

    horizontal, loaded, beta = push(STROKE_M)
    lean = 1.0 / math.tan(math.radians(case.rake_deg))
    vertical = -horizontal / math.tan(math.radians(case.rake_deg + case.sand.wall_friction_deg))
    height = (case.depth + STROKE_M / (lean + 1.0 / math.tan(beta))) / 3.0
    normal = horizontal * math.sin(math.radians(case.rake_deg)) - vertical * math.cos(math.radians(case.rake_deg))
    forces = tuple(push(share * case.stroke)[0] for share in (0.0, 0.5, 1.0))
    return HandResult(
        friction_deg=friction, curvature=curvature, width=width,
        flat=flat, flat_beta_deg=math.degrees(flat_beta), loaded=loaded, beta_deg=math.degrees(beta),
        horizontal=horizontal, vertical=vertical, point_height=height,
        normal=normal,
        moment=normal * (case.plate.tip_to_sensor - height / math.sin(math.radians(case.rake_deg))),
        work_forces=forces, work=case.stroke / 6.0 * (forces[0] + 4.0 * forces[1] + forces[2]),
    )
