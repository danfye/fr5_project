"""Pass/fail judgements of experiment 2 against the theory (provisional tolerances).

The theory is always the baseline. Each judgement gives the statistic, its threshold in the
same unit and whether it passes; the values are those of the desktop software specification
(docs/frontend/桌面实验软件界面规格.md, section 7) and are revised after calibration and the
first classroom runs.

| object      | statistic                                        | pass                 |
| ----------- | ------------------------------------------------ | -------------------- |
| hand calc   | largest component error / norm of the theory     | <= 2 %               |
| simulation  | max ‖Δ‖ / theory peak, per quantity              | <= 0.1 %             |
| position    | max ‖Δp‖ of the lag-aligned measurement          | <= 0.5 mm            |
| velocity    | RMS ‖Δv‖ / max ‖v‖                               | <= 5 %               |
| acceleration| RMS ‖Δa‖ / max ‖a‖ (local quadratic fit)         | <= 10 %              |
| lag         | estimated delay of the measurement               | 0 to 150 ms          |

The noise of the measured acceleration is 10 to 12 mm/s² RMS whatever the motion, so 10 % of the
peak can only be met when the peak is at least 120 mm/s². Slower motions are not judged
(``passed`` is None); students' conditions are kept above it by :mod:`presets`.

Errors of hand calculations are divided by the vector norm rather than by each component,
because a component can be close to zero; a floor keeps nearly zero vectors judgeable.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, Optional, Sequence

import numpy as np

HANDCALC_RELATIVE = 0.02
SIMULATION_RELATIVE = 0.001
POSITION_MAX_MM = 0.5
VELOCITY_RMS_RELATIVE = 0.05
ACCELERATION_RMS_RELATIVE = 0.10
ACCELERATION_MIN_PEAK_MM_S2 = 120.0
LAG_RANGE_S = (0.0, 0.150)
NOT_ALIGNED = "实测与理论的时间没有对上，不作判定"

# Norm floors for hand-calculation items, per unit, so a nearly zero vector is not judged on noise.
HANDCALC_FLOORS = {"mm": 0.1, "mm/s": 1.0, "mm/s²": 1.0}

QUANTITY_UNITS = {"position": "mm", "velocity": "mm/s", "acceleration": "mm/s²"}
QUANTITY_NAMES = {"position": "位置", "velocity": "速度", "acceleration": "加速度"}


@dataclass(frozen=True)
class Judgement:
    """One judged item: ``value`` and ``threshold`` share ``unit`` (``%`` for relative items).

    ``passed`` is None when the item is measured but not judged; ``note`` then says why. ``value`` is
    None only for a lag that could not be found.
    """

    key: str
    label: str
    statistic: str
    value: Optional[float]
    threshold: float
    unit: str
    passed: Optional[bool]
    note: str = ""

    def as_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class Threshold:
    """A threshold in the unit of the quantity, for drawing in the error panel."""

    statistic: str        # "max" or "rms"
    value: float
    label: str


def _finite(values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=float).ravel()
    return values[np.isfinite(values)]


def rms(values: np.ndarray) -> float:
    values = _finite(values)
    return float(np.sqrt(np.mean(values ** 2))) if values.size else float("nan")


def largest(values: np.ndarray) -> float:
    values = _finite(values)
    return float(values.max()) if values.size else float("nan")


def measured_threshold(quantity: str, theory_peak: float) -> Threshold:
    """The measured-vs-theory threshold of one quantity in its own unit."""
    unit = QUANTITY_UNITS[quantity]
    if quantity == "position":
        return Threshold("max", POSITION_MAX_MM, f"实测判据 max ≤ {POSITION_MAX_MM:g} {unit}")
    fraction = VELOCITY_RMS_RELATIVE if quantity == "velocity" else ACCELERATION_RMS_RELATIVE
    value = fraction * theory_peak
    return Threshold("rms", value, f"实测判据 RMS ≤ {fraction:.0%} 峰值 = {value:.3g} {unit}")


def simulation_threshold(quantity: str, theory_peak: float) -> Threshold:
    unit = QUANTITY_UNITS[quantity]
    value = SIMULATION_RELATIVE * theory_peak
    return Threshold("max", value, f"仿真判据 max ≤ {SIMULATION_RELATIVE:.1%} 峰值 = {value:.2g} {unit}")


def measured_is_judged(quantity: str, theory_peak: float) -> bool:
    """False for an acceleration too small to stand out from the noise of the measurement."""
    return quantity != "acceleration" or theory_peak >= ACCELERATION_MIN_PEAK_MM_S2


def judge_measured(quantity: str, errors: np.ndarray, theory_peak: float, label: Optional[str] = None,
                   aligned: bool = True) -> Judgement:
    """Measured against theory; ``errors`` are the norms of the lag-aligned vector differences.

    Without a lag to align with (``aligned`` False) the errors say nothing about the arm: not judged.
    """
    threshold = measured_threshold(quantity, theory_peak)
    unit = QUANTITY_UNITS[quantity]
    name = label or f"实测{QUANTITY_NAMES[quantity]}"
    if threshold.statistic == "max":
        value = largest(errors)
        return Judgement(f"measured_{quantity}", name, "max", value, threshold.value, unit,
                         bool(np.isfinite(value) and value <= threshold.value) if aligned else None,
                         note="" if aligned else NOT_ALIGNED)
    value = rms(errors)
    relative = value / theory_peak if theory_peak > 0 else float("nan")
    fraction = threshold.value / theory_peak if theory_peak > 0 else float("nan")
    if not aligned or not measured_is_judged(quantity, theory_peak):
        return Judgement(f"measured_{quantity}", name, "rms/peak", 100 * relative, 100 * fraction, "%", None,
                         note="动作较慢，加速度不作判定" if aligned else NOT_ALIGNED)
    return Judgement(f"measured_{quantity}", name, "rms/peak", 100 * relative, 100 * fraction, "%",
                     bool(np.isfinite(relative) and relative <= fraction),
                     note=f"RMS {value:.3g} {unit}，理论峰值 {theory_peak:.3g} {unit}")


def judge_simulation(quantity: str, errors: np.ndarray, theory_peak: float) -> Judgement:
    value = largest(errors)
    relative = value / theory_peak if theory_peak > 0 else float("nan")
    unit = QUANTITY_UNITS[quantity]
    return Judgement(f"simulation_{quantity}", f"仿真{QUANTITY_NAMES[quantity]}", "max/peak", 100 * relative,
                     100 * SIMULATION_RELATIVE, "%", bool(np.isfinite(relative) and relative <= SIMULATION_RELATIVE),
                     note=f"max {value:.3g} {unit}，理论峰值 {theory_peak:.3g} {unit}")


def judge_lag(lag_s: Optional[float]) -> Judgement:
    low, high = LAG_RANGE_S
    if lag_s is None:
        return Judgement("lag", "实测滞后", "lag", None, 1000 * high, "ms", False, note=NOT_ALIGNED)
    passed = low <= lag_s <= high
    return Judgement("lag", "实测滞后", "lag", 1000 * float(lag_s), 1000 * high, "ms", bool(passed),
                     note="" if passed else "滞后不在 0–150 ms 内，实测与理论未能可靠对齐")


def judge_handcalc(key: str, label: str, student: Sequence[float], theory: Sequence[float], unit: str) -> Judgement:
    """Largest component error over the norm of the theory vector (or a floor), against 2 %."""
    student = np.atleast_1d(np.asarray(student, dtype=float))
    theory = np.atleast_1d(np.asarray(theory, dtype=float))
    if student.shape != theory.shape or not np.all(np.isfinite(student)):
        return Judgement(key, label, "max|Δ|/‖v‖", float("nan"), 100 * HANDCALC_RELATIVE, "%", False,
                         note="数值不完整")
    scale = max(float(np.linalg.norm(theory)), HANDCALC_FLOORS.get(unit, 0.0))
    relative = float(np.abs(student - theory).max()) / scale if scale > 0 else float("nan")
    return Judgement(key, label, "max|Δ|/‖v‖", 100 * relative, 100 * HANDCALC_RELATIVE, "%",
                     bool(np.isfinite(relative) and relative <= HANDCALC_RELATIVE))
