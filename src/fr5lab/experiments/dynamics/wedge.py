"""Force of dry sand on a plate pushed through it.

`plane` is the textbook Coulomb wedge: a wedge under a flat surface, as wide as the plate, with a
plane rupture surface, F = gamma d^2 N w. It does not change along the stroke.

`extended` is the formula of the manual (`hand` has the student's version of it). It drops four
simplifications of the textbook wedge, without a fitted constant:
- the sand swept up by the plate stays on the wedge and adds its weight gamma w d s;
- sand that shears at constant volume resists less (friction angle of Davis);
- the rupture surface of a rough plate is curved (`log_spiral`);
- a narrow plate also moves sand beside it (shape factor of Ovesen, from tests with anchor blocks).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Tuple

from fr5lab.experiments.dynamics.log_spiral import horizontal_factor
from fr5lab.experiments.dynamics.presets import PushCase

_BETA_MIN = math.radians(1.0)


@dataclass(frozen=True)
class WedgeResult:
    """Force of the sand on the plate: H against the push, V upwards, at `point_height` above the tip."""
    beta_deg: float
    factor: float           # N_gamma in F = gamma d^2 N_gamma w
    force: float
    horizontal: float
    vertical: float
    rupture_length: float   # from the tip to where the rupture plane meets the surface
    point_height: float

    def moment_about_sensor(self, case: PushCase) -> float:
        """Moment about the sensor origin (y axis): the force times its lever along the plate face."""
        x, z = case.sensor_offset
        lever_x = x + self.point_height / math.tan(math.radians(case.rake_deg))
        return self.horizontal * (z - self.point_height) + self.vertical * lever_x


def davis_friction_deg(friction_deg: float, dilation_deg: float = 0.0) -> float:
    """Friction angle acting on a slip plane of sand that dilates less than it rubs (Davis, 1968)."""
    phi, psi = math.radians(friction_deg), math.radians(dilation_deg)
    return math.degrees(math.atan(math.cos(psi) * math.sin(phi) / (1.0 - math.sin(psi) * math.sin(phi))))


def _minimise(function: Callable[[float], float], low: float, high: float) -> float:
    """Golden-section search after a coarse scan, for a function with one minimum."""
    count = 400
    grid = [low + (high - low) * i / count for i in range(count + 1)]
    best = min(range(count + 1), key=lambda i: function(grid[i]))
    a, b = grid[max(best - 1, 0)], grid[min(best + 1, count)]
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    while b - a > 1e-10:
        c, d = b - ratio * (b - a), a + ratio * (b - a)
        if function(c) < function(d):
            b = d
        else:
            a = c
    return 0.5 * (a + b)


def _cot(angle: float) -> float:
    return math.cos(angle) / math.sin(angle)


def plane_push(case: PushCase, friction_deg: float, swept: float) -> Tuple[float, float]:
    """H and rupture angle of the plane wedge carrying the sand swept over the stroke `swept`."""
    alpha = math.radians(case.rake_deg)
    phi = math.radians(friction_deg)
    delta = math.radians(case.sand.wall_friction_deg)
    if not 0.0 < alpha + delta < math.pi:
        raise ValueError("板倾角与板面摩擦角之和须在 0° 与 180° 之间")

    def horizontal(beta: float) -> float:
        """H / (gamma d^2 w) for a trial rupture angle."""
        resistance = _cot(alpha + delta) + _cot(beta + phi)
        if resistance <= 1e-9:
            return math.inf
        return ((_cot(alpha) + _cot(beta)) / 2.0 + swept / case.depth) / resistance

    beta = _minimise(horizontal, _BETA_MIN, math.pi / 2.0 - 1e-6)
    return horizontal(beta) * case.sand.unit_weight * case.depth ** 2 * case.plate.width, beta


def _result(case: PushCase, push: float, beta: float, sand_on_plate: float) -> WedgeResult:
    direction = math.radians(case.rake_deg + case.sand.wall_friction_deg)
    force = push / math.sin(direction)
    return WedgeResult(
        beta_deg=math.degrees(beta),
        factor=force / (case.sand.unit_weight * case.depth ** 2 * case.plate.width),
        force=force,
        horizontal=push,
        vertical=-force * math.cos(direction),
        rupture_length=case.depth * _cot(beta),
        point_height=sand_on_plate / 3.0,
    )


def plane(case: PushCase) -> WedgeResult:
    """The textbook wedge."""
    return _result(case, *plane_push(case, case.sand.friction_deg, 0.0), case.depth)


def curvature_factor(case: PushCase, friction_deg: float) -> float:
    """Force with the curved rupture surface / force with the plane one, flat sand."""
    push, _ = plane_push(case, friction_deg, 0.0)
    scale = case.sand.unit_weight * case.depth ** 2 * case.plate.width
    return horizontal_factor(friction_deg, case.sand.wall_friction_deg, case.rake_deg) * scale / push


def narrow_plate_factor(case: PushCase, friction_deg: float) -> float:
    """Force on a plate of finite width / force on the same width of a very wide plate.

    Ovesen (1964) as rearranged by Mokwa and Duncan (2000, eq. 17) for one block whose top is
    level with the sand; the pressure coefficients are those of a vertical plate.
    """
    passive = 2.0 * horizontal_factor(friction_deg, case.sand.wall_friction_deg, 90.0)
    active = math.tan(math.pi / 4.0 - math.radians(friction_deg) / 2.0) ** 2
    return 1.0 + (passive - active) ** (2.0 / 3.0) * 1.6 / (1.0 + 5.0 * case.plate.width / case.depth)


def extended(case: PushCase, stroke: float, dilation_deg: float = 0.0, narrow: bool = True) -> WedgeResult:
    """The wedge after the plate has moved by `stroke`; `narrow=False` for a strip of a very wide plate.

    All swept sand is taken to stay in front of the plate, which overstates the force once much
    of it has run off to the sides (beyond about 100 mm in this experiment).
    """
    friction = davis_friction_deg(case.sand.friction_deg, dilation_deg)
    flat, _ = plane_push(case, friction, 0.0)
    loaded, beta = plane_push(case, friction, stroke)
    sideways = narrow_plate_factor(case, friction) if narrow else 1.0
    push = curvature_factor(case, friction) * (sideways * flat + loaded - flat)
    # The swept sand spread evenly over the wedge raises the sand on the plate by this much.
    raised = stroke / (_cot(math.radians(case.rake_deg)) + _cot(beta))
    return _result(case, push, beta, case.depth + raised)
