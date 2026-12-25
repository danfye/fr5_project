"""Write the input folder of one SPH push: case.json (solver settings) and plate_path.csv."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict

from fr5lab.experiments.dynamics.motion import plate_path
from fr5lab.experiments.dynamics.presets import PushCase

GRAVITY = 9.81
CASE_FILE = "case.json"
PATH_FILE = "plate_path.csv"
OUTPUT_DIR = "out"
MAX_PLATE_HEIGHT_M = 0.120      # the solver's domain ends above; the sand in front of the plate stays below


@dataclass(frozen=True)
class SphSettings:
    spacing: float = 0.005
    smoothing: float = 1.3            # kernel length / spacing
    young_modulus: float = 1.0e6
    poisson_ratio: float = 0.3
    dilation_deg: float = 0.0
    cfl: float = 0.35                 # time step in units of kernel length / sound speed
    viscosity_alpha: float = 0.1      # artificial viscosity; at 0.3 it adds 5-11 % to the push force, at 0.03 the sand turns unstable
    shifting: float = 0.2
    contact_chi: float = 0.995        # 1 - chi sets the contact stiffness; at 0.95 the plate force grows without bound
    plate_contact: str = "CoulombPenalty"   # or "SphStress": sand sticks to the plate (rough plate)
    face_slip_speed: float = 0.1      # m/s, extra slip in the friction law; without it slow slip gets too little friction
    slice_width: float = 0.0          # > 0: strip of this width, periodic in y, plate as wide as the strip
    min_plate_layers: float = 3.0     # simulated plate thickness in spacings, extra thickness at the back
    relief_deg: float = 0.0           # lower end cut: 0 = horizontal
    settle_s: float = 0.2
    insert_speed: float = 0.0         # 0 = plate already at depth when the run starts
    frame_interval_s: float = 0.5
    force_interval_s: float = 0.004

    def sound_speed(self, density: float) -> float:
        nu = self.poisson_ratio
        constrained = self.young_modulus * (1.0 - nu) / ((1.0 + nu) * (1.0 - 2.0 * nu))
        return math.sqrt(constrained / density)

    def time_step(self, density: float) -> float:
        """The CFL step rounded down so that a whole number of steps fits in the force interval."""
        step = self.cfl * self.smoothing * self.spacing / self.sound_speed(density)
        return self.force_interval_s / math.ceil(self.force_interval_s / step)


def simulated_height(case: PushCase) -> float:
    return min(case.plate.height, MAX_PLATE_HEIGHT_M)


def solver_input(case: PushCase, settings: SphSettings) -> Dict[str, Any]:
    # The contact search looks at every plate marker within the kernel support, so the far
    # face of a thinner plate would be taken for a face that the sand has gone through.
    if settings.min_plate_layers <= 2.0 * settings.smoothing:
        raise ValueError("板厚须大于核函数支持域半径，否则接触会选到对面的板面")
    density = case.sand.unit_weight / GRAVITY
    step = settings.time_step(density)
    friction = math.tan(math.radians(case.sand.wall_friction_deg))
    internal = math.tan(math.radians(case.sand.friction_deg))
    strip = settings.slice_width > 0.0
    return {
        "Physical Properties of Sph": {"Density": density, "Gravity": [0.0, 0.0, -GRAVITY]},
        "SPH Parameters": {
            "Method": "WCSPH",
            "Kernel h": settings.smoothing * settings.spacing,
            "Initial Spacing": settings.spacing,
            "Kernel Type": "Wendland",
        },
        "Time Stepping": {"Sph time step": step, "Solid time step": step, "Maximum time step": step},
        "Granular Phase": {
            "Poisson ratio": settings.poisson_ratio,
            "Young modulus": settings.young_modulus,
            "Artificial viscosity alpha": settings.viscosity_alpha,
            "Artificial viscosity beta": 0.0,
            "Artificial stress": 0.0,
            "XSPH Coefficient": 0.0,
            "Shifting Coefficient": settings.shifting,
            "I0": 0.03,
            "mu_s": internal,
            "mu_2": internal,
            "particle diameter": 0.0005,
            "Yield Model": "Mohr-Coulomb",
            "MC friction angle (deg)": case.sand.friction_deg,
            "MC dilation angle (deg)": settings.dilation_deg,
            "cohesion coefficient": 0.0,
            "kernel threshold": 0.8,
            "MC Tension Cutoff": True,
            "Free Surface Stress Zeroing": False,
            "Riemann Solver": False,
        },
        "Boundary Conditions": {
            "Rigid State": "ADAMI",
            "Wall State": "ADAMI",
            "Granular No-Slip Fraction": 1.0,
            "Granular Rigid Interaction": settings.plate_contact,
            "Contact Distance": 0.0,
            "Contact Chi": settings.contact_chi,
            "Friction Coefficient": friction,
        },
        "Body Active Domain": [1.0e10, 1.0e10, 1.0e10],
        "Settling Time": 0.0,
        "Data Output Length": 1,
        "Plate Push": {
            "CUDA Device": 0,
            "Output Directory": OUTPUT_DIR,
            "Bed Length": case.box.length,
            "Bed Width": settings.slice_width if strip else case.box.width,
            "Sand Depth": case.box.sand_depth,
            "Wall Height": case.box.height,
            "Back Wall X": -case.box.start,
            "Periodic Y": strip,
            "Plate Width": case.plate.width,
            "Plate Height": simulated_height(case),
            "Plate Thickness": max(case.plate.thickness, settings.min_plate_layers * settings.spacing),
            "Rake Angle (deg)": case.rake_deg,
            "Relief Angle (deg)": settings.relief_deg,
            "Face Slip Speed": settings.face_slip_speed,
            "Path CSV": PATH_FILE,
            "Force Interval": settings.force_interval_s,
            "Face Sample Every": 5,
            "Frame Interval": settings.frame_interval_s,
        },
    }


def write_case(folder: Path, case: PushCase, settings: SphSettings) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / CASE_FILE).write_text(json.dumps(solver_input(case, settings), indent=2) + "\n", encoding="utf-8")
    plate_path(case, settle_s=settings.settle_s, insert_speed=settings.insert_speed).save(folder / PATH_FILE)
    return folder
