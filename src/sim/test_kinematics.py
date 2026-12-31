import math
import json
import unittest
from pathlib import Path

import numpy as np

from collision import CollisionChecker
from kinematics import ARM_ORIGIN, CAD_AXES, CAD_POINTS, axis_rotation, matrix_quaternion, obb_overlaps, poses, rotation_matrix


class KinematicsTests(unittest.TestCase):
    def test_quaternion_round_trip(self):
        for q in [(1, 0, 0, 0), (0.5, -0.5, 0.5, 0.5), (0.5, 0.5, 0.5, -0.5)]:
            matrix = rotation_matrix(q)
            x, y, z, w = matrix_quaternion(matrix)
            np.testing.assert_allclose(rotation_matrix((w, x, y, z)), matrix, atol=1e-12)

    def test_the_last_part_lies_along_j6_and_ends_at_the_flange(self):
        """The output of J6: a disc of 80 mm around the axis whose end face is the flange, 0.153 m from the J6 centre."""
        data = (Path(__file__).parent / "assets" / "child7.stl").read_bytes()
        facet = np.dtype([("normal", "<f4", 3), ("corners", "<f4", (3, 3)), ("extra", "<u2")])
        corners = np.frombuffer(data, facet, offset=84)["corners"].reshape(-1, 3) / 1000.0
        transform = poses([0] * 6)[6]
        placed = corners @ transform[:3, :3].T + transform[:3, 3]
        low, high = placed.min(axis=0), placed.max(axis=0)
        self.assertAlmostEqual(high[0], CAD_POINTS[5][0] + 0.153, delta=1e-4)
        self.assertAlmostEqual(high[0] - low[0], 0.0468, delta=2e-4)
        for across in (1, 2):
            self.assertAlmostEqual(low[across], CAD_POINTS[5][across] - 0.040, delta=5e-4)

    def test_joint_one_rotates_all_downstream_about_j1(self):
        baseline = poses([0] * 6)
        moved = poses([90, 0, 0, 0, 0, 0])
        np.testing.assert_allclose(moved[0], baseline[0], atol=1e-12)
        reference = baseline[1][:3, 3]
        expected = CAD_POINTS[0] + np.cross(CAD_AXES[0], reference - CAD_POINTS[0])
        expected += CAD_AXES[0] * np.dot(CAD_AXES[0], reference - CAD_POINTS[0])
        np.testing.assert_allclose(moved[1][:3, 3], expected, atol=1e-10)

    def test_ui_joint_three_sign(self):
        baseline = poses([0] * 6)
        moved = poses([0, 0, 90, 0, 0, 0])
        np.testing.assert_allclose(moved[2], baseline[2], atol=1e-12)
        reference = baseline[3][:3, 3]
        axis = -CAD_AXES[2]
        expected = CAD_POINTS[2] + np.cross(axis, reference - CAD_POINTS[2])
        expected += axis * np.dot(axis, reference - CAD_POINTS[2])
        np.testing.assert_allclose(moved[3][:3, 3], expected, atol=1e-10)

    def test_oriented_box_separation_and_clearance(self):
        axes = np.eye(3)
        first = (np.zeros(3), axes, np.ones(3))
        self.assertTrue(obb_overlaps(first, (np.array([1.99, 0, 0]), axes, np.ones(3))))
        self.assertFalse(obb_overlaps(first, (np.array([2.01, 0, 0]), axes, np.ones(3))))
        self.assertTrue(obb_overlaps(first, (np.array([2.01, 0, 0]), axes, np.ones(3)), 0.01))

    def test_the_corners_around_a_disc_do_not_count(self):
        """The last part turns with J6; the corners of its box must not seem to touch the forearm 37 mm away."""
        assets = Path(__file__).parent / "assets"
        checker = CollisionChecker(json.loads((assets / "geometry.json").read_text()), 0.0015)
        disc = checker.items[7]
        raw = (assets / "child7.stl").read_bytes()
        corners = np.frombuffer(raw[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))["v"].reshape(-1, 3) / 1000.0
        away = corners.astype(float) - disc["obb_center_m"]
        self.assertLessEqual(np.hypot(away[:, 0], away[:, 1]).max(), disc["disc_radius_m"] + 1e-6)
        leaning = [28.6, -54.2, 53.3, -81.3, -119.1]
        boxes = checker.boxes([*leaning, 15.6])
        self.assertTrue(obb_overlaps(boxes[4], boxes[7], 0.0015))
        for turn in range(-170, 171, 5):
            self.assertFalse(checker._touch(checker.boxes([*leaning, turn]), 4, 7), turn)
        self.assertTrue(checker._touch(checker.boxes([0.0, -54.0, 53.0, 85.0, -120.0, 15.6]), 4, 7))

    def test_cad_body_centers_match_previous_assembly(self):
        geometry = json.loads((Path(__file__).parent / "assets" / "geometry.json").read_text())
        centers = np.array([item["center_m"] for item in geometry["children"]])
        expected = np.array([
            [0.017313844, 0.664463423, 0.039519249],
            [0.021070381, 0.768307000, 0.039182424],
            [0.151624091, 0.773999947, 0.251701026],
            [0.023654230, 0.774001494, 0.652127181],
            [0.114109948, 0.770254226, 0.859201772],
            [0.122870150, 0.675700625, 0.859198490],
            [0.195617510, 0.672076667, 0.859148021],
        ])
        actual = np.array([t[:3, :3] @ c + t[:3, 3] for t, c in zip(poses([0] * 6), centers)])
        np.testing.assert_allclose(actual, expected, atol=5e-5)

    def test_each_joint_leaves_upstream_bodies_fixed(self):
        zero = poses([0] * 6)
        for index in range(6):
            angles = [0.0] * 6
            angles[index] = 5.0
            moved = poses(angles)
            for child in range(index + 1):
                np.testing.assert_allclose(moved[child], zero[child], atol=1e-12)
            self.assertFalse(np.allclose(moved[index + 1], zero[index + 1]))
            sign = -1 if index == 2 else 1
            rotation = axis_rotation(CAD_AXES[index], math.radians(5 * sign))
            pivot = CAD_POINTS[index]
            for child in range(index + 1, 7):
                expected = pivot + rotation @ (zero[child][:3, 3] - pivot)
                np.testing.assert_allclose(moved[child][:3, 3], expected, atol=1e-10)
                np.testing.assert_allclose(moved[child][:3, :3], rotation @ zero[child][:3, :3], atol=1e-10)


if __name__ == "__main__":
    unittest.main()
