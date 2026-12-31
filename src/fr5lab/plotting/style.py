"""Curve style of the group's SPH-ANCF manuscript, for FR5 figures in the docs and the desktop software.

The constants and helpers follow ``scripts/paper_curve_style.py`` of the SPH-ANCF manuscript
(unified 2026-11-06), copied rather than imported because that repository is separate and private:
8 x 6 in canvas at 300 dpi with a fixed axes box, bold Times-like serif with STIX mathtext,
axis labels and legends 21 pt, tick labels 19 pt, lines 2.6, markers 11, spines 1.3, dotted
grey grid, bold legends inside the axes and kept clear of the data.

Additions for FR5: Chinese labels fall back glyph by glyph to a CJK serif font; rows of panels
and the curve-over-error figure repeat the single-panel margins so every panel prints with
the same typography. Series roles follow the manuscript: the theory (reference) is a black
dashed line, the simulation a solid line with filled markers, the measurement a dashed line
with open markers.

Use :func:`paper_rc` around figure creation and saving (it leaves the caller's rcParams
untouched), or :func:`apply` once at start-up in an application that uses this style throughout.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

import matplotlib
import numpy as np
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.legend import Legend
from matplotlib.legend_handler import HandlerTuple

FIGSIZE = (8.0, 6.0)
DPI = 300
# Per-run diagnostic figures (fr5lab.plotting.diagnostics) keep the typography at half the
# resolution: a full run writes about 30 of them.
DIAGNOSTIC_DPI = 150
AXIS_LABEL_SIZE = 21
TICK_LABEL_SIZE = 19
LEGEND_SIZE = 21
LEGEND_SIZE_MIN = 17       # a long entry is set smaller rather than run out of the axes
LINE_WIDTH = 2.6
MARKER_SIZE = 11.0
MARKER_EDGE_WIDTH = 1.0
SPINE_WIDTH = 1.3
GRID_STYLE = {"linestyle": ":", "linewidth": 0.9, "color": "0.55", "alpha": 0.55}
LEGEND_INSET = 0.02
# Margins of the manuscript's fixed axes box (left 0.165, right 0.97, bottom 0.145, top 0.965 of 8 x 6 in).
MARGIN_LEFT_IN = 0.165 * FIGSIZE[0]
MARGIN_RIGHT_IN = 0.03 * FIGSIZE[0]
MARGIN_BOTTOM_IN = 0.145 * FIGSIZE[1]
MARGIN_TOP_IN = 0.035 * FIGSIZE[1]
PANEL_HEIGHT_IN = FIGSIZE[1] - MARGIN_BOTTOM_IN - MARGIN_TOP_IN
AXIS_EDGE_PAD = 0.06
Y_LOWER_PAD = 0.05
NUMERIC_FLOOR = 1e-9   # relative spread below which a curve counts as constant
FLAT_BAND = 1.0        # y range (data units) drawn around a constant curve
# The three results as every legend and table head names them.
THEORY_NAME = "理论计算值"
SIMULATION_NAME = "仿真计算值"
MEASUREMENT_NAME = "实验测量值"
COLORS = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#7F3C8D", "#11A579", "#666666"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "h", "*"]
LINESTYLES = ["-", "--", "-.", ":", (0, (5, 2)), (0, (3, 1, 1, 1)), (0, (1, 1)), (0, (5, 1, 1, 1))]
MARKERS_PER_CURVE = 12

# Series roles shared by every theory / simulation / measurement figure.
THEORY = {"color": "#000000", "linestyle": "--", "linewidth": LINE_WIDTH}
SIMULATION = {"color": COLORS[0], "linestyle": "-", "linewidth": LINE_WIDTH, "marker": "o",
              "markersize": MARKER_SIZE * 0.8, "markeredgecolor": "white", "markeredgewidth": MARKER_EDGE_WIDTH}
MEASUREMENT = {"color": COLORS[1], "linestyle": (0, (5.0, 2.0)), "linewidth": LINE_WIDTH, "marker": "s",
               "markersize": MARKER_SIZE * 0.75, "markerfacecolor": "white", "markeredgecolor": COLORS[1],
               "markeredgewidth": 1.6}
BAND_ALPHA = 0.2
MEASURED_THRESHOLD = {"color": "#000000", "linestyle": (0, (7.0, 3.0)), "linewidth": 1.8}
SIMULATION_THRESHOLD = {"color": "#000000", "linestyle": (0, (1.2, 2.2)), "linewidth": 2.0}
MEASURED_LEVEL = {"color": COLORS[1], "linestyle": "-", "linewidth": 1.4}    # the measured RMS (or max) itself

_SERIF = ["Times New Roman", "Nimbus Roman", "Noto Serif CJK SC", "Noto Serif CJK JP", "Source Han Serif SC",
          "Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Micro Hei", "DejaVu Serif"]


def _installed(families: Sequence[str]) -> List[str]:
    """Families present on this machine, in order; DejaVu Serif (bundled) always ends the list."""
    present = {font.name for font in font_manager.fontManager.ttflist}
    return [family for family in families if family in present or family == "DejaVu Serif"]


def rc_params() -> Dict[str, object]:
    return {
        # An explicit family list, not "serif": matplotlib falls back glyph by glyph only along
        # font.family, so Chinese characters reach the CJK font only this way.
        "font.family": _installed(_SERIF),
        "font.serif": _installed(_SERIF),
        "font.size": LEGEND_SIZE,
        "font.weight": "bold",
        "mathtext.fontset": "stix",
        "axes.labelsize": AXIS_LABEL_SIZE,
        "axes.titlesize": AXIS_LABEL_SIZE,
        "axes.labelweight": "bold",
        "axes.titleweight": "bold",
        "axes.linewidth": SPINE_WIDTH,
        "axes.labelpad": 5.0,
        "xtick.labelsize": TICK_LABEL_SIZE,
        "ytick.labelsize": TICK_LABEL_SIZE,
        "xtick.major.width": SPINE_WIDTH,
        "ytick.major.width": SPINE_WIDTH,
        "xtick.major.size": 5.0,
        "ytick.major.size": 5.0,
        "legend.fontsize": LEGEND_SIZE,
        "lines.linewidth": LINE_WIDTH,
        "lines.markersize": MARKER_SIZE,
        "lines.markeredgewidth": MARKER_EDGE_WIDTH,
        "savefig.dpi": DPI,
        "savefig.bbox": None,
        "savefig.facecolor": "white",
        "pdf.fonttype": 42,
        "axes.formatter.use_mathtext": True,
        "axes.unicode_minus": True,
    }


def apply() -> None:
    """Set the style globally (for an application that draws all its curves this way)."""
    matplotlib.rcParams.update(rc_params())


_ONE_AT_A_TIME = threading.RLock()      # rcParams belong to the whole process


@contextmanager
def paper_rc() -> Iterator[None]:
    """The style for the figures created and saved inside the block; other threads wait with theirs."""
    with _ONE_AT_A_TIME, matplotlib.rc_context(rc_params()):
        yield


def _figure(width_in: float, height_in: float) -> Figure:
    """A figure with its own Agg canvas, independent of pyplot (a GUI may attach its own canvas later)."""
    fig = Figure(figsize=(width_in, height_in))
    FigureCanvasAgg(fig)
    return fig


def _axes_rect(fig_w: float, fig_h: float, left: float, bottom: float, width: float, height: float):
    return [left / fig_w, bottom / fig_h, width / fig_w, height / fig_h]


def new_figure() -> Tuple[Figure, Axes]:
    """One panel on the manuscript canvas."""
    fig, axes = new_row(1)
    return fig, axes[0]


def new_row(columns: int) -> Tuple[Figure, List[Axes]]:
    """``columns`` panels side by side, each with the single-panel canvas and margins."""
    width, height = FIGSIZE[0] * columns, FIGSIZE[1]
    fig = _figure(width, height)
    panel_width = FIGSIZE[0] - MARGIN_LEFT_IN - MARGIN_RIGHT_IN
    axes = [fig.add_axes(_axes_rect(width, height, FIGSIZE[0] * index + MARGIN_LEFT_IN, MARGIN_BOTTOM_IN,
                                    panel_width, PANEL_HEIGHT_IN)) for index in range(columns)]
    return fig, axes


def new_curve_error_figure(error_height_in: float = 2.5, gap_in: float = 0.25) -> Tuple[Figure, Axes, Axes]:
    """Curves on a full-height panel above an error panel that shares the time axis."""
    width = FIGSIZE[0]
    height = MARGIN_BOTTOM_IN + error_height_in + gap_in + PANEL_HEIGHT_IN + MARGIN_TOP_IN
    fig = _figure(width, height)
    panel_width = width - MARGIN_LEFT_IN - MARGIN_RIGHT_IN
    error = fig.add_axes(_axes_rect(width, height, MARGIN_LEFT_IN, MARGIN_BOTTOM_IN, panel_width, error_height_in))
    curves = fig.add_axes(_axes_rect(width, height, MARGIN_LEFT_IN, MARGIN_BOTTOM_IN + error_height_in + gap_in,
                                     panel_width, PANEL_HEIGHT_IN), sharex=error)
    curves.tick_params(labelbottom=False)
    return fig, curves, error


def new_stack(rows: int, panel_height_in: float = 2.6, gap_in: float = 0.18) -> Tuple[Figure, List[Axes]]:
    """``rows`` panels stacked top to bottom on a shared time axis; only the bottom one shows x tick labels."""
    width = FIGSIZE[0]
    height = MARGIN_BOTTOM_IN + rows * panel_height_in + (rows - 1) * gap_in + MARGIN_TOP_IN
    fig = _figure(width, height)
    panel_width = width - MARGIN_LEFT_IN - MARGIN_RIGHT_IN
    axes: List[Axes] = []
    for row in range(rows):
        bottom = MARGIN_BOTTOM_IN + (rows - 1 - row) * (panel_height_in + gap_in)
        ax = fig.add_axes(_axes_rect(width, height, MARGIN_LEFT_IN, bottom, panel_width, panel_height_in),
                          sharex=axes[0] if axes else None)
        if row < rows - 1:
            ax.tick_params(labelbottom=False)
        axes.append(ax)
    return fig, axes


def style_axes(ax: Axes) -> None:
    """Spines, bold ticks and the dotted grid of every panel."""
    ax.grid(True, **GRID_STYLE)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_linewidth(SPINE_WIDTH)
    ax.tick_params(labelsize=TICK_LABEL_SIZE, width=SPINE_WIDTH)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_fontweight("bold")


def label_axes(ax: Axes, xlabel: Optional[str], ylabel: str) -> None:
    if xlabel:
        ax.set_xlabel(xlabel, fontsize=AXIS_LABEL_SIZE, fontweight="bold")
    ax.set_ylabel(ylabel, fontsize=AXIS_LABEL_SIZE, fontweight="bold")
    style_axes(ax)


def set_padded_limits(ax: Axes, x_values=None, y_values=None, *, y_zero: bool = False,
                      y_headroom: float = 0.22) -> None:
    """Limits with marker clearance; the upper y margin leaves room for an in-axes legend."""
    if x_values is not None:
        x = np.asarray(x_values, dtype=float)
        x = x[np.isfinite(x)]
        if x.size:
            span = max(float(x.max() - x.min()), 1e-12)
            ax.set_xlim(x.min() - AXIS_EDGE_PAD * span, x.max() + AXIS_EDGE_PAD * span)
    if y_values is not None:
        y = np.asarray(y_values, dtype=float)
        y = y[np.isfinite(y)]
        if y.size:
            lo = min(0.0, float(y.min())) if y_zero else float(y.min())
            hi = float(y.max())
            if hi - lo <= NUMERIC_FLOOR * max(abs(lo), abs(hi), 1.0):
                # Constant within rounding (a joint that does not move): a fixed band around the
                # value instead of a span of rounding noise with a ×10⁻¹³ offset label.
                centre = 0.0 if max(abs(lo), abs(hi)) < NUMERIC_FLOOR else 0.5 * (lo + hi)
                ax.set_ylim(centre - 0.5 * FLAT_BAND, centre + (0.5 + y_headroom) * FLAT_BAND)
                return
            span = hi - lo
            ax.set_ylim(lo - Y_LOWER_PAD * span, hi + y_headroom * span)


def set_log_limits(ax: Axes, y_values, *, headroom_decades: float = 0.8) -> None:
    """Log-axis limits: a whole decade at least half a decade under the 1st percentile, room above for a legend."""
    y = np.asarray(y_values, dtype=float)
    y = y[np.isfinite(y) & (y > 0)]
    if not y.size:
        return
    lo = np.floor(np.log10(np.percentile(y, 1)) - 0.5)
    hi = np.log10(y.max()) + headroom_decades
    ax.set_yscale("log", nonpositive="mask")
    ax.set_ylim(10 ** lo, 10 ** hi)


def inside_legend(ax: Axes, *, loc: str = "upper left", ncol: int = 1, handlelength: float = 2.4,
                  entries: Optional[Sequence[Tuple[object, str]]] = None) -> Optional[Legend]:
    """Bold legend inside the axes, inset 0.02 from the chosen corner.

    ``entries`` replaces the labelled artists with (handle, label) pairs; a tuple of artists as
    the handle draws them side by side (a statistic next to its threshold line).
    """
    if entries is None:
        entries = list(zip(*ax.get_legend_handles_labels()))
    visible = [(h, label) for h, label in entries if label and not label.startswith("_")]
    if not visible:
        return None
    handles, labels = zip(*visible)
    y_anchor = LEGEND_INSET if loc.startswith("lower") else 1.0 - LEGEND_INSET
    x_anchor = LEGEND_INSET if "left" in loc else (1.0 - LEGEND_INSET if "right" in loc else 0.5)
    legend = ax.legend(handles, labels, loc=loc, bbox_to_anchor=(x_anchor, y_anchor), bbox_transform=ax.transAxes,
                       borderaxespad=0.0, ncol=ncol, frameon=True, fancybox=False, edgecolor="0.35",
                       facecolor="white", framealpha=0.94, prop={"weight": "bold", "size": LEGEND_SIZE},
                       handlelength=handlelength, handletextpad=0.45, borderpad=0.35, labelspacing=0.25,
                       columnspacing=0.8, markerscale=0.9, handler_map={tuple: HandlerTuple(ndivide=None, pad=0.5)})
    legend.get_frame().set_linewidth(1.0)
    if ncol > 1:
        # Long labels in several columns can run past the right edge; use fewer columns then.
        ax.figure.canvas.draw()
        if legend.get_window_extent().x1 > ax.get_window_extent().x1:
            legend.remove()
            return inside_legend(ax, loc=loc, ncol=ncol - 1, handlelength=handlelength, entries=entries)
    return legend


def _touches(box, points: np.ndarray) -> bool:
    points = np.asarray(points, dtype=float).reshape(-1, 2)
    return bool(np.any((points[:, 0] >= box.x0) & (points[:, 0] <= box.x1)
                       & (points[:, 1] >= box.y0) & (points[:, 1] <= box.y1)))


def legend_overlaps_data(fig: Figure, ax: Axes, legend: Legend) -> bool:
    """True when the legend box touches a drawn line, marker or filled band."""
    fig.canvas.draw()
    box = legend.get_window_extent().expanded(1.03, 1.10)
    for line in ax.lines:
        if not line.get_visible() or line.get_label().startswith("_ref"):
            continue
        path = line.get_transform().transform_path(line.get_path())
        if path.intersects_bbox(box, filled=False) or _touches(box, path.vertices):
            return True
    for collection in ax.collections:
        for path in collection.get_paths():
            if _touches(box, collection.get_transform().transform_path(path).vertices):
                return True
    return False


def _fit_width(fig: Figure, ax: Axes, legend: Legend) -> None:
    """Smaller legend text, in half points down to ``LEGEND_SIZE_MIN``, until the box ends inside the axes."""
    fig.canvas.draw()
    size = LEGEND_SIZE
    while size > LEGEND_SIZE_MIN and legend.get_window_extent().x1 > ax.transAxes.transform((1.0 - LEGEND_INSET / 2, 0))[0]:
        size -= 0.5
        for text in legend.get_texts():
            text.set_fontsize(size)
        fig.canvas.draw()


def legend_clear_of_data(fig: Figure, ax: Axes, legend: Optional[Legend], *, step: float = 0.08,
                         max_iter: int = 30) -> None:
    """Keep the legend inside the axes, then raise the top of the y range (in decades on a log axis)
    until it covers no data."""
    if legend is None:
        return
    _fit_width(fig, ax, legend)
    for _ in range(max_iter):
        if not legend_overlaps_data(fig, ax, legend):
            return
        lo, hi = ax.get_ylim()
        if ax.get_yscale() == "log":
            ax.set_ylim(lo, hi * 10 ** (step * np.log10(hi / lo)))
        else:
            ax.set_ylim(lo, hi + step * (hi - lo))
    raise RuntimeError("legend still overlaps plotted data")


def markevery(samples: int, index: int = 0, count: int = MARKERS_PER_CURVE) -> Tuple[int, int]:
    """About ``count`` markers per curve; series ``index`` is staggered so marker trains do not coincide."""
    step = max(1, samples // count)
    return (index * step // 3) % step, step


def save(fig: Figure, path: Path, dpi: int = DPI) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=dpi, facecolor="white")
    return path
