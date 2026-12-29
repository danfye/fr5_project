"""The Chrono model of the hanging weights against the calculation of the manual."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import chrono_statics  # noqa: E402
from fr5lab import ft  # noqa: E402
from fr5lab.experiments.statics.presets import DEFAULT_PLAN  # noqa: E402
from fr5lab.experiments.statics.theory import resultant  # noqa: E402

PLATE = {"mass_kg": 0.42, "centroid_mm": [3.0, -5.0, 22.0]}


def loads(case):
    return [{"mass_kg": load.mass_kg, "x_mm": load.x_mm, "y_mm": load.y_mm} for load in case.loads]


class HangingWeightsTest(unittest.TestCase):
    def test_level_plate_through_the_command_line(self):
        """The constraint carries plate and weights; the rest is the theory of S1 and S2."""
        gravity = list(DEFAULT_PLAN.level)
        plan = {"gravity": gravity, "plate": PLATE,
                "cases": [{"key": case.key, "loads": loads(case)} for case in DEFAULT_PLAN.cases()]}
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder) / "plan.json", Path(folder) / "statics.json"
            source.write_text(json.dumps(plan), encoding="utf-8")
            self.assertEqual(chrono_statics.main(["--plan", str(source), "--out", str(out)]), 0)
            result = json.loads(out.read_text(encoding="utf-8"))
        weight = PLATE["mass_kg"] * np.array(gravity)
        plate = np.concatenate([weight, np.cross(np.array(PLATE["centroid_mm"]) / 1000, weight)])
        np.testing.assert_allclose(result["plate"], -plate, atol=1e-8)
        for case in DEFAULT_PLAN.cases():
            with self.subTest(case.key):
                wanted, found = resultant(case.loads, gravity), result["cases"][case.key]
                np.testing.assert_allclose(found["load"], wanted, atol=2e-5)
                np.testing.assert_allclose(found["constraint"], -(plate + wanted), atol=2e-5)
                swing = np.array(found["series"]["load"])
                self.assertEqual(len(swing), len(found["series"]["time_s"]))
                self.assertGreater(np.abs(swing[:20, :2]).max(), 0.1)      # it does swing at first

    def test_tilted_plate(self):
        """Nothing in the model takes gravity along z_s: a tilted plate gives horizontal forces."""
        q = np.array(DEFAULT_PLAN.pose_deg) + [0, 0, 0, 0, 8.0, 0]
        gravity = ft.gravity_in_sensor(q)
        case = DEFAULT_PLAN.case("s2")
        _, wrenches = chrono_statics.solve_case(gravity, PLATE, loads(case))
        weight = PLATE["mass_kg"] * gravity
        plate = np.concatenate([weight, np.cross(np.array(PLATE["centroid_mm"]) / 1000, weight)])
        np.testing.assert_allclose(wrenches[-1], -(plate + resultant(case.loads, gravity)), atol=2e-5)
        self.assertGreater(np.linalg.norm(gravity[:2]), 1.0)


if __name__ == "__main__":
    unittest.main()
