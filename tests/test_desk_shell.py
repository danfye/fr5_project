"""The Qt shell while the arm may still be moving: closing, a dead backend, a crashed page (plan 1.1).

Real shell windows, offscreen, on a stand-in for the backend that speaks the shell protocol and does
what each test says; the shell's own emergency stop is replaced. Skipped without PySide6.
"""

import argparse
import importlib.util
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from _support import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

POPEN = subprocess.Popen
READY = importlib.util.find_spec("PySide6") and importlib.util.find_spec("akai_fr_xmlrpc")
STATION = """
[station]
id = "03"

[robot]
enabled = {enabled}
ip = "127.0.0.1"
"""
# argv: the last state it reports, seconds it lives after EOF on stdin (or "crash": exit at once), the exit code.
BACKEND = """
import json, sys, time
state, after, code = sys.argv[1], sys.argv[2], int(sys.argv[3])
print("FR5DESK-SHELL " + json.dumps({"type": "arm", "state": state}), flush=True)
if after == "crash":
    time.sleep(0.3)
    sys.exit(code)
for line in sys.stdin:
    pass
if after.startswith("rest:"):
    time.sleep(float(after[5:]))
    print("FR5DESK-SHELL " + json.dumps({"type": "arm", "state": "stopped"}), flush=True)
else:
    time.sleep(float(after))
sys.exit(code)
"""


@unittest.skipUnless(READY, "needs PySide6 and the vendor SDK (fr5-local)")
class ShellTest(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from _desk_qt import app, pump

        app().setQuitOnLastWindowClosed(False)
        self.pump = pump
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def open(self, state, after, code=0, enabled=True, stop=(True, "StopMotion 返回 0"), stop_takes_s=0.3):
        from fr5desk import shell

        station = self.tmp / "station.toml"
        station.write_text(STATION.format(enabled=str(enabled).lower()), encoding="utf-8")
        script = self.tmp / "backend.py"
        script.write_text(BACKEND, encoding="utf-8")
        self.stops = []

        def emergency_stop(ip):
            self.stops.append((time.monotonic(), threading.current_thread() is threading.main_thread()))
            time.sleep(stop_takes_s)
            return stop

        for patch in (mock.patch.object(shell.subprocess, "Popen", lambda command, **options: POPEN(
                [sys.executable, "-u", str(script), state, str(after), str(code)], **options)),
                      mock.patch.object(shell, "emergency_stop", emergency_stop)):
            patch.start()
            self.addCleanup(patch.stop)
        self.window = shell.Window(argparse.Namespace(port=None, work_dir=None, station=station))
        self.window.show()
        self.assertTrue(self.wait(lambda: self.window.arm_state == state or after == "crash", 20.0))     # Python has to start
        return self.window

    def wait(self, condition, timeout_s=5.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if condition():
                return True
            self.pump(0.02)
        return False

    def prompt(self):
        return self.window._prompt.text() if self.window._prompt is not None else None

    def acknowledge(self):
        from PySide6.QtWidgets import QMessageBox

        self.window._prompt.button(QMessageBox.Ok).click()

    def close(self):
        self.closed_at = time.monotonic()
        self.window.close()

    def test_a_saved_file_is_reported(self):
        from PySide6.QtCore import QObject, Signal
        from fr5desk import shell

        class Download(QObject):
            isFinishedChanged = Signal()
            DownloadState = shell.QWebEngineDownloadRequest.DownloadState
            ended = DownloadState.DownloadCompleted

            def __getattr__(self, name):        # what else the shell asks for or sets
                return lambda *args: "report.pdf"

            def state(self):
                return self.ended

        window = self.open("stopped", 0)
        for ended, good in ((Download.DownloadState.DownloadCompleted, True), (Download.DownloadState.DownloadInterrupted, False)):
            download, sent = Download(), []
            download.ended = ended
            with mock.patch.object(shell.QFileDialog, "getSaveFileName", return_value=(str(self.tmp / "a.pdf"), "")), \
                    mock.patch.object(window.backend, "send", sent.append):
                window._download(download)
                self.assertEqual(sent, [])
                download.isFinishedChanged.emit()
            self.assertEqual(sent, [{"type": "saved", "name": "a.pdf", "ok": good}])
        self.close()

    def test_the_page_grows_with_the_window(self):
        from fr5desk.shell import page_zoom

        for size, zoom in (((1366, 768), 1.0), ((1850, 1010), 1.0), ((1920, 1080), 1.05), ((2560, 1400), 1.4),
                           ((3770, 2090), 2.1), ((3840, 1080), 1.05)):
            self.assertEqual(page_zoom(*size), zoom, size)
        window = self.open("stopped", 0)
        for size, zoom in (((3770, 2090), 2.1), ((1400, 800), 1.0)):
            window.resize(*size)
            self.assertTrue(self.wait(lambda: abs(window.view.zoomFactor() - zoom) < 1e-3), size)
        window.view.setZoomFactor(1.2)          # Ctrl and the wheel
        window.resize(1410, 800)
        self.pump(0.2)
        self.assertAlmostEqual(window.view.zoomFactor(), 1.2, places=3)

    # Closing

    def test_closing_with_the_arm_at_rest_or_not_connected_says_nothing(self):
        for state in ("stopped", "disconnected"):
            with self.subTest(state):
                self.open(state, 0.2)
                shown = []
                self.close()
                self.assertTrue(self.wait(lambda: shown.append(self.prompt()) or not self.window.isVisible()))
                self.assertLess(time.monotonic() - self.closed_at, 2.0)
                self.assertEqual((set(shown), self.stops), ({None}, []))

    def test_closing_a_moving_arm_waits_quietly_for_a_quick_stop(self):
        self.open("moving", "rest:0.5")
        shown = []
        self.close()
        self.assertTrue(self.wait(lambda: shown.append(self.prompt()) or not self.window.isVisible()))
        self.assertEqual((set(shown), self.stops), ({None}, []))

    def test_closing_without_word_from_the_arm_calls_for_the_emergency_stop(self):
        """AC1.1d: within 3 s, whatever the backend does; the message goes when the arm stands after all."""
        self.open("moving", "rest:4")
        self.close()
        self.assertTrue(self.wait(lambda: self.prompt() is not None))
        self.assertLess(time.monotonic() - self.closed_at, 3.0)
        self.assertIn("请立即按下急停按钮", self.prompt())
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))
        self.assertEqual(self.stops, [])

    def test_an_unconfirmed_stop_keeps_the_message_until_someone_reads_it(self):
        self.open("unconfirmed", 0.5, code=3)
        self.close()
        self.assertTrue(self.wait(lambda: self.prompt() is not None and self.stops))
        self.assertTrue(self.wait(lambda: "已发出停止指令，请查看现场确认" in self.prompt()))
        self.pump(0.5)
        self.assertTrue(self.window.isVisible())
        self.acknowledge()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))
        self.assertEqual(len(self.stops), 1)

    def test_a_backend_that_hangs_is_ended_and_the_arm_stopped(self):
        from fr5desk import shell

        with mock.patch.object(shell, "BACKEND_EXIT_WAIT_S", 1.0):
            self.open("moving", 60)
            self.close()
            self.assertTrue(self.wait(lambda: self.stops))
        self.assertIn("请立即按下急停按钮", self.prompt())
        self.assertTrue(self.wait(lambda: self.window.backend.process.poll() is not None))
        self.acknowledge()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))

    # The backend dies

    def test_a_crash_shows_the_message_before_the_stop_is_through(self):
        self.open("moving", "crash", code=1, stop=(False, "无法连接控制器"), stop_takes_s=1.5)
        self.assertTrue(self.wait(lambda: self.prompt() is not None))
        self.assertIn("如果机械臂还在运动，请立即按下急停按钮", self.prompt())
        self.assertTrue(self.wait(lambda: self.stops))
        self.assertFalse(self.stops[0][1], "the stop must not block the window")
        self.assertNotIn("没能连上控制器", self.prompt())
        self.assertTrue(self.wait(lambda: "没能连上控制器" in self.prompt()))
        self.acknowledge()
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))
        self.assertEqual(len(self.stops), 1)

    def test_a_crash_without_an_arm_only_says_so(self):
        for state, enabled in (("disconnected", True), ("moving", False)):
            with self.subTest(state=state, enabled=enabled):
                self.open(state, "crash", code=1, enabled=enabled)
                self.assertTrue(self.wait(lambda: self.prompt() is not None))
                self.assertEqual(self.prompt(), "软件出错，请关闭后重新打开。")
                self.acknowledge()
                self.close()
                self.assertTrue(self.wait(lambda: not self.window.isVisible()))
                self.assertEqual(self.stops, [])

    def test_a_second_instance_leaves_the_arm_to_the_first(self):
        self.open("stopped", "crash", code=2)
        self.assertTrue(self.wait(lambda: self.prompt() is not None))
        self.assertIn("已经打开了", self.prompt())
        self.acknowledge()
        self.window.arm_state = None        # it never gets to say anything about the arm
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))
        self.assertEqual(self.stops, [])

    def test_a_page_that_does_not_show_the_alert_leaves_it_to_the_shell(self):
        window = self.open("moving", 0.1)
        self.assertIsNone(self.prompt())
        window._control({"type": "alert"})
        self.assertIn("请立即按下急停按钮", self.prompt())
        window._control({"type": "arm", "state": "stopped"})
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))

    def test_the_backend_hears_when_another_program_is_in_front(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication

        window = self.open("moving", 0.1)
        for state, active in ((Qt.ApplicationInactive, False), (Qt.ApplicationActive, True)):
            with mock.patch.object(window.backend, "send") as send, \
                    mock.patch.object(QGuiApplication, "applicationState", return_value=state):
                window._application_state(state)
            said = [call.args[0] for call in send.call_args_list if call.args[0]["type"] != "beat"]
            self.assertEqual(said, [{"type": "active", "value": active}] + ([] if active else [{"type": "event", "name": "blur"}]))
        window._control({"type": "alert"})
        self.assertTrue(window._prompt.windowFlags() & Qt.WindowStaysOnTopHint)     # above the other program
        self.assertTrue(window._prompt.isVisible())
        window._control({"type": "arm", "state": "stopped"})
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))

    def test_the_message_brings_a_minimised_window_back(self):
        window = self.open("moving", 0.1)
        window.showMinimized()
        self.assertTrue(self.wait(window.isMinimized))
        window._control({"type": "alert"})
        self.assertTrue(self.wait(lambda: not window.isMinimized()))
        self.assertTrue(window._prompt.isVisible())
        window._control({"type": "arm", "state": "stopped"})
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))

    def test_the_first_words_of_the_backend_are_not_lost_on_a_busy_computer(self):
        from fr5desk import shell

        class Slow(shell.Backend):
            def __init__(self, *args):
                super().__init__(*args)
                time.sleep(1.0)         # the backend has spoken before the window goes on

        with mock.patch.object(shell, "Backend", Slow):
            self.open("moving", 0.1)

    def test_ctrl_r_only_opens_a_crashed_page_again(self):
        window = self.open("stopped", 0.1)
        window.base_url = "http://127.0.0.1:9"
        action, = window.actions()
        with mock.patch.object(window.view, "setUrl") as opened:
            action.trigger()
            self.assertEqual(opened.call_count, 0)
            window._render_crashed(None, 0)
            action.trigger()
            action.trigger()
            self.assertEqual(opened.call_count, 1)
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))

    def test_a_crashed_page_speaks_of_a_stop_only_when_there_was_one(self):
        for state, said in (("moving", True), ("unconfirmed", True), ("stopped", False), ("disconnected", False)):
            with self.subTest(state):
                window = self.open(state, 0.1)
                with mock.patch.object(window.view, "setHtml") as shown:
                    window._render_crashed(None, 0)
                text = shown.call_args[0][0]
                self.assertIn("按 Ctrl+R 重新打开页面", text)
                self.assertEqual("已发出停止指令" in text, said)
                window._control({"type": "arm", "state": "stopped"})
                self.close()
                self.assertTrue(self.wait(lambda: not self.window.isVisible()))

    def test_ctrl_r_opens_a_crashed_page_again_and_leaves_a_working_one(self):
        """What the student has typed but not sent is only in the page."""
        from PySide6.QtGui import QKeySequence

        window = self.open("stopped", 0.1)
        action, = [item for item in window.actions() if item.shortcut() == QKeySequence("Ctrl+R")]
        with mock.patch.object(window.view, "setUrl") as opened:
            window._control({"type": "ready", "port": 1})
            self.assertEqual(opened.call_count, 1)
            action.trigger()
            self.assertEqual(opened.call_count, 1)
            window._render_crashed(None, 0)
            action.trigger()
            self.assertEqual(opened.call_count, 2)
            action.trigger()
            self.assertEqual(opened.call_count, 2)
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))

    def test_a_crashed_page_leaves_the_call_for_the_emergency_stop_to_the_shell(self):
        window = self.open("moving", 0.1)
        window._render_crashed(None, 0)
        self.pump(0.2)
        self.assertIsNone(self.prompt())
        window._control({"type": "arm", "state": "unconfirmed"})
        self.assertIn("请立即按下急停按钮", self.prompt())
        window._control({"type": "arm", "state": "stopped"})
        self.close()
        self.assertTrue(self.wait(lambda: not self.window.isVisible()))


if __name__ == "__main__":
    unittest.main()
