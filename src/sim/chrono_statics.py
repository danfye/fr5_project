"""Weights hanging from the perforated plate below the force sensor, solved by Chrono 8.

    python3 src/sim/chrono_statics.py --plan plan.json --out statics.json

Everything is written in the sensor frame S (origin O_s, z_s out of the arm; docs/hardware/
六维力传感器标定规程.md, section 2), so gravity points along +z_s when the plate is level. The sensor face
is fixed, the plate is locked to it at O_s, and every weight is a body of its own that hangs from its
hole on a ball joint. The weights start a few degrees off the vertical and swing until the drag of the
air has stopped them, as on the real plate. The reaction in the joint at O_s is read all the time;
nothing in the model knows the formulas of the theory.

``plan.json``: ``{"gravity": [gx, gy, gz], "plate": {"mass_kg", "centroid_mm"}, "cases": [{"key",
"loads": [{"mass_kg", "x_mm", "y_mm"}]}]}``. For every case the output holds the constraint wrench on
the plate at rest and, with the plate's own weight taken out and the sign turned (eq. 4.3-5 of the
manual), the action of the weights on the sensor: at rest (``load``) and while they swing (``series``).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from chrono_env import load_failure, use_vendored_chrono

use_vendored_chrono()

try:
    import pychrono as chrono
except ImportError as error:
    raise ImportError(load_failure(error)) from error

STEP_S = 0.002
SWING_S = 5.0
SAMPLE_EVERY = 10                       # steps between the samples of the series
SWING_DEG = 4.0
DRAG_PER_S = 5.0                        # drag force = DRAG_PER_S · m · v
HOOK_MM = 70.0                          # from the hole to the centre of mass of the weight
WEIGHT_RADIUS_MM = 24.0
PLATE_SIZE_MM = (150.0, 150.0, 5.0)
SETTLED_N, SETTLED_NM = 1e-3, 1e-4      # the reaction may still change by this much in the last half second


def _vector(values):
    return chrono.ChVectorD(*(float(value) for value in values))


def _box_inertia(mass, size_mm):
    x, y, z = (value / 1000.0 for value in size_mm)
    return _vector([mass * (y * y + z * z) / 12, mass * (x * x + z * z) / 12, mass * (x * x + y * y) / 12])


class HangingWeights:
    """The plate and the weights of one case."""

    def __init__(self, gravity, plate, loads):
        self.system = chrono.ChSystemNSC()
        self.system.Set_G_acc(_vector(gravity))
        self.system.SetSolver(chrono.ChSolverSparseQR())
        self.system.SetTimestepperType(chrono.ChTimestepper.Type_EULER_IMPLICIT_LINEARIZED)
        sensor = chrono.ChBody()
        sensor.SetBodyFixed(True)
        self.system.Add(sensor)
        self.plate = self._body(plate["mass_kg"], np.asarray(plate["centroid_mm"], dtype=float) / 1000.0,
                                _box_inertia(plate["mass_kg"], PLATE_SIZE_MM))
        self.fixing = chrono.ChLinkMateFix()
        self.fixing.Initialize(self.plate, sensor, chrono.ChFrameD(_vector([0, 0, 0])))
        self.system.AddLink(self.fixing)
        down = np.asarray(gravity, dtype=float) / np.linalg.norm(gravity)
        self.weights = []
        for index, load in enumerate(loads):
            hole = np.array([load["x_mm"], load["y_mm"], 0.0]) / 1000.0
            # Each weight starts in another direction, so that they do not swing in step.
            turn = 2.0 * index + 0.7
            aside = np.cross(down, [np.cos(turn), np.sin(turn), 0.0])
            angle = np.radians(SWING_DEG)
            along = np.cos(angle) * down + np.sin(angle) * aside / np.linalg.norm(aside)
            mass, radius = load["mass_kg"], WEIGHT_RADIUS_MM / 1000.0
            body = self._body(mass, hole + HOOK_MM / 1000.0 * along, _vector([0.4 * mass * radius ** 2] * 3))
            joint = chrono.ChLinkMateSpherical()
            joint.Initialize(body, self.plate, False, _vector(hole), _vector(hole))
            self.system.AddLink(joint)
            self.weights.append((body, mass, joint))

    def _body(self, mass, centre, inertia):
        body = chrono.ChBody()
        body.SetMass(float(mass))
        body.SetInertiaXX(inertia)
        body.SetPos(_vector(centre))
        self.system.Add(body)
        return body

    def step(self):
        for body, mass, _ in self.weights:
            velocity = body.GetPos_dt()
            body.Empty_forces_accumulators()
            body.Accumulate_force(velocity * (-DRAG_PER_S * mass), body.GetPos(), False)
        self.system.DoStepDynamics(STEP_S)

    def constraint(self):
        """What the fixing does to the plate: force and moment about O_s, axes of S.

        Chrono reports the reaction on the second body of the link, the sensor.
        """
        frame = self.fixing.GetLinkAbsoluteCoords()
        force = frame.TransformDirectionLocalToParent(self.fixing.Get_react_force())
        torque = frame.TransformDirectionLocalToParent(self.fixing.Get_react_torque())
        force, torque = (np.array([item.x, item.y, item.z]) for item in (force, torque))
        at = np.array([frame.pos.x, frame.pos.y, frame.pos.z])
        return -np.concatenate([force, torque + np.cross(at, force)])


def solve_case(gravity, plate, loads):
    """The constraint wrench over time: ``(times, wrenches)``; the last row is the state at rest."""
    model = HangingWeights(gravity, plate, loads)
    count = round((SWING_S if loads else 0.1) / STEP_S)
    times, wrenches = [], []
    for index in range(1, count + 1):
        model.step()
        if index % SAMPLE_EVERY == 0 or index == count:
            times.append(index * STEP_S)
            wrenches.append(model.constraint())
    wrenches = np.array(wrenches)
    if loads:
        late = np.abs(wrenches[-round(0.5 / STEP_S / SAMPLE_EVERY):] - wrenches[-1]).max(axis=0)
        if late[:3].max() > SETTLED_N or late[3:].max() > SETTLED_NM:
            raise RuntimeError("砝码在计算时间内没有静止下来")
    return np.array(times), wrenches


def solve(plan):
    gravity, plate = plan["gravity"], plan["plate"]
    alone = solve_case(gravity, plate, [])[1][-1]
    cases = {}
    for case in plan["cases"]:
        times, wrenches = solve_case(gravity, plate, case["loads"])
        action = alone - wrenches           # the plate's weight taken out, then the sign of eq. 4.3-5
        cases[case["key"]] = {"constraint": wrenches[-1].tolist(), "load": action[-1].tolist(),
                              "series": {"time_s": times.tolist(), "load": action.tolist()}}
    return {"plate": alone.tolist(), "cases": cases}


def main(argv=None):
    parser = argparse.ArgumentParser(description="用 Chrono 8 计算开孔板下挂砝码时传感器处的约束反力。")
    parser.add_argument("--plan", type=Path, required=True, help="工况 JSON")
    parser.add_argument("--out", type=Path, required=True, help="输出 JSON")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    result = solve(json.loads(args.plan.read_text(encoding="utf-8")))
    partial = args.out.with_name(args.out.name + ".partial")
    partial.write_text(json.dumps(result), encoding="utf-8")
    partial.replace(args.out)               # a killed run leaves no complete-looking file
    print(f"Chrono 求解 {len(result['cases'])} 个工况，用时 {time.perf_counter() - started:.1f} s")
    print("输出:", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
