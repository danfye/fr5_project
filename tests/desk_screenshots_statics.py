"""Screenshots of experiment 1 in the desk software with the virtual force sensor (a tool, not a unit test).

    QT_QPA_PLATFORM=offscreen python tests/desk_screenshots_statics.py OUT_DIR [--only STEP[,STEP]]

Runs the backend in-process (tests/_statics_harness.py), takes the students' steps and grabs every page at the
sizes of tests/desk_screenshots.py; the calibration also half way and with the answers in, then the teacher's
calibration page. Writes OUT_DIR/<size>/<nn>_<name>.png and prints the page errors.
"""

import argparse
import json
import sys
from pathlib import Path

from _desk_qt import Page, app, pump
from _statics_harness import ORDER, StaticsHarness
from desk_screenshots import SIZES


class Grabber:
    def __init__(self, page: Page, out: Path, only: set):
        self.page, self.out, self.only = page, out, only

    def open(self, harness: StaticsHarness, step: str) -> None:
        self.page.load(harness.page_url)
        self.page.wait(f"window.fr5desk.snapshot.current_step === {json.dumps(step)}")
        pump(1.2)

    def to_pose(self, harness: StaticsHarness) -> None:
        """Connect the arm and move it to the pose of the next reading with the page's own buttons."""
        page = self.page
        if not harness.get("/api/state")["real"]["connected"]:
            page.click(".arm-link .btn")
            page.wait("window.fr5desk.snapshot.real.connected")
        if harness.get("/api/state")["status"]["sensor"]["at_pose"]:
            return
        page.click(".read-move .arm-row .btn")
        page.wait("!document.querySelector('button.hold').disabled")
        page.press("button.hold")
        try:
            harness.wait_state(lambda state: state["status"]["phase"] == "at_start", 30)
        finally:
            page.release("button.hold")
        page.wait("!!document.querySelector('.btn-read')")

    def wants(self, name: str) -> bool:
        return not self.only or name in self.only

    def grab(self, name: str, sizes=SIZES) -> None:
        for width, height in sizes:
            self.page.resize(width, height)
            path = self.out / f"{width}x{height}" / f"{name}.png"
            path.parent.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path)
        self.page.resize(*SIZES[0])


def teacher(shots: Grabber, harness: StaticsHarness) -> None:
    """The calibration page of the maintenance mode, from the calibration in use to the results of a new one."""
    page = shots.page
    harness.post("/api/maintenance/enter")
    page.load(harness.page_url)
    page.wait("document.querySelectorAll('.mnav-item').length === 4")
    page.js("[...document.querySelectorAll('.mnav-item')].find((item) => item.textContent === '传感器标定').click()")
    page.wait("!!document.querySelector('.dtable-pairs')")
    shots.grab("10_teacher", SIZES[1:])
    page.click(".arm-link .btn")
    page.wait("window.fr5desk.snapshot.real.connected")
    page.js("[...document.querySelectorAll('.page .btn-primary')].find((item) => item.textContent === '开始标定').click()")
    page.wait("!!document.querySelector('.modal-actions .btn-primary')")
    page.click(".modal-actions .btn-primary")
    page.wait("!!window.fr5desk.snapshot.procedure")
    while (key := harness.get("/api/state")["procedure"]["next"]) is not None:
        harness.sensor.hang(*([(1000, (0, 0))] if key == "weight" else []))
        if key == "P3":
            shots.grab("10_teacher_poses", SIZES[1:])
        shots.to_pose(harness)
        page.click(".btn-read")
        page.wait(f"!window.fr5desk.snapshot.busy && window.fr5desk.snapshot.procedure.next !== {json.dumps(key)}")
    harness.sensor.hang()
    pump(0.8)
    shots.grab("10_teacher_results", SIZES[1:])
    page.js("document.querySelector('.page').scrollTo(0, 1e6)")
    shots.grab("10_teacher_results_end", SIZES[1:])
    page.unload()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--only", default="", help="steps to grab, separated by commas")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    app()
    harness = StaticsHarness(args.out / "work")
    page = Page(*SIZES[0])
    shots = Grabber(page, args.out, set(filter(None, args.only.split(","))))
    seg = "document.querySelectorAll('.panel .seg-lg .seg')"
    try:
        harness.walk("prepare")
        for step in ORDER[:5]:
            harness.walk_on(step)
            if step == "simulation":
                harness._simulation()
            if not shots.wants(step):
                continue
            if step == "theory":
                harness.post("/api/e1/theory")
            shots.open(harness, step)
            shots.grab(f"{ORDER.index(step) + 1:02d}_{step}")
            if step == "condition":
                for i, name in ((1, "s2"), (2, "s4")):
                    page.js(f"{seg}[{i}].click()")
                    pump(0.6)
                    shots.grab(f"02_condition_{name}", SIZES[1:])
            if step == "theory":
                page.js("document.querySelectorAll('.dock .tab')[1].click()")
                pump(0.6)
                shots.grab("04_theory_centres", SIZES[1:])
            page.unload()
        harness.walk_on("calibration")
        if shots.wants("calibration"):
            shots.open(harness, "calibration")
            shots.grab("06_calibration_start", SIZES[1:])
            shots.to_pose(harness)
            shots.grab("06_calibration_zero")
            harness.take("calibration", until="force_3")
            pump(1.0)
            shots.grab("06_calibration_half")
            harness.take("calibration")
            pump(1.0)
            shots.grab("06_calibration_answers")
            harness.answer()
            pump(1.0)
            page.js("document.querySelector('.panel-body').scrollTo(0, 1e6)")
            shots.grab("06_calibration_done")
            page.unload()
        harness.walk_on("real")
        if shots.wants("real"):
            shots.open(harness, "real")
            shots.to_pose(harness)
            harness.take("measure", until="s2")
            pump(1.0)
            shots.grab("07_real")
            harness.take("measure")
            pump(1.0)
            shots.grab("07_real_done", SIZES[1:])
            page.unload()
        harness.walk_on("compare")
        if shots.wants("compare"):
            shots.open(harness, "compare")
            shots.grab("08_compare")
            page.js("[...document.querySelectorAll('.cmp-head .tab')].at(-1).click()")
            pump(0.6)
            shots.grab("08_compare_centres", SIZES[1:])
            page.unload()
        harness.walk_on("report")
        if shots.wants("report"):
            shots.open(harness, "report")
            shots.grab("09_results", SIZES[1:])
            page.unload()
        if shots.wants("teacher"):
            teacher(shots, harness)
    finally:
        print("\n".join(page.errors) or "no page errors")
        page.close()
        harness.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
