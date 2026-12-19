"""Theory, simulation and measurement of one point, one physical quantity per figure.

Each figure has two panels on a shared time axis. Above: the magnitude of the quantity
(displacement from the theory's start position |r − r0|, speed |v|, acceleration |a|) for
the theory (black dashed), the simulation (solid, filled markers) and the measurement
(dashed, open markers; with several runs the run mean and a band from the smallest to the
largest run). The displacement Δr = r(t) − r_theory(0). Below, on a logarithmic axis: the
error against the theory, |Q − Q_theory| of the vectors (for several runs, their mean), so the
simulation's 1e-5-level error and the measurement's percent-level error are both readable;
the legend gives the RMS of each (for several runs, the smallest to the largest).

Measured runs are compared at the theory times shifted by their lag behind the theory,
estimated from the joint angles (:func:`fr5lab.data.estimate_lag`); the simulation shares
the theory's time base and is not shifted. Pass measured tables already re-derived by local
fits (:func:`fr5lab.data.filtered_kinematics`), as the run pipeline writes them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
from matplotlib.figure import Figure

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
    lags_s: List[float] = field(default_factory=list)

    def magnitude(self, vectors: np.ndarray) -> np.ndarray:
        if self.quantity.key == "position":
            return np.linalg.norm(vectors - self.theory[0], axis=-1)
        return np.linalg.norm(vectors, axis=-1)

    def error(self, vectors: np.ndarray) -> np.ndarray:
        return np.linalg.norm(vectors - self.theory, axis=-1)

    @staticmethod
    def rms(values: np.ndarray) -> float:
        values = values[np.isfinite(values)]
        return float(np.sqrt(np.mean(values ** 2))) if values.size else float("nan")

    @staticmethod
    def largest(values: np.ndarray) -> float:
        values = values[np.isfinite(values)]
        return float(values.max()) if values.size else float("nan")

    def summary(self) -> Dict[str, object]:
        """Theory peak and the RMS and maximum errors of the simulation and of each measured run."""
        simulation = self.error(self.simulation) if self.simulation is not None else None
        runs = [self.error(run) for run in self.measured]
        return {
            "quantity": self.quantity.key,
            "point": self.point,
            "unit": self.quantity.unit,
            "theory_peak": float(np.nanmax(self.magnitude(self.theory))),
            "simulation_rms": None if simulation is None else self.rms(simulation),
            "simulation_max": None if simulation is None else self.largest(simulation),
            "measured_rms": [self.rms(values) for values in runs],
            "measured_max": [self.largest(values) for values in runs],
            "lags_s": list(self.lags_s),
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
        lag = 0.0 if lag is None else lag
        result.measured.append(interpolate(table.time_s, vectors, theory.time_s + lag))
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


def figure(data: ThreeWay, *, time_label: str = "时间 t (s)") -> Figure:
    """The curve-over-error figure of one quantity."""
    spec = data.quantity
    fig, curves, errors = style.new_curve_error_figure(error_height_in=3.4)
    samples = len(data.time_s)
    time_s = data.time_s
    curve_values = [data.magnitude(data.theory)]
    error_values = []

    if data.measured:
        runs = np.array([data.magnitude(run) for run in data.measured])
        mean = np.nanmean(runs, axis=0)
        label = "实测" if len(runs) == 1 else f"实测（{len(runs)} 次均值，阴影为范围）"
        if len(runs) > 1:
            curves.fill_between(time_s, np.nanmin(runs, axis=0), np.nanmax(runs, axis=0),
                                color=style.MEASUREMENT["color"], alpha=style.BAND_ALPHA, linewidth=0, zorder=1)
        curves.plot(time_s, mean, label=label, zorder=3, markevery=style.markevery(samples, 2), **style.MEASUREMENT)
        curve_values += [runs.ravel()]
        run_errors = np.array([data.error(run) for run in data.measured])
        rms = [data.rms(values) for values in run_errors]
        rms_text = format_value(rms[0]) if len(rms) == 1 else f"{format_value(min(rms))}–{format_value(max(rms))}"
        errors.plot(time_s, np.nanmean(run_errors, axis=0), zorder=3, markevery=style.markevery(samples, 2),
                    label=f"实测 RMS {rms_text} {spec.unit}", **style.MEASUREMENT)
        error_values.append(run_errors.ravel())
    if data.simulation is not None:
        curves.plot(time_s, data.magnitude(data.simulation), label="仿真（Chrono）", zorder=4,
                    markevery=style.markevery(samples, 1), **style.SIMULATION)
        sim_error = data.error(data.simulation)
        errors.plot(time_s, sim_error, zorder=4, markevery=style.markevery(samples, 1),
                    label=f"仿真 RMS {format_value(data.rms(sim_error))} {spec.unit}", **style.SIMULATION)
        error_values.append(sim_error)
    curves.plot(time_s, data.magnitude(data.theory), label="理论（基点法）", zorder=5, **style.THEORY)

    style.label_axes(curves, None, f"{data.point} {spec.name} {spec.symbol} ({spec.unit})")
    style.label_axes(errors, time_label, f"{ERROR_NAMES[spec.key]} ({spec.unit})")
    style.set_padded_limits(curves, time_s, np.concatenate([np.ravel(v) for v in curve_values]), y_zero=True,
                            y_headroom=0.45)
    if error_values:
        style.set_log_limits(errors, np.concatenate(error_values))
    else:
        errors.text(0.5, 0.5, "无仿真或实测", transform=errors.transAxes, ha="center", va="center",
                    fontsize=style.LEGEND_SIZE)
        errors.set_yticks([])
    fig.align_ylabels([curves, errors])
    style.legend_clear_of_data(fig, curves, style.inside_legend(curves, loc="upper left"))
    style.legend_clear_of_data(fig, errors, style.inside_legend(errors, loc="upper left"))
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
