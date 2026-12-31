"""Figures of experiment 1 in the paper style, one physical quantity each.

- :func:`calibration_figure`: readings of one channel against the known load with the fitted line; below,
  how far each reading is from the line, between the limits.
- :func:`points_figure`: the plate seen from the arm, with the points of action by the theory and as
  measured. Every theory point has the circle a measured point must stay in.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence, Tuple

import numpy as np
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Rectangle

from fr5lab.plotting import style

Point = Tuple[float, float]


def calibration_figure(load: Sequence[float], reading: Sequence[float], slope: float, intercept: float, *,
                       load_label: str, reading_label: str, unit: str, limit: float) -> Figure:
    load, reading = np.asarray(load, dtype=float), np.asarray(reading, dtype=float)
    fig, top, bottom = style.new_curve_error_figure()
    ends = np.array([load.min(), load.max()])
    top.plot(ends, slope * ends + intercept, **style.THEORY, label="拟合直线")
    points = {**style.MEASUREMENT, "linestyle": "none"}
    top.plot(load, reading, **points, label="读数")
    style.label_axes(top, None, f"{reading_label} ({unit})")
    style.set_padded_limits(top, load, reading)
    style.legend_clear_of_data(fig, top, style.inside_legend(top))
    residual = reading - (slope * load + intercept)
    bottom.axhline(0.0, color="0.35", linewidth=1.2, label="_ref")
    for value in (-limit, limit):
        bottom.axhline(value, **style.MEASURED_THRESHOLD, label="_ref")
    bottom.plot(load, residual, **points)
    reach = 1.25 * max(limit, float(np.abs(residual).max()))
    bottom.set_ylim(-reach, reach)
    style.label_axes(bottom, f"{load_label} ({unit})", f"偏差 ({unit})")
    return fig


def points_figure(theory: Sequence[Optional[Point]], measured: Sequence[Optional[Point]], limit_mm: float,
                  plate_mm: float, holes: Sequence[Point] = ()) -> Figure:
    fig, ax = style.new_figure()
    half = plate_mm / 2
    ax.add_patch(Rectangle((-half, -half), plate_mm, plate_mm, fill=False, edgecolor="0.45", linewidth=1.6))
    if holes:
        ax.scatter(*np.array(holes, dtype=float).T, s=26, facecolor="0.86", edgecolor="0.6", linewidth=0.6, zorder=1)
    wanted = [point for point in theory if point is not None]
    found = [point for point in measured if point is not None]
    for x, y in wanted:
        ax.add_patch(Circle((x, y), limit_mm, fill=False, edgecolor="black", linestyle=(0, (3, 2)), linewidth=1.4, zorder=2))
    if wanted:
        ax.plot(*np.array(wanted, dtype=float).T, linestyle="none", marker="+", color="black", markersize=13, markeredgewidth=2.2,
                label=style.THEORY_NAME, zorder=3)
    if found:
        ax.plot(*np.array(found, dtype=float).T, linestyle="none", marker="s", markersize=8, markerfacecolor="none",
                markeredgecolor=style.COLORS[1], markeredgewidth=2.0, label=style.MEASUREMENT_NAME, zorder=4)
    ax.set_aspect("equal", adjustable="datalim")
    ax.set_xlim(-half - 8, half + 62)       # the legend is beside the plate
    ax.set_ylim(-half - 8, half + 8)
    style.label_axes(ax, "$x_s$ (mm)", "$y_s$ (mm)")
    style.inside_legend(ax, loc="upper right", handlelength=1.2)
    return fig


def save(fig: Figure, path: Path) -> Path:
    return style.save(fig, path, dpi=style.DIAGNOSTIC_DPI)
