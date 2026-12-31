"""Screenshots of the desk pages with real data, for visual QA and the docs (a tool, not a unit test).

    QT_QPA_PLATFORM=offscreen python tests/desk_screenshots.py OUT_DIR [--preset A|B|C]

Runs the backend in-process on the virtual controller (tests/_desk_harness.py), walks experiment 2
and grabs every step at 3840×2160, 1920×1080 and 1366×768 (⑥ 实验测量 also while the trajectory runs under a held
run button), then exports the results and prints them to PDF the way the shell does. Writes
OUT_DIR/<size>/<nn>_<step>.png, the exported files and OUT_DIR/manifest.json.
"""

import argparse
import json
import shutil
import sys
from pathlib import Path

from _desk_harness import DeskHarness
from _desk_qt import Page, app, pump

SIZES = ((3840, 2160), (1920, 1080), (1366, 768))


def grab_sizes(page: Page, out: Path, name: str, manifest: dict) -> None:
    for width, height in SIZES:
        page.resize(width, height)
        path = out / f"{width}x{height}" / f"{name}.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path)
        manifest["screenshots"].append(str(path.relative_to(out)))
    page.resize(*SIZES[0])


def open_step(page: Page, harness: DeskHarness, step: str) -> None:
    page.load(harness.page_url)
    page.wait(f"window.fr5desk.snapshot.current_step === {json.dumps(step)}")
    pump(1.5)       # meshes, charts and transitions settle


def start_trajectory(page: Page, harness: DeskHarness) -> None:
    """To the start and on into the trajectory, with the run button of the page held."""
    for phase in ("start", "trajectory"):
        harness.post("/api/e2/real/arm", {"phase": phase})
        page.wait("!document.querySelector('button.hold').disabled")
        page.press("button.hold")
        if phase == "start":
            harness.wait_state(lambda s: s["real"]["phase"] == "at_start", 20)
            page.release("button.hold")


def print_pdf(page: Page, url: str, path: Path) -> bool:
    from PySide6.QtCore import QEventLoop, QUrl
    from PySide6.QtWebEngineCore import QWebEnginePage
    from fr5desk.shell import report_page_layout

    printer = QWebEnginePage(page.profile)
    loop, result = QEventLoop(), {}
    layout = report_page_layout()
    printer.loadFinished.connect(lambda ok: printer.printToPdf(str(path), layout) if ok else loop.quit())
    printer.pdfPrintingFinished.connect(lambda out, ok: (result.update(ok=ok), loop.quit()))
    printer.load(QUrl(url))
    loop.exec()
    printer.deleteLater()
    return bool(result.get("ok"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--preset", default="B", choices=("A", "B", "C"))
    args = parser.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    app()
    harness = DeskHarness(out / "work")
    page = Page(*SIZES[0])
    manifest = {"preset": args.preset, "screenshots": []}
    try:
        harness.walk("prepare", preset=args.preset)
        open_step(page, harness, "prepare")
        grab_sizes(page, out, "01_prepare", manifest)
        page.unload()

        harness.walk_on("condition")
        harness.post("/api/e2/condition", {"preset": args.preset})
        open_step(page, harness, "condition")
        grab_sizes(page, out, "02_condition", manifest)
        page.unload()

        harness.walk_on("handcalc")
        open_step(page, harness, "handcalc")
        grab_sizes(page, out, "03_handcalc", manifest)
        page.unload()

        harness.walk_on("theory")
        harness.post("/api/e2/theory")
        open_step(page, harness, "theory")
        grab_sizes(page, out, "04_theory", manifest)
        page.unload()

        harness.walk_on("simulation")
        harness._simulation()
        open_step(page, harness, "simulation")
        grab_sizes(page, out, "05_simulation", manifest)
        page.unload()

        harness.walk_on("real")
        open_step(page, harness, "real")
        harness.post("/api/e2/real/prepare")
        # Taking a picture holds up the virtual arm, which is in this process, and dents the curve: the run in the
        # picture is let go before its end and another one, in a small window, is measured.
        start_trajectory(page, harness)
        pump(1.4)
        path = out / f"{SIZES[0][0]}x{SIZES[0][1]}" / "06_real_running.png"
        page.screenshot(path)
        manifest["screenshots"].append(str(path.relative_to(out)))
        page.release("button.hold")
        harness.wait_state(lambda s: any(r.get("outcome") == "interrupted" for r in s["real"]["runs"]), 20)
        page.resize(*SIZES[-1])
        pump(1.0)
        start_trajectory(page, harness)
        harness.wait_state(lambda s: any(r.get("outcome") == "completed" for r in s["real"]["runs"]), 20)
        page.release("button.hold")
        pump(1.0)
        grab_sizes(page, out, "06_real_done", manifest)

        # On from the page itself, as a student with one run does: the step opens with that run compared.
        page.js("document.querySelector('.next-row button').click()")
        page.wait("window.fr5desk.snapshot.current_step === 'compare' && !!document.querySelector('.dtable-err')")
        pump(1.5)
        grab_sizes(page, out, "07_compare", manifest)
        page.unload()

        harness.walk_on("report")
        open_step(page, harness, "report")
        grab_sizes(page, out, "08_results", manifest)

        state = harness.walk_on("end")
        report = state["report"]
        pdf = out / "results.pdf"
        manifest["pdf"] = print_pdf(page, harness.base + report["files"]["html"], pdf)
        for kind in ("html", "xlsx", "zip"):
            source = harness.desk.session.directory / report["files"][kind].removeprefix("/files/")
            shutil.copy2(source, out / source.name)
        manifest["session"] = str(harness.desk.session.directory)
        manifest["steps"] = [(item["key"], item["state"], item["done"]) for item in state["steps"]]
    finally:
        (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        page.close()
        harness.close()
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
