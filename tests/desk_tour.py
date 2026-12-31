"""Pictures of every page of the desktop software, to look at its appearance (a tool, not a unit test).

    env -u DISPLAY -u WAYLAND_DISPLAY QT_QPA_PLATFORM=offscreen python tests/desk_tour.py --out DIR [--size 1920x1080]
        [--only e2.real,e1.condition,x.moving]

One PNG for every step of the three experiments (e1.prepare …), for what appears now and then (x.…) and an
overview of all of them (overview.png). Works on a copy of the finished demonstration (tests/desk_finished.py).
"""

import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

from _desk_qt import Page, pump
from _dynamics_harness import DynamicsHarness
from desk_demo import STATION, finished
from fr5desk import config

THUMB = 640
SCROLL = "document.querySelectorAll('.panel-body, .page, .page-scroll').forEach((e) => { e.scrollTop = e.scrollHeight; })"


# Nothing on the page is still being read, and the page of the results is there.
LOADED = """(() => { const frame = document.querySelector('iframe.report-frame');
  return !document.body.innerText.includes('正在读取')
    && (!frame || (frame.contentDocument?.readyState === 'complete' && !!frame.contentDocument.body?.childElementCount)); })()"""


class Tour:
    def __init__(self, harness, page, out, only):
        self.harness, self.page, self.out, self.only, self.taken = harness, page, out, only, []

    def wants(self, name):
        return not self.only or name in self.only

    def shot(self, name):
        path = self.out / f"{name}.png"
        self.page.screenshot(path)
        self.taken.append(path)

    def steps(self):
        for experiment, keys in config.STEP_KEYS.items():
            wanted = [key for key in keys if self.wants(f"{experiment}.{key}")]
            if not wanted:
                continue
            self.harness.post("/api/experiment", {"experiment": experiment})
            for key in wanted:
                self.harness.post("/api/step", {"step": key})
                self.page.wait(f"window.fr5desk.snapshot.experiment === '{experiment}' && window.fr5desk.snapshot.current_step === '{key}'")
                pump(1.2)
                self.page.wait(LOADED)
                pump(0.3)
                self.shot(f"{experiment}.{key}")

    def extras(self):
        """What is only there now and then: menus, dialogs, a locked and a running experiment, the call for the stop."""
        page, post = self.page, self.harness.post
        if any(self.wants(name) for name in ("x.menu", "x.dialog", "x.toast", "x.moving", "x.stop")):
            post("/api/experiment", {"experiment": "e2"})
            post("/api/step", {"step": "real"})
            page.wait("window.fr5desk.snapshot.experiment === 'e2' && window.fr5desk.snapshot.current_step === 'real'")
            pump(1.0)
        if self.wants("x.menu"):
            page.js("document.querySelector('.menu-wrap .menu-btn').click()")
            self.shot("x.menu")
            page.js("document.querySelector('.menu-wrap .menu-btn').click()")
        if self.wants("x.dialog"):
            page.js("[...document.querySelectorAll('.hdr-menus .menu-btn')].find((b) => b.textContent.includes('重新开始')).click()")
            pump(0.4)
            self.shot("x.dialog")
            page.js("document.querySelector('.modal .btn').click()")
            pump(0.4)
        if self.wants("x.toast"):
            for level, text in (("ok", "已保存：实验数据.xlsx"), ("warn", "PDF 没有生成，请重新导出。"), ("error", "控制器没有回答")):
                self.harness.desk.push_soon("toast", {"level": level, "text": text})
            pump(0.3)
            self.shot("x.toast")
            page.js("document.querySelectorAll('#toasts button').forEach((b) => b.click())")
        if self.wants("x.moving") or self.wants("x.stop"):
            self.pretend()
        if self.wants("x.maintenance"):
            post("/api/maintenance/enter")
            page.wait("window.fr5desk.snapshot.maintenance")
            for index in range(int(page.js("document.querySelectorAll('.mnav button').length"))):
                page.js(f"document.querySelectorAll('.mnav button')[{index}].click()")
                pump(1.0)
                self.shot(f"x.maintenance{index + 1}")
            post("/api/maintenance/exit")
        if self.wants("x.new"):         # a group that has done nothing yet
            post("/api/session", {"all": True})
            post("/api/experiment", {"experiment": "e1"})
            page.wait("window.fr5desk.snapshot.session === null && window.fr5desk.snapshot.experiment === 'e1'")
            pump(1.2)
            self.shot("x.new")

    def pretend(self):
        """The arm in motion and a stop nobody has confirmed, as the page would be told; the arm itself does nothing."""
        desk, page = self.harness.desk, self.page
        status = desk.status()

        def tell(**changed):
            shown = {**status, **changed}
            desk.status = lambda: shown
            self.harness.post("/api/step", {"step": "real"}, expect=(200, 202, 400, 409))
            desk.push_soon("status", shown)
            pump(0.8)

        try:
            if self.wants("x.moving"):
                tell(moving=True, armed="trajectory", phase="running")
                self.shot("x.moving")
            if self.wants("x.stop"):
                tell(moving=False, stop={"alert": True, "can_confirm": True, "estop_first": False})
                page.wait("!!document.querySelector('.stop-alert')", 5)
                self.shot("x.stop")
        finally:
            del desk.status
        tell(**{})
        del desk.status


def overview(paths, target, columns=5):
    from PIL import Image, ImageDraw

    pictures = []
    for path in paths:
        with Image.open(path) as image:
            pictures.append((path.stem, image.convert("RGB").resize((THUMB, round(image.height * THUMB / image.width)), Image.Resampling.LANCZOS)))
    row = max(image.height for _, image in pictures) + 26
    sheet = Image.new("RGB", (columns * (THUMB + 10), math.ceil(len(pictures) / columns) * row), (90, 90, 90))
    draw = ImageDraw.Draw(sheet)
    for index, (name, image) in enumerate(pictures):
        x, y = (index % columns) * (THUMB + 10), index // columns * row
        draw.text((x + 6, y + 6), name, fill=(255, 255, 255))
        sheet.paste(image, (x, y + 22))
    sheet.save(target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--size", default="1920x1080", help="of the window")
    parser.add_argument("--only", default="", help="names of the pictures, with commas between them")
    parser.add_argument("--end", action="store_true", help="pages and panels scrolled to their end")
    args = parser.parse_args()
    os.environ[config.DEMO_ENV] = "1"
    args.out.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="fr5_desk_tour_") as folder:
        shutil.copytree(finished(), folder, dirs_exist_ok=True)
        harness = DynamicsHarness(Path(folder), station_toml=STATION, calibrated=False)
        page = Page(*(int(value) for value in args.size.lower().split("x")))
        try:
            harness.post("/api/session/resume")
            page.load(harness.page_url)
            pump(1.0)
            tour = Tour(harness, page, args.out, set(filter(None, args.only.split(","))))
            if args.end:
                shot = tour.shot
                tour.shot = lambda name: (page.js(SCROLL), pump(0.2), shot(name))
            tour.steps()
            tour.extras()
            for error in page.errors:
                print("console:", error)
        finally:
            page.close()
            harness.close()
    overview(tour.taken, args.out / "overview.png")
    print(json.dumps({"pictures": len(tour.taken), "seconds": round(time.monotonic() - began)}), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
