"""Theory against platform kinematics (measured, simulated): plots and error measures.

Errors are taken at the theory samples: the platform table is interpolated there,
once as recorded and once shifted by its lag behind the theory (estimated from the
joint angles), and the RMS and maximum of |platform - theory| are reported for the
joint angles and for the target point's position, velocity and acceleration.
The three-way figures (fr5lab.plotting.kinematics) show the target point's position,
velocity and acceleration of the theory, the simulation and the lag-aligned measurement,
one quantity per figure with its error against the theory.

Rerun on existing CSVs:
``python3 -m fr5lab.experiments.kinematics.compare THEORY_CSV actual=ACTUAL_CSV [sim=SIM_CSV] --out DIR``.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence

import numpy as np

from fr5lab.data import KinematicsTable, estimate_lag, interpolate, read_kinematics_csv, smooth_series, vector_errors
from fr5lab.model import JOINT_NAMES, NUM_JOINTS
from fr5lab.plotting import kinematics as three_way_plots
from fr5lab.plotting.diagnostics import PLATFORM_LABELS, Panel, Series, save_stack

COMPARISON_DIR = "comparison"
ERRORS_CSV = "errors.csv"
ERRORS_MARKDOWN = "errors.md"
# Measured kinematics re-derived by local fits (fr5lab.data.filtered_kinematics), next to the raw CSV.
FILTERED_KINEMATICS_CSV = "actual_joint_centers_filtered.csv"
ACCELERATION_PLOT = "acceleration_compare.png"
DEFAULT_SMOOTH_WINDOW = 15
ERROR_HEADER = ["platform", "alignment", "shift_s", "quantity", "unit", "rms", "max", "samples"]
# Platform keys written by run.generate_comparison_results; the fitted measurement is preferred.
SIMULATION_KEYS = ("chrono", "sim")
MEASUREMENT_KEYS = ("actual_fit", "actual")


def comparison_errors(theory: KinematicsTable, platform: KinematicsTable, label: str, point: str = "J4") -> List[Dict]:
    """Error rows of one platform against the theory, unshifted and (if the lag is found) lag-aligned."""
    lag = estimate_lag(theory.time_s, theory.q_deg, platform.time_s, platform.q_deg)
    joint = JOINT_NAMES.index(point)
    rows = []
    alignments = [("未对齐", 0.0)] + ([("对齐滞后", lag)] if lag is not None else [])
    for alignment, shift in alignments:
        at = theory.time_s + shift
        quantities = [
            ("关节角", "deg", theory.q_deg, interpolate(platform.time_s, platform.q_deg, at)),
            (f"{point} 位置", "mm", theory.centers_mm[:, joint],
             interpolate(platform.time_s, platform.centers_mm[:, joint], at)),
            (f"{point} 速度", "mm/s", theory.velocities_mm_s[:, joint],
             interpolate(platform.time_s, platform.velocities_mm_s[:, joint], at)),
        ]
        if theory.has_acceleration and platform.has_acceleration:
            quantities.append((f"{point} 加速度", "mm/s²", theory.accelerations_mm_s2[:, joint],
                               interpolate(platform.time_s, platform.accelerations_mm_s2[:, joint], at)))
        for quantity, unit, reference, values in quantities:
            stats = vector_errors(reference, values)
            rows.append({"platform": label, "alignment": alignment, "shift_s": shift, "quantity": quantity,
                         "unit": unit, **stats})
    return rows


def write_errors(output_dir: Path, rows: List[Dict]) -> None:
    with (output_dir / ERRORS_CSV).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ERROR_HEADER)
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "shift_s": f"{row['shift_s']:.3f}", "rms": f"{row['rms']:.4f}",
                             "max": f"{row['max']:.4f}"})
    lines = [
        "# 理论与平台结果的误差",
        "",
        "在理论采样时刻插值平台数据；“对齐滞后”把平台时间平移其相对理论的滞后（由关节角估计）。"
        "误差为矢量差的大小（关节角为 6 个关节的合成）。平台数据按各自 CSV 原样使用："
        "平台 actual 为对控制器时间的中心差分，actual_fit 为局部二次拟合（Savitzky–Golay）。",
        "",
        "| 平台 | 时间对齐 | 平移 / s | 物理量 | RMS | 最大 | 单位 | 样本数 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    lines += [
        f"| {r['platform']} | {r['alignment']} | {r['shift_s']:.3f} | {r['quantity']} | {r['rms']:.4f} | "
        f"{r['max']:.4f} | {r['unit']} | {r['samples']} |"
        for r in rows
    ]
    (output_dir / ERRORS_MARKDOWN).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _panel_series(theory_time: np.ndarray, theory_values: np.ndarray, platforms: Mapping[str, KinematicsTable],
                  platform_values: Mapping[str, np.ndarray], smooth_window: Optional[int], labelled: bool) -> List[Series]:
    """Theory plus each platform in its role; a measurement without a fitted table is smoothed here.

    With ``smooth_window`` None the platforms are drawn as recorded (no extra smoothing).
    """
    def name(text: str) -> str:
        return text if labelled else ""

    series = [Series(theory_time, theory_values, "theory", name("理论（基点法）"))]
    fitted = "actual_fit" in platforms
    for label, table in platforms.items():
        values = platform_values[label]
        if label in SIMULATION_KEYS:
            series.append(Series(table.time_s, values, "simulation", name(PLATFORM_LABELS.get(label, label))))
        elif label == "actual" and (fitted or smooth_window is None):
            series.append(Series(table.time_s, values, "raw", name("实测原始值")))
        elif label == "actual":
            series.append(Series(table.time_s, values, "raw", name("实测原始值")))
            series.append(Series(table.time_s, smooth_series(values, smooth_window), "measured",
                                 name(f"实测（{smooth_window} 点滑动平均）")))
        else:
            series.append(Series(table.time_s, values, "measured", name(PLATFORM_LABELS.get(label, label))))
    return series


def _save_grid(path: Path, theory: KinematicsTable, platforms: Mapping[str, KinematicsTable], extract,
               labels: Sequence[str], smooth_window: Optional[int]) -> None:
    panels = [Panel(ylabel, _panel_series(theory.time_s, extract(theory)[:, index], platforms,
                                          {label: extract(table)[:, index] for label, table in platforms.items()},
                                          smooth_window, labelled=index == 0))
              for index, ylabel in enumerate(labels)]
    save_stack(path, panels)


def save_comparison_plots(output_dir: Path, theory: KinematicsTable, platforms: Mapping[str, KinematicsTable],
                          smooth_window: int) -> None:
    _save_grid(output_dir / "joint_angle_compare.png", theory, platforms, lambda t: t.q_deg,
               [f"{name} 关节角 (°)" for name in JOINT_NAMES], smooth_window)
    _save_grid(output_dir / "joint_angle_velocity_compare.png", theory, platforms, lambda t: t.qd_deg_s,
               [f"{name} 角速度 (°/s)" for name in JOINT_NAMES], smooth_window)
    _save_grid(output_dir / "joint_center_speed_compare.png", theory, platforms,
               lambda t: np.linalg.norm(t.velocities_mm_s, axis=2), [f"{name} |v| (mm/s)" for name in JOINT_NAMES],
               smooth_window)
    component_dir = output_dir / "joint_center_velocity_components_compare"
    component_dir.mkdir(parents=True, exist_ok=True)
    for joint, name in enumerate(JOINT_NAMES):
        _save_grid(component_dir / f"{name}_velocity_components_compare.png", theory, platforms,
                   lambda t, j=joint: t.velocities_mm_s[:, j, :], [f"{name} v{axis} (mm/s)" for axis in "xyz"],
                   smooth_window)


def save_acceleration_plot(path: Path, theory: KinematicsTable, platforms: Mapping[str, KinematicsTable],
                           point: str = "J4") -> None:
    """Target-point acceleration components and magnitude: theory and each platform as recorded (no extra smoothing)."""
    joint = JOINT_NAMES.index(point)
    tables = {label: table for label, table in platforms.items() if table.has_acceleration}
    if not theory.has_acceleration:
        return

    def extract(table: KinematicsTable) -> np.ndarray:
        values = table.accelerations_mm_s2[:, joint]
        return np.column_stack([values, np.linalg.norm(values, axis=1)])

    _save_grid(path, theory, tables, extract, [f"{point} a{axis} (mm/s²)" for axis in "xyz"] + [f"{point} |a| (mm/s²)"],
               None)


def save_three_way_figures(output_dir: Path, theory: KinematicsTable, platforms: Mapping[str, KinematicsTable],
                           point: str = "J4") -> List[Dict]:
    """Position, velocity and acceleration of ``point``: theory, simulation and measurement with their errors.

    The simulation is the first of SIMULATION_KEYS present, the measurement the first of
    MEASUREMENT_KEYS present (the local-fit table when the run wrote one). Nothing is drawn
    when neither exists.
    """
    simulation = next((platforms[key] for key in SIMULATION_KEYS if key in platforms), None)
    measured = [platforms[key] for key in MEASUREMENT_KEYS if key in platforms][:1]
    if simulation is None and not measured:
        return []
    return three_way_plots.write_figures(output_dir, theory, point, simulation, measured)


def write_comparison(
    output_dir: Path,
    theory: KinematicsTable,
    platforms: Mapping[str, KinematicsTable],
    sources: Mapping[str, Path],
    point: str = "J4",
    smooth_window: int = DEFAULT_SMOOTH_WINDOW,
) -> Dict[str, Optional[float]]:
    """Plots, error tables and metadata in ``output_dir``; returns each platform's lag (None if not found)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict] = []
    for label, table in platforms.items():
        rows += comparison_errors(theory, table, label, point)
    write_errors(output_dir, rows)
    save_comparison_plots(output_dir, theory, platforms, smooth_window)
    save_acceleration_plot(output_dir / ACCELERATION_PLOT, theory, platforms, point)
    three_way = save_three_way_figures(output_dir, theory, platforms, point)
    lags: Dict[str, Optional[float]] = {label: None for label in platforms}
    lags.update({row["platform"]: row["shift_s"] for row in rows if row["alignment"] == "对齐滞后"})
    lines = ["理论与平台运动学对比", ""] + [f"{label} CSV: {path}" for label, path in sources.items()]
    lines += [f"{label} 相对理论滞后 s: " + (f"{lag:.3f}" if lag is not None else "关节角重叠不足，无法估计")
              for label, lag in lags.items()]
    lines += [
        f"误差表: {output_dir / ERRORS_MARKDOWN}",
        f"{point} 加速度对比图: {output_dir / ACCELERATION_PLOT}（平台曲线不另做平滑）",
    ]
    lines += [f"{point} 三方对照图（{summary['quantity']}；实测按估计的滞后对齐，下栏为对理论的误差）: {summary['path']}"
              for summary in three_way]
    lines += [
        "说明：除三方对照图外，图中平台曲线按记录的时间画出，没有平移；误差表同时给出未对齐和对齐滞后两种结果。",
        f"说明：平台曲线的平滑线为 {smooth_window} 点移动平均，只用于显示。",
    ]
    (output_dir / "metadata.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return lags


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="理论与实测/仿真关节中心运动学 CSV 的对比图和误差表。")
    parser.add_argument("theory_csv", type=Path, help="理论 CSV（theoretical_joint_centers.csv）")
    parser.add_argument("platforms", nargs="+", metavar="LABEL=CSV", help="平台名称和 CSV，例如 actual=actual_kinematics.csv")
    parser.add_argument("--out", type=Path, required=True, help="输出目录")
    parser.add_argument("--point", choices=JOINT_NAMES[1:], default="J4", help="误差统计的目标点，默认 J4")
    parser.add_argument("--smooth-window", type=int, default=DEFAULT_SMOOTH_WINDOW, help="平台曲线显示用的平滑窗口")
    args = parser.parse_args(argv)

    platforms, sources = {}, {"理论": args.theory_csv}
    for item in args.platforms:
        label, separator, path = item.partition("=")
        if not separator or not label or not path:
            parser.error(f"平台参数应为 LABEL=CSV: {item}")
        platforms[label] = read_kinematics_csv(Path(path))
        sources[label] = Path(path)
    lags = write_comparison(args.out, read_kinematics_csv(args.theory_csv), platforms, sources, args.point,
                            args.smooth_window)
    for label, lag in lags.items():
        print(f"{label} 相对理论滞后 " + (f"{lag:.3f} s" if lag is not None else "无法估计"))
    print("输出:", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
