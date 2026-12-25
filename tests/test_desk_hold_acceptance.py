"""What tests/desk_hold_acceptance.py must not let pass: its checks on made-up records and states, without an arm."""

import asyncio
import contextlib
import csv
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from _virtual_controller import RobotStatePkg

READY = RobotStatePkg is not None and importlib.util.find_spec("aiohttp")
if READY:
    import desk_hold_acceptance as acceptance

PERIOD_S = 0.01


@unittest.skipUnless(READY, "needs the vendor SDK and aiohttp (fr5-local)")
class StartMovesTest(unittest.TestCase):
    """Five releases on a 10° way at 5 °/s, 0.2 s of motion and 1 s of rest each, then the arrival."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.rates, self.moves, self.stops = [], [], []
        for index in range(6):
            self.moves.append({"sent_pc_time_s": round(len(self.rates) * PERIOD_S, 3), "result": 0})
            self.rates += [5.0] * (100 if index == 5 else 20)
            if index < 5:
                self.rates += [0.0] * 10
                self.stops.append({"confirmed_pc_time_s": round(len(self.rates) * PERIOD_S, 3), "confirmed_ms": 150.0,
                                   "confirmed_by": "still", "watched_for_late_start": False})
                self.rates += [0.0] * 90
        self.rates += [0.0] * 30

    def problems(self):
        angle = 0.0
        with (self.directory / "actual_state_20004.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["pc_time_s", "robot_state", "motion_queue"] + [f"q{j}_deg" for j in range(1, 7)]
                            + [f"q{j}_deg_s" for j in range(1, 7)])
            for index, rate in enumerate(self.rates):
                angle += rate * PERIOD_S
                writer.writerow([index * PERIOD_S, 2 if rate else 1, 0, angle, 0, 0, 0, 0, 0, rate, 0, 0, 0, 0, 0])
        (self.directory / "stop.json").write_text(json.dumps({"moves": self.moves, "stops": self.stops}))
        return acceptance.check_start_moves(self.directory)["problems"]

    def test_five_good_stops(self):
        self.assertEqual(self.problems(), [])

    def test_an_arm_that_starts_after_a_confirmed_stop(self):
        begin = int(self.stops[2]["confirmed_pc_time_s"] / PERIOD_S) + 30
        self.rates[begin:begin + 5] = [5.0] * 5
        problem, = self.problems()
        self.assertIn("after stop 3 was confirmed a joint turned at 5.00 °/s", problem)

    def test_an_arm_that_turns_after_the_last_stop_without_a_next_move(self):
        del self.moves[-1]
        self.assertTrue(any("after stop 5" in text for text in self.problems()))

    def test_a_slow_stop_and_one_that_only_took_its_watching_time(self):
        self.stops[0].update(confirmed_ms=2050.0, watched_for_late_start=True)
        self.assertEqual(self.problems(), [])
        self.stops[1].update(confirmed_ms=1200.0)
        self.stops[3].update(confirmed_by="teacher")
        self.assertEqual(len(self.problems()), 2)

    def test_a_missing_stop(self):
        del self.stops[-1], self.moves[-1]
        self.assertIn("4 stops and 5 moves for 5 releases", self.problems())


@unittest.skipUnless(READY, "needs the vendor SDK and aiohttp (fr5-local)")
class StopProblemsTest(unittest.TestCase):
    def test_reason_proof_and_time(self):
        start = list(acceptance.presets.START_DEG)
        good = {"reason": "软件界面没有响应（212 ms 未收到）", "confirmed_by": "still", "confirmed_ms": 420.0,
                "final_q_deg": [start[0], start[1] - 7.0, *start[2:]]}
        expected = acceptance.STOP_REASONS["page_beat"]
        self.assertEqual(acceptance.stop_problems(good, expected), [])
        self.assertEqual(acceptance.stop_problems(None, expected), ["no stop.json"])
        for change in ({"reason": "松开运行按钮"}, {"confirmed_by": "teacher"}, {"confirmed_ms": 1300.0},
                       {"final_q_deg": start}, {"final_q_deg": None}):
            with self.subTest(change):
                self.assertEqual(len(acceptance.stop_problems({**good, **change}, expected)), 1)

    def test_nothing_follows_a_scenario_that_went_wrong(self):
        good, bad = {"name": "a", "problems": []}, {"name": "b", "problems": ["still moving"]}
        acceptance.go_on({"results": []})
        acceptance.go_on({"results": [good]})
        with self.assertRaises(acceptance.Problem):
            acceptance.go_on({"results": [good, bad]})


@unittest.skipUnless(READY, "needs the vendor SDK and aiohttp (fr5-local)")
class BeforeTheFirstMotionTest(unittest.TestCase):
    def test_the_way_is_printed_and_nothing_moves_without_an_answer(self):
        """A closed input is no answer, neither is a refusal, and an arm that was moved goes another way."""
        def state(q_deg, level="ok"):
            return {"status": {"q_deg": q_deg, "items": [{"key": "state20004", "level": level}]},
                    "condition": {"start_deg": [1.25] * 6}}

        there = state([6.5] * 6)
        for sent, later, posts in ((b"\n", there, ["prepare"]), (b"", there, []), (b"n\n", there, []), (b" \n", there, []),
                                   (b"\n", state([6.5] * 5 + [7.0]), []), (b"\n", state([6.5] * 6, "error"), [])):
            with self.subTest(sent, later=later["status"]):
                driver, printed = mock.Mock(asked=False), io.StringIO()
                driver.backend.robot_ip = "127.0.0.9"
                driver.state = mock.AsyncMock(side_effect=[there, later])
                driver.post = mock.AsyncMock(return_value={"real": {"needs_enable": False, "needs_auto": False,
                                                                    "preflight": [], "reasons": []}})
                reading, writing = os.pipe()
                os.write(writing, sent)
                os.close(writing)
                with open(reading) as stdin, mock.patch("sys.stdin", stdin), contextlib.redirect_stdout(printed):
                    if posts:
                        asyncio.run(acceptance.ready_arm(driver))
                    else:
                        self.assertRaises(RuntimeError, asyncio.run, acceptance.ready_arm(driver))
                self.assertRegex(printed.getvalue(), r"(?s)当前 +6\.50.*目标 +1\.25")
                self.assertEqual([call.args[0].rsplit("/", 1)[1] for call in driver.post.await_args_list], posts)
        self.assertRaises(RuntimeError, acceptance.ask, None, [0.0] * 6, "127.0.0.9")

    def test_a_real_arm_is_not_moved_by_a_pipe(self):
        printed = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("\n")), contextlib.redirect_stdout(printed):
            with self.assertRaisesRegex(RuntimeError, "terminal"):
                acceptance.ask([0.0] * 6, [1.0] * 6, "10.0.0.9")
        self.assertEqual(printed.getvalue(), "")

    def test_an_enter_typed_ahead_is_no_answer(self):
        import pty

        ours, theirs = pty.openpty()
        self.addCleanup(os.close, ours)
        os.write(ours, b"\n\n")
        with open(theirs) as stdin, mock.patch("sys.stdin", stdin), contextlib.redirect_stdout(io.StringIO()):
            acceptance.ask([0.0] * 6, [1.0] * 6, "10.0.0.9")
            self.assertFalse(acceptance.select.select([stdin], [], [], 0.2)[0])
            os.write(ours, b"\n")
            self.assertTrue(acceptance.select.select([stdin], [], [], 2.0)[0])
            acceptance.answer()

    def test_an_arm_moved_after_the_question_is_left_alone(self):
        self.assert_not_enabled("\n", moved_to=[9.0, -59.0, 35.0, -67.0, -85.0, -136.0])

    def test_the_second_connection_asks_before_it_enables_the_arm(self):
        self.assert_not_enabled("")
        self.assert_not_enabled("n\n")

    def assert_not_enabled(self, typed, moved_to=None):
        arm, reader = mock.Mock(), mock.Mock()
        reader.start.return_value = reader
        pose = [6.5, -59.0, 35.0, -67.0, -85.0, -136.0]
        reader.wait_for_frame.return_value.pkg.jt_cur_pos = pose
        latest = mock.Mock()
        latest.value.return_value = moved_to or pose
        args, summary = mock.Mock(station=None), {"results": []}
        with mock.patch.object(acceptance.station_module, "load", return_value=mock.Mock(robot_ip="127.0.0.9")), \
                mock.patch.object(acceptance, "StateReader", return_value=reader), \
                mock.patch.object(acceptance.robot_arm, "connect", return_value=arm), \
                mock.patch.object(acceptance.robot_arm, "blocking_reasons", return_value=[]), \
                mock.patch.object(acceptance.robot_arm, "latest_frame", return_value=latest), \
                mock.patch("sys.stdin", io.StringIO(typed)), contextlib.redirect_stdout(io.StringIO()):
            self.assertRaises(RuntimeError, acceptance.second_connection, args, Path("."), summary)
        self.assertEqual([call[0] for call in arm.method_calls], ["CloseRPC", "CloseRPC"])

    def test_the_results_of_an_earlier_run_are_kept(self):
        with tempfile.TemporaryDirectory() as directory:
            earlier = Path(directory) / "summary.json"
            earlier.write_text("{}")
            with mock.patch("sys.argv", ["x", "--station", "none.toml", "--out", directory]), \
                    contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                acceptance.main()
            self.assertEqual(earlier.read_text(), "{}")


@unittest.skipUnless(READY, "needs the vendor SDK and aiohttp (fr5-local)")
class WatchedArmTest(unittest.TestCase):
    """After a release the script asks for the emergency stop when the arm is not known to stand."""

    LIVE, GONE = ([{"key": "state20004", "level": level}, {"key": "mode", "level": "ok"}] for level in ("ok", "error"))
    STANDING = {"moving": False, "stop": None, "q_deg": [0.0] * 6, "items": LIVE}
    CHECKING = {"alert": False, "can_confirm": False, "estop_first": False}

    def driver(self, status_at):
        """A Driver whose backend answers ``status_at(seconds since now)``; it only counts the presses."""
        began = time.monotonic()
        driver = acceptance.Driver(mock.Mock(), None)
        driver.presses = 0

        async def state():
            status = {**self.STANDING, **status_at(time.monotonic() - began)}
            return {"status": status, "real": {"phase": "idle"}}

        async def hold(*args, **kwargs):
            driver.presses += 1

        async def post(*args, **kwargs):
            return {}

        driver.state, driver.hold, driver.post = state, hold, post
        return driver

    def release(self, status_at, **limits):
        """The error (None when all went well), what was printed, and the number of presses."""
        driver, printed, error = self.driver(status_at), io.StringIO(), None
        with mock.patch.multiple(acceptance, **{"PAUSE_S": 0.1, "RELEASE_WITHIN_S": 0.3, **limits}), \
                contextlib.redirect_stdout(printed):
            try:
                asyncio.run(driver.release_on_the_way([0.5, 0.5]))
            except acceptance.Danger as danger:
                error = danger
        return error, printed.getvalue(), driver.presses

    def test_an_arm_that_stops(self):
        error, printed, presses = self.release(lambda at: {"moving": at < 0.1})
        self.assertIsNone(error)
        self.assertNotIn("急停", printed)
        self.assertEqual(presses, 3)        # two releases and the arrival

    def test_the_emergency_stop_is_called_for_at_the_first_release(self):
        cases = {
            "overdue": lambda at: {"moving": True, "stop": {**self.CHECKING, "alert": True}},
            "no stop got through": lambda at: {"moving": True, "stop": {**self.CHECKING, "estop_first": True}},
            "never proven": lambda at: {"moving": True, "stop": self.CHECKING},
            "moves by itself": lambda at: {"q_deg": [20 * at, 0, 0, 0, 0, 0]},
            "stream gone": lambda at: {"items": self.GONE},
            "no frame": lambda at: {"q_deg": None, "items": self.GONE},
        }
        for name, status_at in cases.items():
            with self.subTest(name):
                began, limit_s = time.monotonic(), 0.3 if name == "never proven" else 2.0
                error, printed, presses = self.release(status_at, RELEASE_WITHIN_S=limit_s)
                self.assertIsInstance(error, acceptance.Danger)
                self.assertLess(time.monotonic() - began, 1.5)
                self.assertIn("请立即按下急停按钮", printed)
                self.assertEqual(presses, 1)

    def test_the_next_press_waits_for_live_data(self):
        """The arm moved during a gap in the data that ends after the pause."""
        def status_at(at):
            gap = at < 0.25
            return {"q_deg": [0.0 if gap else 3.0, 0, 0, 0, 0, 0], "items": self.GONE if gap else self.LIVE}

        error, printed, presses = self.release(status_at)
        self.assertIn("moved 3.000", str(error))
        self.assertEqual(presses, 1)


if __name__ == "__main__":
    unittest.main()
