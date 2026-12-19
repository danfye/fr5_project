"""How well the measured acceleration of a point follows the theory, and how stable it is.

Reads one or more output directories of ``run --mode full`` made with the same trajectory.
For each fit half-window (0 = the plain double central difference of the main measured CSV)
it re-derives the target point's acceleration from the measured positions and compares it,
after shifting by the run's lag behind the theory, with

* the exact theory, and
* the theory passed through the same estimator, so that the smoothing the estimator applies
  to a jump in acceleration (trapezoid phase boundaries) does not count as measurement error.

With several runs it also reports how far the runs differ from each other. When the raw 20004
CSV is present, the moving joints' angular accelerations are checked as well: the
controller's ``actual_qdd``, the plain difference of ``actual_qd`` and the fitted ones,
against the commanded ``q̈``, plus their noise while the arm stands still before and after the motion.

``python3 -m fr5lab.experiments.kinematics.acceleration_check RUN_DIR [RUN_DIR ...] --out DIR``
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from fr5lab.data import (
    FILTER_HALF_WINDOW_S,
    KinematicsTable,
    central_difference,
    estimate_lag,
    interpolate,
    local_polynomial_fit,
    read_kinematics_csv,
)
from fr5lab.model import JOINT_NAMES, NUM_JOINTS

THEORY_CSV = "theoretical_joint_centers.csv"
MEASURED_CSV = "actual_joint_centers_and_velocities.csv"  # measured.KINEMATICS_CSV
STATE_CSV = "actual_state_20004.csv"  # measured.STATE_CSV
DEFAULT_WINDOWS_MS = (0, 48, 96, 144, 192, 240)


def point_acceleration(table: KinematicsTable, joint: int, half_window_s: float) -> np.ndarray:
    """(N, 3) acceleration of one joint centre: double central difference (window 0) or local fit."""
    if half_window_s <= 0:
        return central_difference(central_difference(table.centers_mm[:, joint], table.time_s), table.time_s)
    return local_polynomial_fit(table.centers_mm[:, joint], table.time_s, half_window_s)[2]


def theory_through_estimator(theory: KinematicsTable, joint: int, half_window_s: float,
                             rest_before_s: float, rest_after_s: float) -> np.ndarray:
    """The estimator applied to the theory positions, extended by as much rest as the measurement has.

    Near the start and the end of the motion the measured fit also takes in the arm standing still,
    as far as the recording reaches (``rest_before_s`` before the motion, ``rest_after_s`` after it).
    The theory is extended with its rest poses by the same amounts, up to one window, so that both
    fits see the same kind of window.
    """
    step = float(np.median(np.diff(theory.time_s)))
    reach = half_window_s + step
    before = np.arange(1, int(min(max(rest_before_s, 0.0), reach) / step) + 1) * step
    after = np.arange(1, int(min(max(rest_after_s, 0.0), reach) / step) + 1) * step
    time_s = np.concatenate([theory.time_s[0] - before[::-1], theory.time_s, theory.time_s[-1] + after])
    centers = theory.centers_mm[:, joint]
    positions = np.concatenate([np.repeat(centers[:1], len(before), axis=0), centers,
                                np.repeat(centers[-1:], len(after), axis=0)])
    zeros = np.zeros((len(time_s), NUM_JOINTS))
    padded = KinematicsTable(time_s, zeros, zeros, positions[:, None, :], np.zeros_like(positions[:, None, :]),
                             np.zeros_like(positions[:, None, :]))
    return point_acceleration(padded, 0, half_window_s)[len(before):len(before) + len(theory.time_s)]


def _rms(values: np.ndarray) -> float:
    values = values[~np.isnan(values)]
    return float(np.sqrt(np.mean(values**2))) if values.size else float("nan")


def check_run(run_dir: Path, point: str, windows_s: Sequence[float]) -> Dict:
    """Errors of one run for every window; the aligned estimates are kept for the run-to-run spread."""
    theory = read_kinematics_csv(run_dir / THEORY_CSV)
    measured = read_kinematics_csv(run_dir / MEASURED_CSV)
    joint = JOINT_NAMES.index(point)
    lag = estimate_lag(theory.time_s, theory.q_deg, measured.time_s, measured.q_deg)
    if lag is None:
        raise ValueError(f"{run_dir}: 实测与理论的关节角重叠不足，无法估计滞后。")
    at = theory.time_s + lag
    exact = theory.accelerations_mm_s2[:, joint]
    rest_before = lag - measured.time_s[0]
    rest_after = measured.time_s[-1] - (theory.time_s[-1] + lag)
    rows, aligned = [], {}
    for window in windows_s:
        estimate = interpolate(measured.time_s, point_acceleration(measured, joint, window), at)
        same_filter = theory_through_estimator(theory, joint, window, rest_before, rest_after)
        aligned[window] = estimate
        rows.append({
            "run": run_dir.name,
            "half_window_ms": round(window * 1e3),
            "lag_s": lag,
            "rms_vs_theory": _rms(np.linalg.norm(estimate - exact, axis=1)),
            "max_vs_theory": float(np.nanmax(np.linalg.norm(estimate - exact, axis=1))),
            "rms_vs_same_filter": _rms(np.linalg.norm(estimate - same_filter, axis=1)),
            "max_vs_same_filter": float(np.nanmax(np.linalg.norm(estimate - same_filter, axis=1))),
            "theory_peak": float(np.linalg.norm(exact, axis=1).max()),
        })
    return {"rows": rows, "aligned": aligned, "theory": theory, "lag": lag,
            "joints": joint_audit(run_dir / STATE_CSV, theory, lag)}


def joint_audit(state_csv: Path, theory: KinematicsTable, lag: float) -> List[Dict]:
    """Angular accelerations of the moving joints from the raw 20004 CSV, against the commanded q̈."""
    if not state_csv.exists() or not theory.has_acceleration:
        return []
    with state_csv.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    time_s = np.array([float(row["time_s"]) for row in rows])
    keep = time_s > np.maximum.accumulate(np.concatenate([[-np.inf], time_s[:-1]]))  # strictly increasing
    time_s = time_s[keep]

    def columns(suffix: str) -> np.ndarray:
        return np.array([[float(row[f"q{i}_{suffix}"]) for i in range(1, NUM_JOINTS + 1)] for row in rows])[keep]

    q, qd, qdd = columns("deg"), columns("deg_s"), columns("deg_s2")
    estimates = {
        "控制器 actual_qdd": qdd,
        "actual_qd 中心差分": central_difference(qd, time_s),
        "关节角二次中心差分": central_difference(central_difference(q, time_s), time_s),
        f"关节角拟合 ±{FILTER_HALF_WINDOW_S * 1e3:.0f} ms": local_polynomial_fit(q, time_s, FILTER_HALF_WINDOW_S)[2],
    }
    at = theory.time_s + lag
    # The arm stands still until the delayed motion starts and after it ends. Keep the samples whose
    # fit window reaches neither into the motion nor past either end of the recording.
    half = FILTER_HALF_WINDOW_S
    two_sided = (time_s > time_s[0] + half) & (time_s < time_s[-1] - half)
    still = two_sided & ((time_s < lag - half) | (time_s > theory.time_s[-1] + lag + half))
    result = []
    for joint in np.flatnonzero(np.ptp(theory.q_deg, axis=0) > 1e-6):
        commanded = theory.qdd_deg_s2[:, joint]
        for label, values in estimates.items():
            error = interpolate(time_s, values[:, joint], at) - commanded
            result.append({
                "joint": f"J{joint + 1}", "estimate": label, "rms": _rms(error), "max": float(np.nanmax(np.abs(error))),
                "still_std": float(np.std(values[still, joint])) if still.sum() > 2 else float("nan"),
                "commanded_peak": float(np.abs(commanded).max()),
            })
    return result


def run_spread(results: Sequence[Dict], windows_s: Sequence[float], point: str) -> List[Dict]:
    """Per window: RMS over time of the standard deviation across runs, and of the run mean against the theory."""
    exact = results[0]["theory"].accelerations_mm_s2
    rows = []
    for window in windows_s:
        stack = np.stack([result["aligned"][window] for result in results])  # (runs, N, 3)
        valid = ~np.isnan(stack).any(axis=(0, 2))
        if not valid.any():
            raise ValueError("各次运行在理论时刻上没有共同覆盖的样本，无法比较。")
        spread = np.linalg.norm(np.std(stack[:, valid], axis=0, ddof=1), axis=1)
        joint_exact = exact[valid, JOINT_NAMES.index(point)]
        mean_error = np.linalg.norm(stack[:, valid].mean(axis=0) - joint_exact, axis=1)
        rows.append({"half_window_ms": round(window * 1e3), "runs": len(results),
                     "spread_rms": _rms(spread), "spread_max": float(spread.max()),
                     "mean_rms_vs_theory": _rms(mean_error)})
    return rows


def save_plots(out: Path, results: Sequence[Dict], windows_s: Sequence[float], point: str, shown_s: float) -> None:
    joint = JOINT_NAMES.index(point)
    theory = results[0]["theory"]
    exact = np.linalg.norm(theory.accelerations_mm_s2[:, joint], axis=1)
    fig, axis = plt.subplots(figsize=(10, 4.5))
    for result in results:
        axis.plot(theory.time_s, np.linalg.norm(result["aligned"][shown_s], axis=1), linewidth=1.0,
                  label=f"{result['rows'][0]['run']} (lag {result['lag']:.3f} s)")
    axis.plot(theory.time_s, exact, color="black", linewidth=1.6, label="theory")
    axis.set(xlabel="Theory time (s)", ylabel=f"|a| {point} (mm/s²)",
             title=f"{point} acceleration, fit ±{shown_s * 1e3:.0f} ms, each run lag-aligned")
    axis.grid()
    axis.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "acceleration_runs.png", dpi=150)
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(10, 4.5))
    for window in windows_s:
        label = "double central difference" if window <= 0 else f"fit ±{window * 1e3:.0f} ms"
        axis.plot(theory.time_s, np.linalg.norm(results[0]["aligned"][window], axis=1), linewidth=0.9,
                  alpha=0.4 if window <= 0 else 1.0, label=label)
    axis.plot(theory.time_s, exact, color="black", linewidth=1.6, label="theory")
    axis.set(xlabel="Theory time (s)", ylabel=f"|a| {point} (mm/s²)",
             title=f"{point} acceleration of {results[0]['rows'][0]['run']} by estimator")
    axis.grid()
    axis.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "acceleration_windows.png", dpi=150)
    plt.close(fig)


def write_report(out: Path, results: Sequence[Dict], spread: List[Dict], point: str) -> None:
    rows = [row for result in results for row in result["rows"]]
    with (out / "acceleration_check.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    lines = [
        f"# {point} 加速度：实测与理论、各次运行之间", "",
        "半窗口 0 为对控制器时间的二次中心差分（式 4.2-8、4.2-11b），其余为局部二次拟合（Savitzky–Golay）。"
        "实测按各自相对理论的滞后平移后，在理论采样时刻插值；误差为矢量差的大小，单位 mm/s²。"
        "“同一估计”是把理论位置用同样的方法求加速度后作参照，扣除方法本身对加速度突变的抹平。", "",
        "| 运行 | 半窗口 / ms | 滞后 / s | RMS（对理论） | 最大 | RMS（对同一估计的理论） | 最大 | 理论峰值 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    lines += [f"| {r['run']} | {r['half_window_ms']} | {r['lag_s']:.3f} | {r['rms_vs_theory']:.2f} | "
              f"{r['max_vs_theory']:.2f} | {r['rms_vs_same_filter']:.2f} | {r['max_vs_same_filter']:.2f} | "
              f"{r['theory_peak']:.2f} |" for r in rows]
    if spread:
        lines += ["", "## 各次运行之间", "",
                  "逐个理论时刻求各次运行的标准差（矢量），再对时间取 RMS 和最大值；“均值对理论”为各次平均后的误差 RMS。", "",
                  "| 半窗口 / ms | 运行数 | 标准差 RMS | 标准差最大 | 均值对理论 RMS |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {r['half_window_ms']} | {r['runs']} | {r['spread_rms']:.2f} | {r['spread_max']:.2f} | "
                  f"{r['mean_rms_vs_theory']:.2f} |" for r in spread]
    joints = [dict(row, run=result["rows"][0]["run"]) for result in results for row in result["joints"]]
    if joints:
        lines += ["", "## 运动关节的角加速度（°/s²）", "",
                  "对指令 q̈（理论）的误差，以及运动前后静止时的标准差（噪声；拟合窗口不进入运动段、也不越过记录两端）。", "",
                  "| 运行 | 关节 | 估计 | RMS | 最大 | 静止标准差 | 指令峰值 |", "| --- | --- | --- | --- | --- | --- | --- |"]
        lines += [f"| {r['run']} | {r['joint']} | {r['estimate']} | {r['rms']:.2f} | {r['max']:.2f} | "
                  f"{r['still_std']:.2f} | {r['commanded_peak']:.2f} |" for r in joints]
    (out / "acceleration_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="实测加速度对理论的误差、对滤波窗口的敏感性和重复运行之间的差异。")
    parser.add_argument("runs", nargs="+", type=Path, help="run --mode full 的输出目录（同一条轨迹）")
    parser.add_argument("--out", type=Path, required=True, help="输出目录")
    parser.add_argument("--point", choices=JOINT_NAMES[1:], default="J4", help="目标点，默认 J4")
    parser.add_argument("--windows-ms", default=",".join(str(w) for w in DEFAULT_WINDOWS_MS),
                        help="拟合半窗口 ms，逗号分隔；0 为二次中心差分")
    args = parser.parse_args(argv)
    try:
        windows_s = [float(value) / 1e3 for value in args.windows_ms.split(",")]
    except ValueError:
        parser.error(f"--windows-ms 应为逗号分隔的数：{args.windows_ms}")
    if not all(math.isfinite(window) and window >= 0 for window in windows_s):
        parser.error("--windows-ms 的每个值都必须是有限的非负数。")
    shown_s = min(windows_s, key=lambda window: abs(window - FILTER_HALF_WINDOW_S))
    try:
        results = [check_run(run, args.point, windows_s) for run in args.runs]
        first = results[0]["theory"]
        for run, result in zip(args.runs[1:], results[1:]):
            theory = result["theory"]
            if theory.q_deg.shape != first.q_deg.shape or not np.allclose(theory.q_deg, first.q_deg, atol=1e-6):
                raise ValueError(f"{run} 的理论轨迹与 {args.runs[0]} 不同，只能比较同一条轨迹的多次运行。")
        spread = run_spread(results, windows_s, args.point) if len(results) > 1 else []
    except ValueError as error:
        parser.exit(2, f"错误：{error}\n")
    args.out.mkdir(parents=True, exist_ok=True)
    write_report(args.out, results, spread, args.point)
    save_plots(args.out, results, windows_s, args.point, shown_s)
    print("输出:", args.out / "acceleration_check.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
