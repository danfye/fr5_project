"""Experiment 3 on the arm: inverse kinematics, the way through the sand as joint angles, and back out of it."""

import math
import unittest

import numpy as np

import _support  # puts src on the path
from fr5lab import ft, ik
from fr5lab.experiments.dynamics import arm_path, motion
from fr5lab.experiments.dynamics.presets import CASES
from fr5lab.experiments.statics.presets import MEASURE_POSE_DEG
from fr5lab.model import forward_kinematics
from fr5lab.trajectory import SAMPLE_PERIOD_S, servo_step_peaks

PLACE = arm_path.DEFAULT_PLACE


class InverseKinematics(unittest.TestCase):
    def test_flange_agrees_with_the_model(self):
        poses = np.array([MEASURE_POSE_DEG, (30.0, -80.0, 100.0, -110.0, -60.0, 20.0)])
        points, axes, _ = ik.flange(poses)
        for q, point, frame in zip(poses, points, axes):
            np.testing.assert_allclose(point, forward_kinematics(q).point("flange"), atol=1e-9)
            np.testing.assert_allclose(frame, ft.flange_rotation(q), atol=1e-12)

    def test_solve_returns_to_a_pose_from_a_start_nearby(self):
        q = np.array(MEASURE_POSE_DEG)
        points, axes, _ = ik.flange(q)
        np.testing.assert_allclose(ik.solve(points[0], axes[0], q + [8, -6, 5, -4, 7, 9]), q, atol=1e-6)

    def test_out_of_reach_is_refused(self):
        with self.assertRaisesRegex(ValueError, "到不了"):
            ik.solve((2000.0, 0.0, 200.0), np.eye(3), MEASURE_POSE_DEG)

    def test_rates_are_the_change_of_the_angles(self):
        points, axes, _ = ik.flange(np.array(MEASURE_POSE_DEG))
        time = np.arange(200) * SAMPLE_PERIOD_S
        path = points[0] + np.outer(np.sin(time), [40.0, -30.0, 20.0])
        q = ik.follow(path, axes[0], MEASURE_POSE_DEG)
        rates = ik.joint_rates(q, np.outer(np.cos(time), [40.0, -30.0, 20.0]))
        np.testing.assert_allclose(np.gradient(q, SAMPLE_PERIOD_S, axis=0)[1:-1], rates[1:-1], atol=2e-3)


class Push(unittest.TestCase):
    def test_every_case_follows_its_path_within_the_limits(self):
        for name, case in CASES.items():
            with self.subTest(name):
                push = arm_path.push(case, PLACE)
                q, path = push.trajectory.q_deg, push.path
                wanted = np.column_stack([path.x, np.zeros(len(path.x)), path.z])
                np.testing.assert_allclose(arm_path.tips(case, PLACE, q), wanted, atol=1e-8)
                self.assertLess(max(arm_path.lean_error_deg(case, PLACE, row) for row in q[::200]), 1e-4)
                self.assertGreater(ik.reach_deg(q), 30.0)
                rate, accel = servo_step_peaks(q)
                self.assertLess(rate, 10.0)
                self.assertLess(accel, 30.0)
                np.testing.assert_allclose(np.gradient(q, SAMPLE_PERIOD_S, axis=0)[2:-2],
                                           push.trajectory.qd_deg_s[2:-2], atol=5e-3)

    def test_plate_stands_as_the_case_says(self):
        for name, height in (("d50_a90_v30", 160.0), ("d50_a60_v30", 160.0 * math.sin(math.radians(60)))):
            case = CASES[name]
            pose = arm_path.start_pose(case, PLACE)
            sensor = ft.sensor_rotation(pose, PLACE.psi0_deg)
            ahead, side, up = PLACE.axes.T
            self.assertAlmostEqual(float(sensor[:, 1] @ side), -1.0, places=9)      # y_s = −y_B
            self.assertGreater(float(sensor[:, 0] @ ahead), 0.8)                    # the face looks where it is pushed
            origin = PLACE.to_box(forward_kinematics(pose).point("flange") + PLACE.thickness_mm * sensor[:, 2])
            tip = arm_path.tips(case, PLACE, pose)[0]
            self.assertAlmostEqual((origin - tip)[2] * 1e3, height, places=6)
            np.testing.assert_allclose((origin - tip)[[0, 2]], case.sensor_offset, atol=1e-9)

    def test_plate_never_touches_the_wall_behind(self):
        for case in CASES.values():
            path = motion.arm_tip_path(case)
            low = path.z < case.box.height - case.box.sand_depth
            self.assertGreater(path.x[low].min(), -case.box.start + 0.01)
            self.assertLess(path.x.max(), case.box.length - case.box.start - 0.2)

    def test_a_place_out_of_reach_is_refused(self):
        with self.assertRaises(ValueError):
            arm_path.push(CASES["d50_a90_v30"], arm_path.Place((-1500.0, 0.0, 130.0), 90.0, 0.0))


class Lift(unittest.TestCase):
    def test_out_of_the_sand_from_the_middle_of_a_push(self):
        for name in ("d50_a90_v30", "d50_a60_v10"):
            case = CASES[name]
            push = arm_path.push(case, PLACE)
            row = int(np.argmax(push.path.x > 0.045))
            stopped = push.trajectory.q_deg[row] + [0.004, -0.003, 0.002, 0.003, -0.002, 0.004]
            lift = arm_path.lift(case, PLACE, stopped)
            q = lift.trajectory.q_deg
            np.testing.assert_allclose(q[0], stopped, atol=1e-6)
            np.testing.assert_allclose(lift.trajectory.qd_deg_s[[0, -1]], 0.0, atol=1e-9)
            tips = arm_path.tips(case, PLACE, q)
            self.assertAlmostEqual(float(tips[-1, 2]), motion.start_height(case), delta=1e-4)
            moved = tips - tips[0]
            along = moved @ arm_path.up_the_plate(case)
            off = moved - np.outer(along, arm_path.up_the_plate(case))
            self.assertLess(np.linalg.norm(off, axis=1).max(), 2e-5)        # m; it does not push sand aside
            self.assertTrue((np.diff(along) >= -1e-12).all())

    def test_nothing_to_lift_above_the_box(self):
        case = CASES["d30_a90_v30"]
        with self.assertRaisesRegex(ValueError, "上方"):
            arm_path.lift(case, PLACE, arm_path.start_pose(case, PLACE))


if __name__ == "__main__":
    unittest.main()
