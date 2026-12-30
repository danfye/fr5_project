"""The finished SPH pushes as the software shows them: the forces along the push, and the sand one can see.

A library folder holds ``index.json`` (sand, particle spacing, steady values and work of every case),
``<case>.csv`` (push distance, H, V, M) and ``sand/<case>.bin``, which is large and may be missing.

``sand/<case>.bin`` is little-endian uint16, frame after frame, four numbers per particle: x, y, z in B on
the cube ``SAND_ORIGIN_M`` + ``SAND_SPAN_M``, and the speed as a share of ``FASTEST`` times the push speed.
Only particles that come to a surface, stand at a wall or lie at the middle plane are kept, always in the
same order, so a frame can be blended into the next.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from fr5lab.experiments.dynamics import sph_result
from fr5lab.experiments.dynamics.presets import CASES, PushCase, Sand

INDEX_FILE = "index.json"
SAND_DIR = "sand"
COLUMNS = ("stroke_mm", "H_N", "V_N", "M_Nm")
QUANTITIES = ("H", "V", "M")
CURVE_STEP_M = 0.0005
FRAME_STEP_M = 0.002
SAND_ORIGIN_M = (-0.14, -0.30, -0.20)
SAND_SPAN_M = 0.60
FASTEST = 1.5
_FULL = 65535


@dataclass(frozen=True)
class SandFile:
    path: Path
    count: int
    strokes_mm: Tuple[float, ...]


@dataclass(frozen=True)
class SimulatedPush:
    """One case of the library, forces on the real plate."""
    case: PushCase
    stroke_mm: np.ndarray
    curves: Dict[str, np.ndarray]       # H, V in N, M in N·m about the sensor origin
    means: Dict[str, float]             # over sph_result.STEADY_WINDOW_M
    work: float                         # over the whole stroke, J
    sand_file: Optional[SandFile]


@dataclass(frozen=True)
class Library:
    folder: Path
    sand: Sand
    spacing_mm: float
    names: Tuple[str, ...]

    def fits(self, sand: Sand) -> bool:
        """Whether it was computed with this sand."""
        return bool(np.allclose(list(asdict(self.sand).values()), list(asdict(sand).values()), rtol=1e-6))

    def push(self, name: str) -> SimulatedPush:
        if name not in self.names:
            raise ValueError("这个工况还没有仿真结果")
        entry = _index(self.folder)["cases"][name]
        table = np.loadtxt(self.folder / f"{name}.csv", delimiter=",", skiprows=1, ndmin=2)
        return SimulatedPush(CASES[name], table[:, 0], {key: table[:, k + 1] for k, key in enumerate(QUANTITIES)},
                             {key: float(entry[key]) for key in QUANTITIES}, float(entry["W"]),
                             _sand_file(self.folder, name, entry.get("sand")))


def _index(folder: Path) -> Dict[str, object]:
    return json.loads((folder / INDEX_FILE).read_text(encoding="utf-8"))


def _sand_file(folder: Path, name: str, entry: Optional[Dict[str, object]]) -> Optional[SandFile]:
    """The particles of a case, unless the file is missing or was cut short on the way here."""
    path = folder / SAND_DIR / f"{name}.bin"
    if not entry or not path.is_file():
        return None
    count, strokes = int(entry["count"]), tuple(float(value) for value in entry["strokes_mm"])
    return SandFile(path, count, strokes) if path.stat().st_size == 8 * count * len(strokes) else None


def load(folder: Path) -> Library:
    """ValueError when the folder holds no library this version can read."""
    try:
        data = _index(folder)
        names = tuple(name for name in CASES if name in data["cases"] and (folder / f"{name}.csv").is_file())
        return Library(folder, Sand(**data["sand"]), float(data["spacing_mm"]), names)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError("没有找到仿真结果") from error


# --- making one ------------------------------------------------------------------------------------

def _seen(first: np.ndarray, frames: Sequence[np.ndarray], spacing: float) -> np.ndarray:
    """Which particles are ever at the surface, at a side wall or at the middle plane."""
    x, y = first[:, 0], first[:, 1]
    kept = np.abs(y) < 2.0 * spacing
    for values in (x, y):
        kept |= (values < values.min() + 0.5 * spacing) | (values > values.max() - 0.5 * spacing)
    cell = 1.5 * spacing
    for points in frames:
        column = np.floor((points[:, :2] - np.array(SAND_ORIGIN_M[:2])) / cell).astype(int)
        key = column[:, 0] * 10000 + column[:, 1]
        order = np.lexsort((-points[:, 2], key))
        starts = np.concatenate([[True], np.diff(key[order]) > 0])
        top = points[order][starts, 2][np.cumsum(starts) - 1]
        kept[order[points[order, 2] > top - 1.5 * spacing]] = True
    return kept


def _pack_sand(folder: Path, case: PushCase, spacing: float, path: Path) -> Optional[Dict[str, object]]:
    files = sph_result.frame_files(folder)
    if not files:
        return None
    heads = [sph_result.read_head(file) for file in files]
    begin = max(index for index, (_, tip_x, _) in enumerate(heads) if tip_x < 1e-6)
    tips = np.array([tip_x for _, tip_x, _ in heads])
    wanted = np.arange(0.0, case.stroke + FRAME_STEP_M / 2, FRAME_STEP_M)
    chosen = sorted({begin + int(np.argmin(np.abs(tips[begin:] - s))) for s in wanted})
    tables = {}

    def points(index: int) -> np.ndarray:
        if index not in tables:
            tables[index] = sph_result.read_frame(files[index])[3][:, :3].astype(np.float32)
        return tables[index]

    kept = _seen(points(chosen[0]), [points(index) for index in chosen], spacing)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as stream:
        for index in chosen:
            before, after = max(begin, index - 1), min(len(files) - 1, index + 1)
            speed = np.linalg.norm(points(after)[kept] - points(before)[kept], axis=1) / (heads[after][0] - heads[before][0])
            if index in (chosen[0], chosen[-1]):
                speed[:] = 0.0                  # the plate stands
            place = (points(index)[kept] - np.array(SAND_ORIGIN_M)) / SAND_SPAN_M
            values = np.column_stack([place, speed / (FASTEST * case.speed)])
            stream.write(np.round(np.clip(values, 0.0, 1.0) * _FULL).astype("<u2").tobytes())
    return {"count": int(kept.sum()), "strokes_mm": [round(1e3 * float(tips[index]), 3) for index in chosen],
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def add(library: Path, folder: Path, case: PushCase, made: str) -> Dict[str, object]:
    """Put one finished run into the library (a new one is begun when there is none); its entry in the index."""
    push = sph_result.load(folder)
    sph_result.check_case(push, case)
    if push.stroke[-1] < case.stroke - 1e-3 or push.settings["Plate Push"]["Periodic Y"]:
        raise ValueError(f"{folder.name} 不是完整的一次推沙")
    spacing = float(push.summary["spacing_m"])
    index: Dict[str, object] = {"made": made, "sand": asdict(case.sand), "spacing_mm": round(1e3 * spacing, 3), "cases": {}}
    if (library / INDEX_FILE).is_file():
        index = _index(library)
        if (index["sand"], index["spacing_mm"]) != (asdict(case.sand), round(1e3 * spacing, 3)):
            raise ValueError("库里的结果是按另一种沙或粒子间距算的，请另建一个库")
    library.mkdir(parents=True, exist_ok=True)
    values = {"H": push.horizontal, "V": push.vertical, "M": push.moment(case)}
    strokes = np.arange(0.0, case.stroke + CURVE_STEP_M / 2, CURVE_STEP_M)
    with (library / f"{case.name}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        rows = [np.interp(strokes, push.stroke, sph_result.smooth(values[key], push.stroke)) for key in QUANTITIES]
        for s, *forces in zip(strokes, *rows):
            writer.writerow([f"{1e3 * s:.1f}", f"{forces[0]:.3f}", f"{forces[1]:.3f}", f"{forces[2]:.4f}"])
    entry: Dict[str, object] = {key: round(push.mean(values[key], *sph_result.STEADY_WINDOW_M), 4) for key in QUANTITIES}
    entry["W"] = round(push.work(), 4)
    sand = _pack_sand(folder, case, spacing, library / SAND_DIR / f"{case.name}.bin")
    if sand:
        entry["sand"] = sand
    index["cases"][case.name] = entry
    index["cases"] = {name: index["cases"][name] for name in CASES if name in index["cases"]}
    (library / INDEX_FILE).write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return entry


def missing(library: Library) -> List[str]:
    return [name for name in CASES if name not in library.names]
