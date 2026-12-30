"""Experiment 3 on the command line.

theory    wedge theory of the pushes: a table with force, moment, work and inertia force
hand      the student's calculation step by step, with the two factors the manual tabulates
sph-case  input folder of one SPH push (solver settings and plate path)
compare   finished SPH pushes against the theory: a table and the figures
library   put finished SPH pushes into the library the desktop software reads
"""

from __future__ import annotations

import argparse
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import List, Optional, Tuple

from fr5lab.experiments.dynamics.presets import CASES


def _theory(args: argparse.Namespace) -> None:
    from fr5lab.experiments.dynamics import theory
    from fr5lab.experiments.dynamics.sph_result import STEADY_WINDOW_M

    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / theory.TABLE_FILE
    for item in theory.write_table(path, [CASES[name] for name in args.case or CASES]):
        plane = item.plane
        low, high = STEADY_WINDOW_M
        push, lift, moment = item.extended_mean(low, high)
        print(f"{item.case.name}: 平面楔体 H {plane.horizontal:.2f} N, V {plane.vertical:.2f} N, "
              f"M {item.moment(plane):.3f} N·m, W {item.plane_work():.2f} J；"
              f"修正后（{low * 1e3:.0f}–{high * 1e3:.0f} mm 平均）H {push:.2f} N, V {lift:.2f} N, M {moment:.3f} N·m")
    print(path)


def _hand(args: argparse.Namespace) -> None:
    from fr5lab.experiments.dynamics import hand

    for name in args.case or [n for n in CASES if n.endswith("_v30")]:
        r = hand.solve(CASES[name])
        half = CASES[name].stroke * 1e3 / 2
        print(f"{name}: φ_r {r.friction_deg:.2f}°，k {r.curvature:.2f}，R {r.width:.2f}\n"
              f"  H0 {r.flat:.2f} N（β {r.flat_beta_deg:.1f}°），H1 {r.loaded:.2f} N（β {r.beta_deg:.1f}°），"
              f"s = {hand.STROKE_M * 1e3:.0f} mm\n"
              f"  H {r.horizontal:.2f} N，V {r.vertical:.2f} N，作用点高 {r.point_height * 1e3:.1f} mm，"
              f"垂直板面的力 {r.normal:.2f} N，M {r.moment:.3f} N·m\n"
              f"  H(0)、H({half:.0f})、H({2 * half:.0f}) = {'、'.join(f'{v:.2f}' for v in r.work_forces)} N，W {r.work:.3f} J")


def _sph_case(args: argparse.Namespace) -> None:
    from fr5lab.experiments.dynamics.sph_case import SphSettings, write_case

    case = CASES[args.case]
    if args.stroke_mm is not None:
        case = replace(case, stroke=args.stroke_mm / 1e3)
    settings = SphSettings(spacing=args.spacing_mm / 1e3, insert_speed=args.insert_speed_mm_s / 1e3)
    if args.frame_interval_s is not None:
        settings = replace(settings, frame_interval_s=args.frame_interval_s)
    print(write_case(args.output_dir, case, settings))


def _runs(entries: List[str]) -> List[Tuple[str, Path]]:
    pairs = [entry.partition("=") for entry in entries]
    for name, sign, folder in pairs:
        if name not in CASES or not folder:
            raise SystemExit(f"--run 的写法是 工况=结果目录，收到 {name + sign + folder!r}")
    return [(name, Path(folder)) for name, _, folder in pairs]


def _compare(args: argparse.Namespace) -> None:
    from fr5lab.experiments.dynamics import compare

    items = [compare.compare(folder, CASES[name]) for name, folder in _runs(args.run)]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    compare.write_table(args.output_dir / compare.TABLE_FILE, items)
    for item in items:
        push, plane, extended = item.simulated[0], item.plane[0], item.extended[0]
        print(f"{item.push.folder.name}（{item.case.name}，间距 {item.spacing * 1e3:.2f} mm）: 仿真 H {push:.2f} N；"
              f"平面楔体 {plane:.2f} N ({100 * compare.difference(push, plane):+.0f}%)；"
              f"修正后 {extended:.2f} N ({100 * compare.difference(push, extended):+.0f}%)；"
              f"只算前表面 {item.front[0]:.2f} N ({100 * compare.difference(item.front[0], extended):+.0f}%)")
    for item in compare.to_zero_spacing(items):
        push, plane, extended = item.simulated[0], item.plane[0], item.extended[0]
        print(f"{item.case.name} 外推到零间距: 仿真 H {push:.2f} N；"
              f"平面楔体 {plane:.2f} N ({100 * compare.difference(push, plane):+.0f}%)；"
              f"修正后 {extended:.2f} N ({100 * compare.difference(push, extended):+.0f}%)")
    if not args.no_figures:
        compare.write_figures(args.output_dir, items)
    print(args.output_dir / compare.TABLE_FILE)


def _library(args: argparse.Namespace) -> None:
    from fr5lab.experiments.dynamics import library

    for name, folder in _runs(args.run):
        entry = library.add(args.library_dir, folder, CASES[name], date.today().isoformat())
        sand = entry.get("sand")
        print(f"{name}: H {entry['H']:.2f} N，V {entry['V']:.2f} N，M {entry['M']:.3f} N·m，W {entry['W']:.3f} J，"
              + (f"沙粒 {sand['count']} 颗 × {len(sand['strokes_mm'])} 帧" if sand else "没有沙粒"))
    left = library.missing(library.load(args.library_dir))
    print("还缺：" + "、".join(left) if left else "八种工况齐全")


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    theory = commands.add_parser("theory", help="理论计算")
    theory.add_argument("--case", action="append", choices=sorted(CASES), help="工况，可重复；默认全部 8 个")
    theory.add_argument("--output-dir", type=Path, required=True)
    theory.set_defaults(run_command=_theory)

    hand = commands.add_parser("hand", help="学生手算的步骤与两个查表系数")
    hand.add_argument("--case", action="append", choices=sorted(CASES), help="工况，可重复；默认四种深度与倾角的组合")
    hand.set_defaults(run_command=_hand)

    sph = commands.add_parser("sph-case", help="生成一个 SPH 算例的输入")
    sph.add_argument("--case", required=True, choices=sorted(CASES))
    sph.add_argument("--spacing-mm", type=float, default=5.0, help="粒子间距")
    sph.add_argument("--insert-speed-mm-s", type=float, default=0.0, help="插入速度；0 表示板一开始就在沙中")
    sph.add_argument("--stroke-mm", type=float, help="推进行程；默认用工况的行程，只求稳态阻力时可以缩短")
    sph.add_argument("--frame-interval-s", type=float, help="每隔多少秒存一帧沙粒；动画用 1.2 mm 一帧，即 30 mm/s 时 0.04 s")
    sph.add_argument("--output-dir", type=Path, required=True)
    sph.set_defaults(run_command=_sph_case)

    compare = commands.add_parser("compare", help="SPH 结果与理论对照")
    compare.add_argument("--run", action="append", required=True, metavar="工况=结果目录")
    compare.add_argument("--output-dir", type=Path, required=True)
    compare.add_argument("--no-figures", action="store_true")
    compare.set_defaults(run_command=_compare)

    library = commands.add_parser("library", help="把算完的 SPH 结果放进软件用的结果库")
    library.add_argument("--run", action="append", required=True, metavar="工况=结果目录")
    library.add_argument("--library-dir", type=Path, required=True)
    library.set_defaults(run_command=_library)

    args = parser.parse_args(argv)
    args.run_command(args)


if __name__ == "__main__":
    main()
