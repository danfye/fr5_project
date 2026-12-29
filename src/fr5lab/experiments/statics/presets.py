"""The perforated plate, the weights and the loads a group chooses for experiment 1.

A plan holds everything one group measures: S1, one weight that goes from hole to hole (3 to 5 holes);
S2, two or three weights at once in different holes; and the new centre O' of S4, which needs no
measurement. The plate has 7 × 7 holes 20 mm apart, the middle one on the sensor axis. The arm holds
the flange straight down (``MEASURE_POSE_DEG``) in all of it.

The plan is identified by the first 12 hex digits of the SHA-256 of its canonical parameters, like a
condition of experiment 2.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np

from fr5lab import ft
from fr5lab.experiments.statics.theory import Load, action_point, resultant

EXPERIMENT = "statics"
# The pose of the read-only probe of 2026-12-19 with J4 turned by 0.03°, so that the flange is exactly vertical.
MEASURE_POSE_DEG = (6.54, -59.40, 35.76, -66.36, -90.00, -136.23)
AT_POSE_DEG = 0.1                       # each joint this close to it; MoveJ comes back within 0.01°

PITCH_MM = 20
REACH = 3                               # holes on either side of the middle one
PLATE_EDGE_MM = 160                     # design value; the plate is square
WEIGHTS_G = (100, 200, 500, 1000, 1000)
MAX_TOTAL_G = 2000
SINGLE_HOLES = (3, 5)                   # fewest and most holes of S1
SEVERAL_WEIGHTS = (2, 3)
OFF_CENTRE_MM = 10.0                    # the resultant of S2 lies at least this far from the middle
Hole = Tuple[int, int]


def holes(pitch_mm: int = PITCH_MM, reach: int = REACH) -> Tuple[Hole, ...]:
    """All holes, row by row, x to the right and y down as seen from above."""
    steps = [pitch_mm * index for index in range(-reach, reach + 1)]
    return tuple((x, y) for y in steps for x in steps)


@dataclass(frozen=True)
class Case:
    """One reading of the plan: what hangs on the plate."""

    key: str                            # "s1_1", "s1_2", …, "s2"
    title: str
    loads: Tuple[Load, ...]


@dataclass(frozen=True)
class Plan:
    single_g: int
    single_holes: Tuple[Hole, ...]
    several: Tuple[Tuple[int, Hole], ...]       # (grams, hole)
    centre: Hole                                # O' of S4
    hook_g: float = 0.0
    gravity: float = ft.GRAVITY_M_S2
    psi0_deg: float = 0.0
    pose_deg: Tuple[float, ...] = MEASURE_POSE_DEG

    def canonical(self) -> Dict[str, object]:
        return {
            "experiment": EXPERIMENT,
            "single_g": self.single_g, "single_holes": [list(hole) for hole in self.single_holes],
            "several": [{"g": grams, "hole": list(hole)} for grams, hole in self.several],
            "centre": list(self.centre), "hook_g": round(self.hook_g, 3), "gravity": round(self.gravity, 4),
            "psi0_deg": round(self.psi0_deg, 3), "pose_deg": [round(value, 6) for value in self.pose_deg],
        }

    @property
    def fingerprint(self) -> str:
        text = json.dumps(self.canonical(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]

    @property
    def level(self) -> Tuple[float, float, float]:
        """Gravity in S in the measuring pose, where the plate is level."""
        return (0.0, 0.0, self.gravity)

    def load(self, grams: float, hole: Hole) -> Load:
        return Load((grams + self.hook_g) / 1000.0, float(hole[0]), float(hole[1]))

    def cases(self) -> List[Case]:
        singles = [Case(f"s1_{index}", f"S1 挂点 {index}", (self.load(self.single_g, hole),))
                   for index, hole in enumerate(self.single_holes, start=1)]
        return singles + [Case("s2", "S2", tuple(self.load(grams, hole) for grams, hole in self.several))]

    def case(self, key: str) -> Case:
        for case in self.cases():
            if case.key == key:
                return case
        raise KeyError(key)

    def j4_mm(self) -> Tuple[float, float, float]:
        """Centre of joint 4 in S, the second new centre of S4."""
        return tuple(float(value) for value in ft.point_in_sensor(self.pose_deg, "J4", self.psi0_deg))

    def centres(self) -> List[Dict[str, object]]:
        """The centres of S4: O_s, the chosen hole and J4."""
        return [{"key": "sensor", "point_mm": (0.0, 0.0, 0.0)},
                {"key": "hole", "point_mm": (float(self.centre[0]), float(self.centre[1]), 0.0)},
                {"key": "j4", "point_mm": self.j4_mm()}]


# What the form starts with; not the example of the manual, whose numbers are printed there.
DEFAULT_PLAN = Plan(1000, ((0, 0), (40, 0), (0, -40), (-60, 40)), ((500, (60, 0)), (1000, (-20, 40))), (40, -40))


def plan(data: Mapping[str, object], **settings: object) -> Plan:
    """The plan of a form or of stored parameters; ValueError when something is missing or not a number."""
    try:
        return Plan(int(data["single_g"]), tuple(_hole(item) for item in data["single_holes"]),
                    tuple((int(item["g"]), _hole(item["hole"])) for item in data["several"]),
                    _hole(data["centre"]), **settings)
    except (KeyError, TypeError, IndexError) as error:
        raise ValueError("工况没有填完整") from error


def stored_plan(data: Mapping[str, object]) -> Plan:
    """The plan whose :meth:`Plan.canonical` is ``data``."""
    return plan(data, hook_g=float(data["hook_g"]), gravity=float(data["gravity"]), psi0_deg=float(data["psi0_deg"]),
                pose_deg=tuple(float(value) for value in data["pose_deg"]))


def _hole(item: Sequence[object]) -> Hole:
    x, y = item
    return (int(x), int(y))


def problems(item: Plan, weights_g: Sequence[int] = WEIGHTS_G, grid: Sequence[Hole] = holes()) -> List[str]:
    """What has to change before the plan can be used, in the words of the form; empty when it is fine."""
    found = []
    stock = Counter(int(grams) for grams in weights_g)
    known = set(grid)
    if any(hole not in known for hole in (*item.single_holes, *(hole for _, hole in item.several), item.centre)):
        return ["选了板上没有的孔"]
    fewest, most = SINGLE_HOLES
    if not fewest <= len(item.single_holes) <= most:
        found.append(f"S1 要选 {fewest}～{most} 个孔，现在选了 {len(item.single_holes)} 个")
    elif len(set(item.single_holes)) < len(item.single_holes):
        found.append("S1 的孔不能重复")
    if item.single_g not in stock:
        found.append(f"没有 {item.single_g} g 的砝码")
    fewest, most = SEVERAL_WEIGHTS
    if not fewest <= len(item.several) <= most:
        found.append(f"S2 要同时挂 {fewest}～{most} 个砝码，现在选了 {len(item.several)} 个")
        return found
    if len({hole for _, hole in item.several}) < len(item.several):
        found.append("S2 的几个砝码要挂在不同的孔")
    short = [grams for grams, count in Counter(grams for grams, _ in item.several).items() if count > stock[grams]]
    if short:
        found.append("S2 用的砝码不够：" + "、".join(f"{grams} g 只有 {stock[grams]} 个" for grams in short))
    total = sum(grams for grams, _ in item.several)
    if total > MAX_TOTAL_G:
        found.append(f"S2 的砝码共 {total} g，不能超过 {MAX_TOTAL_G} g")
    if not found and np.hypot(*action_point(resultant(item.case("s2").loads))) < OFF_CENTRE_MM:
        found.append("S2 的合力作用点离板中心太近，请换一个孔")
    if item.centre == (0, 0):
        found.append("新的简化中心 O′ 要偏离板中心")
    return found
