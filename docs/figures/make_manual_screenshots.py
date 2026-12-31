"""Software screenshots for the three student manuals (docs/experiments/实验手册).

    env -u DISPLAY -u WAYLAND_DISPLAY QT_QPA_PLATFORM=offscreen python docs/figures/make_manual_screenshots.py [e1|e2|e3]

Runs the desk software on the virtual controller, walks the experiment and saves the parts of the
window each step of the manual talks about, cropped so that the text stays legible on an A4 page.

- Experiment 2, condition A (tests/_desk_harness.py): the virtual arm only provides the operation. The
  comparison and the results are made with J1 +15° in 2 s, because the measured data shown are a run of the
  real arm with that motion (work/verified/real_arm_20261219/accel_j1_cycloid_r4).
- Experiment 1 (tests/_statics_harness.py): the readings are those of a simulated sensor, and the
  manual says so; no real sensor has carried weights yet.
- Experiment 3 (tests/_dynamics_harness.py): likewise a simulated sensor and simulated sand on the arm; the
  simulation shown is the library of work/verified/sph_lib_v1 (its moving sand has to be there).

Needs the desktop software's environment (PySide6, aiohttp) and Pillow; writes docs/figures/manual/*.png.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from _desk_harness import DeskHarness  # noqa: E402
from _desk_qt import Page, app, pump  # noqa: E402
from _dynamics_harness import DynamicsHarness  # noqa: E402
from _statics_harness import StaticsHarness  # noqa: E402

OUT = HERE / "manual"
REAL_RUN = ROOT / "work" / "verified" / "real_arm_20261219" / "accel_j1_cycloid_r4"
REAL_RUN_CONDITION = {"preset": "A", "amplitudes_deg": [15], "duration_s": 2}
CSS_SIZE = (1366, 860)      # the compact layout: the largest text for the printed width
SCALE = 2                   # device pixels per CSS pixel
DPI = 250                   # printed size of a part of the window: its 14 px text at 8 pt
FULL_WIDTH_PX = 1500        # a whole window fills the page width, more pixels only add bytes
FRAME = (150, 150, 150)


class Camera:
    def __init__(self, page: Page, out: Path):
        self.page, self.out, self.height = page, out, 0
        self.window(CSS_SIZE[1])

    def window(self, height: int) -> None:
        if height != self.height:
            self.height = height
            self.page.view.resize(CSS_SIZE[0] * SCALE, height * SCALE)
            self.page.view.setZoomFactor(SCALE)
            pump(1.0)

    def shot(self, name: str, *selectors: str, window: int = CSS_SIZE[1]) -> None:
        """Save the smallest rectangle around the elements (the whole window without any).

        ``window`` is the height of the window: a low one leaves no gap between a short panel and its buttons.
        """
        from PIL import Image, ImageDraw

        self.window(window)
        pump(0.4)
        full = self.out / f".{name}.full.png"
        self.page.view.grab().save(str(full))
        with Image.open(full) as image:
            image = image.convert("RGB")
        full.unlink()
        if selectors:
            boxes = [self.page.json(f"(() => {{ const e = document.querySelector({json.dumps(selector)});"
                                    " if (!e) return null; const r = e.getBoundingClientRect();"
                                    " return [r.left, r.top, r.right, r.bottom]; })()") for selector in selectors]
            missing = [selector for selector, box in zip(selectors, boxes) if box is None]
            if missing:
                raise LookupError(f"{name}: no element {missing}")
            box = (*(max(min(b[side] for b in boxes), 0) for side in (0, 1)),
                   min(max(b[2] for b in boxes), CSS_SIZE[0]), min(max(b[3] for b in boxes), self.height))
            image = image.crop(tuple(round(value * SCALE) for value in box))
        if image.width > FULL_WIDTH_PX:
            image = image.resize((FULL_WIDTH_PX, round(image.height * FULL_WIDTH_PX / image.width)), Image.Resampling.LANCZOS)
        # A thin frame, so a white panel stands out from the paper.
        ImageDraw.Draw(image).rectangle((0, 0, image.width - 1, image.height - 1), outline=FRAME, width=2)
        if selectors and "#center" not in selectors:        # no 3D view: 256 colours are plenty
            image = image.quantize(256, dither=Image.Dither.NONE)
        path = self.out / f"{name}.png"
        image.save(path, dpi=(DPI, DPI), optimize=True)
        print(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path, image.size, f"{path.stat().st_size // 1024} kB")


def real_arm_table():
    """The stored real-arm run as the desk's measured table: joint angles, centres, local fits."""
    from fr5lab.data import KinematicsTable, filtered_kinematics
    from fr5lab.model import forward_kinematics

    with (REAL_RUN / "actual_state_20004.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    time_s = np.array([float(row["time_s"]) for row in rows])
    q_deg = np.array([[float(row[f"q{joint}_deg"]) for joint in range(1, 7)] for row in rows])
    centers = np.array([forward_kinematics(q).centers for q in q_deg])
    zeros = np.zeros_like(centers)
    return filtered_kinematics(KinematicsTable(time_s, q_deg, np.zeros_like(q_deg), centers, zeros, zeros))


def put_real_data(harness: DeskHarness) -> None:
    from fr5desk import kinematics
    from fr5lab.data import write_kinematics_csv

    session = harness.desk.session
    run = [run for run in session.real_runs() if run["outcome"] == "completed"][-1]
    table = real_arm_table()
    for name in (kinematics.MEASURED_CSV, kinematics.FILTERED_KINEMATICS_CSV):
        path = session.directory / run["dir"] / name
        if not path.exists():
            raise FileNotFoundError(path)
        write_kinematics_csv(path, table)


def open_step(page: Page, harness: DeskHarness, step: str) -> None:
    page.load(harness.page_url)
    page.wait(f"window.fr5desk.snapshot.current_step === {json.dumps(step)}")
    pump(1.5)


def statics(camera: Camera, work: Path) -> None:
    page, harness = camera.page, StaticsHarness(work)
    try:
        harness.walk("condition")
        open_step(page, harness, "condition")
        camera.shot("e1_condition", "#panel", window=700)
        page.unload()

        harness.walk_on("handcalc")
        open_step(page, harness, "handcalc")
        camera.shot("e1_handcalc", "#panel", window=700)
        page.unload()

        harness.walk_on("calibration")
        harness.to_pose()
        harness.take("calibration", until="force_7")
        state = harness.get("/api/state")["calibration"]
        harness.hang(next(step["loads"] for step in state["steps"] if step["key"] == state["next"]))
        open_step(page, harness, "calibration")
        page.wait("!!document.querySelector('.btn-read')")
        camera.shot("e1_calibration")
        page.unload()
    finally:
        harness.close()


def dynamics(camera: Camera, work: Path) -> None:
    page, harness = camera.page, DynamicsHarness(work)
    try:
        harness.walk("condition")
        harness.post("/api/e3/condition", {"cases": harness.pair})
        open_step(page, harness, "condition")
        camera.shot("e3_condition", "#panel", window=700)
        page.unload()

        harness.walk_on("handcalc")
        open_step(page, harness, "handcalc")
        camera.shot("e3_handcalc", "#panel", window=700)
        page.unload()

        harness.walk_on("simulation")
        harness._simulation()
        open_step(page, harness, "simulation")
        page.wait("!!document.querySelector('.vp-speed') && !!document.querySelector('.tl-range')")
        page.js("[...document.querySelectorAll('.vp-toggle')].find((item) => item.textContent === '剖开沙箱').click()")
        page.js("(() => { const range = document.querySelector('.tl-range'); range.value = String((Number(range.min) + Number(range.max)) / 2);"
                " range.dispatchEvent(new Event('input', { bubbles: true })); })()")
        pump(1.5)
        camera.shot("e3_simulation", "#center")
        page.unload()

        harness.walk_on("real")
        harness.to_start()
        harness.take()
        harness.sensor.hang((1000, (0, 0)))
        open_step(page, harness, "real")
        page.wait("!!document.querySelector('.btn-read')")
        pump(1.5)
        camera.shot("e3_check", window=740)
        page.unload()

        harness.take(weight=True)
        harness.post("/api/e3/levelled")
        harness.take()
        open_step(page, harness, "real")
        page.click(".read-move .arm-row .btn")
        page.wait("!document.querySelector('button.hold').disabled")
        camera.window(CSS_SIZE[1])
        page.press("button.hold")
        try:
            page.wait("parseInt(document.querySelector('.push-far b')?.textContent) >= 60", 40)
            camera.shot("e3_real_push")
            harness.wait_state(lambda state: not state["status"]["armed"] and not state["status"]["moving"], 40)
        finally:
            page.release("button.hold")
        page.unload()

        harness.take()
        harness.walk_on("compare")
        open_step(page, harness, "compare")
        page.wait("!!document.querySelector('.cmp-bottom canvas')")
        pump(1.5)
        camera.shot("e3_compare")
        page.unload()
    finally:
        harness.close()


def kinematics(camera: Camera, work: Path) -> None:
    page, harness = camera.page, DeskHarness(work)
    try:
        harness.walk("prepare", preset="A", students=("2026101", "2026102"))
        open_step(page, harness, "prepare")
        camera.shot("e2_window")
        page.click(".hdr-exp .menu-btn")
        camera.shot("e2_switch", ".hdr-exp", ".hdr-exp .menu-pop")
        page.unload()

        harness.walk_on("condition")
        harness.post("/api/e2/condition", {"preset": "A"})
        open_step(page, harness, "condition")
        camera.shot("e2_condition", "#panel", window=560)
        page.unload()

        harness.walk_on("handcalc")
        open_step(page, harness, "handcalc")
        camera.shot("e2_given", "#dock")
        camera.shot("e2_handcalc", "#panel", window=660)
        page.unload()

        harness.walk_on("theory")
        harness.post("/api/e2/theory")
        open_step(page, harness, "theory")
        page.click(".data-list tbody tr:nth-child(4)")
        camera.shot("e2_theory", "#center")
        page.unload()

        harness.walk_on("simulation")
        harness._simulation()
        open_step(page, harness, "simulation")
        camera.shot("e2_simulation", "#dock")
        page.unload()

        harness.walk_on("real")
        open_step(page, harness, "real")
        harness.post("/api/e2/real/prepare")
        pump(1.0)
        camera.shot("e2_real_ready", "#panel", window=700)
        harness.post("/api/e2/real/arm", {"phase": "start"})
        page.wait("!document.querySelector('button.hold').disabled")
        page.press("button.hold")
        harness.wait_state(lambda s: s["real"]["phase"] == "at_start", 20)
        page.release("button.hold")
        harness.post("/api/e2/real/arm", {"phase": "trajectory"})
        page.wait("!document.querySelector('button.hold').disabled")
        page.press("button.hold")
        pump(1.2)
        camera.shot("e2_real_running", "#panel", window=700)
        harness.wait_state(lambda s: any(r.get("outcome") == "completed" for r in s["real"]["runs"]), 20)
        page.release("button.hold")
        pump(1.0)
        page.unload()

        harness.post("/api/e2/condition", REAL_RUN_CONDITION)
        harness.walk_on("compare")
        put_real_data(harness)
        open_step(page, harness, "compare")
        page.wait("!!document.querySelector('.dtable-err')")
        pump(1.5)
        camera.shot("e2_compare")
        page.unload()

        harness.walk_on("report")
        open_step(page, harness, "report")
        camera.shot("e2_results")
        page.unload()
    finally:
        harness.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("only", nargs="?", choices=("e1", "e2", "e3"), help="one experiment only")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    app()
    with tempfile.TemporaryDirectory(prefix="fr5_manual_") as work:
        page = Page(*CSS_SIZE)
        try:
            camera = Camera(page, out)
            for key, walk in (("e1", statics), ("e2", kinematics), ("e3", dynamics)):
                if args.only in (None, key):
                    walk(camera, Path(work) / key)
        finally:
            page.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
