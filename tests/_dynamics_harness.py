"""The desk backend with experiment 3 on the virtual controller, force sensor and sand; see tests/_statics_harness.py.

``push`` goes through a push the way the page does, which takes as long as on the real arm; ``fill`` puts
readings and pushes into the records without the way over the arm, for tests of what comes after them.
"""

import asyncio
from datetime import datetime, timedelta

import numpy as np

from _desk_harness import STATION_TOML
from _statics_harness import StaticsHarness, wait
from _virtual_controller import make_frame
from _virtual_sensor import taught
from fr5desk.calibration import PUSH

QUIZ = {"q1": "b", "q2": "a", "q3": "b", "q4": "c"}
ORDER = ("prepare", "condition", "handcalc", "theory", "simulation", "real", "compare", "report")
PAIR = ["d50_a90_v30", "d50_a60_v30"]       # both are in every version of the library
ANALYSIS = "水平阻力的实测值比理论大约 25%，仿真更接近实测；倾角减小后水平阻力明显变小。误差主要来自沙面刮平的程度和沙的密实度。"


class DynamicsHarness(StaticsHarness):
    def __init__(self, root=None, station_toml=STATION_TOML, calibrated=True, quick=True):
        super().__init__(root, station_toml, calibrated=False, quick=quick)
        self.sensor.mount_push_plate(self.desk.place)
        if calibrated:
            self.install_calibration()

    def install_calibration(self):
        stored = taught(self.desk.station, self.sensor, PUSH).store(self.desk.calibration_root(PUSH))
        self.desk.use_calibration()
        self.sensor.mount_push_plate(self.desk.place)       # the box stands where the arm now goes
        return stored

    def teach(self, plate=PUSH):
        return super().teach(plate)

    # --- the students --------------------------------------------------------------------------

    def walk(self, until, students=("2026101", "2026102"), pair=PAIR):
        self.pair = list(pair)
        self.post("/api/session", {"students": list(students), "experiment": "e3"})
        return self.walk_on(until)

    def walk_on(self, until, skip=()):
        actions = {
            "prepare": lambda: self.post("/api/e3/quiz", {"answers": QUIZ}),
            "condition": lambda: self.post("/api/e3/condition", {"cases": self.pair}),
            "handcalc": self._handcalc,
            "theory": lambda: self.post("/api/e3/theory"),
            "simulation": self._simulation,
            "real": self.fill,
            "compare": lambda: self.post("/api/e3/compare/analysis", {"text": ANALYSIS}),
            "report": lambda: self.post("/api/e3/report/export"),
        }
        state = self.get("/api/state")
        for key in ORDER[:ORDER.index(until) if until in ORDER else len(ORDER)]:
            if key in skip or next(item for item in state["steps"] if item["key"] == key)["done"]:
                continue
            if ORDER.index(key) >= ORDER.index("real"):
                self.post("/api/step", {"step": key})
            state = actions[key]()
        return self.post("/api/step", {"step": until}) if until in ORDER else state

    def _handcalc(self):
        from fr5desk import dynamics
        from fr5lab.experiments.dynamics import handcalc

        answers = handcalc.answers(handcalc.asked_case(dynamics.chosen(self.desk.session)))
        return self.post("/api/e3/handcalc", {"values": {key: [float(v) for v in value] for key, value in answers.items()}})

    def _simulation(self):
        self.post("/api/e3/simulation")
        return self.wait_state(lambda s: (s["simulation"] or {}).get("state") in ("done", "failed") and not s["busy"], 60)

    # --- at the arm, over HTTP -----------------------------------------------------------------

    def stage(self, state=None):
        measure = (state or self.get("/api/state"))["measure"]
        return measure["cases"][measure["active"]]["stage"]

    def to_start(self):
        self.post("/api/e3/real/prepare")
        return self.move("/api/e3/real/arm", {"phase": "start"})

    def take(self, weight=False):
        """The reading that comes next; ``weight``: with the kilogram in the hole."""
        self.sensor.hang(*([(1000, (0, 0))] if weight else []))
        state = self.read("/api/e3/reading", {})
        if weight:
            self.sensor.hang()
            wait(lambda: self.desk.loaded() is None)
        return state

    def checked(self):
        """At the start of the active case, self check passed, sand level."""
        self.to_start()
        self.take()
        self.take(weight=True)
        return self.post("/api/e3/levelled")

    def push(self, path="/api/e3/real/arm", body=None, **changed):
        """The active push from its start; ``until`` ends holding the button early."""
        changed.setdefault("until", lambda state: not state["status"]["armed"] and not state["status"]["moving"])
        asyncio.run_coroutine_threadsafe(self._move(path, body or {"phase": "push"}, **changed), self.loop).result(60)
        return self.wait_state(lambda state: not state["status"]["moving"] and not state["status"]["armed"] and not self._pushing(state), 10)

    @staticmethod
    def _pushing(state):
        """The records do not hold the result of the last push yet."""
        cases = (state["measure"] or {"cases": {}})["cases"].values()
        return any(run["state"] == "running" for case in cases for run in case["runs"])

    def deep(self, state):
        """The tip is well into the sand and moving."""
        from fr5desk import pushing

        q = state["status"]["q_deg"]
        if q is None or not state["status"]["moving"]:
            return False
        x, _, z = pushing.arm_path.tips(pushing.CASES[PAIR[0]], self.desk.place, np.array(q))[0]
        return z < -0.045 and x > 0.015

    def lift(self, path="/api/e3/lift", **changed):
        return self.push(path, {"phase": "lift"}, **changed)

    # --- and without it ------------------------------------------------------------------------

    def fill(self, until=None):
        """Every reading and push the page asks for, until ``until(state)``."""
        from fr5desk import dynamics, pushing

        desk = self.desk
        while True:
            state = self.get("/api/state")
            if state["measure"]["complete"] or until is not None and until(state):
                break
            case, step = dynamics.active(desk.session), self.stage(state)
            push = pushing.planned(case, desk.place)
            if step == "level":
                dynamics.confirm_level(desk.session)
            elif step == "push":
                self.fill_push(case, push)
            else:
                pose = push.trajectory.q_deg[-1 if step == "after" else 0]
                reading = self.sensor.still_reading(pose, *([(1000, (0, 0))] if step == "check" else []))
                dynamics.add_reading(desk.session, desk.station, step, reading, desk.calibration)
        self.sensor.hang()
        self.sensor._hung_at -= 60.0
        self.push_state()
        return self.get("/api/state")

    def fill_push(self, case, push):
        from fr5desk import dynamics

        desk, run_dir = self.desk, self.desk.session.next_run_dir()
        dynamics.begin_push(desk.session, case, run_dir, desk.place)
        dynamics.finish_push(desk.session, desk.session.fingerprint, Pushed(run_dir, frames(self.sensor, push.trajectory)), desk.calibration)

    def push_state(self):
        asyncio.run_coroutine_threadsafe(self.desk.push_state(), self.loop).result(10)


class Pushed:
    """What the motion layer reports of a push that went through."""

    outcome, reason, started_at, moved = "completed", "轨迹执行完成", "", True

    def __init__(self, run_dir, recorded):
        self.run_dir, self.frames = run_dir, recorded


def frames(sensor, trajectory, every=4):
    """The 20004 frames of a trajectory, one for every fourth point."""
    from fr5lab.robot.state import decode_frame

    sensor.hang()
    sensor._hung_at -= 60.0
    began, result = datetime(2026, 12, 17, 18, 30), []
    for index, q in enumerate(trajectory.q_deg[::every]):
        since = index * every * trajectory.sample_period
        result.append(decode_frame(make_frame(index, began + timedelta(seconds=round(since, 3)), q, **sensor.fields(q)), since))
    return result
