"""The part of the sensor calibration that students do (规程 sections 3.6, 5.2 and 5.3).

All of it in the measuring pose, with known weights in known holes:

- zero: the plate without weights, compared with what the teacher's fit predicts;
- check: 500 g in the hole (40, 20), hung five times. Its mean shows whether plate, axes and signs are
  right; nothing may be measured before it passes. Its scatter is the repeatability;
- force: weights up to 2 kg in the middle hole and down again;
- moment: 1 kg in the holes along the x and y axes.

From these the students compute the scale factors, the linearity error and the repeatability. Whether
the scale factors correct later readings is for the teacher to decide.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5lab import ft
from fr5lab.experiments.statics.presets import Hole
from fr5lab.experiments.statics.theory import Load, action_point, resultant
from fr5lab.tolerance import within

CHECK_G, CHECK_HOLE, CHECK_TIMES = 500, (40, 20), 5
FORCE_STEPS_G = (0, 100, 200, 500, 1000, 1500, 2000, 1000, 500, 0)
MOMENT_G = 1000
_ALONG = (-60, -40, -20, 20, 40, 60)
MOMENT_HOLES: Tuple[Hole, ...] = tuple((x, 0) for x in _ALONG) + tuple((0, y) for y in _ALONG)
GROUPS = ("check", "force", "moment")

# Zero: change since the teacher's calibration (a wrong or loose plate shows here).
ZERO_FORCE_N, ZERO_MOMENT_NM = 1.0, 0.05
# Drift of the zero during a series of readings.
DRIFT_FORCE_N, DRIFT_MOMENT_NM = 0.1, 0.01
CHECK_FORCE_N, CHECK_MOMENT_NM, CHECK_POINT_MM = 0.15, 0.01, 3.0
SCALE_RELATIVE, MOMENT_SCALE_RELATIVE = 0.01, 0.02
RESIDUAL_FORCE_N, RESIDUAL_FORCE_RELATIVE = 0.1, 0.01
RESIDUAL_MOMENT_NM, RESIDUAL_MOMENT_RELATIVE = 0.01, 0.02
HYSTERESIS_N = 0.1
REPEAT_FORCE_N, REPEAT_MOMENT_NM = 0.05, 0.005
POINT_RMS_MM = 1.0


@dataclass(frozen=True)
class Step:
    """One reading: what hangs where."""

    key: str
    group: str
    grams: int
    hole: Hole

    def load(self, hook_g: float) -> Load:
        return Load((self.grams + hook_g) / 1000.0 if self.grams else 0.0, float(self.hole[0]), float(self.hole[1]))


def steps() -> List[Step]:
    """Every reading after the zero, in the order they are taken."""
    return ([Step(f"check_{index}", "check", CHECK_G, CHECK_HOLE) for index in range(1, CHECK_TIMES + 1)]
            + [Step(f"force_{index}", "force", grams, (0, 0)) for index, grams in enumerate(FORCE_STEPS_G)]
            + [Step(f"moment_{index}", "moment", MOMENT_G, hole) for index, hole in enumerate(MOMENT_HOLES, start=1)])


STEPS = {step.key: step for step in steps()}
FORCE_FIRST, FORCE_LAST = "force_0", f"force_{len(FORCE_STEPS_G) - 1}"
# The unloaded reading each group is taken against: the last one before it.
ZERO_OF = {"check": "zero", "force": FORCE_FIRST, "moment": FORCE_LAST}


def stack(grams: int, weights_g: Sequence[int]) -> Optional[Tuple[int, ...]]:
    """The fewest weights of the set that make up ``grams``, heaviest first; None when they cannot."""
    best: Optional[Tuple[int, ...]] = None
    pieces = sorted(weights_g, reverse=True)
    for chosen in range(1 << len(pieces)):
        picked = tuple(piece for index, piece in enumerate(pieces) if chosen >> index & 1)
        if sum(picked) == grams and (best is None or len(picked) < len(best)):
            best = picked
    return best


def missing_weights(weights_g: Sequence[int]) -> List[int]:
    """Loads of the schedule the weights at this station cannot make up."""
    return [grams for grams in sorted({step.grams for step in steps()}) if stack(grams, weights_g) is None]


Wrenches = Mapping[str, Sequence[float]]


def change(readings: Wrenches, key: str) -> Optional[np.ndarray]:
    """A reading minus the unloaded one of its group; None until both are there."""
    zero = readings.get(ZERO_OF[STEPS[key].group])
    if zero is None or key not in readings:
        return None
    return np.asarray(readings[key], dtype=float) - np.asarray(zero, dtype=float)


def complete(readings: Wrenches, group: str) -> bool:
    """Every reading of the group is there, and the loaded ones have a vertical force."""
    def usable(step: Step) -> bool:
        if not step.grams:
            return step.key in readings
        found = change(readings, step.key)
        return found is not None and action_point(found) is not None

    return "zero" in readings and all(usable(step) for step in steps() if step.group == group)


def judge_zero(difference: Sequence[float]) -> List[Dict[str, object]]:
    """``PlateFit.zero_change`` of the unloaded reading."""
    return _component_rows(difference, ZERO_FORCE_N, ZERO_MOMENT_NM)


def judge_drift(before: Sequence[float], after: Sequence[float]) -> Dict[str, object]:
    moved = np.abs(np.asarray(after, dtype=float) - np.asarray(before, dtype=float))
    force, moment = float(moved[:3].max()), float(moved[3:].max())
    return {"force_n": force, "moment_nm": moment,
            "passed": within(force, DRIFT_FORCE_N) and within(moment, DRIFT_MOMENT_NM)}


def _component_rows(errors: Sequence[float], force: float, moment: float) -> List[Dict[str, object]]:
    return [{"name": name, "unit": unit, "error": float(error), "threshold": limit, "passed": within(error, limit)}
            for name, unit, error, limit in zip(ft.COMPONENTS, ft.UNITS, errors, (force,) * 3 + (moment,) * 3)]


@dataclass(frozen=True)
class CheckResult:
    rows: Tuple[Dict[str, object], ...]     # mean of the hangings against the theory
    point_mm: Tuple[float, float]
    point_error_mm: float
    force_std_n: float                      # repeatability of Fz
    moment_std_nm: float                    # the larger one of Mx and My
    passed: bool


def evaluate_check(readings: Wrenches, hook_g: float, gravity: float) -> Optional[CheckResult]:
    if not complete(readings, "check"):
        return None
    changes = np.array([change(readings, step.key) for step in steps() if step.group == "check"])
    wanted = resultant([STEPS["check_1"].load(hook_g)], (0.0, 0.0, gravity))
    mean = changes.mean(axis=0)
    rows = _component_rows(mean - wanted, CHECK_FORCE_N, CHECK_MOMENT_NM)
    for row, theory, measured in zip(rows, wanted, mean):
        row.update(theory=float(theory), measured=float(measured))
    point = action_point(mean)
    if point is None:           # readings that cancel each other
        return None
    error = math.hypot(point[0] - CHECK_HOLE[0], point[1] - CHECK_HOLE[1])
    deviations = changes.std(axis=0, ddof=1)
    return CheckResult(tuple(rows), point, error, float(deviations[2]), float(deviations[3:5].max()),
                       all(row["passed"] for row in rows) and within(error, CHECK_POINT_MM))


@dataclass(frozen=True)
class Series:
    """Readings of one channel against the known load, and the line through them."""

    load: Tuple[float, ...]
    reading: Tuple[float, ...]
    line: ft.Line

    @property
    def linearity_percent(self) -> float:
        """Largest residual over the range of the load, % of full scale."""
        return 100.0 * self.line.largest / (max(self.load) - min(self.load))


def _series(readings: Wrenches, chosen: Sequence[Step], channel: int, hook_g: float, gravity: float) -> Series:
    load = [float(resultant([step.load(hook_g)], (0.0, 0.0, gravity))[channel]) for step in chosen]
    reading = [float(change(readings, step.key)[channel]) for step in chosen]
    return Series(tuple(load), tuple(reading), ft.fit_line(load, reading))


@dataclass(frozen=True)
class ForceResult:
    series: Series
    hysteresis_n: float         # same load going up and coming down
    crosstalk_n: float          # largest Fx or Fy

    @property
    def scale(self) -> float:
        return self.series.line.slope


def evaluate_force(readings: Wrenches, hook_g: float, gravity: float) -> Optional[ForceResult]:
    if not complete(readings, "force"):
        return None
    chosen = [step for step in steps() if step.group == "force"]
    series = _series(readings, chosen, 2, hook_g, gravity)
    first: Dict[int, float] = {}
    hysteresis = 0.0
    for step, value in zip(chosen, series.reading):
        hysteresis = max(hysteresis, abs(value - first.setdefault(step.grams, value)))
    crosstalk = max(float(np.abs(change(readings, step.key)[:2]).max()) for step in chosen)
    return ForceResult(series, hysteresis, crosstalk)


@dataclass(frozen=True)
class MomentResult:
    mx: Series                  # holes along y
    my: Series                  # holes along x
    holes: ft.HoleFit
    points_rms_mm: float        # from the points of action found to the holes
    crosstalk_nm: float         # largest Mz


def evaluate_moment(readings: Wrenches, hook_g: float, gravity: float) -> Optional[MomentResult]:
    if not complete(readings, "moment"):
        return None
    chosen = [step for step in steps() if step.group == "moment"]
    along_x = [step for step in chosen if step.hole[0]]
    along_y = [step for step in chosen if step.hole[1]]
    changes = [change(readings, step.key) for step in chosen]
    points = [action_point(value) for value in changes]
    away = np.array(points) - np.array([step.hole for step in chosen], dtype=float)
    return MomentResult(_series(readings, along_y, 3, hook_g, gravity), _series(readings, along_x, 4, hook_g, gravity),
                        ft.fit_holes([step.hole for step in chosen], points),
                        math.sqrt(float((away ** 2).sum()) / len(away)), max(abs(float(value[5])) for value in changes))


# --- what the students compute --------------------------------------------------------------------

@dataclass(frozen=True)
class Question:
    key: str
    label: str
    symbol: str
    unit: str
    slack: float                # allowed difference, in the unit


MAX_TRIES = 3
QUESTIONS = (
    Question("force_scale", "力的比例系数", "k_F", "", 0.003),
    Question("force_linearity", "力的线性误差", r"\delta_L", "%", 0.03),
    Question("mx_scale", "力矩 Mx 的比例系数", "k_{Mx}", "", 0.003),
    Question("my_scale", "力矩 My 的比例系数", "k_{My}", "", 0.003),
    Question("repeatability", "Fz 的重复性", "s", "N", 0.003),
)


def results(readings: Wrenches, hook_g: float, gravity: float) -> Dict[str, Optional[float]]:
    """The value of every question; None while its readings are missing."""
    check = evaluate_check(readings, hook_g, gravity)
    force = evaluate_force(readings, hook_g, gravity)
    moment = evaluate_moment(readings, hook_g, gravity)
    return {
        "force_scale": force and force.scale, "force_linearity": force and force.series.linearity_percent,
        "mx_scale": moment and moment.mx.line.slope, "my_scale": moment and moment.my.line.slope,
        "repeatability": check and check.force_std_n,
    }


def judge(readings: Wrenches, submitted: Mapping[str, float], hook_g: float, gravity: float) -> Dict[str, bool]:
    known = {question.key: question for question in QUESTIONS}
    wanted = results(readings, hook_g, gravity)
    judged = {}
    for key, value in submitted.items():
        if key not in known:
            raise ValueError(f"没有标定计算项 {key!r}。")
        if wanted[key] is None:
            raise ValueError("读数还没有测完，不能核对")
        judged[key] = bool(math.isfinite(value) and abs(value - wanted[key]) <= known[key].slack + 1e-9)
    return judged


# --- is the sensor good enough --------------------------------------------------------------------

def findings(readings: Wrenches, hook_g: float, gravity: float) -> List[Dict[str, object]]:
    """The calibration against the acceptance limits (规程 section 3.7), for the page and the teacher."""
    check = evaluate_check(readings, hook_g, gravity)
    force = evaluate_force(readings, hook_g, gravity)
    moment = evaluate_moment(readings, hook_g, gravity)
    rows: List[Dict[str, object]] = []

    def add(key: str, label: str, value: float, limit: float, unit: str, about: float = 0.0) -> None:
        rows.append({"key": key, "label": label, "value": float(value), "nominal": about, "threshold": float(limit),
                     "unit": unit, "passed": within(value - about, limit)})

    if force:
        full = max(force.series.load)
        add("force_scale", "力的比例系数", force.scale, SCALE_RELATIVE, "", 1.0)
        add("force_linearity", "力的线性误差", force.series.linearity_percent,
            100 * max(RESIDUAL_FORCE_N / full, RESIDUAL_FORCE_RELATIVE), "%")
        add("hysteresis", "加载与卸载之差", force.hysteresis_n, HYSTERESIS_N, "N")
        add("force_crosstalk", "Fx、Fy 的最大读数", force.crosstalk_n,
            max(RESIDUAL_FORCE_N, RESIDUAL_FORCE_RELATIVE * full), "N")
    if moment:
        for name, series in (("mx", moment.mx), ("my", moment.my)):
            shown = {"mx": "Mx", "my": "My"}[name]
            add(f"{name}_scale", f"力矩 {shown} 的比例系数", series.line.slope, MOMENT_SCALE_RELATIVE, "", 1.0)
            add(f"{name}_residual", f"{shown} 对直线的最大偏差", series.line.largest,
                max(RESIDUAL_MOMENT_NM, RESIDUAL_MOMENT_RELATIVE * max(series.load)), "N·m")
        add("points", "作用点与挂孔的偏差", moment.points_rms_mm, POINT_RMS_MM, "mm")
    if check:
        add("repeatability", "Fz 的重复性", check.force_std_n, REPEAT_FORCE_N, "N")
        add("moment_repeatability", "力矩的重复性", check.moment_std_nm, REPEAT_MOMENT_NM, "N·m")
    return rows
