"""Per-run diagnostic figures (joint angles, rates, joint-centre speeds, velocity components).

Same paper style and series roles as the three-way figures: theory black dashed; simulation
solid with filled markers; measurement dashed with open markers, its unsmoothed values as a
thin pale line underneath (the manuscript's rule for raw signals); other series (components,
runs, estimators) colour + marker + line style from the palette. A figure is either one panel
or a stack of panels on a shared time axis; the legend sits inside the top panel. Saved at
:data:`fr5lab.plotting.style.DIAGNOSTIC_DPI`.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence

import numpy as np

from fr5lab.plotting import style

TIME_LABEL = "时间 t (s)"
THEORY_TIME_LABEL = "理论时间 t (s)"
RAW_ALPHA = 0.35
RAW_WIDTH = 1.0


@dataclass
class Series:
    """One curve: ``role`` is theory, simulation, measured, raw or series (palette entry ``index``)."""

    time_s: np.ndarray
    values: np.ndarray
    role: str
    label: str = ""
    index: int = 0
    color: Optional[str] = None      # raw lines: defaults to the measurement colour


@dataclass
class Panel:
    ylabel: str
    series: List[Series]


def _draw(ax, item: Series, samples: int) -> None:
    label = item.label or "_nolegend_"
    if item.role == "theory":
        ax.plot(item.time_s, item.values, label=label, zorder=5, **style.THEORY)
    elif item.role == "simulation":
        ax.plot(item.time_s, item.values, label=label, zorder=4, markevery=style.markevery(samples, 1),
                **style.SIMULATION)
    elif item.role == "measured":
        ax.plot(item.time_s, item.values, label=label, zorder=3, markevery=style.markevery(samples, 2),
                **style.MEASUREMENT)
    elif item.role == "raw":
        color = item.color or style.MEASUREMENT["color"]
        ax.plot(item.time_s, item.values, label=label, zorder=2, color=color, linewidth=RAW_WIDTH,
                alpha=RAW_ALPHA, linestyle="-")
    elif item.role == "series":
        k = item.index
        filled = k % 2 == 0
        color = style.COLORS[k % len(style.COLORS)]
        ax.plot(item.time_s, item.values, label=label, zorder=3, color=color,
                linestyle=style.LINESTYLES[k % len(style.LINESTYLES)], linewidth=style.LINE_WIDTH,
                marker=style.MARKERS[k % len(style.MARKERS)], markersize=style.MARKER_SIZE * 0.75,
                markerfacecolor=color if filled else "white", markeredgecolor="white" if filled else color,
                markeredgewidth=1.0 if filled else 1.6, markevery=style.markevery(samples, k))
    else:
        raise ValueError(f"unknown series role {item.role!r}")


def _limits(ax, panel: Panel, x_values: np.ndarray) -> None:
    values = np.concatenate([np.ravel(item.values) for item in panel.series]) if panel.series else np.array([])
    style.set_padded_limits(ax, x_values, values, y_headroom=0.12)


def save_stack(path: Path, panels: Sequence[Panel], xlabel: str = TIME_LABEL,
               panel_height_in: float = 2.6, legend_ncol: int = 2) -> Path:
    """Panels top to bottom; the legend of the top panel lists every labelled series."""
    with style.paper_rc():
        fig, axes = style.new_stack(len(panels), panel_height_in=panel_height_in)
        x_values = np.concatenate([np.ravel(item.time_s) for panel in panels for item in panel.series])
        for ax, panel in zip(axes, panels):
            samples = max((len(item.time_s) for item in panel.series), default=1)
            for item in panel.series:
                _draw(ax, item, samples)
            style.label_axes(ax, None, panel.ylabel)
            _limits(ax, panel, x_values)
        style.label_axes(axes[-1], xlabel, panels[-1].ylabel)
        fig.align_ylabels(axes)
        style.legend_clear_of_data(fig, axes[0], style.inside_legend(axes[0], ncol=legend_ncol))
        return style.save(fig, path, dpi=style.DIAGNOSTIC_DPI)


def save_single(path: Path, ylabel: str, series: Sequence[Series], xlabel: str = TIME_LABEL,
                legend_ncol: int = 1, y_zero: bool = False) -> Path:
    with style.paper_rc():
        fig, ax = style.new_figure()
        samples = max((len(item.time_s) for item in series), default=1)
        for item in series:
            _draw(ax, item, samples)
        style.label_axes(ax, xlabel, ylabel)
        values = np.concatenate([np.ravel(item.values) for item in series])
        style.set_padded_limits(ax, np.concatenate([np.ravel(item.time_s) for item in series]), values,
                                y_zero=y_zero, y_headroom=0.25)
        style.legend_clear_of_data(fig, ax, style.inside_legend(ax, ncol=legend_ncol))
        return style.save(fig, path, dpi=style.DIAGNOSTIC_DPI)


def platform_series(label: str, time_s: np.ndarray, values: np.ndarray, *, raw: Optional[np.ndarray] = None,
                    raw_time_s: Optional[np.ndarray] = None) -> List[Series]:
    """A platform's curve by its key: chrono/sim as simulation, actual*/measured as measurement.

    ``raw`` (with its own time base if given) is drawn as the pale unsmoothed line underneath.
    """
    role = "simulation" if label in ("chrono", "sim") else "measured"
    result = []
    if raw is not None:
        result.append(Series(time_s if raw_time_s is None else raw_time_s, raw, "raw", "实测原始值"))
    result.append(Series(time_s, values, role, PLATFORM_LABELS.get(label, label)))
    return result


PLATFORM_LABELS = {
    "chrono": "仿真（Chrono）",
    "sim": "仿真",
    "actual": "实测（滑动平均）",
    "actual_fit": "实测（局部二次拟合）",
}
