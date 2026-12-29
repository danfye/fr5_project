"""Force sensor frames and fits (fr5lab.ft) and experiment 1 (fr5lab.experiments.statics)."""

import csv
import math
import unittest

import numpy as np

from _support import WORK_ROOT
from fr5lab import ft
from fr5lab.experiments.statics import calibration, compare, handcalc, presets, theory
from fr5lab.experiments.statics.theory import Load, about, action_point, resultant

POSE = np.array(presets.MEASURE_POSE_DEG)
PLATE_MASS, PLATE_CENTROID = 0.40, np.array([1.0, -2.0, 25.0])
ZERO = np.array([1.2, -0.8, 3.0, 0.05, -0.02, 0.01])


def fit_poses():
    poses = [POSE.copy()]
    for bend in (45.0, 90.0):
        for turn in (-135.0, -45.0, 45.0, 135.0):
            pose = POSE.copy()
            pose[4] += bend
            pose[5] = turn
            poses.append(pose)
    return poses


def unloaded(pose, psi0=0.0):
    """Reading of the plate alone, in S."""
    pull = PLATE_MASS * ft.gravity_in_sensor(pose, psi0)
    return ZERO + np.concatenate([pull, np.cross(PLATE_CENTROID / 1000, pull)])


def rounded(wrench):
    steps = np.array([ft.FORCE_STEP_N] * 3 + [ft.MOMENT_STEP_NM] * 3)
    return np.round(np.asarray(wrench) / steps) * steps


def calibration_readings(force_scale=1.0, moment_scale=1.0, hook_g=0.0, **changed):
    """A whole student calibration of a sensor with these scale factors; ``changed`` replaces readings."""
    scale = np.array([force_scale] * 3 + [moment_scale] * 3)
    readings = {"zero": ZERO.copy()}
    readings.update({step.key: ZERO + scale * resultant([step.load(hook_g)]) for step in calibration.steps()})
    readings.update(changed)
    return readings


class SensorFrameTest(unittest.TestCase):
    def test_measuring_pose_is_level(self):
        self.assertLess(ft.tilt_deg(POSE), 1e-9)
        np.testing.assert_allclose(ft.gravity_in_sensor(POSE), [0, 0, 9.8], atol=1e-12)
        np.testing.assert_allclose(ft.gravity_in_sensor(POSE, 37.0), [0, 0, 9.8], atol=1e-12)
        self.assertAlmostEqual(ft.tilt_deg(POSE + [0, 0, 0, 0.5, 0, 0]), 0.5, places=6)

    def test_flange_axes_are_those_of_the_controller(self):
        """flange_cur_pos against the reported joint angles, at rest and while J1 and J2 turned (2026-12-19)."""
        root = WORK_ROOT / "verified" / "real_arm_20261219"
        for run, limit in (("state_capture_10s/state_20004.csv", 0.001), ("accel_j1_cycloid_r4/actual_state_20004.csv", 0.04),
                           ("j2_raise_15deg_parallel8083/actual_state_20004.csv", 0.04)):
            with (root / run).open(encoding="utf-8") as handle, self.subTest(run):
                rows = list(csv.DictReader(handle))[::20]
                away = [ft.angle_between_deg(ft.flange_rotation([float(row[f"q{joint}_deg"]) for joint in range(1, 7)]),
                                             ft.rotation_from_rpy(*(float(row[f"flange_r{axis}_deg"]) for axis in "xyz")))
                        for row in rows]
                self.assertGreater(len(away), 10)
                self.assertLess(max(away), limit)

    def test_gravity_turns_against_j6(self):
        """With the flange level, J6 +90° turns gravity by −90° about z in the flange frame (规程 3.2, 4a)."""
        level = POSE + [0, 0, 0, 0, 90.0, 0]
        first, second = (ft.gravity_in_sensor(level + [0, 0, 0, 0, 0, turn]) for turn in (0.0, 90.0))
        self.assertAlmostEqual(first[2], 0.0, places=9)
        angle = math.degrees(math.atan2(second[1], second[0]) - math.atan2(first[1], first[0]))
        self.assertAlmostEqual((angle + 180) % 360 - 180, -90.0, places=6)

    def test_j4_in_the_sensor_frame(self):
        """100 mm of flange and 28 mm of sensor below J6, which is level with J5's 102 mm offset from J4."""
        point = ft.point_in_sensor(POSE, "J4")
        self.assertAlmostEqual(point[2], -128.0, places=6)
        turned = ft.point_in_sensor(POSE, "J4", psi0_deg=90.0)
        np.testing.assert_allclose(turned, [point[1], -point[0], point[2]], atol=1e-9)

    def test_raw_conversion_and_back(self):
        wrench = np.array([1.0, 2.0, -3.0, 0.1, -0.2, 0.3])
        for frame in (ft.SensorFrame(), ft.SensorFrame(True, -1, 5.0, -14.0), ft.SensorFrame(False, -1, 0.0, -28.0)):
            with self.subTest(frame):
                np.testing.assert_allclose(frame.to_sensor(frame.to_raw(wrench)), wrench, atol=1e-12)
        # A pull along x seen from a point 14 mm above O_s has the moment (0, 0, 14 mm) × F about it.
        raw = ft.SensorFrame(dz_mm=-14.0).to_raw([1.0, 0, 0, 0, 0, 0])
        np.testing.assert_allclose(raw, [1, 0, 0, 0, 0.014, 0], atol=1e-12)


class PlateFitTest(unittest.TestCase):
    def test_exact_readings(self):
        fit = ft.fit_plate(fit_poses(), [unloaded(pose, 2.0) for pose in fit_poses()])
        self.assertAlmostEqual(fit.psi0_deg, 2.0, places=9)
        self.assertAlmostEqual(fit.mass_kg, PLATE_MASS, places=9)
        np.testing.assert_allclose(fit.centroid_mm, PLATE_CENTROID, atol=1e-8)
        np.testing.assert_allclose([*fit.force_zero, *fit.moment_zero], ZERO, atol=1e-9)
        np.testing.assert_allclose(fit.zero_change(POSE, unloaded(POSE, 2.0) + 0.3), 0.3, atol=1e-9)
        self.assertEqual(ft.PlateFit.from_dict(fit.as_dict()), fit)

    def test_uncertainty_is_the_one_of_the_procedure(self):
        """规程 3.4, row P1–P9: 1.1 g, 0.35/0.35/0.31 mm, 0.17°, condition numbers 1.6 and 1.9."""
        fit = ft.fit_plate(fit_poses(), [rounded(unloaded(pose)) for pose in fit_poses()])
        self.assertAlmostEqual(fit.mass_kg, PLATE_MASS, delta=0.005)
        np.testing.assert_allclose(fit.centroid_mm, PLATE_CENTROID, atol=1.5)
        self.assertAlmostEqual(1000 * fit.mass_std_kg, 1.1, delta=0.05)
        np.testing.assert_allclose(fit.centroid_std_mm, [0.35, 0.35, 0.31], atol=0.02)
        self.assertAlmostEqual(fit.psi0_std_deg, 0.17, delta=0.01)
        self.assertAlmostEqual(fit.force_condition, 1.6, delta=0.05)
        self.assertAlmostEqual(fit.moment_condition, 1.9, delta=0.05)

    def test_poses_that_tell_too_little(self):
        with self.assertRaises(ValueError):
            ft.fit_plate(fit_poses()[:2], [unloaded(pose) for pose in fit_poses()[:2]])
        same = [POSE + [0, 0, 0, 0, 0, turn] for turn in (0, 30, 60)]       # J6 alone does not change gravity
        with self.assertRaises(ValueError):
            ft.fit_plate(same, [unloaded(pose) for pose in same])

    def test_axis_direction_and_reference_point(self):
        level = [unloaded(pose) for pose in fit_poses()[5:9]]
        for frame, step in ((ft.SensorFrame(), -90.0), (ft.SensorFrame(flipped=True, sign=-1), 90.0)):
            with self.subTest(frame):
                np.testing.assert_allclose(ft.turning_steps_deg([frame.to_raw(item)[:3] for item in level]), step, atol=1e-6)
        point = np.array([0.0, 60.0, 30.0])
        pulls = [np.array(force) for force in ([9.8, 0, 0], [0, 9.8, 0])]
        for offset in (0.0, -14.0, -28.0):
            raw = [ft.SensorFrame(dz_mm=offset).to_raw([*pull, *np.cross(point / 1000, pull)]) for pull in pulls]
            self.assertAlmostEqual(ft.reference_offset_mm(point, [ft.SensorFrame().to_sensor(item) for item in raw]),
                                   offset, places=9)


class LineTest(unittest.TestCase):
    def test_line_and_holes(self):
        line = ft.fit_line([0, 1, 2, 3], [1.0, 3.1, 4.9, 7.0])
        self.assertAlmostEqual(line.slope, 1.98)
        self.assertAlmostEqual(line.intercept, 1.03)
        self.assertAlmostEqual(line.largest, 0.09)
        with self.assertRaises(ValueError):
            ft.fit_line([1, 1], [2, 3])
        holes = np.array([(60, 0), (-60, 0), (0, 60), (40, 40)], dtype=float)
        angle = math.radians(0.5)
        turn = np.array([[math.cos(angle), -math.sin(angle)], [math.sin(angle), math.cos(angle)]])
        found = ft.fit_holes(holes, 1.01 * holes @ turn.T + [0.4, -0.2])
        np.testing.assert_allclose(found.shift_mm, [0.4, -0.2], atol=1e-9)
        self.assertAlmostEqual(found.turn_deg, 0.5)
        self.assertAlmostEqual(found.scale, 1.01)
        self.assertLess(max(found.residuals_mm), 1e-9)

    def test_quiet_window(self):
        still, steady = np.zeros((100, 6)), np.full(100, 9.8)
        self.assertIsNone(ft.unsettled(still, steady))
        flicker = still.copy()
        flicker[::3, 2] = 0.021755                  # one step of actual_qd in a third of the frames
        self.assertIsNone(ft.unsettled(flicker, steady))
        self.assertEqual(ft.unsettled(still + 0.02, steady), "moving")
        self.assertEqual(ft.unsettled(still, steady + 0.1 * np.sin(np.arange(100))), "swinging")


class TheoryTest(unittest.TestCase):
    """The worked example of manual 4.3."""

    LOADS = (Load(0.5, 40, 20), Load(1.0, -40, -20))

    def test_manual_example(self):
        wrench = resultant(self.LOADS)
        np.testing.assert_allclose(wrench, [0, 0, 14.70, -0.098, 0.196, 0], atol=1e-12)
        np.testing.assert_allclose(action_point(wrench), (-13.333, -6.667), atol=1e-3)
        moved = about(wrench, (60, 60, 0))
        np.testing.assert_allclose(moved[3:], [-0.980, 1.078, 0], atol=1e-12)
        np.testing.assert_allclose(moved, resultant(self.LOADS, centre_mm=(60, 60, 0)), atol=1e-12)

    def test_centre_on_the_vertical_through_the_sensor(self):
        wrench = resultant(self.LOADS)
        np.testing.assert_allclose(about(wrench, (0, 0, -300)), wrench, atol=1e-12)
        self.assertIsNone(action_point(np.zeros(6)))


class PlanTest(unittest.TestCase):
    PLAN = presets.DEFAULT_PLAN

    def changed(self, **values):
        data = {**self.PLAN.canonical(), **values}
        return presets.stored_plan(data)

    def test_default_plan(self):
        self.assertEqual(presets.problems(self.PLAN), [])
        self.assertEqual(presets.stored_plan(self.PLAN.canonical()), self.PLAN)
        self.assertEqual([case.key for case in self.PLAN.cases()], ["s1_1", "s1_2", "s1_3", "s1_4", "s2"])
        self.assertEqual(len(presets.holes()), 49)
        self.assertNotEqual(self.changed(hook_g=12.0).fingerprint, self.PLAN.fingerprint)
        self.assertAlmostEqual(self.changed(hook_g=12.0).case("s2").loads[0].mass_kg, 0.512)

    def test_what_is_refused(self):
        several = self.PLAN.canonical()["several"]
        for values, word in (
                ({"single_holes": [[0, 0], [20, 0]]}, "3～5 个孔"), ({"single_holes": [[0, 0], [20, 0], [0, 0]]}, "重复"),
                ({"single_holes": [[0, 0], [20, 0], [30, 0]]}, "没有的孔"), ({"single_g": 300}, "没有 300 g"),
                ({"several": several[:1]}, "2～3 个砝码"), ({"centre": [0, 0]}, "O′"),
                ({"several": [{"g": 500, "hole": [20, 0]}, {"g": 1000, "hole": [20, 0]}]}, "不同的孔"),
                ({"several": [{"g": 500, "hole": [20, 0]}, {"g": 500, "hole": [40, 0]}]}, "只有 1 个"),
                ({"several": [{"g": 1000, "hole": [20, 0]}, {"g": 1000, "hole": [0, 20]}, {"g": 100, "hole": [0, 60]}]}, "2000 g"),
                ({"several": [{"g": 1000, "hole": [20, 0]}, {"g": 1000, "hole": [-20, 0]}]}, "离板中心太近")):
            with self.subTest(word):
                self.assertTrue(any(word in text for text in presets.problems(self.changed(**values))))
        for broken in ({}, {**self.PLAN.canonical(), "several": [{"g": 500}]}, {**self.PLAN.canonical(), "centre": None}):
            with self.assertRaises(ValueError):
                presets.plan(broken)

    def test_hand_calculation(self):
        answers = handcalc.answers(self.PLAN)
        self.assertEqual(set(answers), {item.key for item in handcalc.items(self.PLAN)})
        self.assertEqual(handcalc.asked_case(self.PLAN).key, "s1_4")
        for item in handcalc.items(self.PLAN):
            wanted = answers[item.key]
            self.assertEqual(len(wanted), item.size)
            size = max(np.linalg.norm(wanted), handcalc.FLOORS[item.unit])
            for error, right in ((0.009, True), (0.011, False)):
                values = wanted.copy()
                values[-1] += error * size
                with self.subTest(item.key, error=error):
                    self.assertEqual(handcalc.judge(self.PLAN, {item.key: values})[0].passed, right)
        # Three decimals for moments, two for forces and one for the point are enough.
        for item in handcalc.items(self.PLAN):
            shown = np.round(answers[item.key], {"N": 2, "N·m": 3, "mm": 1}[item.unit])
            self.assertTrue(handcalc.judge(self.PLAN, {item.key: shown})[0].passed, item.key)

    def test_comparison(self):
        wrench = resultant(self.PLAN.case("s2").loads)
        result = compare.compare_case(self.PLAN, "s2", wrench, rounded(wrench))
        self.assertTrue(result["passed"])
        self.assertAlmostEqual(result["rows"][2]["threshold"], 0.03 * 14.7)
        self.assertAlmostEqual(result["rows"][3]["threshold"], 0.05 * np.linalg.norm(wrench[3:]))
        off = compare.compare_case(self.PLAN, "s2", wrench, wrench + [0, 0, 0, 0.03, 0, 0])
        self.assertEqual([row["passed"] for row in off["rows"]], [True, True, True, False, True, True])
        self.assertFalse(off["passed"])
        self.assertIsNone(compare.compare_case(self.PLAN, "s1_1", wrench, None)["passed"])
        # One step of the reading is within the smallest bound.
        middle = resultant(self.PLAN.case("s1_1").loads)
        self.assertTrue(compare.compare_case(self.PLAN, "s1_1", middle, middle + [0.2, 0, 0, 0.01, 0, 0])["passed"])
        centres = compare.compare_centres(self.PLAN, wrench)
        self.assertEqual([item["key"] for item in centres], ["sensor", "hole", "j4"])
        for item in centres:
            self.assertTrue(item["passed"])
            self.assertAlmostEqual(item["rows"][0]["measured"], 14.7)
            self.assertLess(max(abs(row["error"]) for row in item["rows"]), 1e-12)
        self.assertTrue(compare.judge_simulation(wrench, wrench + 1e-5)["passed"])
        self.assertFalse(compare.judge_simulation(wrench, wrench * 1.002)["passed"])


class CalibrationTest(unittest.TestCase):
    def test_schedule(self):
        steps = calibration.steps()
        self.assertEqual([sum(step.group == group for step in steps) for group in calibration.GROUPS], [5, 10, 12])
        self.assertLessEqual(max(step.grams for step in steps), presets.MAX_TOTAL_G)
        self.assertTrue(all(step.hole in presets.holes() for step in steps))
        self.assertEqual(calibration.missing_weights(presets.WEIGHTS_G), [])
        self.assertEqual(calibration.missing_weights((100, 200, 500, 1000)), [2000])
        self.assertEqual(calibration.stack(1500, presets.WEIGHTS_G), (1000, 500))
        self.assertEqual(calibration.stack(0, presets.WEIGHTS_G), ())

    def test_scale_factors_are_found(self):
        readings = calibration_readings(1.004, 0.991, hook_g=15.0)
        found = calibration.results(readings, 15.0, 9.8)
        for key, value in {"force_scale": 1.004, "force_linearity": 0, "mx_scale": 0.991, "my_scale": 0.991,
                           "repeatability": 0}.items():
            self.assertAlmostEqual(found[key], value, places=9)
        self.assertTrue(all(row["passed"] for row in calibration.findings(readings, 15.0, 9.8)))
        judged = calibration.judge(readings, {"force_scale": 1.004, "mx_scale": 0.98}, 15.0, 9.8)
        self.assertEqual(judged, {"force_scale": True, "mx_scale": False})
        # The hook forgotten: 15 g of 100 g to 2 kg shifts the line but bends nothing.
        self.assertNotAlmostEqual(calibration.results(readings, 0.0, 9.8)["force_scale"], 1.004, places=3)

    def test_a_reading_the_sensor_would_give(self):
        readings = {key: rounded(value) for key, value in calibration_readings(1.003, 1.003).items()}
        self.assertTrue(calibration.evaluate_check(readings, 0.0, 9.8).passed)
        self.assertAlmostEqual(calibration.results(readings, 0.0, 9.8)["force_scale"], 1.003, delta=0.003)

    def test_check_finds_a_plate_put_on_wrongly(self):
        good = calibration_readings()
        self.assertTrue(calibration.evaluate_check(good, 0.0, 9.8).passed)
        turned = dict(good)
        for index in range(1, calibration.CHECK_TIMES + 1):     # x and y of the plate taken for each other
            turned[f"check_{index}"] = ZERO + resultant([Load(0.5, 20, 40)])
        result = calibration.evaluate_check(turned, 0.0, 9.8)
        self.assertFalse(result.passed)
        self.assertAlmostEqual(result.point_error_mm, math.hypot(20, 20))
        del turned["check_3"]
        self.assertIsNone(calibration.evaluate_check(turned, 0.0, 9.8))

    def test_findings_name_what_is_wrong(self):
        base = calibration_readings()
        for changed, failed in (
                ({"force_7": base["force_7"] + [0, 0, 0.3, 0, 0, 0]}, "hysteresis"),
                ({"force_5": base["force_5"] + [0, 0, 0.5, 0, 0, 0]}, "force_linearity"),
                ({"force_6": base["force_6"] + [0.3, 0, 0, 0, 0, 0]}, "force_crosstalk"),
                ({"moment_1": base["moment_1"] + [0, 0, 0, 0, 0.05, 0]}, "my_residual"),
                ({"check_2": base["check_2"] + [0, 0, 0.2, 0, 0, 0]}, "repeatability")):
            rows = calibration.findings({**base, **changed}, 0.0, 9.8)
            with self.subTest(failed):
                self.assertIn(failed, [row["key"] for row in rows if not row["passed"]])
        self.assertIn("force_scale", [row["key"] for row in calibration.findings(calibration_readings(1.02, 1.02), 0.0, 9.8)
                                      if not row["passed"]])

    def test_zero_and_drift(self):
        self.assertTrue(all(row["passed"] for row in calibration.judge_zero([0.9, -0.9, 1.0, 0.05, 0, 0])))
        self.assertFalse(calibration.judge_zero([0, 0, 1.1, 0, 0, 0])[2]["passed"])
        self.assertTrue(calibration.judge_drift(ZERO, ZERO + [0.1, 0, 0, 0, 0.01, 0])["passed"])
        self.assertFalse(calibration.judge_drift(ZERO, ZERO + [0, 0, 0.2, 0, 0, 0])["passed"])


if __name__ == "__main__":
    unittest.main()
