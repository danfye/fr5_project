"""The Qt shell with the real frontend, offscreen: backend start, token, page hooks, scene (UI spec §12).

Starts ``src/desk/app.py --screenshot`` with QT_QPA_PLATFORM=offscreen and a temporary work
directory, reads ``window.fr5desk`` (contract §10) once the page is ready and checks the
screenshot. Skipped without PySide6 and aiohttp (base interpreters).
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _support import REPO_ROOT

APP = REPO_ROOT / "src" / "desk" / "app.py"
PROBE = ("JSON.stringify({rail: window.fr5desk.rail(), meshes: window.fr5desk.sceneMeshCount(),"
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
            self.assertEqual([item["key"] for item in hooks["rail"]],
                             ["prepare", "condition", "handcalc", "theory", "simulation", "real", "compare", "report"])
            self.assertEqual({item["state"] for item in hooks["rail"]}, {"locked"})   # no session yet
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
        from _desk_qt import pump

        self.page.wait("!document.querySelector('button.hold').disabled")
        self.page.js("window.fr5desk.sent.length = 0")
        self.page.press("button.hold")
        pump(0.3)
        sent = self.page.json("window.fr5desk.sent.filter(m => m.type === 'hold' || m.type === 'beat')")
        self.assertEqual(sent[0], {"type": "hold", "down": True})
        self.assertGreaterEqual(sum(1 for item in sent if item["type"] == "beat"), 3)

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


if __name__ == "__main__":
    unittest.main()
