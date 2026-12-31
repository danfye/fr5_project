"""Scripted hold-to-run acceptance of the desk backend on a real arm (a tool, not a unit test; UI spec §13).

    python tests/desk_hold_acceptance.py --station STATION.toml --out OUT_DIR [--only runs,release,...]

Plays the shell: starts ``python -m fr5desk.backend --shell-pipe`` with a token, writes a shell
heartbeat to its stdin every 100 ms and holds the run button over the control WebSocket with a
page heartbeat every 50 ms, exactly as the page does. Scenarios (each starts from the start pose,
reached by holding through the "move to start" phase):

- ``start_release``: release the button five times on the way to a start pose (8° to 9.5° away on every
  joint), the first time as soon as the arm moves, then arrive; every move's 20004 data and stop commands
  are checked by ``check_start_moves``.
- ``second_connection``: a blocking MoveJ (blendT = -1, J1 10° back) on one XMLRPC connection and StopMotion
  1 s later on another: whether a stop gets through while a call hangs. Does not use the backend. Ctrl+C
  stops the arm.
- ``runs``: presets A, B and C, three complete runs each.
- ``release``: B, release the button 1.0 s into the trajectory.
- ``page_beat``: B, keep the button down but stop the page heartbeat at 1.0 s.
- ``shell_beat``: B, stop the shell heartbeat at 1.0 s (stdin stays open).
- ``shell_eof``: B with 6 s (slow), close the backend's stdin at 1.5 s, as when the shell is killed.
- ``backend_kill``: B with 6 s, ``kill -9`` the backend at 1.5 s, then send ServoMoveEnd and StopMotion
  the way the shell does, and watch the arm on 20004.

Before the first motion the script prints where the arm stands and where it will go, and waits for an Enter
with nothing typed before it; anything else, Ctrl+C or an arm moved meanwhile ends it without a motion. Run it
in a terminal (``ssh -t``): input from a pipe is accepted for a virtual arm only.

When the arm moves with the button up, a stop is overdue or did not get through, or the live data are gone,
the script says at once to press the emergency stop, sends a stop of its own and ends. After any other
problem it ends as well: no scenario follows one that went wrong.

Every stop's ``stop.json`` (reason, release-to-ramp latency, stop time) is collected into
OUT_DIR/summary.json with the run directories and the ``problems`` found; the exit code is 1 when there
are any. The station file must enable the robot; the backend restores manual mode and disables the arm on
exit when the station says so. The 6 s motions are slower than students may choose, so the backends run on
a temporary copy of the station file with ``motion.allow_slow`` on. Only run this with a
cleared workspace and the emergency stop in reach; ``second_connection,start_release`` come first, in this
order, after any change of the stop logic.
"""

import argparse
import asyncio
import csv
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import threading
import time
from pathlib import Path

import aiohttp

REPO = Path(__file__).resolve().parents[1]
# Both packages of this checkout, here and in the backend, not an fr5lab installed from another one.
SOURCES = [str(REPO / "src" / "desk"), str(REPO / "src")]
sys.path[:0] = SOURCES

from _support import QUIZZES  # noqa: E402
from fr5desk import motion, station as station_module  # noqa: E402
from fr5desk.backend import SHELL_PREFIX  # noqa: E402
from fr5lab.experiments.kinematics import handcalc, presets  # noqa: E402
from fr5lab.robot import arm as robot_arm, config as robot_config  # noqa: E402
from fr5lab.robot.state import StateReader, write_state_csv  # noqa: E402

TOKEN = "acceptance-" + os.urandom(6).hex()
QUIZ = QUIZZES["e2"]
# How long the button is held before each release; None: released as soon as the arm is reported moving.
# Shortened together when they would use more than HELD_SHARE of the way at the station's speed.
START_RELEASES_S = (None, 0.6, 1.0, 0.8, 1.2)
HELD_SHARE = 0.6
FAR_START_OFFSET_DEG = (9.5, -9.5, 9.5, -8.0, 8.0, -8.0)        # inside the allowed start angles
SECOND_CONNECTION_MOVE_DEG = -10.0              # J1; the arm ends there even if the stop never gets through
FULL_SPEED_DEG_S = 180.0                        # rated joint speed at 100 %
OUTSIDE_SPAN_DEG = 0.1                          # how far a joint may leave the span between start and target
STOPPED_WITHIN_MS = 1000.0
RESTORE_WATCH_S, RESTORE_WITHIN_S = 2.0, 10.0
TURNING_DEG_S = 0.5                             # a joint faster than this turns; the noise at rest stays below 0.35
CREEP_DEG = 0.05                                # how far a joint may move while the button is up
MOVED_DEG = 0.3                                 # a run whose joints all stay closer to the start has not moved
PAUSE_S = 1.2                                   # between a stop and the next press; the arm is watched
RELEASE_WITHIN_S = 4.0                          # 1 s to stop, LATE_START_S of watching and some margin
STALE_S = 0.3                                   # without live data for longer nobody knows what the arm does
MOVED_MEANWHILE = "the arm was moved after its way was printed, or its live data are gone"
SCENARIOS = ("second_connection", "start_release", "runs", "release", "page_beat", "shell_beat", "shell_eof", "backend_kill")
# How the reason of the stop must begin, per scenario (fr5desk.motion).
STOP_REASONS = {"release": motion.RELEASED, "page_beat": "软件界面没有响应", "shell_beat": "软件窗口没有响应",
                "shell_eof": motion.SHELL_EVENTS["eof"]}


class Danger(Exception):
    """The arm may be moving on its own: the emergency stop, and no further scenario."""


class Problem(Exception):
    """A scenario went wrong with the arm at rest: recorded, and no further scenario."""


def live(status: dict) -> bool:
    """Whether the desk software has a frame of the last 0.1 s (「控制器：在线」)."""
    return any(item["key"] == "state20004" and item["level"] == "ok" for item in status["items"])


def go_on(summary: dict) -> None:
    """Raise Problem unless the last scenario went well."""
    if summary["results"] and summary["results"][-1]["problems"]:
        raise Problem


def ask(joints, target, robot_ip: str) -> None:
    """Whoever stands at the emergency stop looks at the way before the first motion."""
    if joints is None:
        raise RuntimeError("no live data")
    if not sys.stdin.isatty() and not robot_ip.startswith("127."):      # what a pipe holds may be older than the question
        raise RuntimeError("a real arm is only moved from a terminal (ssh -t)")
    print("第一次运动（从当前位置直接移到目标，J1–J6，°）：", flush=True)
    for name, pose in (("当前", joints), ("目标", target)):
        print(f"  {name}  " + "  ".join(f"{value:8.2f}" for value in pose), flush=True)
    if sys.stdin.isatty():
        termios.tcflush(sys.stdin, termios.TCIFLUSH)        # an Enter typed ahead is no answer
    print("确认途中没有障碍物、有人守在急停旁，然后只按一次回车，几秒内开始运动。不运动就按 Ctrl+C：", flush=True)


def answer() -> None:
    """Only an empty line lets the arm move: 「n」 and Enter means no."""
    if sys.stdin.readline() != "\n":         # "" is a closed input
        raise RuntimeError("nobody confirmed the first motion")


def warn(text: str) -> None:
    print(f"\n*** {text}，请立即按下急停按钮 ***\n", flush=True)


class Backend:
    """The backend child process with the shell side of its pipes."""

    def __init__(self, station: Path, work: Path):
        self.robot_ip = station_module.load(station).robot_ip
        env = dict(os.environ, FR5DESK_TOKEN=TOKEN, PYTHONPATH=os.pathsep.join(SOURCES))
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
        self.danger = None      # what the backend told the shell about a stop that is overdue
        threading.Thread(target=self._listen, daemon=True).start()
        self.beating = threading.Event()
        self.beating.set()
        self._lock = threading.Lock()
        threading.Thread(target=self._beat, daemon=True).start()

    def _listen(self) -> None:
        for line in self.process.stdout:
            if not line.startswith(SHELL_PREFIX):
                continue
            message = json.loads(line[len(SHELL_PREFIX):])
            # While it runs, "unconfirmed" may only mean that a standing arm is still being watched.
            if message.get("type") == "alert" or (message.get("state") == motion.UNCONFIRMED and self.process.stdin.closed):
                if self.danger is None:
                    warn("后端没有确认机械臂停住")
                self.danger = f"the backend reported {line[len(SHELL_PREFIX):].strip()}"

    def check(self) -> None:
        if self.danger is not None:
            raise Danger(self.danger)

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
        self.asked = False      # before the first motion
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

    async def condition(self, preset: str, duration_s: float = None, group: str = "1", start_deg=None) -> None:
        """Choose the condition and finish hand calculation, theory and simulation for it."""
        state = await self.post("/api/e2/condition", {"preset": preset, "duration_s": duration_s, "start_deg": start_deg})
        done = {step["key"]: step["done"] for step in state["steps"]}
        if not done["handcalc"]:
            item = presets.check(presets.condition(preset, None, duration_s, start_deg), allow_slow=True)
            question = handcalc.question(item.trajectory, group)
            values = {key: [float(x) for x in (value if hasattr(value, "__len__") else [value])]
                      for key, value in handcalc.answers(item.trajectory, question.index).items()}
            await self.post("/api/e2/handcalc", {"values": values})
        if not done["theory"]:
            await self.post("/api/e2/theory")
        if not done["simulation"]:
            await self.post("/api/e2/simulation")
            state = await self.wait(lambda s: (s["simulation"] or {}).get("state") in ("done", "failed") and not s["busy"], 120)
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
                self.backend.check()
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

    async def release_on_the_way(self, holds_s) -> list:
        """Hold for each of ``holds_s``, wait until the arm stands, then hold until it arrives."""
        await self.post("/api/e2/real/arm", {"phase": "start"})
        releases = []
        for held_s in holds_s:
            await self.hold(None if held_s else (lambda s: s["status"]["moving"]), 60, release_after_s=held_s)
            released = time.monotonic()
            state = await self.state()
            while state["status"]["moving"]:
                self.backend.check()
                stop = state["status"]["stop"] or {}
                overdue = time.monotonic() - released > RELEASE_WITHIN_S
                if stop.get("alert") or stop.get("estop_first") or overdue:
                    warn("停止指令没有发出去" if stop.get("estop_first") else "松开后没有确认机械臂停下")
                    raise Danger(f"not proven at rest {time.monotonic() - released:.1f} s after the release: {stop}")
                await asyncio.sleep(0.02)
                state = await self.state()
            releases.append({"held_s": held_s, "stood_after_s": round(time.monotonic() - released, 3),
                             "q_deg": state["status"]["q_deg"], "phase": state["real"]["phase"]})
            print("released", releases[-1], flush=True)
            await self.stands_still(state["status"]["q_deg"], PAUSE_S)
        await self.hold(lambda s: s["real"]["phase"] == "at_start", 60)
        return releases

    async def stands_still(self, q_deg, for_s: float) -> None:
        """Watch the arm with the button up; it must stay where it stopped. Ends with live data."""
        live_at = time.monotonic()
        until, is_live = live_at + for_s, False
        while time.monotonic() < until or not is_live:
            self.backend.check()
            status = (await self.state())["status"]
            now, is_live = status["q_deg"], live(status)
            if is_live:
                live_at = time.monotonic()
            if q_deg is None or now is None or time.monotonic() - live_at > STALE_S:
                warn("收不到机械臂的实时数据")
                raise Danger("no live data while the button was up")
            moved = max(abs(a - b) for a, b in zip(now, q_deg))
            if moved > CREEP_DEG:
                warn("没有按住运行按钮，机械臂却在动")
                raise Danger(f"a joint moved {moved:.3f}° with the button up")
            await asyncio.sleep(0.02)

    async def run(self, release_after_s: float = None, action=None, timeout_s: float = 30) -> dict:
        """Move to the start, then run the trajectory once; returns the new run summary."""
        await self.to_start()
        before = len((await self.state())["real"]["runs"])
        await self.post("/api/e2/real/arm", {"phase": "trajectory"})
        await self.hold(lambda s: len(s["real"]["runs"]) > before, timeout_s, release_after_s, action)
        state = await self.wait(lambda s: len(s["real"]["runs"]) > before, 30)
        return state["real"]["runs"][-1]


async def start_session(driver: Driver) -> None:
    await driver.post("/api/experiment", {"experiment": "e2"})
    await driver.post("/api/session", {"all": True})
    await driver.post("/api/students", {"students": ["acceptance"]})
    await driver.post("/api/e2/quiz", {"answers": QUIZ})
    await driver.connect()


async def ready_arm(driver: Driver) -> None:
    if not driver.asked:
        state = await driver.state()
        shown = state["status"]["q_deg"]
        ask(shown, state["condition"]["start_deg"], driver.backend.robot_ip)
        while not select.select([sys.stdin], [], [], 0)[0]:     # not on a thread: Ctrl+C has to end it
            await asyncio.sleep(0.1)
        answer()
        status = (await driver.state())["status"]
        if not live(status) or far_from(status["q_deg"], shown):
            raise RuntimeError(MOVED_MEANWHILE)
        driver.asked = True
    state = await driver.post("/api/e2/real/prepare")
    real = state["real"]
    if real["needs_enable"] or real["needs_auto"]:
        state = await driver.post("/api/e2/real/enable")
    problems = state["real"]["preflight"] + state["real"]["reasons"]
    if problems:
        raise RuntimeError("arm not ready: " + "；".join(problems))


def collect(session_dir: Path, run: dict, out: Path, name: str, expected: str, reason: str = "") -> dict:
    """The run's files and what is wrong with it: another outcome than ``expected``, or another stop ``reason``."""
    source = session_dir / run["dir"]
    target = out / name
    shutil.copytree(source, target, dirs_exist_ok=True)
    stop = json.loads((source / "stop.json").read_text(encoding="utf-8")) if (source / "stop.json").exists() else None
    problems = [] if run["outcome"] == expected else [f"{run['outcome']} instead of {expected}: {run['reason']}"]
    problems += stop_problems(stop, reason) if expected == "interrupted" else []
    return {"name": name, "outcome": run["outcome"], "reason": run["reason"], "lag_ms": run.get("lag_ms"),
            "points": run.get("points"), "stop": stop, "problems": problems}


def far_from(q_deg, pose_deg) -> bool:
    return max(abs(a - b) for a, b in zip(q_deg, pose_deg)) > MOVED_DEG


def stop_problems(stop: dict, reason: str) -> list:
    """What is wrong with the stop of a run of B: no record, another reason, not proven or late, nothing to stop."""
    if stop is None:
        return ["no stop.json"]
    problems = [] if str(stop["reason"]).startswith(reason) else [f"stopped by {stop['reason']!r} instead of {reason!r}"]
    if stop["confirmed_by"] != "still" or stop["confirmed_ms"] > STOPPED_WITHIN_MS:
        problems.append(f"confirmed after {stop['confirmed_ms']} ms by {stop['confirmed_by']}")
    if stop["final_q_deg"] is None:
        problems.append("no joint angles at the end")
    elif not far_from(stop["final_q_deg"], presets.START_DEG):
        problems.append("the arm had not moved when it was stopped")
    return problems


def holds_on_the_way(station) -> list:
    """START_RELEASES_S, shortened so that the arm is still on its way at the last release."""
    rate = FULL_SPEED_DEG_S * station.get("robot.global_speed") / 100 * station.get("robot.move_speed") / 100
    travel_s = max(abs(value) for value in FAR_START_OFFSET_DEG) / rate
    scale = min(1.0, HELD_SHARE * travel_s / sum(filter(None, START_RELEASES_S)))
    return [held and round(held * scale, 3) for held in START_RELEASES_S]


def check_start_moves(directory: Path) -> dict:
    """What the 20004 data say about each move to the start and each stop on the way.

    Per move: MoveJ's reply time and how far any joint went outside the span between its angles before
    the move and the start pose. Per stop: time from the first stop command to the arm's last frame
    above 0.5 °/s, the largest rate in a frame that already said "stopped", and the number of commands.
    ``problems`` names a release that did not stop a move, a slow stop, a joint outside its span and an
    arm that turned between a confirmed stop and the next MoveJ. A stop that came before the arm had
    started is watched LATE_START_S longer.
    """
    record = json.loads((directory / "stop.json").read_text(encoding="utf-8"))
    with (directory / "actual_state_20004.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    joints = [[float(row[f"q{j}_deg"]) for j in range(1, 7)] for row in rows]
    rates = [max(abs(float(row[f"q{j}_deg_s"])) for j in range(1, 7)) for row in rows]
    first, last = joints[0], joints[-1]
    outside = max(max(min(a, b) - q, q - max(a, b)) for pose in joints for a, b, q in zip(first, last, pose))
    early = [rate for rate, row in zip(rates, rows) if row["robot_state"] == "1" and rate >= TURNING_DEG_S]
    problems = []
    stops, moves = record["stops"], record["moves"]
    if (len(stops), len(moves)) != (len(START_RELEASES_S), len(START_RELEASES_S) + 1):
        problems.append(f"{len(stops)} stops and {len(moves)} moves for {len(START_RELEASES_S)} releases")
    problems += [f"stop {index}: confirmed after {stop['confirmed_ms']} ms by {stop['confirmed_by']}"
                 for index, stop in enumerate(stops, 1) if stop["confirmed_by"] != "still" or stop["confirmed_ms"]
                 > STOPPED_WITHIN_MS + (motion.LATE_START_S * 1000 if stop["watched_for_late_start"] else 0)]
    times = [float(row["pc_time_s"]) for row in rows]
    for index, stop in enumerate(stops, 1):
        begin = stop["confirmed_pc_time_s"]
        end = moves[index]["sent_pc_time_s"] if index < len(moves) else None
        fastest = max((rate for at, rate in zip(times, rates)
                       if begin is not None and at > begin and (end is None or at < end)), default=0.0)
        if fastest >= TURNING_DEG_S:
            problems.append(f"after stop {index} was confirmed a joint turned at {fastest:.2f} °/s with the button up")
    if outside > OUTSIDE_SPAN_DEG:
        problems.append(f"a joint went {outside:.3f}° outside its span")
    return {"frames": len(rows), "start_deg": first, "end_deg": last, "outside_span_deg": round(outside, 4),
            "peak_rate_deg_s": round(max(rates), 3), "stopped_state_while_turning": len(early),
            "fastest_while_stopped_state_deg_s": round(max(early, default=0.0), 3),
            "motion_queue": sorted({int(row["motion_queue"]) for row in rows}),
            "moves": moves, "stops": stops, "problems": problems}


def restore_when_standing(reader, arm) -> dict:
    """StopMotion until the stream proves the arm at rest, then manual mode and disable.

    An arm that may still move keeps its enable: without it the brakes would take the load.
    """
    results, started = [], time.perf_counter()
    while time.perf_counter() - started < RESTORE_WITHIN_S:
        try:
            results.append(arm.StopMotion())
        except Exception as error:      # the vendor's RobotError
            results.append(str(error))
        time.sleep(motion.STOP_RESEND_S)
        now = time.perf_counter()
        if now - started >= RESTORE_WATCH_S and motion._standstill(reader.recent(60), now, started):
            return {"StopMotion": results, "Mode(1)": arm.Mode(1), "RobotEnable(0)": arm.RobotEnable(0)}
    warn("没有确认机械臂停住（没有切手动，也没有去使能）")
    return {"StopMotion": results, "error": "not proven at rest; mode and enable left alone"}


def second_connection(args, out: Path, summary: dict) -> None:
    """StopMotion from another connection while MoveJ blocks the first one; the arm is watched on 20004.

    Runs on the main thread, so that Ctrl+C reaches it.
    """
    station = station_module.load(args.station)
    problems: list = []
    record = {"name": "second_connection", "problems": problems}
    summary["results"].append(record)
    connections = []
    reader = StateReader(station.robot_ip).start()
    try:
        connections += [robot_arm.connect(station.robot_ip)]
        connections += [robot_arm.connect(station.robot_ip)]
        first, second = connections
        frame = reader.wait_for_frame()
        reasons = [text for text in robot_arm.blocking_reasons(frame)
                   if text not in (robot_arm.NOT_ENABLED, robot_arm.NOT_AUTO)]
        if reasons:
            raise RuntimeError("arm not ready: " + "；".join(reasons))
        joints = [float(value) for value in frame.pkg.jt_cur_pos]
        ask(joints, [joints[0] + SECOND_CONNECTION_MOVE_DEG, *joints[1:]], station.robot_ip)
        answer()
        if far_from(robot_arm.latest_frame(reader).value("jt_cur_pos"), joints):
            raise RuntimeError(MOVED_MEANWHILE)
        try:
            robot_arm.check(first.RobotEnable(1), "RobotEnable(1)")
            if not robot_arm.wait_enable_state(reader, 1, 5.0):
                raise RuntimeError("the arm did not enable")
            robot_arm.check(first.Mode(0), "Mode(0)")
            time.sleep(0.5)
            robot_arm.configure_tool(first)
            robot_arm.check(first.SetSpeed(int(station.get("robot.global_speed"))), "SetSpeed")
            _stop_a_blocking_move(station, reader, first, second, out, record)
        finally:
            record["restore"] = restore_when_standing(reader, second)
            if "error" in record["restore"]:
                problems.append(record["restore"]["error"])
    finally:
        for connection in connections:
            connection.CloseRPC()
        reader.stop()
        print("second_connection", json.dumps(record, ensure_ascii=False), flush=True)


def _stop_a_blocking_move(station, reader, first, second, out: Path, record: dict) -> None:
    joints = [float(value) for value in robot_arm.latest_frame(reader).pkg.jt_cur_pos]
    target = [joints[0] + SECOND_CONNECTION_MOVE_DEG, *joints[1:]]
    limits = presets.travel_range_deg()
    if not all(low <= value <= high for pose in (joints, target) for value, (low, high) in zip(pose, limits)):
        raise RuntimeError(f"not inside the travel range: {joints} -> {target}")
    record.update(start_deg=joints, target_deg=target)
    begin = reader.mark()

    def move():
        sent = time.perf_counter()
        try:
            record["movej_result"] = first.MoveJ(target, robot_config.TOOL_ID, robot_config.USER_ID,
                                                 vel=float(station.get("robot.move_speed")), blendT=-1.0)
        except Exception as error:      # the vendor's RobotError
            record["movej_result"] = str(error)
        record["movej_reply_s"] = round(time.perf_counter() - sent, 3)

    def warn_if_turning():
        """On its own thread: StopMotion itself may hang."""
        recent = [item for item in reader.recent(60) if time.perf_counter() - item.pc_time_s <= motion.STILL_FOR_S]
        if not recent or not all(motion._still(item) for item in recent):
            record["warned"] = True
            warn("发出停止指令 1 s 后机械臂没有停下")

    mover = threading.Thread(target=move, daemon=True)
    mover.start()
    time.sleep(1.0)
    record["movej_still_blocking"] = mover.is_alive()
    sent = time.perf_counter()
    watchdog = threading.Timer(STOPPED_WITHIN_MS / 1000, warn_if_turning)
    watchdog.daemon = True
    watchdog.start()
    record["stop_result"] = second.StopMotion()
    record["stop_reply_ms"] = round((time.perf_counter() - sent) * 1000, 1)
    time.sleep(2.0)
    frames = reader.frames(begin)
    turning = [item.pc_time_s for item in frames if max(abs(v) for v in item.pkg.actual_qd) >= TURNING_DEG_S]
    record["last_motion_after_stop_ms"] = round((turning[-1] - sent) * 1000, 1) if turning else None
    record["motion_queue"] = sorted({int(item.pkg.mc_queue_len) for item in frames})
    directory = out / "second_connection"
    directory.mkdir(parents=True, exist_ok=True)
    write_state_csv(directory / "actual_state_20004.csv", frames, frames[0])
    problems = record["problems"]
    if not record["movej_still_blocking"]:
        problems.append("MoveJ returned within 1 s, so no call was hanging")
    if record["stop_result"] != 0:
        problems.append(f"StopMotion returned {record['stop_result']}")
    if not turning or turning[0] >= sent:
        problems.append("the arm did not move before StopMotion")
    elif record["last_motion_after_stop_ms"] > STOPPED_WITHIN_MS:
        problems.append(f"still moving {record['last_motion_after_stop_ms']} ms after StopMotion")
    try:
        end = robot_arm.latest_frame(reader)
    except Exception as error:
        problems.append(f"no end pose: {error}")
    else:
        record["end_deg"] = [round(float(value), 4) for value in end.pkg.jt_cur_pos]
        record["stopped_short_of_target"] = abs(record["end_deg"][0] - target[0]) > 0.5
        if not record["stopped_short_of_target"]:
            problems.append("the arm went on to the target")
    mover.join(15)
    record["movej_returned"] = not mover.is_alive()


def _abort(args, summary: dict, error: Danger) -> None:
    """Stop the arm over a connection of our own and leave; ``main`` runs nothing after this."""
    taken, summary["emergency_stop"] = motion.emergency_stop(station_module.load(args.station).robot_ip)
    print("脚本已发出停止指令：", "控制器已接受" if taken else "控制器没有接受", flush=True)
    if not taken:
        warn("脚本的停止指令也没有发出去")
    summary["results"].append({"name": "aborted", "problems": [str(error)]})
    raise error


async def backend_scenarios(args, wanted, out: Path, summary: dict) -> None:
    work = out / "work"
    work.mkdir(parents=True, exist_ok=True)
    backend = Backend(args.station, work)
    summary["backend_port"] = backend.port
    try:
        async with aiohttp.ClientSession() as client:
            driver = Driver(backend, client)
            await start_session(driver)
            session_dir = Path((await driver.state())["session"]["dir"])
            summary["session"] = str(session_dir)
            if "start_release" in wanted:
                await driver.condition("A")
                await ready_arm(driver)
                await driver.to_start()
                far = [round(value + offset, 1) for value, offset in zip(presets.START_DEG, FAR_START_OFFSET_DEG)]
                await driver.condition("A", start_deg=far)
                await ready_arm(driver)
                releases = await driver.release_on_the_way(holds_on_the_way(station_module.load(args.station)))
                await driver.post("/api/e2/real/disarm")
                await asyncio.sleep(1.5)        # the tail of the last move is written after the job
                source = max((session_dir / "conditions").glob("*/start/*/stop.json"), key=lambda p: p.stat().st_mtime).parent
                shutil.copytree(source, out / "start_release", dirs_exist_ok=True)
                checked = check_start_moves(source)
                summary["results"].append({"name": "start_release", "releases": releases, **checked})
                go_on(summary)
                await driver.condition("A")
                await ready_arm(driver)
                await driver.to_start()
                await driver.post("/api/e2/real/disarm")
            if "runs" in wanted:
                for preset in presets.PRESETS:
                    await driver.condition(preset)
                    await ready_arm(driver)
                    for index in range(1, 4):
                        run = await driver.run()
                        summary["results"].append(collect(session_dir, run, out, f"runs_{preset}_r{index}", "completed"))
                        print(summary["results"][-1]["name"], run["outcome"], run["reason"], flush=True)
                        go_on(summary)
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
                summary["results"].append(collect(session_dir, run, out, f"stop_{name}", "interrupted", STOP_REASONS[name]))
                print(name, run["outcome"], run["reason"], flush=True)
                go_on(summary)
            if "shell_eof" in wanted:
                await driver.condition("B", duration_s=6.0)
                await ready_arm(driver)

                eof_at = []
                known = set((session_dir / "conditions").glob("*/real/*/stop.json"))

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
                stop = None
                for path in set((session_dir / "conditions").glob("*/real/*/stop.json")) - known:
                    stop = json.loads(path.read_text(encoding="utf-8"))
                    shutil.copytree(path.parent, out / "stop_shell_eof", dirs_exist_ok=True)
                problems = stop_problems(stop, STOP_REASONS["shell_eof"])
                if not eof_at:
                    problems.append("the run ended before the shell was closed")
                summary["results"].append({"name": "stop_shell_eof", "stop": stop, "problems": problems})
                print("shell_eof", problems or stop["reason"], flush=True)
    except Danger as error:
        _abort(args, summary, error)
    finally:
        summary["backend_exit"] = backend.stop()
        if summary["backend_exit"]:
            summary["results"].append({"name": "backend", "problems": [f"exit code {summary['backend_exit']}"]})


async def backend_kill(args, out: Path, summary: dict) -> None:
    """kill -9 the backend mid-run, then the shell's emergency stop; the arm is watched on 20004."""
    work = out / "work_kill"
    work.mkdir(parents=True, exist_ok=True)
    backend = Backend(args.station, work)
    robot_ip = station_module.load(args.station).robot_ip
    record = {"name": "backend_kill", "problems": []}
    summary["results"].append(record)
    try:
        async with aiohttp.ClientSession() as client:
            driver = Driver(backend, client)
            await start_session(driver)
            await driver.condition("B", duration_s=6.0)
            await ready_arm(driver)

            async def kill():
                state = await driver.state()
                record["at_kill"] = {"moving": state["status"]["moving"], "q_deg": state["status"]["q_deg"]}
                backend.process.send_signal(signal.SIGKILL)
                record["killed_at"] = time.time()

            try:
                await driver.run(release_after_s=1.5, action=kill, timeout_s=10)
            except Danger:
                raise
            except Exception as error:      # the connection dies with the backend
                record["driver_error"] = type(error).__name__
        if "killed_at" not in record:
            raise RuntimeError(f"backend_kill: the run ended before the kill ({record.get('driver_error')})")
        backend.process.wait(10)
        reader = StateReader(robot_ip).start()
        reader.wait_for_frame()
        record["before_stop"] = _arm_snapshot(reader)
        sent = time.time()
        taken, record["emergency_stop"] = motion.emergency_stop(robot_ip)
        record["emergency_stop_s_after_kill"] = round(sent - record["killed_at"], 3)
        time.sleep(1.0)
        record["after_stop"] = _arm_snapshot(reader)
        planned = presets.condition("B", None, 6.0, None)
        end = [start + delta for start, delta in zip(planned.start_deg, planned.delta_deg)]
        checks = {"the arm was not moving when the backend was killed":
                      record["at_kill"]["moving"] and far_from(record["at_kill"]["q_deg"], planned.start_deg),
                  "the controller did not take StopMotion": taken,
                  "the arm still turns 1 s after StopMotion":
                      max(abs(rate) for rate in record["after_stop"]["qd_deg_s"]) < TURNING_DEG_S,
                  "the arm went on to the end of the trajectory":
                      far_from(record["after_stop"]["q_deg"], end)}
        record["problems"] += [text for text, good in checks.items() if not good]
        if not checks["the arm still turns 1 s after StopMotion"]:
            warn("机械臂还在动")
        # The shell's emergency stop only stops motion; leave the arm the way the backend would (manual, disabled).
        arm = robot_arm.connect(robot_ip)
        record["restore"] = restore_when_standing(reader, arm)
        if "error" in record["restore"]:
            record["problems"].append(record["restore"]["error"])
        arm.CloseRPC()
        time.sleep(0.5)
        record["restored"] = _arm_snapshot(reader)
        reader.stop()
    except Danger as error:
        _abort(args, summary, error)
    finally:
        backend.stop()
    print("backend_kill", json.dumps(record, ensure_ascii=False), flush=True)


def _arm_snapshot(reader) -> dict:
    frame = reader.latest()
    pkg = frame.pkg
    return {"robot_state": int(pkg.robot_state), "mode": int(pkg.robot_mode), "enabled": int(pkg.rbtEnableState),
            "fault": [int(pkg.main_code), int(pkg.sub_code)], "q_deg": [round(v, 3) for v in frame.value("jt_cur_pos")],
            "qd_deg_s": [round(v, 3) for v in frame.value("actual_qd")]}


def slow_station(path: Path, directory: Path) -> Path:
    """A copy of the station file that allows slow motions."""
    station = station_module.load(path)
    if station.problems:
        raise SystemExit("；".join(station.problems))
    copy = directory / "station.toml"
    station_module.save({**station.values, "motion.allow_slow": True}, copy)
    return copy


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--station", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", default=None, help="comma-separated subset of " + ",".join(SCENARIOS))
    args = parser.parse_args()
    wanted = args.only.split(",") if args.only else SCENARIOS
    if set(wanted) - set(SCENARIOS):
        parser.error(f"unknown scenario in {args.only}")
    if (args.out / "summary.json").exists():
        parser.error(f"{args.out} holds the results of an earlier run; use another directory")
    args.out.mkdir(parents=True, exist_ok=True)
    summary = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "results": [], "notes": []}
    try:
        with tempfile.TemporaryDirectory(prefix="fr5_acceptance_") as directory:    # it names the controller: not in OUT_DIR
            args.station = slow_station(args.station, Path(directory))
            # First whether StopMotion ends a MoveJ at all: every stop on the way to the start relies on it.
            if "second_connection" in wanted:
                second_connection(args, args.out, summary)
                go_on(summary)
            if set(wanted) - {"second_connection", "backend_kill"}:
                asyncio.run(backend_scenarios(args, wanted, args.out, summary))
                go_on(summary)
            if "backend_kill" in wanted:
                asyncio.run(backend_kill(args, args.out, summary))
    except (Danger, Problem):
        pass        # told and recorded; no further scenario
    finally:
        summary["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
        (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    problems = [f"{result['name']}: {text}" for result in summary["results"] for text in result["problems"]]
    print("\n".join(["problems:", *problems] if problems else ["no problems"]), flush=True)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
