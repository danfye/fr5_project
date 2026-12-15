import json
import sys
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from chrono_env import use_vendored_chrono

use_vendored_chrono()

try:
    from chrono_model import ChronoModel
except ImportError:
    ChronoModel = None


@unittest.skipUnless(ChronoModel, "Chrono Python binding unavailable")
class ChronoModelTests(unittest.TestCase):
    def test_six_revolute_constraints_at_individual_and_combined_poses(self):
        geometry = json.loads((Path(__file__).parent / "assets" / "geometry.json").read_text())
        model = ChronoModel(geometry)
        self.assertEqual(len(model.bodies), 8)
        self.assertEqual(len(model.joints), 6)
        poses = [[15.0 if i == axis else 0.0 for i in range(6)] for axis in range(6)]
        poses.append([10, -5, 4, 3, 2, 1])
        for angles in poses:
            model.set_angles(angles)
            model.system.Update()
            for joint in model.joints:
                error = np.array(joint.GetConstraintViolation().GetVect(), dtype=float)
                self.assertLess(np.max(np.abs(error)), 1e-8, (angles, error))


if __name__ == "__main__":
    unittest.main()
