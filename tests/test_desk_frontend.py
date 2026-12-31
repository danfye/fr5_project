"""The Qt shell with the real frontend, offscreen: backend start, token, page hooks, scene (UI spec §12).

Starts ``src/desk/app.py --screenshot`` with QT_QPA_PLATFORM=offscreen and a temporary work
directory, reads ``window.fr5desk`` (contract §10) once the page is ready and checks the
screenshot. Skipped without PySide6 and aiohttp (base interpreters).
"""

import asyncio
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from _support import REPO_ROOT

APP = REPO_ROOT / "src" / "desk" / "app.py"
PROBE = ("JSON.stringify({steps: window.fr5desk.steps(), meshes: window.fr5desk.sceneMeshCount(),"
         " webgl: window.fr5desk.webgl, token: window.fr5desk.token, charts: window.fr5desk.chartIds(),"
         " app: window.fr5desk.snapshot && window.fr5desk.snapshot.app})")


@unittest.skipUnless(importlib.util.find_spec("PySide6") and importlib.util.find_spec("aiohttp"),
                     "needs PySide6 and aiohttp (fr5-local)")
class DeskFrontendTest(unittest.TestCase):
    def test_shell_loads_the_page_offscreen(self):
        with tempfile.TemporaryDirectory(prefix="fr5desk_frontend_") as tmp:
            tmp = Path(tmp)
            shot = tmp / "boot.png"
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", FR5_STATION_CONFIG=str(tmp / "none.toml"))
            env.pop("FR5DESK_TOKEN", None)
            completed = subprocess.run(
                [sys.executable, str(APP), "--port", "0", "--work-dir", str(tmp / "work"), "--size", "1366x768",
                 "--screenshot", str(shot), "--eval", PROBE, "--timeout", "60"],
                env=env, capture_output=True, text=True, timeout=150)
            self.assertEqual(completed.returncode, 0, completed.stderr[-3000:])
            self.assertGreater(shot.stat().st_size, 20000)
            hooks = json.loads(shot.with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual([item["key"] for item in hooks["steps"]],
                             ["prepare", "condition", "handcalc", "theory", "simulation", "calibration", "real", "compare", "report"])
            self.assertEqual([item["state"] for item in hooks["steps"]], ["active", *["locked"] * 8])   # experiment 1, nothing to fill in
            self.assertEqual(hooks["meshes"], 8)
            self.assertTrue(hooks["token"])
            self.assertEqual(hooks["app"]["name"], "机械臂理论力学实验平台")
            self.assertTrue((tmp / "work" / "desk.lock").exists())


HAVE_SDK = importlib.util.find_spec("akai_fr_xmlrpc") is not None
LAST_HOLD = "(() => { const h = window.fr5desk.sent.filter(m => m.type === 'hold'); return h.length ? h[h.length - 1].down : null; })()"


@unittest.skipUnless(importlib.util.find_spec("PySide6") and importlib.util.find_spec("aiohttp") and HAVE_SDK,
                     "needs PySide6, aiohttp and the vendor SDK (fr5-local)")
class DeskHoldButtonTest(unittest.TestCase):
    """The real run button in the page, on the virtual controller (spec §6.2, §12)."""

    def setUp(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from _desk_harness import DeskHarness
        from _desk_qt import Page, app

        app()
        self.harness = DeskHarness()
        self.page = Page(1366, 768)

    def tearDown(self):
        self.page.close()
        self.harness.close()

    def press_and_watch(self):
        self.page.wait("!document.querySelector('button.hold').disabled")
        self.page.js("window.fr5desk.sent.length = 0")
        self.page.press("button.hold")
        self.page.wait("window.fr5desk.sent.filter(m => m.type === 'beat').length >= 3", 2)
        sent = self.page.json("window.fr5desk.sent.filter(m => m.type === 'hold' || m.type === 'beat')")
        self.assertEqual(sent[0], {"type": "hold", "down": True})

    def test_hold_release_blur_and_charts(self):
        harness, page = self.harness, self.page
        harness.walk("real")
        page.load(harness.page_url)
        page.wait("window.fr5desk.snapshot && window.fr5desk.snapshot.current_step === 'real'")
        self.assertEqual(page.json("window.fr5desk.sceneMeshCount()"), 8)

        harness.post("/api/e2/real/prepare")
        harness.post("/api/e2/real/arm", {"phase": "start"})
        self.press_and_watch()
        harness.wait_state(lambda s: s["real"]["phase"] == "at_start", 20)
        page.release("button.hold")
        self.assertIs(page.json(LAST_HOLD), False)          # pointerup

        harness.post("/api/e2/real/arm", {"phase": "trajectory"})
        self.press_and_watch()
        harness.wait_state(lambda s: s["real"]["phase"] == "running", 10)
        page.js("window.dispatchEvent(new Event('blur'))")
        self.assertIs(page.json(LAST_HOLD), False)          # window blur
        state = harness.wait_state(lambda s: s["real"]["runs"] and s["real"]["phase"] != "running", 10)
        self.assertEqual(state["real"]["runs"][-1]["outcome"], "interrupted")

        ids = page.json("window.fr5desk.chartIds()")
        self.assertTrue(ids)
        self.assertTrue(any(page.json(f"window.fr5desk.chartSeries({json.dumps(chart)})") > 0 for chart in ids), ids)

    def test_the_form_shows_the_allowed_values_and_refuses_others(self):
        from _desk_qt import pump

        harness, page = self.harness, self.page
        harness.walk("condition")
        page.load(harness.page_url)
        page.wait("!!document.querySelector('.prow')")
        page.js("document.querySelector('details.disclosure').open = true")
        ranges = page.json("[...document.querySelectorAll('.prow-range')].map(e => e.textContent)")
        self.assertEqual(ranges[:4], ["5～60", "1.5～5", "−3.4～16.5", "−69.4～−49.5"])
        invalid = "document.querySelectorAll('.prow.is-invalid').length"
        fill = ("(() => {{ const i = document.querySelectorAll('.prow input')[{}]; i.value = '{}';"
                " i.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
        page.js(fill.format(2, "16.5"))
        self.assertEqual(page.json(invalid), 0)
        page.js(fill.format(2, "16.6"))
        self.assertEqual(page.json(invalid), 1)
        page.js(fill.format(2, "6.545"))
        page.js(fill.format(0, "20"))
        page.js(fill.format(1, "4.5"))
        page.js("document.querySelector('.panel-foot button, .btn-block').click()")
        page.wait("!!document.querySelector('.banner-warn')")
        text = page.js("document.querySelector('.banner-warn').textContent")
        self.assertIn("这组参数的时长最长 3.2 s", text)
        self.assertFalse(harness.get("/api/state")["condition"]["ok"])
        if os.environ.get("FR5DESK_LIMITS_SHOT"):
            pump(0.5)
            page.view.grab().save(os.environ["FR5DESK_LIMITS_SHOT"])

    def test_the_dividers_are_dragged_kept_and_put_back(self):
        harness, page = self.harness, self.page
        sizes = ("['panel', 'viewport'].map((id) => { const r = document.getElementById(id).getBoundingClientRect();"
                 " return id === 'viewport' ? r.height : r.width; })")
        for window in ((1366, 768), (3840, 2160)):
            page.resize(*window)
            harness.desk.layout_path.unlink(missing_ok=True)
            harness.walk("handcalc")
            page.load(harness.page_url)
            page.wait("!!document.querySelector('.hc-item')")
            panel, view = page.json(sizes)
            page.drag(".divider-panel", -60, 0)
            page.drag(".divider-split", 0, -50)
            dragged = page.json(sizes)
            for value, wanted in zip(dragged, (panel + 60, view - 50)):
                self.assertAlmostEqual(value, wanted, delta=2)
            page.load(harness.page_url + "&again")           # the software opened the next time
            for value, wanted in zip(page.json(sizes), dragged):
                self.assertAlmostEqual(value, wanted, delta=1)
            page.drag(".divider-panel", -3000, 0)
            self.assertGreaterEqual(page.json("document.getElementById('viewport').clientWidth"), 640)
            for name in ("panel", "split"):
                page.js(f"document.querySelector('.divider-{name}').dispatchEvent(new MouseEvent('dblclick'))")
            for value, wanted in zip(page.json(sizes), (panel, view)):
                self.assertAlmostEqual(value, wanted, delta=1)
            page.wait("fetch('/api/layout').then((r) => r.text()).then((t) => { window.kept = t; }), window.kept === '{}'", 3)
            page.unload()

    def test_the_hand_calculation_can_be_skipped_and_keeps_what_was_typed(self):
        harness, page = self.harness, self.page
        harness.walk("handcalc")
        page.load(harness.page_url)
        page.wait("!!document.querySelector('.hc-item')")
        page.js("(() => { const i = document.querySelector('.hc-input'); i.value = '12.5';"
                " i.dispatchEvent(new Event('input', {bubbles: true})); })()")
        labels = "[...document.querySelectorAll('.panel-foot button')].map((b) => [b.textContent, b.disabled])"
        self.assertEqual(page.json(labels), [["提交", True], ["下一步：理论计算", False]])
        page.click(".panel-foot .btn-secondary")
        page.wait("window.fr5desk.snapshot.current_step === 'theory'")
        state = harness.get("/api/state")
        self.assertEqual({item["key"]: item["state"] for item in state["steps"]}["handcalc"], "available")
        harness.post("/api/e2/theory")
        harness.post("/api/step", {"step": "handcalc"})
        page.wait("!!document.querySelector('.hc-item')")
        self.assertEqual(page.js("document.querySelector('.hc-input').value"), "12.5")
        self.assertFalse(harness.get("/api/state")["handcalc"]["unlocked"])

    def test_the_steps_in_the_head_show_the_way_and_fit(self):
        harness, page = self.harness, self.page
        harness.walk("theory")
        for window in ((1366, 768), (3840, 2160)):
            page.resize(*window)
            page.load(harness.page_url)
            page.wait("!!document.querySelector('.step.is-current')")
            self.assertEqual(page.json("[...document.querySelectorAll('.step')].map((e) => e.dataset.state)"),
                             ["done", "done", "done", "active", "locked", "locked", "locked", "locked"])
            ends = page.json("[document.querySelector('.step:last-child').getBoundingClientRect().right,"
                             " document.querySelector('.hdr-menus').getBoundingClientRect().left,"
                             " document.querySelector('.hdr-menus').getBoundingClientRect().right, window.innerWidth]")
            self.assertLess(ends[0], ends[1])
            self.assertLessEqual(ends[2], ends[3])
        page.click(".step[data-key='report'] button")           # locked: it says why and stays
        state = harness.get("/api/state")
        self.assertEqual(page.js("document.querySelector('.toast').textContent"), state["steps"][-1]["reason"])
        self.assertEqual(state["current_step"], "theory")
        page.click(".step[data-key='condition'] button")
        page.wait("window.fr5desk.snapshot.current_step === 'condition'")

    def test_the_joint_angles_on_the_stage_follow_the_arm(self):
        from fr5lab.model import JOINT_LIMITS_DEG

        harness, page = self.harness, self.page
        harness.walk("theory")
        harness.post("/api/e2/theory")
        page.load(harness.page_url)
        page.wait("!!document.querySelector('.tl-range')")
        angles = ("[...document.querySelectorAll('.vj-value')].map((e) => Number(e.textContent.replace('−', '-').replace('°', '')))")
        slide = ("(() => {{ const r = document.querySelector('.tl-range'); r.value = {};"
                 " r.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
        condition = harness.get("/api/state")["condition"]
        for place, wanted in (("0", condition["start_deg"]), ("r.max", condition["end_deg"])):
            page.js(slide.format(place))
            for value, angle in zip(page.json(angles), wanted):
                self.assertAlmostEqual(value, angle, delta=0.051)
        # The bars run from limit to limit of the joint.
        bars = page.json("[...document.querySelectorAll('.vj-at')].map((e) => parseFloat(e.style.left))")
        for bar, angle, (low, high) in zip(bars, condition["end_deg"], JOINT_LIMITS_DEG):
            self.assertAlmostEqual(bar, 100 * (angle - low) / (high - low), delta=0.06)
        # They stay clear of the emblem and the time slider, and leave a stage that is too low for them.
        shown = "getComputedStyle(document.querySelector('.vp-joints')).visibility"
        self.assertEqual(page.js(shown), "visible")
        edges = page.json("['.vp-emblem', '.vp-joints', '.vp-foot'].map((s) => { const r = document.querySelector(s)"
                          ".getBoundingClientRect(); return [r.top, r.bottom]; })")
        self.assertLessEqual(edges[0][1], edges[1][0])
        self.assertLessEqual(edges[1][1], edges[2][0])
        page.drag(".divider-split", 0, -300)
        page.wait(f"{shown} === 'hidden'", 3)

    def test_the_data_list_gives_the_values_of_the_curve_and_sets_the_time(self):
        harness, page = self.harness, self.page
        harness.walk("theory")
        harness.post("/api/e2/theory")
        page.load(harness.page_url)
        page.wait("document.querySelectorAll('.dtable-list tbody tr').length === 11")
        rows = page.json("[...document.querySelectorAll('.dtable-list tbody tr')].map((r) => [...r.cells].map((c) => c.textContent))")
        series = harness.get("/api/e2/series/theory")
        curve = dict(zip((round(t, 3) for t in series["time_s"]), series["curves"]["velocity"]["theory"]))
        for number, (n, t, value) in enumerate(rows, 1):
            self.assertEqual(int(n), number)
            self.assertAlmostEqual(float(t), 0.3 * (number - 1), delta=0.0041)       # the nearest of the 8 ms samples
            self.assertAlmostEqual(float(value), curve[float(t)], delta=0.0051)
        page.click(".dtable-list tbody tr:nth-child(4)")
        self.assertIn("0.896 s 时", page.js("document.querySelector('.dtable-values').textContent"))
        self.assertEqual(page.json("[...document.querySelectorAll('.dtable-list tr.is-hl')].map((r) => r.cells[0].textContent)"), ["4"])
        # With both curves, in the smallest window too, every column is seen without scrolling sideways.
        harness.walk_on("simulation")
        harness._simulation()
        for size in ((1920, 1080), (1366, 768)):
            page.resize(*size)
            page.load(harness.page_url)
            page.wait("document.querySelectorAll('.dtable-list th').length === 4")
            with self.subTest(size=size):
                self.assertGreaterEqual(*page.json(
                    "((list) => [list.clientWidth, list.scrollWidth])(document.querySelector('.data-list-body'))"))

    # --- the arm does not stop (plan 1.1) ----------------------------------------------------------

    def release_while_it_moves(self, stop="ignored", state_word=None, release=True):
        """Let go during the move to the start, 12° away at 2 °/s, on an arm that ignores StopMotion."""
        harness, page = self.harness, self.page
        harness.walk("real")
        harness.controller.q[0] += 12.0
        harness.virtual_arm.move_rate_deg_s = 2.0
        harness.virtual_arm.stop_default = stop
        page.load(harness.page_url)
        page.wait("window.fr5desk.snapshot && window.fr5desk.snapshot.current_step === 'real'")
        harness.post("/api/e2/real/prepare")
        harness.post("/api/e2/real/arm", {"phase": "start"})
        self.press_and_watch()
        self.assertFalse(page.js("!!document.querySelector('.stop-alert, .stop-check')"))
        harness.controller.state_word = state_word
        if release:
            page.release("button.hold")

    def test_the_page_calls_for_the_emergency_stop_until_the_arm_stands(self):
        from _desk_qt import pump

        harness, page, shell = self.harness, self.page, []
        harness.desk.shell_send = shell.append
        self.release_while_it_moves()
        page.wait("!!document.querySelector('.stop-alert')", 1.6)
        text = page.js("document.querySelector('.stop-alert').innerText")
        self.assertIn("请立即按下急停按钮", text)
        covers = "(() => { const r = document.querySelector('.stop-alert').getBoundingClientRect();" \
                 " return r.width >= innerWidth && r.height >= innerHeight; })()"
        self.assertTrue(page.js(covers))
        self.assertTrue(page.js("document.querySelector('.stop-alert button').disabled"))   # it still moves
        page.wait("window.fr5desk.sent.some(m => m.type === 'alert_shown' && m.call === 'alert')", 1)
        pump(0.8)
        self.assertEqual(shell, [])     # the page shows it, so the window need not
        shot = os.environ.get("FR5DESK_STOP_SHOT")
        if shot:
            page.screenshot(Path(shot))
        harness.virtual_arm.stop_default = "ok"
        page.wait("!document.querySelector('.stop-alert')", 3)
        self.assertFalse(harness.get("/api/state")["status"]["moving"])
        page.wait("window.fr5desk.sent.filter(m => m.type === 'alert_shown').at(-1).call === null", 1)      # it is gone

    def test_a_page_that_hangs_leaves_the_call_to_the_window(self):
        """The heartbeat stops, the arm does not, and the page cannot say so."""
        from _desk_qt import pump

        harness, page, shell = self.harness, self.page, []
        harness.desk.shell_send = shell.append
        self.release_while_it_moves(release=False)
        page.view.page().runJavaScript("const t = Date.now(); while (Date.now() - t < 4000) {}")
        hung = time.monotonic()
        while not shell and time.monotonic() - hung < 3.5:
            pump(0.05)
        self.assertEqual(shell, [{"type": "alert"}])
        harness.virtual_arm.stop_default = "ok"
        page.wait("!document.querySelector('.stop-alert, .stop-check')", 6)

    def test_a_hidden_page_shows_nothing(self):
        """Minimised with the call on it: the window has to say it; and what is over is not reported later."""
        from _desk_qt import pump

        harness, page, shell = self.harness, self.page, []
        harness.desk.shell_send = shell.append
        self.release_while_it_moves()
        page.wait("window.fr5desk.sent.some(m => m.type === 'alert_shown' && m.call === 'alert')", 3)
        self.assertEqual(shell, [])
        page.view.hide()
        hidden = time.monotonic()
        while not shell and time.monotonic() - hidden < 3:
            pump(0.05)
        self.assertEqual(shell, [{"type": "alert"}])
        page.view.show()
        page.wait("window.fr5desk.sent.filter(m => m.type === 'alert_shown').at(-1).call === 'alert'", 2)

        page.view.hide()                # the link is renewed, then the arm stands, and nobody looks
        pump(0.3)
        old = harness.desk.control_ws
        asyncio.run_coroutine_threadsafe(old.close(), harness.loop)
        renewed = time.monotonic()
        while harness.desk.control_ws in (None, old) and time.monotonic() - renewed < 10:
            pump(0.05)
        self.assertNotIn(harness.desk.control_ws, (None, old))
        pump(0.5)
        harness.virtual_arm.stop_default = "ok"
        harness.wait_state(lambda s: not s["status"]["stop"], 10)
        page.view.show()
        pump(1.0)
        self.assertIsNone(harness.desk.page_shows)

    def test_a_teacher_ends_a_check_that_takes_long(self):
        """The data show the arm standing but never say "stopped": no alert, and a button after 3 s."""
        harness, page = self.harness, self.page
        self.release_while_it_moves(stop="ok", state_word=2)
        page.wait("!!document.querySelector('.stop-check')", 1.6)
        self.assertEqual(page.js("document.querySelector('.stop-check').innerText").strip(), "正在确认机械臂已停住…")
        page.wait("!document.querySelector('.stop-ask').hidden", 3)
        self.assertFalse(page.js("!!document.querySelector('.stop-alert')"))
        shot = os.environ.get("FR5DESK_CHECK_SHOT")
        if shot:
            page.screenshot(Path(shot))
        page.press(".stop-check button")
        page.release(".stop-check button")
        page.wait("!document.querySelector('.stop-check')", 5)
        self.assertIn("老师确认机械臂已停止", [item["text"] for item in harness.get("/api/state")["messages"]])

    def test_a_stop_that_got_through_to_nothing_asks_for_the_emergency_stop(self):
        """The arm stands, but the MoveJ the controller took may still start: no button for the teacher."""
        from _desk_qt import pump

        harness, page, shell = self.harness, self.page, []
        harness.desk.shell_send = shell.append
        harness.virtual_arm.move_delay_s = None
        self.release_while_it_moves(stop=14)
        page.wait("!!document.querySelector('.stop-check') && !document.querySelector('.stop-check .stop-note').hidden", 3)
        self.assertEqual(page.js("document.querySelector('.stop-check').innerText").split("\n")[-1],
                         "没能发出停止指令，请按下急停按钮。")
        page.wait("window.fr5desk.sent.some(m => m.type === 'alert_shown' && m.call === 'estop_first')", 1)
        pump(0.8)
        self.assertEqual(shell, [])     # the page shows it
        shot = os.environ.get("FR5DESK_ESTOP_SHOT")
        if shot:
            page.screenshot(Path(shot))
        harness.controller.estop = 1
        page.wait("!document.querySelector('.stop-check')", 3)

    def test_a_late_stop_is_an_error_whoever_caused_it(self):
        self.page.load(self.harness.page_url)
        verdicts = self.page.js("""import(location.origin + '/static/js/ui.js').then((ui) => { window.verdicts = [
            '松开运行按钮', '松开运行按钮；机械臂没有及时停下', '松开运行按钮；没能及时确认机械臂已经停住',
            '实时数据中断'].map(ui.isUserStop); }), 0""")
        self.assertEqual(verdicts, 0)
        self.page.wait("!!window.verdicts", 3)
        self.assertEqual(self.page.json("window.verdicts"), [True, False, False, False])

    def test_a_teacher_confirms_the_stop_when_the_data_are_gone(self):
        harness, page = self.harness, self.page
        self.release_while_it_moves()
        harness.controller.pause_stream()
        page.wait("!!document.querySelector('.stop-alert')", 2.5)
        page.wait("!document.querySelector('.stop-alert button').disabled", 2)
        harness.controller.halt()
        page.press(".stop-alert button")
        page.release(".stop-alert button")
        page.wait("!document.querySelector('.stop-alert')", 5)
        self.assertIn("老师确认机械臂已停止", [item["text"] for item in harness.get("/api/state")["messages"]])


if __name__ == "__main__":
    unittest.main()
