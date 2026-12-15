import json
import tempfile
import unittest
from pathlib import Path

from recovery_history import matching_frame


class RecoveryHistoryTests(unittest.TestCase):
    def test_only_matching_completed_job_and_engine_is_restored(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = root / "experiment_abc_20261124_173503"
            output.mkdir()
            jobs = root / "jobs"
            jobs.mkdir()
            for name, prefix, engine, finished in [
                ("correct", "experiment_abc", "chrono", True),
                ("wrong_experiment", "experiment_xyz", "chrono", True),
                ("wrong_engine", "experiment_abc", "preview", True),
                ("unfinished", "experiment_abc", "chrono", False),
            ]:
                directory = jobs / name
                directory.mkdir()
                (directory / "recovery_theory.json").write_text(json.dumps({"experiment_prefix": prefix}))
                (directory / "state.json").write_text(json.dumps({"engine": engine, "finished": finished}))
                (directory / "kinematics.csv").write_text("time_s\n0\n")
            self.assertEqual(matching_frame(output, jobs, "chrono"), jobs / "correct")
            self.assertEqual(matching_frame(output, jobs, "preview"), jobs / "wrong_engine")
            self.assertIsNone(matching_frame(output, jobs, "other"))


if __name__ == "__main__":
    unittest.main()
