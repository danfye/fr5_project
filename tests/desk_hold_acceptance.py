"""Scripted hold-to-run acceptance of the desk backend on a real arm (a tool, not a unit test; UI spec §13).

    python tests/desk_hold_acceptance.py --station STATION.toml --out OUT_DIR [--only runs,release,...]

Plays the shell: starts ``python -m fr5desk.backend --shell-pipe`` with a token, writes a shell
heartbeat to its stdin every 100 ms and holds the run button over the control WebSocket with a
page heartbeat every 50 ms, exactly as the page does. Scenarios (each starts from the start pose,
reached by holding through the "move to start" phase):

- ``runs``: presets A and B, three complete runs each.
- ``release``: B, release the button 1.0 s into the trajectory.
- ``page_beat``: B, keep the button down but stop the page heartbeat at 1.0 s.
- ``shell_beat``: B, stop the shell heartbeat at 1.0 s (stdin stays open).
- ``shell_eof``: B with 6 s (slow), close the backend's stdin at 1.5 s, as when the shell is killed.
- ``backend_kill``: B with 6 s, ``kill -9`` the backend at 1.5 s, then send ServoMoveEnd and StopMotion
  the way the shell does, and watch the arm on 20004.

Every stop's ``stop.json`` (reason, release-to-ramp latency, stop time) is collected into
OUT_DIR/summary.json with the run directories. The station file must enable the robot; the backend
restores manual mode and disables the arm on exit when the station says so. Only run this with a
cleared workspace and the emergency stop in reach.
"""

import argparse
import asyncio
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import aiohttp

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src" / "desk"))

from fr5desk.backend import SHELL_PREFIX  # noqa: E402
from fr5lab.experiments.kinematics import handcalc, presets  # noqa: E402

TOKEN = "acceptance-" + os.urandom(6).hex()
QUIZ = {"q1": "a", "q2": "b", "q3": "a"}
SCENARIOS = ("runs", "release", "page_beat", "shell_beat", "shell_eof", "backend_kill")


class Backend:
    """The backend child process with the shell side of its pipes."""

    def __init__(self, station: Path, work: Path):
        env = dict(os.environ, FR5DESK_TOKEN=TOKEN, PYTHONPATH=str(REPO / "src" / "desk"))
        self.log = (work / "backend.log").open("a", encoding="utf-8")
        self.process = subprocess.Popen(
            [sys.executable, "-m", "fr5desk.backend", "--shell-pipe", "--port", "0", "--work-dir", str(work),
             "--station", str(station)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, env=env,
            text=True, bufsize=1)
        self.port = None
        for line in self.process.stdout:
            if line.startswith(SHELL_PREFIX) and json.loads(line[len(SHELL_PREFIX):]).get("type") == "ready":
                self.port = json.loads(line[len(SHELL_PREFIX):])["port"]
                break
        if self.port is None:
            raise RuntimeError("backend did not start; see backend.log")
        threading.Thread(target=lambda: [None for _ in self.process.stdout], daemon=True).start()
        self.beating = threading.Event()
        self.beating.set()
        self._lock = threading.Lock()
        threading.Thread(target=self._beat, daemon=True).start()

    def _beat(self) -> None:
        while self.process.poll() is None:
            if self.beating.is_set():
                self.send({"type": "beat"})
            time.sleep(0.1)

    def send(self, message: dict) -> None:
        with self._lock:
            try:
                self.process.stdin.write(json.dumps(message) + "\n")
                self.process.stdin.flush()
            except (BrokenPipeError, ValueError, OSError):
                pass

    def eof(self) -> None:
        with self._lock:
            self.process.stdin.close()

    def stop(self) -> int:
        if self.process.poll() is None:
            self.eof()
        try:
            return self.process.wait(30)
        except subprocess.TimeoutExpired:
            self.process.kill()
            return self.process.wait()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"


class Driver:
    def __init__(self, backend: Backend, client: aiohttp.ClientSession):
        self.backend, self.client = backend, client
        self.ws = None
        self.page_beats = True

    async def post(self, path: str, body: dict = None, expect=(200, 202)) -> dict:
        async with self.client.post(self.backend.base + path, json=body or {}, headers={"X-FR5-Token": TOKEN}) as r:
            data = await r.json()
            if r.status not in expect:
                raise RuntimeError(f"POST {path} -> {r.status}: {data.get('error', data)}")
            return data

    async def state(self) -> dict:
        async with self.client.get(self.backend.base + "/api/state") as response:
            return await response.json()

    async def wait(self, predicate, timeout_s: float = 60.0) -> dict:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            state = await self.state()
            if predicate(state):
                return state
            await asyncio.sleep(0.1)
        raise TimeoutError("desk state did not change as expected")

    async def connect(self) -> None:
        self.ws = await self.client.ws_connect(self.backend.base.replace("http", "ws") + "/ws")
        await self.ws.send_json({"type": "auth", "token": TOKEN})
        hello = await self.ws.receive_json(timeout=5)
        if not hello["data"]["control"]:
            raise RuntimeError("no control connection")
        asyncio.create_task(self._drain())

    async def _drain(self) -> None:
        async for _ in self.ws:
            pass

    async def condition(self, preset: str, duration_s: float = None, group: str = "1") -> None:
        """Choose the condition and finish hand calculation, theory and simulation for it."""
        state = await self.post("/api/e2/condition", {"preset": preset, "duration_s": duration_s})
        done = {step["key"]: step["done"] for step in state["steps"]}
        if not done["handcalc"]:
            item = presets.check(presets.condition(preset, None, duration_s, None))
            question = handcalc.question(item.trajectory, group)
            values = {key: [float(x) for x in (value if hasattr(value, "__len__") else [value])]
                      for key, value in handcalc.answers(item.trajectory, question.index).items()}
            await self.post("/api/e2/handcalc", {"values": values})
        if not done["theory"]:
            await self.post("/api/e2/theory")
        if not done["simulation"]:
            await self.post("/api/e2/simulation")
            state = await self.wait(lambda s: (s["simulation"] or {}).get("state") in ("done", "failed"), 120)
            if state["simulation"]["state"] != "done":
                raise RuntimeError(f"simulation failed: {state['simulation']}")
        await self.post("/api/step", {"step": "real"})

    async def hold(self, until, timeout_s: float, release_after_s: float = None, action=None) -> float:
        """Hold the run button (page beats every 50 ms) until ``until(state)`` or ``release_after_s``.

        ``action`` runs once at ``release_after_s`` instead of the release (the button stays down).
        Returns the time the hold started (time.monotonic()).
        """
        await self.ws.send_json({"type": "hold", "data": {"down": True}})
        started = time.monotonic()
        acted = False
        try:
            while time.monotonic() - started < timeout_s:
                if self.page_beats:
                    await self.ws.send_json({"type": "beat"})
                await asyncio.sleep(0.05)
                elapsed = time.monotonic() - started
                if release_after_s is not None and elapsed >= release_after_s and not acted:
                    acted = True
                    if action is None:
                        return started
                    await action()
                if until is not None and until(await self.state()):
                    return started
            raise TimeoutError("hold timed out")
        finally:
            if not self.ws.closed:
                await self.ws.send_json({"type": "hold", "data": {"down": False}})
            self.page_beats = True

    async def to_start(self) -> None:
        await self.post("/api/e2/real/arm", {"phase": "start"})
        await self.hold(lambda s: s["real"]["phase"] == "at_start", 60)

    async def run(self, release_after_s: float = None, action=None, timeout_s: float = 30) -> dict:
        """Move to the start, then run the trajectory once; returns the new run summary."""
        await self.to_start()
        before = len((await self.state())["real"]["runs"])
        await self.post("/api/e2/real/arm", {"phase": "trajectory"})
        await self.hold(lambda s: len(s["real"]["runs"]) > before, timeout_s, release_after_s, action)
        state = await self.wait(lambda s: len(s["real"]["runs"]) > before, 30)
        return state["real"]["runs"][-1]


async def start_session(driver: Driver) -> None:
    await driver.post("/api/session", {"group": "1", "students": ["acceptance"]})
    await driver.post("/api/e2/quiz", {"answers": QUIZ})
    await driver.connect()


async def ready_arm(driver: Driver) -> None:
    state = await driver.post("/api/e2/real/prepare")
    real = state["real"]
    if real["needs_enable"] or real["needs_auto"]:
        state = await driver.post("/api/e2/real/enable")
    problems = state["real"]["preflight"] + state["real"]["reasons"]
    if problems:
        raise RuntimeError("arm not ready: " + "；".join(problems))


def collect(session_dir: Path, run: dict, out: Path, name: str) -> dict:
    source = session_dir / run["dir"]
    target = out / name
    shutil.copytree(source, target, dirs_exist_ok=True)
    stop = json.loads((source / "stop.json").read_text(encoding="utf-8")) if (source / "stop.json").exists() else None
    return {"name": name, "outcome": run["outcome"], "reason": run["reason"], "lag_ms": run.get("lag_ms"),
            "points": run.get("points"), "stop": stop}


async def scenarios(args, out: Path, summary: dict) -> None:
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    wanted = args.only.split(",") if args.only else SCENARIOS
    backend = Backend(args.station, work)
    summary["backend_port"] = backend.port
    try:
        async with aiohttp.ClientSession() as client:
            driver = Driver(backend, client)
            await start_session(driver)
            session_dir = Path((await driver.state())["session"]["dir"])
            summary["session"] = str(session_dir)
            if "runs" in wanted:
                for preset in ("A", "B"):
                    await driver.condition(preset)
                    await ready_arm(driver)
                    for index in range(1, 4):
                        run = await driver.run()
                        summary["results"].append(collect(session_dir, run, out, f"runs_{preset}_r{index}"))
                        print(summary["results"][-1]["name"], run["outcome"], run["reason"], flush=True)
            stops = [name for name in ("release", "page_beat", "shell_beat") if name in wanted]
            if stops:
                await driver.condition("B")
                await ready_arm(driver)

            async def stop_page_beats():
                driver.page_beats = False

            async def stop_shell_beats():
                backend.beating.clear()

            for name in stops:
                action = {"release": None, "page_beat": stop_page_beats, "shell_beat": stop_shell_beats}[name]
                run = await driver.run(release_after_s=1.0, action=action)
                backend.beating.set()
                summary["results"].append(collect(session_dir, run, out, f"stop_{name}"))
                print(name, run["outcome"], run["reason"], flush=True)
            if "shell_eof" in wanted:
                await driver.condition("B", duration_s=6.0)
                await ready_arm(driver)

                eof_at = []

                async def eof():
                    eof_at.append(time.monotonic())
                    backend.eof()

                try:
                    await driver.run(release_after_s=1.5, action=eof, timeout_s=10)
                except (TimeoutError, aiohttp.ClientError, ConnectionError, RuntimeError) as error:
                    summary["notes"].append(f"shell_eof: driver saw {type(error).__name__} after EOF (expected)")
                code = backend.process.wait(15)
                summary["shell_eof_backend_exit"] = code
                if eof_at:
                    summary["shell_eof_exit_s"] = round(time.monotonic() - eof_at[0], 3)
                runs = sorted((session_dir / "conditions").glob("*/real/*/stop.json"), key=lambda p: p.stat().st_mtime)
                if runs:
                    stop = json.loads(runs[-1].read_text(encoding="utf-8"))
                    shutil.copytree(runs[-1].parent, out / "stop_shell_eof", dirs_exist_ok=True)
                    summary["results"].append({"name": "stop_shell_eof", "stop": stop})
                    print("shell_eof", stop.get("reason"), flush=True)
    finally:
        backend.stop()
    if "backend_kill" in wanted:
        await backend_kill(args, out, summary)


async def backend_kill(args, out: Path, summary: dict) -> None:
    """kill -9 the backend mid-run, then the shell's emergency stop; the arm is watched on 20004."""
    from fr5desk import station as station_module
    from fr5desk.motion import emergency_stop
    from fr5lab.robot.arm import connect
    from fr5lab.robot.state import StateReader

    work = out / "work_kill"
    work.mkdir(parents=True, exist_ok=True)
    backend = Backend(args.station, work)
    robot_ip = station_module.load(args.station).robot_ip
    record = {"name": "backend_kill"}
    try:
        async with aiohttp.ClientSession() as client:
            driver = Driver(backend, client)
            await start_session(driver)
            await driver.condition("B", duration_s=6.0)
            await ready_arm(driver)

            async def kill():
                backend.process.send_signal(signal.SIGKILL)
                record["killed_at"] = time.time()

            try:
                await driver.run(release_after_s=1.5, action=kill, timeout_s=10)
            except Exception as error:      # the connection dies with the backend
                record["driver_error"] = type(error).__name__
        backend.process.wait(10)
        reader = StateReader(robot_ip).start()
        reader.wait_for_frame()
        record["before_stop"] = _arm_snapshot(reader)
        sent = time.time()
        record["emergency_stop"] = emergency_stop(robot_ip)[1]
        record["emergency_stop_s_after_kill"] = round(sent - record["killed_at"], 3)
        time.sleep(1.0)
        record["after_stop"] = _arm_snapshot(reader)
        # The shell's emergency stop only stops motion; leave the arm the way the backend would (manual, disabled).
        arm = connect(robot_ip)
        record["restore"] = {"Mode(1)": arm.Mode(1), "RobotEnable(0)": arm.RobotEnable(0)}
        arm.CloseRPC()
        time.sleep(0.5)
        record["restored"] = _arm_snapshot(reader)
        reader.stop()
    finally:
        backend.stop()
    summary["results"].append(record)
    print("backend_kill", json.dumps(record, ensure_ascii=False), flush=True)


def _arm_snapshot(reader) -> dict:
    frame = reader.latest()
    pkg = frame.pkg
    return {"robot_state": int(pkg.robot_state), "mode": int(pkg.robot_mode), "enabled": int(pkg.rbtEnableState),
            "fault": [int(pkg.main_code), int(pkg.sub_code)], "q_deg": [round(v, 3) for v in frame.value("jt_cur_pos")],
            "qd_deg_s": [round(v, 3) for v in frame.value("actual_qd")]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--station", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", default=None, help="comma-separated subset of " + ",".join(SCENARIOS))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "results": [], "notes": []}
    try:
        asyncio.run(scenarios(args, args.out, summary))
    finally:
        summary["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
