"""The desktop software refuses unsuitable parameters; a teacher's slow run is shown without a verdict (spec §5.2, §7)."""

import importlib.util
import unittest

import _support  # noqa: F401  (paths)


@unittest.skipUnless(importlib.util.find_spec("aiohttp") and importlib.util.find_spec("akai_fr_xmlrpc"),
                     "needs aiohttp and the vendor SDK (fr5-local)")
class DeskLimitsTest(unittest.TestCase):
    def harness(self, extra: str = ""):
        from _desk_harness import STATION_TOML, DeskHarness

        harness = DeskHarness(station_toml=STATION_TOML + extra)
        self.addCleanup(harness.close)
        return harness

    def step(self, state, key):
        return next(item for item in state["steps"] if item["key"] == key)

    def test_unsuitable_parameters_do_not_open_the_next_step(self):
        harness = self.harness()
        state = harness.walk("condition")
        self.assertEqual(state["ranges"], {"amplitude_deg": [5.0, 30.0], "duration_s": [1.5, 4.0]})
        self.assertEqual(state["presets"][0]["start_range_deg"][0], [-13.4, 26.5])
        far = list(state["presets"][0]["start_deg"])
        far[0] = 150.0
        for body, message in (
                ({"start_deg": far}, "J1 起始角度 150°，允许 −13.4°～26.5°"),
                ({"amplitudes_deg": [5]}, "动作太慢，加速度测不准，这组参数的时长最长 1.6 s"),
                ({"amplitudes_deg": [30], "duration_s": 6}, "时长 6 s，允许 1.5～4 s")):
            with self.subTest(body=body):
                state = harness.post("/api/e2/condition", {"preset": "A", **body})
                self.assertFalse(state["condition"]["ok"])
                self.assertIn(message, [check["message"] for check in state["condition"]["checks"]])
                self.assertFalse(self.step(state, "condition")["done"])
                self.assertEqual(self.step(state, "handcalc")["state"], "locked")
        for preset in ("A", "B"):
            state = harness.post("/api/e2/condition", {"preset": preset})
            self.assertTrue(state["condition"]["ok"])
            self.assertTrue(self.step(state, "condition")["done"])

    def test_a_slow_run_is_compared_without_a_verdict_on_its_acceleration(self):
        harness = self.harness("allow_slow = true\n")      # STATION_TOML ends with [motion]
        from fr5desk import compare, report

        state = harness.walk("condition")
        self.assertEqual(state["ranges"]["duration_s"], [1.5, 6.0])
        state = harness.post("/api/e2/condition", {"preset": "B", "duration_s": 3.5})
        self.assertTrue(state["condition"]["ok"])
        state = harness.walk_on("compare")
        rows = {(row["source"], row["quantity"]): row for row in state["compare"]["rows"]}
        self.assertIsNone(rows["实测", "加速度"]["passed"])
        self.assertIsNotNone(rows["实测", "速度"]["passed"])
        self.assertTrue(rows["仿真", "加速度"]["passed"])
        judged = [row["passed"] for row in rows.values() if row["passed"] is not None]
        self.assertEqual(state["compare"]["passed"], all(judged) and state["compare"]["lag"]["passed"])
        curves = compare.series(harness.desk.session)["curves"]
        self.assertIsNone(curves["acceleration"]["threshold_meas"])
        self.assertIsNotNone(curves["velocity"]["threshold_meas"])
        section = report.render(harness.desk.session, harness.desk.station).split("<h2>7 三方对照</h2>")[1]
        self.assertEqual(section.split("</table>")[0].count("不作判定"), 1)
        self.assertEqual(section.split("</table>")[1].count("动作较慢，加速度不作判定。"), 1)
        if importlib.util.find_spec("PySide6"):
            self.check_page(harness)

    def check_page(self, harness):
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from _desk_qt import Page, app

        app()
        page = Page(1366, 768)
        self.addCleanup(page.close)
        page.load(harness.page_url)
        page.wait("document.querySelectorAll('.err-limit').length === 6")
        limits = page.json("[...document.querySelectorAll('.err-limit')].map((e) => e.textContent)")
        self.assertEqual([index for index, text in enumerate(limits) if text == "不作判定"], [5])     # measured acceleration
        self.assertIn("动作较慢，加速度不作判定。", page.js("document.querySelector('.panel-body').textContent"))

    def test_a_slow_condition_is_refused_once_the_teacher_ends_slow_motions(self):
        harness = self.harness("allow_slow = true\n")
        harness.walk("condition")
        harness.post("/api/e2/condition", {"preset": "B", "duration_s": 3.5})
        state = harness.walk_on("real")
        self.assertEqual(state["current_step"], "real")
        harness.post("/api/maintenance/enter")
        harness.post("/api/maintenance/station", {"values": {**harness.desk.station.values, "motion.allow_slow": False}})
        state = harness.post("/api/maintenance/exit")
        self.assertFalse(state["condition"]["ok"])
        self.assertIn("动作太慢，加速度测不准，这组参数的时长最长 2.7 s", [check["message"] for check in state["condition"]["checks"]])
        self.assertEqual(state["current_step"], "condition")
        self.assertEqual(self.step(state, "real")["state"], "locked")
        harness.post("/api/e2/real/prepare", expect=(409,))
        # The default condition goes on where it can, and leaving maintenance without a change keeps the step.
        harness.post("/api/e2/condition", {"preset": "B"})
        state = harness.walk_on("theory")
        harness.post("/api/maintenance/enter")
        self.assertEqual(harness.post("/api/maintenance/exit")["current_step"], "theory")


if __name__ == "__main__":
    unittest.main()
