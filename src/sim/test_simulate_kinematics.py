"""The simulation's joint-centre output in the Chrono frame.

The expected arrays were produced by the restored recursion (reported_kinematics.py and
the Chrono joint seeds) before it was replaced by fr5lab; the simulation must keep
writing the same values for the same motion.
"""

import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from fr5lab.data import read_kinematics_csv
from simulate import SampleLog, base_joint_kinematics, chrono_joint_kinematics, joint_values

ANGLES_DEG = [12, -25, 18, 5, 9, -3]
SPEEDS_RAD_S = [0.12, -0.08, 0.07, 0.03, -0.05, 0.04]
ACCELERATIONS_RAD_S2 = [0.03, -0.02, 0.01, 0.02, -0.01, 0.02]

POSITIONS = np.array([
    [17.017112000, 722.390424000, 39.200295000],
    [152.001480901, 722.390424000, 10.508481667],
    [232.085074273, 902.003185240, 387.272166319],
    [178.613675070, 950.141575885, 799.452351206],
    [278.384730345, 950.141575885, 778.245358742],
    [279.124843708, 848.203711529, 781.727318357],
])
VELOCITIES = np.array([
    [0.0, 0.0, 0.0],
    [-3.443017600, 0.000000000, -16.198124268],
    [38.781137128, 30.814464759, -39.863178790],
    [88.142673972, 34.735022058, -33.917475399],
    [85.597834877, 34.735022058, -45.890002032],
    [85.591788556, 34.663827085, -47.973021184],
])
ACCELERATIONS = np.array([
    [0.0, 0.0, 0.0],
    [-2.804529312, 0.000000000, -3.636368955],
    [2.712565031, 6.554094518, -16.672320243],
    [15.626714605, 10.469837978, -21.488765797],
    [13.553801635, 10.469837978, -24.176516764],
    [12.956756676, 10.475015637, -25.145624388],
])
OMEGAS = np.array([
    [0.000000000, 0.120000000, 0.000000000],
    [-0.078251808, 0.120000000, 0.016632935],
    [-0.009781476, 0.120000000, 0.002079117],
    [0.019562952, 0.120000000, -0.004158234],
    [0.019200151, 0.169969541, -0.005865077],
    [0.059144540, 0.170187921, -0.007962244],
])


class SimulationKinematicsTests(unittest.TestCase):
    def test_chrono_frame_output_unchanged(self):
        positions, velocities, accelerations, omegas = chrono_joint_kinematics(
            ANGLES_DEG, SPEEDS_RAD_S, ACCELERATIONS_RAD_S2)
        np.testing.assert_allclose(positions, POSITIONS, atol=1e-6)
        np.testing.assert_allclose(velocities, VELOCITIES, atol=1e-6)
        np.testing.assert_allclose(accelerations, ACCELERATIONS, atol=1e-6)
        np.testing.assert_allclose(omegas, OMEGAS, atol=1e-8)

    def test_sample_log_writes_base_frame_table_in_time_order(self):
        log = SampleLog()
        kinematics = base_joint_kinematics(ANGLES_DEG, SPEEDS_RAD_S, ACCELERATIONS_RAD_S2)
        log.add(0.1, ANGLES_DEG, SPEEDS_RAD_S, ACCELERATIONS_RAD_S2, kinematics)
        log.add(0.1, ANGLES_DEG, SPEEDS_RAD_S, ACCELERATIONS_RAD_S2, kinematics)  # repeated time: skipped
        log.add(0.2, ANGLES_DEG, SPEEDS_RAD_S, ACCELERATIONS_RAD_S2, kinematics)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "log.csv"
            log.write(path)
            table = read_kinematics_csv(path)
        np.testing.assert_allclose(table.time_s, [0.1, 0.2])
        np.testing.assert_allclose(table.qd_deg_s[1], np.degrees(SPEEDS_RAD_S), atol=1e-6)
        np.testing.assert_allclose(table.qdd_deg_s2[1], np.degrees(ACCELERATIONS_RAD_S2), atol=1e-6)
        for column, expected in zip((table.centers_mm, table.velocities_mm_s, table.accelerations_mm_s2,
                                     table.omegas_rad_s), kinematics):
            np.testing.assert_allclose(column[1], expected, atol=1e-6)

    def test_web_ramp_and_end(self):
        args = SimpleNamespace(initial_angles_deg=[0.0] * 6, joint_speeds=[0.2] + [0.0] * 5,
                               start_times=[1.0] * 6, end_times=[4.0] * 6, speed_ramp=0.5,
                               joint_limit_deg=90.0)
        for elapsed, angle_rad, speed in ((0.5, 0.0, 0.0), (1.5, 0.05, 0.2), (5.0, 0.55, 0.0)):
            angles, speeds, _ = joint_values(args, elapsed)
            self.assertAlmostEqual(angles[0], math.degrees(angle_rad))
            self.assertAlmostEqual(speeds[0], speed)


if __name__ == "__main__":
    unittest.main()
