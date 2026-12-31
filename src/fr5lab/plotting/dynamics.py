"""Figures of experiment 3: one quantity against the stroke (theory with simulation, or both with what was
measured), the steady values of several pushes, and the moving sand at the middle of the plate with the
theoretical rupture plane.

Theory is black: dashed for the textbook plane wedge, dash-dotted for the extended wedge of the
manual (swept sand, constant volume, curved rupture surface, finite width). The simulation is blue with
filled markers.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Sequence, Tuple

import numpy as np
from matplotlib.figure import Figure

from fr5lab.plotting import style

STROKE_LABEL = "推进位移 s (mm)"
PLANE = dict(style.THEORY)
EXTENDED = {**style.THEORY, "linestyle": (0, (6.0, 2.0, 1.2, 2.0))}
PLANE_LABEL = f"{style.THEORY_NAME}（平面楔体）"
EXTENDED_LABEL = f"{style.THEORY_NAME}（修正后）"
SIMULATION_LABEL = style.SIMULATION_NAME


@dataclass(frozen=True)
class StrokeCurves:
    """One quantity of one push: the textbook wedge (constant), the extended wedge and the simulation."""
    name: str                    # with its symbol, e.g. "水平阻力 H"
    unit: str
    stroke_mm: np.ndarray
    simulation: np.ndarray
    plane: float
    extended: np.ndarray
    steady_mm: Tuple[float, float]


def stroke_figure(data: StrokeCurves) -> Figure:
    """The quantity above, its difference from both theories in percent below."""
    fig, curves, errors = style.new_curve_error_figure(error_height_in=3.4)
    s = data.stroke_mm
    every = style.markevery(len(s), 1)
    ends = np.array([s[0], s[-1]])
    curves.axvspan(*data.steady_mm, color="0.88", zorder=0, linewidth=0)
    curves.plot(ends, np.full(2, data.plane), label=PLANE_LABEL, zorder=5, **PLANE)
    curves.plot(s, data.extended, label=EXTENDED_LABEL, zorder=5, **EXTENDED)
    curves.plot(s, data.simulation, label=SIMULATION_LABEL, zorder=4, markevery=every, **style.SIMULATION)
    errors.axvspan(*data.steady_mm, color="0.88", zorder=0, linewidth=0)
    errors.axhline(0.0, color="black", linewidth=1.2, zorder=1)
    differences = []
    for value, look, label in ((data.plane, PLANE, "相对平面楔体"), (data.extended, EXTENDED, "相对修正后的理论")):
        difference = 100.0 * (data.simulation - value) / np.abs(value)
        errors.plot(s, difference, label=label, zorder=3, color=style.SIMULATION["color"],
                    linestyle=look["linestyle"], linewidth=style.LINE_WIDTH)
        differences.append(difference[s >= 0.02 * s[-1]])
    style.label_axes(curves, None, f"{data.name} ({data.unit})")
    style.label_axes(errors, STROKE_LABEL, "仿真与理论之差 (%)")
    style.set_padded_limits(curves, s, np.concatenate([data.simulation, data.extended, [data.plane]]), y_zero=True,
                            y_headroom=0.5)
    style.set_padded_limits(errors, s, np.concatenate(differences), y_zero=True, y_headroom=0.45)
    fig.align_ylabels([curves, errors])
    style.legend_clear_of_data(fig, curves, style.inside_legend(curves))
    style.legend_clear_of_data(fig, errors, style.inside_legend(errors, handlelength=3.0))
    return fig


def measured_figure(name: str, unit: str, theory: Tuple[np.ndarray, np.ndarray], simulation: Tuple[np.ndarray, np.ndarray],
                    runs: Sequence[Tuple[np.ndarray, np.ndarray]], steady_mm: Tuple[float, float],
                    limit_percent: Optional[float] = None) -> Figure:
    """One quantity of one push, each as (stroke in mm, values): the repeated pushes with their mean above, how far
    theory and simulation are from that mean, in percent of its average over ``steady_mm``, below.
    """
    fig, curves, errors = style.new_curve_error_figure(error_height_in=3.4)
    s = np.asarray(runs[0][0], dtype=float)
    measured = np.array([np.interp(s, *run) for run in runs])
    mean, every = measured.mean(axis=0), style.markevery(len(s), 1)
    for axes in (curves, errors):
        axes.axvspan(*steady_mm, color="0.88", zorder=0, linewidth=0)
    if len(runs) > 1:
        curves.fill_between(s, measured.min(axis=0), measured.max(axis=0), color=style.MEASUREMENT["color"],
                            alpha=style.BAND_ALPHA, linewidth=0, zorder=1)
    curves.plot(*theory, label=style.THEORY_NAME, zorder=5, **EXTENDED)
    curves.plot(*simulation, label=style.SIMULATION_NAME, zorder=4, markevery=style.markevery(len(simulation[0]), 1), **style.SIMULATION)
    curves.plot(s, mean, label=style.MEASUREMENT_NAME if len(runs) == 1 else f"{style.MEASUREMENT_NAME}（{len(runs)} 次均值）", zorder=3,
                markevery=style.markevery(len(s), 2), **style.MEASUREMENT)
    scale = abs(float(mean[(s >= steady_mm[0]) & (s <= steady_mm[1])].mean()))
    errors.axhline(0.0, color="black", linewidth=1.2, zorder=1)
    differences = []
    for (x, values), look, label in ((theory, EXTENDED, style.THEORY_NAME), (simulation, style.SIMULATION, style.SIMULATION_NAME)):
        difference = 100.0 * (np.interp(s, x, values) - mean) / scale
        marks = {"markevery": every} if "marker" in look else {}
        errors.plot(s, difference, label=label, zorder=3, **marks, **look)
        differences.append(difference)
    if limit_percent is not None:
        for sign in (-1.0, 1.0):
            errors.axhline(sign * limit_percent, zorder=2, label=f"仿真计算允许 ±{limit_percent:.0f}%" if sign > 0 else None,
                           **style.SIMULATION_THRESHOLD)
        differences.append(np.array([-limit_percent, limit_percent]))
    style.label_axes(curves, None, f"{name} ({unit})")
    style.label_axes(errors, STROKE_LABEL, "与测量值之差 (%)")
    style.set_padded_limits(curves, s, np.concatenate([measured.ravel(), theory[1], simulation[1]]), y_zero=True, y_headroom=0.5)
    style.set_padded_limits(errors, s, np.concatenate(differences), y_zero=True, y_headroom=0.6)
    fig.align_ylabels([curves, errors])
    style.legend_clear_of_data(fig, curves, style.inside_legend(curves))
    style.legend_clear_of_data(fig, errors, style.inside_legend(errors, handlelength=3.0))
    return fig


@dataclass(frozen=True)
class SteadyPoint:
    label: str
    plane: float
    extended: float
    simulation: float
    spread: float = 0.0          # from the finest simulation to the value carried on to zero spacing


def steady_figure(name: str, unit: str, points: Sequence[SteadyPoint], limit_percent: Optional[float] = None) -> Figure:
    """Steady values of several pushes side by side, their differences from both theories in percent below.

    `limit_percent` draws the band in which the theory has the right order of magnitude; it is no criterion.
    """
    fig, ax, errors = style.new_curve_error_figure(error_height_in=3.4)
    x = np.arange(len(points), dtype=float)
    width = 0.26
    blue = style.SIMULATION["color"]
    bars = (
        ("plane", -width, PLANE_LABEL, {"facecolor": "white", "hatch": "//"}),
        ("extended", 0.0, EXTENDED_LABEL, {"facecolor": "0.75"}),
        ("simulation", width, SIMULATION_LABEL, {"facecolor": blue}),
    )
    for key, shift, label, look in bars:
        values = [getattr(p, key) for p in points]
        ax.bar(x + shift, values, width, label=label, edgecolor="black", linewidth=1.2, zorder=3, **look)
    spread = [p.spread for p in points]
    if any(spread):
        ax.errorbar(x + width, [p.simulation for p in points], yerr=spread, fmt="none", ecolor="black",
                    elinewidth=1.8, capsize=5, zorder=4)
    differences = []
    for key, shift, label, look in (("plane", -width / 2, "相对平面楔体", {"facecolor": "white", "hatch": "//"}),
                                    ("extended", width / 2, "相对修正后的理论", {"facecolor": blue, "alpha": 0.45})):
        values = np.array([100.0 * (p.simulation - getattr(p, key)) / abs(getattr(p, key)) for p in points])
        errors.bar(x + shift, values, width, label=label, edgecolor=blue, linewidth=1.6, zorder=3, **look)
        for at, value in zip(x + shift, values):
            errors.annotate(f"{value:+.0f}".replace("-", "−"), (at, value), xytext=(0, 4 if value >= 0 else -4),
                            textcoords="offset points", ha="center", va="bottom" if value >= 0 else "top",
                            fontsize=style.TICK_LABEL_SIZE - 3, fontweight="bold", zorder=5,
                            bbox={"facecolor": "white", "edgecolor": "none", "pad": 0.8})
        differences.append(values)
    if limit_percent is not None:
        for sign in (-1.0, 1.0):
            errors.axhline(sign * limit_percent, color="black", linestyle=":", linewidth=1.8, zorder=2,
                           label=f"量级参考 ±{limit_percent:.0f}%" if sign > 0 else None)
        differences.append(np.array([-limit_percent, limit_percent]))
    for axes in (ax, errors):
        axes.axhline(0.0, color="black", linewidth=1.2, zorder=4)
        axes.set_xticks(x)
        axes.set_xlim(-0.6, len(points) - 0.4)
    errors.set_xticklabels([p.label for p in points])
    style.label_axes(ax, None, f"{name} ({unit})")
    style.label_axes(errors, "插入深度，板面倾角", "仿真与理论之差 (%)")
    values = np.array([[p.plane, p.extended, p.simulation + p.spread] for p in points])
    style.set_padded_limits(ax, None, values, y_zero=True, y_headroom=0.5)
    style.set_padded_limits(errors, None, np.concatenate(differences), y_zero=True, y_headroom=0.75)
    fig.align_ylabels([ax, errors])
    style.inside_legend(ax)
    style.inside_legend(errors)
    return fig


def sand_figure(x_mm: np.ndarray, z_mm: np.ndarray, speed_ratio: np.ndarray, plate_outline_mm: np.ndarray,
                rupture_mm: Sequence[Tuple[np.ndarray, dict, str]], spacing_mm: float,
                limits_mm: Tuple[float, float, float, float]) -> Figure:
    """Particles of the middle slice coloured by speed / plate speed, with the theoretical rupture planes."""
    x0, x1, z0, z1 = limits_mm
    panel_width = style.FIGSIZE[0] * 1.5
    height = panel_width * (z1 - z0) / (x1 - x0)
    total_w = style.MARGIN_LEFT_IN + panel_width + 1.55
    total_h = style.MARGIN_BOTTOM_IN + height + 0.3
    fig = style._figure(total_w, total_h)
    ax = fig.add_axes((style.MARGIN_LEFT_IN / total_w, style.MARGIN_BOTTOM_IN / total_h, panel_width / total_w,
                       height / total_h))
    size = (spacing_mm / (x1 - x0) * panel_width * 72.0) ** 2
    dots = ax.scatter(x_mm, z_mm, c=np.clip(speed_ratio, 0.0, 1.2), s=size, cmap="viridis", vmin=0.0, vmax=1.2,
                      linewidths=0, zorder=2)
    ax.fill(plate_outline_mm[:, 0], plate_outline_mm[:, 1], facecolor="0.35", edgecolor="black", linewidth=1.2,
            zorder=5)
    for line, look, label in rupture_mm:
        ax.plot(line[:, 0], line[:, 1], label=label, zorder=6, **{**look, "color": "#D55E00"})
    ax.set_xlim(x0, x1)
    ax.set_ylim(z0, z1)
    style.label_axes(ax, "x (mm)", "z (mm)")
    if rupture_mm:
        style.inside_legend(ax, loc="lower right")
    bar = fig.colorbar(dots, cax=fig.add_axes(((style.MARGIN_LEFT_IN + panel_width + 0.15) / total_w,
                                               style.MARGIN_BOTTOM_IN / total_h, 0.22 / total_w, height / total_h)))
    bar.set_label("沙速 / 板速", fontsize=style.AXIS_LABEL_SIZE - 2, fontweight="bold")
    bar.ax.tick_params(labelsize=style.TICK_LABEL_SIZE - 2)
    return fig


def save(fig: Figure, path: Path, dpi: Optional[int] = None) -> Path:
    return style.save(fig, path, style.DPI if dpi is None else dpi)
