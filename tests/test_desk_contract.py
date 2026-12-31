"""The desk backend's HTTP/WebSocket contract (docs/frontend/桌面实验软件界面规格.md §3, §5).

Runs the aiohttp app in-process with a temporary work directory and station file, and a
:class:`fr5desk.motion.Motion` on tests/_virtual_controller.py, so the real step moves a
virtual arm only. Skipped when aiohttp or the vendor SDK is missing (base interpreters).
"""

import asyncio
import json
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

from _support import QUIZZES, REPO_ROOT
from _virtual_controller import PATIENT_STATION, RobotStatePkg, VirtualArm, VirtualController, patient_frames

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

try:
    from aiohttp import WSMsgType
    from aiohttp.test_utils import TestClient, TestServer
except ImportError:  # pragma: no cover - base interpreter without the desk dependencies
    TestClient = None

START_B = [6.545, -59.43, 35.74, -67.68, -85.87, -136.24]
TOKEN = "test-token"
QUIZ = QUIZZES["e2"]
STATION_TOML = """
[station]
id = "T1"
institution = "测试单位"

[robot]
enabled = true
ip = "127.0.0.1"
global_speed = 30
move_speed = 20
restore_manual_on_exit = false
""" + PATIENT_STATION


@unittest.skipIf(TestClient is None or RobotStatePkg is None, "needs aiohttp and the vendor SDK (fr5-local)")
class DeskContractTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from fr5desk import api, station as station_module
        from fr5desk.backend import motion_settings
        from fr5desk.motion import Motion
        from fr5lab.robot.state import StateReader

        self.tmp = tempfile.TemporaryDirectory(prefix="fr5desk_contract_")
        root = Path(self.tmp.name)
        station_path = root / "station.toml"
        station_path.write_text(STATION_TOML, encoding="utf-8")
        patience = patient_frames()
        patience.start()
        self.addCleanup(patience.stop)
        self.controller = VirtualController(q=START_B)
        self.virtual_arm = VirtualArm(self.controller)

        def factory(current):
            return Motion(motion_settings(current, shell_attached=False),
                          reader_factory=lambda ip: StateReader(ip, self.controller.port, timeout_s=1.0),
                          connect=lambda ip: self.virtual_arm)

        station = station_module.load(station_path)
        self.assertEqual(station.problems, [])
        self.desk = api.DeskApp(station, factory, TOKEN, sessions_root=root / "sessions")
        self.client = TestClient(TestServer(api.create_app(self.desk)))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.controller.close()
        self.tmp.cleanup()

    # --- helpers ---------------------------------------------------------------------------------

    async def post(self, path, body=None, token=TOKEN, expect=200):
        headers = {"X-FR5-Token": token} if token else {}
        response = await self.client.post(path, json=body or {}, headers=headers)
        data = await response.json()
        self.assertEqual(response.status, expect, data)
        return data

    async def state(self):
        response = await self.client.get("/api/state")
        return await response.json()

    async def wait_for(self, predicate, timeout_s=60.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            state = await self.state()
            if predicate(state):
                return state
            await asyncio.sleep(0.1)
        self.fail("timed out; last state: " + json.dumps({key: state.get(key) for key in ("real", "simulation", "messages")},
                                                         ensure_ascii=False)[:2000])

    async def control_socket(self):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type": "auth", "token": TOKEN})
        hello = await ws.receive_json(timeout=5)
        self.assertEqual(hello, {"type": "hello", "data": {"control": True}})
        return ws

    @staticmethod
    def step(state, key):
        return next(item for item in state["steps"] if item["key"] == key)

    async def hold_until(self, ws, predicate, timeout_s=30.0):
        """Press the run button and beat every 50 ms until predicate(state) holds; then release."""
        await ws.send_json({"type": "hold", "data": {"down": True}})
        deadline = time.monotonic() + timeout_s
        try:
            while time.monotonic() < deadline:
                await ws.send_json({"type": "beat"})
                await asyncio.sleep(0.05)
                if predicate(await self.state()):
                    return
            self.fail("hold timed out")
        finally:
            await ws.send_json({"type": "hold", "data": {"down": False}})

    async def next_state(self, ws, predicate, timeout_s=3.0):
        """The next pushed state for which predicate(state) holds: what the page sees without asking."""
        async def wait():
            while True:
                message = await ws.receive_json()
                if message["type"] == "state" and predicate(message["data"]):
                    return message["data"]
        return await asyncio.wait_for(wait(), timeout_s)

    async def next_status(self, ws, predicate, timeout_s=3.0):
        async def wait():
            while True:
                message = await ws.receive_json()
                if message["type"] == "status" and predicate(message["data"]):
                    return
        await asyncio.wait_for(wait(), timeout_s)

    async def check_live_problems(self, ws):
        """Fault, e-stop and a switch to manual reach the ready arm's page at once and block it."""
        item = lambda state, key: next(i for i in state["status"]["items"] if i["key"] == key)
        self.controller.main_code, self.controller.sub_code = 1, 149
        state = await self.next_state(ws, lambda s: s["real"]["reasons"])
        self.assertEqual(state["real"]["reasons"], ["故障代码 1-149"])
        self.assertEqual((item(state, "fault")["value"], item(state, "fault")["level"]), ("代码 1-149", "error"))
        self.assertEqual((await self.post("/api/e2/real/arm", {"phase": "start"}, expect=409))["error"], "故障代码 1-149")
        self.controller.main_code = self.controller.sub_code = 0
        self.controller.estop = 1
        state = await self.next_state(ws, lambda s: s["real"]["reasons"] == ["急停已按下"])
        self.assertEqual((item(state, "fault")["value"], item(state, "estop")["value"]), ("无", "已按下"))
        self.controller.estop, self.controller.robot_mode = 0, 1
        state = await self.next_state(ws, lambda s: s["real"]["needs_auto"])
        self.assertEqual((state["real"]["reasons"], state["real"]["needs_enable"]), ([], False))
        self.controller.robot_mode = 0
        await self.next_state(ws, lambda s: not s["real"]["needs_auto"] and not s["real"]["reasons"])
        # A connection made while the arm still moves says so, and forgets it once the arm has stopped.
        self.controller.robot_state = 2
        await self.next_status(ws, lambda s: s["blocking"])
        state = await self.post("/api/e2/real/prepare")
        self.assertEqual(state["real"]["preflight"], ["机械臂还没有停稳"])
        self.controller.robot_state = 1
        await self.next_state(ws, lambda s: s["real"]["connected"] and not s["real"]["preflight"])

    async def check_failed_connection(self):
        """「连接机械臂」 without a controller says what to check, not which call failed."""
        def refuse(ip):
            raise ConnectionRefusedError(111, "Connection refused")

        connect, self.desk.motion._connect = self.desk.motion._connect, refuse
        state = await self.post("/api/e2/real/prepare")
        self.desk.motion._connect = connect
        self.assertFalse(state["real"]["connected"])
        self.assertEqual(state["real"]["preflight"], ["连不上控制器，请检查控制器是否开机、网线是否插好"])

    # --- tests -----------------------------------------------------------------------------------

    async def test_posts_need_the_token(self):
        data = await self.post("/api/students", {"students": ["a"]}, token="wrong", expect=403)
        self.assertEqual(data["error"], "这个窗口只能查看，不能操作")
        await self.post("/api/students", {"students": ["a"]}, token=None, expect=403)
        self.assertEqual((await self.state())["students"], [])

    async def test_one_control_connection_and_read_only_viewers(self):
        first = await self.control_socket()
        second = await self.client.ws_connect("/ws")
        await second.send_json({"type": "auth", "token": TOKEN})
        rejected = await second.receive_json(timeout=5)
        self.assertEqual(rejected["type"], "rejected")
        closing = await second.receive(timeout=5)
        self.assertIn(closing.type, (WSMsgType.CLOSE, WSMsgType.CLOSED))
        viewer = await self.client.ws_connect("/ws")
        await viewer.send_json({"type": "auth", "token": "wrong"})
        self.assertEqual(await viewer.receive_json(timeout=5), {"type": "hello", "data": {"control": False}})
        initial = await viewer.receive_json(timeout=5)
        self.assertEqual(initial["type"], "state")
        await viewer.send_json({"type": "hold", "data": {"down": True}})
        await asyncio.sleep(0.1)
        self.assertFalse(self.desk.motion._held)        # a viewer cannot press the run button
        await self.post("/api/students", {"students": ["2026001"]})
        pushed = await viewer.receive_json(timeout=5)
        while pushed["type"] != "state" or not pushed["data"]["students"]:      # status and arm changes come alongside
            pushed = await viewer.receive_json(timeout=5)
        self.assertEqual(pushed["data"]["students"], ["2026001"])               # another client's POST reaches the viewer
        self.assertGreater(pushed["data"]["revision"], initial["data"]["revision"])   # pages drop older snapshots
        await first.close()
        await viewer.close()
        third = await self.control_socket()             # the control slot is free again
        await third.close()

    async def test_shutdown_does_not_wait_for_open_sockets(self):
        """Exit (shell EOF, SIGTERM) must not sit in aiohttp's 60 s handler wait while a page is connected."""
        ws = await self.control_socket()
        started = time.monotonic()
        await self.client.server.close()
        self.assertLess(time.monotonic() - started, 10.0)
        closing = (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED)
        message = await ws.receive(timeout=5)
        while message.type not in closing:  # state pushes sent before the close
            message = await ws.receive(timeout=5)

    async def test_gating_refuses_locked_steps(self):
        data = await self.post("/api/e2/quiz", {"answers": {}}, expect=400)
        self.assertEqual(data["error"], "现在打开的是实验一")
        await self.post("/api/experiment", {"experiment": "e4"}, expect=400)
        await self.post("/api/experiment", {"experiment": "e2"})
        data = await self.post("/api/e2/theory", expect=409)
        self.assertIn("请先完成", data["error"])
        data = await self.post("/api/step", {"step": "real"}, expect=409)
        self.assertTrue(data["error"])
        data = await self.post("/api/e2/condition", {"preset": "B"}, expect=409)
        self.assertEqual(data["error"], "请先完成：准备与概念")
        self.assertEqual((await self.client.get("/api/e2/results/page")).status, 409)
        self.assertIsNone((await self.state())["session"])              # nothing was done yet

    async def test_the_layout_is_kept_and_a_damaged_file_does_no_harm(self):
        async def stored():
            async with self.client.get("/api/layout") as response:
                return await response.json()

        self.assertEqual(await stored(), {})
        kept = await self.post("/api/layout", {"panel": 520, "split": 48.5, "rail": 200, "other": 1})
        self.assertEqual(kept, {"panel": 520.0, "split": 48.5})
        self.assertEqual(await stored(), kept)
        await self.post("/api/layout", {"panel": "wide"}, expect=400)
        self.assertEqual(await stored(), kept)
        for damaged in ("{", "[1]", '{"panel": "wide"}'):
            self.desk.layout_path.write_text(damaged, encoding="utf-8")
            self.assertEqual(await stored(), {})

    async def test_files_stay_inside_the_session(self):
        self.assertEqual((await self.client.get("/files/session.json")).status, 404)        # there are none before the first answers
        await self.post("/api/experiment", {"experiment": "e2"})
        await self.post("/api/e2/quiz", {"answers": QUIZ})
        ok = await self.client.get("/files/session.json")
        self.assertEqual(ok.status, 200)
        for path in ("/files/../station.toml", "/files/%2e%2e/station.toml", "/files/../../etc/passwd"):
            response = await self.client.get(path)
            self.assertEqual(response.status, 404, path)

    async def test_full_experiment_two_walk(self):
        from fr5desk import kinematics
        from fr5lab.experiments.kinematics import handcalc

        self.assertEqual((await self.state())["experiment"], "e1")
        state = await self.post("/api/experiment", {"experiment": "e2"})
        self.assertEqual(self.step(state, "prepare")["state"], "active")
        self.assertIsNone(state["prepare"]["solutions"])        # the page gets the answers only once the student submitted
        state = await self.post("/api/e2/quiz", {"answers": QUIZ})
        self.assertEqual(state["prepare"]["solutions"], QUIZ)
        state = await self.post("/api/e2/condition", {"preset": "B"})
        self.assertTrue(state["condition"]["ok"], state["condition"])
        self.assertEqual(self.step(state, "condition")["state"], "done")

        # Hand calculation: wrong first, then the reference values.
        question = state["handcalc"]
        self.assertGreater(question["remaining"], 0)
        session = self.desk.session
        answers = handcalc.answers(kinematics.planned(session).trajectory, kinematics._question(session).index,
                                   kinematics.POINT)
        first = question["items"][0]
        await self.post("/api/e2/handcalc", {"values": {first["key"]: [1e6] * first["size"]}})
        values = {key: [float(x) for x in (value if hasattr(value, "__len__") else [value])]
                  for key, value in answers.items()}
        state = await self.post("/api/e2/handcalc", {"values": values})
        self.assertEqual(state["handcalc"]["remaining"], 0)
        self.assertTrue(state["handcalc"]["unlocked"])

        state = await self.post("/api/e2/theory")
        self.assertEqual(self.step(state, "theory")["state"], "done")
        self.assertEqual(len(state["theory"]["tables"]), 7)
        self.assertEqual(state["theory"]["tables_time_s"], question["time_s"])
        position = state["theory"]["tables"][0]         # no columns, rows or notes about values that do not exist yet
        self.assertEqual(position["columns"], ["项目", "理论/计算值", "单位"])
        self.assertEqual([row[0] for row in position["rows"]], ["x_J4", "y_J4", "z_J4"])
        self.assertEqual(position["notes"], [])

        await self.post("/api/e2/simulation", expect=202)
        state = await self.wait_for(lambda s: (s["simulation"] or {}).get("state") in ("done", "failed") and not s["busy"])
        self.assertEqual(state["simulation"]["state"], "done", state["simulation"])
        self.assertEqual(self.step(state, "real")["state"], "available", self.step(state, "real"))

        series = await (await self.client.get("/api/e2/series/theory")).json()
        self.assertIn("time_s", series)

        # Real step on the virtual arm.
        await self.post("/api/step", {"step": "real"})
        await self.check_failed_connection()
        state = await self.post("/api/e2/real/prepare")
        self.assertTrue(state["real"]["connected"])
        self.assertEqual(state["real"]["preflight"], [])
        ws = await self.control_socket()
        await self.check_live_problems(ws)
        await self.post("/api/e2/real/arm", {"phase": "start"})
        await self.hold_until(ws, lambda s: s["real"]["phase"] == "at_start")
        await self.post("/api/e2/real/arm", {"phase": "trajectory"})
        await self.hold_until(ws, lambda s: len(s["real"]["runs"]) >= 1, timeout_s=20)
        state = await self.wait_for(lambda s: s["real"]["runs"] and s["real"]["runs"][0].get("outcome") == "completed")
        run = state["real"]["runs"][0]
        self.assertEqual(run["index"], 1)
        run_dir = self.desk.session.directory / run["dir"]
        for name in ("actual_state_20004.csv", "trajectory.txt", "metadata.txt", "actual_joint_centers_filtered.csv"):
            self.assertTrue((run_dir / name).is_file(), name)
        self.assertTrue(self.step(state, "real")["done"])
        await ws.close()

        # Leaving the real step disconnects the arm; the condition cannot change while a task runs.
        state = await self.post("/api/step", {"step": "compare"})
        self.assertFalse(state["real"]["connected"])
        self.assertEqual(self.virtual_arm.names()[-1], "CloseRPC")
        self.desk.busy = "仿真计算"
        data = await self.post("/api/e2/condition", {"preset": "A"}, expect=400)
        self.assertIn("正在仿真计算", data["error"])
        self.desk.busy = None

        # Comparison and results. Entering the step has compared the only run: the page offers no choice of runs then.
        self.assertEqual(state["compare"]["run"], 1)
        self.assertTrue(state["compare"]["judgements"])
        curves = await (await self.client.get("/api/e2/series/compare")).json()
        self.assertEqual((curves["other_runs"], curves["curves"]["velocity"]["others"]), ([], []))
        self.assertTrue(self.step(state, "compare")["done"])     # looking at it is all; the current step shows as active
        state = await self.post("/api/step", {"step": "report"})
        page = await self.client.get("/api/e2/results/page")
        self.assertEqual((page.status, page.headers["Cache-Control"]), (200, "no-store"))
        self.assertNotIn("学号", await page.text())              # they are optional
        await self.post("/api/students", {"students": ["2026001", " 2026002 ", "", "2026001"]})
        shown = await (await self.client.get("/api/e2/results/page")).text()
        state = await self.post("/api/e2/results/export")
        files = state["report"]["files"]
        self.assertEqual((state["report"]["pdf"], files["pdf"]), ("none", None))        # only the software's window prints
        self.assertNotIn("pdf_path", state["report"])
        html = await self.client.get(files["html"])
        self.assertEqual(html.status, 200)
        text = await html.text()
        self.assertEqual(text, shown)                   # the last step shows exactly what the export writes
        visible = re.sub(r"<style.*?</style>|<[^>]*>", " ", text, flags=re.S)
        self.assertNotRegex(visible, r"[^\W\d_]_[^\W_]")                         # every v_i and ρ_i has its subscript
        self.assertIn("测试单位", text)
        self.assertIn("2026001、2026002</div>", text)
        for number, name in enumerate(["实验条件", "理论计算", "三种结果的比较", "曲线图"], start=1):
            self.assertIn(f"<h2>{number} {name}</h2>", text)
        for hidden in ("指纹", "Chrono", "sha256", "工位", "报告", "曲线数据"):
            self.assertNotIn(hidden, text)
        for kind in ("xlsx", "zip"):
            response = await self.client.get(files[kind])
            self.assertEqual((response.status, (await response.read())[:2]), (200, b"PK"), kind)
        self.assertTrue(all(step["done"] for step in state["steps"]), state["steps"])
        stored = json.loads((session.directory / "session.json").read_text(encoding="utf-8"))
        self.assertEqual((stored["students"], stored["experiment"]), (["2026001", "2026002"], "e2"))


if __name__ == "__main__":
    unittest.main()
