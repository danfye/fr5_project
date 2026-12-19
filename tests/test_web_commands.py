"""Commands the 8094 page builds for its jobs (no server, no subprocess)."""

import sys
import unittest
from unittest import mock

from _support import REPO_ROOT, SCHEME1_INITIAL, SCHEME1_SPEEDS_RAD_S

sys.path.insert(0, str(REPO_ROOT / "src" / "web"))
from fr5web import config, kinematics, simulation  # noqa: E402

THEORY = {"initial": SCHEME1_INITIAL, "speeds": SCHEME1_SPEEDS_RAD_S, "starts": [0] * 6,
          "ends": [0, 1, 0, 0, 0, 0], "mode": "theory-only", "experimentName": "unit"}


class KinematicsCommandTest(unittest.TestCase):
    def test_theory_command_runs_web_input_and_passes_the_chrono_option(self):
        command, prefix = kinematics.build_kinematics_command(dict(THEORY, chrono=True), "0123456789abcdef" * 2)
        self.assertEqual(command[1:3], ["-m", "fr5lab.experiments.kinematics.web_input"])
        self.assertIn("--chrono", command)
        self.assertNotIn("--yes-run", command)
        self.assertTrue(prefix.endswith("_01234567"))
        plain, _ = kinematics.build_kinematics_command(THEORY, "f" * 32)
        self.assertNotIn("--chrono", plain)

    def test_full_mode_needs_the_server_switch_and_the_confirmation(self):
        full = dict(THEORY, mode="full", confirmRealRobot=True)
        with mock.patch.object(kinematics, "REAL_ROBOT_ENABLED", False):
            with self.assertRaisesRegex(ValueError, "FR5_ENABLE_REAL_ROBOT"):
                kinematics.build_kinematics_command(full, "f" * 32)
        with mock.patch.object(kinematics, "REAL_ROBOT_ENABLED", True):
            command, _ = kinematics.build_kinematics_command(full, "f" * 32)
            self.assertIn("--yes-run", command)
            with self.assertRaisesRegex(ValueError, "confirmRealRobot"):
                kinematics.build_kinematics_command(dict(full, confirmRealRobot=False), "f" * 32)
            with self.assertRaisesRegex(ValueError, "只用于理论计算"):
                kinematics.build_kinematics_command(dict(full, chrono=True), "f" * 32)

    def test_simulation_job_ids_are_checked(self):
        self.assertIsNone(kinematics.simulation_job_id_from_payload({}))
        for bad in ("../x", "A" * 32, 42):
            with self.assertRaisesRegex(ValueError, "simulationJobId"):
                kinematics.simulation_job_id_from_payload({"simulationJobId": bad})
        with self.assertRaisesRegex(ValueError, "找不到虚拟仿真任务"):
            kinematics.simulation_job_id_from_payload({"simulationJobId": "0" * 32})


class SimulationCommandTest(unittest.TestCase):
    def test_command_runs_simulate_py_with_the_server_engine(self):
        payload = {"initialAngles": SCHEME1_INITIAL, "speeds": SCHEME1_SPEEDS_RAD_S, "starts": [0] * 6,
                   "ends": [0, 1, 0, 0, 0, 0]}
        command = simulation.build_chrono_command(config.JOB_ROOT / "x", simulation.validate_chrono_payload(payload))
        self.assertTrue(command[1].endswith("src/sim/simulate.py"))
        self.assertEqual(command[2:4], ["--engine", config.SIM_ENGINE])
        with self.assertRaisesRegex(ValueError, "有限数值"):
            simulation.validate_chrono_payload(dict(payload, stepDt=float("nan")))


if __name__ == "__main__":
    unittest.main()
