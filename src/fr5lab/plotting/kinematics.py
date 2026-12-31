"""Theory, simulation and measurement of one point, one physical quantity per figure.

Each figure has two panels on a shared time axis. Above: the magnitude of the quantity
(displacement from the theory's start position |r − r0|, speed |v|, acceleration |a|) for
the theory (black dashed), the simulation (solid, filled markers) and the measurement
(dashed, open markers; with several runs the run mean and a band from the smallest to the
largest run). The displacement Δr = r(t) − r_theory(0). Below, on a logarithmic axis: the
error against the theory, |Q − Q_theory| of the vectors (for several runs, their mean), so the
simulation's 1e-5-level error and the measurement's percent-level error are both readable.
The thresholds are horizontal black lines: the measured one dashed (position: largest error
0.5 mm; velocity and acceleration: an RMS of 5 % and 10 % of the theory peak), the simulation
one dotted (largest error 0.1 % of the peak). An RMS threshold is compared with the RMS, not
with each instant, so the measured statistic is drawn too: a thin line in the measurement
colour (a band from the smallest to the largest run for several runs). Each legend entry of
the error panel pairs a statistic with its threshold line and reads "statistic ≤ threshold
judgement" (">" when a single run fails; units on the axis), the judgement by :mod:`fr5lab.tolerance`; the threshold lines,
reference lines, have no entries of their own.

Measured runs are compared at the theory times shifted by their lag behind the theory,
estimated from the joint angles (:func:`fr5lab.data.estimate_lag`); a run whose lag cannot be
found is drawn as recorded and not judged. The simulation shares the theory's time base and is
not shifted. Pass measured tables already re-derived by local fits
(:func:`fr5lab.data.filtered_kinematics`), as the run pipeline writes them.
"""
from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
from matplotlib.figure import Figure

from fr5lab import tolerance
from fr5lab.data import KinematicsTable, estimate_lag, interpolate
from fr5lab.model import JOINT_NAMES
from fr5lab.plotting import style


# Labels that contain Chinese use Unicode symbols, not mathtext: mathtext draws the text around
# the formula with one font and cannot fall back to the CJK font, so Chinese would become boxes.
@dataclass(frozen=True)
class Quantity:
    key: str
    name: str                     # Chinese name used in labels
    symbol: str                   # the plotted magnitude
    unit: str
    vectors: Callable[[KinematicsTable, int], Optional[np.ndarray]]


QUANTITIES: Dict[str, Quantity] = {
    "position": Quantity("position", "位移", "|Δr|", "mm", lambda table, joint: table.centers_mm[:, joint]),
    "velocity": Quantity("velocity", "速度", "|v|", "mm/s", lambda table, joint: table.velocities_mm_s[:, joint]),
    "acceleration": Quantity("acceleration", "加速度", "|a|", "mm/s²",
                             lambda table, joint: (table.accelerations_mm_s2[:, joint]
                                                   if table.has_acceleration else None)),
}
ERROR_NAMES = {"position": "位置误差", "velocity": "速度误差", "acceleration": "加速度误差"}


@dataclass
class ThreeWay:
    """One quantity of one point at the theory times; vectors are (N, 3), measured runs (R, N, 3)."""

    quantity: Quantity
    point: str
    time_s: np.ndarray
    theory: np.ndarray
    simulation: Optional[np.ndarray] = None
    measured: List[np.ndarray] = field(default_factory=list)
    lags_s: List[Optional[float]] = field(default_factory=list)     # None: no lag found, drawn as recorded

    def magnitude(self, vectors: np.ndarray) -> np.ndarray:
        if self.quantity.key == "position":
            return np.linalg.norm(vectors - self.theory[0], axis=-1)
        return np.linalg.norm(vectors, axis=-1)

    def error(self, vectors: np.ndarray) -> np.ndarray:
        return np.linalg.norm(vectors - self.theory, axis=-1)

    @property
    def theory_peak(self) -> float:
        return float(np.nanmax(self.magnitude(self.theory)))

    def judgements(self) -> Dict[str, object]:
        """fr5lab.tolerance judgements: the simulation, each measured run and its lag."""
        key, peak = self.quantity.key, self.theory_peak
        return {
            "simulation": (None if self.simulation is None
                           else tolerance.judge_simulation(key, self.error(self.simulation), peak)),
            "measured": [tolerance.judge_measured(key, self.error(run), peak, aligned=lag is not None)
                         for run, lag in zip(self.measured, self.lags_s)],
            "lag": [tolerance.judge_lag(lag) for lag in self.lags_s],
        }

    def summary(self) -> Dict[str, object]:
        """Theory peak, RMS and maximum errors of the simulation and of each measured run, and their judgements."""
        simulation = self.error(self.simulation) if self.simulation is not None else None
        runs = [self.error(run) for run in self.measured]
        judged = self.judgements()
        return {
            "quantity": self.quantity.key,
            "point": self.point,
            "unit": self.quantity.unit,
            "theory_peak": self.theory_peak,
            "simulation_rms": None if simulation is None else tolerance.rms(simulation),
            "simulation_max": None if simulation is None else tolerance.largest(simulation),
            "measured_rms": [tolerance.rms(values) for values in runs],
            "measured_max": [tolerance.largest(values) for values in runs],
            "lags_s": list(self.lags_s),
            "simulation_judgement": None if judged["simulation"] is None else judged["simulation"].as_dict(),
            "measured_judgements": [item.as_dict() for item in judged["measured"]],
            "lag_judgements": [item.as_dict() for item in judged["lag"]],
        }


def three_way(theory: KinematicsTable, quantity: str, point: str = "J4",
              simulation: Optional[KinematicsTable] = None,
              measured: Sequence[KinematicsTable] = ()) -> Optional[ThreeWay]:
    """Bring the series to the theory times; None when the theory lacks the quantity."""
    spec = QUANTITIES[quantity]
    joint = JOINT_NAMES.index(point)
    reference = spec.vectors(theory, joint)
    if reference is None:
        return None
    result = ThreeWay(spec, point, theory.time_s, reference)
    if simulation is not None and spec.vectors(simulation, joint) is not None:
        result.simulation = interpolate(simulation.time_s, spec.vectors(simulation, joint), theory.time_s)
    for table in measured:
        vectors = spec.vectors(table, joint)
        if vectors is None:
            continue
        lag = estimate_lag(theory.time_s, theory.q_deg, table.time_s, table.q_deg)
        result.measured.append(interpolate(table.time_s, vectors, theory.time_s + (lag or 0.0)))
        result.lags_s.append(lag)
    return result


_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")


def format_value(value: float) -> str:
    """Three significant figures; small values as mantissa ×10ⁿ (Unicode, see the note on labels)."""
    if not np.isfinite(value):
        return "—"
    if value != 0 and abs(value) < 0.01:
        exponent = int(np.floor(np.log10(abs(value))))
        return f"{value / 10 ** exponent:.1f}×10{str(exponent).translate(_SUPERSCRIPT)}"
    return f"{value:.3g}"


def verdict(judgements) -> str:
    """合格 / 超差, or k/n 合格 for several runs; 不作判定 when any of them is not judged (too slow, no lag)."""
    judgements = [item for item in judgements if item is not None]
    if not judgements:
        return ""
    if any(item.passed is None for item in judgements):
        return "不作判定"
    passed = sum(item.passed for item in judgements)
    if len(judgements) == 1:
        return "合格" if passed else "超差"
    return f"{passed}/{len(judgements)} 合格"


def _criterion(threshold: tolerance.Threshold, judgements) -> str:
    """"≤ threshold 合格" after the statistic; ">" for a single run that failed, so the relation holds as printed."""
    failed = [item for item in judgements if item is not None and item.passed is False]
    sign = ">" if len(judgements) == 1 and failed else "≤"
    return f"{sign} {format_value(threshold.value)} {verdict(judgements)}"


_STATISTIC_NAMES = {"max": "max", "rms": "RMS"}


def _statistic(threshold: tolerance.Threshold, errors: np.ndarray) -> float:
    """The error statistic a criterion judges, so the legend quotes the number compared with the line."""
    return tolerance.largest(errors) if threshold.statistic == "max" else tolerance.rms(errors)


def _column_reduce(reduce: Callable[..., np.ndarray], runs: np.ndarray) -> np.ndarray:
    """Per-sample statistic over runs; samples where every run is NaN (outside a fit window) stay NaN quietly."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return reduce(runs, axis=0)


def figure(data: ThreeWay, *, time_label: str = "时间 t (s)") -> Figure:
    """The curve-over-error figure of one quantity."""
    spec = data.quantity
    fig, curves, errors = style.new_curve_error_figure(error_height_in=4.2)
    samples = len(data.time_s)
    time_s = data.time_s
    curve_values = [data.magnitude(data.theory)]
    error_values = []
    entries = []        # error panel: ((statistic artist, threshold line), label)
    judged = data.judgements()

    if data.measured:
        runs = np.array([data.magnitude(run) for run in data.measured])
        mean = _column_reduce(np.nanmean, runs)
        label = style.MEASUREMENT_NAME if len(runs) == 1 else f"{style.MEASUREMENT_NAME}（{len(runs)} 次均值，阴影为范围）"
        if len(runs) > 1:
            curves.fill_between(time_s, _column_reduce(np.nanmin, runs), _column_reduce(np.nanmax, runs),
                                color=style.MEASUREMENT["color"], alpha=style.BAND_ALPHA, linewidth=0, zorder=1)
        curves.plot(time_s, mean, label=label, zorder=3, markevery=style.markevery(samples, 2), **style.MEASUREMENT)
        curve_values += [runs.ravel()]
        run_errors = np.array([data.error(run) for run in data.measured])
        threshold = tolerance.measured_threshold(spec.key, data.theory_peak)
        values = [_statistic(threshold, run_error) for run_error in run_errors]
        text = format_value(values[0]) if len(values) == 1 else f"{format_value(min(values))}–{format_value(max(values))}"
        errors.plot(time_s, _column_reduce(np.nanmean, run_errors), zorder=3, markevery=style.markevery(samples, 2),
                    **style.MEASUREMENT)
        if len(values) == 1:
            level = errors.axhline(values[0], zorder=2, **style.MEASURED_LEVEL)
        else:
            level = errors.axhspan(min(values), max(values), zorder=2, color=style.MEASURED_LEVEL["color"],
                                   alpha=0.35, linewidth=0)
        statistic = f"实验测量 {_STATISTIC_NAMES[threshold.statistic]} {text}"
        error_values.append(run_errors.ravel())
        if all(item.passed is not None for item in judged["measured"]):
            line = errors.axhline(threshold.value, zorder=2, **style.MEASURED_THRESHOLD)
            entries.append(((level, line), f"{statistic} {_criterion(threshold, judged['measured'])}"))
            error_values.append(np.array([threshold.value]))
        else:
            entries.append((level, f"{statistic}（{verdict(judged['measured'])}）"))
    if data.simulation is not None:
        curves.plot(time_s, data.magnitude(data.simulation), label=style.SIMULATION_NAME, zorder=4,
                    markevery=style.markevery(samples, 1), **style.SIMULATION)
        sim_error = data.error(data.simulation)
        threshold = tolerance.simulation_threshold(spec.key, data.theory_peak)
        curve, = errors.plot(time_s, sim_error, zorder=4, markevery=style.markevery(samples, 1), **style.SIMULATION)
        line = errors.axhline(threshold.value, zorder=2, **style.SIMULATION_THRESHOLD)
        entries.append(((curve, line), f"仿真计算 {_STATISTIC_NAMES[threshold.statistic]} "
                                       f"{format_value(_statistic(threshold, sim_error))} "
                                       f"{_criterion(threshold, [judged['simulation']])}"))
        error_values += [sim_error, np.array([threshold.value])]
    curves.plot(time_s, data.magnitude(data.theory), label=style.THEORY_NAME, zorder=5, **style.THEORY)

    style.label_axes(curves, None, f"{data.point} {spec.name} {spec.symbol} ({spec.unit})")
    style.label_axes(errors, time_label, f"{ERROR_NAMES[spec.key]} ({spec.unit})")
    style.set_padded_limits(curves, time_s, np.concatenate([np.ravel(v) for v in curve_values]), y_zero=True,
                            y_headroom=0.45)
    if error_values:
        style.set_log_limits(errors, np.concatenate(error_values))
    else:
        errors.text(0.5, 0.5, "没有仿真计算值或实验测量值", transform=errors.transAxes, ha="center", va="center",
                    fontsize=style.LEGEND_SIZE)
        errors.set_yticks([])
    fig.align_ylabels([curves, errors])
    # Theory is drawn last (on top) but listed first, as in the desktop software: theory, simulation, measured.
    curve_entries = list(zip(*curves.get_legend_handles_labels()))[::-1]
    style.legend_clear_of_data(fig, curves, style.inside_legend(curves, loc="upper left", entries=curve_entries))
    style.legend_clear_of_data(fig, errors, style.inside_legend(errors, loc="upper left", handlelength=3.6,
                                                                entries=entries))
    return fig


def write_figures(output_dir: Path, theory: KinematicsTable, point: str = "J4",
                  simulation: Optional[KinematicsTable] = None, measured: Sequence[KinematicsTable] = (),
                  prefix: Optional[str] = None) -> List[Dict[str, object]]:
    """``{prefix}_{quantity}_three_way.png`` for position, velocity and acceleration; returns their summaries."""
    prefix = point if prefix is None else prefix
    summaries = []
    with style.paper_rc():
        for key in QUANTITIES:
            data = three_way(theory, key, point, simulation, measured)
            if data is None:
                continue
            path = style.save(figure(data), Path(output_dir) / f"{prefix}_{key}_three_way.png")
            summaries.append({**data.summary(), "path": str(path)})
    return summaries
