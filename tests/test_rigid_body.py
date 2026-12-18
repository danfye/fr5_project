"""Base-point method (fr5lab.rigid_body) against forward-kinematics differences and hand results."""

import unittest

import numpy as np

from fr5lab.model import NUM_JOINTS, POINT_NAMES, Pose, forward_kinematics
from fr5lab.rigid_body import link_angular_velocities, point_motion, single_joint_terms

Q0_DEG = np.array([12.0, -55.0, 48.0, -70.0, -80.0, 30.0])
AMPLITUDE_DEG = np.array([20.0, -15.0, 25.0, 30.0, -18.0, 40.0])
FREQUENCY_RAD_S = np.array([0.9, 1.3, 0.7, 1.1, 1.7, 0.5])


def q_at(t):
    """A smooth motion of all six joints: angles (deg), rates (deg/s), accelerations (deg/s^2)."""
    phase = FREQUENCY_RAD_S * t
    return (
        Q0_DEG + AMPLITUDE_DEG * np.sin(phase),
        AMPLITUDE_DEG * FREQUENCY_RAD_S * np.cos(phase),
        -AMPLITUDE_DEG * FREQUENCY_RAD_S**2 * np.sin(phase),
    )


class RigidBodyTest(unittest.TestCase):
    def test_matches_forward_kinematics_differences(self):
        step = 1e-3
        for t in (0.3, 1.1, 2.4):
            q, qd, qdd = q_at(t)
            pose = forward_kinematics(q)
            for point in POINT_NAMES:
                before = forward_kinematics(q_at(t - step)[0]).point(point)
                after = forward_kinematics(q_at(t + step)[0]).point(point)
                motion = point_motion(pose, qd, qdd, point)
                with self.subTest(t=t, point=point):
                    np.testing.assert_allclose(motion.position, pose.point(point))
                    np.testing.assert_allclose(motion.velocity, (after - before) / (2 * step), atol=1e-3)
                    np.testing.assert_allclose(
                        motion.acceleration, (after - 2 * pose.point(point) + before) / step**2, atol=2e-2)

    def test_velocity_is_sum_of_joint_contributions(self):
        q, qd, qdd = q_at(0.7)
        motion = point_motion(forward_kinematics(q), qd, qdd, "J4")
        self.assertEqual(motion.velocity_terms.shape, (3, 3))
        np.testing.assert_allclose(motion.velocity_terms.sum(axis=0), motion.velocity)

    def test_multi_joint_bias_term(self):
        # Only J1 and J2 turn, at constant rates: J qdd = 0 and the whole acceleration is
        # Jdot qd, which holds the cross term between the two joints besides their normal terms.
        q = np.array([20.0, -60.0, 70.0, 0.0, 0.0, 0.0])
        qd = np.array([10.0, 15.0, 0.0, 0.0, 0.0, 0.0])
        pose = forward_kinematics(q)
        motion = point_motion(pose, qd, np.zeros(NUM_JOINTS), "J4")
        np.testing.assert_allclose(motion.tangential, 0.0, atol=1e-12)
        np.testing.assert_allclose(motion.acceleration, motion.bias)
        normals = sum(single_joint_terms(pose, index, qd[index], 0.0, "J4").normal for index in (0, 1))
        self.assertGreater(np.linalg.norm(motion.bias - normals), 1.0)

    def test_single_joint_tangential_and_normal(self):
        q = np.array([0.0, -75.0, 90.0, 0.0, 20.0, 0.0])
        qd = np.zeros(NUM_JOINTS)
        qdd = np.zeros(NUM_JOINTS)
        qd[1], qdd[1] = 3.0, 1.5
        pose = forward_kinematics(q)
        motion = point_motion(pose, qd, qdd, "J4")
        terms = single_joint_terms(pose, 1, qd[1], qdd[1], "J4")
        np.testing.assert_allclose(terms.tangential + terms.normal, motion.acceleration, atol=1e-12)
        rate = np.radians(qd[1])
        self.assertAlmostEqual(np.linalg.norm(terms.normal), rate**2 * terms.radius)
        self.assertAlmostEqual(np.linalg.norm(motion.velocity), rate * terms.radius)
        # The normal term points from J4 towards the J2 axis.
        self.assertLess(np.dot(terms.normal, pose.point("J4") - pose.centers[1]), 0.0)
        with self.assertRaises(ValueError):
            single_joint_terms(pose, 4, 1.0, 0.0, "J4")

    def test_hand_computed_two_axis_chain(self):
        # Axis 1 along z, axis 2 along x through the same origin, point 1000 mm up z:
        # v = 3 x_hat x (0, 0, 1000) = (0, -3000, 0);
        # a = Jdot qd = (12000, 0, -9000) mm/s^2 for rates 2 and 3 rad/s.
        centers = np.zeros((NUM_JOINTS, 3))
        centers[2:] = [0.0, 0.0, 1000.0]
        axes = np.tile([0.0, 0.0, 1.0], (NUM_JOINTS, 1))
        axes[1] = [1.0, 0.0, 0.0]
        pose = Pose(q_deg=np.zeros(NUM_JOINTS), centers=centers, axes=axes)
        qd = np.degrees([2.0, 3.0, 0.0, 0.0, 0.0, 0.0])
        motion = point_motion(pose, qd, np.zeros(NUM_JOINTS), "J3")
        np.testing.assert_allclose(motion.velocity, [0.0, -3000.0, 0.0], atol=1e-9)
        np.testing.assert_allclose(motion.acceleration, [12000.0, 0.0, -9000.0], atol=1e-9)
        np.testing.assert_allclose(link_angular_velocities(pose, qd)[1], [3.0, 0.0, 2.0])

    def test_fixed_points(self):
        q, qd, qdd = q_at(0.5)
        motion = point_motion(forward_kinematics(q), qd, qdd, "J1")
        np.testing.assert_allclose(motion.velocity, 0.0)
        np.testing.assert_allclose(motion.acceleration, 0.0)
        with self.assertRaises(ValueError):
            point_motion(forward_kinematics(q), qd, qdd, "J7")


class ModelPointsTest(unittest.TestCase):
    def test_flange_and_tcp_match_controller(self):
        # One frame of work/verified/real_arm_20261217/probe_v394_layout/state_20004.csv.
        pose = forward_kinematics([6.545240879058838, -59.43320846557617, 35.7434196472168,
                                   -67.67948150634766, -85.86804962158203, -136.238525390625])
        np.testing.assert_allclose(pose.point("flange"), [-665.3053588867188, -186.25375366210938,
                                                          579.372802734375], atol=0.01)
        np.testing.assert_allclose(pose.point("tcp"), [-668.3265991210938, -200.7713623046875,
                                                       384.5747985839844], atol=0.01)


if __name__ == "__main__":
    unittest.main()
