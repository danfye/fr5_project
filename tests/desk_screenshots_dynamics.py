"""Screenshots of experiment 3 in the desk software with the virtual arm, force sensor and sand (a tool, not a unit test).

    QT_QPA_PLATFORM=offscreen python tests/desk_screenshots_dynamics.py OUT_DIR [--only STEP[,STEP]]

Runs the backend in-process (tests/_dynamics_harness.py), takes the students' steps and grabs every page at the
sizes of tests/desk_screenshots.py; the push on the arm also half way. Writes OUT_DIR/<size>/<nn>_<name>.png and
prints the page errors.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from _desk_qt import Page, app, pump
from _dynamics_harness import ORDER, DynamicsHarness
from desk_screenshots import SIZES
from desk_screenshots_statics import Grabber


class Pushes(Grabber):
    """The page's own buttons for what the arm does in experiment 3."""

    def tab(self, name: str) -> None:
        self.page.js(f"[...document.querySelectorAll('.dock .tab')].find((item) => item.textContent.includes({json.dumps(name)}))?.click()")
        pump(0.8)

    def move(self, harness: DynamicsHarness, label: str, done, half=None) -> None:
        """Prepare the motion ``label``, hold the button until ``done(state)``; ``half`` runs under way."""
        page = self.page
        page.wait(f"[...document.querySelectorAll('.read-move .arm-row .btn')].some((item) => item.textContent.includes({json.dumps(label)}))")
        page.click(".read-move .arm-row .btn")
        page.wait("!document.querySelector('button.hold').disabled")
        page.press("button.hold")
        try:
            if half is not None:
                half()
            limit = time.monotonic() + 60
            while not done(harness.get("/api/state")):
                if time.monotonic() > limit:
                    raise TimeoutError(label)
                pump(0.2)
        finally:
            page.release("button.hold")
        pump(0.8)

    def read(self, harness: DynamicsHarness, weight=False) -> None:
        harness.sensor.hang(*([(1000, (0, 0))] if weight else []))
        self.page.wait("!!document.querySelector('.btn-read') && !document.querySelector('.btn-read').disabled")
        before = harness.stage()
        self.page.click(".btn-read")
        deadline = time.monotonic() + 20
        while harness.stage() == before and time.monotonic() < deadline:
            pump(0.2)
        harness.sensor.hang()
        pump(0.8)


def arm(shots: Pushes, harness: DynamicsHarness) -> None:
    """The first push with every button of the page, then the rest without the arm."""
    page = shots.page
    shots.open(harness, "real")
    shots.grab("06_real_start", SIZES[1:])
    page.click(".arm-link .btn")
    page.wait("window.fr5desk.snapshot.real.connected")
    shots.move(harness, "移到起点", lambda state: state["status"]["sensor"]["at_start"] and not state["status"]["armed"])
    shots.read(harness)
    shots.grab("06_real_weight", SIZES[1:])
    shots.read(harness, weight=True)
    shots.grab("06_real_check", SIZES[1:])
    page.click(".read-extra .btn")
    pump(0.6)
    shots.read(harness)

    def half():
        page.wait("document.querySelector('.push-far b')?.textContent.startsWith('5')", 60)
        page.screenshot(shots.out / "{}x{}".format(*SIZES[1]) / "06_real_push.png")       # another size would let go of the button

    page.resize(*SIZES[1])
    shots.move(harness, "推沙", lambda state: not state["status"]["armed"] and not state["status"]["moving"], half)
    shots.grab("06_real_after", SIZES[1:])
    shots.read(harness)
    harness.fill(until=lambda state: state["measure"]["active"] == harness.pair[1])
    pump(1.0)
    shots.grab("06_real_second", SIZES[1:])
    harness.fill()
    pump(1.0)
    shots.grab("06_real_done")
    page.unload()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--only", default="", help="steps to grab, separated by commas")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    app()
    harness = DynamicsHarness(args.out / "work")
    page = Page(*SIZES[0])
    shots = Pushes(page, args.out, set(filter(None, args.only.split(","))))
    try:
        harness.walk("prepare")
        for step in ORDER[:5]:
            harness.walk_on(step)
            if not shots.wants(step):
                continue
            if step in ("theory", "simulation"):
                harness.post(f"/api/e3/{step}")
                harness.wait_state(lambda state: not state["busy"], 60)
            shots.open(harness, step)
            pump(2.0 if step == "simulation" else 0.0)
            shots.grab(f"{ORDER.index(step) + 1:02d}_{step}")
            if step == "condition":
                page.js("document.querySelectorAll('.panel .pick-rows')[1].querySelectorAll('.seg')[2].click()")
                pump(0.6)
                shots.grab("02_condition_speed", SIZES[1:])
            if step in ("prepare", "handcalc"):
                shots.tab("楔体" if step == "prepare" else "示意图")
                shots.grab(f"{ORDER.index(step) + 1:02d}_{step}_sketch", SIZES[1:])
            if step == "theory":
                for tab, name in (("楔体", "wedges"), ("8 个工况", "all")):
                    shots.tab(tab)
                    shots.grab(f"04_theory_{name}", SIZES[1:])
            if step == "simulation":
                page.js("(() => { const range = document.querySelector('.timeline input, .tl-range'); range.value = range.max / 2; range.dispatchEvent(new Event('input')); })()")
                pump(1.0)
                shots.grab("05_simulation_half", SIZES[1:])
                page.js("[...document.querySelectorAll('.viewport button')].find((item) => item.textContent.includes('剖开') || (item.title || '').includes('剖开')).click()")
                pump(1.0)
                shots.grab("05_simulation_cut", SIZES[1:])
            page.unload()
        harness.walk_on("real")
        if shots.wants("real"):
            arm(shots, harness)
        harness.walk_on("compare")
        if shots.wants("compare"):
            shots.open(harness, "compare")
            shots.grab("07_compare")
            page.js("[...document.querySelectorAll('.cmp-head .tab')].at(-1).click()")
            pump(0.6)
            shots.grab("07_compare_class", SIZES[1:])
            page.unload()
        harness.walk_on("report")
        if shots.wants("report"):
            shots.open(harness, "report")
            page.wait("document.querySelector('.report-frame')?.contentDocument?.images.length > 0", 60)
            pump(1.0)
            shots.grab("08_results", SIZES[1:])
            page.unload()
    finally:
        print("\n".join(page.errors) or "no page errors")
        page.close()
        harness.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
