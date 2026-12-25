"""Experiment 3 theory: the wedges against tables, limits and hand results; the manual's numbers; the plate path."""

import math
import re
import unittest
from dataclasses import replace

import numpy as np

from _support import REPO_ROOT  # also puts src on the path
from fr5lab.experiments.dynamics import hand, log_spiral, motion, theory, wedge
from fr5lab.experiments.dynamics.presets import CASES, PushCase


class WedgeTable(unittest.TestCase):
    # case: beta, N_gamma, F, H, V, rupture length mm, moment about the sensor, work
    TABLE = {
        "d30_a90_v30": (17.4, 3.68, 4.97, 4.74, 1.49, 96, 0.71, 0.47),
        "d50_a90_v30": (17.4, 3.68, 13.8, 13.2, 4.15, 159, 1.89, 1.32),
        "d30_a60_v30": (29.5, 1.72, 2.32, 2.27, -0.50, 53, 0.33, 0.23),
        "d50_a60_v30": (29.5, 1.72, 6.45, 6.29, -1.40, 88, 0.87, 0.63),
    }

    def test_table(self):
        for name, (beta, factor, force, push, lift, length, moment, work) in self.TABLE.items():
            with self.subTest(case=name):
                item = theory.solve(CASES[name])
                r = item.plane
                self.assertAlmostEqual(r.beta_deg, beta, delta=0.06)
                self.assertAlmostEqual(r.factor, factor, delta=0.006)
                self.assertAlmostEqual(r.force, force, delta=0.06)
                self.assertAlmostEqual(r.horizontal, push, delta=0.06)
                self.assertAlmostEqual(r.vertical, lift, delta=0.006)
                self.assertAlmostEqual(r.rupture_length * 1e3, length, delta=0.6)
                self.assertAlmostEqual(item.moment(r), moment, delta=0.006)
                self.assertAlmostEqual(item.plane_work(), work, delta=0.006)

    def test_friction_sensitivity(self):
        # H in N at 50 mm: rows (rake, phi), columns delta = 0, phi/2, 2 phi/3, phi
        table = {(90, 30): (5.6, 9.0, 10.8, 16.4), (90, 35): (6.9, 13.2, 17.2, 35.3),
                 (60, 30): (3.5, 5.1, 5.7, 7.3), (60, 35): (3.9, 6.3, 7.3, 10.2)}
        for (rake, phi), row in table.items():
            for fraction, expected in zip((0.0, 0.5, 2 / 3, 1.0), row):
                case = CASES[f"d50_a{rake}_v30"].with_sand(friction_deg=phi, wall_friction_deg=fraction * phi)
                self.assertAlmostEqual(wedge.plane(case).horizontal, expected, delta=0.06)


class WedgeLimits(unittest.TestCase):
    def test_smooth_vertical_plate_is_rankine(self):
        for phi in (25.0, 30.0, 38.0):
            r = wedge.plane(CASES["d50_a90_v10"].with_sand(friction_deg=phi, wall_friction_deg=0.0))
            passive = math.tan(math.radians(45 + phi / 2)) ** 2
            self.assertAlmostEqual(r.factor, passive / 2, places=6)
            self.assertAlmostEqual(r.beta_deg, 45 - phi / 2, places=3)
            self.assertAlmostEqual(r.vertical, 0.0, places=9)

    def test_force_grows_with_depth_squared_and_not_with_speed(self):
        shallow, deep = (wedge.plane(CASES[n]).force for n in ("d30_a90_v10", "d50_a90_v10"))
        self.assertAlmostEqual(shallow / deep, 0.36, places=9)
        self.assertEqual(wedge.plane(CASES["d50_a60_v10"]), wedge.plane(CASES["d50_a60_v30"]))

    def test_slip_plane_friction_without_dilation(self):
        self.assertAlmostEqual(math.tan(math.radians(wedge.davis_friction_deg(35.0))), math.sin(math.radians(35.0)))
        self.assertAlmostEqual(wedge.davis_friction_deg(35.0, 35.0), 35.0)

    def test_inertia_is_negligible(self):
        for case in CASES.values():
            self.assertLess(theory.solve(case).inertia_force, 0.03)


class SensorMoment(unittest.TestCase):
    """The plate is screwed straight to the sensor, which leans back with it."""

    def test_only_the_force_square_to_the_plate_turns_about_the_sensor(self):
        # A force through a point of the face, split along the face (which passes through the sensor
        # origin, so it has no moment) and square to it.
        for case in CASES.values():
            with self.subTest(case=case.name):
                r = wedge.extended(case, 0.04)
                alpha = math.radians(case.rake_deg)
                square = r.horizontal * math.sin(alpha) - r.vertical * math.cos(alpha)
                lever = case.plate.tip_to_sensor - r.point_height / math.sin(alpha)
                self.assertAlmostEqual(r.moment_about_sensor(case), square * lever, places=12)

    def test_adapter_of_the_first_runs_kept_the_sensor_above_the_tip(self):
        plate = replace(CASES["d50_a60_v30"].plate, tip_to_sensor=0.12, sensor_leans=False)
        x, z = replace(CASES["d50_a60_v30"], plate=plate).sensor_offset
        self.assertAlmostEqual(x, 0.0)
        self.assertAlmostEqual(z, 0.12)


class CurvedRupture(unittest.TestCase):
    def test_published_limit_analysis(self):
        # Horizontal passive coefficients for delta = 0.67 phi: mean of lower and upper bound finite
        # element limit analysis, Acta Geotechnica 2021, "Significance of flow rule for the passive
        # earth pressure problem", table 1.
        for phi, coefficient in ((20, 2.66), (25, 3.57), (30, 4.94), (35, 7.15), (40, 10.93)):
            with self.subTest(phi=phi):
                ours = 2 * log_spiral.horizontal_factor(phi, 0.67 * phi, 90.0)
                self.assertAlmostEqual(ours, coefficient, delta=0.007 * coefficient)

    def test_constant_volume_sand(self):
        # Same paper, table 2: without dilation 0.715 to 0.755 of the value above at phi = 35 degrees.
        reduced = wedge.davis_friction_deg(35.0)
        ratio = (log_spiral.horizontal_factor(reduced, 0.67 * 35, 90.0)
                 / log_spiral.horizontal_factor(35.0, 0.67 * 35, 90.0))
        self.assertTrue(0.715 < ratio < 0.755, ratio)

    def test_smooth_plate_is_rankine(self):
        self.assertAlmostEqual(log_spiral.horizontal_factor(35.0, 0.0, 90.0),
                               math.tan(math.radians(62.5)) ** 2 / 2, delta=0.01)


class ExtendedWedge(unittest.TestCase):
    def test_swept_sand_adds_its_weight(self):
        # Dilating sand, very wide plate: at a given rupture angle the wedge only gains gamma w d s.
        case = CASES["d50_a90_v30"]
        start, later = (wedge.extended(case, s, dilation_deg=35.0, narrow=False) for s in (0.0, 0.04))
        curvature = wedge.curvature_factor(case, 35.0)
        self.assertAlmostEqual(start.horizontal, curvature * wedge.plane(case).horizontal, places=9)
        alpha, delta, phi = (math.radians(v) for v in (90.0, 17.5, 35.0))
        beta = math.radians(later.beta_deg)
        weight = case.sand.unit_weight * case.plate.width * (0.05 ** 2 / 2 / math.tan(beta) + 0.05 * 0.04)
        expected = weight / (1 / math.tan(alpha + delta) + 1 / math.tan(beta + phi))
        self.assertAlmostEqual(later.horizontal, curvature * expected, places=6)
        self.assertGreater(later.point_height, start.point_height)
        self.assertAlmostEqual(start.point_height, 0.05 / 3)

    def test_shape_factor_of_the_report(self):
        # Worked example of Mokwa and Duncan (2000): b 1.92 m, H 1.07 m, Kp 4.66, Ka 0.25 give R = 1.43.
        case = CASES["d50_a90_v30"].with_sand(friction_deg=37.0, wall_friction_deg=3.5)
        case = replace(case, depth=1.07, plate=replace(case.plate, width=1.92))
        self.assertAlmostEqual(wedge.narrow_plate_factor(case, 37.0), 1.43, delta=0.01)
        wide = replace(case, plate=replace(case.plate, width=1e4))
        self.assertAlmostEqual(wedge.narrow_plate_factor(wide, 37.0), 1.0, places=3)

    def test_mean_and_work_follow_the_curve(self):
        item = theory.solve(CASES["d30_a60_v30"])
        push = item.extended_curves([0.02, 0.04, 0.06])[0]
        self.assertTrue(push[0] < item.extended_mean(0.02, 0.06)[0] < push[2])
        self.assertAlmostEqual(item.extended_mean(0.02, 0.06)[0], push[1], delta=0.02 * push[1])
        self.assertAlmostEqual(item.extended_work(), 0.1 * item.extended_mean(0.0, 0.1)[0])


class HandCalculation(unittest.TestCase):
    def test_agrees_with_the_program(self):
        # The manual lets the software check the student's values against the program within 2 %.
        for name, case in CASES.items():
            with self.subTest(case=name):
                ours, item = hand.solve(case), theory.solve(case)
                for value, expected in zip((ours.horizontal, ours.vertical, ours.moment),
                                           item.extended_mean(0.02, 0.06)):
                    self.assertAlmostEqual(value, expected, delta=0.01 * abs(expected))
                self.assertAlmostEqual(ours.work, item.extended_work(), delta=0.01 * item.extended_work())

    def test_trial_angles_in_whole_degrees_are_enough(self):
        case = CASES["d30_a90_v30"]
        exact = hand.solve(case)
        alpha, delta, phi = (math.radians(v) for v in (90.0, 17.5, exact.friction_deg))

        def trial(degrees, swept):
            beta = math.radians(degrees)
            resistance = 1 / math.tan(alpha + delta) + 1 / math.tan(beta + phi)
            weight = (1 / math.tan(alpha) + 1 / math.tan(beta)) / 2 + swept / case.depth
            return weight / resistance * case.sand.unit_weight * case.depth ** 2 * case.plate.width

        for swept, expected in ((0.0, exact.flat), (hand.STROKE_M, exact.loaded)):
            self.assertAlmostEqual(min(trial(b, swept) for b in range(5, 40)), expected, delta=0.005 * expected)

    def test_numbers_printed_in_the_manual(self):
        text = (REPO_ROOT / "机械臂理论力学实验.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| (\d+) mm \| \$(\d+)\^\\circ\$ \| ([\d.]+) \| ([\d.]+) \|$", text, flags=re.M)
        self.assertEqual(len(rows), 4)
        for depth, rake, curvature, width in rows:
            factors = hand.table_factors(CASES[f"d{depth}_a{rake}_v30"])
            self.assertEqual((float(curvature), float(width)), factors)
        r = hand.solve(CASES["d50_a90_v30"])
        for expected in (rf"\varphi_r={r.friction_deg:.1f}^\circ", rf"H_0={r.flat:.2f}\,", rf"H_1={r.loaded:.2f}\,",
                         rf"\approx{r.horizontal:.2f}\,\mathrm{{N}}", rf"V\approx{r.vertical:.1f}\,",
                         rf"h\approx{r.point_height * 1e3:.0f}\,", rf"M\approx{r.moment:.2f}\,"):
            self.assertTrue(expected in text, expected)
        works = [hand.solve(case).work for case in CASES.values()]
        self.assertTrue(f"四种深度与倾角的组合为 {min(works):.2f}–{max(works):.2f} J" in text)
        self.assertTrue("的 $H$ 为 " + "、".join(f"{force:.2f} N" for force in r.work_forces) in text)
        self.assertTrue(rf"W\approx{r.work:.2f}\," in text)
        self.assertTrue(rf"L={CASES['d50_a90_v30'].plate.tip_to_sensor * 1e3:.0f}\,\mathrm{{mm}}" in text)


class PlatePaths(unittest.TestCase):
    def check(self, path):
        step = np.diff(path.time_s)
        self.assertTrue((step > 0).all())
        for position, speed in ((path.x, path.vx), (path.z, path.vz)):
            middle = (speed[1:] + speed[:-1]) / 2
            np.testing.assert_allclose(np.diff(position) / step, middle, atol=2e-5)

    def test_push_only(self):
        path = motion.plate_path(CASES["d50_a90_v30"], settle_s=0.2)
        self.check(path)
        self.assertAlmostEqual(path.time_s[-1], 0.2 + 0.1 / 0.03 + 0.5)
        self.assertAlmostEqual(path.x[-1], 0.1)
        self.assertAlmostEqual(path.vx.max(), 0.03)
        np.testing.assert_allclose(path.z, -0.05)

    def test_with_insertion(self):
        path = motion.plate_path(CASES["d30_a60_v10"], insert_speed=0.01)
        self.check(path)
        self.assertGreater(path.z[0], 0.0)
        self.assertAlmostEqual(path.z[-1], -0.03)
        self.assertEqual(set(path.phase), {motion.HOLD, motion.INSERT, motion.PUSH})
        # into the sand along the plate's own plane, down to the start of the push
        down = path.phase == motion.INSERT
        np.testing.assert_allclose(path.z[down], -0.03 - path.x[down] * math.tan(math.radians(60.0)), atol=1e-12)
        self.assertAlmostEqual(path.x[0], -0.035 / math.tan(math.radians(60.0)))
        self.assertAlmostEqual(path.x[path.phase == motion.PUSH][0], 0.0)

    def test_upright_plate_goes_straight_down(self):
        path = motion.plate_path(CASES["d30_a90_v10"], insert_speed=0.01)
        self.assertTrue((path.x[path.phase != motion.PUSH] == 0.0).all())

    def test_short_move_never_exceeds_the_speed(self):
        distance, total = 0.002, motion.move_time(0.002, 0.03, 0.5)
        samples = [motion.smooth_move(distance, 0.03, 0.5, t) for t in np.linspace(0, total, 200)]
        self.assertAlmostEqual(samples[-1][0], distance)
        self.assertLessEqual(max(v for _, v in samples), 0.03 + 1e-12)


class Presets(unittest.TestCase):
    def test_eight_cases(self):
        self.assertEqual(len(CASES), 8)
        self.assertIsInstance(CASES["d50_a60_v10"], PushCase)


if __name__ == "__main__":
    unittest.main()
