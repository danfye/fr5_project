"""One window, three experiments: drafts, switching, starting over, going on with the last visit, the student
numbers, the teacher's password with the way around it for a plate in the sand, and the PDF of an export."""

import json
import os
import tempfile
import threading
import time
import unittest
import zipfile
from concurrent import futures
from pathlib import Path
from unittest import mock

import test_desk_flow as flow

NEEDS_DESK, HAVE_QT = flow.NEEDS_DESK, flow.HAVE_QT
QUIZZES = {"e1": {"q1": "a", "q2": "b", "q3": "c", "q4": "a", "q5": "b"}, "e2": {"q1": "a", "q2": "b", "q3": "a", "q4": "b"},
           "e3": {"q1": "b", "q2": "a", "q3": "b", "q4": "c"}}
SECRET = "only-for-this-test"


class VisitCase(flow.HarnessCase):
    def folders(self):
        return sorted(path.parent.name[7:] for path in self.root.glob("sessions/*/*/session.json"))

    def open(self, harness, experiment):
        return harness.post("/api/experiment", {"experiment": experiment})

    def two_begun(self, harness):
        """Experiment 1 at its second step and experiment 2 at its third."""
        harness.post("/api/e1/quiz", {"answers": QUIZZES["e1"]})
        harness.post("/api/step", {"step": "condition"})
        self.open(harness, "e2")
        harness.post("/api/e2/quiz", {"answers": QUIZZES["e2"]})
        harness.post("/api/e2/condition", {"preset": "B"})
        return harness.post("/api/step", {"step": "handcalc"})

    def refused(self, harness, path, body=None):
        return harness.post(path, body, expect=(400, 409))["error"]


@NEEDS_DESK
class SwitchingTest(VisitCase):
    def test_looking_around_leaves_nothing_on_the_disk(self):
        harness = self.harness()
        state = harness.get("/api/state")
        self.assertEqual((state["experiment"], state["current_step"], state["session"], state["begun"]), ("e1", "prepare", None, []))
        for key in ("e2", "e3", "e1"):
            state = self.open(harness, key)
            self.assertEqual((state["experiment"], state["current_step"], state["session"]), (key, "prepare", None))
            self.refused(harness, "/api/step", {"step": "condition"})
        self.assertIn("没有实验", self.refused(harness, "/api/experiment", {"experiment": "e4"}))
        self.open(harness, "e3")
        self.refused(harness, "/api/e3/lift")
        self.assertIn("现在打开的是实验三", self.refused(harness, "/api/e1/quiz", {"answers": QUIZZES["e1"]}))
        harness.post("/api/students", {"students": ["2026101"]})
        harness.post("/api/maintenance/enter")
        harness.post("/api/maintenance/exit")
        harness.post("/api/session", {"all": True})
        self.assertEqual(list(self.root.glob("sessions/**/*")), [])

    def test_each_experiment_keeps_its_place(self):
        harness = self.harness()
        state = self.two_begun(harness)
        self.assertEqual((state["experiment"], state["current_step"], state["begun"]), ("e2", "handcalc", ["e1", "e2"]))
        second = state["session"]["id"]
        state = self.open(harness, "e1")
        self.assertEqual((state["current_step"], state["prepare"]["answers"]), ("condition", QUIZZES["e1"]))
        self.assertNotEqual(state["session"]["id"], second)
        self.assertIsNone(self.open(harness, "e3")["session"])
        state = self.open(harness, "e2")
        self.assertEqual((state["session"]["id"], state["current_step"], state["condition"]["preset"]), (second, "handcalc", "B"))
        self.assertEqual(self.folders(), ["03_e1", "03_e2"])

    def test_one_experiment_or_all_from_the_beginning(self):
        harness = self.harness()
        self.two_begun(harness)
        harness.post("/api/students", {"students": ["2026101"]})
        first = harness.desk.sessions["e1"].id
        state = harness.post("/api/session", {"all": False})
        self.assertEqual((state["experiment"], state["current_step"], state["session"], state["begun"]), ("e2", "prepare", None, ["e1"]))
        self.assertEqual((state["prepare"]["answers"], state["condition"], state["students"]), (None, None, ["2026101"]))
        self.assertEqual(self.open(harness, "e1")["session"]["id"], first)

        state = harness.post("/api/session", {"all": True})
        self.assertEqual((state["experiment"], state["current_step"], state["begun"], state["students"]), ("e1", "prepare", [], []))
        self.assertIsNone(state["resume"])
        self.assertEqual(self.folders(), ["03_e1", "03_e2"])            # what was done stays on the disk
        harness.post("/api/e1/quiz", {"answers": QUIZZES["e1"]})
        visits = {json.loads(path.read_text(encoding="utf-8"))["visit"] for path in self.root.glob("sessions/*/*/session.json")}
        self.assertEqual(len(visits), 2)

    def test_a_click_that_comes_while_the_experiment_is_changed(self):
        """The step was meant for the experiment that is just being left."""
        harness = self.harness()
        harness.walk("real")
        harness.post("/api/e2/real/prepare")
        disconnect, leaving, go_on = harness.desk.motion.disconnect, threading.Event(), threading.Event()

        def slowly():
            leaving.set()
            go_on.wait(10)
            return disconnect()

        with mock.patch.object(harness.desk.motion, "disconnect", slowly), futures.ThreadPoolExecutor(2) as pool:
            switched = pool.submit(self.open, harness, "e1")
            self.assertTrue(leaving.wait(10))
            clicked = pool.submit(harness.post, "/api/step", {"step": "simulation"})
            time.sleep(0.3)
            go_on.set()
            switched.result(20)
            clicked.result(20)
        state = harness.get("/api/state")
        self.assertEqual((state["experiment"], state["current_step"]), ("e1", "prepare"))
        self.assertIn(self.open(harness, "e2")["current_step"], ("real", "simulation"))

    def test_new_settings_hold_for_what_begins_after_them(self):
        from fr5desk import station

        harness = self.harness()
        harness.post("/api/e1/quiz", {"answers": QUIZZES["e1"]})
        path = harness.desk.station.path
        path.write_text(path.read_text(encoding="utf-8").replace('id = "03"', 'id = "07"'), encoding="utf-8")
        changed = station.load(path)
        harness.desk.loop.call_soon_threadsafe(harness.desk.use_station, changed)
        self.open(harness, "e2")
        harness.post("/api/e2/quiz", {"answers": QUIZZES["e2"]})
        self.assertEqual(self.folders(), ["03_e1", "07_e2"])
        self.assertEqual(harness.desk.session.data["station_config_sha256"], changed.sha256)

    def test_nothing_changes_while_something_is_going_on(self):
        harness = self.harness()
        self.two_begun(harness)
        with mock.patch.object(harness.desk, "busy", "导出数据"):
            for path, body in (("/api/experiment", {"experiment": "e1"}), ("/api/session", {"all": True}), ("/api/maintenance/enter", {})):
                self.assertIn("请稍候", self.refused(harness, path, body))
        harness.post("/api/maintenance/enter")
        for path, body in (("/api/experiment", {"experiment": "e1"}), ("/api/session", {"all": True}), ("/api/students", {"students": []})):
            self.assertIn("维护模式中", self.refused(harness, path, body))
        self.assertEqual(harness.get("/api/state")["begun"], ["e1", "e2"])

    def test_the_student_numbers_belong_to_all_three(self):
        from fr5desk import results

        def head():
            return results.render(harness.desk.session, harness.desk.station, [])

        harness = self.harness()
        self.two_begun(harness)
        self.assertNotIn("学号", head())
        state = harness.post("/api/students", {"students": [" 2026102 ", "2026101", "", "2026102"]})
        self.assertEqual(state["students"], ["2026102", "2026101"])
        self.assertIn("2026102、2026101", head())
        for path in self.root.glob("sessions/*/*/session.json"):
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["students"], ["2026102", "2026101"])
        self.open(harness, "e3")
        harness.post("/api/e3/quiz", {"answers": QUIZZES["e3"]})
        self.assertEqual(harness.desk.session.data["students"], ["2026102", "2026101"])
        self.assertIn("学号", self.refused(harness, "/api/students", {"students": "2026101"}))
        self.assertEqual(harness.post("/api/students", {"students": []})["students"], [])

    def test_the_numbers_are_on_what_is_exported(self):
        harness = self.harness()
        state = harness.walk("end", students=())
        name = state["report"]["base_name"]
        self.assertEqual(harness.post("/api/students", {"students": []})["report"]["base_name"], name)
        state = harness.post("/api/students", {"students": ["2026101"]})
        self.assertIsNone(state["report"])                      # it has to be exported again
        self.assertFalse(next(step for step in state["steps"] if step["key"] == "report")["done"])
        state = harness.post("/api/e2/results/export")
        page = harness.desk.session.directory / state["report"]["files"]["html"].removeprefix("/files/")
        self.assertIn("2026101", page.read_text(encoding="utf-8"))


@NEEDS_DESK
class LastVisitTest(VisitCase):
    def test_every_experiment_of_the_visit_is_opened_again(self):
        self.two_begun(self.harness())
        harness = self.harness()
        state = harness.get("/api/state")
        self.assertEqual((state["experiment"], state["session"], state["resume"]["experiments"]), ("e1", None, ["e1", "e2"]))
        state = harness.post("/api/session/resume")
        self.assertEqual((state["experiment"], state["current_step"], state["begun"]), ("e2", "handcalc", ["e1", "e2"]))
        self.assertEqual(self.open(harness, "e1")["current_step"], "condition")
        self.open(harness, "e3")
        harness.post("/api/e3/quiz", {"answers": QUIZZES["e3"]})            # joins the visit
        self.assertEqual(self.harness().get("/api/state")["resume"]["experiments"], ["e1", "e2", "e3"])

    def test_the_one_done_again_counts(self):
        harness = self.harness()
        self.two_begun(harness)
        harness.post("/api/session", {"all": False})
        harness.post("/api/e2/quiz", {"answers": QUIZZES["e2"]})
        state = self.harness().post("/api/session/resume")
        self.assertEqual((state["begun"], state["experiment"], state["condition"]), (["e1", "e2"], "e2", None))

    def test_one_damaged_file_does_not_hold_up_the_other(self):
        self.two_begun(self.harness())
        path = next(self.root.glob("sessions/*/*_e2/session.json"))
        data = json.loads(path.read_text(encoding="utf-8"))
        data["progress"][data["current_condition"]]["condition"] = {"duration_s": 2}
        path.write_text(json.dumps(data), encoding="utf-8")
        harness = self.harness()
        with self.assertLogs("fr5desk", "ERROR"):
            state = harness.post("/api/session/resume")
        self.assertEqual((state["begun"], state["experiment"], state["current_step"]), (["e1"], "e1", "condition"))
        self.assertIsNone(self.open(harness, "e2")["session"])

    def test_not_once_something_new_has_begun(self):
        self.two_begun(self.harness())
        harness = self.harness()
        harness.post("/api/e1/quiz", {"answers": QUIZZES["e1"]})
        self.assertIsNone(harness.get("/api/state")["resume"])
        self.assertIn("没有可以继续的实验", self.refused(harness, "/api/session/resume"))


@NEEDS_DESK
class PasswordTest(VisitCase):
    def enter(self, harness, given=None, **more):
        return harness.post("/api/maintenance/enter", {**({} if given is None else {"password": given}), **more}, expect=(200, 400))

    def test_set_in_the_maintenance_mode_and_asked_for_from_then_on(self):
        harness = self.harness()
        kept = self.root / "teacher-password"
        self.assertFalse(harness.get("/api/state")["entry"]["password"])
        self.assertIn("请先进入教师维护", self.refused(harness, "/api/maintenance/password", {"password": SECRET}))
        self.assertTrue(self.enter(harness)["maintenance"])
        self.assertIn("至少 6 位", self.refused(harness, "/api/maintenance/password", {"password": "12345"}))
        self.assertFalse(kept.exists())
        harness.post("/api/maintenance/password", {"password": SECRET})
        self.assertEqual(kept.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(SECRET, kept.read_text(encoding="ascii"))
        harness.post("/api/maintenance/exit")

        state = harness.get("/api/state")
        self.assertTrue(state["entry"]["password"])
        for given in (None, "", SECRET[:-1], SECRET + " "):
            began = time.monotonic()
            self.assertEqual(self.enter(harness, given)["error"], "密码不对")
            self.assertGreater(time.monotonic() - began, 0.9)               # nobody tries many in a row
        self.assertEqual(self.enter(harness, lift=True)["error"], "密码不对")   # no plate is down
        self.assertFalse(harness.get("/api/state")["maintenance"])
        self.assertTrue(self.enter(harness, SECRET)["maintenance"])
        for text in (json.dumps(harness.get("/api/state")), *(path.read_text(encoding="utf-8") for path in self.root.rglob("*.json"))):
            self.assertNotIn(SECRET, text)

    def test_a_damaged_file_lets_nobody_in(self):
        from fr5desk import password

        harness = self.harness()
        kept = self.root / "teacher-password"
        password.store(kept, SECRET)
        self.assertTrue(password.matches(kept, SECRET))
        for text in ("", "x", "scrypt a b", kept.read_text(encoding="ascii").replace("scrypt", "plain")):
            kept.write_text(text, encoding="ascii")
            for given in (SECRET, ""):
                self.assertIn("密码文件不能用", self.enter(harness, given)["error"])
        kept.unlink()
        self.assertTrue(self.enter(harness)["maintenance"])

    def test_the_same_password_is_never_stored_alike(self):
        from fr5desk import password

        texts = set()
        for _ in range(2):
            password.store(self.root / "p", SECRET)
            texts.add((self.root / "p").read_text(encoding="ascii"))
        self.assertEqual((len(texts), [path.name for path in self.root.iterdir()]), (2, ["p"]))


@NEEDS_DESK
class PlateInTheSandTest(unittest.TestCase):
    """Whoever is at the arm has to be able to lift the plate out, and with that alone nothing else."""

    def setUp(self):
        from _dynamics_harness import DynamicsHarness
        from fr5desk import password

        tmp = tempfile.TemporaryDirectory(prefix="fr5desk_lift_")
        self.addCleanup(tmp.cleanup)
        self.harness = DynamicsHarness(Path(tmp.name))
        self.addCleanup(self.harness.close)
        password.store(Path(tmp.name) / "teacher-password", SECRET)

    def push_and_stop(self):
        harness = self.harness
        harness.walk("real")
        harness.checked()
        harness.take()
        self.assertTrue(harness.push(until=harness.deep)["status"]["low"])

    def test_without_the_password_only_the_way_out(self):
        harness = self.harness
        self.push_and_stop()
        harness.post("/api/experiment", {"experiment": "e2"})
        state = harness.post("/api/session", {"all": True})
        self.assertTrue(state["entry"]["lift"])
        harness.post("/api/maintenance/enter", {"password": "wrong!"}, expect=(400,))
        state = harness.post("/api/maintenance/enter", {"lift": True})
        self.assertEqual((state["maintenance"], state["lift_only"]), (True, True))

        open_anyway = {"/api/maintenance/enter", "/api/maintenance/exit"}
        paths = {(route.method, route.resource.canonical) for route in harness.app.router.routes() if "maintenance" in route.resource.canonical}
        tried = 0
        for method, path in sorted(paths):
            path = path.replace("{who}", "maintenance/calibration")
            if method != "POST" or path in open_anyway or path.endswith(("/lift", "/reading/cancel")):
                continue
            tried += 1
            with self.subTest(path):
                self.assertIn("请先进入教师维护", harness.post(path, {}, expect=(400,))["error"])
        self.assertGreater(tried, 10)
        self.assertIn("请先进入教师维护", harness.post("/api/maintenance/password", {"password": "123456"}, expect=(400,))["error"])

        harness.post("/api/e2/real/prepare")
        for path, body in (("/api/e2/real/arm", {"phase": "start"}), ("/api/e1/real/arm", {}), ("/api/e3/real/arm", {"phase": "push"})):
            harness.post(path, body, expect=(400, 409))
        self.assertFalse(harness.get("/api/state")["status"]["armed"])
        state = harness.lift("/api/maintenance/dynamics/lift")
        self.assertFalse(state["status"]["low"])
        state = harness.post("/api/maintenance/exit")
        self.assertEqual((state["maintenance"], state["lift_only"], state["entry"]["lift"]), (False, False, False))
        self.assertIn("密码不对", harness.post("/api/maintenance/enter", {"lift": True}, expect=(400,))["error"])

    def test_a_plate_turned_in_the_sand(self):
        """Moved by hand, it cannot be lifted out along itself; nobody is told to go to the start from there."""
        from fr5desk import pushing

        harness = self.harness
        self.push_and_stop()
        harness.post("/api/experiment", {"experiment": "e2"})
        standing = list(harness.controller.q)
        standing[4] += 3.0
        harness.controller.q = standing
        harness.wait_state(lambda s: abs(s["status"]["q_deg"][4] - standing[4]) < 0.01, 5)
        self.assertFalse(harness.desk.plate_left_down())
        harness.desk.real["connected"] = True
        with self.assertRaisesRegex(ValueError, pushing.ASKEW):
            harness.desk.may_arm()

    @unittest.skipUnless(HAVE_QT, "needs PySide6")
    def test_on_the_page(self):
        from test_desk_dynamics_page import DynamicsPageCase

        self.push_and_stop()
        self.harness.post("/api/experiment", {"experiment": "e1"})
        case = DynamicsPageCase()
        case.harness, case.page = self.harness, visible_page(self)
        page = case.page
        page.load(self.harness.page_url)
        case.click("帮助")
        case.click("教师维护")
        self.assertIn("只把它抬出来时不用输入密码", case.text(".modal"))
        page.js("[...document.querySelectorAll('.modal-actions .btn')].find((b) => b.textContent === '抬出推板').click()")
        page.wait("window.fr5desk.snapshot.lift_only")
        self.assertFalse(page.json("[...document.querySelectorAll('.mnav-item')].some((b) => b.offsetParent)"))
        self.assertIn("推板停在沙里", case.text(".mpage"))
        self.assertNotIn("读数已测完", case.text(".mpage"))
        case.click("连接机械臂")
        case.lift("推板已在沙面上方，可以退出")
        self.assertEqual(page.json("[...document.querySelectorAll('.mpage button')].filter((b) => b.offsetParent && !b.disabled).length"), 0)
        case.click("退出维护")
        page.wait("!window.fr5desk.snapshot.maintenance && window.fr5desk.snapshot.experiment === 'e1'")
        self.assertEqual("\n".join(page.errors), "")


@NEEDS_DESK
class PrintedResultsTest(VisitCase):
    """The software's window prints the results; here the test answers for it."""

    def exported(self, harness):
        self.asked = []
        harness.desk.shell_send = self.asked.append
        state = harness.walk("end")
        order = next(item for item in self.asked if item["type"] == "print_pdf")
        self.assertEqual((state["report"]["pdf"], state["report"]["files"]["pdf"]), ("pending", None))
        self.assertEqual(order["url"], state["report"]["files"]["html"])
        return Path(order["path"])

    def done(self, harness, path, good):
        import asyncio
        from fr5desk import backend

        asyncio.run_coroutine_threadsafe(backend._pdf_done(harness.desk, {"path": str(path), "ok": good, "error": "x"}), harness.loop).result(20)

    def packed(self):
        archive, = self.root.glob("sessions/*/*/report/*.zip")
        with zipfile.ZipFile(archive) as opened:
            return sorted(Path(name).suffix for name in opened.namelist() if "/" not in name)

    def test_the_pdf_or_the_page_goes_into_the_zip(self):
        for good, state, packed in ((True, "done", [".pdf", ".xlsx"]), (False, "failed", [".html", ".xlsx"])):
            with self.subTest(good):
                flow.shutil.rmtree(self.root / "sessions", ignore_errors=True)
                harness = self.harness()
                path = self.exported(harness)
                self.assertEqual(self.packed(), [".xlsx"])
                if good:
                    path.write_bytes(b"%PDF")
                self.done(harness, path, good)
                report = harness.get("/api/state")["report"]
                self.assertEqual((report["pdf"], bool(report["files"]["pdf"]), self.packed()), (state, good, packed))

    def test_another_group_begins_while_it_is_printed(self):
        harness = self.harness()
        path = self.exported(harness)
        harness.post("/api/session", {"all": True})
        path.write_bytes(b"%PDF")
        self.done(harness, path, True)
        self.assertEqual(self.packed(), [".pdf", ".xlsx"])
        self.assertEqual(json.loads((path.parent.parent / "session.json").read_text(encoding="utf-8"))["events"][-1]["state"], "done")

    def test_an_export_still_printed_is_not_finished(self):
        self.exported(self.harness())
        harness = self.harness()
        self.assertEqual(harness.get("/api/state")["resume"]["experiments"], ["e2"])
        harness.post("/api/session/resume")
        self.assertEqual(self.packed(), [".html", ".xlsx"])
        self.assertIsNone(self.harness().get("/api/state")["resume"])

    def test_the_software_ends_while_it_is_printed(self):
        for written in (True, False):
            with self.subTest(written):
                flow.shutil.rmtree(self.root / "sessions", ignore_errors=True)
                harness = self.harness()
                path = self.exported(harness)
                harness.post("/api/experiment", {"experiment": "e1"})
                harness.post("/api/e1/quiz", {"answers": QUIZZES["e1"]})        # something is left to go on with
                if written:
                    path.write_bytes(b"%PDF")
                harness = self.harness()
                harness.post("/api/session/resume")
                self.assertEqual(harness.post("/api/experiment", {"experiment": "e2"})["report"]["pdf"], "done" if written else "failed")
                self.assertEqual(self.packed(), [".pdf" if written else ".html", ".xlsx"])


def visible_page(case):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from _desk_qt import Page, app

    app()
    page = Page(1366, 768)
    case.addCleanup(page.close)
    return page


@NEEDS_DESK
@unittest.skipUnless(HAVE_QT, "needs PySide6")
class HeadOfTheWindowTest(VisitCase):
    def setUp(self):
        super().setUp()
        self.page = visible_page(self)

    def tearDown(self):
        self.assertEqual("\n".join(self.page.errors), "")

    def press(self, selector, label):
        self.page.wait(f"[...document.querySelectorAll({json.dumps(selector)})].some((b) => b.textContent.startsWith({json.dumps(label)}) && !b.disabled)")
        self.page.js(f"[...document.querySelectorAll({json.dumps(selector)})].find((b) => b.textContent.startsWith({json.dumps(label)})).click()")

    def labels(self, selector):
        return self.page.json(f"[...document.querySelectorAll({json.dumps(selector)})].map((b) => b.textContent)")

    def menu(self, title, item):
        self.press(".menu-btn", title)
        self.press(".menu-item", item)

    def test_from_one_experiment_to_another_and_back_to_the_beginning(self):
        page, harness = self.page, self.harness()
        page.load(harness.page_url)
        self.assertEqual(page.json("[window.fr5desk.snapshot.experiment, document.querySelectorAll('.question').length]"), ["e1", 5])
        self.assertTrue(page.json("[...document.querySelectorAll('.hdr-menus .menu-btn')].find((b) => b.textContent === '重新开始').disabled"))
        page.js("document.querySelectorAll('.question').forEach((q) => q.querySelector('.option').click())")
        page.js("document.querySelectorAll('.question').forEach((q, i) => document.querySelectorAll('.question')[i].querySelector('.option').click())")
        self.press(".panel-foot .btn", "提交答案")
        page.wait("!!document.querySelector('.option.is-right')")

        # Back to the first step while the first step is shown: the answers of before are gone from it.
        self.press(".menu-btn", "重新开始")
        self.assertEqual(self.labels(".modal-actions .btn"), ["取消", "重新开始"])
        self.press(".modal-actions .btn", "重新开始")
        page.wait("!window.fr5desk.snapshot.session && !document.querySelector('.modal')")
        self.assertEqual(page.json("[document.querySelectorAll('.option.is-on, .option.is-right').length, document.querySelector('.panel-foot .btn').disabled]"),
                         [0, True])

        harness.post("/api/e1/quiz", {"answers": QUIZZES["e1"]})
        self.menu("实验一", "实验二")
        page.wait("window.fr5desk.snapshot.experiment === 'e2'")
        harness.post("/api/e2/quiz", {"answers": QUIZZES["e2"]})
        page.wait("window.fr5desk.snapshot.begun.length === 2")
        self.press(".menu-btn", "实验二")
        self.assertEqual(self.labels(".menu-item"), ["实验一　静力学已开始", "实验二　运动学当前", "实验三　动力学"])
        self.press(".menu-item", "实验一")
        page.wait("window.fr5desk.snapshot.experiment === 'e1' && !!document.querySelector('.option.is-right')")
        self.press(".menu-btn", "重新开始")
        self.assertEqual(self.labels(".modal-actions .btn"), ["取消", "重做实验一", "换一组"])
        self.press(".modal-actions .btn", "重做实验一")
        page.wait("window.fr5desk.snapshot.begun.join() === 'e2' && window.fr5desk.snapshot.experiment === 'e1'")

    def test_the_offer_to_go_on(self):
        self.two_begun(self.harness())
        page, harness = self.page, self.harness()
        page.load(harness.page_url)
        page.wait("!document.querySelector('#resume-bar').hidden")
        self.assertIn("（实验一、实验二，", page.js("document.querySelector('#resume-bar').textContent"))
        page.js("document.querySelector('#resume-bar .icon-btn').click()")
        self.assertTrue(page.json("document.querySelector('#resume-bar').hidden"))
        self.menu("实验一", "实验三")
        page.wait("window.fr5desk.snapshot.experiment === 'e3'")
        self.assertTrue(page.json("document.querySelector('#resume-bar').hidden"))      # it was closed
        page.load(harness.page_url + "&again")
        page.js("location.reload()")
        page.wait("window.fr5desk?.ready && !document.querySelector('#resume-bar').hidden")
        self.press("#resume-bar .btn", "继续上次实验")
        page.wait("window.fr5desk.snapshot.experiment === 'e2' && window.fr5desk.snapshot.current_step === 'handcalc'")

    def test_the_password_is_asked_for(self):
        from fr5desk import password

        page, harness = self.page, self.harness()
        password.store(self.root / "teacher-password", SECRET)
        page.load(harness.page_url)
        self.menu("帮助", "教师维护")
        fill = "(() => {{ const i = document.querySelector('.modal input'); i.value = {}; i.dispatchEvent(new Event('input')); return i.type; }})()"
        self.assertEqual(page.js(fill.format(json.dumps("wrong one"))), "password")
        self.press(".modal-actions .btn", "进入")
        page.wait("!document.querySelector('.modal-error').hidden")
        self.assertEqual(page.js("document.querySelector('.modal-error').textContent"), "密码不对")
        page.js(fill.format(json.dumps(SECRET)))
        self.press(".modal-actions .btn", "进入")
        page.wait("window.fr5desk.snapshot.maintenance && document.querySelector('.mpage')?.textContent.includes('教师密码')")
        self.assertTrue(page.json("document.querySelector('.hdr-exp .menu-btn').disabled"))
        page.errors.clear()         # the browser reports the refused request


if __name__ == "__main__":
    unittest.main()
