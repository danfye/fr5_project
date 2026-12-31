"""Experiment 1 in the real page, offscreen: the students do every step with the page's own buttons and the
mouse, the teacher calibrates the sensor and takes a result into use.

The virtual sensor gets what the page asks to hang. Skipped without PySide6, aiohttp or the vendor SDK.
"""

import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

from _virtual_controller import RobotStatePkg

if RobotStatePkg is None or any(importlib.util.find_spec(name) is None for name in ("PySide6", "aiohttp")):
    raise unittest.SkipTest("needs PySide6, aiohttp and the vendor SDK (fr5-local)")

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from _desk_qt import Page, app, pump
from _statics_harness import QUIZ, StaticsHarness

BUTTON = "[...document.querySelectorAll('button')].filter((b) => b.offsetParent && b.textContent.trim().startsWith({0}))"


class PageCase(unittest.TestCase):
    """The page's own buttons, for the experiments with the force sensor."""

    maxDiff, kind = None, StaticsHarness

    def setUp(self):
        app()
        tmp = tempfile.TemporaryDirectory(prefix="fr5desk_statics_page_")
        self.addCleanup(tmp.cleanup)
        self.harness = self.kind(Path(tmp.name))
        self.addCleanup(self.harness.close)
        self.page = Page(1366, 768)
        self.addCleanup(self.page.close)

    def tearDown(self):
        self.assertEqual("\n".join(self.page.errors), "")

    def click(self, label, last=False):
        """The visible, enabled button whose label starts like this, with the mouse."""
        found = BUTTON.format(json.dumps(label))
        for _ in range(5):
            self.page.wait(f"{found}.some((b) => !b.disabled)")
            self.page.js(f"document.querySelectorAll('[data-test]').forEach((b) => b.removeAttribute('data-test'));"
                         f"{found}.filter((b) => !b.disabled).at({-1 if last else 0}).dataset.test = 'here'")
            try:
                return self.page.click("[data-test]")
            except LookupError:                 # drawn anew in between
                continue
        raise LookupError(label)

    def type(self, selector, text, index=0):
        self.page.js(f"(() => {{ const e = document.querySelectorAll({json.dumps(selector)})[{index}]; e.value = {json.dumps(text)};"
                     " e.dispatchEvent(new Event('input', {bubbles: true})); })()")

    def text(self, selector):
        return self.page.js(f"[...document.querySelectorAll({json.dumps(selector)})].map((e) => e.textContent).join('|')")

    def at_step(self, key):
        self.page.wait(f"window.fr5desk.snapshot.current_step === {json.dumps(key)}")

    def move(self, label="移到测量位形"):
        page = self.page
        self.click(label)
        page.wait("!document.querySelector('button.hold').disabled")
        page.press("button.hold")
        try:
            self.harness.wait_state(lambda state: state["status"]["phase"] == "at_start" and not state["status"]["armed"], 30)
        finally:
            page.release("button.hold")
        page.wait("!!document.querySelector('.btn-read')")

    def read(self, part="calibration"):
        """Hang what the page asks for and press 读数; the key that was read."""
        state = self.harness.get("/api/state")[part]
        step = next(item for item in state["steps"] if item["key"] == state["next"])
        self.assertEqual(self.text(".hang"), step["hang"])
        self.harness.hang(step["loads"])
        self.page.click(".btn-read")
        self.page.wait(f"!window.fr5desk.snapshot.busy && window.fr5desk.snapshot.{part}.next !== {json.dumps(step['key'])}", 20)
        return step["key"]


class StudentsPageTest(PageCase):
    def test_every_step_with_the_mouse(self):
        harness, page = self.harness, self.page
        page.load(harness.page_url)
        pump(0.6)           # the start screen fades
        self.at_step("prepare")                 # experiment 1 at once, with nothing to fill in
        self.assertEqual(self.text(".modal"), "")
        for index, answer in enumerate(QUIZ.values(), start=1):
            page.click(f".question:nth-child({index}) .option:nth-child({'abc'.index(answer) + 1})")
        self.click("提交答案")
        self.click("下一步：选工况")
        self.click("确定工况")
        self.click("下一步：手算录入")
        self.click("下一步：理论计算")
        self.click("开始计算")
        self.click("下一步：仿真计算")
        self.click("开始仿真")
        self.click("下一步：传感器标定")

        self.at_step("calibration")
        self.click("连接机械臂")
        self.move()
        self.assertIn("没有清零", self.text(".live .note:not([hidden])"))
        self.assertEqual([self.read(), self.read()], ["zero", "check_1"])
        harness.fill("calibration", until="moment_12")
        self.assertEqual(self.read(), "moment_12")
        page.wait("document.querySelectorAll('.answers input, .panel .hc-input').length === 5")
        for index, value in enumerate(harness.answer_values().values()):
            self.type(".panel .hc-input", f"{value:.4f}", index)
        self.click("提交 5 项")
        page.wait("window.fr5desk.snapshot.calibration.done")
        self.assertNotIn("超差", self.text(".dtable-found"))
        self.click("下一步：实验测量")

        self.at_step("real")
        self.assertEqual([self.read("measure"), self.read("measure")], ["zero_1", "s1_1"])
        harness.fill("measure", until="zero_3")
        self.read("measure")
        self.click("下一步：三方对照")
        self.at_step("compare")
        self.assertIn("写实验报告时，请分析", self.text(".panel"))
        self.click("下一步：实验结果汇总")
        self.at_step("report")
        shown = "document.querySelector('.report-frame')?.contentDocument?.body?.textContent || ''"
        page.wait(f"({shown}).includes('实验结果汇总')", 20)
        self.assertNotIn("学号", page.js(shown))
        page.js("(() => { const t = document.querySelector('.panel textarea'); t.value = '2026101，2026102'; t.dispatchEvent(new Event('change')); })()")
        page.wait(f"({shown}).includes('2026101、2026102')", 20)
        self.click("导出数据")
        page.wait("!!window.fr5desk.snapshot.report?.files", 40)
        page.wait("document.querySelectorAll('a.file-row').length === 3")
        self.assertIn("全部数据", self.text("a.file-row"))
        self.click("重新导出")                    # possible, but no longer the first thing to do

    def test_a_wrong_weight_is_measured_again(self):
        harness, page = self.harness, self.page
        harness.walk("calibration")
        page.load(harness.page_url)
        self.click("连接机械臂")
        self.move()
        self.read()
        harness.sensor.hang((1000, (40, 20)))
        page.click(".btn-read")
        page.wait("!!document.querySelector('.panel .banner-warn')")
        self.assertIn("力与应挂的砝码不符", self.text(".panel .banner-warn"))
        page.click(".panel .banner-warn .link-btn")
        page.wait("document.querySelector('.btn-read').textContent === '重新读数'")
        harness.sensor.hang((500, (40, 20)))
        page.click(".btn-read")
        page.wait("!window.fr5desk.snapshot.busy && !document.querySelector('.panel .banner-warn')", 20)
        self.assertEqual(harness.get("/api/state")["calibration"]["next"], "check_2")


class TeacherPageTest(PageCase):
    def test_the_procedure_and_a_result_of_students(self):
        harness, page = self.harness, self.page
        harness.walk("calibration")
        harness.fill("calibration")
        harness.answer()
        harness.post("/api/maintenance/enter")
        page.load(harness.page_url)
        self.click("传感器标定")
        self.click("采用")
        page.wait("!!document.querySelector('.dtable-students .chip-ok')")
        self.assertTrue(harness.desk.calibration.corrected)
        page.wait("document.querySelector('.dtable-pairs').textContent.includes('2026101')")

        self.click("连接机械臂")
        self.click("开始标定")
        self.assertIn("挂着的砝码会掉落", self.text(".modal"))
        self.assertIsNone(harness.get("/api/state")["procedure"])
        self.click("已取下砝码，开始")
        page.wait("!!window.fr5desk.snapshot.procedure")
        for key in ("P1", "P2"):
            self.assertEqual(harness.get("/api/state")["procedure"]["next"], key)
            if not harness.get("/api/state")["status"]["sensor"]["at_pose"]:
                self.move("移到标定位形")
            page.click(".btn-read")
            page.wait(f"!window.fr5desk.snapshot.busy && window.fr5desk.snapshot.procedure.next !== '{key}'", 20)
        self.assertFalse(page.js("!!document.querySelector('.mcal-now .banner')"))
        self.click("重测上一个")
        page.wait("window.fr5desk.snapshot.procedure.next === 'P2'")


class CalibratedAgainPageTest(PageCase):
    def test_a_finished_measurement_and_a_new_calibration(self):
        harness, page = self.harness, self.page
        harness.walk("calibration")
        harness.fill("calibration")
        harness.answer()
        harness.post("/api/step", {"step": "real"})
        harness.fill("measure")
        page.load(harness.page_url)
        matrix = "JSON.stringify(window.fr5desk.snapshot.plate)"
        before = page.js(matrix)
        harness.install_calibration()
        harness.desk.experiment.recheck_condition(harness.desk.session)
        harness.push()
        page.wait("!!document.querySelector('.panel .banner-warn')")
        self.assertIn("老师重新标定了传感器", self.text(".panel .banner-warn"))
        self.assertEqual(page.js("[...document.querySelectorAll('.stage-again button')].length"), 0)
        page.wait(f"{matrix} !== {json.dumps(before)}")
        self.assertFalse(page.js("[...document.querySelectorAll('button')].find((b) => b.textContent.includes('下一步：三方对照')).disabled"))

        page.click(".panel .banner-warn .link-btn")
        self.at_step("calibration")
        self.assertIn("已测得的结果仍然有效", self.text(".panel .banner-warn"))
        page.click(".panel .banner-warn .link-btn")
        self.click("连接机械臂")
        self.move()
        page.wait("document.querySelector('.btn-read').textContent === '重新读数'")
        harness.sensor.hang()
        page.click(".btn-read")
        page.wait("!window.fr5desk.snapshot.busy && window.fr5desk.snapshot.calibration.next === 'check_1'", 20)
        self.assertFalse(page.js("window.fr5desk.snapshot.calibration.renewed"))


if __name__ == "__main__":
    unittest.main()
