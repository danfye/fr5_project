"""Experiment 3 for the software: a measured push from its readings, the library of simulated pushes, the values asked."""

import contextlib
import io
import json
import math
import struct
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

import numpy as np

import _support  # puts src on the path
from test_dynamics_sph import fake_run
from fr5lab import ft
from fr5lab.experiments.dynamics import arm_path, hand, handcalc, library, measured, run
from fr5lab.experiments.dynamics.presets import CASES
from fr5lab.trajectory import SAMPLE_PERIOD_S

PLACE = arm_path.DEFAULT_PLACE


def finished_run(folder, case, *forces):
    """The run of `fake_run` with three frames of the sand: before, during and after the push."""
    fake_run(folder, case, *forces)
    frame = folder / "out" / "frames" / "0001.bin"
    raw = frame.read_bytes()
    for number, (time, tip) in enumerate(((0.2, 0.0), (2.0, 0.05), (4.0, 0.1)), start=1):
        frame.with_name(f"{number:04d}.bin").write_bytes(raw[:4] + struct.pack("<3d", time, tip, -case.depth) + raw[28:])
    return folder


def wrench_of(case, horizontal, vertical, moment):
    """The wrench in S of a force against the push and one upwards (B: −x and z), and a moment −M about y_s."""
    force = arm_path.sensor_axes(case).T @ np.array([-horizontal, 0.0, vertical])
    return np.array([*force, 0.0, -moment, 0.0])


class Measured(unittest.TestCase):
    def test_forces_turn_with_the_plate(self):
        for name in ("d50_a90_v30", "d50_a60_v30"):
            wrench = wrench_of(CASES[name], 12.0, 3.0, 1.5)
            np.testing.assert_allclose(measured.push_forces(wrench, CASES[name].rake_deg), [12.0, 3.0, 1.5], atol=1e-12)

    def test_self_check_is_the_weight_in_the_hole(self):
        for name in ("d50_a90_v30", "d50_a60_v30"):
            axes = arm_path.sensor_axes(CASES[name])
            pull = axes.T @ np.array([0.0, 0.0, -ft.GRAVITY_M_S2])
            turned = np.cross([-0.005, 0.0, 0.120], pull)       # the back edge of the hole, the plate is 5 mm thick
            expected = measured.self_check(CASES[name].rake_deg, 1.0, 120.0)
            np.testing.assert_allclose([expected["Fx"], expected["Fz"], expected["My"]], [pull[0], pull[2], turned[1]], atol=1e-12)

    def push(self, name, force):
        """A push whose H is ``force(s)`` at the tip distance s, V a quarter of it, M a tenth, as the arm would record it."""
        case = CASES[name]
        motion = arm_path.push(case, PLACE)
        q, x, z = motion.trajectory.q_deg, motion.path.x, motion.path.z
        horizontal = np.where(z < -case.depth + 1e-6, force(x), 0.0)
        wrench = np.array([wrench_of(case, h, h / 4, h / 10) for h in horizontal])
        return case, np.arange(len(q)) * SAMPLE_PERIOD_S, q, wrench

    def test_curves_means_and_work_come_back(self):
        case, time, q, wrench = self.push("d50_a60_v30", lambda s: 10.0 + 100.0 * s)
        result = measured.evaluate(case, PLACE, time, q, wrench)
        for key, share in (("H", 1.0), ("V", 0.25), ("M", 0.1)):
            self.assertAlmostEqual(result.means[key], 14.0 * share, places=3)          # the value at 40 mm
            np.testing.assert_allclose(result.curves[key][20:-20], share * (10.0 + 100.0 * result.stroke[20:-20]), atol=5e-3)
        self.assertAlmostEqual(result.work, 1.5, places=3)
        self.assertAlmostEqual(result.depth, 0.050, places=5)
        self.assertAlmostEqual(result.speed, 0.030, places=4)
        # Leaving the sand, a leaning plate goes back along itself: that takes nothing from what an arm may swing back.
        with mock.patch.object(measured, "BACK_M", 5e-5):
            self.assertAlmostEqual(measured.evaluate(case, PLACE, time, q, wrench).work, 1.5, places=3)

    def test_a_push_that_stopped_or_went_back_is_refused(self):
        case, time, q, wrench = self.push("d30_a90_v30", lambda s: 5.0 + 0.0 * s)
        x = arm_path.tips(case, PLACE, q)
        middle = int(np.argmax(x[:, 0] > 0.05))
        with self.assertRaisesRegex(ValueError, "全程"):
            measured.evaluate(case, PLACE, time[:middle], q[:middle], wrench[:middle])
        back = np.concatenate([np.arange(middle), np.arange(middle, middle - 100, -1), np.arange(middle - 100, len(q))])
        with self.assertRaisesRegex(ValueError, "完整"):
            measured.evaluate(case, PLACE, np.arange(len(back)) * SAMPLE_PERIOD_S, q[back], wrench[back])

    def test_spread_is_half_the_range(self):
        self.assertEqual(measured.spread((9.0, 10.0, 12.0)), (31.0 / 3.0, 1.5))


class Asked(unittest.TestCase):
    CASE = CASES["d50_a60_v30"]

    def test_the_example_of_the_manual_is_not_asked(self):
        shallow, example, other = CASES["d30_a90_v30"], CASES["d50_a90_v30"], CASES["d50_a90_v10"]
        self.assertEqual(handcalc.asked_case((example, shallow)), shallow)
        self.assertEqual(handcalc.asked_case((shallow, example)), shallow)
        dry = [case.with_sand(friction_deg=33.0) for case in (example, other)]
        self.assertEqual(handcalc.asked_case(dry), CASES["d50_a60_v30"].with_sand(friction_deg=33.0))

    def test_limits(self):
        answers = handcalc.answers(self.CASE)
        self.assertEqual(set(answers), {item.key for item in handcalc.ITEMS})
        for item in handcalc.ITEMS:
            self.assertEqual(len(answers[item.key]), item.size)
        close = {key: [1.019 * values[0], *(values[1:] + 1.9)] for key, values in answers.items()}
        self.assertTrue(all(judgement.passed for judgement in handcalc.judge(self.CASE, close)))
        far = {key: [1.021 * values[0], *values[1:]] for key, values in answers.items() if key != "vertical"}
        self.assertFalse(any(judgement.passed for judgement in handcalc.judge(self.CASE, far)))
        (turned,) = handcalc.judge(self.CASE, {"loaded": [answers["loaded"][0], answers["loaded"][1] + 2.1]})
        self.assertFalse(turned.passed)
        with self.assertRaises(ValueError):
            handcalc.judge(self.CASE, {"nothing": [1.0]})

    def test_everything_can_be_stored(self):
        judged = handcalc.judge(self.CASE, {key: values.tolist() for key, values in handcalc.answers(self.CASE).items()})
        json.dumps([judgement.__dict__ for judgement in judged])
        json.dumps(handcalc.given(self.CASE))

    def test_curves_pass_through_the_values_asked(self):
        for case in CASES.values():
            result, curves = hand.solve(case), hand.curves(case, (0.0, 0.040, 0.050, 0.100))
            np.testing.assert_allclose(curves["H"][[0, 2, 3]], result.work_forces)
            self.assertAlmostEqual(curves["H"][1], result.horizontal)
            self.assertAlmostEqual(curves["V"][1], result.vertical)
            self.assertAlmostEqual(curves["M"][1], result.moment)

    def test_inertia_force_is_that_of_the_start(self):
        case = self.CASE
        self.assertAlmostEqual(hand.inertia_force(case), case.plate.mass * math.pi * 0.030 / 2 / 0.5)


class LibraryOfPushes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.library = self.root / "library"

    def add(self, name, force=12.0):
        case = CASES[name]
        run_folder = finished_run(self.root / name, case, force, 3.0, 0.02)
        return library.add(self.library, run_folder, case, "2026-12-30")

    def test_what_is_put_in_comes_out(self):
        self.add("d50_a90_v30")
        self.add("d30_a60_v30", 4.0)
        found = library.load(self.library)
        self.assertEqual(found.names, ("d30_a60_v30", "d50_a90_v30"))
        self.assertEqual(len(library.missing(found)), 6)
        push = found.push("d50_a90_v30")
        self.assertAlmostEqual(push.means["H"], 12.0, places=3)
        self.assertAlmostEqual(push.means["V"], 3.0, places=3)
        self.assertAlmostEqual(push.work, 1.2, delta=0.02)
        self.assertEqual((push.stroke_mm[0], push.stroke_mm[-1]), (0.0, 100.0))
        np.testing.assert_allclose(push.curves["H"][20:-20], 12.0, atol=0.01)
        with self.assertRaisesRegex(ValueError, "还没有"):
            found.push("d50_a90_v10")

    def test_sand_can_be_missing_or_cut_short(self):
        self.add("d50_a90_v30")
        sand = library.load(self.library).push("d50_a90_v30").sand_file
        self.assertEqual(sand.path.stat().st_size, 8 * sand.count * len(sand.strokes_mm))
        sand.path.write_bytes(sand.path.read_bytes()[:-8])
        self.assertIsNone(library.load(self.library).push("d50_a90_v30").sand_file)
        sand.path.unlink()
        self.assertIsNone(library.load(self.library).push("d50_a90_v30").sand_file)

    def test_it_knows_the_sand_it_was_made_with(self):
        self.add("d50_a90_v30")
        found = library.load(self.library)
        self.assertTrue(found.fits(CASES["d50_a90_v30"].sand))
        self.assertFalse(found.fits(replace(CASES["d50_a90_v30"].sand, friction_deg=33.0)))

    def test_no_library(self):
        with self.assertRaisesRegex(ValueError, "没有找到"):
            library.load(self.library)

    def test_command(self):
        folder = finished_run(self.root / "a", CASES["d30_a90_v30"], 5.0, 1.0, 0.01)
        with contextlib.redirect_stdout(io.StringIO()):
            run.main(["library", "--run", f"d30_a90_v30={folder}", "--library-dir", str(self.library)])
        self.assertEqual(library.load(self.library).names, ("d30_a90_v30",))


if __name__ == "__main__":
    unittest.main()
