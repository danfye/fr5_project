"""The range the desktop software may move the arm in: values, collisions, stored runs (guide §4.2)."""
from __future__ import annotations

import csv
import itertools
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/desk"))

from fr5desk.kinematics import collision_checker  # noqa: E402
from fr5lab.experiments.kinematics import presets  # noqa: E402
from fr5lab.trajectory import JOINT_LIMITS_DEG  # noqa: E402

RANDOM_POSES = 2000


def inside(pose, limits) -> bool:
    return all(low <= value <= high for value, (low, high) in zip(pose, limits))


def extreme_conditions():
    """Every allowed condition with the start angles and the amplitudes at their limits."""
    for name, base in presets.PRESETS.items():
        starts = itertools.product(*presets.start_range_deg(base))
        amplitudes = list(itertools.product(*(presets.amplitude_range_deg(joint) for joint in base.moving_joints)))
        for start, amplitude in itertools.product(starts, amplitudes):
            yield presets.condition(name, amplitude, base.duration_s, start)


class TravelRangeTest(unittest.TestCase):
    def test_values(self):
        self.assertEqual(presets.travel_range_deg(),
                         ((-3.9, 77.0), (-109.9, -49.0), (25.3, 96.2), (-78.1, -57.2), (-96.3, -75.4),
                          (-146.7, -125.8)))
        self.assertTrue(all(low <= a and b <= high
                            for (a, b), (low, high) in zip(presets.travel_range_deg(), JOINT_LIMITS_DEG)))

    def test_the_limits_shown_in_the_form_pass_the_check(self):
        for name, base in presets.PRESETS.items():
            limits = presets.start_range_deg(base)
            for start in ([low for low, _ in limits], [high for _, high in limits]):
                with self.subTest(preset=name, start=start):
                    check = next(item for item in presets.check(presets.condition(name, start_deg=start)).checks
                                 if item.name == "起始位形范围")
                    self.assertTrue(check.ok, check.message)

    def test_every_allowed_condition_starts_and_ends_inside(self):
        limits = presets.travel_range_deg(0.0)
        for item in extreme_conditions():
            self.assertTrue(inside(item.start_deg, limits) and inside(np.round(item.end_deg, 6), limits), item)

    def test_stored_real_runs_start_and_end_inside(self):
        limits = presets.travel_range_deg()
        runs = sorted((ROOT / "work/verified").glob("real_arm_*/**/actual_state_20004.csv"))
        self.assertGreater(len(runs), 10)
        for path in runs:
            with path.open(encoding="utf-8") as stream:
                rows = list(csv.DictReader(stream))
            for row in (rows[0], rows[-1]):
                pose = [float(row[f"q{joint}_deg"]) for joint in range(1, 7)]
                self.assertTrue(inside(pose, limits), f"{path.parent.name}: {pose}")


class CollisionFreeTest(unittest.TestCase):
    """Moving to the start pose has no collision check of its own, so the whole range must be free."""

    def test_corners_and_random_poses_are_free(self):
        checker = collision_checker()  # the one the condition page uses
        low, high = np.array(presets.travel_range_deg()).T
        random = np.random.default_rng(20261225)
        poses = [np.where(corner, high, low) for corner in itertools.product((False, True), repeat=6)]
        poses += list(low + random.random((RANDOM_POSES, 6)) * (high - low))
        for pose in poses:
            self.assertIsNone(checker.check([float(value) for value in pose]), pose)


if __name__ == "__main__":
    unittest.main()
