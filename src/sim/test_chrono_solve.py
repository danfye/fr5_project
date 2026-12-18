import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from fr5lab.data import read_kinematics_csv
from fr5lab.experiments.kinematics.theory import joint_center_table
from fr5lab.trajectory import (JointTrajectory, load_angles, load_rates, save_angles, save_rates,
                               web_input_trajectory)

try:
    from chrono_solve import ChronoKinematics, main, solve_trajectory
except ImportError:
    ChronoKinematics = None

# Chrono's Newton solve and the 1 ms velocity difference against the analytic base-point method.
TOLERANCES = {
    "q_deg": 1e-9,
    "qd_deg_s": 1e-6,
    "centers_mm": 1e-3,
    "velocities_mm_s": 1e-3,
    "accelerations_mm_s2": 2e-3,
    "omegas_rad_s": 1e-8,
}


def smooth_trajectory(samples=60, rate=None, accel=None):
    """All six joints move with constant, different accelerations (deg/s, deg/s^2)."""
    t = np.arange(samples) * 0.008
    rate = np.degrees([0.12, -0.08, 0.07, 0.03, -0.05, 0.04]) if rate is None else np.asarray(rate, dtype=float)
    accel = np.degrees([0.03, -0.02, 0.01, 0.02, -0.01, 0.02]) if accel is None else np.asarray(accel, dtype=float)
    start = np.array([12, -25, 18, 5, 9, -3.0])
    return JointTrajectory(
        start + np.outer(t, rate) + 0.5 * np.outer(t * t, accel),
        np.tile(rate, (samples, 1)) + np.outer(t, accel),
        np.tile(accel, (samples, 1)),
    )


@unittest.skipUnless(ChronoKinematics, "Chrono Python binding unavailable")
class ChronoSolveTests(unittest.TestCase):
    def assert_matches_theory(self, trajectory, solved):
        theory = joint_center_table(trajectory)
        np.testing.assert_allclose(solved.time_s, theory.time_s, rtol=0, atol=1e-12)
        for field, tolerance in TOLERANCES.items():
            error = np.abs(getattr(solved, field) - getattr(theory, field)).max()
            self.assertLess(error, tolerance, field)

    def test_smooth_six_joint_motion_matches_base_point_theory(self):
        trajectory = smooth_trajectory()
        self.assert_matches_theory(trajectory, solve_trajectory(trajectory))

    def test_fast_motion_acceleration_stays_within_tolerance(self):
        # All joints up to the FR5's 180 deg/s at once: a two-point 1 ms difference was 6e-2 mm/s^2 off here.
        trajectory = smooth_trajectory(samples=20, rate=[150, -120, 100, 140, -130, 110],
                                       accel=[200, -150, 120, 180, -160, 100])
        self.assert_matches_theory(trajectory, solve_trajectory(trajectory))

    def test_scheme_one_ramp_cruise_and_stop_match_base_point_theory(self):
        # J2 at 3 deg/s with a 0.15 s ramp, stopping at 0.4 s: covers ramp, cruise and rest.
        trajectory = web_input_trajectory([0, -90, 90, 0, 20, 0], [0, 0.0523599, 0, 0, 0, 0],
                                          [0] * 6, [0.4] * 6, 0.5, 0.15)
        self.assert_matches_theory(trajectory, solve_trajectory(trajectory))

    def test_large_poses_are_reached_without_wrapping(self):
        poses = np.array([[170, -200, 150, -200, 170, 170], [-170, -250, -150, 80, -170, -170.0]])
        rates = np.array([[5, -5, 5, 5, -5, 5], [-20, 10, -15, 25, 30, -10.0]])
        trajectory = JointTrajectory(poses, rates, np.array([[3, -2, 1, 2, -1, 2], [0, 4, -3, 1, 2, -2.0]]))
        self.assert_matches_theory(trajectory, solve_trajectory(trajectory))

    def test_unconverged_assembly_raises(self):
        solver = ChronoKinematics()
        solver.model.system.SetMaxiter(1)  # one Newton step cannot reach a 29 deg turn
        with self.assertRaisesRegex(RuntimeError, "没有收敛"):
            solver.solve(0.0, [29, 0, 0, 0, 0, 0], np.zeros(6), np.zeros(6))

    def test_driven_model_cannot_be_placed_directly(self):
        with self.assertRaises(RuntimeError):
            ChronoKinematics().model.set_angles([10, 0, 0, 0, 0, 0])

    def test_cli_writes_base_frame_csv_with_accelerations(self):
        trajectory = smooth_trajectory(samples=12)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            save_angles(path / "trajectory.txt", trajectory.q_deg)
            save_rates(path / "trajectory_rates.csv", trajectory)
            with redirect_stdout(StringIO()):
                self.assertEqual(main(["--trajectory", str(path / "trajectory.txt"),
                                       "--rates", str(path / "trajectory_rates.csv")]), 0)
            header = (path / "chrono_joint_centers.csv").read_text(encoding="utf-8").splitlines()[0]
            self.assertEqual(len(header.split(",")), 109)
            solved = read_kinematics_csv(path / "chrono_joint_centers.csv")
            # The CLI solves the trajectory as written to the files (angles to 1e-6 deg).
            written = load_rates(path / "trajectory_rates.csv", load_angles(path / "trajectory.txt"))
        self.assertIsNotNone(solved.accelerations_mm_s2)
        self.assert_matches_theory(written, solved)


if __name__ == "__main__":
    unittest.main()
