"""Read one finished SPH push: plate force against stroke, steady values and work."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

from fr5lab.experiments.dynamics.motion import PUSH
from fr5lab.experiments.dynamics.presets import PushCase
from fr5lab.experiments.dynamics.sph_case import CASE_FILE, GRAVITY, OUTPUT_DIR, simulated_height

FORCE_FILE = "plate_force.csv"
FACES_FILE = "plate_faces.csv"
SUMMARY_FILE = "summary.json"
FACES = ("front", "back", "bottom", "top", "side", "tip_edge", "other_edge")
STEADY_WINDOW_M = (0.020, 0.060)
FRAME_COLUMNS = ("x", "y", "z", "vx", "vy", "vz", "rho", "sxx", "syy", "szz", "sxy", "sxz", "syz", "plastic")


@dataclass(frozen=True)
class SphPush:
    """Force of the sand on the plate during the push, scaled to the real plate width."""
    folder: Path
    time_s: np.ndarray
    stroke: np.ndarray
    depth: float                # of the plate tip below the flat surface
    horizontal: np.ndarray      # against the push
    vertical: np.ndarray        # upwards
    tip_moment: np.ndarray      # about the plate tip, y axis
    faces: Dict[str, np.ndarray]   # face -> (n, 2): share of horizontal and vertical
    settings: Dict[str, object]
    summary: Dict[str, object]

    def moment(self, case: PushCase) -> np.ndarray:
        """About the sensor origin (y axis)."""
        x, z = case.sensor_offset
        return self.tip_moment + z * self.horizontal + x * self.vertical

    def window(self, low: float, high: float) -> np.ndarray:
        inside = (self.stroke >= low) & (self.stroke <= high)
        if not inside.any() or self.stroke[-1] < high - 1e-3:
            raise ValueError(f"{self.folder.name} 的行程没有覆盖 {low * 1e3:.0f}–{high * 1e3:.0f} mm")
        return inside

    def mean(self, values: np.ndarray, low: float, high: float) -> float:
        """Mean over stroke (not time), so that a speed change does not weight one part more."""
        inside = self.window(low, high)
        s, v = self.stroke[inside], values[inside]
        return float(np.sum((v[1:] + v[:-1]) / 2 * np.diff(s)) / (s[-1] - s[0]))

    def work(self) -> float:
        return float(np.sum((self.horizontal[1:] + self.horizontal[:-1]) / 2 * np.diff(self.stroke)))


def smooth(values: np.ndarray, stroke: np.ndarray, width_m: float = 0.004) -> np.ndarray:
    """Running mean over a stretch of stroke, for drawing."""
    low = np.searchsorted(stroke, stroke - width_m / 2, side="left")
    high = np.searchsorted(stroke, stroke + width_m / 2, side="right")
    total = np.concatenate([[0.0], np.cumsum(values)])
    return (total[high] - total[low]) / (high - low)


def load(folder: Path) -> SphPush:
    settings = json.loads((folder / CASE_FILE).read_text(encoding="utf-8"))
    out = folder / OUTPUT_DIR
    summary = json.loads((out / SUMMARY_FILE).read_text(encoding="utf-8"))
    if summary["status"] != "complete":
        raise ValueError(f"{folder.name} 没有正常算完：{summary['status']}")
    push = settings["Plate Push"]
    scale = push["Plate Width"] / push["Bed Width"] if push["Periodic Y"] else 1.0
    force = np.genfromtxt(out / FORCE_FILE, delimiter=",", names=True)
    face = np.genfromtxt(out / FACES_FILE, delimiter=",", names=True)
    rows = force["phase"] == PUSH
    return SphPush(
        folder=folder,
        time_s=force["time_s"][rows],
        stroke=force["tip_x_m"][rows],
        depth=-float(force["tip_z_m"][rows][0]),
        horizontal=-force["Fx_N"][rows] * scale,
        vertical=force["Fz_N"][rows] * scale,
        tip_moment=force["Ty_Nm"][rows] * scale,
        faces={name: np.column_stack([-face[f"{name}_Fx"][rows], face[f"{name}_Fz"][rows]]) * scale
               for name in FACES},
        settings=settings,
        summary=summary,
    )


def frame_files(folder: Path) -> List[Path]:
    return sorted((folder / OUTPUT_DIR / "frames").glob("*.bin"))


def read_head(path: Path) -> Tuple[float, float, float]:
    """Time, tip x and tip z of a frame."""
    with path.open("rb") as stream:
        time_s, tip_x, tip_z = np.frombuffer(stream.read(28), np.float64, 3, 4)
    return float(time_s), float(tip_x), float(tip_z)


def read_frame(path: Path) -> Tuple[float, float, float, np.ndarray]:
    """Time, tip x, tip z and the (n, 14) particle table in the order of FRAME_COLUMNS."""
    raw = path.read_bytes()
    count = int(np.frombuffer(raw, np.int32, 1)[0])
    time_s, tip_x, tip_z = np.frombuffer(raw, np.float64, 3, 4)
    return float(time_s), float(tip_x), float(tip_z), np.frombuffer(raw, np.float32, count * 14, 28).reshape(count, 14)


def check_case(push: SphPush, case: PushCase) -> None:
    """Refuse a run made for another plate, angle, depth or sand than the case it is compared with."""
    plate, sand = push.settings["Plate Push"], push.settings["Granular Phase"]
    pairs = (("倾角", plate["Rake Angle (deg)"], case.rake_deg),
             ("板宽", plate["Plate Width"], case.plate.width),
             ("板高", plate["Plate Height"], simulated_height(case)),
             ("插入深度", push.depth, case.depth),
             ("内摩擦角", sand["MC friction angle (deg)"], case.sand.friction_deg),
             ("板面摩擦系数", push.settings["Boundary Conditions"]["Friction Coefficient"],
              math.tan(math.radians(case.sand.wall_friction_deg))),
             ("密度", push.settings["Physical Properties of Sph"]["Density"] * GRAVITY, case.sand.unit_weight))
    for name, simulated, expected in pairs:
        if not math.isclose(simulated, expected, rel_tol=1e-6, abs_tol=1e-9):
            raise ValueError(f"{push.folder.name} 的{name}（{simulated:g}）与工况 {case.name}（{expected:g}）不同")
