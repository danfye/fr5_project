import math
import json
import unittest
from pathlib import Path

import numpy as np

from kinematics import ARM_ORIGIN, CAD_AXES, CAD_POINTS, axis_rotation, matrix_quaternion, motion_angle, obb_overlaps, poses, rotation_matrix


class KinematicsTests(unittest.TestCase):
    def test_quaternion_round_trip(self):
        for q in [(1, 0, 0, 0), (0.5, -0.5, 0.5, 0.5), (0.5, 0.5, 0.5, -0.5)]:
            matrix = rotation_matrix(q)
            x, y, z, w = matrix_quaternion(matrix)
            np.testing.assert_allclose(rotation_matrix((w, x, y, z)), matrix, atol=1e-12)

    def test_zero_pose_mount_and_sensor(self):
        centers = np.zeros((7, 3))
        centers[6] = [-0.819947726, 0.050076667, 0.178600398]
        transforms = poses([0] * 6, centers)
        np.testing.assert_allclose(transforms[0][:3, 3], ARM_ORIGIN, atol=1e-12)
        original = rotation_matrix((math.sqrt(0.5), 0, math.sqrt(0.5), 0))
        expected_center = ARM_ORIGIN + original @ centers[6]
        np.testing.assert_allclose(
            transforms[6][:3, :3] @ centers[6] + transforms[6][:3, 3],
            expected_center,
            atol=1e-10,
        )
        np.testing.assert_allclose(
            transforms[6][:3, :3], rotation_matrix((0.5, 0.5, 0.5, -0.5)), atol=1e-12
        )

    def test_joint_one_rotates_all_downstream_about_j1(self):
        centers = np.zeros((7, 3))
        baseline = poses([0] * 6, centers)
        moved = poses([90, 0, 0, 0, 0, 0], centers)
        np.testing.assert_allclose(moved[0], baseline[0], atol=1e-12)
        reference = baseline[1][:3, 3]
        expected = CAD_POINTS[0] + np.cross(CAD_AXES[0], reference - CAD_POINTS[0])
        expected += CAD_AXES[0] * np.dot(CAD_AXES[0], reference - CAD_POINTS[0])
        np.testing.assert_allclose(moved[1][:3, 3], expected, atol=1e-10)

    def test_ui_joint_three_sign(self):
        centers = np.zeros((7, 3))
        baseline = poses([0] * 6, centers)
        moved = poses([0, 0, 90, 0, 0, 0], centers)
        np.testing.assert_allclose(moved[2], baseline[2], atol=1e-12)
        reference = baseline[3][:3, 3]
        axis = -CAD_AXES[2]
        expected = CAD_POINTS[2] + np.cross(axis, reference - CAD_POINTS[2])
        expected += axis * np.dot(axis, reference - CAD_POINTS[2])
        np.testing.assert_allclose(moved[3][:3, 3], expected, atol=1e-10)

    def test_angular_ramp_and_end(self):
        self.assertAlmostEqual(motion_angle(0.2, 1, 4, 0.5, 0.5), 0)
        self.assertAlmostEqual(motion_angle(0.2, 1, 4, 0.5, 1.5), 0.05)
        self.assertAlmostEqual(motion_angle(0.2, 1, 4, 0.5, 5), 0.55)

    def test_oriented_box_separation_and_clearance(self):
        axes = np.eye(3)
        first = (np.zeros(3), axes, np.ones(3))
        self.assertTrue(obb_overlaps(first, (np.array([1.99, 0, 0]), axes, np.ones(3))))
        self.assertFalse(obb_overlaps(first, (np.array([2.01, 0, 0]), axes, np.ones(3))))
        self.assertTrue(obb_overlaps(first, (np.array([2.01, 0, 0]), axes, np.ones(3)), 0.01))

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
        actual = np.array([t[:3, :3] @ c + t[:3, 3] for t, c in zip(poses([0] * 6, centers), centers)])
        np.testing.assert_allclose(actual, expected, atol=5e-5)

    def test_each_joint_leaves_upstream_bodies_fixed(self):
        centers = np.zeros((7, 3))
        zero = poses([0] * 6, centers)
        for index in range(6):
            angles = [0.0] * 6
            angles[index] = 5.0
            moved = poses(angles, centers)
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
