"""Schematics of the three student manuals (docs/experiments/实验手册).

    python3 docs/figures/make_manual_figures.py

Line drawings in the manner of the course's handout: thin black lines, one blue and one orange accent,
serif letters like the text around them. Geometry and numbers come from fr5lab. Writes
docs/figures/manual/*.png; the software screenshots there are made by make_manual_screenshots.py.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Arc, Circle, FancyArrowPatch, Polygon, Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fr5lab.experiments.dynamics import hand, wedge  # noqa: E402
from fr5lab.experiments.dynamics.presets import CASES  # noqa: E402
from fr5lab.experiments.kinematics.presets import PRESETS  # noqa: E402
from fr5lab.model import forward_kinematics  # noqa: E402
from fr5lab.plotting import style as curve_style  # noqa: E402
from fr5lab.rigid_body import point_motion, single_joint_terms  # noqa: E402
from fr5lab.trajectory import cycloidal_trajectory  # noqa: E402

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
OUT = HERE / "manual"
DPI = 300
BLUE, ORANGE, GREY, SAND = "#2B579A", "#C75B12", "#6b6b6b", "#f1e3c4"
STYLE = {
    # The Chinese font first: a label with $…$ in it is set by mathtext, which has no fallback font.
    "font.family": ["Noto Serif CJK SC", "Noto Serif CJK JP", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "axes.unicode_minus": False,
    "font.size": 10.5,
}


def canvas(width: float, height: float, ratios=(1,)):
    fig, axes = plt.subplots(1, len(ratios), figsize=(width, height), gridspec_kw={"width_ratios": ratios})
    axes = np.atleast_1d(axes)
    for ax in axes:
        ax.set_aspect("equal")
        ax.set_axis_off()
    return fig, axes


def save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", dpi=DPI, bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)
    print(f"docs/figures/manual/{name}.png")


def arrow(ax, start, end, color="black", lw=1.4, text=None, at=(0, 0), style="-|>", ls="-", size=11, **kwargs):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=11, lw=lw, color=color,
                                 ls=ls, shrinkA=0, shrinkB=0, **kwargs))
    if text:
        ax.text(end[0] + at[0], end[1] + at[1], text, color=color, fontsize=size, ha="center", va="center")


def point(ax, xy, text, at, fill="white", size=5, color="black"):
    ax.plot(*xy, "o", ms=size, mfc=fill, mec=color, mew=1.1, zorder=5)
    ax.text(xy[0] + at[0], xy[1] + at[1], text, ha="center", va="center", fontsize=11, color=color, zorder=6)


def into_page(ax, xy, radius):
    ax.add_patch(Circle(xy, radius, fc="white", ec="black", lw=1, zorder=5))
    offset = radius / np.sqrt(2)
    for sign in (1, -1):
        ax.plot([xy[0] - offset, xy[0] + offset], [xy[1] - sign * offset, xy[1] + sign * offset], "k", lw=0.9, zorder=6)


def out_of_page(ax, xy, radius):
    ax.add_patch(Circle(xy, radius, fc="white", ec="black", lw=1, zorder=5))
    ax.plot(*xy, "k.", ms=3, zorder=6)


# --- experiment 2 --------------------------------------------------------------------------------


def figure_base_point():
    """J4 moved by J2 and J3 (seen along their axes) and by J1 (seen from above), at real poses."""
    fig, (side, top) = canvas(6.2, 3.0, (1.15, 1))

    # (a) Condition B at 0.68 s, seen along k2 = k3 with the arm to the left as in the software's view.
    trajectory = PRESETS["B"]
    motion = cycloidal_trajectory(trajectory.start_deg, trajectory.delta_deg, trajectory.duration_s)
    index = int(round(0.68 / motion.sample_period))
    pose = forward_kinematics(motion.q_deg[index])
    k = np.asarray(pose.axes[1])
    right = np.cross(k, [0.0, 0.0, 1.0])           # horizontal, in the plane of the arm
    if right @ np.asarray(pose.point("J4")) > 0:
        right = -right

    def flat(vector):
        vector = np.asarray(vector, dtype=float)
        return np.array([vector @ right, vector[2]])

    toward_viewer = np.cross([*right], [0.0, 0.0, 1.0]) @ k > 0
    j2, j3, j4 = (flat(pose.centers[i]) for i in (1, 2, 3))
    result = point_motion(pose, motion.qd_deg_s[index], motion.qdd_deg_s2[index], "J4")
    v2, v3 = flat(result.velocity_terms[1]), flat(result.velocity_terms[2])
    side.plot(*zip(j2, j3, j4), color="#c9ced6", lw=9, solid_capstyle="round", solid_joinstyle="round", zorder=0)
    base = np.array([j2[0], 0.0])
    side.plot([base[0], j2[0]], [0, j2[1]], color="#c9ced6", lw=9, solid_capstyle="butt", zorder=0)
    side.plot([base[0] - 110, base[0] + 110], [0, 0], "k", lw=1.1)
    for x in np.arange(base[0] - 100, base[0] + 111, 30):
        side.plot([x, x - 18], [0, -18], "k", lw=0.7)
    arrow(side, j2, j4, BLUE, text=None)
    arrow(side, j3, j4, BLUE)
    side.text(*(j2 + 0.55 * (j4 - j2) + [-62, -34]), r"$\mathbf{r}_2$", color=BLUE, fontsize=12)
    side.text(*(j3 + 0.42 * (j4 - j3) + [0, 34]), r"$\mathbf{r}_3$", color=BLUE, fontsize=12)
    scale = 1.9
    arrow(side, j4, j4 + scale * v2, ORANGE, text=r"$\mathbf{v}_2$", at=(-62, -2))
    arrow(side, j4, j4 + scale * v3, ORANGE, text=r"$\mathbf{v}_3$", at=(6, -30))
    arrow(side, j4, j4 + scale * (v2 + v3), "black", lw=2.0, text=r"$\mathbf{v}$", at=(30, -14))
    for vector in (v2, v3):
        side.plot(*zip(j4 + scale * vector, j4 + scale * (v2 + v3)), color=GREY, lw=0.8, ls="--")
    symbol = out_of_page if toward_viewer else into_page
    for centre in (j2, j3):
        symbol(side, centre, 13)
    side.text(j2[0] + 30, j2[1] - 2, r"$J_2$（$\mathbf{k}_2$）", fontsize=11, va="center")
    side.text(j3[0] + 30, j3[1] + 14, r"$J_3$（$\mathbf{k}_3$）", fontsize=11, va="center")
    point(side, j4, r"$J_4$", (-48, 10), fill="black")
    side.set_xlim(min(j4[0] - 200, -760), base[0] + 190)
    side.set_ylim(-150, 900)
    side.text(np.mean(side.get_xlim()), -118, "(a) 沿 $J_2$、$J_3$ 轴线方向看", ha="center", fontsize=10.5)

    # (b) Condition A at the same instant, from above (z0 towards the viewer).
    preset = PRESETS["A"]
    motion = cycloidal_trajectory(preset.start_deg, preset.delta_deg, preset.duration_s)
    pose = forward_kinematics(motion.q_deg[index])
    qd, qdd = motion.qd_deg_s[index][0], motion.qdd_deg_s2[index][0]
    terms = single_joint_terms(pose, 0, qd, qdd, "J4")
    velocity = point_motion(pose, motion.qd_deg_s[index], motion.qdd_deg_s2[index], "J4").velocity
    target, origin = np.asarray(pose.point("J4"))[:2], np.zeros(2)
    radius = np.hypot(*target)
    angle = np.degrees(np.arctan2(target[1], target[0]))
    top.add_patch(Arc(origin, 2 * radius, 2 * radius, theta1=angle - 20, theta2=angle + 26, color=GREY, lw=0.9, ls="--"))
    arrow(top, origin, target, BLUE)
    top.text(*(0.45 * target + [0, 34]), r"$d_1$", color=BLUE, fontsize=12, ha="center")
    aside = 24 * target / radius             # v and a_t share a direction: draw v a little further out
    arrow(top, target + aside, target + aside + 2.0 * velocity[:2], ORANGE, text=r"$\mathbf{v}$", at=(-30, 10))
    tangential, normal = np.asarray(terms.tangential)[:2], np.asarray(terms.normal)[:2]
    arrow(top, target, target + 0.75 * tangential, "black", text=r"$\mathbf{a}_{\mathrm{t}}$", at=(34, 6), lw=1.8)
    arrow(top, target, target + 5.0 * normal, "black", text=r"$\mathbf{a}_{\mathrm{n}}$", at=(8, -36), lw=1.8)
    out_of_page(top, origin, 14)
    top.text(26, -58, r"$J_1$（$\mathbf{k}_1$）", fontsize=11, ha="center")
    point(top, target, r"$J_4$", (-46, 14), fill="black")
    arrow(top, origin, (165, 0), GREY, lw=1.0, text=r"$x_0$", at=(22, 0), size=10)
    arrow(top, origin, (0, 165), GREY, lw=1.0, text=r"$y_0$", at=(0, 20), size=10)
    top.add_patch(FancyArrowPatch((66, 36), (-10, 76), connectionstyle="arc3,rad=0.42", arrowstyle="-|>",
                                  mutation_scale=9, lw=1.0, color="black"))
    top.text(74, 74, r"$\dot q_1$", fontsize=11)
    top.set_xlim(-radius - 90, 230)
    top.set_ylim(-430, 250)
    top.text(np.mean(top.get_xlim()), -404, "(b) 俯视，$J_1$ 单独转动", ha="center", fontsize=10.5)
    fig.subplots_adjust(wspace=0.05)
    save(fig, "e2_base_point")


# --- experiment 1 --------------------------------------------------------------------------------


def plate(ax, y=0.0):
    ax.add_patch(Rectangle((-80, y - 5), 160, 5, fc="#e4eef8", ec="black", lw=1))
    ax.add_patch(Rectangle((-41, y), 82, 24, fc="#dddddd", ec="black", lw=1))


def label(ax, xy, text, target, ha="left") -> None:
    """A name beside the drawing with a thin line to the part it names."""
    ax.plot([xy[0], target[0]], [xy[1], target[1]], color=GREY, lw=0.7, zorder=7)
    ax.text(xy[0] + (4 if ha == "left" else -4), xy[1], text, ha=ha, va="center", fontsize=10.5)


def figure_statics_setup():
    """Side view of flange, sensor, adapter, perforated plate and two hanging weights."""
    fig, (ax,) = canvas(3.6, 3.6)
    ax.add_patch(Rectangle((-41, 24), 82, 34, fc="white", ec="black", lw=1))
    ax.add_patch(Rectangle((-41, 0), 82, 24, fc="#dddddd", ec="black", lw=1))
    ax.add_patch(Rectangle((-24, -14), 48, 14, fc="white", ec="black", lw=1))
    ax.add_patch(Rectangle((-80, -19), 160, 5, fc="#e4eef8", ec="black", lw=1))
    for x, length, size in ((-40, 34, (22, 30)), (60, 52, (28, 40))):
        ax.plot([x, x], [-19, -19 - length], color="black", lw=1.0)
        ax.add_patch(Rectangle((x - size[0] / 2, -19 - length - size[1]), *size, fc="#c9ced6", ec="black", lw=1))
    ax.plot(0, 0, "ks", ms=4.5, zorder=8)
    ax.text(-15, 11, "$O_s$", fontsize=11, ha="center", va="center")
    arrow(ax, (0, 0), (104, 0), BLUE, lw=1.3, text="$x_s$", at=(7, 9), zorder=6)
    arrow(ax, (0, 0), (0, -58), BLUE, lw=1.3, text="$z_s$", at=(12, 5), zorder=6)
    label(ax, (62, 44), "法兰", (34, 44))
    label(ax, (62, 22), "六维力传感器", (34, 14))
    label(ax, (-96, 14), "转接件", (-20, -7), ha="right")
    label(ax, (-96, -12), "开孔板", (-74, -16.5), ha="right")
    label(ax, (-96, -38), "挂钩", (-40, -38), ha="right")
    label(ax, (-96, -68), "砝码", (-46, -68), ha="right")
    ax.set_xlim(-132, 150)
    ax.set_ylim(-122, 66)
    save(fig, "e1_setup")


def figure_reduction():
    """Parallel weights, the same system reduced to O_s, and its single resultant."""
    fig, axes = canvas(6.2, 2.35, (1, 1, 1))
    loads = ((-40.0, 26.0), (20.0, 40.0), (60.0, 52.0))
    total = sum(size for _, size in loads)
    centre = sum(x * size for x, size in loads) / total
    for ax, title in zip(axes, ("(a) 各砝码的重力", "(b) 向 $O_s$ 简化", "(c) 合力")):
        plate(ax)
        ax.set_xlim(-100, 112)
        ax.set_ylim(-140, 46)
        ax.text(5, -134, title, ha="center", fontsize=10.5)
    a, b, c = axes
    for index, (x, size) in enumerate(loads, 1):
        arrow(a, (x, -5), (x, -5 - 1.05 * size), BLUE, text=rf"$\mathbf{{F}}_{index}$", at=(3, -10))
    a.plot(0, 0, "ks", ms=4)
    a.text(-19, 11, "$O_s$", fontsize=11, ha="center", va="center")
    arrow(a, (0, 0), (100, 0), GREY, lw=0.9, text="$x_s$", at=(6, 9), size=10)
    arrow(a, (0, 0), (0, -58), GREY, lw=0.9, text="$z_s$", at=(-12, 5), size=10)
    length = 0.8 * total
    arrow(b, (0, 0), (0, -length), ORANGE, lw=2.0, text=r"$\mathbf{F}_R$", at=(18, 6))
    b.plot(0, 0, "ks", ms=4)
    b.text(-19, 11, "$O_s$", fontsize=11, ha="center", va="center")
    # The weights right of O_s turn the plate clockwise in this view.
    b.add_patch(FancyArrowPatch((-24, -34), (24, -34), connectionstyle="arc3,rad=-0.75", arrowstyle="-|>",
                                mutation_scale=11, lw=1.8, color=ORANGE, zorder=4))
    b.text(46, -28, r"$\mathbf{M}_{O_s}$", color=ORANGE, fontsize=11, ha="center", va="center")
    arrow(c, (centre, -5), (centre, -5 - length), ORANGE, lw=2.0, text=r"$\mathbf{F}_R$", at=(18, 6))
    c.plot(0, 0, "ks", ms=4)
    c.plot(centre, -5, "o", ms=5, color=ORANGE, zorder=6)
    c.text(centre + 13, -15, "$C$", fontsize=11, ha="center", va="center", color=ORANGE)
    c.text(-19, 11, "$O_s$", fontsize=11, ha="center", va="center")
    c.plot([0, 0], [-5, -44], color=GREY, lw=0.8, ls="--")
    arrow(c, (0, -38), (centre, -38), GREY, lw=0.9, style="<|-|>")
    c.text(centre / 2, -50, "$x_C$", fontsize=10.5, ha="center", va="center", color=GREY)
    fig.subplots_adjust(wspace=0.02)
    save(fig, "e1_reduction")


def figure_hole_grid():
    """The hole grid with its coordinates, blank, for marking the weights and the measured points."""
    fig, (ax,) = canvas(3.7, 3.7)
    ticks = np.arange(-60, 61, 20)
    ax.add_patch(Rectangle((-80, -80), 160, 160, fc="white", ec="black", lw=1.2))
    for value in ticks:
        ax.plot([-60, 60], [value, value], color="#cfcfcf", lw=0.6, zorder=0)
        ax.plot([value, value], [-60, 60], color="#cfcfcf", lw=0.6, zorder=0)
        text = f"{value:d}".replace("-", "−")
        ax.text(value, -87, text, ha="center", va="center", fontsize=9)
        ax.text(-92, value, text, ha="center", va="center", fontsize=9)
    xs, ys = np.meshgrid(ticks, ticks)
    ax.plot(xs, ys, "o", ms=5, mfc="white", mec="black", mew=0.9)
    arrow(ax, (0, 0), (74, 0), BLUE, lw=1.3)
    arrow(ax, (0, 0), (0, 74), BLUE, lw=1.3)
    ax.text(72, 8, "$x_s$", color=BLUE, fontsize=11, ha="center", va="center")
    ax.text(-8, 71, "$y_s$", color=BLUE, fontsize=11, ha="center", va="center")
    ax.plot(0, 0, "s", ms=5, color=BLUE)
    ax.text(-9, -9, "$O_s$", color=BLUE, fontsize=11, ha="center", va="center")
    ax.set_xlim(-102, 84)
    ax.set_ylim(84, -96)            # seen from above z_s points into the page, so y_s points down
    save(fig, "e1_hole_grid")


# --- experiment 3 --------------------------------------------------------------------------------


def unit(angle_deg: float) -> np.ndarray:
    return np.array([np.cos(np.radians(angle_deg)), np.sin(np.radians(angle_deg))])


def angle_mark(ax, centre, radius, start, end, text, at=None, size=10.5, color="black"):
    ax.add_patch(Arc(centre, 2 * radius, 2 * radius, theta1=min(start, end), theta2=max(start, end), lw=0.9, color=color))
    middle = np.asarray(centre) + (radius + 6) * unit((start + end) / 2) if at is None else np.asarray(centre) + at
    ax.text(*middle, text, fontsize=size, ha="center", va="center", color=color)


def flange_and_sensor(ax, origin, lean_deg: float, alpha: float = 1.0) -> None:
    """Sensor (28 mm) and flange above O_s, leaning back with the plate."""
    turn = matplotlib.transforms.Affine2D().rotate_deg(lean_deg).translate(*origin) + ax.transData
    ax.add_patch(Rectangle((-41, 0), 82, 28, fc="#dddddd", ec="black", lw=0.9, alpha=alpha, transform=turn))
    ax.add_patch(Rectangle((-41, 28), 82, 26, fc="white", ec="black", lw=0.9, alpha=alpha, transform=turn))


def push_plate(ax, tip, alpha_deg: float, length: float, alpha: float = 1.0) -> np.ndarray:
    """The plate from its tip up to O_s; returns O_s."""
    along, back = unit(180 - alpha_deg), 5 * unit(270 - alpha_deg)
    top = np.asarray(tip) + length * along
    ax.add_patch(Polygon([tip, top, top + back, np.asarray(tip) + back + 8 * along], fc="#9aa3ad", ec="black", lw=0.8, alpha=alpha))
    return top


def figure_sand_setup():
    """The box in section with the three parts of one push, and the plate at 60° with its sensor."""
    case = CASES["d50_a90_v30"]
    depth, length, box = 1000 * case.depth, 1000 * case.plate.tip_to_sensor, case.box
    sand, start = 1000 * box.sand_depth, 1000 * box.start
    fig, (left, right) = canvas(6.4, 3.0, (2.3, 1))
    left.add_patch(Rectangle((0, -sand), 1000 * box.length, sand, fc=SAND, ec="none"))
    wall = 1000 * box.height - sand
    left.plot([0, 0, 1000 * box.length, 1000 * box.length], [wall, -sand, -sand, wall], "k", lw=1.6)
    left.plot([0, 1000 * box.length], [0, 0], color=GREY, lw=0.8)
    end = start + 1000 * case.stroke
    push_plate(left, (end, -depth), 90, length, alpha=0.35)
    origin = push_plate(left, (start, -depth), 90, length)
    flange_and_sensor(left, origin, 0)
    left.plot(*origin, "ks", ms=4, zorder=8)
    left.text(origin[0] + 15, origin[1] - 11, "$O_s$", fontsize=11, ha="center", va="center")
    arrow(left, (start + 28, 62), (start + 28, 14), BLUE, lw=1.6)
    left.text(start + 42, 42, "①", color=BLUE, fontsize=11, ha="center", va="center")
    arrow(left, (start + 8, -depth + 14), (end - 9, -depth + 14), BLUE, lw=1.6)
    left.text((start + end) / 2, -depth + 29, "②", color=BLUE, fontsize=11, ha="center", va="center")
    arrow(left, (end + 22, 14), (end + 22, 62), BLUE, lw=1.6)
    left.text(end + 37, 34, "③", color=BLUE, fontsize=11, ha="center", va="center")
    arrow(left, (start, -depth - 20), (end, -depth - 20), "black", lw=0.8, style="<|-|>")
    left.text((start + end) / 2, -depth - 35, "0.1 m", fontsize=10.5, ha="center", va="center")
    arrow(left, (start - 26, -depth), (start - 26, 0), "black", lw=0.8, style="<|-|>")
    left.text(start - 38, -depth / 2, "$d$", fontsize=11, ha="center", va="center")
    left.plot([start - 34, start - 6], [-depth, -depth], color=GREY, lw=0.8, ls=":")
    arrow(left, (430, -sand), (430, 0), "black", lw=0.8, style="<|-|>")
    left.text(424, -sand / 2, "120 mm", fontsize=10.5, ha="right", va="center")
    left.text(300, -96, "干沙", fontsize=10.5, ha="center", va="center")
    label(left, (190, origin[1] + 42), "法兰", (start + 34, origin[1] + 42))
    label(left, (190, origin[1] + 14), "六维力传感器", (start + 34, origin[1] + 14))
    label(left, (244, origin[1] - 24), "推板", (end + 1, origin[1] - 24))
    left.set_xlim(-8, 512)
    left.set_ylim(-160, 172)
    left.text(250, -150, "(a) 一次推沙：①插入 ②推进 ③抬出", ha="center", fontsize=10.5)

    right.add_patch(Rectangle((-112, -sand), 200, sand, fc=SAND, ec="none"))
    right.plot([-112, 88], [0, 0], color=GREY, lw=0.8)
    tip = np.array([30.0, -depth])
    origin = push_plate(right, tip, 60, length)
    flange_and_sensor(right, origin, 30)
    right.plot(*origin, "ks", ms=4, zorder=8)
    right.text(origin[0] + 17, origin[1] - 4, "$O_s$", fontsize=11, ha="center", va="center")
    right.plot([-60, tip[0]], [-depth, -depth], color=GREY, lw=0.8, ls=":")
    angle_mark(right, tip, 34, 120, 180, r"$\alpha$", at=46 * unit(150))
    offset = 24 * unit(30)
    arrow(right, tip + offset, origin + offset, "black", lw=0.8, style="<|-|>")
    right.text(*((tip + origin) / 2 + 1.5 * offset), "$L$", fontsize=11, ha="center", va="center")
    right.set_xlim(-122, 98)
    right.set_ylim(-160, 172)
    right.text(-12, -150, r"(b) $\alpha=60^\circ$", ha="center", fontsize=10.5)
    fig.subplots_adjust(wspace=0.03)
    save(fig, "e3_setup")


def figure_wedge():
    """The forces on the sliding wedge, and those on the plate with the sensor's axes (rake 60°)."""
    fig, (left, right) = canvas(6.2, 3.0, (1.32, 1))
    alpha, delta, depth, stroke = 60.0, 17.5, 50.0, 40.0
    case = CASES["d50_a60_v30"]
    friction = wedge.davis_friction_deg(case.sand.friction_deg)
    beta = hand.solve(case).beta_deg

    tip = np.zeros(2)
    along = unit(180 - alpha)                                   # from the tip up the plate
    surface_plate = tip + along * depth / np.sin(np.radians(alpha))
    exit_point = np.array([depth / np.tan(np.radians(beta)), depth])
    width = exit_point[0] - surface_plate[0]
    heap = 2 * stroke * depth / width                           # the swept area s·d as a triangle on the surface
    heap_top = surface_plate + along * heap / np.sin(np.radians(alpha))
    left.plot([-95, 185], [depth, depth], color=GREY, lw=0.9)
    left.add_patch(Polygon([tip, surface_plate, exit_point], fc=SAND, ec="none"))
    left.add_patch(Polygon([surface_plate, heap_top, exit_point], fc="#e6cf9c", ec="black", lw=0.8))
    left.plot(*zip(tip, exit_point), "k--", lw=1.1)
    top = along * 128
    thickness = 4 * unit(180 - alpha + 90)
    left.add_patch(Polygon([tip, top, top + thickness, tip + thickness], fc="#9aa3ad", ec="black", lw=0.9))
    left.plot([tip[0], 74], [0, 0], color=GREY, lw=0.8, ls=":")
    left.plot([-74, tip[0]], [0, 0], color=GREY, lw=0.8, ls=":")
    angle_mark(left, tip, 60, 0, beta, r"$\beta$", at=(69, 12))
    angle_mark(left, tip, 24, 180 - alpha, 180, r"$\alpha$")
    arrow(left, (-66, 0), (-66, depth), "black", lw=0.8, style="<|-|>")
    left.text(-74, depth / 2, "$d$", fontsize=11, ha="center", va="center")
    # Weight of wedge and heap, the push of the plate, the reaction of the sand below.
    centroid = np.array([54.0, 53.0])
    arrow(left, centroid, centroid - [0, 27], BLUE, lw=1.7, text="$G$", at=(9, 9))
    contact = along * 25
    push = unit(90 - alpha - delta)
    arrow(left, contact, contact + 44 * push, ORANGE, lw=1.7, text="$P$", at=(-2, -8))
    normal = unit(90 - alpha)
    left.plot(*zip(contact, contact + 40 * normal), color=GREY, lw=0.8, ls="--")
    angle_mark(left, contact, 34, 90 - alpha - delta, 90 - alpha, r"$\delta$", at=42 * unit(90 - alpha - delta / 2), color=GREY)
    foot = 74 * unit(beta)
    reaction = unit(90 + beta + friction)
    arrow(left, foot - 46 * reaction, foot, ORANGE, lw=1.7)
    left.text(*(foot - 54 * reaction), "$Q$", color=ORANGE, fontsize=11, ha="center", va="center")
    left.plot(*zip(foot - 44 * unit(90 + beta), foot), color=GREY, lw=0.8, ls="--")
    angle_mark(left, foot, 36, 270 + beta, 270 + beta + friction, r"$\varphi_r$", at=-44 * unit(90 + beta + friction / 2), color=GREY)
    left.text(80, depth + 25, "堆沙", fontsize=10.5, ha="center")
    left.plot([72, 44], [depth + 23, depth + 11], color=GREY, lw=0.7)
    arrow(left, (-52, 92), (-14, 92), "black", lw=1.4, text="推进", at=(16, 0), size=10.5)
    left.set_xlim(-98, 178)
    left.set_ylim(-52, 122)
    left.text(40, -47, "(a) 楔体受的力", ha="center", fontsize=10.5)

    # (b) The plate alone, true length L = 160 mm.
    length = 160.0
    result = hand.solve(case)
    tip = np.zeros(2)
    origin = along * length
    right.add_patch(Polygon([tip, origin, origin + thickness * 1.3, tip + thickness * 1.3], fc="#c9ced6", ec="black", lw=0.9))
    height = result.point_height * 1000
    acting = along * height / np.sin(np.radians(alpha))
    total = np.hypot(result.horizontal, result.vertical)
    force = np.array([-result.horizontal, result.vertical]) / total
    start = acting - 74 * force
    arrow(right, start, acting, ORANGE, lw=1.9)
    right.text(*(start + [9, 2]), "$F$", color=ORANGE, fontsize=11, ha="center", va="center")
    corner = np.array([acting[0], start[1]])
    arrow(right, start, corner, GREY, lw=0.9, ls="-")
    right.text(start[0] - 24, start[1] + 8, "$H$", fontsize=10.5, color=GREY, ha="center", va="center")
    arrow(right, corner, acting, GREY, lw=0.9)
    right.text(corner[0] + 5, corner[1] + 8, "$V$", fontsize=10.5, color=GREY, ha="center", va="center")
    right.plot(*origin, "ks", ms=4)
    right.text(*(origin + [-13, 5]), "$O_s$", fontsize=11, ha="center", va="center")
    arrow(right, origin, origin + 44 * unit(90 - alpha), BLUE, text="$x_s$", at=(9, 3))
    arrow(right, origin, origin - 50 * along, BLUE, text="$z_s$", at=(11, 6))
    offset = -22 * unit(90 - alpha)
    arrow(right, tip + offset, origin + offset, "black", lw=0.8, style="<|-|>")
    right.text(*((tip + origin) / 2 + 1.42 * offset), "$L$", fontsize=11, ha="center", va="center")
    right.plot([tip[0] - 2, 70], [0, 0], color=GREY, lw=0.8, ls=":")
    right.plot([acting[0], 70], [acting[1], acting[1]], color=GREY, lw=0.8, ls=":")
    arrow(right, (64, 0), (64, height), "black", lw=0.8, style="<|-|>")
    right.text(72, height / 2, "$h$", fontsize=11, ha="center", va="center")
    right.set_xlim(-112, 92)
    right.set_ylim(-38, 168)
    right.text(-10, -34, "(b) 推板受的力与传感器坐标轴", ha="center", fontsize=10.5)
    fig.subplots_adjust(wspace=0.04)
    save(fig, "e3_wedge")


def figure_push_curve():
    """H(s) of the worked example with the averaged stretch and the three points of Simpson's rule."""
    case = CASES["d50_a90_v30"]
    friction = wedge.davis_friction_deg(case.sand.friction_deg)
    curvature, width = hand.table_factors(case)
    flat, _ = wedge.plane_push(case, friction, 0.0)
    stroke = np.linspace(0.0, case.stroke, 101)
    force = [curvature * (width * flat + wedge.plane_push(case, friction, s)[0] - flat) for s in stroke]
    result = hand.solve(case)
    with curve_style.paper_rc():
        fig, ax = curve_style.new_figure()
        ax.axvspan(20, 60, color="#dfe7f3", lw=0)
        ax.text(40, 3.0, "取平均的区间\n20–60 mm", ha="center", va="center", fontsize=curve_style.TICK_LABEL_SIZE)
        ax.plot(1000 * stroke, force, **curve_style.THEORY, label="$H(s)$")
        ax.plot([0, 50, 100], result.work_forces, "o", ms=12, mfc="white", mec=curve_style.COLORS[0], mew=2.4,
                ls="none", label="求阻力功的三点", clip_on=False, zorder=5)
        ax.plot([1000 * hand.STROKE_M], [result.horizontal], "s", ms=11, color=curve_style.COLORS[1], ls="none",
                label="推进 40 mm", zorder=5)
        curve_style.label_axes(ax, "推进距离 s (mm)", "水平阻力 H (N)")
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 32)
        curve_style.inside_legend(ax, loc="upper left")
        path = curve_style.save(fig, OUT / "e3_push_curve.png")
    from PIL import Image

    with Image.open(path) as image:         # the style's 8 in canvas, printed 4.1 in wide
        image.load()
        image.save(path, dpi=(image.width / 4.1,) * 2, optimize=True)
    print("docs/figures/manual/e3_push_curve.png")


def main() -> int:
    plt.rcParams.update(STYLE)
    figure_base_point()
    figure_statics_setup()
    figure_reduction()
    figure_hole_grid()
    figure_sand_setup()
    figure_wedge()
    figure_push_curve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
