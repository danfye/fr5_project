import unittest
import os
import sys

import numpy as np

from reported_kinematics import recursive_motion


class ReportedMotionTests(unittest.TestCase):
    def test_rotating_point_velocity_and_acceleration(self):
        points = np.array([[0.0, 0.0, 0.0], [1000.0, 0.0, 0.0]])
        axes = np.array([[0.0, 0.0, 1.0], [0.0, 0.0, 1.0]])
        velocity, acceleration, omega = recursive_motion(points, axes, [2.0, 0.0], [3.0, 0.0])
        np.testing.assert_allclose(velocity[1], [0, 2000, 0], atol=1e-10)
        np.testing.assert_allclose(acceleration[1], [-4000, 3000, 0], atol=1e-10)
        np.testing.assert_allclose(omega[1], [0, 0, 2], atol=1e-10)

    def test_two_joint_angular_acceleration_includes_axis_rotation(self):
        points = np.array([[0, 0, 0], [0, 0, 0], [0, 0, 1000]], dtype=float)
        axes = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])
        velocity, acceleration, omega = recursive_motion(points, axes, [2.0, 3.0, 0], [0.0, 0.0, 0])
        np.testing.assert_allclose(velocity[2], [0, -3000, 0], atol=1e-10)
        np.testing.assert_allclose(acceleration[2], [12000, 0, -9000], atol=1e-10)
        np.testing.assert_allclose(omega[1], [3, 0, 2], atol=1e-10)

    @unittest.skipUnless(os.environ.get("FR5_KINEMATICS_PROJECT_ROOT"), "original center model unavailable")
    def test_calibrated_chain_against_position_differences(self):
        sys.path.insert(0, os.environ["FR5_KINEMATICS_PROJECT_ROOT"])
        from calculate_fr5_joint_centers_chrono_cad import apply_chrono_joint_pose, joint_axis_world

        angles = np.array([12, -25, 18, 5, 9, -3], dtype=float)
        speeds = np.array([0.12, -0.08, 0.07, 0.03, -0.05, 0.04])
        joint_accel = np.array([0.03, -0.02, 0.01, 0.02, -0.01, 0.02])
        seeds = apply_chrono_joint_pose(angles)
        points = np.array([seed.point_mm for seed in seeds])
        axes = np.array([joint_axis_world(seed) for seed in seeds])
        signs = np.array([1, 1, -1, 1, 1, 1])
        velocities, accelerations, _ = recursive_motion(points, axes, speeds * signs, joint_accel * signs)
        epsilon = 0.002
        def points_at(t):
            pose = angles + np.degrees(speeds * t + 0.5 * joint_accel * t * t)
            return np.array([seed.point_mm for seed in apply_chrono_joint_pose(pose)])
        before, after = points_at(-epsilon), points_at(epsilon)
        np.testing.assert_allclose(velocities, (after - before) / (2 * epsilon), atol=0.001)
        np.testing.assert_allclose(accelerations, (after - 2 * points + before) / epsilon**2, atol=0.003)


if __name__ == "__main__":
    unittest.main()
