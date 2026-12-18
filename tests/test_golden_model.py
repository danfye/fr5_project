"""Golden values of the confirmed joint-centre model (fr5lab.model).

Values were produced by calculate_fr5_joint_centers_chrono_cad.py at tag
configuration-complete-20261217, which fr5lab.model replaced. They pin the
geometry the restructure must preserve: joint centres in mm and joint axes as unit
vectors, both in the base frame, for web (UI) joint angles in degrees.
"""

import unittest

from fr5lab.model import JOINT_NAMES, forward_kinematics

CONFIGS = {
    "zero": [0, 0, 0, 0, 0, 0],
    "scheme1": [0, -90, 90, 0, 20, 0],
    "real_start": [6.545, -59.440, 35.740, -67.680, -85.870, -136.240],
    "mixed": [30, -45, 60, -90, 45, 120],
}

CENTERS_MM = {
    "zero": {"J1": (0.0, 0.0, 152.0), "J2": (0.0, -138.0, 152.0), "J3": (-425.0, -138.0, 152.0),
             "J4": (-820.0, 0.0, 152.0), "J5": (-820.0, -102.0, 152.0), "J6": (-820.0, -102.0, 50.0)},
    "scheme1": {"J1": (0.0, 0.0, 152.0), "J2": (0.0, -138.0, 152.0), "J3": (0.0, -138.0, 577.0),
                "J4": (-395.0, 0.0, 577.0), "J5": (-395.0, -102.0, 577.0), "J6": (-395.0, -102.0, 475.0)},
    "real_start": {"J1": (0.0, 0.0, 152.0), "J2": (15.729727, -137.100604, 152.0),
                   "J3": (-198.949117, -161.730981, 517.966308), "J4": (-574.008325, -65.856706, 676.735680),
                   "J5": (-562.382006, -167.191935, 676.735680), "J6": (-663.687843, -178.814883, 679.192168)},
    "mixed": {"J1": (0.0, 0.0, 152.0), "J2": (69.0, -119.511506, 152.0),
              "J3": (-191.258285, -269.771697, 452.520382), "J4": (-590.682225, -341.030542, 350.286859),
              "J5": (-539.682225, -429.365133, 350.286859), "J6": (-625.006888, -478.627350, 323.887317)},
}

AXES = {
    "zero": {"J1": (0, 0, 1), "J2": (0, -1, 0), "J3": (0, -1, 0), "J4": (0, -1, 0), "J5": (0, 0, -1),
             "J6": (0, -1, 0)},
    "scheme1": {"J1": (0, 0, 1), "J2": (0, -1, 0), "J3": (0, -1, 0), "J4": (0, -1, 0), "J5": (0, 0, -1),
                "J6": (-0.342020143, -0.939692621, 0)},
    "real_start": {"J1": (0, 0, 1), "J2": (0.113983528, -0.993482640, 0), "J3": (0.113983528, -0.993482640, 0),
                   "J4": (0.113983528, -0.993482640, 0), "J5": (-0.993194487, -0.113950468, 0.024083215),
                   "J6": (-0.015655066, -0.074288276, -0.997113921)},
    "mixed": {"J1": (0, 0, 1), "J2": (0.5, -0.866025404, 0), "J3": (0.5, -0.866025404, 0),
              "J4": (0.5, -0.866025404, 0), "J5": (-0.836516304, -0.482962913, -0.258819045),
              "J6": (0.195059742, -0.703878787, 0.683012702)},
}


class GoldenModelTest(unittest.TestCase):
    def test_joint_centers(self):
        for name, angles in CONFIGS.items():
            centers = forward_kinematics(angles).centers
            for joint, expected in CENTERS_MM[name].items():
                for axis, (got, want) in enumerate(zip(centers[JOINT_NAMES.index(joint)], expected)):
                    with self.subTest(config=name, joint=joint, axis="xyz"[axis]):
                        self.assertAlmostEqual(got, want, delta=1e-5)

    def test_joint_axes(self):
        for name, angles in CONFIGS.items():
            axes = forward_kinematics(angles).axes
            for joint, expected in AXES[name].items():
                for axis, (got, want) in enumerate(zip(axes[JOINT_NAMES.index(joint)], expected)):
                    with self.subTest(config=name, joint=joint, axis="xyz"[axis]):
                        self.assertAlmostEqual(got, want, delta=1e-8)


if __name__ == "__main__":
    unittest.main()
