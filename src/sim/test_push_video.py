"""The arm of the push video holds the plate where the simulation had it (no Blender, no SPH data needed)."""
import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
TIPS = (0.0, 0.0505, 0.1)


class PushSceneTests(unittest.TestCase):
    def scene(self, rake: int) -> dict:
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            (run / "out" / "frames").mkdir(parents=True)
            (run / "case.json").write_text(json.dumps({
                "SPH Parameters": {"Initial Spacing": 0.005},
                "Plate Push": {"Rake Angle (deg)": rake, "Plate Width": 0.1, "Plate Thickness": 0.015}}))
            for index, x in enumerate(TIPS):
                (run / "out" / "frames" / f"{index:04d}.bin").write_bytes(struct.pack("<i3d", 0, 0.5 * index, x, -0.05))
            out = run / "scene.json"
            done = subprocess.run([sys.executable, str(HERE / "push_video" / "scene.py"), "--run", str(run), "--case",
                                   f"d50_a{rake}_v30", "--out", str(out)], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(out.read_text())

    def test_flange_stays_on_the_plate(self):
        sys.path.insert(0, str(HERE / "push_video"))
        import scene as module
        from fr5lab import model
        for rake in (90, 60):
            with self.subTest(rake=rake):
                frames = self.scene(rake)["frames"]
                self.assertEqual(len(frames), len(TIPS))
                along = np.array([-math.cos(math.radians(rake)), 0, math.sin(math.radians(rake))])
                for frame, x in zip(frames, TIPS):
                    pose = model.forward_kinematics(frame["q_deg"])
                    flange = module.MOUNT + module.BASE_TO_SCENE @ pose.point("flange") / 1000
                    np.testing.assert_allclose(flange, np.array([x, 0, -0.05]) + 0.188 * along, atol=1e-4)
                    np.testing.assert_allclose(module.BASE_TO_SCENE @ pose.axes[5], -along, atol=1e-3)
                    # The last mesh turns with joint 6, whose axis passes through the flange centre.
                    self.assertEqual(np.shape(frame["links"]), (8, 4, 4))
                sides = [module.side_vector(np.array(frame["q_deg"])) for frame in frames]
                np.testing.assert_allclose(sides[1:], [sides[0]] * 2, atol=1e-3)


if __name__ == "__main__":
    unittest.main()
