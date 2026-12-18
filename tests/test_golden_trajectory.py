"""Golden values of the 8 ms web-input joint trajectory (build_fr5_web_input_trajectory).

Each joint starts at its start time, ramps its speed with the quartic ramp, cruises and
holds its angle after its end time; rows are joint angles in degrees every 8 ms.
"""

import unittest

from _support import SCHEME1_INITIAL, SCHEME1_SPEEDS_RAD_S, add_kinematics_path

add_kinematics_path()
import run_fr5_web_input_kinematics_experiment_sync_ready as web_input  # noqa: E402

SCHEME1_ROWS = {
    0: [0.0, -90.0, 90.0, 0.0, 20.0, 0.0],
    1: [0.0, -89.999933554, 90.0, 0.0, 20.0, 0.0],
    10: [0.0, -89.949937756, 90.0, 0.0, 20.0, 0.0],
    18: [0.0, -89.792971687, 90.0, 0.0, 20.0, 0.0],
    19: [0.0, -89.768999901, 90.0, 0.0, 20.0, 0.0],
    625: [0.0, -75.224993668, 90.0, 0.0, 20.0, 0.0],
    1250: [0.0, -60.224987239, 90.0, 0.0, 20.0, 0.0],
    1375: [0.0, -60.224987239, 90.0, 0.0, 20.0, 0.0],
}

MIXED_INPUT = dict(initial=[10, -60, 40, -70, -80, 30], speeds=[0.1, -0.05, 0.08, 0.2, -0.1, 0.3],
                   starts=[0, 0.5, 1, 0, 2, 0], ends=[2, 3, 3, 1.5, 4, 5], duration=5, speed_ramp=0.2,
                   joint_limit_deg=90)
MIXED_ROWS = {
    0: [10.0, -60.0, 40.0, -70.0, -80.0, 30.0],
    50: [11.718873385, -60.0, 40.0, -66.562253229, -80.0, 35.156620156],
    200: [18.594366927, -62.864788976, 42.291831181, -53.957181736, -80.0, 55.783100781],
    400: [20.886198107, -66.875493542, 48.708958486, -53.957181736, -86.302535746, 83.285074947],
    625: [20.886198107, -66.875493542, 48.708958486, -53.957181736, -90.886198107, 114.224795884],
}


class GoldenTrajectoryTest(unittest.TestCase):
    def assert_rows(self, trajectory, expected_rows):
        for index, expected in expected_rows.items():
            for joint, (got, want) in enumerate(zip(trajectory[index], expected), start=1):
                with self.subTest(row=index, joint=joint):
                    self.assertAlmostEqual(got, want, delta=1e-8)

    def test_scheme1(self):
        trajectory = web_input.build_fr5_web_input_trajectory(
            SCHEME1_INITIAL, SCHEME1_SPEEDS_RAD_S, [0] * 6, [0, 10, 0, 0, 0, 0], 11, 0.15, 180)
        self.assertEqual(len(trajectory), 1376)
        self.assert_rows(trajectory, SCHEME1_ROWS)

    def test_staggered_multi_joint(self):
        args = MIXED_INPUT
        trajectory = web_input.build_fr5_web_input_trajectory(
            args["initial"], args["speeds"], args["starts"], args["ends"], args["duration"],
            args["speed_ramp"], args["joint_limit_deg"])
        self.assertEqual(len(trajectory), 626)
        self.assert_rows(trajectory, MIXED_ROWS)

    def test_rejects_invalid_timing(self):
        speeds = [0.0] * 6
        with self.assertRaises(ValueError):
            web_input.validate_web_inputs(SCHEME1_INITIAL, speeds, [0] * 6, [0, 12, 0, 0, 0, 0], 11, 0.15, 180)
        with self.assertRaises(ValueError):
            web_input.validate_web_inputs(SCHEME1_INITIAL, speeds, [0, 2, 0, 0, 0, 0], [0, 1, 0, 0, 0, 0], 11,
                                          0.15, 180)
        with self.assertRaises(ValueError):
            web_input.validate_web_inputs(SCHEME1_INITIAL, speeds, [0] * 6, [0] * 6, 0, 0.15, 180)


if __name__ == "__main__":
    unittest.main()
