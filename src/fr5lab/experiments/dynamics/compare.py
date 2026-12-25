"""Compare finished SPH pushes with the wedge theory: steady force, moment and work, figures, a table."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from matplotlib.figure import Figure

from fr5lab.experiments.dynamics import sph_result, theory
from fr5lab.experiments.dynamics.presets import PushCase
from fr5lab.plotting import dynamics as plots
from fr5lab.plotting import style

TABLE_FILE = "comparison.csv"
THEORY_LIMIT_PERCENT = 50.0      # the manual: order of magnitude of theory against measurement, no pass or fail
QUANTITIES = (("H", "N"), ("V", "N"), ("M", "Nm"))


@dataclass(frozen=True)
class Comparison:
    case: PushCase
    push: sph_result.SphPush
    theory: theory.PushTheory
    simulated: np.ndarray       # steady H, V and moment about the sensor
    front: np.ndarray           # steady H and V on the front face alone, which is what the theory describes
    extended: np.ndarray        # the same of the extended wedge, averaged over the same stretch
    work: Optional[float]       # only when the simulation covers the whole stroke

    @property
    def plane(self) -> np.ndarray:
        result = self.theory.plane
        return np.array([result.horizontal, result.vertical, self.theory.moment(result)])

    @property
    def spacing(self) -> float:
        return float(self.push.summary["spacing_m"])

    @property
    def point_height(self) -> float:
        """Height above the tip at which the simulated force gives the simulated moment about the sensor."""
        horizontal, vertical, moment = self.simulated
        x, z = self.case.sensor_offset
        slope = 1.0 / math.tan(math.radians(self.case.rake_deg))
        return (z * horizontal + x * vertical - moment) / (horizontal - vertical * slope)


def difference(value: float, reference: float) -> float:
    return (value - reference) / abs(reference)


def compare(folder: Path, case: PushCase) -> Comparison:
    push = sph_result.load(folder)
    sph_result.check_case(push, case)
    low, high = sph_result.STEADY_WINDOW_M
    expected = theory.solve(case, dilation_deg=push.settings["Granular Phase"]["MC dilation angle (deg)"],
                            narrow=not push.settings["Plate Push"]["Periodic Y"])
    curves = (push.horizontal, push.vertical, push.moment(case))
    return Comparison(
        case=case,
        push=push,
        theory=expected,
        simulated=np.array([push.mean(values, low, high) for values in curves]),
        front=np.array([push.mean(values, low, high) for values in push.faces["front"].T]),
        extended=expected.extended_mean(low, high),
        work=push.work() if push.stroke[-1] > case.stroke - 1e-3 else None,
    )


@dataclass(frozen=True)
class ZeroSpacing:
    """Steady values of one case carried on to zero particle spacing, along the line through its runs."""
    case: PushCase
    plane: np.ndarray
    extended: np.ndarray
    simulated: np.ndarray
    front: np.ndarray
    step: np.ndarray            # how far the line goes on from the finest run, for `simulated`
    spacings: Tuple[float, ...]


def to_zero_spacing(items: Sequence[Comparison]) -> List[ZeroSpacing]:
    """One entry per group of runs of the same case that differ in spacing only."""
    groups: Dict[str, List[Comparison]] = {}
    for item in items:
        settings = item.push.settings
        same = [item.case.name, settings["Plate Push"]["Periodic Y"], settings["Granular Phase"],
                settings["Boundary Conditions"]]
        groups.setdefault(repr(same), []).append(item)
    results = []
    for runs in groups.values():
        runs = sorted(runs, key=lambda item: item.spacing)
        spacings = tuple(item.spacing for item in runs)
        if len(set(spacings)) < 2:
            continue
        simulated, front = (np.polyfit(spacings, [getattr(item, name) for item in runs], 1)[1]
                            for name in ("simulated", "front"))
        results.append(ZeroSpacing(runs[0].case, runs[0].plane, runs[0].extended, simulated, front,
                                   np.abs(simulated - runs[0].simulated), spacings))
    return results


def write_table(path: Path, items: Sequence[Comparison]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["run", "case", "spacing_mm", "quantity", "unit", "theory_plane", "theory_extended",
                         "simulation", "difference_plane_percent", "difference_extended_percent",
                         "simulation_front_face", "difference_front_face_percent"])
        entries = [(item.push.folder.name, item.spacing, item) for item in items]
        entries += [("zero_spacing", 0.0, item) for item in to_zero_spacing(items)]
        for run, spacing, item in entries:
            rows = [(name, unit, item.plane[k], item.extended[k], item.simulated[k])
                    for k, (name, unit) in enumerate(QUANTITIES)]
            if getattr(item, "work", None) is not None:
                rows.append(("W", "J", item.theory.plane_work(), item.theory.extended_work(), item.work))
            for k, (name, unit, plane, extended, simulated) in enumerate(rows):
                front = item.front[k] if name in ("H", "V") else None
                writer.writerow([run, item.case.name, f"{spacing * 1e3:.2f}", name, unit,
                                 f"{plane:.4f}", f"{extended:.4f}", f"{simulated:.4f}",
                                 f"{100 * difference(simulated, plane):.1f}",
                                 f"{100 * difference(simulated, extended):.1f}",
                                 "" if front is None else f"{front:.4f}",
                                 "" if front is None else f"{100 * difference(front, extended):.1f}"])


def stroke_curves(item: Comparison) -> Dict[str, plots.StrokeCurves]:
    push = item.push
    coarse = np.linspace(0.0, push.stroke[-1], 81)
    curves = item.theory.extended_curves(coarse)
    steady = tuple(1e3 * v for v in sph_result.STEADY_WINDOW_M)
    named = (("horizontal", "水平阻力 H", "N", push.horizontal),
             ("vertical", "竖直力 V", "N", push.vertical),
             ("moment", "对传感器原点的力矩 M", "N·m", push.moment(item.case)))
    return {key: plots.StrokeCurves(name, unit, 1e3 * push.stroke, sph_result.smooth(values, push.stroke),
                                    item.plane[k], np.interp(push.stroke, coarse, curves[k]), steady)
            for k, (key, name, unit, values) in enumerate(named)}


def sand_picture(item: Comparison, stroke: float):
    """Sand speed in the middle slice at one stroke, with the theoretical rupture planes."""
    push, case = item.push, item.case
    frames = [(abs(sph_result.read_frame(path)[1] - stroke), path) for path in sph_result.frame_files(push.folder)]
    _, tip_x, tip_z, table = sph_result.read_frame(min(frames)[1])
    table = table[np.abs(table[:, 1]) < 0.6 * item.spacing]
    speed = np.linalg.norm(table[:, 3:6], axis=1) / case.speed
    alpha = math.radians(case.rake_deg)
    up = np.array([-math.cos(alpha), math.sin(alpha)]) * push.settings["Plate Push"]["Plate Height"]
    across = np.array([-push.settings["Plate Push"]["Plate Thickness"] / math.sin(alpha), 0.0])
    tip = np.array([tip_x, tip_z])
    outline = 1e3 * np.array([tip, tip + up, tip + up + across, tip + across])
    lines = []
    for result, look, label in ((item.theory.plane, plots.PLANE, "平面楔体的破裂面"),
                                (item.theory.extended(tip_x), plots.EXTENDED, "修正后的破裂面（取平面）")):
        end = tip + np.array([result.rupture_length, case.depth])
        lines.append((1e3 * np.array([tip, end]), look, label))
    x = 1e3 * tip_x
    return plots.sand_figure(1e3 * table[:, 0], 1e3 * table[:, 2], speed, outline, lines, 1e3 * item.spacing,
                             (x - 70.0, x + 210.0, -100.0, 50.0))


def steady_figures(items: Sequence[Comparison]) -> List[Tuple[str, Figure]]:
    """Steady H, V and moment of several pushes; carried on to zero spacing when the runs allow it."""
    steady = to_zero_spacing(items) or items
    figures = []
    for k, (key, name, unit) in enumerate((("horizontal", "平均水平阻力 H", "N"), ("vertical", "平均竖直力 V", "N"),
                                           ("moment", "平均力矩 M", "N·m"))):
        points = [plots.SteadyPoint(f"{i.case.depth * 1e3:.0f} mm, {i.case.rake_deg:.0f}°", i.plane[k], i.extended[k],
                                    i.simulated[k], float(i.step[k]) if isinstance(i, ZeroSpacing) else 0.0)
                  for i in steady]
        figures.append((key, plots.steady_figure(name, unit, points, THEORY_LIMIT_PERCENT)))
    return figures


def write_figures(folder: Path, items: Sequence[Comparison]) -> List[Path]:
    written = []
    with style.paper_rc():
        for item in items:
            for key, curves in stroke_curves(item).items():
                written.append(plots.save(plots.stroke_figure(curves), folder / f"{item.push.folder.name}_{key}.png"))
            if sph_result.frame_files(item.push.folder):
                middle = sum(sph_result.STEADY_WINDOW_M) / 2
                written.append(plots.save(sand_picture(item, middle), folder / f"{item.push.folder.name}_sand.png"))
        if len(items) > 1:
            written += [plots.save(figure, folder / f"steady_{key}.png") for key, figure in steady_figures(items)]
    return written
