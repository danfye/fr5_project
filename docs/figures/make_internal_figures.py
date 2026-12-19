"""Analysis figures for the internal docs, from the 2026-12-19 real-arm evidence.

Run from the repository root:

    python3 docs/figures/make_internal_figures.py

Reads only work/verified/real_arm_20261219/ (tracked) and fr5lab; Chrono is optional
(the three-way figure leaves it out, with a note, when src/sim/chrono_solve.py cannot run).
Prints the numbers quoted in the docs so they can be checked against the figures.
"""

from __future__ import annotations

import csv
import logging
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import minimize  # noqa: E402
from scipy.signal import lfilter  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fr5lab.data import (  # noqa: E402
    FILTER_HALF_WINDOW_S,
    KinematicsTable,
    estimate_lag,
    interpolate,
    local_polynomial_fit,
    read_kinematics_csv,
)
from fr5lab.experiments.kinematics.acceleration_check import point_acceleration  # noqa: E402
from fr5lab.experiments.kinematics.theory import joint_center_table  # noqa: E402
from fr5lab.model import forward_kinematics  # noqa: E402
from fr5lab.trajectory import cycloidal_trajectory, save_angles, save_rates  # noqa: E402

EVIDENCE = ROOT / "work" / "verified" / "real_arm_20261219"
RUNS = [EVIDENCE / f"accel_j1_cycloid_r{index}" for index in range(1, 7)]
START = (6.545, -59.43, 35.74, -67.68, -85.87, -136.24)
DELTA = (15.0, 0.0, 0.0, 0.0, 0.0, 0.0)
DURATION_S = 2.0
J4 = 3

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
plt.rcParams.update({
    "font.family": ["Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Micro Hei", "Droid Sans Fallback", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "savefig.dpi": 160,
    "axes.grid": True,
    "grid.alpha": 0.3,
})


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


def figure_three_way(theory: KinematicsTable, chrono: KinematicsTable | None, path: Path) -> None:
    exact = theory.accelerations_mm_s2[:, J4]
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 7.2), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    for axis, colour in ((0, "#1f5aa6"), (1, "#c0392b")):
        top.plot(theory.time_s, exact[:, axis], color=colour, lw=1.8, zorder=4, label=f"理论 $a_{'xy'[axis]}$（基点法）")
    if chrono is not None:
        at = interpolate(chrono.time_s, chrono.accelerations_mm_s2[:, J4], theory.time_s)
        for axis in (0, 1):
            top.plot(theory.time_s, at[:, axis], "k--", lw=1.0, zorder=5, label="Chrono" if axis == 0 else None)
        print(f"Chrono 与理论 J4 加速度 RMS 差 {np.sqrt(np.nanmean(np.sum((at - exact) ** 2, axis=1))):.2e} mm/s²")
    rms_all = []
    raw_shown = False
    for index, run in enumerate(RUNS, start=1):
        time_s, q_deg = load_state(run)
        table = measured_table(time_s, q_deg)
        lag = estimate_lag(theory.time_s, theory.q_deg, time_s, q_deg)
        fitted = interpolate(time_s, point_acceleration(table, J4, FILTER_HALF_WINDOW_S), theory.time_s + lag)
        error = np.linalg.norm(fitted - exact, axis=1)
        rms = float(np.sqrt(np.nanmean(error**2)))
        rms_all.append(rms)
        for axis, colour in ((0, "#6fa8dc"), (1, "#e6908a")):
            top.plot(theory.time_s, fitted[:, axis], color=colour, lw=0.8, alpha=0.8,
                     label="实测 r1–r6（关节角 ±144 ms 局部二次拟合，按滞后对齐）" if index == 1 and axis == 0 else None)
        bottom.plot(theory.time_s, error, lw=0.9, label=f"r{index}  RMS {rms:.1f}")
        if not raw_shown:
            raw = interpolate(time_s, point_acceleration(table, J4, 0.0), theory.time_s + lag)
            top.plot(theory.time_s, raw[:, 0], color="#999999", lw=0.5, alpha=0.6, zorder=0,
                     label="实测直接两次差分（r1，仅 $a_x$）")
            raw_shown = True
    peak = float(np.linalg.norm(exact, axis=1).max())
    top.set_ylim(-1.6 * peak, 1.6 * peak)
    top.set_ylabel("J4 加速度分量 (mm/s²)")
    top.legend(fontsize=8.5, loc="upper right", ncol=2)
    top.set_title(f"J1 摆线 +15°/2 s：J4 加速度三方对照（峰值 {peak:.0f} mm/s²）")
    bottom.set_ylabel("|实测 − 理论| (mm/s²)")
    bottom.set_xlabel("理论时间 t (s)")
    bottom.legend(fontsize=8, ncol=3)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    print(f"J4 加速度（±144 ms）对理论 RMS：{', '.join(f'{v:.1f}' for v in rms_all)} mm/s²，峰值 {peak:.0f}")


def figure_windows(path: Path) -> None:
    with (EVIDENCE / "accel_j1_cycloid_check_r1-6" / "acceleration_check.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    runs = sorted({row["run"] for row in rows})
    fig, ax = plt.subplots(figsize=(8.6, 5))
    best = []
    for index, run in enumerate(runs, start=1):
        data = sorted((int(r["half_window_ms"]), float(r["rms_vs_theory"]), float(r["rms_vs_same_filter"]))
                      for r in rows if r["run"] == run)
        windows, vs_theory, vs_same = map(np.array, zip(*data))
        ax.plot(windows, vs_theory, "o-", lw=1.2, label=f"r{index} 对理论")
        ax.plot(windows, vs_same, ":", lw=0.9, color=ax.lines[-1].get_color())
        best.append(int(windows[np.argmin(vs_theory)]))
    ax.axvline(144, color="black", lw=1, ls="--")
    ax.text(147, 300, "默认 ±144 ms", fontsize=10)
    ax.set_yscale("log")
    ax.set_xlabel("局部二次拟合半窗 (ms)；0 = 直接两次中心差分")
    ax.set_ylabel("J4 加速度误差 RMS (mm/s²)")
    ax.set_title("拟合窗口扫描：实线对理论，点线对「同样滤波的理论」（只含噪声）")
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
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
    fig, (left, right) = plt.subplots(1, 2, figsize=(11, 4.4))
    left.plot(rates, residuals * 1e3, ".", ms=2, alpha=0.4, color="#1f5aa6")
    left.plot(centre, spread * 1e3, "o-", color="#c0392b", label=f"分段标准差，斜率 {slope * 1e3:.2f} mdeg/(°/s)")
    left.plot(centre, -spread * 1e3, "o-", color="#c0392b")
    left.axhspan(-rest.std() * 1e3, rest.std() * 1e3, color="grey", alpha=0.25, label=f"静止时 ±{rest.std() * 1e3:.2f} mdeg")
    left.set_xlabel(r"J1 角速度 $|\dot q_1|$ (°/s)")
    left.set_ylabel("关节角残差（对 ±48 ms 局部二次拟合）(mdeg)")
    left.set_title("残差随角速度线性增大：读数时刻有偏差")
    left.legend(fontsize=9)
    implied_ms = residuals[rates > 3] / rates[rates > 3] * 1e3
    right.hist(implied_ms, bins=60, color="#1f5aa6", alpha=0.8)
    right.set_xlabel(r"折算的采样时刻偏差 $\Delta t$ = 残差 / $\dot q_1$ (ms)")
    right.set_ylabel("样本数")
    right.set_title(f"RMS {implied_ms.std():.2f} ms（r1–r6，" + r"$|\dot q_1|$" + " > 3 °/s）")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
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
    fig, (left, right) = plt.subplots(1, 2, figsize=(11.5, 4.4), gridspec_kw={"width_ratios": [1.5, 1]})
    summary = []
    for index, run in enumerate(RUNS, start=1):
        time_s, fits = lag_fit(run)
        pure, filtered = fits[False], fits[True]
        summary.append((index, pure[0][0], pure[1], filtered[0][0], abs(filtered[0][1]), filtered[1]))
        if index == 4:
            left.plot(time_s, pure[2] * 1e3, color="#c0392b", lw=1,
                      label=f"纯延时 {pure[0][0] * 1e3:.0f} ms：RMS {pure[1] * 1e3:.1f} mdeg")
            left.plot(time_s, filtered[2] * 1e3, color="#1f5aa6", lw=1,
                      label=f"延时 {filtered[0][0] * 1e3:.0f} ms + 一阶低通 τ={abs(filtered[0][1]) * 1e3:.0f} ms："
                            f"RMS {filtered[1] * 1e3:.1f} mdeg")
    left.set_xlabel("控制器时间 t (s)，0 = 发出第一个 ServoJ 时收到的最新一帧")
    left.set_ylabel("实测 q₁ − 模型 (mdeg)")
    left.set_title("r4：两种滞后模型的残差")
    left.legend(fontsize=9)
    runs = np.array([s[0] for s in summary])
    right.bar(runs - 0.18, [s[2] * 1e3 for s in summary], 0.36, color="#c0392b", label="纯延时")
    right.bar(runs + 0.18, [s[5] * 1e3 for s in summary], 0.36, color="#1f5aa6", label="延时 + 一阶低通")
    right.set_xticks(runs, [f"r{r}" for r in runs])
    right.set_ylabel("残差 RMS (mdeg)")
    right.set_title("六次运行")
    right.legend(fontsize=9)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    for index, lag, pure_rms, delay, tau, rms in summary:
        print(f"r{index}: 纯延时 {lag * 1e3:.1f} ms 残差 {pure_rms * 1e3:.2f} mdeg；"
              f"延时 {delay * 1e3:.1f} ms + τ {tau * 1e3:.1f} ms 残差 {rms * 1e3:.2f} mdeg")


def figure_timestamps(path: Path) -> None:
    with (EVIDENCE / "state_capture_10s" / "state_20004.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    controller = np.array([datetime.strptime(row["controller_time"], "%Y-%m-%d %H:%M:%S.%f").timestamp() for row in rows])
    pc = np.array([float(row["pc_time_s"]) for row in rows])
    controller_steps = np.round(np.diff(controller) * 1e3, 1)
    pc_steps = np.diff(pc) * 1e3
    fig, (left, right) = plt.subplots(1, 2, figsize=(10.5, 3.8))
    values, counts = np.unique(controller_steps, return_counts=True)
    left.bar([f"{v:g}" for v in values], counts, color="#1f5aa6")
    left.set_xlabel("相邻帧的控制器时间间隔 (ms)")
    left.set_ylabel("帧数")
    left.set_title("控制器时间：6 ms 网格上的 6/12 ms 台阶")
    right.hist(pc_steps, bins=60, color="#c0392b", alpha=0.85)
    right.set_xlabel("相邻帧的 PC 接收时间间隔 (ms)")
    right.set_title("PC 接收时间：约 10 ms 一帧，带网络抖动")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    print("控制器时间步长计数：", dict(zip(values.tolist(), counts.tolist())))


def main() -> int:
    trajectory = cycloidal_trajectory(START, DELTA, DURATION_S)
    recorded = np.loadtxt(RUNS[0] / "trajectory.txt", delimiter=",")
    assert np.allclose(recorded, trajectory.q_deg, atol=1e-5), "trajectory.txt 与重建的摆线轨迹不一致"
    theory = joint_center_table(trajectory)
    figure_three_way(theory, chrono_table(trajectory), HERE / "accel_three_way_j4.png")
    figure_windows(HERE / "accel_fit_window_sweep.png")
    figure_jitter(HERE / "sampling_time_jitter.png")
    figure_lag(HERE / "lag_model.png")
    figure_timestamps(HERE / "controller_time_steps.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
