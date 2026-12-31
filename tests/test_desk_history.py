"""历史数据 of the maintenance mode: what is listed, what goes into a zip, and that a deletion takes exactly what was chosen.

The page itself is used offscreen with the mouse; those tests are skipped without PySide6, aiohttp or the vendor SDK.
"""

import csv
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from unittest import mock

from _support import REPO_ROOT
from _virtual_controller import RobotStatePkg

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

from fr5desk import history
from fr5desk.records import Session

BASE = "/api/maintenance/history"
SERVED = RobotStatePkg is not None and importlib.util.find_spec("aiohttp") is not None
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def record(root, day, clock, experiment="e2", students=("2026101",), step=None, results=(), pdf=True):
    """A session as the software leaves it, begun on that day; ``results`` are the names of its exports."""
    made = Session.create(root, station_id="03", station_sha256=None, students=list(students), experiment=experiment, commit="test")
    folder = root / day / f"{clock}_03_{experiment}"
    folder.parent.mkdir(exist_ok=True)
    made.directory.rename(folder)
    if not any(made.directory.parent.iterdir()):
        made.directory.parent.rmdir()
    session = Session.load(folder)
    session.data["started_at"] = f"{day[:4]}-{day[4:6]}-{day[6:]}T{clock[:2]}:{clock[2:4]}:{clock[4:]}"
    session.set_condition("cond", {"preset": "A"})
    (session.condition_dir() / "data.csv").write_text("1,2,3\n", encoding="utf-8")
    if step:
        session.enter_step(step)
    (folder / "report").mkdir()
    for number, name in enumerate(results):
        (folder / "report" / f"{name}.html").write_text(f"<html><body><p>{name}</p></body></html>", encoding="utf-8")
        os.utime(folder / "report" / f"{name}.html", (number, number))
        if pdf:
            (folder / "report" / f"{name}.pdf").write_bytes(b"%PDF")
            (folder / "report" / f"{name}.xlsx").write_bytes(b"PK")
    if results:
        session.update_progress(report={"base_name": results[-1]})
    session.save()
    return session


class HistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="fr5desk_history_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "sessions"
        self.zips = Path(tmp.name) / ".export"
        self.old = record(self.root, "20261227", "090000", results=("实验二_A_1", "实验二_A_2"))
        self.new = record(self.root, "20261228", "101500", "e1", ("2026102", "2026103"), step="handcalc")

    def names(self, path):
        with zipfile.ZipFile(path) as archive:
            return archive.namelist()

    def tree(self):
        return sorted(path.relative_to(self.root.parent).as_posix() for path in self.root.parent.rglob("*") if path.is_file())

    def test_the_list(self):
        found = history.overview(self.root)
        self.assertGreater(found["free_bytes"], 0)
        new, old = found["sessions"]
        self.assertEqual((new["started"], new["experiment"], new["students"], new["state"], new["results"]),
                         ("2026-12-28 10:15", "e1", ["2026102", "2026103"], "做到「手算录入」", []))
        self.assertEqual((old["state"], old["results"]), ("已导出结果", ["实验二_A_2.html"]))     # the later export only
        self.assertEqual(old["bytes"], sum(p.stat().st_size for p in self.old.directory.rglob("*") if p.is_file()))
        self.assertEqual(history.overview(self.root.parent / "none" / "sessions")["sessions"], [])

    def test_the_last_results_stay_when_something_changed_after_the_export(self):
        self.old.update_progress(report=None)
        self.assertEqual(history.overview(self.root)["sessions"][1]["results"], ["实验二_A_2.html"])

    def test_a_record_that_cannot_be_read_is_listed_and_can_be_taken_away(self):
        for broken in ("{", json.dumps({**self.new.data, "progress": {"cond": 3}}), json.dumps({**self.new.data, "events": [1]})):
            (self.new.directory / "session.json").write_text(broken, encoding="utf-8")
            new = history.overview(self.root)["sessions"][0]
            self.assertEqual((new["started"], new["experiment"], new["state"]), ("2026-12-28 10:15", None, "记录读不出来"))
            self.assertIn(f"{self.new.id}/session.json", self.names(history.pack(self.root, [self.new.id], "data", self.zips)))

    def test_a_zip_of_results_and_one_of_everything(self):
        both = [self.old.id, self.new.id]
        results = history.pack(self.root, both, "results", self.zips)
        self.assertEqual(self.names(results), ["20261227/实验二_A_2.pdf", "20261227/实验二_A_2.xlsx"])
        data = history.pack(self.root, both, "data", self.zips)
        self.assertEqual(sorted(self.zips.iterdir()), [data])           # the one before is gone
        names = self.names(data)
        for session in (self.old, self.new):
            for path in session.directory.rglob("*"):
                if path.is_file():
                    self.assertIn(f"{session.id}/{path.relative_to(session.directory).as_posix()}", names)
        with zipfile.ZipFile(data) as archive:
            rows = list(csv.reader(io.StringIO(archive.read("清单.csv").decode("utf-8-sig"))))
        self.assertEqual(rows[1:], [["2026-12-28 10:15", "实验一", "2026102、2026103", "做到「手算录入」", self.new.id],
                                    ["2026-12-27 09:00", "实验二", "2026101", "已导出结果", self.old.id]])
        for name in ("实验结果_张老师.zip", "成绩.xlsx"):               # somebody saved something there
            (self.zips / name).write_bytes(b"x")
        history.clear(self.zips)
        self.assertEqual(sorted(path.name for path in self.zips.iterdir()), ["实验结果_张老师.zip", "成绩.xlsx"])
        history.pack(self.root, both, "results", self.zips)
        for path in self.zips.iterdir():
            path.unlink()
        history.clear(self.zips)
        self.assertFalse(self.zips.exists())

    def test_a_link_is_not_followed(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("x", encoding="utf-8")
        (self.old.directory / "file.txt").symlink_to(outside / "secret.txt")
        (self.old.directory / "folder").symlink_to(outside, target_is_directory=True)
        names = self.names(history.pack(self.root, [self.old.id], "data", self.zips))
        self.assertIn(f"{self.old.id}/session.json", names)
        self.assertFalse([name for name in names if "file.txt" in name or "folder" in name or "secret" in name])
        history.delete(self.root, [self.old.id])
        self.assertTrue((outside / "secret.txt").is_file())

    @unittest.skipIf(os.geteuid() == 0, "root reads everything")
    def test_a_folder_that_cannot_be_read_is_not_passed_over(self):
        for mode in (0o000, 0o444):
            locked = self.old.condition_dir()
            locked.chmod(mode)
            try:
                new, old = history.overview(self.root)["sessions"]
                self.assertEqual((new["state"], old["state"], old["bytes"]), ("做到「手算录入」", "记录读不出来", 0))
                with self.assertRaises(OSError):
                    history.pack(self.root, [self.old.id], "data", self.zips)
            finally:
                locked.chmod(0o755)

    def test_the_sessions_on_another_disk(self):
        real = self.root.parent / "disk" / "sessions"
        real.parent.mkdir()
        self.root.rename(real)
        self.root.symlink_to(real, target_is_directory=True)
        moved = []
        rename = Path.rename
        with mock.patch.object(Path, "rename", lambda path, target: (moved.append(Path(target)), rename(path, target))[1]):
            self.assertEqual(history.delete(self.root, [self.old.id]), 1)
        self.assertEqual(moved[0].parent, real.parent / ".deleted")
        self.assertEqual(list(history.folders(self.root)), [self.new.id])

    def test_results_without_pdf_go_as_html(self):
        session = record(self.root, "20261229", "080000", results=("实验二_B_3",), pdf=False)
        self.assertEqual(self.names(history.pack(self.root, [session.id], "results", self.zips)), ["20261229/实验二_B_3.html"])

    def test_what_cannot_be_packed(self):
        for keys, what, text in (([], "data", "请先选择"), (["20261227/none"], "data", "不在了"), ([self.new.id], "results", "还没有导出过结果"),
                                 ([self.new.id], "other", "只能导出")):
            with self.assertRaisesRegex(ValueError, text):
                history.pack(self.root, keys, what, self.zips)
        with mock.patch.object(history, "SPARE_BYTES", 1 << 62), self.assertRaisesRegex(ValueError, "磁盘空间不够"):
            history.pack(self.root, [self.new.id], "data", self.zips)

    def test_a_deletion_takes_what_was_chosen_and_nothing_else(self):
        beside = record(self.root, "20261227", "110000")
        (self.root.parent / "layout.json").write_text("{}", encoding="utf-8")
        kept = [name for name in self.tree() if not name.startswith(f"sessions/{self.old.id}/")]
        self.assertEqual(history.delete(self.root, [self.old.id]), 1)
        self.assertEqual(self.tree(), kept)
        self.assertEqual(list(history.folders(self.root)), [self.new.id, beside.id])
        self.assertEqual(history.delete(self.root, [beside.id, self.new.id]), 2)
        self.assertEqual(list(self.root.iterdir()), [])                 # the empty days went too
        self.assertFalse((self.root.parent / ".deleted").exists())

    def test_nothing_outside_the_list_can_be_named(self):
        outside = self.root.parent / "20261201" / "kept"
        outside.mkdir(parents=True)
        (outside / "session.json").write_text("{}", encoding="utf-8")
        (self.root / "20261226").symlink_to(outside.parent, target_is_directory=True)
        (self.root / "20261227" / "linked").symlink_to(outside, target_is_directory=True)
        before = self.tree()
        for key in ("20261226/kept", "20261227/linked", "../20261201/kept", "20261227", "20261227/", "", ".", str(outside),
                    f"{self.old.id}/conditions", f"20261228/../{self.old.id}"):
            for action in (lambda: history.delete(self.root, [self.old.id, key]), lambda: history.pack(self.root, [key], "data", self.zips)):
                with self.assertRaises(ValueError, msg=key):
                    action()
            self.assertIsNone(history.result(self.root, key, "session.json"))
        self.assertEqual(self.tree(), before)
        self.assertIsNone(history.result(self.root, self.old.id, "../session.json"))
        self.assertIsNone(history.result(self.root, self.old.id, "实验二_A_1.html"))

    def test_a_deletion_that_fails_leaves_no_half_session(self):
        with mock.patch.object(history.shutil, "rmtree", side_effect=OSError("busy")), self.assertRaises(OSError):
            history.delete(self.root, [self.old.id])
        self.assertEqual(list(history.folders(self.root)), [self.new.id])
        again = record(self.root, "20261227", "090000")                 # the same name once more
        history.delete(self.root, [again.id])
        self.assertFalse((self.root.parent / ".deleted").exists())       # with what was left over

    def test_what_was_left_over_does_not_spoil_the_next_deletion(self):
        stuck = self.root.parent / ".deleted" / "20261201_stuck"
        stuck.mkdir(parents=True)
        remove = history.shutil.rmtree

        def rmtree(path):
            if Path(path).name.endswith("stuck") or Path(path) == stuck.parent:
                raise OSError("busy")
            remove(path)

        with mock.patch.object(history.shutil, "rmtree", rmtree):
            self.assertEqual(history.delete(self.root, [self.old.id, self.new.id]), 2)
        self.assertEqual(list(stuck.parent.iterdir()), [stuck])


@unittest.skipUnless(SERVED, "needs aiohttp and the vendor SDK (fr5-local)")
class HistoryRoutesTest(unittest.TestCase):
    def setUp(self):
        from _desk_harness import DeskHarness

        tmp = tempfile.TemporaryDirectory(prefix="fr5desk_history_")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old = record(self.root / "sessions", "20261227", "090000", results=("实验二_A_1",))
        self.new = record(self.root / "sessions", "20261228", "101500", "e1", ("2026102",), step="handcalc")
        self.new.data["quiz"] = {"passed": True}
        self.new.save()
        (self.root / ".export").mkdir()
        (self.root / ".export" / "实验数据_20261227_100000.zip").write_bytes(b"PK")
        self.harness = DeskHarness(self.root)
        self.addCleanup(self.harness.close)

    def refused(self, path, body=None):
        return self.harness.post(path, body, expect=(400, 403, 409))["error"]

    def fetch(self, path):
        with urllib.request.urlopen(self.harness.base + urllib.request.quote(path), timeout=30) as response:
            return response.read()

    def status(self, path):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.fetch(path)
        caught.exception.close()
        return caught.exception.code

    def test_the_teacher_exports_and_deletes(self):
        harness = self.harness
        self.assertFalse((self.root / ".export").exists())              # of a run that ended before it was saved
        self.assertEqual(self.status(BASE), 400)                        # students do not see the others
        self.assertEqual(self.status(f"{BASE}/results/{self.old.id}/实验二_A_1.html"), 400)
        for action in ("pack", "delete"):
            self.assertIn("请先进入教师维护", self.refused(f"{BASE}/{action}", {"sessions": [self.old.id], "what": "data"}))
        self.assertEqual([item.id for item in harness.desk.last_visit], [self.new.id])          # it could be gone on with

        harness.post("/api/maintenance/enter")
        self.assertEqual([item["id"] for item in harness.get(BASE)["sessions"]], [self.new.id, self.old.id])
        self.assertIn("实验二_A_1", self.fetch(f"{BASE}/results/{self.old.id}/实验二_A_1.html").decode())
        self.assertEqual(self.status(f"{BASE}/results/{self.old.id}/session.json"), 404)
        made = harness.post(f"{BASE}/pack", {"sessions": [self.old.id], "what": "results"})
        with zipfile.ZipFile(io.BytesIO(self.fetch(made["url"]))) as archive:
            self.assertEqual(archive.namelist(), ["20261227/实验二_A_1.pdf", "20261227/实验二_A_1.xlsx"])
        self.assertEqual(self.status(f"{BASE}/zip/..%2Fsession.json"), 404)

        self.assertIn("不在了", self.refused(f"{BASE}/delete", {"sessions": [self.new.id, "20261228/none"]}))
        self.assertTrue(harness.desk.last_visit)                        # nothing was deleted
        left = harness.post(f"{BASE}/delete", {"sessions": [self.new.id]})
        self.assertEqual([item["id"] for item in left["sessions"]], [self.old.id])
        self.assertEqual(harness.desk.last_visit, [])
        self.assertFalse(self.new.directory.exists())
        with mock.patch.object(history.zipfile, "ZipFile", side_effect=OSError("full")):
            self.assertIn("请检查磁盘", self.refused(f"{BASE}/pack", {"sessions": [self.old.id], "what": "data"}))
        self.assertIsNone(harness.get("/api/state")["busy"])
        made = harness.post(f"{BASE}/pack", {"sessions": [self.old.id], "what": "data"})
        harness.desk.busy = "导出实验记录"
        self.assertIn("正在导出实验记录", self.refused("/api/maintenance/exit"))
        harness.desk.busy = None
        self.assertEqual(self.fetch(made["url"])[:2], b"PK")            # still there to be saved
        harness.post("/api/maintenance/exit")
        self.assertFalse((self.root / ".export").exists())
        (self.root / ".export").mkdir()
        (self.root / ".export" / made["name"]).write_bytes(b"PK")       # had it been left there
        self.assertEqual(self.status(made["url"]), 400)

    def test_a_disk_that_fails_does_not_keep_the_software_from_starting_or_leaving(self):
        from _desk_harness import DeskHarness

        with mock.patch.object(history, "clear", side_effect=OSError("read-only")), self.assertLogs("fr5desk.api_history", "ERROR"):
            other = DeskHarness(self.root / "other")
            self.addCleanup(other.close)
            other.post("/api/maintenance/enter")
            self.assertFalse(other.post("/api/maintenance/exit")["maintenance"])

    def test_the_open_sessions_stay(self):
        """Those of all three experiments, not only of the one on the page."""
        harness = self.harness
        harness.walk("condition")
        here = harness.desk.session
        harness.post("/api/experiment", {"experiment": "e1"})
        harness.post("/api/maintenance/enter")
        self.assertEqual(harness.get(BASE)["open"], [here.id])
        self.assertIn("正在做的实验", self.refused(f"{BASE}/delete", {"sessions": [self.old.id, here.id]}))
        self.assertTrue(here.directory.is_dir() and self.old.directory.is_dir())


@unittest.skipUnless(SERVED and importlib.util.find_spec("PySide6"), "needs PySide6, aiohttp and the vendor SDK (fr5-local)")
class HistoryPageTest(unittest.TestCase):
    def test_choose_look_save_delete(self):
        import test_desk_statics_page as pages
        from PySide6.QtCore import Qt

        case = pages.PageCase()
        case.setUp()
        self.addCleanup(case.doCleanups)
        harness, page = case.harness, case.page
        sessions = harness.root / "sessions"
        old = record(sessions, "20261227", "090000", results=("实验二_A_1",))
        for number in range(3):
            record(sessions, "20261228", f"10150{number}", "e1", (f"202610{number}",), step="handcalc")
        harness.post("/api/maintenance/enter")
        page.load(harness.page_url)
        case.click("历史数据")
        rows = "document.querySelectorAll('.dtable-history tbody tr').length"
        page.wait(f"{rows} === 4")
        self.assertIn("共 4 次实验", case.text(".mpage-head"))

        case.click("实验二")
        page.wait(f"{rows} === 1")
        case.click("查看")
        page.wait("document.querySelector('.mreport')?.contentDocument?.body?.textContent.includes('实验二_A_1')")
        case.click("返回")
        page.wait(f"{rows} === 1")
        page.click(".dtable-history tbody .pick")
        page.wait("document.querySelector('.mpage-actions').textContent.includes('已选 1 次')")
        saved = []
        page.profile.downloadRequested.connect(lambda download: (saved.append(download.downloadFileName()), download.cancel()))
        case.click("导出实验结果")
        for _ in range(50):
            if saved:
                break
            pages.pump(0.1)
        self.assertRegex("".join(saved), r"^实验结果_\d{8}_\d{6}\.zip$")

        case.click("全部")                                    # the one chosen before stays chosen
        page.wait(f"{rows} === 4")
        case.type(".mfilter input", "2026101")
        page.wait(f"{rows} === 2")                              # one of each experiment
        page.click(".dtable-history thead .pick")
        page.wait("document.querySelector('.mpage-actions').textContent.includes('已选 2 次')")
        case.type(".mfilter input", "2026102")
        page.wait("!document.querySelector('.mpage-actions').textContent.includes('已选')")    # not to be seen, not deleted
        page.click(".dtable-history tbody .pick")
        case.click("删除")
        self.assertIn("删除 1 次实验", case.text(".modal"))
        self.assertIn("2026102", case.text(".modal"))
        page.wait("document.activeElement.closest('.modal') !== null")
        page.key(Qt.Key_Return)                               # in haste: nothing is deleted
        page.wait("!document.querySelector('.modal')")
        self.assertEqual(len(harness.get(BASE)["sessions"]), 4)
        case.click("删除")
        case.click("删除", last=True)
        page.wait("!document.querySelector('.modal') && document.querySelector('.mpage-head').textContent.includes('共 3 次实验')")
        left = [tuple(item["students"]) for item in harness.get(BASE)["sessions"]]
        self.assertEqual(sorted(left), [("2026100",), ("2026101",), ("2026101",)])
        self.assertTrue(old.directory.is_dir())
        case.tearDown()


if __name__ == "__main__":
    unittest.main()
