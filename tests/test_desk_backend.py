"""The backend process and what it tells the shell: exit code, ``arm`` lines, the ``alert`` line (plan 1.1).

The process is the real ``fr5desk.backend``; a small wrapper lets it hold the run button by itself. The
virtual controller listens on the controller's own ports at a loopback address of its own.
"""

import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from _desk_motion import START, Beat, wait_until
from _support import REPO_ROOT
from _virtual_controller import CommandServer, RobotStatePkg, VirtualArm, VirtualController

try:
    import aiohttp
except ImportError:     # the base Python has no desktop dependencies
    aiohttp = None

OFF_START = np.add(START, [12.0, 0, 0, 0, 0, 0]).tolist()
STATION = """
[station]
id = "03"

[robot]
enabled = true
ip = "{ip}"
"""
# The backend with its own hand on the run button: connect, choose "move to the start" and hold.
HOLDING_BACKEND = """
import sys, threading, time
from fr5desk import api, backend, motion
from fr5lab.trajectory import cycloidal_trajectory

motion.CLOSE_WITHIN_S = 1.5
START = {start}

class Desk(api.DeskApp):
    async def start(self, app):
        await super().start(app)
        threading.Thread(target=self.hold, daemon=True).start()

    def hold(self):
        arm = self.motion
        while not arm.status()["reader"]["ok"]:
            time.sleep(0.02)
        while motion._now() - arm._shell_beat > 0.2:       # the backend reads the first beat after it started this
            time.sleep(0.02)
        assert arm.prepare()["reasons"] == []
        arm.arm("start", cycloidal_trajectory(START, [3.0, 0, 0, 0, 0, 0], 0.4), None, lambda record: None)
        arm.hold(True)
        while True:
            arm.page_beat()
            time.sleep(0.03)

api.DeskApp = Desk
sys.exit(backend.main(sys.argv[1:]))
"""


@unittest.skipIf(RobotStatePkg is None or aiohttp is None, "needs the vendor SDK and aiohttp (fr5-local)")
class BackendProcessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        ip = "127.{}.{}.{}".format(*(random.randint(2, 250) for _ in range(3)))
        self.controller = VirtualController(q=OFF_START, address=(ip, 20004))
        self.addCleanup(self.controller.close)
        self.arm = VirtualArm(self.controller, move_rate_deg_s=2.0)
        server = CommandServer(self.arm, address=(ip, 20003))
        self.addCleanup(server.stop)
        (self.tmp / "station.toml").write_text(STATION.format(ip=ip), encoding="utf-8")
        (self.tmp / "holding.py").write_text(HOLDING_BACKEND.format(start=START), encoding="utf-8")

    def leave_while_moving(self, first=lambda messages: None):
        """End of file on stdin during the move to the start: (exit code, the reported arm states, seconds).

        ``first(messages)`` runs before that; messages() are the lines for the shell so far.
        """
        env = dict(os.environ, PYTHONPATH=os.pathsep.join((str(REPO_ROOT / "src" / "desk"), str(REPO_ROOT / "src"))))
        with (self.tmp / "backend.log").open("w") as log:
            process = subprocess.Popen(
                [sys.executable, str(self.tmp / "holding.py"), "--shell-pipe", "--port", "0", "--work-dir",
                 str(self.tmp / "work"), "--station", str(self.tmp / "station.toml")],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, env=env, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        lines = []
        reading = threading.Thread(target=lambda: [lines.append(line) for line in process.stdout], daemon=True)
        reading.start()

        def messages():
            return [json.loads(line.split(" ", 1)[1]) for line in list(lines) if line.startswith("FR5DESK-SHELL ")]

        def shell_beat():
            process.stdin.write('{"type": "beat"}\n')
            process.stdin.flush()

        beat = Beat(shell_beat, 0.05)
        try:
            moving = wait_until(lambda: "MoveJ" in self.arm.names(), 30.0)
            time.sleep(0.3)
            if moving:
                first(messages)
        finally:
            beat.stop()
        self.assertTrue(moving, (self.tmp / "backend.log").read_text(encoding="utf-8"))
        process.stdin.close()
        left = time.monotonic()
        code = process.wait(15)
        reading.join(5)
        return code, [item["state"] for item in messages() if item["type"] == "arm"], time.monotonic() - left

    def test_leaving_with_the_arm_at_rest(self):
        code, states, _ = self.leave_while_moving()
        self.assertEqual((code, states), (0, ["disconnected", "stopped", "moving", "stopped", "disconnected"]))
        self.assertEqual(self.controller.qd, [0.0] * 6)
        self.assertEqual(self.arm.names()[-3:], ["ServoMoveEnd", "Mode", "RobotEnable"])

    def test_leaving_an_arm_that_does_not_stop(self):
        self.arm.stop_default = 14
        code, states, took_s = self.leave_while_moving()
        self.assertEqual((code, states[-2:]), (3, ["moving", "unconfirmed"]))
        self.assertLess(took_s, 6.0)
        self.assertFalse({"Mode", "RobotEnable"} & set(self.arm.names()))
        self.assertGreater(self.arm.names().count("StopMotion"), 3)

    def test_an_overdue_stop_reaches_the_shell_as_a_line(self):
        """No page is there to call for the emergency stop, so the process asks the shell to."""
        self.arm.stop_default = 14
        seen = []

        def overdue(messages):
            self.controller.pause_stream()
            wait_until(lambda: {"type": "alert"} in messages(), 4.0)
            seen.extend(messages())
            self.arm.stop_default = "ok"
            self.controller.resume_stream()
            wait_until(lambda: messages()[-1] == {"type": "arm", "state": "stopped"}, 4.0)

        code, states, _ = self.leave_while_moving(overdue)
        self.assertEqual([item for item in seen if item["type"] == "alert"], [{"type": "alert"}])
        self.assertEqual((code, states[-2:]), (0, ["stopped", "disconnected"]))

    def test_the_shell_says_whether_its_window_is_in_front(self):
        from fr5desk import backend

        desk, seen = mock.Mock(), []
        desk.motion.shell_beat.side_effect = lambda: seen.append(desk.window_active)
        sent = ({"type": "active", "value": False}, {"type": "beat"}, {"type": "active", "value": True}, {"type": "beat"})
        with mock.patch("sys.stdin", [json.dumps(message) for message in sent]):
            backend._read_shell(desk, mock.Mock(), mock.Mock())
        self.assertEqual(seen, [False, True])


@unittest.skipIf(RobotStatePkg is None or aiohttp is None, "needs the vendor SDK and aiohttp (fr5-local)")
class AlertOrderTest(unittest.TestCase):
    def test_a_call_that_no_page_shows_always_reaches_the_shell(self):
        """Every order of calls in steps of 0.1 s, with a page that shows them a step later and hangs at some point."""
        from fr5desk import desk as desk_module

        clock, calls = types.SimpleNamespace(now=0.0), (None, "alert", "estop_first")
        with mock.patch.object(desk_module, "time", types.SimpleNamespace(monotonic=lambda: clock.now)):
            for order in itertools.product(calls, repeat=6):
                for hangs_at in range(7):
                    for last in calls[1:]:
                        self.assertTrue(self.told(clock, [*order, *[last] * 6], hangs_at), (order, hangs_at, last))

    @staticmethod
    def told(clock, order, hangs_at) -> bool:
        from fr5desk.desk import DeskApp

        sent = []
        desk = types.SimpleNamespace(shell_send=sent.append, window_active=True)
        DeskApp.control_page_gone(desk)
        desk._alert_due_at = clock.now = 100.0
        on_screen = None
        for step, call in enumerate(order):
            clock.now += 0.1
            if on_screen == call:
                sent.clear()        # whatever was told before, the page shows what matters now
            DeskApp._check_alert(desk, {name: name == call for name in ("alert", "estop_first")})
            if step < hangs_at:
                on_screen = desk.page_shows = call
        return on_screen == order[-1] or bool(sent)


@unittest.skipIf(RobotStatePkg is None or aiohttp is None, "needs the vendor SDK and aiohttp (fr5-local)")
class AlertTest(unittest.TestCase):
    """The shell is asked to call for the emergency stop when no page says that it does."""

    def setUp(self):
        from _desk_harness import DeskHarness

        self.harness = DeskHarness()
        self.addCleanup(self.harness.close)
        self.lines = []
        self.harness.desk.shell_send = self.lines.append

    def test_the_alert_goes_to_the_shell_once_unless_the_page_shows_it(self):
        desk = self.harness.desk
        self.harness.desk._tasks[0].cancel()        # _alert_loop: this test does the looking
        checking = {"alert": False, "can_confirm": False, "estop_first": False}
        alert, estop_first = {**checking, "alert": True}, {**checking, "estop_first": True}

        def look(stop, for_s):
            until = time.monotonic() + for_s
            while time.monotonic() < until:
                desk._check_alert(stop)
                time.sleep(0.02)
            return len(self.lines)

        self.assertEqual(look(checking, 0.6), 0)
        self.assertEqual(look(alert, 0.3), 0)
        desk.page_shows = "alert"
        self.assertEqual(look(alert, 0.4), 0)
        desk.page_shows = None
        self.assertEqual(look(None, 0.05), 0)       # over; the next alert has to be shown too
        self.assertEqual(look(alert, 0.3), 0)
        self.assertEqual(look(alert, 0.4), 1)
        self.assertEqual(look(alert, 0.5), 1)
        self.assertEqual(self.lines, [{"type": "alert"}])

        self.lines.clear()
        look(None, 0.05)
        desk.page_shows = "alert"                   # the page may hear of it before this look
        self.assertEqual(look(alert, 0.5), 0)
        desk.control_page_gone()                    # and what it showed with it
        self.assertEqual(look(alert, 0.3), 0)
        self.assertEqual(look(alert, 0.3), 1)

        # An arm that may still start: the same, and what is shown for one call does not count for the other.
        self.lines.clear()
        look(None, 0.05)
        desk.page_shows = "estop_first"
        self.assertEqual(look(estop_first, 0.5), 0)
        self.assertEqual(look(alert, 0.3), 0)
        self.assertEqual(look(alert, 0.3), 1)
        desk.page_shows = "alert"
        self.assertEqual(look(estop_first, 0.6), 2)

        # Behind another program: the page shows it, and nobody sees it.
        self.lines.clear()
        look(None, 0.05)
        desk.page_shows = "alert"
        self.assertEqual(look(alert, 0.5), 0)
        desk.window_active = False
        self.assertEqual(look(alert, 0.3), 0)
        self.assertEqual(look(alert, 0.3), 1)
        self.assertEqual(look(alert, 0.6), 1)
        desk.window_active = True                   # somebody came back and left again
        look(alert, 0.05)
        desk.window_active = False
        self.assertEqual(look(alert, 0.6), 2)
        desk.window_active = True

        # A page that hangs, and data that stutter or an arm at the edge of standing.
        self.lines.clear()
        desk.page_shows = None
        look(None, 0.05)
        for _ in range(3):
            look(alert, 0.3)
            look(checking, 0.1)
        self.assertGreater(len(self.lines), 0)
        # Two short calls far apart leave the page its time.
        self.lines.clear()
        look(None, 0.05)
        look(alert, 0.1)
        look(checking, 0.5)
        self.assertEqual(look(alert, 0.3), 0)

    def test_a_page_that_stops_reading_is_cut_off_and_delays_nobody(self):
        """A page only watching stops taking data: the other one goes on getting its own, the alert its look."""
        import asyncio
        import socket

        from fr5desk.desk import SEND_WITHIN_S

        desk, loop = self.harness.desk, self.harness.loop
        looks = []
        check = desk._check_alert
        desk._check_alert = lambda stop: (looks.append(time.monotonic()), check(stop))

        async def scene():
            async with aiohttp.ClientSession() as client:
                good = await client.ws_connect(f"{self.harness.base}/ws")
                await good.send_json({"type": "auth", "token": ""})
                stuck = await client.ws_connect(f"{self.harness.base}/ws")
                await stuck.send_json({"type": "auth", "token": ""})
                while len(desk.viewers) < 2:
                    await asyncio.sleep(0.01)
                stuck._response.connection.transport.pause_reading()
                for transport in desk._transports.values():     # small buffers, or this takes a minute
                    transport.get_extra_info("socket").setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
                got, until = [], time.monotonic() + 8
                filling = asyncio.create_task(self.fill(desk))
                while len(desk.viewers) == 2 and time.monotonic() < until:
                    message = await good.receive(timeout=2)
                    got.append(time.monotonic())
                    self.assertEqual(message.type, aiohttp.WSMsgType.TEXT)
                filling.cancel()
                return len(desk.viewers), max(b - a for a, b in zip(got, got[1:]))

        with self.assertLogs("fr5desk.desk", "WARNING"):
            viewers, longest = asyncio.run_coroutine_threadsafe(scene(), loop).result(20)
        self.assertEqual(viewers, 1)
        self.assertLess(longest, SEND_WITHIN_S + 0.7)
        self.assertLess(max(b - a for a, b in zip(looks, looks[1:])), 0.6)

    @staticmethod
    async def fill(desk):
        while True:
            await desk.push("toast", {"level": "info", "text": "x" * 200_000})

    def test_leaving_does_not_wait_for_a_page_that_hangs(self):
        """desk.stop closes the pages before it brings the arm to rest."""
        import asyncio

        from fr5desk.desk import SEND_WITHIN_S

        class Hanging:
            closed = False

            async def close(self):
                await asyncio.sleep(30)

        desk = self.harness.desk
        started = time.monotonic()
        desk.viewers.add(Hanging())
        asyncio.run_coroutine_threadsafe(desk.stop(None), self.harness.loop).result(10)
        self.assertLess(time.monotonic() - started, SEND_WITHIN_S + 2.0)
        desk.viewers.clear()

    def release_an_arm_that_does_not_stop(self):
        """The time of the release, on the way to the start 12° away."""
        from fr5lab.trajectory import cycloidal_trajectory

        motion, arm = self.harness.desk.motion, self.harness.virtual_arm
        self.harness.controller.q[0] += 12.0
        arm.move_rate_deg_s, arm.stop_default = 2.0, "ignored"
        self.assertEqual(motion.prepare()["reasons"], [])
        motion.arm("start", cycloidal_trajectory(START, [3.0, 0, 0, 0, 0, 0], 0.4), None, lambda record: None)
        motion.hold(True)
        beat = Beat(motion.page_beat, 0.03)
        self.addCleanup(beat.stop)
        self.assertTrue(wait_until(lambda: "MoveJ" in arm.names()))
        motion.hold(False)
        return time.monotonic()

    def test_a_page_that_showed_the_alert_and_went_away_leaves_it_to_the_shell(self):
        import asyncio

        from _desk_harness import TOKEN

        async def scene():
            async with aiohttp.ClientSession() as client:
                page = await client.ws_connect(f"{self.harness.base}/ws")
                await page.send_json({"type": "auth", "token": TOKEN})
                await asyncio.to_thread(self.release_an_arm_that_does_not_stop)
                while True:
                    message = await page.receive_json(timeout=5)
                    if message["type"] == "status" and (message["data"]["stop"] or {}).get("alert"):
                        break
                await page.send_json({"type": "alert_shown", "call": "alert"})
                await asyncio.sleep(0.8)
                return list(self.lines)

        self.assertEqual(asyncio.run_coroutine_threadsafe(scene(), self.harness.loop).result(20), [])
        self.assertTrue(wait_until(lambda: self.lines, 2.0))
        self.assertEqual(self.lines, [{"type": "alert"}])
        self.harness.virtual_arm.stop_default = "ok"
        self.assertTrue(wait_until(lambda: not self.harness.desk.motion.status()["moving"]))

    def test_an_arm_that_does_not_stop_is_noticed_without_any_page(self):
        """The page is gone altogether: the backend still looks at the stop and tells the shell."""
        motion, released = self.harness.desk.motion, self.release_an_arm_that_does_not_stop()
        self.assertTrue(wait_until(lambda: self.lines, 4.0))
        self.assertGreater(time.monotonic() - released, 1.3)
        self.assertEqual(self.lines, [{"type": "alert"}])
        self.harness.virtual_arm.stop_default = "ok"
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))


if __name__ == "__main__":
    unittest.main()
