"""The desk backend in-process on the virtual controller, for the frontend test and the screenshot tool.

``DeskHarness`` serves :func:`fr5desk.api.create_app` on a free 127.0.0.1 port from its own event-loop
thread, with a :class:`fr5desk.motion.Motion` on tests/_virtual_controller.py (the virtual arm
starts at the start pose of condition B). ``walk`` drives the experiment-2 steps over HTTP the way
the page would; ``run_trajectory`` holds the run button over a WebSocket of its own, so call it
before a page opens the control connection. Needs aiohttp and the vendor SDK.
"""

import asyncio
import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from _support import REPO_ROOT
from _virtual_controller import PATIENT_STATION, VirtualArm, VirtualController, patient_frames

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

START_B = [6.545, -59.43, 35.74, -67.68, -85.87, -136.24]
TOKEN = "harness-token"
STATION_TOML = """
[station]
id = "03"
institution = "力学实验教学中心"

[robot]
enabled = true
ip = "127.0.0.1"
restore_manual_on_exit = false
""" + PATIENT_STATION
QUIZ = {"q1": "a", "q2": "b", "q3": "a", "q4": "b"}
ORDER = ("prepare", "condition", "handcalc", "theory", "simulation", "real", "compare", "report")


class DeskHarness:
    def __init__(self, root: Path = None, station_toml: str = STATION_TOML):
        from fr5desk import api, station as station_module
        from fr5desk.backend import motion_settings
        from fr5desk.motion import Motion
        from fr5lab.robot.state import StateReader

        self.preset = "B"
        self._tmp = None if root is not None else tempfile.TemporaryDirectory(prefix="fr5desk_harness_")
        self.root = Path(root or self._tmp.name)
        self.root.mkdir(parents=True, exist_ok=True)
        station_path = self.root / "station.toml"
        station_path.write_text(station_toml, encoding="utf-8")
        self._patience = patient_frames()
        self._patience.start()
        self.controller = VirtualController(q=START_B)
        self.virtual_arm = VirtualArm(self.controller)

        def factory(current):
            return Motion(motion_settings(current, shell_attached=False),
                          reader_factory=lambda ip: StateReader(ip, self.controller.port, timeout_s=1.0),
                          connect=lambda ip: self.virtual_arm)

        self.desk = api.DeskApp(station_module.load(station_path), factory, TOKEN, sessions_root=self.root / "sessions")
        self.app = api.create_app(self.desk)
        self.loop = asyncio.new_event_loop()
        self.port = None
        self._closed = False
        self._ready = threading.Event()
        self._runner = None
        threading.Thread(target=self._serve, name="desk-harness", daemon=True).start()
        if not self._ready.wait(15):
            raise RuntimeError("desk harness did not start")

    # --- server --------------------------------------------------------------------------------

    def _serve(self) -> None:
        from aiohttp import web

        asyncio.set_event_loop(self.loop)
        self._runner = web.AppRunner(self.app, access_log=None)
        self.loop.run_until_complete(self._runner.setup())
        site = web.TCPSite(self._runner, "127.0.0.1", 0)
        self.loop.run_until_complete(site.start())
        self.port = self._runner.addresses[0][1]
        self._ready.set()
        self.loop.run_forever()

    def close(self) -> None:
        """Again does nothing, for a test that closes it before its cleanup does."""
        if self._closed:
            return
        self._closed = True
        asyncio.run_coroutine_threadsafe(self._runner.cleanup(), self.loop).result(30)
        # A worker thread may still add its last records; the caller deletes the directory next.
        asyncio.run_coroutine_threadsafe(self.loop.shutdown_default_executor(), self.loop).result(30)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.controller.close()
        self._patience.stop()
        if self._tmp is not None:
            self._tmp.cleanup()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def page_url(self) -> str:
        return f"{self.base}/#token={TOKEN}"

    # --- HTTP ----------------------------------------------------------------------------------

    def get(self, path: str) -> dict:
        with urllib.request.urlopen(self.base + path, timeout=30) as response:
            return json.load(response)

    def post(self, path: str, body: dict = None, expect=(200, 202)) -> dict:
        request = urllib.request.Request(self.base + path, data=json.dumps(body or {}).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "X-FR5-Token": TOKEN})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                status, data = response.status, json.load(response)
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read().decode()
            data = json.loads(text or "{}") if error.headers.get_content_type() == "application/json" else {"error": text}
        if status not in expect:
            raise AssertionError(f"POST {path} -> {status}: {data}")
        return data

    def wait_state(self, predicate, timeout_s: float = 60.0) -> dict:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            state = self.get("/api/state")
            if predicate(state):
                return state
            time.sleep(0.1)
        raise AssertionError("timed out waiting for the desk state")

    # --- experiment 2 --------------------------------------------------------------------------

    def begin(self, experiment: str, students=()) -> dict:
        """The first step of an experiment, for a group that has done nothing yet."""
        self.post("/api/experiment", {"experiment": experiment})
        self.post("/api/session", {"all": True})
        return self.post("/api/students", {"students": list(students)})

    def walk(self, until: str, preset: str = "B", students=("2026101", "2026102")) -> dict:
        """Begin and finish every step before ``until`` (one of ORDER, or "end")."""
        self.preset = preset
        self.begin("e2", students)
        return self.walk_on(until)

    def walk_on(self, until: str, skip=()) -> dict:
        """Finish the steps before ``until`` that are not done yet (but for ``skip``), then make ``until`` current."""
        from fr5desk import kinematics
        from fr5lab.experiments.kinematics import handcalc

        actions = {
            "prepare": lambda: self.post("/api/e2/quiz", {"answers": QUIZ}),
            "condition": lambda: self.post("/api/e2/condition", {"preset": self.preset}),
            "handcalc": lambda: self._handcalc(kinematics, handcalc),
            "theory": lambda: self.post("/api/e2/theory"),
            "simulation": self._simulation,
            "real": self.run_trajectory,
            "compare": lambda: self.get("/api/state"),              # being there is all there is to do
            "report": lambda: self.post("/api/e2/results/export"),
        }
        stop = ORDER.index(until) if until in ORDER else len(ORDER)
        state = self.get("/api/state")
        for key in ORDER[:stop]:
            if key in skip or next(item for item in state["steps"] if item["key"] == key)["done"]:
                continue
            if key in ("real", "compare", "report"):
                self.post("/api/step", {"step": key})
            state = actions[key]()
        if until in ORDER:
            state = self.post("/api/step", {"step": until})
        return state

    def _handcalc(self, kinematics, handcalc) -> dict:
        session = self.desk.session
        answers = handcalc.answers(kinematics.planned(session).trajectory, kinematics._question(session).index,
                                   kinematics.POINT)
        values = {key: [float(x) for x in (value if hasattr(value, "__len__") else [value])]
                  for key, value in answers.items()}
        return self.post("/api/e2/handcalc", {"values": values})

    def _simulation(self) -> dict:
        self.post("/api/e2/simulation")
        # The state changes a little before the last records are written and other work is allowed again.
        return self.wait_state(lambda s: (s["simulation"] or {}).get("state") in ("done", "failed") and not s["busy"], 120)

    def run_trajectory(self) -> dict:
        """Prepare, move to the start and run the trajectory once, holding over a WebSocket of our own."""
        future = asyncio.run_coroutine_threadsafe(self._hold_run(), self.loop)
        future.result(90)
        return self.wait_state(lambda s: any(run.get("outcome") == "completed" for run in s["real"]["runs"]))

    async def _hold_run(self) -> None:
        import aiohttp

        async with aiohttp.ClientSession() as client:
            async with client.ws_connect(f"{self.base}/ws") as ws:
                await ws.send_json({"type": "auth", "token": TOKEN})
                hello = await ws.receive_json(timeout=5)
                assert hello["data"]["control"], hello
                await asyncio.to_thread(self.post, "/api/e2/real/prepare")
                await asyncio.to_thread(self.post, "/api/e2/real/arm", {"phase": "start"})
                await self._hold(ws, lambda s: s["real"]["phase"] == "at_start")
                await asyncio.to_thread(self.post, "/api/e2/real/arm", {"phase": "trajectory"})
                runs = len(self.desk.session.real_runs())
                await self._hold(ws, lambda s: len(s["real"]["runs"]) > runs, 30)

    async def _hold(self, ws, predicate, timeout_s: float = 20.0) -> None:
        await ws.send_json({"type": "hold", "data": {"down": True}})
        deadline = time.monotonic() + timeout_s
        try:
            while time.monotonic() < deadline:
                await ws.send_json({"type": "beat"})
                await asyncio.sleep(0.05)
                if predicate(self.desk.snapshot()):
                    return
            raise AssertionError("hold timed out")
        finally:
            await ws.send_json({"type": "hold", "data": {"down": False}})

