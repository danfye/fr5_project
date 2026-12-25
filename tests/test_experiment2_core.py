"""Experiment-2 core used by the desktop software: tolerances, presets, frames and hand calculation."""

import sys
import unittest

import numpy as np

from _support import REPO_ROOT
from fr5lab import frames, tolerance
from fr5lab.experiments.kinematics import handcalc, presets
from fr5lab.model import ZERO_AXES, forward_kinematics
from fr5lab.rigid_body import single_joint_terms

sys.path.insert(0, str(REPO_ROOT / "src" / "sim"))
import kinematics as sim_kinematics  # noqa: E402  (src/sim CAD constants)


class ToleranceTest(unittest.TestCase):
    def test_position_uses_the_largest_error(self):
        passed = tolerance.judge_measured("position", np.array([0.1, 0.49, 0.2]), 150.0)
        failed = tolerance.judge_measured("position", np.array([0.1, 0.51]), 150.0)
        self.assertTrue(passed.passed)
        self.assertEqual((passed.statistic, passed.unit, passed.threshold), ("max", "mm", 0.5))
        self.assertFalse(failed.passed)

    def test_velocity_and_acceleration_use_rms_over_peak(self):
        velocity = tolerance.judge_measured("velocity", np.full(10, 7.0), 151.3)   # 4.6 %
        acceleration = tolerance.judge_measured("acceleration", np.full(10, 25.0), 237.8)  # 10.5 %
        self.assertTrue(velocity.passed)
        self.assertAlmostEqual(velocity.value, 100 * 7.0 / 151.3)
        self.assertEqual(velocity.threshold, 5.0)
        self.assertFalse(acceleration.passed)
        self.assertEqual(acceleration.unit, "%")

    def test_thresholds_in_quantity_units(self):
        self.assertEqual(tolerance.measured_threshold("position", 151.0).value, 0.5)
        self.assertAlmostEqual(tolerance.measured_threshold("velocity", 151.3).value, 7.565)
        self.assertAlmostEqual(tolerance.measured_threshold("acceleration", 237.8).value, 23.78)
        self.assertAlmostEqual(tolerance.simulation_threshold("velocity", 151.3).value, 0.1513)

    def test_simulation_lag_and_nan(self):
        self.assertTrue(tolerance.judge_simulation("acceleration", np.array([1e-4, 5e-5]), 237.8).passed)
        self.assertFalse(tolerance.judge_simulation("acceleration", np.array([0.3]), 237.8).passed)
        self.assertTrue(tolerance.judge_lag(0.072).passed)
        self.assertFalse(tolerance.judge_lag(0.2).passed)
        self.assertFalse(tolerance.judge_lag(None).passed)
        self.assertFalse(tolerance.judge_measured("velocity", np.array([np.nan]), 151.3).passed)

    def test_handcalc_relative_to_the_vector_norm_with_floor(self):
        self.assertTrue(tolerance.judge_handcalc("v", "v", [100.0, 1.9, 0.0], [100.0, 0.0, 0.0], "mm/s").passed)
        self.assertFalse(tolerance.judge_handcalc("v", "v", [100.0, 2.1, 0.0], [100.0, 0.0, 0.0], "mm/s").passed)
        # A nearly zero magnitude is judged against the 1 mm/s² floor, not against itself.
        self.assertTrue(tolerance.judge_handcalc("t", "t", [0.015], [0.0], "mm/s²").passed)
        self.assertFalse(tolerance.judge_handcalc("t", "t", [1.0, 2.0], [1.0, 2.0, 3.0], "mm").passed)
        self.assertFalse(tolerance.judge_handcalc("t", "t", [np.nan], [1.0], "mm").passed)


class PresetTest(unittest.TestCase):
    def test_defaults_pass_every_check(self):
        for key in presets.PRESETS:
            planned = presets.check(presets.condition(key))
            self.assertTrue(planned.ok, [c.message for c in planned.checks if not c.ok])
            self.assertTrue(all(check.ok for check in planned.checks))

    def test_condition_b_moves_j2_and_j3_together(self):
        item = presets.condition("B")
        self.assertEqual(item.delta_deg, (0.0, -15.0, 15.0, 0.0, 0.0, 0.0))
        self.assertEqual(item.duration_s, 2.0)            # 3 s left the measured acceleration in the noise (2026-12-20)
        self.assertEqual(item.start_deg, presets.START_DEG)

    def test_amplitude_keeps_direction_and_fingerprint_follows_parameters(self):
        item = presets.condition("B", amplitudes_deg=[20, 10])
        self.assertEqual(item.delta_deg[1:3], (-20.0, 10.0))
        self.assertEqual(presets.condition("A").fingerprint, presets.condition("A").fingerprint)
        self.assertEqual(len(presets.condition("A").fingerprint), 12)
        self.assertNotEqual(presets.condition("A").fingerprint, presets.condition("A", duration_s=2.5).fingerprint)
        self.assertNotEqual(presets.condition("A").fingerprint, presets.condition("B").fingerprint)
        with self.assertRaises(ValueError):
            presets.condition("A", amplitudes_deg=[10, 10])
        with self.assertRaises(ValueError):
            presets.condition("C")

    def test_too_fast_or_outside_limits_is_blocked(self):
        fast = presets.check(presets.condition("A", amplitudes_deg=[30], duration_s=0.5))
        self.assertFalse(fast.ok)
        self.assertIn("伺服步进", [check.name for check in fast.checks if not check.ok])
        self.assertIn("请加长时长或减小转角", fast.checks[-1].message)
        start = list(presets.START_DEG)
        start[0] = 170.0
        outside = presets.check(presets.condition("A", start_deg=start))
        self.assertFalse(outside.ok)
        self.assertIn("软限位", [check.name for check in outside.checks if not check.ok])
        self.assertIn("J1 终止角度 185°，机械臂只能到", outside.checks[-1].message)
        self.assertEqual(presets.check(presets.condition("A", duration_s=0)).checks[-1].message, "时长必须大于 0")

    def test_ranges_are_hints_only(self):
        planned = presets.check(presets.condition("A", amplitudes_deg=[3.0]))
        self.assertTrue(planned.ok)
        self.assertEqual([c.message for c in planned.checks if not c.ok], ["J1 转角 3°，建议 5°～30°"])
        start = [value + 25 * (joint == 1) for joint, value in enumerate(presets.START_DEG)]
        planned = presets.check(presets.condition("B", amplitudes_deg=[40.0, 15.0], duration_s=8.0, start_deg=start))
        self.assertEqual([c.message for c in planned.checks if not c.ok],
                         ["J2 转角 40°，建议 5°～30°", "时长 8 s，建议 1.5～6 s", "J2 起始角度 −34.43°，建议 −79.4°～−39.5°"])


class FramesTest(unittest.TestCase):
    def test_origin_matches_the_cad_model(self):
        np.testing.assert_array_equal(frames.ARM_ORIGIN_M, sim_kinematics.ARM_ORIGIN)

    def test_round_trip(self):
        points = np.array([[100.0, -200.0, 300.0], [-820.0, -102.0, 50.0]])
        np.testing.assert_allclose(frames.cad_point_to_base(frames.base_point_to_cad(points)), points, atol=1e-9)
        vector = np.array([1.0, 2.0, 3.0])
        np.testing.assert_allclose(frames.cad_vector_to_base(frames.base_vector_to_cad(vector)), vector)

    def test_joint_centres_lie_on_the_cad_joint_axes(self):
        pose = forward_kinematics([0.0] * 6)
        for index in range(6):
            offset = frames.base_point_to_cad(pose.centers[index]) - sim_kinematics.CAD_POINTS[index]
            self.assertLess(np.linalg.norm(np.cross(offset, sim_kinematics.CAD_AXES[index])), 1e-6, index)
            axis = frames.base_vector_to_cad(ZERO_AXES[index])
            self.assertAlmostEqual(abs(float(axis @ sim_kinematics.CAD_AXES[index])), 1.0)


class HandcalcTest(unittest.TestCase):
    def test_instant_is_per_group_and_avoids_rest_and_middle(self):
        trajectory = presets.condition("A").trajectory()
        indices = {handcalc.instant_index(trajectory, f"G{n}") for n in range(40)}
        self.assertGreater(len(indices), 2)
        last = len(trajectory.q_deg) - 1
        for index in indices:
            self.assertTrue(0.2 * last < index < 0.8 * last)
            self.assertFalse(0.45 * last < index < 0.55 * last)
        self.assertEqual(handcalc.instant_index(trajectory, "G7"), handcalc.instant_index(trajectory, "G7"))

    def test_items_of_a_and_b(self):
        a = presets.condition("A").trajectory()
        b = presets.condition("B").trajectory()
        keys_a = [item.key for item in handcalc.question(a, "G1").items]
        keys_b = [item.key for item in handcalc.question(b, "G1").items]
        self.assertEqual(keys_a, ["position", "velocity_J1", "velocity", "tangential_J1", "normal_J1", "acceleration"])
        self.assertIn("velocity_J2", keys_b)
        self.assertIn("normal_J3", keys_b)
        self.assertNotIn("velocity_J1", keys_b)

    def test_theory_answers_pass_and_off_answers_fail(self):
        trajectory = presets.condition("B").trajectory()
        index = handcalc.instant_index(trajectory, "G3")
        expected = handcalc.answers(trajectory, index)
        np.testing.assert_allclose(expected["position"], forward_kinematics(trajectory.q_deg[index]).centers[3])
        np.testing.assert_allclose(expected["velocity_J2"] + expected["velocity_J3"], expected["velocity"], atol=1e-9)
        results = handcalc.judge(trajectory, index, {key: value.tolist() for key, value in expected.items()})
        self.assertTrue(all(result.passed for result in results))
        wrong = handcalc.judge(trajectory, index, {"velocity": (expected["velocity"] * 1.05).tolist()})
        self.assertFalse(wrong[0].passed)
        with self.assertRaises(ValueError):
            handcalc.judge(trajectory, index, {"velocity_J1": [0, 0, 0]})

    def test_coupled_acceleration_is_not_the_sum_of_single_joint_terms(self):
        trajectory = presets.condition("B").trajectory()
        index = handcalc.instant_index(trajectory, "G2")
        pose = forward_kinematics(trajectory.q_deg[index])
        singles = sum(
            single_joint_terms(pose, j, trajectory.qd_deg_s[index][j], trajectory.qdd_deg_s2[index][j]).tangential
            + single_joint_terms(pose, j, trajectory.qd_deg_s[index][j], trajectory.qdd_deg_s2[index][j]).normal
            for j in (1, 2))
        coupling = np.linalg.norm(handcalc.answers(trajectory, index)["acceleration"] - singles)
        self.assertGreater(coupling, 1.0)


if __name__ == "__main__":
    unittest.main()
