"""Analytic joint rates of fr5lab.trajectory, the finite differences of fr5lab.data and the files."""

import math
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from fr5lab.data import KinematicsTable, central_difference, kinematics_header, second_difference, write_kinematics_csv
from fr5lab.trajectory import (
    RATES_CENTRAL_DIFFERENCE,
    from_angles,
    load_angles,
    load_rates,
    save_angles,
    save_rates,
    trapezoid_trajectory,
    web_input_trajectory,
    web_joint_motion,
)

from _support import read_numeric_csv

MIXED = dict(initial_deg=[10, -60, 40, -70, -80, 30], speeds_rad_s=[0.1, -0.05, 0.08, 0.2, -0.1, 0.3],
             starts_s=[0, 0.5, 1, 0, 2, 0], ends_s=[2, 3, 3, 1.5, 4, 5], duration_s=5, speed_ramp_s=0.2)


class WebInputRatesTest(unittest.TestCase):
    def test_ramp_cruise_and_hold(self):
        limit = math.radians(90)
        self.assertEqual(web_joint_motion(0.2, 1, 4, 0.5, limit, 0.5), (0.0, 0.0, 0.0))
        angle, rate, accel = web_joint_motion(0.2, 1, 4, 0.5, limit, 1.25)
        self.assertAlmostEqual(angle, 0.2 * 0.5 * (0.5**3 - 0.5 * 0.5**4))
        self.assertAlmostEqual(rate, 0.1)                 # w (3u^2 - 2u^3) at u = 1/2
        self.assertAlmostEqual(accel, 0.6)                # 6 w u (1 - u) / T, the ramp's largest value
        self.assertAlmostEqual(web_joint_motion(0.2, 1, 4, 0.5, limit, 1.5)[0], 0.05)
        self.assertEqual(web_joint_motion(0.2, 1, 4, 0.5, limit, 2.0)[1:], (0.2, 0.0))
        self.assertEqual(web_joint_motion(0.2, 1, 4, 0.5, limit, 5.0), (0.55, 0.0, 0.0))

    def test_joint_limit_stops_the_joint(self):
        angle, rate, accel = web_joint_motion(1.0, 0, 10, 0.0, math.radians(30), 1.0)
        self.assertAlmostEqual(angle, math.radians(30))
        self.assertEqual((rate, accel), (0.0, 0.0))

    def test_rates_are_derivatives_of_the_angle(self):
        step = 1e-5
        limit = math.radians(90)
        for t in np.linspace(1.003, 1.197, 15).tolist() + [1.5, 2.9]:
            angle, rate, accel = web_joint_motion(0.08, 1.0, 3.0, 0.2, limit, t)
            before = web_joint_motion(0.08, 1.0, 3.0, 0.2, limit, t - step)[0]
            after = web_joint_motion(0.08, 1.0, 3.0, 0.2, limit, t + step)[0]
            with self.subTest(t=t):
                self.assertAlmostEqual(rate, (after - before) / (2 * step), delta=1e-9)
                self.assertAlmostEqual(accel, (after - 2 * angle + before) / step**2, delta=1e-5)

    def test_cruise_rates_match_sample_differences(self):
        trajectory = web_input_trajectory(**MIXED)
        numeric = from_angles(trajectory.q_deg)
        self.assertEqual(numeric.rates_source, RATES_CENTRAL_DIFFERENCE)
        time_s = trajectory.time_s
        for joint, (start, end) in enumerate(zip(MIXED["starts_s"], MIXED["ends_s"])):
            cruise = (time_s > start + MIXED["speed_ramp_s"] + 0.02) & (time_s < end - 0.02)
            with self.subTest(joint=joint + 1):
                np.testing.assert_allclose(trajectory.qd_deg_s[cruise, joint], numeric.qd_deg_s[cruise, joint],
                                           atol=1e-6)
                np.testing.assert_allclose(numeric.qdd_deg_s2[cruise, joint], 0.0, atol=1e-4)


class TrapezoidRatesTest(unittest.TestCase):
    def test_profile(self):
        delta = np.array([10.0, 20.0, 0.0, 0.0, 0.0, -5.0])
        trajectory = trapezoid_trajectory([0, -90, 90, 0, 20, 0], delta, 1.0, 2.0, 1.0)
        self.assertEqual(len(trajectory.q_deg), 501)
        np.testing.assert_allclose(trajectory.q_deg[-1], np.array([0, -90, 90, 0, 20, 0]) + delta)
        cruise_rate = delta / 3.0                         # travel over (cruise + accel/2 + decel/2)
        np.testing.assert_allclose(trajectory.qd_deg_s[250], cruise_rate)
        np.testing.assert_allclose(trajectory.qdd_deg_s2[50], cruise_rate / 1.0)
        np.testing.assert_allclose(trajectory.qdd_deg_s2[450], -cruise_rate / 1.0)
        np.testing.assert_allclose(trajectory.qd_deg_s[[0, -1]], 0.0)


class FilesAndDifferencesTest(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="fr5_rates_"))

    def tearDown(self):
        shutil.rmtree(self.directory, ignore_errors=True)

    def test_angles_and_rates_round_trip(self):
        trajectory = web_input_trajectory(**MIXED)
        save_angles(self.directory / "t.txt", trajectory.q_deg)
        save_rates(self.directory / "t_rates.csv", trajectory)
        q_deg = load_angles(self.directory / "t.txt")
        np.testing.assert_allclose(q_deg, trajectory.q_deg, atol=5e-7)
        loaded = load_rates(self.directory / "t_rates.csv", q_deg)
        np.testing.assert_allclose(loaded.qd_deg_s, trajectory.qd_deg_s, atol=5e-10)
        np.testing.assert_allclose(loaded.qdd_deg_s2, trajectory.qdd_deg_s2, atol=5e-10)
        with self.assertRaises(ValueError):
            load_rates(self.directory / "t_rates.csv", q_deg[:-1])
        with self.assertRaises(ValueError):
            load_rates(self.directory / "t.txt", q_deg)

    def test_differences_on_uneven_time(self):
        time_s = np.array([0.0, 0.006, 0.014, 0.020, 0.031, 0.040])
        np.testing.assert_allclose(central_difference(3.0 * time_s + 1.0, time_s), 3.0)
        np.testing.assert_allclose(second_difference(2.0 * time_s**2 - time_s, time_s), 4.0)
        even = np.arange(6) * 0.008
        np.testing.assert_allclose(central_difference(even**2, even)[1:-1], 2 * even[1:-1])
        # Controller time steps 6 or 12 ms: still exact for a quadratic, at t[k] itself.
        uneven = np.cumsum([0.0, 0.006, 0.012, 0.006, 0.006, 0.012, 0.012, 0.006])
        np.testing.assert_allclose(central_difference(uneven**2, uneven)[1:-1], 2 * uneven[1:-1])

    def test_kinematics_csv(self):
        count = 3
        table = KinematicsTable(
            time_s=np.arange(count) * 0.008,
            q_deg=np.ones((count, 6)),
            qd_deg_s=np.zeros((count, 6)),
            centers_mm=np.full((count, 6, 3), 2.0),
            velocities_mm_s=np.full((count, 6, 3), [3.0, 0.0, 4.0]),
            omegas_rad_s=np.full((count, 6, 3), [0.0, 0.3, 0.4]),
        )
        self.assertEqual(len(kinematics_header(False)), 79)
        self.assertEqual(len(kinematics_header(True)), 109)
        write_kinematics_csv(self.directory / "k.csv", table)
        rows = read_numeric_csv(self.directory / "k.csv")
        self.assertEqual(list(rows[0]), kinematics_header(False))
        self.assertAlmostEqual(rows[2]["time_s"], 0.016)
        self.assertAlmostEqual(rows[0]["J4_speed_mm_s"], 5.0)
        self.assertAlmostEqual(rows[0]["J6_absolute_omega_norm_rad_s"], 0.5)


if __name__ == "__main__":
    unittest.main()
