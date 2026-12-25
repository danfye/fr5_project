"""Theoretical results of the pushes: forces, moment about the sensor, work and size of the inertia force."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Sequence

import numpy as np

from fr5lab.experiments.dynamics import wedge
from fr5lab.experiments.dynamics.presets import PushCase

ALUMINIUM_DENSITY = 2700.0
TABLE_FILE = "theory_table.csv"
TABLE_STROKES_M = (0.0, 0.020, 0.040, 0.060, 0.100, 0.200)


@dataclass(frozen=True)
class PushTheory:
    """`narrow` is False for a strip cut out of a very wide plate (plane strain)."""
    case: PushCase
    plane: wedge.WedgeResult        # textbook wedge, the same all along the stroke
    inertia_force: float            # largest m a of the plate during the start and stop ramps
    dilation_deg: float = 0.0
    narrow: bool = True

    def extended(self, stroke: float) -> wedge.WedgeResult:
        return wedge.extended(self.case, stroke, self.dilation_deg, self.narrow)

    def moment(self, result: wedge.WedgeResult) -> float:
        return result.moment_about_sensor(self.case.plate.tip_to_sensor, self.case.rake_deg)

    def extended_curves(self, strokes: Sequence[float]) -> np.ndarray:
        """Rows H, V and moment about the sensor of the extended wedge along the stroke."""
        results = [self.extended(float(s)) for s in strokes]
        return np.array([[r.horizontal, r.vertical, self.moment(r)] for r in results]).T

    def extended_mean(self, low: float, high: float) -> np.ndarray:
        """H, V and moment averaged over a stretch of the stroke."""
        return self._integral(low, high) / (high - low)

    def plane_work(self) -> float:
        """Work against the sand over the whole stroke."""
        return self.plane.horizontal * self.case.stroke

    def extended_work(self) -> float:
        return float(self._integral(0.0, self.case.stroke)[0])

    def _integral(self, low: float, high: float) -> np.ndarray:
        strokes = np.linspace(low, high, 41)
        curves = self.extended_curves(strokes)
        return np.sum((curves[:, 1:] + curves[:, :-1]) / 2 * np.diff(strokes), axis=1)


def solve(case: PushCase, dilation_deg: float = 0.0, narrow: bool = True) -> PushTheory:
    plate = case.plate
    mass = ALUMINIUM_DENSITY * plate.width * plate.height * plate.thickness
    return PushTheory(
        case=case,
        plane=wedge.plane(case),
        inertia_force=mass * case.speed * math.pi / (2.0 * case.ramp_s),
        dilation_deg=dilation_deg,
        narrow=narrow,
    )


def write_table(path: Path, cases: Iterable[PushCase]) -> List[PushTheory]:
    """One row for the textbook wedge and one per listed stroke of the extended wedge."""
    results = [solve(case) for case in cases]
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["case", "depth_mm", "rake_deg", "speed_mm_s", "model", "stroke_mm", "beta_deg", "H_N", "V_N",
                         "rupture_length_mm", "moment_Nm", "work_J", "inertia_force_N"])
        for item in results:
            rows = [("plane", "", item.plane, item.plane_work())]
            rows += [("extended", f"{s * 1e3:.0f}", item.extended(s), item.extended_work()) for s in TABLE_STROKES_M]
            for model, stroke, result, work in rows:
                writer.writerow([item.case.name, f"{item.case.depth * 1e3:.0f}", f"{item.case.rake_deg:.0f}",
                                 f"{item.case.speed * 1e3:.0f}", model, stroke, f"{result.beta_deg:.2f}",
                                 f"{result.horizontal:.3f}", f"{result.vertical:.3f}",
                                 f"{result.rupture_length * 1e3:.1f}", f"{item.moment(result):.4f}", f"{work:.3f}",
                                 f"{item.inertia_force:.4f}"])
    return results
