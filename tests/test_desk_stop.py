"""A stop is over only when the controller's data prove it (fr5desk.motion, plan 1.1, 1.2, 1.4, 1.5).

StopMotion that is refused, lost or ignored, a state word that says "stopped" too early, a MoveJ whose
reply never comes, a lost 20004 stream, and leaving the software meanwhile. Part of the tests run the
real vendor SDK against tests/_virtual_controller.CommandServer; nothing here talks to a real arm.
"""

import contextlib
import csv
import io
import json
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from _desk_motion import START, MotionCase, wait_until
from _virtual_controller import CommandServer, RobotStatePkg

if RobotStatePkg is not None:
    from akai_fr_xmlrpc import AkaiFrXmlRPC, connection
    from fr5desk import motion as desk_motion
    from fr5desk import words
    from fr5desk.motion import MotionError, _rest_began, _standstill, _Stop
    from fr5lab.robot import arm as robot_arm

OFF_START = np.add(START, [12.0, 0, 0, 0, 0, 0]).tolist()
LEAVING = {"Mode", "RobotEnable", "CloseRPC"}


def frame(at, rate=0.0, state=1, estop=0):
    return SimpleNamespace(pc_time_s=at, pkg=SimpleNamespace(actual_qd=[0.0, rate, 0, 0, 0, 0], robot_state=state,
                                                             EmergencyStop=estop))


def stream(start, end, period_s=0.008, **values):
    return [frame(at, **values) for at in np.arange(start, end, period_s).tolist()]


@unittest.skipIf(RobotStatePkg is None, "akai_fr_xmlrpc not installed")
class RulesTest(unittest.TestCase):
    """What counts as standing, and when a teacher may say so; times in s, the stop command goes out at 10.0."""

    def test_only_an_unbroken_stretch_after_the_command_proves_a_standstill(self):
        long_ago = stream(8.0, 10.0)
        cases = {
            "0.1 s of rest": (stream(10.02, 10.15), 10.15, "still"),
            "rest before the command": (long_ago, 10.0, None),
            "partly before the command": (long_ago + stream(10.0, 10.06), 10.06, None),
            "too short after turning": (stream(10.0, 10.1, rate=3.0) + stream(10.1, 10.17), 10.17, None),
            "a gap": (stream(10.02, 10.08) + stream(10.14, 10.2), 10.2, None),
            "old frames": (stream(10.02, 10.3), 10.5, None),
            "still running by the state word": (stream(10.02, 10.3, state=2), 10.3, None),
            "stopped by the state word, but turning": (stream(10.02, 10.3, rate=0.6), 10.3, None),
            "emergency stop, state word running": (stream(10.02, 10.3, state=2, estop=1), 10.3, "estop"),
            "emergency stop, still turning": (stream(10.02, 10.3, rate=4.0, estop=1), 10.3, None),
            "no frames": ([], 10.3, None),
        }
        for name, (frames, now, proof) in cases.items():
            with self.subTest(name):
                found = _standstill(frames, now, 10.0)
                self.assertEqual(None if found is None else found[1], proof)

    def test_the_rest_began_when_the_joints_stopped_turning(self):
        frames = stream(10.0, 10.2, rate=5.0) + stream(10.2, 11.0)
        self.assertAlmostEqual(_rest_began(frames, 10.0), 10.2, places=3)
        self.assertGreater(_rest_began(stream(9.0, 11.0), 10.0), 10.0)      # not before the command
        self.assertAlmostEqual(_rest_began(stream(10.0, 10.3) + stream(10.6, 11.0), 10.0), 10.6, places=3)

    def test_a_motion_that_may_still_start_is_waited_for(self):
        def stop(lost_reply, accepted_at, stop_motions=1, unstarted=False):
            return _Stop("", 9.5, "", lost_reply, unstarted, first_command=10.0, accepted_at=accepted_at,
                         stop_motions=stop_motions)

        self.assertTrue(stop(False, 10.0).watched(10.1))
        self.assertTrue(stop(False, None, 0).watched(10.1))         # ServoMoveEnd was accepted
        self.assertFalse(stop(False, None).watched(11.9))
        self.assertTrue(stop(False, None).watched(12.0))
        self.assertFalse(stop(True, None).watched(60.0))            # refused all the time: it may start any time
        self.assertFalse(stop(True, 11.5).watched(13.4))
        self.assertTrue(stop(True, 11.5).watched(13.5))
        self.assertFalse(stop(False, 10.0, unstarted=True).watched(11.9))       # accepted, but nothing has turned
        self.assertTrue(stop(False, 10.0, unstarted=True).watched(12.0))

    def test_only_the_watching_may_take_longer_than_a_second(self):
        def in_time(rest_at, confirmed_at, **options):
            return _Stop("", 10.0, "", first_command=10.0, accepted_at=10.0, stop_motions=1, rest_at=rest_at,
                         confirmed_at=confirmed_at, confirmed_by="still", **options).in_time

        self.assertTrue(in_time(10.3, 10.4))
        self.assertFalse(in_time(10.3, 11.1))
        self.assertTrue(in_time(10.0, 12.1, unstarted=True))
        self.assertFalse(in_time(11.7, 12.1, unstarted=True))
        self.assertFalse(in_time(10.0, 13.1, unstarted=True))
        self.assertFalse(in_time(10.0, 12.1, lost_reply=True))

    def test_when_a_teacher_may_confirm(self):
        stop = _Stop("", 9.5, "", False, first_command=10.0)
        lost = _Stop("", 9.5, "", True, first_command=10.6, stop_motions=1)
        late = _Stop("", 9.5, "", False, True, first_command=10.6, stop_motions=5, accepted_at=12.0)
        for name, item, now, moving, allowed in (
                ("no stop command yet", _Stop("", 9.5, "", False), 20.0, None, False),
                ("turning", stop, 20.0, True, False),
                ("no data", stop, 10.5, None, True),
                ("standing by the data, for a moment", stop, 12.4, False, False),
                ("standing by the data, for a while", stop, 12.5, False, True),
                ("no data, but MoveJ may start late", lost, 12.5, None, False),
                ("no data, MoveJ had its time", lost, 12.6, None, True),
                ("standing, but no stop got through to a MoveJ", lost, 60.0, False, False),
                ("no data, stopped late", late, 13.9, None, False),
                ("no data, stopped late, MoveJ had its time", late, 14.0, None, True),
                ("standing, stopped late, MoveJ had its time", late, 14.0, False, True)):
            with self.subTest(name):
                self.assertEqual(item.teacher_may_confirm(now, moving), allowed)

    def test_an_sdk_that_may_send_a_movej_twice_is_refused(self):
        self.assertIsNone(robot_arm.sdk_problem())
        with mock.patch.object(connection, "FR5_PATCH", robot_arm.SDK_PATCH - 1):       # an older copy
            self.assertEqual(robot_arm.sdk_problem(), robot_arm.WRONG_SDK)
        with mock.patch.object(connection, "FR5_PATCH"):        # the vendor's own
            del connection.FR5_PATCH
            self.assertEqual(robot_arm.sdk_problem(), robot_arm.WRONG_SDK)
        self.assertEqual(words.plain(robot_arm.WRONG_SDK), words.SDK_MISSING)


class Watch:
    """Samples status() every 20 ms on its own thread, as the page does at 10 Hz."""

    def __init__(self, motion):
        self.motion, self.samples, self._done = motion, [], threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._done.is_set():
            status = self.motion.status()
            self.samples.append((time.perf_counter(), status["stop"], status["moving"]))
            time.sleep(0.02)

    def stop(self):
        self._done.set()
        self._thread.join()
        return self.samples

    def alerts(self):
        return [at for at, stop, _ in self.samples if stop and stop["alert"]]


class StopCase(MotionCase):
    def move_to_start(self, held_s=0.25, **options):
        """Move to the start from 12° away at 8 °/s with the button held for ``held_s``, then release."""
        options.setdefault("move_rate_deg_s", 8.0)
        change = options.pop("change", lambda controller, arm: None)
        controller, arm, motion = self.start_motion(q=OFF_START, **options)
        self.prepare_and_arm(motion, phase="start")
        change(controller, arm)
        self.watch = Watch(motion)
        self.addCleanup(self.watch.stop)
        beat = self.press(motion)
        self.assertTrue(wait_until(lambda: "MoveJ" in arm.names()))
        time.sleep(held_s)
        motion.hold(False)
        beat.pause()
        self.released, self.motion_thread = time.perf_counter(), motion._last_thread
        return controller, arm, motion

    def saved(self):
        """stop.json of the move to the start; it is written after the job, by the thread of the motion."""
        self.assertTrue(wait_until(lambda: (self.run_dir / "stop.json").exists(), 4.0))
        self.motion_thread.join(4.0)
        return json.loads((self.run_dir / "stop.json").read_text(encoding="utf-8"))

    def let_go(self, controller, arm):
        """The virtual arm obeys StopMotion from now on."""
        arm.stops.clear()
        arm.stop_default = "ok"

    def short_of_start(self, controller):
        return abs(controller.q[0] - START[0]) > 0.5


class ProvenStopTest(StopCase):
    # The arm keeps moving although it was told to stop

    def test_a_stop_that_is_ignored_or_only_claimed_is_sent_again(self):
        """AC1.1c: return value 0 and robot_state 1 do not count while a joint turns."""
        def pretend(controller, arm):
            arm.stops.extend(["ignored", "ignored"])
            controller.state_word = 1

        controller, arm, motion = self.move_to_start(change=pretend)
        self.assertTrue(wait_until(lambda: arm.names().count("StopMotion") == 2))
        self.assertTrue(motion.status()["moving"])
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))
        self.assertEqual(arm.names().count("StopMotion"), 3)
        self.assertEqual(controller.qd, [0.0] * 6)
        self.assertTrue(self.short_of_start(controller))

    def test_one_that_never_stops_calls_for_the_emergency_stop(self):
        """AC1.1b: within 1.5 s of the release, until the emergency stop; pressing again does not carry on."""
        def deaf(controller, arm):
            arm.stop_default = 14

        controller, arm, motion = self.move_to_start(change=deaf)
        self.assertTrue(wait_until(lambda: self.watch.alerts(), 2.0))
        self.assertLess(self.watch.alerts()[0] - self.released, 1.5)
        self.assertGreater(self.watch.alerts()[0] - self.released, 0.95)
        self.assertEqual(motion.status()["stop"], {"alert": True, "can_confirm": False, "estop_first": False})
        self.assertIn("unconfirmed", self.states)
        with self.assertRaisesRegex(MotionError, "还在动"):
            motion.confirm_stopped()
        beat = self.press(motion)
        time.sleep(0.3)
        self.assertEqual(arm.names().count("MoveJ"), 1)
        self.assertTrue(motion.status()["moving"])
        controller.estop = 1
        controller.halt()
        record = self.record()
        beat.pause()
        self.assertEqual((record.outcome, record.stop["confirmed_by"]), ("failed", "estop"))
        self.assertIn("松开运行按钮；机械臂没有及时停下", record.reason)
        self.assertTrue(set(record.stop["commands"][0]) >= {"command", "sent_ms", "result", "reply_ms"})
        self.assertIsNone(motion.status()["stop"])
        self.assertIsNone(motion.status()["armed"])

    # MoveJ without a reply

    def test_the_call_for_the_emergency_stop_does_not_wait_for_a_hanging_movej(self):
        def deaf(controller, arm):
            arm.move_reply_lost, arm.stop_default = True, 14

        controller, _, _ = self.move_to_start(held_s=0.0, change=deaf)
        self.assertTrue(wait_until(lambda: self.watch.alerts(), 2.0))
        self.assertLess(self.watch.alerts()[0] - self.released, 1.5)
        controller.estop = 1
        controller.halt()
        record = self.record()
        self.assertEqual(record.outcome, "failed")
        self.assertGreater(record.stop["commands"][0]["sent_ms"], 700.0)     # since the release, not since the timeout

    def test_a_release_during_the_movej_call_counts_although_the_button_is_down_again(self):
        """Seen by status() only: the motion thread waits for the reply meanwhile."""
        def slow(controller, arm):
            arm.move_reply_s = 0.5

        controller, arm, motion = self.move_to_start(held_s=0.0, change=slow)
        self.assertTrue(wait_until(lambda: motion._cause is not None))
        self.press(motion)
        self.assertTrue(wait_until(lambda: "StopMotion" in arm.names()))
        self.assertEqual(arm.names().count("MoveJ"), 1)
        self.assertTrue(wait_until(lambda: arm.names().count("MoveJ") == 2))        # the second press, from rest
        self.assertEqual(self.record().outcome, "completed")

    def test_a_release_counts_although_nobody_looked_before_the_next_press(self):
        """The button is down again within the 0.1 s between two status checks."""
        for name, let_go in (("button", lambda motion: motion.hold(False)),
                             ("window", lambda motion: motion.shell_event("blur"))):
            with self.subTest(name):
                self.finished.clear()
                controller, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0)
                arm.move_reply_s = 0.4
                self.prepare_and_arm(motion, phase="start")
                self.press(motion)
                self.assertTrue(wait_until(lambda: "MoveJ" in arm.names()))
                let_go(motion)
                motion.hold(True)
                self.assertTrue(wait_until(lambda: "StopMotion" in arm.names()))
                self.assertEqual(arm.names().count("MoveJ"), 1)
                self.assertEqual(self.record().outcome, "completed")        # by the second press
                self.assertEqual(arm.names().count("MoveJ"), 2)

    # An accepted MoveJ that has not started when the button is released

    def test_a_short_press_is_watched_for_a_late_start(self):
        """Nothing turns: 2 s without an alarm, and the next press goes on."""
        def never(controller, arm):
            arm.move_delay_s = None

        controller, arm, motion = self.move_to_start(held_s=0.05, change=never)
        self.assertTrue(wait_until(lambda: not motion.status()["moving"], 4.0))
        self.assertGreater(time.perf_counter() - self.released, 2.0)
        self.assertEqual((self.watch.alerts(), arm.names().count("StopMotion")), ([], 7))
        arm.move_delay_s, arm.move_rate_deg_s = 0.0, 40.0
        self.press(motion)
        self.assertEqual(self.record().outcome, "completed")
        stop, = self.saved()["stops"]
        self.assertTrue(stop["watched_for_late_start"])
        self.assertLess(stop["robot_stopped_s"], 0.5)

    def test_an_accepted_movej_that_starts_after_the_stop_is_stopped(self):
        """The first StopMotion found nothing to stop; whether the job may go on depends on how late it was."""
        for delay_s, goes_on in ((0.45, True), (1.5, False)):
            with self.subTest(delay_s):
                self.finished.clear()

                def late(controller, arm):
                    arm.move_delay_s = delay_s

                controller, arm, motion = self.move_to_start(held_s=0.05, change=late)
                self.assertTrue(wait_until(lambda: not motion.status()["moving"], 4.0))
                self.assertNotAlmostEqual(controller.q[0], OFF_START[0], places=2)      # it did start
                self.assertEqual(controller.qd, [0.0] * 6)
                self.assertTrue(self.short_of_start(controller))
                self.assertEqual(motion.status()["armed"], "start" if goes_on else None)
                if goes_on:         # once it has started and stopped there is nothing left to wait for
                    self.assertLess(time.perf_counter() - self.released, 1.8)
                else:
                    self.assertIn("机械臂没有及时停下", self.record().reason)

    def test_the_motion_before_the_last_stop_is_not_the_start_of_the_next_movej(self):
        """Pressed again within the frames looked at: the second MoveJ has not turned a joint yet."""
        controller, arm, motion = self.move_to_start(held_s=0.4)
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))
        arm.move_delay_s = None
        beat = self.press(motion)
        self.assertTrue(wait_until(lambda: arm.names().count("MoveJ") == 2))
        time.sleep(0.05)
        motion.hold(False)
        beat.pause()
        released = time.perf_counter()
        self.assertTrue(wait_until(lambda: not motion.status()["moving"], 4.0))
        self.assertGreater(time.perf_counter() - released, 2.0)
        motion.disconnect()
        self.assertEqual([stop["watched_for_late_start"] for stop in self.saved()["stops"]], [False, True])

    def test_a_movej_no_stop_got_through_to_needs_the_emergency_stop(self):
        """The arm stands and a teacher sees it stand, but it may start at any time."""
        def deaf(controller, arm):
            arm.move_delay_s, arm.stop_default = None, 14

        controller, arm, motion = self.move_to_start(held_s=0.05, change=deaf)
        self.assertTrue(wait_until(lambda: motion.status()["stop"] == {
            "alert": False, "can_confirm": False, "estop_first": True}, 2.0))
        time.sleep(2.5)         # past every waiting time
        with self.assertRaisesRegex(MotionError, "请先按下急停按钮"):
            motion.confirm_stopped()
        controller.estop = 1
        self.assertEqual(self.record().stop["confirmed_by"], "estop")

    def test_the_button_is_looked_at_once_more_right_before_the_movej(self):
        _, arm, motion = self.start_motion(q=OFF_START)
        self.prepare_and_arm(motion, phase="start")
        with motion._rpc:       # something else talks to the controller
            beat = self.press(motion)
            time.sleep(0.2)
            motion.hold(False)
            beat.pause()
        time.sleep(0.2)
        self.assertNotIn("MoveJ", arm.names())
        self.assertFalse(motion.status()["moving"])

    def test_a_movej_without_reply_that_starts_late_is_stopped(self):
        """AC1.1f: the arm starts 1.4 s after the call, i.e. after the first StopMotion was accepted."""
        def late(controller, arm):
            arm.move_reply_lost, arm.move_delay_s = True, 1.4

        controller, arm, _ = self.move_to_start(change=late)
        record = self.record()
        self.assertEqual(record.outcome, "failed")
        self.assertNotAlmostEqual(controller.q[0], OFF_START[0], places=2)      # it did start
        self.assertEqual(controller.qd, [0.0] * 6)
        self.assertTrue(self.short_of_start(controller))
        self.assertEqual(arm.names().count("MoveJ"), 1)

    def test_a_movej_without_reply_that_never_starts_raises_no_alarm(self):
        def never(controller, arm):
            arm.move_reply_lost, arm.move_delay_s = True, None

        self.move_to_start(change=never)
        record = self.record()
        self.assertEqual(record.outcome, "failed")
        self.assertGreaterEqual(record.stop["confirmed_ms"], 2000.0)
        self.watch.stop()
        self.assertEqual(self.watch.alerts(), [])
        checking = [stop for _, stop, _ in self.watch.samples if stop]
        self.assertTrue(checking)       # 「正在确认机械臂已停住」
        self.assertTrue(all(stop == {"alert": False, "can_confirm": False, "estop_first": False} for stop in checking))
        self.assertLess(record.stop["robot_stopped_s"], 0.5)

    def test_without_an_accepted_stop_a_lost_movej_is_never_taken_as_over(self):
        """AC1.1f: refused for 2 s, during which nothing moves; the 2 s of watching start with the first 0."""
        def never(controller, arm):
            arm.move_reply_lost, arm.move_delay_s = True, None
            arm.stops.extend([14] * 7)

        self.move_to_start(change=never)
        stop = self.record(8.0).stop
        accepted = next(item["sent_ms"] for item in stop["commands"] if item["result"] == 0)
        self.assertGreater(accepted, 2000.0)
        self.assertGreaterEqual(stop["confirmed_ms"], accepted + 2000.0)

    # Leaving while the stop is not confirmed

    def test_the_arm_is_not_released_before_it_stands(self):
        """AC1.1d: disconnecting is refused, StopMotion goes on, mode and enable stay as they are."""
        def deaf(controller, arm):
            arm.stop_default = 14

        controller, arm, motion = self.move_to_start(change=deaf)
        join = motion._abort_and_join
        motion._abort_and_join = lambda reason: join(reason, 0.6)       # not 6 s for the job
        with self.assertRaisesRegex(MotionError, "还没有确认机械臂已经停住"):
            motion.disconnect()
        sent = arm.names().count("StopMotion")
        self.assertTrue(wait_until(lambda: arm.names().count("StopMotion") >= sent + 2, 1.5))
        self.assertFalse(LEAVING & set(arm.names()))
        self.assertTrue(motion.status()["connected"])
        self.let_go(controller, arm)
        self.assertEqual(self.record().outcome, "failed")
        motion.disconnect()
        self.assertEqual(arm.names()[-3:], ["Mode", "RobotEnable", "CloseRPC"])
        self.assertEqual(self.states[-1], "disconnected")

    def test_an_arm_that_moves_by_itself_is_stopped_and_not_released(self):
        controller, arm, motion = self.start_motion()
        motion.prepare()
        controller.qd = [3.0, 0, 0, 0, 0, 0]
        self.assertTrue(wait_until(motion._seen_moving))
        with self.assertRaisesRegex(MotionError, "还没有确认机械臂已经停住"):
            motion.disconnect()
        self.assertEqual(arm.names().count("StopMotion"), 1)
        self.assertFalse(LEAVING & set(arm.names()))
        controller.qd = [0.0] * 6
        self.assertTrue(wait_until(lambda: motion._seen_moving() is False))
        motion.disconnect()
        self.assertEqual(arm.names()[-3:], ["Mode", "RobotEnable", "CloseRPC"])

    def test_closing_during_the_arming_leaves_no_job_behind(self):
        """The new job is not visible before its thread runs, so close() finds either none or one it can join."""
        _, arm, motion = self.start_motion(q=OFF_START)
        motion.prepare()
        starting, go_on = threading.Event(), threading.Event()
        start = threading.Thread.start

        def slow_start(thread):
            if thread.name.startswith("fr5desk-motion"):
                starting.set()
                go_on.wait(1.0)
            start(thread)

        with mock.patch.object(threading.Thread, "start", slow_start):
            arming = threading.Thread(target=motion.arm, args=("start", self.trajectory, self.run_dir, self.on_finished),
                                      daemon=True)
            arming.start()
            self.assertTrue(starting.wait(3.0))
            closed = []
            closing = threading.Thread(target=lambda: closed.append(motion.close()), daemon=True)
            closing.start()
            time.sleep(0.2)
            self.assertEqual(closed, [])
            go_on.set()
            arming.join(3.0)
            closing.join(8.0)
        self.assertEqual(closed, [True])
        self.assertFalse(motion._last_thread.is_alive())
        self.assertIsNone(motion.status()["armed"])
        self.assertNotIn("MoveJ", arm.names())

    def test_nothing_connects_with_an_sdk_that_lacks_the_patches(self):
        _, arm, motion = self.start_motion()
        with mock.patch.object(desk_motion, "SDK_ERROR", robot_arm.WRONG_SDK):
            ready = motion.prepare()
            with self.assertRaisesRegex(MotionError, "请运行 scripts/install_robot_sdk.sh"):
                motion.arm("start", self.trajectory, self.run_dir, self.on_finished)
        self.assertEqual((ready["connected"], ready["reasons"]), (False, [robot_arm.WRONG_SDK]))
        self.assertEqual(arm.calls, [])

    def test_nothing_is_armed_while_a_stop_is_not_proven(self):
        _, arm, motion = self.start_motion()
        motion.prepare()
        motion._begin_motion()      # as left behind by a job that could not prove the stop
        with self.assertRaisesRegex(MotionError, "还没有确认机械臂已经停住"):
            motion.arm("start", self.trajectory, self.run_dir, self.on_finished)
        motion._at_rest()
        motion.arm("start", self.trajectory, self.run_dir, self.on_finished)

    def test_closing_gives_up_after_a_while_and_says_so(self):
        def deaf(controller, arm):
            arm.stop_default = 14

        _, arm, motion = self.move_to_start(change=deaf)
        with mock.patch.object(desk_motion, "CLOSE_WITHIN_S", 1.0):
            started = time.monotonic()
            sent = arm.names().count("StopMotion")
            self.assertFalse(motion.close())
        self.assertLess(time.monotonic() - started, 2.5)
        self.assertGreaterEqual(arm.names().count("StopMotion"), sent + 3)
        self.assertFalse(LEAVING & set(arm.names()))
        self.assertEqual(self.states[-1], "unconfirmed")

    def test_a_crashed_motion_thread_still_brings_the_arm_to_rest(self):
        controller, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0)
        arm.stops.extend([14, "ignored"])
        self.prepare_and_arm(motion, phase="start")
        with mock.patch.object(motion, "_watch_move", side_effect=ZeroDivisionError("bug")), \
                self.assertLogs("fr5desk.motion", "ERROR"):
            self.press(motion)
            record = self.record()
        self.assertEqual((record.outcome, record.stop["confirmed_by"]), ("failed", "still"))
        self.assertGreaterEqual(arm.names().count("StopMotion"), 3)
        self.assertGreater(record.stop["confirmed_ms"], 2000.0)     # whether the move had started is not known
        self.assertEqual(controller.qd, [0.0] * 6)
        self.assertFalse(LEAVING & set(arm.names()))

    def test_an_error_while_stopping_does_not_end_the_stop(self):
        controller, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0)
        self.prepare_and_arm(motion, phase="start")
        judge, stop = desk_motion._standstill, motion._bring_to_rest
        crash, unreadable = [RuntimeError("bug")], [ValueError("frame")] * 40
        with mock.patch.object(motion, "_watch_move", side_effect=ZeroDivisionError("bug")), \
                mock.patch.object(motion, "_bring_to_rest", lambda *args: self.raise_first(crash) or stop(*args)), \
                mock.patch.object(desk_motion, "_standstill", lambda *args: (
                    "StopMotion" in arm.names() and self.raise_first(unreadable)) or judge(*args)), \
                self.assertLogs("fr5desk.motion", "ERROR"):
            self.press(motion)
            record = self.record()
        self.assertEqual((crash, unreadable), ([], []))
        self.assertEqual((record.outcome, record.stop["confirmed_by"]), ("failed", "still"))
        self.assertGreater(arm.names().count("StopMotion"), 1)
        self.assertEqual(controller.qd, [0.0] * 6)

    @staticmethod
    def raise_first(errors):
        if errors:
            raise errors.pop()

    # No live data

    def test_a_teacher_confirms_when_the_live_data_are_gone(self):
        controller, _, motion = self.move_to_start(held_s=0.1)
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))
        beat = self.press(motion)
        self.assertTrue(wait_until(lambda: motion.status()["moving"]))
        controller.pause_stream()
        self.assertTrue(wait_until(lambda: (motion.status()["stop"] or {}).get("can_confirm"), 3.0))
        self.assertTrue(motion.status()["stop"]["alert"])
        self.assertFalse(self.finished.is_set())
        motion.confirm_stopped()
        record = self.record()
        beat.pause()
        self.assertEqual((record.outcome, record.stop["confirmed_by"]), ("failed", "teacher"))
        with self.assertRaisesRegex(MotionError, "实时数据"):       # and choosing again needs live data
            motion.arm("start", self.trajectory, self.run_dir, self.on_finished)

    def test_a_teacher_ends_a_check_that_takes_long(self):
        """The data show the arm standing, but its state word never says so."""
        def unsure(controller, arm):
            controller.state_word = 2

        _, _, motion = self.move_to_start(change=unsure)
        self.assertTrue(wait_until(lambda: motion.status()["stop"] == {
            "alert": False, "can_confirm": False, "estop_first": False}))
        with self.assertRaisesRegex(MotionError, "请过几秒再点"):
            motion.confirm_stopped()
        self.assertTrue(wait_until(lambda: motion.status()["stop"]["can_confirm"]))
        self.assertGreater(time.perf_counter() - self.released, 2.9)
        motion.confirm_stopped()
        self.assertEqual(self.record().stop["confirmed_by"], "teacher")

    def test_a_confirmation_holds_for_a_standing_arm_and_one_motion_only(self):
        def deaf(controller, arm):
            arm.stop_default = 14

        controller, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0)
        self.prepare_and_arm(motion, phase="start")
        motion._teacher_confirmed = True        # left over
        deaf(controller, arm)
        beat = self.press(motion)
        self.assertTrue(wait_until(lambda: motion.status()["moving"]))
        self.assertFalse(motion._teacher_confirmed)
        motion.hold(False)
        beat.pause()
        self.assertTrue(wait_until(lambda: "StopMotion" in arm.names()))
        motion._teacher_confirmed = True        # it started to move after the teacher had looked
        self.assertTrue(wait_until(lambda: not motion._teacher_confirmed))
        self.assertTrue(motion.status()["moving"])
        self.let_go(controller, arm)
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))

    def test_a_dead_stream_is_opened_again_to_confirm_the_stop(self):
        controller, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0)
        self.prepare_and_arm(motion, phase="start")
        self.press(motion)
        self.assertTrue(wait_until(lambda: motion.status()["moving"]))
        time.sleep(0.1)
        controller.drop_client()
        self.assertTrue(wait_until(lambda: not motion.status()["moving"], 5.0))
        self.assertEqual(controller.qd, [0.0] * 6)
        self.assertIn("StopMotion", arm.names())
        self.assertEqual(len(self.readers), 2)
        self.assertTrue(motion.status()["reader"]["ok"])

    # Ordinary stops

    def test_ordinary_stops_raise_no_alarm(self):
        """AC1.1e, and what the shell is told meanwhile."""
        controller, arm, motion = self.move_to_start()
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))
        time.sleep(1.2)
        self.watch.stop()
        self.assertEqual([stop for _, stop, _ in self.watch.samples if stop], [])
        self.assertEqual(self.states, ["disconnected", "stopped", "moving", "stopped"])
        self.assertTrue(motion.close())
        self.assertEqual(self.states[-1], "disconnected")

    def test_the_move_to_the_start_keeps_its_data(self):
        """Every MoveJ and stop with times and answers, and the frames until 1 s after rest."""
        controller, arm, motion = self.move_to_start()
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))
        self.assertEqual(list(self.run_dir.iterdir()), [])      # nothing is written while the next press may come
        motion.control_closed()
        self.assertEqual(self.record().outcome, "interrupted")
        saved = self.saved()
        self.assertEqual([move["result"] for move in saved["moves"]], [0])
        self.assertEqual([(stop["reason"], stop["stop_motion_result"]) for stop in saved["stops"]], [("松开运行按钮", 0)])
        self.assertLess(saved["stops"][0]["release_to_stop_ms"], 100.0)
        with (self.run_dir / "actual_state_20004.csv").open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        times = np.array([float(row["pc_time_s"]) for row in rows])
        turning = np.array([abs(float(row["q1_deg_s"])) > 0.5 for row in rows])
        self.assertTrue(turning.any())
        self.assertFalse(turning[-1])
        self.assertGreater(times[-1] - times[turning][-1], 0.9)
        sent, proven = saved["moves"][0]["sent_pc_time_s"], saved["stops"][0]["confirmed_pc_time_s"]
        self.assertLessEqual(sent, times[turning][0])       # saved to 1 ms; the virtual arm turns at once
        self.assertTrue(times[turning][-1] < proven < times[-1], (times[turning][-1], proven, times[-1]))


class TravelRangeTest(StopCase):
    """AC1.4: the arm is only moved between angles the allowed conditions use."""

    def test_an_arm_outside_the_range_is_not_moved(self):
        far = list(START)
        far[0] = 150.0
        _, arm, motion = self.start_motion(q=far)
        self.assertEqual(motion.prepare()["reasons"], [])
        with self.assertRaisesRegex(MotionError, "离起点太远，请老师先用示教器"):
            motion.arm("start", self.trajectory, self.run_dir, self.on_finished)
        self.assertNotIn("MoveJ", arm.names())

    def test_an_arm_carried_away_between_two_presses_is_not_moved(self):
        controller, arm, motion = self.move_to_start()
        self.assertTrue(wait_until(lambda: not motion.status()["moving"]))
        controller.q[1] = -120.0
        time.sleep(0.1)
        self.press(motion)
        record = self.record()
        self.assertEqual(record.outcome, "failed")
        self.assertIn("离起点太远", record.reason)
        self.assertEqual(arm.names().count("MoveJ"), 1)

    def test_a_trajectory_that_leaves_the_range_is_refused(self):
        from fr5lab.trajectory import cycloidal_trajectory

        _, arm, motion = self.start_motion()
        motion.prepare()
        for start, delta in ((np.add(START, [60.0, 0, 0, 0, 0, 0]), [3.0, 0, 0, 0, 0, 0]), (START, [52.0, 0, 0, 0, 0, 0])):
            with self.assertRaisesRegex(MotionError, "超出了允许的角度范围"):
                motion.arm("start", cycloidal_trajectory(start, delta, 3.0), self.run_dir, self.on_finished)
        self.assertFalse({"MoveJ", "SetToolCoord"} & set(arm.names()))


class RealTransportTest(StopCase):
    """The same through the vendor SDK and a command port on 127.0.0.1."""

    def setUp(self):
        super().setUp()
        self.server = None

    def connect(self, arm):
        if self.server is None:
            self.server = CommandServer(arm)
            self.addCleanup(self.server.stop)
            port = mock.patch.object(AkaiFrXmlRPC, "ROBOT_XMLRPC_PORT", self.server.port)
            port.start()
            self.addCleanup(port.stop)
        with contextlib.redirect_stdout(io.StringIO()):
            return desk_motion.robot_arm.connect("127.0.0.1")

    def test_a_stop_that_does_not_get_through_at_first(self):
        """AC1.1a: refused by the controller, no answer, a closed port; at rest within 2 s of the recovery."""
        def closed(server):
            server.stop()
            timer = threading.Timer(0.9, server.start)
            timer.start()
            self.addCleanup(timer.join)
            return 0.9

        cases = {"error code": lambda server: server.script["StopMotion"].append(14) or 0.0,
                 "no answer": lambda server: server.script["StopMotion"].append("hang") or 0.0,
                 "closed port": closed}
        for name, trouble in cases.items():
            with self.subTest(name):
                self.server = None
                self.finished.clear()
                controller, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0, connect=self.connect)
                self.prepare_and_arm(motion, phase="start")
                beat = self.press(motion)
                self.assertTrue(wait_until(lambda: "MoveJ" in arm.names()))
                time.sleep(0.1)
                recovery = trouble(self.server)
                released = time.perf_counter()
                motion.hold(False)
                beat.pause()
                self.assertTrue(wait_until(lambda: not motion.status()["moving"], 4.0))
                self.assertLess(time.perf_counter() - released, recovery + 2.0)
                self.assertEqual(controller.qd, [0.0] * 6)
                self.assertTrue(self.short_of_start(controller))
                self.assertEqual(self.server.received.count("MoveJ"), 1)
                self.assertTrue(motion.close())
                controller.close()

    def test_a_movej_is_never_sent_twice(self):
        """AC1.2: the controller takes the MoveJ and hangs up without an answer; the arm does move and is stopped."""
        controller, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0, connect=self.connect)
        self.prepare_and_arm(motion, phase="start")
        self.server.script["MoveJ"].append("drop")
        self.press(motion)
        record = self.record()
        self.assertEqual(record.outcome, "failed")
        self.assertIn("没有应答", words.plain(record.reason))
        self.assertEqual(self.server.received.count("MoveJ"), 1)
        self.assertGreater(self.server.received.count("StopMotion"), 3)     # watched for 2 s
        self.assertEqual(controller.qd, [0.0] * 6)
        self.assertTrue(self.short_of_start(controller))

    def test_a_movej_that_could_not_be_delivered_does_not_arrive_after_the_release(self):
        _, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0, connect=self.connect)
        self.prepare_and_arm(motion, phase="start")
        self.server.stop()
        beat = self.press(motion)
        time.sleep(0.2)
        motion.hold(False)
        beat.pause()
        self.server.start()
        self.assertEqual(self.record().outcome, "failed")
        self.assertNotIn("MoveJ", self.server.received)

    def test_stop_follows_a_hanging_movej_within_a_second_and_a_half(self):
        _, arm, motion = self.start_motion(q=OFF_START, move_rate_deg_s=8.0, connect=self.connect)
        self.prepare_and_arm(motion, phase="start")
        self.server.script["MoveJ"].append("hang")
        beat = self.press(motion)
        self.assertTrue(wait_until(lambda: "MoveJ" in self.server.received))
        released = time.perf_counter()
        motion.hold(False)
        beat.pause()
        self.assertTrue(wait_until(lambda: "StopMotion" in self.server.received))
        self.assertLess(time.perf_counter() - released, 1.5)
        # The motion thread is the first to see the release, after the call; the times count from the release.
        self.assertGreater(self.record().stop["commands"][0]["sent_ms"], 700.0)

    def test_a_slow_forward_kinematics_is_over_before_the_button_counts(self):
        """The SDK would ask for the pose inside MoveJ, between the press and the motion."""
        _, arm, motion = self.start_motion(q=OFF_START, connect=self.connect)
        motion.prepare()
        self.server.delay_s["GetForwardKin"] = 1.0
        arming = threading.Thread(target=motion.arm, args=("start", self.trajectory, self.run_dir, self.on_finished))
        arming.start()
        self.assertTrue(wait_until(lambda: "GetForwardKin" in self.server.received))
        beat = self.press(motion)
        time.sleep(0.2)
        motion.hold(False)
        beat.pause()
        arming.join(5.0)
        time.sleep(0.5)
        self.assertNotIn("MoveJ", self.server.received)
        self.assertEqual(self.server.received.count("GetForwardKin"), 1)
        self.press(motion)
        self.assertTrue(wait_until(lambda: "MoveJ" in self.server.received))
        self.assertEqual(self.server.received.count("GetForwardKin"), 1)

    def test_a_closed_command_port_is_explained(self):
        """AC1.5: with 20004 streaming but no answer on the command port, at connecting and afterwards."""
        _, arm, motion = self.start_motion(connect=self.connect)
        self.assertEqual(motion.prepare()["reasons"], [])
        self.server.stop()
        with self.assertRaises(MotionError) as refused:
            motion.arm("start", self.trajectory, self.run_dir, self.on_finished)
        self.assertEqual(words.plain(refused.exception), words.NO_REPLY)
        motion.disconnect()
        ready = motion.prepare()
        self.assertFalse(ready["connected"])
        self.assertEqual([words.plain(text) for text in ready["reasons"]], [words.NO_CONTROLLER])
        self.assertFalse(motion.status()["connected"])
        # The shell's own stop still tries, although the check at connecting fails.
        started = time.monotonic()
        with contextlib.redirect_stdout(io.StringIO()):
            taken, log = desk_motion.emergency_stop("127.0.0.1")
        self.assertFalse(taken)
        self.assertIn("StopMotion 失败", log)
        self.assertLess(time.monotonic() - started, 4.0)
        self.server.start()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(desk_motion.emergency_stop("127.0.0.1")[0])
        self.assertEqual(connection.XMLRPC_TIMEOUT_S, 5.0)


if __name__ == "__main__":
    unittest.main()
