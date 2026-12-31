"""Analysis figures for the internal docs, from the 2026-12-19 real-arm evidence.

Run from the repository root:

    python3 docs/figures/make_internal_figures.py

Reads only work/verified/real_arm_20261219/ (tracked) and fr5lab; Chrono is optional
(the three-way figures leave it out, with a note, when src/sim/chrono_solve.py cannot run).
All figures use the SPH-ANCF manuscript style of fr5lab.plotting.style; the three-way figures
(kinematics_j4_*_three_way.png) come from fr5lab.plotting.kinematics, the same code the run
pipeline and the desktop software use. Prints the numbers quoted in the docs so they can be
checked against the figures.
"""

from __future__ import annotations

import csv
import itertools
import json
import logging
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.signal import lfilter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src" / "sim"))
sys.path.insert(0, str(ROOT / "src"))

from fr5lab.data import (  # noqa: E402
    KinematicsTable,
    filtered_kinematics,
    local_polynomial_fit,
    read_kinematics_csv,
)
from fr5lab import frames  # noqa: E402
from fr5lab.experiments.kinematics import presets  # noqa: E402
from fr5lab.experiments.kinematics.theory import joint_center_table  # noqa: E402
from fr5lab.model import forward_kinematics  # noqa: E402
from fr5lab.plotting import style  # noqa: E402
from fr5lab.plotting.kinematics import write_figures  # noqa: E402
from fr5lab.trajectory import cycloidal_trajectory, save_angles, save_rates  # noqa: E402

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)

EVIDENCE = ROOT / "work" / "verified" / "real_arm_20261219"
RUNS = [EVIDENCE / f"accel_j1_cycloid_r{index}" for index in range(1, 7)]
START = (6.545, -59.43, 35.74, -67.68, -85.87, -136.24)
DELTA = (15.0, 0.0, 0.0, 0.0, 0.0, 0.0)
DURATION_S = 2.0


def load_state(run: Path):
    with (run / "actual_state_20004.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    time_s = np.array([float(row["time_s"]) for row in rows])
    q_deg = np.array([[float(row[f"q{j}_deg"]) for j in range(1, 7)] for row in rows])
    return time_s, q_deg


def measured_table(time_s: np.ndarray, q_deg: np.ndarray) -> KinematicsTable:
    centers = np.array([forward_kinematics(q).centers for q in q_deg])
    zeros = np.zeros_like(centers)
    return KinematicsTable(time_s, q_deg, np.zeros_like(q_deg), centers, zeros, zeros)


def chrono_table(trajectory) -> KinematicsTable | None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        save_angles(tmp / "trajectory.txt", trajectory.q_deg)
        save_rates(tmp / "trajectory_rates.csv", trajectory)
        command = [sys.executable, str(ROOT / "src" / "sim" / "chrono_solve.py"), "--trajectory",
                   str(tmp / "trajectory.txt"), "--rates", str(tmp / "trajectory_rates.csv"), "--out", str(tmp / "c.csv")]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode != 0 or not (tmp / "c.csv").exists():
            print("Chrono 求解不可用，三方图只画理论和实测：", result.stderr.strip().splitlines()[-1:] or "")
            return None
        return read_kinematics_csv(tmp / "c.csv")


def figure_three_way(theory: KinematicsTable, chrono: KinematicsTable | None) -> None:
    """Position, velocity and acceleration of J4: theory, Chrono and the six runs, with errors."""
    measured = [filtered_kinematics(measured_table(*load_state(run))) for run in RUNS]
    for summary in write_figures(HERE, theory, "J4", chrono, measured, prefix="kinematics_j4"):
        rms = summary["measured_rms"]
        sim = summary["simulation_rms"]
        print(f"J4 {summary['quantity']}：理论峰值 {summary['theory_peak']:.1f} {summary['unit']}，"
              f"仿真误差 RMS {'无' if sim is None else f'{sim:.1e}'}，"
              f"实测误差 RMS {min(rms):.3g}–{max(rms):.3g}（{len(rms)} 次），"
              f"滞后 {min(summary['lags_s']) * 1e3:.0f}–{max(summary['lags_s']) * 1e3:.0f} ms")


def figure_windows(path: Path) -> None:
    with (EVIDENCE / "accel_j1_cycloid_check_r1-6" / "acceleration_check.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    runs = sorted({row["run"] for row in rows})
    fig, ax = style.new_figure()
    best, values = [], []
    for index, run in enumerate(runs):
        data = sorted((int(r["half_window_ms"]), float(r["rms_vs_theory"]), float(r["rms_vs_same_filter"]))
                      for r in rows if r["run"] == run)
        windows, vs_theory, vs_same = map(np.array, zip(*data))
        colour, marker = style.COLORS[index], style.MARKERS[index]
        ax.plot(windows, vs_theory, color=colour, marker=marker, linestyle="-", markersize=9, label="_run")
        ax.plot(windows, vs_same, color=colour, marker=marker, linestyle=":", linewidth=1.8, markersize=7,
                markerfacecolor="white", label="_run")
        best.append(int(windows[np.argmin(vs_theory)]))
        values += [vs_theory, vs_same]
    ax.axvline(144, color="black", linestyle="--", linewidth=2.0, label="_ref_window")
    ax.plot([], [], color="0.2", linestyle="-", marker="o", markersize=9, label="对理论（偏差 + 噪声）")
    ax.plot([], [], color="0.2", linestyle=":", linewidth=1.8, marker="o", markersize=7, markerfacecolor="white",
            label="对同一估计的理论（噪声）")
    ax.set_yscale("log")
    all_values = np.concatenate(values)
    ax.set_ylim(10 ** np.floor(np.log10(all_values.min())), 10 ** (np.log10(all_values.max()) + 1.2))
    ax.set_xlim(-12, 252)
    ax.set_xticks(windows)
    style.label_axes(ax, "局部二次拟合半窗 (ms)", "J4 加速度误差 RMS (mm/s²)")
    ax.text(150, 10 ** (np.log10(all_values.max()) - 0.2), "±144 ms", fontsize=style.TICK_LABEL_SIZE,
            fontweight="bold")
    style.legend_clear_of_data(fig, ax, style.inside_legend(ax, loc="upper right"))
    style.save(fig, path)
    print(f"各次运行误差最小的半窗：{best} ms")


def figure_jitter(path: Path) -> None:
    rates, residuals, rest = [], [], []
    for run in RUNS:
        time_s, q_deg = load_state(run)
        q = q_deg[:, 0]
        fit = local_polynomial_fit(q[:, None], time_s, 0.048)
        residual = q - fit[0][:, 0]
        rate = fit[1][:, 0]
        moving = (time_s > 0.25) & (time_s < 1.85)
        still = time_s > 2.3
        rates.append(np.abs(rate[moving]))
        residuals.append(residual[moving])
        rest.append(residual[still])
    rates, residuals, rest = np.concatenate(rates), np.concatenate(residuals), np.concatenate(rest)
    edges = np.linspace(0, rates.max(), 9)
    centre = (edges[:-1] + edges[1:]) / 2
    spread = np.array([residuals[(rates >= a) & (rates < b)].std() for a, b in zip(edges[:-1], edges[1:])])
    slope = float(np.polyfit(centre, spread, 1)[0])
    implied_ms = residuals[rates > 3] / rates[rates > 3] * 1e3
    fig, (left, right) = style.new_row(2)
    left.scatter(rates, residuals * 1e3, s=4, color=style.COLORS[0], alpha=0.35, linewidths=0, label="_samples")
    left.axhspan(-rest.std() * 1e3, rest.std() * 1e3, color="0.5", alpha=0.3,
                 label=f"静止时 ±{rest.std() * 1e3:.2f} mdeg")
    left.plot(centre, spread * 1e3, color=style.COLORS[1], marker="s", markerfacecolor="white",
              label=f"分段标准差，斜率 {slope * 1e3:.2f} mdeg/(°/s)")
    left.plot(centre, -spread * 1e3, color=style.COLORS[1], marker="s", markerfacecolor="white", label="_lower")
    style.label_axes(left, "J1 角速度绝对值 (°/s)", "J1 关节角残差 (mdeg)")
    limit = float(np.abs(residuals).max() * 1e3)
    left.set_ylim(-limit * 1.05, limit * 2.0)
    style.legend_clear_of_data(fig, left, style.inside_legend(left, loc="upper left"))
    right.hist(implied_ms, bins=60, color=style.COLORS[0], alpha=0.85, label=f"RMS {implied_ms.std():.2f} ms")
    style.label_axes(right, "折算的采样时刻偏差 Δt (ms)", "样本数")
    right.set_ylim(0, right.get_ylim()[1] * 1.3)
    style.legend_clear_of_data(fig, right, style.inside_legend(right, loc="upper right"))
    style.save(fig, path)
    print(f"采样时刻偏差：斜率 {slope * 1e3:.2f} mdeg/(°/s)，折算 RMS {implied_ms.std():.2f} ms，静止残差 {rest.std() * 1e3:.2f} mdeg")


def lag_fit(run: Path):
    trajectory = np.loadtxt(run / "trajectory.txt", delimiter=",")
    commanded = trajectory[:, 0]
    command_time = np.arange(len(commanded)) * 0.008
    step = 0.001
    fine_time = np.arange(-0.5, command_time[-1] + 1.0, step)
    fine = np.interp(fine_time, command_time, commanded)
    time_s, q_deg = load_state(run)
    q = q_deg[:, 0]
    window = (time_s > -0.05) & (time_s < command_time[-1] + 0.6)

    def model(parameters, low_pass):
        lag = parameters[0]
        response = fine
        if low_pass:
            tau = max(abs(parameters[1]), 1e-5)
            a = np.exp(-step / tau)
            response = lfilter([1 - a], [1, -a], fine - fine[0]) + fine[0]
        return np.interp(time_s[window] - lag, fine_time, response)

    fits = {}
    for low_pass, start in ((False, [0.07]), (True, [0.05, 0.02])):
        result = minimize(lambda p: np.sqrt(np.mean((q[window] - model(p, low_pass)) ** 2)), start,
                          method="Nelder-Mead", options={"xatol": 1e-5, "fatol": 1e-8})
        fits[low_pass] = (result.x, result.fun, q[window] - model(result.x, low_pass))
    return time_s[window], fits


def figure_lag(path: Path) -> None:
    fig, (left, right) = style.new_row(2)
    summary = []
    for index, run in enumerate(RUNS, start=1):
        time_s, fits = lag_fit(run)
        pure, filtered = fits[False], fits[True]
        summary.append((index, pure[0][0], pure[1], filtered[0][0], abs(filtered[0][1]), filtered[1]))
        if index == 4:
            every = style.markevery(len(time_s), 0)
            left.plot(time_s, pure[2] * 1e3, color=style.COLORS[1], linestyle=(0, (5.0, 2.0)), marker="s",
                      markerfacecolor="white", markersize=8, markevery=every,
                      label=f"纯延迟 {pure[0][0] * 1e3:.0f} ms")
            left.plot(time_s, filtered[2] * 1e3, color=style.COLORS[0], marker="o", markersize=8,
                      markevery=style.markevery(len(time_s), 1),
                      label=f"延迟 {filtered[0][0] * 1e3:.0f} ms + 一阶低通 {abs(filtered[0][1]) * 1e3:.0f} ms")
            residuals = np.concatenate([pure[2], filtered[2]]) * 1e3
    style.label_axes(left, "控制器时间 t (s)", "r4 的 J1 实测减模型 (mdeg)")
    style.set_padded_limits(left, time_s, residuals, y_headroom=0.9)
    style.legend_clear_of_data(fig, left, style.inside_legend(left, loc="upper left"))
    runs = np.array([s[0] for s in summary])
    pure_rms = [s[2] * 1e3 for s in summary]
    filtered_rms = [s[5] * 1e3 for s in summary]
    right.bar(runs - 0.19, pure_rms, 0.36, color=style.COLORS[1], label="纯延迟")
    right.bar(runs + 0.19, filtered_rms, 0.36, color=style.COLORS[0], label="延迟 + 一阶低通")
    right.set_xticks(runs, [f"r{r}" for r in runs])
    style.label_axes(right, "运行", "残差 RMS (mdeg)")
    right.set_ylim(0, max(pure_rms) * 1.6)
    style.legend_clear_of_data(fig, right, style.inside_legend(right, loc="upper left"))
    style.save(fig, path)
    for index, lag, pure_value, delay, tau, rms in summary:
        print(f"r{index}: 纯延时 {lag * 1e3:.1f} ms 残差 {pure_value * 1e3:.2f} mdeg；"
              f"延时 {delay * 1e3:.1f} ms + τ {tau * 1e3:.1f} ms 残差 {rms * 1e3:.2f} mdeg")


def figure_timestamps(path: Path) -> None:
    with (EVIDENCE / "state_capture_10s" / "state_20004.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    controller = np.array([datetime.strptime(row["controller_time"], "%Y-%m-%d %H:%M:%S.%f").timestamp() for row in rows])
    pc = np.array([float(row["pc_time_s"]) for row in rows])
    controller_steps = np.round(np.diff(controller) * 1e3, 1)
    pc_steps = np.diff(pc) * 1e3
    fig, (left, right) = style.new_row(2)
    values, counts = np.unique(controller_steps, return_counts=True)
    left.bar([f"{v:g}" for v in values], counts, color=style.COLORS[0], width=0.6)
    for position, count in enumerate(counts):
        left.text(position, count, f"{count}", ha="center", va="bottom", fontsize=style.TICK_LABEL_SIZE,
                  fontweight="bold")
    style.label_axes(left, "相邻帧的控制器时间间隔 (ms)", "帧数")
    left.set_ylim(0, counts.max() * 1.2)
    right.hist(pc_steps, bins=60, color=style.COLORS[1], alpha=0.85)
    style.label_axes(right, "相邻帧的 PC 接收时间间隔 (ms)", "帧数")
    style.save(fig, path)
    print("控制器时间步长计数：", dict(zip(values.tolist(), counts.tolist())))


def reach_by_azimuth():
    """Largest distance from the column axis (m) at every whole degree of azimuth in the base frame, of the link
    boxes and of a 195 mm tool, over the range the desktop software moves the arm in (presets.travel_range_deg)."""
    import collision

    checker = collision.CollisionChecker(json.loads((ROOT / "src/sim/assets/geometry.json").read_text(encoding="utf-8")), 0.0)
    (first_low, first_high), *others = presets.travel_range_deg()
    corners = np.array(np.meshgrid(*[[-1.0, 1.0]] * 3)).reshape(3, -1).T
    edges = [(i, j) for i in range(8) for j in range(i + 1, 8) if np.abs(corners[i] - corners[j]).sum() == 2]
    along = np.linspace(0.0, 1.0, 25)[:, None]
    outline = np.concatenate([corners[i] + along * (corners[j] - corners[i]) for i, j in edges])
    reach = np.zeros(360)       # at J1 = 0; J1 only turns it about the column
    for pose in itertools.product([0.0], *[np.linspace(low, high, n) for (low, high), n in zip(others, (7, 7, 4, 3, 2))]):
        points = [frames.cad_point_to_base(centre + (outline * half) @ np.asarray(axes).T)
                  for centre, axes, half in checker.boxes(pose)[1:]]
        points.append(forward_kinematics(pose).point("tcp")[None, :])
        x, y = np.concatenate(points)[:, :2].T / 1000.0
        np.maximum.at(reach, np.round(np.degrees(np.arctan2(y, x))).astype(int) % 360, np.hypot(x, y))
    turned = [np.roll(reach, shift) for shift in range(int(np.floor(first_low)), int(np.ceil(first_high)) + 1)]
    return np.arange(360), np.max(turned, axis=0)


def figure_clearance(path: Path) -> None:
    """Plan view for the teacher's checklist: where the arm can be, and the floor to keep clear."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Wedge

    azimuth, reach = reach_by_azimuth()
    far = azimuth[reach > 0.35]
    print(f"学生能用的范围内，机械臂离立柱轴线最远 {reach.max():.2f} m；0.35 m 以外的部分在方位角 {far.min()}°～{far.max()}°")
    work = (120.0, 320.0)       # the far part with more than 20° on either side
    with plt.rc_context({"font.family": ["Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Micro Hei", "DejaVu Sans"],
                         "axes.unicode_minus": False, "font.size": 13}):
        fig, ax = plt.subplots(figsize=(8.6, 7.4))
        ax.add_patch(Wedge((0, 0), 1.0, *work, facecolor="#dcebf7", edgecolor="none"))
        ax.add_patch(Wedge((0, 0), 0.5, work[1], work[0] + 360, facecolor="#dcebf7", edgecolor="none"))
        ax.add_patch(Circle((0, 0), 1.0, fill=False, linestyle="--", linewidth=1.8, color="#1f5aa6"))
        angle = np.radians(np.append(azimuth, azimuth[0]))
        distance = np.append(reach, reach[0])
        ax.fill(distance * np.cos(angle), distance * np.sin(angle), color="#f3c9a5", zorder=2)
        centers = forward_kinematics(START)
        points = np.vstack([centers.centers[:, :2], centers.point("tcp")[:2]]) / 1000.0
        ax.plot(*points.T, color="#555555", linewidth=9, solid_capstyle="round", solid_joinstyle="round", zorder=3)
        ax.add_patch(Circle((0, 0), 0.09, facecolor="#333333", zorder=4))
        for direction, name, offset in (((0.28, 0), "$x_0$", (0.03, -0.02)), ((0, 0.28), "$y_0$", (-0.02, 0.03))):
            ax.annotate("", direction, (0, 0), arrowprops={"arrowstyle": "-|>", "color": "#c0392b", "linewidth": 2}, zorder=5)
            ax.text(direction[0] + offset[0], direction[1] + offset[1], name, color="#c0392b", fontsize=15)
        for text, xy, at in (("机械臂在默认起点", points[3], (-1.42, 0.62)), ("立柱", (0.03, -0.06), (0.30, -0.42)),
                             ("运动中可能到达的范围", (-0.45, -0.62), (-1.42, -1.16)),
                             ("工作一侧清空 1 m", (-0.55, 0.62), (-1.42, 0.92)),
                             ("场地不够时，\n其余方向至少 0.5 m", (0.36, 0.30), (0.62, 0.86)),
                             ("场地够时整圈清空 1 m，\n人站在圈外", (0.92, -0.39), (0.62, -1.12))):
            ax.annotate(text, xy, at, fontsize=13, arrowprops={"arrowstyle": "-", "color": "#333333", "linewidth": 1.1}, zorder=6)
        ax.set(xlim=(-1.5, 1.5), ylim=(-1.25, 1.12), aspect="equal")
        ax.axis("off")
        fig.savefig(path, dpi=200, bbox_inches="tight", pad_inches=0.05)
        plt.close(fig)


def main() -> int:
    trajectory = cycloidal_trajectory(START, DELTA, DURATION_S)
    recorded = np.loadtxt(RUNS[0] / "trajectory.txt", delimiter=",")
    assert np.allclose(recorded, trajectory.q_deg, atol=1e-5), "trajectory.txt 与重建的摆线轨迹不一致"
    theory = joint_center_table(trajectory)
    with style.paper_rc():
        figure_three_way(theory, chrono_table(trajectory))
        figure_windows(HERE / "accel_fit_window_sweep.png")
        figure_jitter(HERE / "sampling_time_jitter.png")
        figure_lag(HERE / "lag_model.png")
        figure_timestamps(HERE / "controller_time_steps.png")
    figure_clearance(HERE / "real_arm_clearance.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
