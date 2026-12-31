"""Experiment 3 in the real page, offscreen: the students do every step with the page's own buttons and the
mouse, a push that was let go is lifted out, the teacher finds the place of the box and calibrates the push plate.

The virtual sand is tests/_virtual_sensor.py. Skipped without PySide6, aiohttp or the vendor SDK.
"""

import json
import unittest
from unittest import mock

import test_desk_statics_page as statics_page          # skips without what the page needs
from _desk_qt import pump
from _dynamics_harness import PAIR, QUIZ, DynamicsHarness
from fr5desk import dynamics, pushing

# While the plate is lifted out: whether it is still low, and whether the page keeps the held button and says nothing else.
WATCH = """window.seen = []; setInterval(() => {
    const { status, real } = window.fr5desk.snapshot;
    if (status.moving && real.motion === 'lift') {
        window.seen.push([status.low, !!document.querySelector('button.hold')?.offsetParent && !document.body.textContent.includes(%s)]);
    }
}, 10)"""


class DynamicsPageCase(statics_page.PageCase):
    kind = DynamicsHarness

    def snapshot(self, path):
        return self.page.js(f"JSON.stringify(window.fr5desk.snapshot.{path} ?? null)")

    def run_the_arm(self, label, until):
        """The button ``label``, then the arm moves while the other one is held."""
        page = self.page
        self.click(label)
        page.wait("!document.querySelector('button.hold').disabled")
        page.press("button.hold")
        try:
            until()
        finally:
            page.release("button.hold")
        self.harness.wait_state(lambda state: not state["status"]["armed"] and not state["status"]["moving"], 20)

    def lift(self, not_yet):
        """Out of the sand with the mouse; what the page offers next, ``not_yet``, must wait for the arm to stand."""
        page = self.page
        page.js(WATCH % json.dumps(not_yet))

        def out():
            self.harness.wait_state(lambda state: not state["status"]["low"] and not state["status"]["armed"], 40)
            page.wait("document.querySelector('button.hold').textContent.includes('可以松开按钮')")

        self.run_the_arm("抬出推板", out)
        seen = page.json("window.seen")
        self.assertTrue(any(not low for low, _ in seen), "the end of the way was not watched")
        self.assertTrue(all(kept for _, kept in seen))
        page.wait(f"document.body.textContent.includes({json.dumps(not_yet)})")

    def there(self):
        return self.harness.wait_state(lambda state: state["status"]["sensor"]["at_start"] and not state["status"]["armed"], 30)

    def pushed(self):
        return self.harness.wait_state(lambda state: state["measure"]["cases"][state["measure"]["active"]]["stage"] == "after", 60)

    def reading(self, title, weight=False):
        """What the page asks for, done; the stage after it."""
        self.page.wait(f"document.querySelector('.panel').textContent.includes({json.dumps(title)}) && !!document.querySelector('.btn-read')", 20)
        before = self.harness.stage()
        self.harness.sensor.hang(*([(1000, (0, 0))] if weight else []))
        self.page.click(".btn-read")
        self.harness.wait_state(lambda state: self.harness.stage(state) != before and not state["busy"], 20)
        self.harness.sensor.hang()
        return self.harness.stage()

    def to_the_first_push(self):
        self.click("连接机械臂")
        self.run_the_arm("移到起点", self.there)
        self.assertEqual(self.reading("自检：清零"), "check")
        self.assertEqual(self.reading("自检：挂砝码", weight=True), "level")
        self.click("沙面已刮平")
        self.assertEqual(self.reading("第 1 次推沙：清零"), "push")


class StudentsTest(DynamicsPageCase):
    def test_every_step_with_the_mouse(self):
        harness, page = self.harness, self.page
        page.load(harness.page_url)
        pump(0.6)               # the start screen fades
        self.click("实验一")
        self.click("实验三")
        page.wait("window.fr5desk.snapshot.experiment === 'e3'")
        self.at_step("prepare")
        self.assertIn("楔体", self.text(".dock"))
        for index, option in enumerate(QUIZ.values(), start=1):
            page.click(f".question:nth-child({index}) .option:nth-child({'abc'.index(option) + 1})")
        self.click("提交答案")
        self.click("下一步")

        self.at_step("condition")
        self.click("倾角")
        page.wait("document.querySelector('.pick-sum').textContent.includes('推板倾角改为 60°')")
        self.click("确定工况")
        self.click("下一步")
        self.at_step("handcalc")
        self.assertEqual(json.loads(self.snapshot("condition.cases.map((c) => c.key)")), PAIR)
        self.assertIn("深 50\u00a0mm，倾角 60°", self.text(".panel"))
        self.click("下一步")
        self.at_step("theory")
        self.click("开始计算")
        page.wait("document.querySelectorAll('.dtable-values tbody tr').length === 5")
        self.assertIn("工况 2 的水平阻力是工况 1 的 0.65 倍", self.text(".panel"))
        self.click("楔体")
        page.wait("document.querySelectorAll('.dock svg.wd').length === 2")
        self.click("下一步")

        self.at_step("simulation")
        self.click("查看仿真结果")
        page.wait("!!document.querySelector('.vp-speed') && !!document.querySelector('.tl-range')", 30)
        self.assertEqual(page.js("document.querySelectorAll('.uplot').length"), 1)
        self.click("剖开沙箱")
        page.wait("[...document.querySelectorAll('.vp-toggle')].find((b) => b.textContent === '剖开沙箱').getAttribute('aria-pressed') === 'true'")
        self.click("下一步")

        self.at_step("real")
        self.to_the_first_push()

        def seen():
            page.wait("/^[1-9][0-9]? \\/ 100 mm$/.test(document.querySelector('.push-far b')?.textContent || '')", 30)
            self.assertIn("本次", self.text(".dock"))
            self.pushed()

        self.run_the_arm("推沙", seen)
        page.wait("document.querySelector('.panel').textContent.includes('第 1 次推沙：复查零点')")
        pump(0.5)               # the curves are asked for again
        self.assertIn("本次", self.text(".dock"))
        self.assertEqual(self.reading("复查零点"), "level")
        page.wait("document.querySelector('.stages').textContent.includes('有效')")
        self.click("作废")
        self.assertIn("第 1 次推沙作废", self.text(".modal"))
        self.click("作废", last=True)
        page.wait("document.querySelector('.stages').textContent.includes('已作废')")
        self.assertNotIn("本次", self.text(".dock"))
        harness.fill()
        page.wait("document.querySelector('.panel').textContent.includes('两个工况都已测完')")
        self.click("下一步")

        self.at_step("compare")
        page.wait("document.querySelectorAll('.uplot').length === 2")
        self.assertIn("合格", self.text(".panel"))
        self.click("8 个工况")
        page.wait("document.querySelectorAll('.cmp-class tbody tr').length === 8")
        self.click("下一步")
        self.at_step("report")
        self.click("导出数据")
        page.wait("window.fr5desk.snapshot.steps.at(-1).done", 60)

    def test_let_go_in_the_sand(self):
        harness, page = self.harness, self.page
        harness.walk("real")
        page.load(harness.page_url)
        self.at_step("real")
        self.to_the_first_push()
        self.run_the_arm("推沙", lambda: page.wait("parseInt(document.querySelector('.push-far b')?.textContent) > 20", 30))
        page.wait("document.querySelector('.panel').textContent.includes('推板停在沙里')", 20)
        page.wait("document.querySelector('.panel .banner-warn')?.textContent.includes('第 1 次推沙没有完成')", 20)     # a moment later
        self.assertIn("中途松开运行按钮，这一次要重做。", self.text(".panel .banner-warn"))
        self.assertIn("本次", self.text(".dock"))
        self.assertFalse(page.js("[...document.querySelectorAll('.btn-read')].some((b) => b.offsetParent)"))
        self.assertEqual(page.json("[...document.querySelectorAll('.stage-again .link-btn')].map((b) => [b.textContent, b.disabled])"), [["重测", True]])
        self.lift("沙面已刮平")
        self.click("沙面已刮平")
        self.run_the_arm("移到起点", self.there)
        self.assertEqual(self.reading("第 2 次推沙：清零"), "push")

    def test_without_the_files_of_the_simulation(self):
        harness, page = self.harness, self.page
        harness.walk("compare")
        harness.post("/api/step", {"step": "simulation"})
        with mock.patch.object(dynamics, "sand_file", side_effect=ValueError("没有")):
            page.load(harness.page_url)
            page.wait("document.querySelector('.panel').textContent.includes('没有读到这个工况的沙粒')")
            self.assertEqual(page.js("document.querySelectorAll('.uplot').length"), 1)
        with mock.patch.object(dynamics, "library_dir", return_value=harness.desk.sessions_root):
            harness.post("/api/step", {"step": "compare"})
            page.wait("document.querySelector('.panel').textContent.includes('没有读到仿真曲线')")
            self.assertEqual(page.js("document.querySelectorAll('.uplot').length"), 2)
            self.click("8 个工况")
            page.wait("document.querySelectorAll('.cmp-class tbody tr').length === 8")
        page.errors.clear()         # the browser reports the refused file


class TeacherTest(DynamicsPageCase):
    def test_a_plate_left_in_the_sand(self):
        harness, page = self.harness, self.page
        harness.walk("real")
        harness.checked()
        harness.take()
        self.assertTrue(harness.push(until=harness.deep)["status"]["low"])
        harness.post("/api/maintenance/enter")
        page.load(harness.page_url)
        self.click("传感器标定")
        page.wait("document.querySelector('.mcal').textContent.includes('推板停在沙里')")
        self.assertNotIn("开始标定", self.text(".mpage"))
        self.click("连接机械臂")
        self.lift("开始标定")

    def test_the_place_of_the_box_and_a_typing_error(self):
        harness, page = self.harness, self.page
        harness.controller.q = list(pushing.push_poses(dynamics.CASES[PAIR[0]], harness.desk.place, [0.0])[0])
        harness.post("/api/maintenance/enter")
        page.load(harness.page_url)
        page.wait("document.querySelector('.mpush')?.textContent.includes('8 个工况')", 30)
        self.assertIn("已保存的参数", self.text(".mpush"))
        gamma = "[...document.querySelectorAll('.field')].find((f) => f.textContent.includes('重度'))"
        page.js(f"(() => {{ const e = {gamma}.querySelector('input'); e.value = '14.x'; e.dispatchEvent(new Event('input', {{bubbles: true}})); }})()")
        self.click("由推板的位置得到")
        page.wait("document.querySelector('.toast')?.textContent.includes('已填入')")
        self.assertEqual(page.json(f"[{gamma}.querySelector('input').value, {gamma}.classList.contains('is-invalid')]"), ["14.x", True])

    def test_the_box_and_the_push_plate(self):
        harness, page = self.harness, self.page
        harness.post("/api/maintenance/enter")
        page.load(harness.page_url)
        page.wait("document.querySelector('.mpush')?.textContent.includes('8 个工况')", 30)
        self.assertIn("8 个工况的推沙路径都能走完", self.text(".mpush"))

        # The arm is not where a push begins: upright or not, that is what the page says.
        self.click("由推板的位置得到")
        page.wait("!!document.querySelector('.toast')")
        self.click("传感器标定")
        page.wait("!!document.querySelector('.dtable-pairs')")
        self.assertIn("推板", self.text(".dtable-pairs"))
        self.click("推板")
        page.wait("document.querySelector('ol.steps')?.textContent.includes('用细绳在推板的挂孔挂 1 kg')")
        self.click("连接机械臂")
        self.click("开始标定")
        self.assertIn("装在传感器上的是推板", self.text(".modal"))
        self.click("已取下砝码，开始")
        page.wait("window.fr5desk.snapshot.procedure?.attachment === 'push'")
        self.run_the_arm("移到标定位形", lambda: harness.wait_state(lambda state: state["status"]["sensor"]["at_pose"] and not state["status"]["armed"], 30))
        page.wait("!!document.querySelector('.btn-read')")
        page.click(".btn-read")
        page.wait("!window.fr5desk.snapshot.busy && window.fr5desk.snapshot.procedure.next === 'P2'", 20)


if __name__ == "__main__":
    unittest.main()
