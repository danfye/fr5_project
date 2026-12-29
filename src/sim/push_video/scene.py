#!/usr/bin/env python3
"""Describe one simulated push of experiment 3 for render.py: arm, sensor, plate and box, frame by frame.

    python3 src/sim/push_video/scene.py --run <run folder> --case d50_a90_v30 --out scene.json

The run folder is one of the SPH runs (case.json and out/frames/*.bin, kept on the NAS). Only the tip
position of each frame is used here; the sand goes from the frame files straight into Blender. The arm
is posed by inverse kinematics on fr5lab.model, so that the plate is where the simulation had it. The
place of the box beside the arm is chosen for the picture; it is not the layout of a real station.

Scene frame: metres, x the push direction, z up, origin on the flat sand above the plate tip at the start.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import kinematics as cad  # noqa: E402
from fr5lab import frames, model  # noqa: E402
from fr5lab.experiments.dynamics import sph_result  # noqa: E402
from fr5lab.experiments.dynamics.presets import CASES  # noqa: E402

ASSETS = Path(__file__).resolve().parents[1] / "assets"
SENSOR_THICKNESS = 0.028
# The arm mount in the scene, and the base axes there: the arm stands behind the box.
MOUNT = np.array([0.05, 0.62, 0.05])
BASE_TO_SCENE = np.array([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]])


def side_vector(q_deg: np.ndarray) -> np.ndarray:
    """A direction fixed in the last link (base z at zero pose), in base axes."""
    vector = np.array([0.0, 0.0, 1.0])
    for axis, angle in zip(model.ZERO_AXES[::-1], q_deg[::-1]):
        vector = model.rotation_matrix(axis, math.radians(angle)) @ vector
    return vector


def solve_pose(flange_mm: np.ndarray, down: np.ndarray, side, start: np.ndarray) -> np.ndarray:
    """Joint angles that put the flange centre at flange_mm with its axis along `down` (base frame)."""
    def residual(q):
        pose = model.forward_kinematics(q)
        turn = [0.01 * q[5]] if side is None else 100.0 * (side_vector(q) - side)
        return np.concatenate([pose.point("flange") - flange_mm, 100.0 * (pose.axes[5] - down), turn])

    low, high = np.array(model.JOINT_LIMITS_DEG).T
    q, damping = np.clip(start, low, high), 1.0
    value = residual(q)
    for _ in range(80):                                                # Levenberg-Marquardt, slopes by differences
        slopes = np.column_stack([(residual(q + step) - value) / 1e-4 for step in 1e-4 * np.eye(6)])
        change = np.linalg.solve(slopes.T @ slopes + damping * np.eye(6), -slopes.T @ value)
        trial = np.clip(q + change, low, high)
        trial_value = residual(trial)
        if trial_value @ trial_value < value @ value:
            small = np.abs(trial - q).max() < 1e-7
            q, value, damping = trial, trial_value, 0.2 * damping
            if small:
                break
        else:
            damping *= 5.0
            if damping > 1e12:
                break
    pose = model.forward_kinematics(q)
    error = np.linalg.norm(pose.point("flange") - flange_mm), np.linalg.norm(pose.axes[5] - down)
    if error[0] > 0.05 or error[1] > 1e-3:
        raise ValueError(f"no solution, off by {error[0]:.2f} mm")
    return q


def first_pose(flange_mm: np.ndarray, down: np.ndarray) -> np.ndarray:
    """Of the solutions found from many starts, the one with the elbow highest."""
    random, found = np.random.default_rng(1), []
    for _ in range(24):
        start = random.uniform([-90, -170, -150, -200, -120, -5], [90, -10, 150, 20, 120, 5])
        try:
            q = solve_pose(flange_mm, down, None, start)
        except ValueError:
            continue
        found.append((model.forward_kinematics(q).centers[2:5, 2].min() + model.forward_kinematics(q).centers[2, 2], q))
    if not found:
        raise ValueError("the box is out of reach")
    return max(found, key=lambda item: item[0])[1]


def link_matrices(q_deg: np.ndarray) -> list:
    """base and child1..child7 as 4x4 matrices from STL metres to the scene frame."""
    to_scene = np.eye(4)
    to_scene[:3, :3] = BASE_TO_SCENE @ frames.BASE_TO_CAD.T
    to_scene[:3, 3] = MOUNT - to_scene[:3, :3] @ frames.ARM_ORIGIN_M
    base = np.eye(4)
    base[:3, :3] = cad.rotation_matrix(cad.BASE_QUAT)
    centres = [item["center_m"] for item in json.loads((ASSETS / "geometry.json").read_text())["children"]]
    return [(to_scene @ matrix).round(9).tolist() for matrix in [base] + cad.poses(list(q_deg), np.array(centres))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--case", choices=sorted(CASES), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    case = CASES[args.case]
    push = json.loads((args.run / "case.json").read_text())["Plate Push"]
    if abs(push["Rake Angle (deg)"] - case.rake_deg) > 1e-6:
        raise SystemExit("the run was made for another rake angle")
    alpha = math.radians(case.rake_deg)
    along = np.array([-math.cos(alpha), 0.0, math.sin(alpha)])          # from the tip up the plate
    down = BASE_TO_SCENE.T @ -along
    out, q, side = [], None, None
    for path in sph_result.frame_files(args.run):
        with open(path, "rb") as stream:                                   # the head only
            head = np.frombuffer(stream.read(28)[4:], np.float64)
        tip = np.array([head[1], 0.0, head[2]])
        flange = tip + (case.plate.tip_to_sensor + SENSOR_THICKNESS) * along
        flange_mm = 1000.0 * BASE_TO_SCENE.T @ (flange - MOUNT)
        if q is None:
            q = first_pose(flange_mm, down)
            side = side_vector(q)
        q = solve_pose(flange_mm, down, side, q)
        out.append({"file": path.name, "time_s": round(float(head[0]), 6), "tip": tip.round(9).tolist(),
                    "q_deg": q.round(4).tolist(), "links": link_matrices(q)})
    joints = np.array([frame["q_deg"] for frame in out])
    box = case.box
    args.out.write_text(json.dumps({
        "case": case.name, "rake_deg": case.rake_deg, "depth": case.depth, "speed": case.speed,
        "spacing": json.loads((args.run / "case.json").read_text())["SPH Parameters"]["Initial Spacing"],
        "plate": {"width": push["Plate Width"], "length": case.plate.tip_to_sensor, "thickness": push["Plate Thickness"],
                  "fold": case.plate.fold, "fold_thickness": case.plate.thickness},
        "sensor": {"diameter": 0.082, "thickness": SENSOR_THICKNESS},
        "box": {"length": box.length, "width": box.width, "height": box.height, "sand_depth": box.sand_depth, "back": -box.start},
        "mount": MOUNT.tolist(), "frames": out}), encoding="utf-8")
    print(f"{args.out}: {len(out)} frames, joints from {joints[0].round(1)} to {joints[-1].round(1)}, "
          f"largest step {np.abs(np.diff(joints, axis=0)).max():.2f} deg")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
