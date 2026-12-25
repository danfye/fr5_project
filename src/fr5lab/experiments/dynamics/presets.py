"""Sand, plate and the eight pushes of experiment 3 (units: m, N, s, degrees where named so).

Frame B: x is the push direction, z is up, the origin lies on the flat sand surface above
the plate tip at the start of the push. The rake angle alpha is measured from the horizontal
ground in front of the plate to its front face; at 60 degrees the top leans back.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Dict, Tuple


@dataclass(frozen=True)
class Sand:
    """Dry sand: unit weight, internal friction angle and plate-sand friction angle."""
    unit_weight: float = 15.0e3
    friction_deg: float = 35.0
    wall_friction_deg: float = 17.5


ALUMINIUM_DENSITY = 2700.0


@dataclass(frozen=True)
class Plate:
    """One aluminium plate, its upper end bent over by `fold` and screwed to the face of the sensor.

    The front face passes through the sensor origin, `tip_to_sensor` above the tip along the face, so
    the sensor leans back with the plate. With `sensor_leans` False the sensor is upright, straight
    above the tip at any rake angle: the plate on an adapter that the runs of 2026-12-24 assumed.
    """
    width: float = 0.100
    height: float = 0.160
    thickness: float = 0.005
    tip_to_sensor: float = 0.160
    fold: float = 0.045
    sensor_leans: bool = True

    @property
    def mass(self) -> float:
        return ALUMINIUM_DENSITY * self.width * self.thickness * (self.height + self.fold)


@dataclass(frozen=True)
class SandBox:
    """Inner size of the box, sand depth and where the push starts (distance from the back wall)."""
    length: float = 0.50
    width: float = 0.35
    height: float = 0.15
    sand_depth: float = 0.12
    start: float = 0.10


@dataclass(frozen=True)
class PushCase:
    depth: float
    rake_deg: float
    speed: float
    stroke: float = 0.100
    ramp_s: float = 0.5
    sand: Sand = Sand()
    plate: Plate = Plate()
    box: SandBox = SandBox()

    @property
    def name(self) -> str:
        return f"d{self.depth * 1e3:.0f}_a{self.rake_deg:.0f}_v{self.speed * 1e3:.0f}"

    @property
    def sensor_offset(self) -> Tuple[float, float]:
        """x and z of the sensor origin seen from the plate tip."""
        length, lean = self.plate.tip_to_sensor, math.radians(90.0 - self.rake_deg if self.plate.sensor_leans else 0.0)
        return -length * math.sin(lean), length * math.cos(lean)

    def with_sand(self, **changes: float) -> "PushCase":
        return replace(self, sand=replace(self.sand, **changes))


DEPTHS: Tuple[float, ...] = (0.030, 0.050)
RAKES_DEG: Tuple[float, ...] = (90.0, 60.0)
SPEEDS: Tuple[float, ...] = (0.010, 0.030)

CASES: Dict[str, PushCase] = {
    case.name: case
    for case in (PushCase(d, a, v) for d in DEPTHS for a in RAKES_DEG for v in SPEEDS)
}
