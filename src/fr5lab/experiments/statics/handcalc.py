"""Hand calculation of experiment 1 and its judgement.

A group computes, for the plan it chose: the principal vector and moment of the case of S1 with the
largest moment; those of S2 and the point of its resultant; and the moment of S2 about the two new
centres of S4. The components that are zero by eq. 4.3-3 and 4.3-4 are not asked for. A value counts as
right within 1 %: the largest component error over the size of the vector, or over a floor when the
vector is small, so that three decimals are always enough.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np

from fr5lab.experiments.statics.presets import Case, Plan
from fr5lab.experiments.statics.theory import about, action_point, resultant
from fr5lab.tolerance import STATICS_HANDCALC_RELATIVE, Judgement

MAX_TRIES = 3
FLOORS = {"N": 1.0, "N·m": 0.1, "mm": 10.0}


@dataclass(frozen=True)
class Item:
    key: str
    group: str
    label: str
    unit: str
    names: Tuple[str, ...]              # the components, as formulas

    @property
    def size(self) -> int:
        return len(self.names)


def asked_case(plan: Plan) -> Case:
    """The case of S1 to compute: the one with the largest moment."""
    return max(plan.cases()[:-1], key=lambda case: float(np.linalg.norm(resultant(case.loads, plan.level)[3:])))


def items(plan: Plan) -> List[Item]:
    single, x, y = asked_case(plan), *plan.centre
    first = f"{single.title}，孔 ({_mm(single.loads[0].x_mm)}, {_mm(single.loads[0].y_mm)})"
    moments = ("M_x", "M_y")
    return [
        Item("s1_force", first, "主矢", "N", ("F_z",)),
        Item("s1_moment", first, "主矩", "N·m", moments),
        Item("s2_force", "S2", "主矢", "N", ("F_z",)),
        Item("s2_moment", "S2", "主矩", "N·m", moments),
        Item("s2_point", "S2", "合力作用点", "mm", ("x_C", "y_C")),
        Item("hole_moment", "S4，简化中心换到别处", f"对孔 ({_mm(x)}, {_mm(y)}) 的主矩", "N·m", ("M_x'", "M_y'")),
        Item("j4_moment", "S4，简化中心换到别处", "对 J4 的主矩", "N·m", ("M_x'", "M_y'")),
    ]


def _mm(value: float) -> str:
    return f"{value:g}".replace("-", "−")


def answers(plan: Plan) -> Dict[str, np.ndarray]:
    single = resultant(asked_case(plan).loads, plan.level)
    several = resultant(plan.case("s2").loads, plan.level)
    centres = {item["key"]: item["point_mm"] for item in plan.centres()}
    return {
        "s1_force": single[2:3], "s1_moment": single[3:5],
        "s2_force": several[2:3], "s2_moment": several[3:5], "s2_point": np.array(action_point(several)),
        "hole_moment": about(several, centres["hole"])[3:5], "j4_moment": about(several, centres["j4"])[3:5],
    }


def judge(plan: Plan, submitted: Mapping[str, Sequence[float]]) -> List[Judgement]:
    known, expected = {item.key: item for item in items(plan)}, answers(plan)
    result = []
    for key, values in submitted.items():
        if key not in known:
            raise ValueError(f"没有手算项 {key!r}。")
        item, wanted = known[key], expected[key]
        scale = max(float(np.linalg.norm(wanted)), FLOORS[item.unit])
        relative = float(np.abs(np.asarray(values, dtype=float) - wanted).max()) / scale
        result.append(Judgement(key, item.label, "max|Δ|/‖v‖", 100 * relative, 100 * STATICS_HANDCALC_RELATIVE, "%",
                                bool(relative <= STATICS_HANDCALC_RELATIVE)))
    return result
