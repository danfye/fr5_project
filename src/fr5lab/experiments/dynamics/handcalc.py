"""What a group computes by hand for experiment 3, and its judgement (table 4.4-5 of the manual).

One case, at the push distance of 40 mm: the forces of the wedge without and with the sand swept up, the
corrected force and what follows from it, the work, and the inertia force of the start. A value counts as
right within 2 %; the angle of the rupture plane, found by trying whole degrees where the force hardly
changes with it, within 2°.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np

from fr5lab.experiments.dynamics import hand
from fr5lab.experiments.dynamics.presets import CASES, PushCase
from fr5lab.tolerance import Judgement

MAX_TRIES = 3
RELATIVE = 0.02
ANGLE_DEG = 2.0
EXAMPLE = (0.050, 90.0)             # depth and rake of the example worked in the manual
INSTEAD = "d50_a60_v30"             # computed by a group that measures nothing else
FLOORS = {"N": 0.05, "mm": 1.0, "N·m": 0.02, "J": 0.02}


@dataclass(frozen=True)
class Item:
    key: str
    group: str
    label: str
    unit: str
    names: Tuple[str, ...]

    @property
    def size(self) -> int:
        return len(self.names)


_FLAT, _FORCES, _WORK = "开始推进时", "推进 40 mm 时", "全程的阻力功与起步时的惯性力"
ITEMS = (
    Item("flat", _FLAT, "没有堆沙时的水平力", "N", ("H_0", r"\beta\,/\,^\circ")),
    Item("loaded", _FORCES, "有堆沙时的水平力", "N", ("H_1", r"\beta\,/\,^\circ")),
    Item("horizontal", _FORCES, "水平阻力", "N", ("H",)),
    Item("vertical", _FORCES, "竖直力", "N", ("V",)),
    Item("height", _FORCES, "作用点到板尖的高度", "mm", ("h",)),
    Item("normal", _FORCES, "垂直板面的力", "N", ("F_n",)),
    Item("moment", _FORCES, "对传感器原点的力矩", "N·m", ("M",)),
    Item("start", _WORK, "起点的阻力", "N", ("H(0)",)),
    Item("middle", _WORK, "中点的阻力", "N", (r"H(s_m/2)",)),
    Item("end", _WORK, "终点的阻力", "N", (r"H(s_m)",)),
    Item("work", _WORK, "阻力功", "J", ("W",)),
    Item("inertia", _WORK, "惯性力", "N", (r"ma_m",)),
)
_ITEM = {item.key: item for item in ITEMS}


def asked_case(pair: Sequence[PushCase]) -> PushCase:
    """The first of the two that is not the example; another one, with their sand, when both are."""
    for case in pair:
        if (case.depth, case.rake_deg) != EXAMPLE:
            return case
    sand = pair[0].sand
    return CASES[INSTEAD].with_sand(unit_weight=sand.unit_weight, friction_deg=sand.friction_deg,
                                    wall_friction_deg=sand.wall_friction_deg)


def answers(case: PushCase) -> Dict[str, np.ndarray]:
    result = hand.solve(case)
    values = {
        "flat": (result.flat, result.flat_beta_deg), "loaded": (result.loaded, result.beta_deg),
        "horizontal": result.horizontal, "vertical": result.vertical, "height": 1e3 * result.point_height,
        "normal": result.normal, "moment": result.moment, "start": result.work_forces[0], "middle": result.work_forces[1],
        "end": result.work_forces[2], "work": result.work, "inertia": hand.inertia_force(case),
    }
    return {key: np.atleast_1d(np.asarray(value, dtype=float)) for key, value in values.items()}


def judge(case: PushCase, submitted: Mapping[str, Sequence[float]]) -> List[Judgement]:
    expected, result = answers(case), []
    for key, values in submitted.items():
        if key not in _ITEM:
            raise ValueError(f"没有手算项 {key!r}。")
        item, wanted = _ITEM[key], expected[key]
        floor = FLOORS[item.unit] if key != "inertia" else 0.0
        relative = float(abs(float(values[0]) - wanted[0]) / max(abs(wanted[0]), floor))
        angle_ok = len(wanted) < 2 or abs(float(values[1]) - wanted[1]) <= ANGLE_DEG
        result.append(Judgement(key, item.label, "|Δ|/|v|", 100 * relative, 100 * RELATIVE, "%", bool(relative <= RELATIVE and angle_ok)))
    return result


def given(case: PushCase) -> Dict[str, float]:
    """The two factors the manual tabulates, for the sand in use, and the mass of the plate."""
    curvature, width = hand.table_factors(case)
    return {"k": float(curvature), "R": float(width), "plate_kg": round(float(case.plate.mass), 3)}
