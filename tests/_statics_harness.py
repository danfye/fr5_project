"""The desk backend with experiment 1 on the virtual controller and force sensor; see tests/_desk_harness.py.

``install_calibration`` puts a teacher's calibration of the virtual sensor into the work directory without
moving the arm; ``teach`` goes through the teacher's procedure over HTTP. ``walk`` takes the students' steps,
hanging the weights the page asks for. Readings take a fraction of a second here (:data:`QUICK`).
"""

import asyncio
import json
import time
from unittest import mock

from _desk_harness import STATION_TOML, TOKEN, DeskHarness
from _virtual_sensor import VirtualSensor, taught
from fr5desk.calibration import HOLES
from fr5lab import ft

QUIZ = {"q1": "a", "q2": "b", "q3": "c", "q4": "a", "q5": "b"}
ORDER = ("prepare", "condition", "handcalc", "theory", "simulation", "calibration", "real", "compare", "report")
ANALYSIS = "主矢的误差不超过 0.1 N，与传感器的分辨力相当；作用点的偏差约 1 mm，主要来自挂孔间隙和力矩通道的比例误差。"
QUICK = {"QUIET_FOR_S": 0.3, "READ_FOR_S": 0.3}


class StaticsHarness(DeskHarness):
    def __init__(self, root=None, station_toml=STATION_TOML, calibrated=True, quick=True):
        super().__init__(root, station_toml)
        self.controller.sensor = self.sensor = VirtualSensor(swing_s=0.1 if quick else 0.35)
        self.virtual_arm.move_rate_deg_s = 120.0 if quick else 25.0
        self._quick = mock.patch.multiple(ft, **QUICK) if quick else None
        if quick:
            self._quick.start()
        if calibrated:
            self.install_calibration()

    def close(self):
        super().close()
        if self._quick is not None:
            self._quick.stop()
            self._quick = None

    # --- the teacher ---------------------------------------------------------------------------

    def install_calibration(self):
        stored = taught(self.desk.station, self.sensor).store(self.desk.calibration_root(HOLES))
        self.desk.use_calibration()
        return stored

    def teach(self, plate=HOLES):
        """The whole procedure in maintenance mode; the state before the calibration is adopted."""
        self.post("/api/maintenance/enter")
        self.post("/api/e1/real/prepare")
        state = self.post("/api/maintenance/calibration/begin", {"plate": plate.key})
        while state["procedure"]["next"]:
            key = state["procedure"]["next"]
            self.sensor.hang(*([(1000, (0, 0))] if key == "weight" else []))
            if not state["status"]["sensor"]["at_pose"]:
                self.move("/api/maintenance/calibration/arm")
            state = self.read("/api/maintenance/calibration/reading", {})
        self.sensor.hang()
        return state

    # --- moving and reading --------------------------------------------------------------------

    def move(self, path="/api/e1/real/arm", body=None, **changed):
        """Arm the move and hold the button until the arm is there; ``changed`` as in :meth:`_move`."""
        asyncio.run_coroutine_threadsafe(self._move(path, body, **changed), self.loop).result(60)
        if changed:
            return self.wait_state(lambda state: not state["status"]["moving"], 10)
        return self.wait_state(lambda state: not state["status"]["moving"] and state["status"]["sensor"]["at_pose"], 10)

    async def _move(self, path, body=None, armed=None, until=lambda state: state["status"]["phase"] == "at_start" and not state["status"]["armed"]):
        """``armed()`` runs between arming and the press; the button is let go once ``until`` is true."""
        import aiohttp

        async with aiohttp.ClientSession() as client:
            async with client.ws_connect(f"{self.base}/ws") as ws:
                await ws.send_json({"type": "auth", "token": TOKEN})
                await ws.receive_json(timeout=5)
                await asyncio.to_thread(self.post, path, body)
                if armed is not None:
                    await asyncio.to_thread(armed)
                await self._hold(ws, until, 50)

    def read(self, path, body):
        self.post(path, body)
        return self.wait_state(lambda state: not state["busy"], 20)

    def hang(self, loads):
        """The weights as a snapshot lists them."""
        self.sensor.hang(*self._weights(loads))

    def _weights(self, loads):
        return [(1000 * load["mass_kg"] - self.sensor.hook_g, load["hole"]) for load in loads]

    def take(self, part, until=None):
        """Every reading of ``calibration`` or ``measure`` the page asks for, until the key ``until`` is next."""
        state = self.get("/api/state")
        while state[part]["next"] not in (None, until):
            step = next(item for item in state[part]["steps"] if item["key"] == state[part]["next"])
            self.hang(step["loads"])
            before = state[part]["next"]
            state = self.read("/api/e1/reading", {"key": before})
            assert state[part]["next"] != before, state["messages"][-2:]
        return state

    def fill(self, part, until=None):
        """The same readings without the way over the arm: at once, for tests of what comes after them."""
        from fr5desk import statics
        from fr5lab.experiments.statics.presets import MEASURE_POSE_DEG

        desk = self.desk
        while (state := self.get("/api/state"))[part]["next"] not in (None, until):
            step = next(item for item in state[part]["steps"] if item["key"] == state[part]["next"])
            reading = self.sensor.still_reading(MEASURE_POSE_DEG, *self._weights(step["loads"]))
            if part == "calibration":
                statics.add_calibration(desk.session, desk.station, step["key"], reading, desk.calibration)
            else:
                statics.add_measurement(desk.session, desk.station, step["key"], reading, desk.calibration)
        self.sensor.hang()
        self.sensor._hung_at -= 60.0
        self.push()
        return self.get("/api/state")

    def push(self):
        """The state to the page, after a change that did not come over HTTP."""
        asyncio.run_coroutine_threadsafe(self.desk.push_state(), self.loop).result(10)

    # --- the students --------------------------------------------------------------------------

    def walk(self, until, students=("2026101", "2026102")):
        self.post("/api/session", {"students": list(students), "experiment": "e1"})
        return self.walk_on(until)

    def walk_on(self, until, skip=()):
        actions = {
            "prepare": lambda: self.post("/api/e1/quiz", {"answers": QUIZ}),
            "condition": lambda: self.post("/api/e1/condition", self.get("/api/state")["form"]["default"]),
            "handcalc": self._handcalc,
            "theory": lambda: self.post("/api/e1/theory"),
            "simulation": self._simulation,
            "calibration": self.calibrate,
            "real": self.measure,
            "compare": lambda: self.post("/api/e1/compare/analysis", {"text": ANALYSIS}),
            "report": lambda: self.post("/api/e1/report/export"),
        }
        state = self.get("/api/state")
        for key in ORDER[:ORDER.index(until) if until in ORDER else len(ORDER)]:
            if key in skip or next(item for item in state["steps"] if item["key"] == key)["done"]:
                continue
            if ORDER.index(key) >= ORDER.index("calibration"):
                self.post("/api/step", {"step": key})
            state = actions[key]()
        return self.post("/api/step", {"step": until}) if until in ORDER else state

    def _handcalc(self):
        from fr5desk import statics
        from fr5lab.experiments.statics import handcalc

        answers = handcalc.answers(statics.planned(self.desk.session))
        return self.post("/api/e1/handcalc", {"values": {key: [float(v) for v in value] for key, value in answers.items()}})

    def _simulation(self):
        self.post("/api/e1/simulation")
        return self.wait_state(lambda s: (s["simulation"] or {}).get("state") in ("done", "failed") and not s["busy"], 60)

    def to_pose(self):
        state = self.post("/api/e1/real/prepare")
        return state if state["status"]["sensor"]["at_pose"] else self.move()

    def calibrate(self, answers=True):
        self.to_pose()
        state = self.take("calibration")
        return self.answer() if answers else state

    def answer_values(self):
        """What the students should find from their readings."""
        from fr5desk import statics
        from fr5lab.experiments.statics import calibration

        session, station = self.desk.session, self.desk.station
        return calibration.results(statics._calibration_wrenches(session), *statics._constants(session, station))

    def answer(self):
        return self.post("/api/e1/calibration/answers", {"values": {key: round(value, 4) for key, value in self.answer_values().items()}})

    def measure(self):
        self.to_pose()
        return self.take("measure")


def show(state, *path):
    """Part of a state as text, for a failing test."""
    for key in path:
        state = state[key]
    return json.dumps(state, ensure_ascii=False, indent=1)


def wait(predicate, timeout_s=10.0):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False
