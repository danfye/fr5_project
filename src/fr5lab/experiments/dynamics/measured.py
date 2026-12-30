"""From the readings of the force sensor and the joint angles to the results of one measured push.

Everything is a difference to the zero reading taken above the sand in the same orientation, so the weight of
the plate is out of it. H is against the push, V upwards, M about the sensor origin, as in `theory`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np

from fr5lab import ft
from fr5lab.experiments.dynamics import arm_path
from fr5lab.experiments.dynamics.presets import Plate, PushCase
from fr5lab.experiments.dynamics.sph_result import STEADY_WINDOW_M, smooth

QUANTITIES = ("H", "V", "M")
AT_DEPTH_M = 0.0015             # the tip counts as at depth within this
BACK_M = 0.001                  # an arm that stands still may swing back this far
CURVE_STEP_M = 0.0005

CHECK_MASS_KG = 1.0
CHECK_LIMITS = {"Fz": 0.15, "Fx": 0.15, "My": 0.02}      # My: the cord lies within 2 mm of where it should
ZERO_DRIFT_N = 0.2


def push_forces(wrench: np.ndarray, rake_deg: float) -> np.ndarray:
    """H, V, M (N, 3) from wrenches (N, 6) in the sensor frame."""
    rake = math.radians(rake_deg)
    force_x, force_z = wrench[..., 0], wrench[..., 2]
    return np.stack([-(force_x * math.sin(rake) + force_z * math.cos(rake)),
                     force_x * math.cos(rake) - force_z * math.sin(rake), -wrench[..., 4]], axis=-1)


def self_check(rake_deg: float, mass_kg: float, hole_mm: float, gravity: float = ft.GRAVITY_M_S2) -> Dict[str, float]:
    """What the sensor should show for a weight on a cord through the hole of the plate, ``hole_mm`` from its origin.

    The cord comes out at the back of the plate and hangs down past the tip, clear of the leaning plate: it pulls
    at the back edge of the hole, one plate thickness behind the front face that goes through the origin.
    """
    rake, weight = math.radians(rake_deg), mass_kg * gravity
    force_x, force_z = -weight * math.cos(rake), weight * math.sin(rake)
    return {"Fz": force_z, "Fx": force_x, "My": force_x * hole_mm / 1e3 + force_z * Plate().thickness}


@dataclass(frozen=True)
class MeasuredPush:
    stroke: np.ndarray                  # m, regular
    curves: Dict[str, np.ndarray]       # running means over 4 mm
    means: Dict[str, float]             # over the stretch that is compared
    work: float                         # over the whole stroke, J
    depth: float                        # of the tip while it was pushed, m
    speed: float                        # mean over the stretch that is compared, m/s


def evaluate(case: PushCase, place: arm_path.Place, time_s: np.ndarray, q_deg: np.ndarray, wrench: np.ndarray) -> MeasuredPush:
    """One push from everything recorded on the way; ``wrench`` in the sensor frame, zero already taken off."""
    tips = arm_path.tips(case, place, q_deg)
    deep = tips[:, 2] < tips[:, 2].min() + AT_DEPTH_M
    first, last = int(np.argmax(deep)), len(deep) - int(np.argmax(deep[::-1]))
    x, forces, times = tips[first:last, 0], push_forces(np.asarray(wrench, dtype=float)[first:last], case.rake_deg), time_s[first:last]
    leaving = AT_DEPTH_M / math.tan(math.radians(case.rake_deg))        # a leaning plate goes back on its first way up
    if len(x) < 10 or not deep[first:last].all() or (np.maximum.accumulate(x) - x).max() > BACK_M + leaving:
        raise ValueError("记录里没有完整的一次推进")
    forward = np.concatenate([[True], x[1:] > np.maximum.accumulate(x)[:-1]])      # each distance once
    x, forces, times = x[forward], forces[forward], times[forward]
    if x[0] > 0.002 or x[-1] < case.stroke - 0.002:
        raise ValueError("推进没有走完全程")

    def integral(values: np.ndarray, low: float, high: float) -> float:
        inside = (x > low) & (x < high)
        s = np.concatenate([[low], x[inside], [high]])
        v = np.interp(s, x, values)
        return float(np.sum((v[1:] + v[:-1]) / 2 * np.diff(s)))

    low, high = STEADY_WINDOW_M
    strokes = np.arange(0.0, case.stroke + CURVE_STEP_M / 2, CURVE_STEP_M)
    begin, end = np.interp([low, high], x, times)
    return MeasuredPush(
        stroke=strokes,
        curves={key: np.interp(strokes, x, smooth(forces[:, k], x)) for k, key in enumerate(QUANTITIES)},
        means={key: integral(forces[:, k], low, high) / (high - low) for k, key in enumerate(QUANTITIES)},
        work=integral(forces[:, 0], 0.0, case.stroke),
        depth=-float(np.median(tips[first:last, 2])),
        speed=(high - low) / float(end - begin),
    )


def spread(values: Tuple[float, ...]) -> Tuple[float, float]:
    """Mean of the repeated pushes and half the distance between the largest and the smallest."""
    return float(np.mean(values)), float(np.ptp(values)) / 2.0
