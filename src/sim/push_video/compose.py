#!/usr/bin/env python3
"""Put the rendered views of one push and its resistance curve into one video (needs ffmpeg).

    python3 src/sim/push_video/compose.py --run <run folder> --scene scene.json --case d50_a90_v30 \
        --section png_section --arm png_arm --out push_d50_a90.mp4

--section and --arm are folders of render.py (views ``section`` and ``overview``). Without them
(--plain <folder>) the pictures of that one folder become a video as they are.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from PIL import Image  # noqa: E402

from fr5lab.experiments.dynamics import sph_result  # noqa: E402
from fr5lab.experiments.dynamics.compare import compare, stroke_curves  # noqa: E402
from fr5lab.experiments.dynamics.presets import CASES  # noqa: E402
from fr5lab.plotting import style  # noqa: E402

SIZE = (1920, 1080)
SECTION, ARM = (30, 84, 1152, 560), (1206, 84, 684, 966)          # left, top, width, height
# As in render.py.
SPEED = LinearSegmentedColormap.from_list("speed", [(0.0, (0.62, 0.60, 0.55)), (0.15, (0.93, 0.76, 0.36)),
                                                    (0.45, (0.87, 0.33, 0.10)), (1.0, (0.36, 0.02, 0.05))])
FRAME_RATE, SLOWER, HOLD_S = 25, 2, 1.5


def encode(size, out: Path, interval_s: float):
    """ffmpeg reading raw pictures, one every interval_s of simulated time, shown SLOWER times slower."""
    rate = 1.0 / (interval_s * SLOWER)
    command = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % size,
               "-r", f"{rate:.6f}", "-i", "-", "-vf", f"tpad=stop_mode=clone:stop_duration={HOLD_S}",
               "-r", str(FRAME_RATE), "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(out)]
    return subprocess.Popen(command, stdin=subprocess.PIPE)


def pictures(folder: Path, count: int):
    files = [folder / f"{index:04d}.png" for index in range(count)]
    missing = [file.name for file in files if not file.is_file()]
    if missing:
        raise SystemExit(f"{folder}: {len(missing)} pictures missing, first {missing[0]}")
    return files


class Page:
    """Everything but the two rendered pictures: title, colour bar and the growing curve."""

    def __init__(self, case, run: Path):
        curves = stroke_curves(compare(run, case))["horizontal"]
        self.stroke, self.simulated = curves.stroke_mm, curves.simulation
        self.figure = plt.figure(figsize=(SIZE[0] / 100, SIZE[1] / 100), dpi=100, facecolor="white")
        self.figure.text(30 / SIZE[0], 1 - 44 / SIZE[1], f"推板推沙仿真　深度 {1e3 * case.depth:.0f} mm，倾角 {case.rake_deg:.0f}°，"
                         f"推进速度 {1e3 * case.speed:.0f} mm/s（放慢 {SLOWER} 倍播放）", fontsize=21, va="center")
        self.distance = self.figure.text(1 - 30 / SIZE[0], 1 - 44 / SIZE[1], "", fontsize=21, va="center", ha="right")
        bar = self.figure.add_axes([(30 + 330) / SIZE[0], 1 - 684 / SIZE[1], 560 / SIZE[0], 16 / SIZE[1]])
        bar.imshow(np.linspace(0, 1, 256)[None], aspect="auto", cmap=SPEED, extent=(0, 1e3 * case.speed, 0, 1))
        bar.set_yticks([])
        bar.tick_params(labelsize=13)
        self.figure.text((30 + 316) / SIZE[0], 1 - 676 / SIZE[1], "中间剖面的沙粒速度 (mm/s)", fontsize=15, ha="right", va="center")
        axes = self.figure.add_axes([110 / SIZE[0], 78 / SIZE[1], 1060 / SIZE[0], 270 / SIZE[1]])
        axes.plot(curves.stroke_mm, curves.extended, label="理论", **{**style.THEORY, "linewidth": 2.0})
        self.line, = axes.plot([], [], color=style.SIMULATION["color"], lw=2.6, label="仿真")
        self.mark, = axes.plot([], [], "o", color=style.SIMULATION["color"], ms=8)
        axes.set_xlim(0, 1e3 * case.stroke)
        axes.set_ylim(0, 5 * np.ceil(1.12 * max(curves.simulation.max(), curves.extended.max()) / 5))
        axes.set_xlabel("推进距离 (mm)", fontsize=16)
        axes.set_ylabel("水平阻力 (N)", fontsize=16)
        axes.tick_params(labelsize=14)
        axes.grid(True, **style.GRID_STYLE)
        axes.legend(fontsize=15, loc="lower right", frameon=True)

    def draw(self, tip_mm: float) -> Image.Image:
        shown = self.stroke <= tip_mm + 1e-6
        self.line.set_data(self.stroke[shown], self.simulated[shown])
        self.mark.set_data(self.stroke[shown][-1:], self.simulated[shown][-1:])
        self.distance.set_text(f"已推进 {tip_mm:.0f} mm")
        self.figure.canvas.draw()
        return Image.fromarray(np.asarray(self.figure.canvas.buffer_rgba())[..., :3].copy())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--case", choices=sorted(CASES), required=True)
    parser.add_argument("--section", type=Path)
    parser.add_argument("--arm", type=Path)
    parser.add_argument("--plain", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not args.plain and not (args.section and args.arm):
        parser.error("give --section and --arm, or --plain")
    frames = json.loads(args.scene.read_text(encoding="utf-8"))["frames"]
    if len(frames) > 2 and frames[-1]["time_s"] - frames[-2]["time_s"] < 0.9 * (frames[1]["time_s"] - frames[0]["time_s"]):
        frames = frames[:-1]                                     # the driver writes the end state once more
    interval = (frames[-1]["time_s"] - frames[0]["time_s"]) / (len(frames) - 1)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.plain:
        files = pictures(args.plain, len(frames))
        stream = encode(Image.open(files[0]).size, args.out, interval)
        for file in files:
            stream.stdin.write(Image.open(file).convert("RGB").tobytes())
    else:
        section, arm = pictures(args.section, len(frames)), pictures(args.arm, len(frames))
        stream = encode(SIZE, args.out, interval)
        with matplotlib.rc_context({**style.rc_params(), "axes.unicode_minus": False}):
            page = Page(CASES[args.case], args.run)
            for index, frame in enumerate(frames):
                sheet = page.draw(1e3 * frame["tip"][0])
                for file, (left, top, width, height) in ((section[index], SECTION), (arm[index], ARM)):
                    sheet.paste(Image.open(file).convert("RGB").resize((width, height), Image.LANCZOS), (left, top))
                stream.stdin.write(sheet.tobytes())
    stream.stdin.close()
    if stream.wait():
        raise SystemExit("ffmpeg failed")
    print(f"{args.out}: {len(frames)} pictures, {interval:.3f} s apart, {SLOWER} times slower than real")
    return 0


if __name__ == "__main__":
    sys.exit(main())
