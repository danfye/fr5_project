"""A force sensor with the perforated plate and weights, or the push plate and sand, for the virtual controller.

What the raw channel shows is computed from the pose of the arm (the weight of the plate), the weights hung
on it, a zero, scale errors and the resolution of the real channel (0.1 N, 0.01 N·m). Weights swing for a
moment after they are hung. ``FRAME`` says how the raw axes relate to the sensor frame S, which the teacher's
calibration has to find out. The sand pushes back with a quarter more than the theory, a little differently
every time the plate comes down into it.
"""

import math
import random
import sys
import threading
import time
from datetime import datetime, timedelta

import numpy as np

from _support import REPO_ROOT
from fr5lab import ft
from fr5lab.experiments.dynamics import arm_path, hand
from fr5lab.experiments.dynamics.presets import CASES
from fr5lab.experiments.statics import theory
from fr5lab.model import forward_kinematics

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

FRAME = ft.SensorFrame(flipped=True, sign=1, psi0_deg=-30.0)
PLATE_KG, CENTROID_MM = 0.42, (1.5, -0.8, 26.0)
ZERO = np.array([1.3, -0.7, 2.4, 0.03, -0.05, 0.01])
SCALE = np.array([1.0, 1.0, 1.004, 1.008, 0.996, 1.0])
STEP = np.array([ft.FORCE_STEP_N] * 3 + [ft.MOMENT_STEP_NM] * 3)
SWING_N, SWING_HZ, SWING_FADES_S = 0.6, 1.4, 0.35
# The push plate: its mass and centroid, where the cord of a weight leaves its hole (station dynamics.hole_mm), the sand.
PUSH_KG, PUSH_CENTROID_MM, PUSH_HANGS_MM = CASES["d50_a90_v30"].plate.mass, (-6.0, 0.4, 92.0), (-5.0, 0.0, 100.0)
SAND_FACTOR, SAND_SPREAD, STARTS_WITHIN_MM = 1.25, 0.03, 4.0
STROKES_M = np.linspace(0.0, 0.1, 51)


class VirtualSand:
    """What the sand does to the push plate while the arm goes through one of the pushes."""

    def __init__(self, place, seed=1):
        self.place, self._random = place, random.Random(seed)
        by_depth = {(case.depth, case.rake_deg): case for case in CASES.values()}
        self._cases = {rake: by_depth[0.05, rake] for rake in (90.0, 60.0)}
        self._curves = {key: hand.curves(case, STROKES_M) for key, case in by_depth.items()}
        self._factor = None

    def wrench(self, q):
        """In S; zeros while the plate is out of the sand."""
        errors = {rake: arm_path.lean_error_deg(case, self.place, q) for rake, case in self._cases.items()}
        rake = min(errors, key=errors.get)
        x, _, z = arm_path.tips(self._cases[rake], self.place, q)[0]
        if z >= 0.0 or errors[rake] > 5.0:
            self._factor = None
            return np.zeros(6)
        if self._factor is None:
            self._factor = SAND_FACTOR * self._random.gauss(1.0, SAND_SPREAD)
        depth = 0.03 if -z < 0.04 else 0.05
        share = self._factor * min(1.0, (-z / depth) ** 2) * min(1.0, max(0.0, 1e3 * x) / STARTS_WITHIN_MM)
        horizontal, vertical, moment = (share * float(np.interp(x, STROKES_M, self._curves[depth, rake][key])) for key in "HVM")
        lean = math.radians(rake)
        return np.array([vertical * math.cos(lean) - horizontal * math.sin(lean), 0.0,
                         -horizontal * math.cos(lean) - vertical * math.sin(lean), 0.0, -moment, 0.0])


def rpy_deg(rotation):
    """The controller's orientation angles of a rotation matrix; inverse of ft.rotation_from_rpy."""
    return (math.degrees(math.atan2(rotation[2, 1], rotation[2, 2])),
            math.degrees(math.asin(max(-1.0, min(1.0, -rotation[2, 0])))),
            math.degrees(math.atan2(rotation[1, 0], rotation[0, 0])))


class VirtualSensor:
    def __init__(self, seed=1, hook_g=0.0, swing_s=SWING_FADES_S):
        self.active, self.hook_g, self.swing_s = 1, hook_g, swing_s
        self.zero, self.scale = ZERO.copy(), SCALE.copy()
        self.config = [24, 0, 0, 0]
        self.mount_perforated_plate()
        self._random, self._lock = random.Random(seed), threading.Lock()
        self._loads, self._hung_at, self._seat = (), time.monotonic() - 60.0, np.zeros(6)
        self._read_at = datetime.min

    def mount_perforated_plate(self):
        self.plate_kg, self.centroid_mm, self.hangs_mm, self.sand = PLATE_KG, CENTROID_MM, (0.0, 0.0, 30.0), None

    def mount_push_plate(self, place):
        """The push plate in place of the perforated one, with the sand box at ``place``."""
        self.plate_kg, self.centroid_mm, self.hangs_mm, self.sand = PUSH_KG, PUSH_CENTROID_MM, PUSH_HANGS_MM, VirtualSand(place)

    def hang(self, *loads):
        """``(grams, (x, y))`` each; nothing takes every weight off."""
        with self._lock:
            self._loads = tuple(theory.Load((grams + self.hook_g) / 1000.0, float(x), float(y)) for grams, (x, y) in loads if grams)
            self._hung_at = time.monotonic()
            # Every hanging sits a little differently.
            self._seat = np.array([self._random.gauss(0.0, spread) for spread in (0.01, 0.01, 0.015, 0.001, 0.001, 0.0005)])

    @property
    def loads(self):
        return self._loads

    def wrench(self, q):
        """The undisturbed action on the sensor in S, with zero and plate."""
        pull = ft.gravity_in_sensor(q, FRAME.psi0_deg, ft.GRAVITY_M_S2)
        total = np.concatenate([self.plate_kg * pull, np.cross(np.array(self.centroid_mm) / 1000.0, self.plate_kg * pull)])
        if self.sand is not None:
            total += self.sand.wrench(q)
        with self._lock:
            for load in self._loads:
                force = load.mass_kg * pull
                total += np.concatenate([force, np.cross((np.array([load.x_mm, load.y_mm, 0.0]) + self.hangs_mm) / 1000.0, force)])
            seat = self._seat if self._loads else 0.0
        return total * self.scale + self.zero + seat

    def fields(self, q):
        """What goes into a 20004 frame."""
        since = time.monotonic() - self._hung_at
        wrench = self.wrench(q)
        wrench[2] += SWING_N * math.exp(-since / self.swing_s) * math.sin(2 * math.pi * SWING_HZ * since)
        raw = FRAME.to_raw(wrench) + np.array([self._random.gauss(0.0, 0.25 * step) for step in STEP])
        pose = forward_kinematics(q)
        return {"ft_sensor_active": self.active, "ft_sensor_raw_data": (np.round(raw / STEP) * STEP).tolist(),
                "flange_cur_pos": [*pose.point("flange").tolist(), *rpy_deg(ft.flange_rotation(q))]}

    def still_reading(self, q, *loads, samples=100):
        """What fr5desk.sensing would read with these weights in this pose, without the waiting."""
        from fr5desk.sensing import Reading

        self.hang(*loads)
        self._hung_at -= 60.0           # no swinging
        self._read_at = max(datetime.now(), self._read_at + timedelta(milliseconds=1))      # no two at the same time
        noise = np.array([[self._random.gauss(0.0, 0.25 * step) for step in STEP] for _ in range(samples)])
        raw = np.round((FRAME.to_raw(self.wrench(q)) + noise) / STEP) * STEP
        return Reading(tuple(raw.mean(axis=0).tolist()), tuple(raw.std(axis=0).tolist()), tuple(q),
                       tuple(self.fields(q)["flange_cur_pos"]), samples, 1.0,
                       self._read_at.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3])


def taught(station, sensor, attachment=None):
    """The teacher's procedure with every reading of ``sensor`` in it, for the plate that is mounted on it."""
    from fr5desk import calibration

    procedure = calibration.Procedure(station, "test", sensor.config, attachment=attachment or calibration.HOLES)
    for key in calibration.KEYS:
        loads = [(calibration.SIGN_G, (0, 0))] if key == calibration.SIGN_KEY else []
        procedure.add(key, sensor.still_reading(procedure.pose_of(key).q_deg, *loads))
    sensor.hang()
    sensor._hung_at -= 60.0
    return procedure
