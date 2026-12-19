"""Measured acceleration: local polynomial fit, cycloidal trajectory and the acceleration check.

The measured runs are synthetic, sampled the way the 20004 stream is: frames every 10 ms
stamped on the controller's 6 ms grid, joint angles quantised to the encoder step and
lagging the command, ``actual_qd`` and ``actual_qdd`` as 10 ms backward differences.
"""

import csv
import io
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

import numpy as np

from _support import REPO_ROOT, read_numeric_csv
from fr5lab.data import (
    FILTER_HALF_WINDOW_S,
    KinematicsTable,
    central_difference,
    filtered_kinematics,
    local_polynomial_fit,
    write_kinematics_csv,
)
from fr5lab.experiments.kinematics import acceleration_check
from fr5lab.model import forward_kinematics
from fr5lab.rigid_body import link_angular_velocities
from fr5lab.trajectory import cycloidal_trajectory, save_angles, servo_step_peaks, validate_servo_steps

START = [6.545, -59.43, 35.74, -67.68, -85.87, -136.24]
DELTA_J1, DURATION = 15.0, 2.0
ENCODER_STEP_DEG = 0.000217
LAG_S = 0.03
# Each reading is taken up to 1 ms off its controller timestamp (real arm 2026-12-19: 0.6 ms RMS).
SAMPLE_JITTER_S = 0.001


def cycloid(t):
    tau = np.clip(np.asarray(t, dtype=float) / DURATION, 0.0, 1.0)
    q = np.tile(np.array(START), (len(tau), 1))
    q[:, 0] += DELTA_J1 * (tau - np.sin(2 * math.pi * tau) / (2 * math.pi))
    return q


def controller_times(duration):
    """Frames sent every 10 ms, each stamped with the latest 6 ms controller tick.

    As in a real run, the recording starts shortly before the first ServoJ (t = 0) and goes
    on while the arm stands at the end pose during the clean-up.
    """
    return np.unique(np.floor((np.arange(-0.05, duration + 0.4, 0.010) + 0.0037) / 0.006) * 0.006)


def synthetic_run(run_dir: Path, theory_dir: Path, seed: int) -> KinematicsTable:
    """Write a run directory; returns the measured table, which (like a real one) starts at t = 0."""
    run_dir.mkdir(parents=True)
    shutil.copy(theory_dir / acceleration_check.THEORY_CSV, run_dir)
    rng = np.random.default_rng(seed)
    t_all = controller_times(DURATION)
    jitter = rng.uniform(-SAMPLE_JITTER_S, SAMPLE_JITTER_S, len(t_all))
    q_all = np.round(cycloid(t_all + jitter - LAG_S) / ENCODER_STEP_DEG) * ENCODER_STEP_DEG
    q_all += rng.normal(0, 5e-5, (len(t_all), 6))
    t, q = t_all[t_all >= 0], q_all[t_all >= 0]
    poses = [forward_kinematics(row) for row in q]
    centers = np.array([pose.centers for pose in poses])
    qd = central_difference(q, t)
    velocities = central_difference(centers, t)
    table = KinematicsTable(t, q, qd, centers, velocities,
                            np.array([link_angular_velocities(p, r) for p, r in zip(poses, qd)]),
                            central_difference(qd, t), central_difference(velocities, t))
    write_kinematics_csv(run_dir / acceleration_check.MEASURED_CSV, table)
    # The controller's rates: 10 ms backward differences, on the 1 ms servo clock.
    fine = np.arange(-0.4, DURATION + 0.4, 0.001)
    q_fine = np.round(cycloid(fine - LAG_S) / ENCODER_STEP_DEG) * ENCODER_STEP_DEG
    qd_fine = np.zeros_like(q_fine)
    qd_fine[10:] = (q_fine[10:] - q_fine[:-10]) / 0.010
    qdd_fine = np.zeros_like(q_fine)
    qdd_fine[10:] = (qd_fine[10:] - qd_fine[:-10]) / 0.010
    index = np.searchsorted(fine, t_all - 1e-9)
    with (run_dir / acceleration_check.STATE_CSV).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["time_s"] + [f"q{i}_{s}" for s in ("deg", "deg_s", "deg_s2") for i in range(1, 7)])
        for k, time_s in enumerate(t_all):
            writer.writerow([f"{time_s:.3f}", *q_all[k], *qd_fine[index[k]], *qdd_fine[index[k]]])
    return table


class LocalPolynomialFitTest(unittest.TestCase):
    def test_exact_for_polynomials_on_uneven_steps(self):
        t = np.cumsum(np.random.default_rng(1).choice([0.006, 0.012], 150))
        quadratic = np.stack([3 + 2 * t - 5 * t**2, 1 - 4 * t**2], axis=1)
        value, rate, accel = local_polynomial_fit(quadratic, t, 0.048)
        np.testing.assert_allclose(value, quadratic, atol=1e-10)
        np.testing.assert_allclose(rate[:, 0], 2 - 10 * t, atol=1e-9)
        np.testing.assert_allclose(accel, np.tile([-10.0, -8.0], (len(t), 1)), atol=1e-8)
        np.testing.assert_allclose(local_polynomial_fit(t**3, t, 0.048, degree=3)[2], 6 * t, atol=1e-8)

    def test_window_with_too_few_samples_is_an_error(self):
        t = np.arange(0, 0.1, 0.012)
        with self.assertRaisesRegex(ValueError, "加大窗口"):
            local_polynomial_fit(t**2, t, 0.005)


class CycloidalTrajectoryTest(unittest.TestCase):
    def test_peaks_ends_and_rates(self):
        trajectory = cycloidal_trajectory(START, [DELTA_J1, 0, 0, 0, 0, 0], DURATION)
        self.assertEqual(len(trajectory.q_deg), 251)
        np.testing.assert_allclose(trajectory.q_deg[[0, -1]], [START, cycloid([DURATION])[0]], atol=1e-12)
        self.assertAlmostEqual(trajectory.qd_deg_s[:, 0].max(), 2 * DELTA_J1 / DURATION, places=9)
        self.assertAlmostEqual(trajectory.qdd_deg_s2[:, 0].max(), 2 * math.pi * DELTA_J1 / DURATION**2, places=2)
        np.testing.assert_allclose(trajectory.qd_deg_s[[0, -1]], 0.0, atol=1e-12)
        np.testing.assert_allclose(trajectory.qdd_deg_s2[[0, -1]], 0.0, atol=1e-9)
        np.testing.assert_allclose(central_difference(trajectory.q_deg, trajectory.time_s)[1:-1],
                                   trajectory.qd_deg_s[1:-1], atol=2e-3)
        np.testing.assert_allclose(central_difference(trajectory.qd_deg_s, trajectory.time_s)[1:-1],
                                   trajectory.qdd_deg_s2[1:-1], atol=2e-2)

    def test_duration_off_the_sample_grid_still_ends_at_rest(self):
        trajectory = cycloidal_trajectory(START, [DELTA_J1, 0, 0, 0, 0, 0], 0.5004)
        self.assertEqual(len(trajectory.q_deg), 64)  # ceil(0.5004 / 0.008) steps
        np.testing.assert_allclose(trajectory.q_deg[-1], cycloid([DURATION])[0], atol=1e-12)
        np.testing.assert_allclose(trajectory.qd_deg_s[-1], 0.0, atol=1e-12)


class ServoStepGuardTest(unittest.TestCase):
    def test_peaks_of_a_cycloid_match_the_analytic_ones(self):
        trajectory = cycloidal_trajectory(START, [DELTA_J1, 0, 0, 0, 0, 0], DURATION)
        rate, accel = servo_step_peaks(trajectory.q_deg)
        self.assertAlmostEqual(rate, 2 * DELTA_J1 / DURATION, places=2)
        self.assertAlmostEqual(accel, 2 * math.pi * DELTA_J1 / DURATION**2, places=1)
        validate_servo_steps(trajectory.q_deg, 60.0, 1000.0)

    def test_fast_or_abrupt_trajectories_are_rejected(self):
        ramp = np.tile(np.array(START), (101, 1))
        ramp[:, 0] += np.linspace(0, 8.0, 101)  # 10 °/s from the first step: a jump from rest
        with self.assertRaisesRegex(ValueError, "角加速度最大 1250"):
            validate_servo_steps(ramp, 60.0, 1000.0)
        fast = cycloidal_trajectory(START, [90.0, 0, 0, 0, 0, 0], 2.0)  # 90 °/s peak
        with self.assertRaisesRegex(ValueError, "角速度最大 90"):
            validate_servo_steps(fast.q_deg, 60.0, 1000.0)

    def test_full_run_stops_before_connecting(self):
        root = Path(tempfile.mkdtemp(prefix="fr5_guard_"))
        self.addCleanup(shutil.rmtree, root, True)
        end = list(START)
        end[0] += 90.0
        command = [sys.executable, "-m", "fr5lab.experiments.kinematics.run", "--mode", "full", "--yes-run",
                   "--trajectory-source", "generate", "--profile", "cycloidal", "--total-time", "2",
                   "--start", ",".join(map(str, START)), "--end", ",".join(map(str, end)),
                   "--robot-ip", "127.0.0.1", "--output-root", str(root), "--experiment-name", "too_fast"]
        result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                timeout=120)
        self.assertEqual(result.returncode, 1)
        self.assertIn("超过实验上限 60", result.stderr)
        self.assertNotIn("20004 状态连接成功", result.stdout)

    def test_profile_is_rejected_for_an_existing_trajectory(self):
        root = Path(tempfile.mkdtemp(prefix="fr5_guard_"))
        self.addCleanup(shutil.rmtree, root, True)
        path = root / "angles.txt"
        save_angles(path, cycloidal_trajectory(START, [DELTA_J1, 0, 0, 0, 0, 0], DURATION).q_deg)
        command = [sys.executable, "-m", "fr5lab.experiments.kinematics.run", "--theory-only",
                   "--trajectory-source", "existing", "--existing-trajectory", str(path), "--profile", "cycloidal",
                   "--output-root", str(root), "--experiment-name", "rejected"]
        result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                timeout=120)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--profile 只用于生成的轨迹", result.stderr)


class AccelerationCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="fr5_accel_"))
        end = list(START)
        end[0] += DELTA_J1
        command = [sys.executable, "-m", "fr5lab.experiments.kinematics.run", "--theory-only",
                   "--trajectory-source", "generate", "--profile", "cycloidal", "--total-time", str(DURATION),
                   "--start", ",".join(map(str, START)), "--end", ",".join(map(str, end)),
                   "--output-root", str(cls.root), "--experiment-name", "cycloid"]
        cls.result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                    timeout=300)
        dirs = [path for path in cls.root.iterdir() if path.is_dir()]
        cls.theory_dir = dirs[0] if dirs else None

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root, ignore_errors=True)

    def test_cycloidal_theory_run(self):
        self.assertEqual(self.result.returncode, 0, self.result.stderr)
        self.assertIn("轨迹类型: cycloidal", (self.theory_dir / "metadata.txt").read_text(encoding="utf-8"))
        rates = read_numeric_csv(self.theory_dir / "trajectory_rates.csv")
        self.assertAlmostEqual(max(row["q1_deg_s"] for row in rates), 2 * DELTA_J1 / DURATION, places=6)

    def test_cycloid_rejects_phase_times(self):
        command = [sys.executable, "-m", "fr5lab.experiments.kinematics.run", "--theory-only",
                   "--trajectory-source", "generate", "--profile", "cycloidal", "--accel-time", "0.5",
                   "--start", ",".join(map(str, START)), "--end", ",".join(map(str, START)),
                   "--output-root", str(self.root), "--experiment-name", "rejected"]
        result = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                timeout=120)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("摆线轨迹没有加速/匀速/减速三段", result.stderr)

    def test_fit_beats_the_double_difference(self):
        measured = synthetic_run(self.root / "single", self.theory_dir, seed=3)
        theory_t = measured.time_s - LAG_S
        inside = (theory_t > 0.1) & (theory_t < DURATION - 0.1)
        fine = np.arange(0, DURATION + 1e-9, 0.001)
        reference = local_polynomial_fit(np.array([forward_kinematics(q).centers[3] for q in cycloid(fine)]),
                                         fine, 0.004)[2]
        truth = np.array([np.interp(theory_t[inside], fine, reference[:, k]) for k in range(3)]).T
        raw = np.linalg.norm(measured.accelerations_mm_s2[inside, 3] - truth, axis=1)
        fitted = np.linalg.norm(filtered_kinematics(measured).accelerations_mm_s2[inside, 3] - truth, axis=1)
        self.assertLess(np.sqrt(np.mean(fitted**2)), 8.0)  # real arm: 8.3-8.5 mm/s^2 including its own deviations
        self.assertGreater(np.sqrt(np.mean(raw**2)), 2 * np.sqrt(np.mean(fitted**2)))

    def test_report_on_two_runs(self):
        runs = [self.root / "run_a", self.root / "run_b"]
        for seed, run in enumerate(runs):
            synthetic_run(run, self.theory_dir, seed=10 + seed)
        out = self.root / "check"
        self.assertEqual(acceleration_check.main([str(run) for run in runs] + ["--out", str(out)]), 0)
        for name in ("acceleration_check.md", "acceleration_check.csv", "acceleration_runs.png",
                     "acceleration_windows.png"):
            self.assertTrue((out / name).exists(), name)
        with (out / "acceleration_check.csv").open(encoding="utf-8", newline="") as handle:
            rows = [{key: value if key == "run" else float(value) for key, value in row.items()}
                    for row in csv.DictReader(handle)]
        self.assertEqual(len(rows), 2 * len(acceleration_check.DEFAULT_WINDOWS_MS))
        for row in rows:
            self.assertAlmostEqual(row["lag_s"], LAG_S, delta=0.004)
        default_ms = round(FILTER_HALF_WINDOW_S * 1e3)
        fitted_rows = [row for row in rows if row["half_window_ms"] == default_ms]
        narrow = [row for row in rows if row["half_window_ms"] == 48]
        raw = [row for row in rows if row["half_window_ms"] == 0]
        for fitted, short, plain in zip(fitted_rows, narrow, raw):
            # Real arm, J1 cycloid: 8.3-8.5 mm/s^2 RMS at 144 ms, 55-62 at 48 ms, 390-480 unfitted.
            self.assertLess(fitted["rms_vs_theory"], 12.0)
            self.assertLessEqual(fitted["rms_vs_same_filter"], fitted["rms_vs_theory"])
            self.assertGreater(short["rms_vs_theory"], 2 * fitted["rms_vs_theory"])
            self.assertGreater(plain["rms_vs_theory"], 10 * fitted["rms_vs_theory"])
        report = (out / "acceleration_check.md").read_text(encoding="utf-8")
        self.assertIn("## 各次运行之间", report)
        self.assertIn("控制器 actual_qdd", report)

        windows_s = [window / 1e3 for window in acceleration_check.DEFAULT_WINDOWS_MS]
        results = [acceleration_check.check_run(run, "J4", windows_s) for run in runs]
        spread = {row["half_window_ms"]: row for row in acceleration_check.run_spread(results, windows_s, "J4")}
        self.assertTrue(0 < spread[144]["spread_rms"] < 6.0)
        self.assertLess(spread[144]["spread_rms"], spread[96]["spread_rms"])
        self.assertLess(spread[96]["spread_rms"], spread[48]["spread_rms"])
        self.assertLess(spread[48]["spread_rms"], spread[0]["spread_rms"])
        audit = {row["estimate"]: row for row in results[0]["joints"] if row["joint"] == "J1"}
        fitted, controller = audit[f"关节角拟合 ±{default_ms} ms"], audit["控制器 actual_qdd"]
        self.assertLess(fitted["rms"], 1.0)
        self.assertLess(fitted["rms"], controller["rms"])
        self.assertLess(controller["rms"], 5.0)
        self.assertTrue(0 < fitted["still_std"] < 0.5)  # the arm stands still after the motion

    def test_rejects_negative_windows_and_different_trajectories(self):
        run = self.root / "run_c"
        synthetic_run(run, self.theory_dir, seed=20)
        with self.assertRaises(SystemExit) as raised, redirect_stderr(io.StringIO()):
            acceleration_check.main([str(run), "--out", str(self.root / "bad"), "--windows-ms", "48,-1"])
        self.assertEqual(raised.exception.code, 2)
        other = self.root / "run_d"
        synthetic_run(other, self.theory_dir, seed=21)
        theory_csv = other / acceleration_check.THEORY_CSV
        lines = theory_csv.read_text(encoding="utf-8").splitlines()
        theory_csv.write_text("\n".join(lines[:-5]) + "\n", encoding="utf-8")  # a shorter trajectory
        stderr = io.StringIO()
        with self.assertRaises(SystemExit) as raised, redirect_stderr(stderr):
            acceleration_check.main([str(run), str(other), "--out", str(self.root / "bad")])
        self.assertEqual(raised.exception.code, 2)
        self.assertIn("理论轨迹", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
