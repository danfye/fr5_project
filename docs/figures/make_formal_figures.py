"""Figures for the formal guide 机械臂理论力学实验.md.

Run from the repository root:

    python3 docs/figures/make_formal_figures.py

Inputs are all tracked: the CAD meshes in src/sim/assets/, the joint-centre model
in fr5lab.model and the cropped photo docs/figures/src/fr5_photo_arm.jpg. The
PNG files are written next to this script.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src" / "sim"))
sys.path.insert(0, str(ROOT / "src"))

from fr5lab.experiments.dynamics import hand, wedge  # noqa: E402
from fr5lab.experiments.dynamics.presets import CASES  # noqa: E402
from fr5lab.model import J6_TO_FLANGE_MM, forward_kinematics  # noqa: E402

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
plt.rcParams.update({
    "font.family": ["Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Micro Hei", "Droid Sans Fallback", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "savefig.dpi": 200,
})

# The start pose of experiment 2, condition A (J1 cycloid), deg.
START_POSE = (6.545, -59.43, 35.74, -67.68, -85.87, -136.24)
SENSOR_THICKNESS_MM = 28.0
PLATE_START_MM = 100.0         # tip of the plate from the back wall of the sand box when the push begins
BLUE, RED, GREEN, ORANGE, GREY = "#1f5aa6", "#c0392b", "#2e8b57", "#d35400", "#555555"


def base_point_to_cad(point_mm):
    """Base-frame point (mm) in the CAD frame of src/sim (m); same as chrono_model."""
    from kinematics import ARM_ORIGIN

    x, y, z = np.asarray(point_mm, dtype=float) / 1000.0
    return np.array([ARM_ORIGIN[0] - y, ARM_ORIGIN[1] + z, ARM_ORIGIN[2] - x])


def base_vector_to_cad(vector):
    """Base-frame direction in CAD-frame axes (inverse of chrono_model.cad_vector_to_base)."""
    x, y, z = np.asarray(vector, dtype=float)
    return np.array([-y, z, -x])


def render_arm(q_deg, target_mm, distance, yaw, pitch, sensor_mm=None, width=1200, height=1100):
    """CAD render of the arm at q_deg and a function projecting base-frame points (mm) to pixels."""
    import pybullet as bullet
    from render import Renderer

    renderer = Renderer()
    renderer.set_angles(list(q_deg))
    if sensor_mm is not None:
        # The vendor CAD has no force sensor: add the real one (D82 x 28 mm, red) on the flange.
        centre, direction = sensor_mm
        d = base_vector_to_cad(direction)
        axis = np.cross([0.0, 0.0, 1.0], d)
        angle = np.arccos(np.clip(d[2], -1.0, 1.0))
        axis = axis / np.linalg.norm(axis) if np.linalg.norm(axis) > 1e-9 else np.array([1.0, 0.0, 0.0])
        quaternion = [*(axis * np.sin(angle / 2)), np.cos(angle / 2)]
        shape = bullet.createVisualShape(bullet.GEOM_CYLINDER, radius=0.041, length=SENSOR_THICKNESS_MM / 1000,
                                         rgbaColor=[0.80, 0.12, 0.12, 1.0], physicsClientId=renderer.client)
        bullet.createMultiBody(baseMass=0, baseVisualShapeIndex=shape, basePosition=base_point_to_cad(centre).tolist(),
                               baseOrientation=quaternion, physicsClientId=renderer.client)
    view = bullet.computeViewMatrixFromYawPitchRoll(
        cameraTargetPosition=base_point_to_cad(target_mm).tolist(), distance=distance,
        yaw=yaw, pitch=pitch, roll=0, upAxisIndex=1,
    )
    projection = bullet.computeProjectionMatrixFOV(fov=40, aspect=width / height, nearVal=0.02, farVal=10)
    _, _, rgba, _, _ = bullet.getCameraImage(
        width, height, viewMatrix=view, projectionMatrix=projection,
        renderer=bullet.ER_TINY_RENDERER, lightDirection=[-2, 4, 3], shadow=0,
        physicsClientId=renderer.client,
    )
    renderer.close()
    image = np.asarray(rgba, dtype=np.uint8).reshape(height, width, 4)[:, :, :3]
    view_m = np.array(view).reshape(4, 4).T
    proj_m = np.array(projection).reshape(4, 4).T

    def project(point_mm):
        clip = proj_m @ view_m @ np.append(base_point_to_cad(point_mm), 1.0)
        ndc = clip[:3] / clip[3]
        return np.array([(ndc[0] + 1) / 2 * width, (1 - ndc[1]) / 2 * height])

    return image, project


def arrow(ax, start, end, color, text=None, offset=(0, 0), size=12):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=14, lw=2.2, color=color))
    if text:
        ax.text(end[0] + offset[0], end[1] + offset[1], text, color=color, fontsize=size, weight="bold")


def label(ax, point, text, offset, color="black", size=11):
    ax.annotate(text, point, (point[0] + offset[0], point[1] + offset[1]), fontsize=size, color=color,
                ha="center", va="center", arrowprops=dict(arrowstyle="-", color=GREY, lw=0.8),
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none", alpha=0.85))


def draw_joint(ax, project, pose, index, length=(60, 110), highlight=False):
    centre, axis = pose.centers[index], pose.axes[index]
    p0, p1 = project(centre - length[0] * axis), project(centre + length[1] * axis)
    ax.plot([p0[0], p1[0]], [p0[1], p1[1]], "--", color=ORANGE, lw=1.4)
    arrow(ax, project(centre), p1, ORANGE)
    c = project(centre)
    ax.plot(*c, "o", ms=9 if highlight else 6, color=RED if highlight else "black", zorder=5)
    return c


def figure_arm_structure(path):
    pose = forward_kinematics(START_POSE)
    flange = pose.centers[5] + J6_TO_FLANGE_MM * pose.axes[5]
    sensor = flange + SENSOR_THICKNESS_MM * pose.axes[5]
    mount = ((flange + sensor) / 2, pose.axes[5])
    fig, (left, right) = plt.subplots(1, 2, figsize=(12, 6.2), gridspec_kw={"width_ratios": [1.1, 1]})

    image, project = render_arm(START_POSE, (-330.0, -60.0, 430.0), 1.75, -60, -12, mount)
    left.imshow(image)
    origin = project((0.0, 0.0, 0.0))
    for vector, name, color in (((180, 0, 0), "$x_0$", RED), ((0, 180, 0), "$y_0$", GREEN), ((0, 0, 180), "$z_0$", BLUE)):
        arrow(left, origin, project(vector), color, name, offset=(8, 4))
    label(left, origin, "基坐标系 $O_0x_0y_0z_0$\n（底座安装面）", (-250, 40))
    texts = {0: ("J1 腰部（基座回转）", (230, 20)), 1: ("J2 肩部", (-230, -70)), 2: ("J3 肘部", (210, -10))}
    for index, (text, offset) in texts.items():
        label(left, draw_joint(left, project, pose, index), text, offset)
    wrist = project(pose.centers[4])
    label(left, wrist, "腕部 J4–J6\n与六维力传感器\n（见右图）", (80, -260))
    left.set_title("(a) 整机：J1–J3 与基坐标系", fontsize=12)

    image, project = render_arm(START_POSE, pose.centers[4], 0.62, -25, -10, mount)
    right.imshow(image)
    texts = {3: ("J4 腕部 1\n（实验二给定点 J4）", (40, -260)), 4: ("J5 腕部 2", (170, 170)), 5: ("J6 腕部 3", (-210, -40))}
    for index, (text, offset) in texts.items():
        c = draw_joint(right, project, pose, index, length=(50, 90), highlight=index == 3)
        label(right, c, text, offset, color=RED if index == 3 else "black")
    f, s = project(flange), project(sensor)
    right.plot(*f, "D", ms=6, color="black", zorder=5)
    label(right, f, "法兰中心", (-170, 20))
    right.plot(*s, "s", ms=8, color=BLUE, zorder=5)
    arrow(right, s, project(sensor + 90 * pose.axes[5]), BLUE, "$z_s$", offset=(10, 0))
    label(right, s, "六维力传感器（红色）\n原点 $O_s$ 在工具侧端面，\n距法兰 28 mm", (220, 90), color=BLUE)
    right.set_title("(b) 腕部：J4–J6、法兰与传感器坐标系", fontsize=12)

    for ax in (left, right):
        ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)

# Photo: crop of the lab photo, background faded so only the arm stands out. The
# original stays in pics/ (git-ignored); prepare_photo() rebuilds the committed crop
# when the original is present. Coordinates are in the 1050 px wide preview frame.
PHOTO_ORIGINAL = ROOT / "pics" / "微信图片_20261219171746_21913_8.jpg"
PHOTO_CROP = HERE / "src" / "fr5_photo_arm.jpg"
PHOTO_PREVIEW_WIDTH = 1050
PHOTO_BOX = (90, 60, 1000, 1290)
ARM_OUTLINE = [
    (273, 395), (285, 345), (330, 300), (378, 212), (420, 198), (573, 172), (657, 172), (806, 172),
    (806, 385), (790, 450), (786, 500), (720, 518), (644, 500), (640, 420), (648, 385), (645, 335),
    (522, 335), (522, 372), (484, 455), (458, 468), (447, 575), (455, 612), (445, 662), (360, 690),
    (362, 790), (385, 800), (385, 985), (505, 925), (530, 1000), (520, 1050), (470, 1100), (520, 1240),
    (510, 1280), (110, 1280), (110, 1150), (150, 1140), (245, 1010), (228, 930), (250, 920), (290, 960),
    (290, 800), (240, 785), (232, 600), (250, 585), (330, 585), (362, 575), (372, 470), (282, 440),
    (270, 410),
]


def prepare_photo():
    """Crop the original photo and fade everything outside the arm outline."""
    from PIL import ImageDraw, ImageFilter

    if not PHOTO_ORIGINAL.exists():
        return
    image = Image.open(PHOTO_ORIGINAL).convert("RGB")
    scale = image.width / PHOTO_PREVIEW_WIDTH
    mask = Image.new("L", image.size, 0)
    ImageDraw.Draw(mask).polygon([(x * scale, y * scale) for x, y in ARM_OUTLINE], fill=255)
    mask = mask.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(6))
    faded = Image.blend(image, Image.new("RGB", image.size, "white"), 0.78)
    image = Image.composite(image, faded, mask)
    box = tuple(int(v * scale) for v in PHOTO_BOX)
    image = image.crop(box)
    image = image.resize((910, int(910 * image.height / image.width)), Image.LANCZOS)
    PHOTO_CROP.parent.mkdir(exist_ok=True)
    image.save(PHOTO_CROP, quality=88)


def figure_arm_photo(path):
    prepare_photo()
    image = np.asarray(Image.open(PHOTO_CROP))
    factor = image.shape[1] / (PHOTO_BOX[2] - PHOTO_BOX[0])

    def at(x, y):
        return np.array([(x - PHOTO_BOX[0]) * factor, (y - PHOTO_BOX[1]) * factor])

    fig, ax = plt.subplots(figsize=(6.4, 8.6))
    ax.imshow(image)
    ax.set_axis_off()
    notes = [
        ((300, 640), (720, 760), "J1 腰部：整臂绕竖直轴回转"),
        ((405, 615), (720, 660), "J2 肩部：大臂绕水平轴摆动"),
        ((395, 520), (200, 520), "大臂（J2–J3）"),
        ((412, 272), (190, 150), "J3 肘部"),
        ((500, 250), (470, 105), "小臂（J3–J4）"),
        ((650, 235), (800, 105), "腕部 J4、J5、J6"),
        ((715, 420), (885, 330), "J6 末端\n（指示灯环）"),
        ((715, 492), (870, 590), "六维力传感器\n（红色，装在法兰上）"),
        ((335, 900), (720, 900), "底座立柱"),
    ]
    for anchor, text_at, text in notes:
        label(ax, at(*anchor), text, at(*text_at) - at(*anchor), color=RED if "传感器" in text else "black")
    fig.tight_layout()
    fig.savefig(path, pil_kwargs={"quality": 88})
    plt.close(fig)


PLATE_HALF_MM = 80.0
HOLE_PITCH_MM = 20.0


def figure_statics(path):
    """Side and top views of the hanging-weight load plate and the reduced force system."""
    fig, (side, top) = plt.subplots(1, 2, figsize=(12, 5.6), gridspec_kw={"width_ratios": [1, 1.05]})

    # (a) side view, sensor frame z_s pointing down along the flange axis.
    side.add_patch(Rectangle((-60, 70), 120, 60, fc="#d9d9d9", ec="black"))
    side.text(0, 100, "J6 末端 / 法兰", ha="center", va="center", fontsize=10)
    side.add_patch(Rectangle((-41, 42), 82, 28, fc="#c0392b", ec="black"))
    side.text(48, 56, "六维力传感器（厚 28 mm）", fontsize=10, va="center", color=RED)
    side.add_patch(Rectangle((-PLATE_HALF_MM, 34), 2 * PLATE_HALF_MM, 8, fc="#cfe8f7", ec=BLUE))
    side.text(-130, 22, "开孔载荷板（透明）", fontsize=10, color=BLUE)
    side.plot(0, 42, "s", color=BLUE, ms=7)
    arrow(side, (0, 42), (0, 0), BLUE, "$z_s$", offset=(4, -2), size=11)
    arrow(side, (0, 42), (45, 42), BLUE, "$x_s$", offset=(2, 4), size=11)
    side.text(-30, 46, "$O_s$", color=BLUE, fontsize=11)
    for x, mass, colour in ((-60.0, "m₁", GREEN), (40.0, "m₂", ORANGE)):
        side.plot([x, x], [34, -40], color="black", lw=1)
        side.add_patch(Rectangle((x - 12, -70), 24, 30, fc=colour, ec="black", alpha=0.85))
        side.text(x, -55, mass, ha="center", va="center", color="white", fontsize=11, weight="bold")
        arrow(side, (x, -72), (x, -110), "black", f"{mass}g", offset=(3, 0), size=10)
        side.annotate("", (x, 38), (0, 42), arrowprops=dict(arrowstyle="-|>", color=GREY, lw=1, ls="--"))
    side.text(-34, 22, r"$\vec{r}_1$", color=GREY, fontsize=11)
    side.text(18, 22, r"$\vec{r}_2$", color=GREY, fontsize=11)
    side.text(-PLATE_HALF_MM, -128, "挂钩挂在孔下，力始终竖直、互相平行", fontsize=10)
    side.set_xlim(-130, 150)
    side.set_ylim(-140, 140)
    side.set_aspect("equal")
    side.set_axis_off()
    side.set_title("(a) 侧视：传感器、载荷板与悬挂砝码", fontsize=12)

    # (b) true top view of the hole grid in the sensor frame, plate horizontal. Looking down,
    # z_s points into the page, so a right-handed frame has y_s pointing down on screen:
    # set_ylim below gives this panel a reversed y axis.
    grid = np.arange(-60, 61, HOLE_PITCH_MM)
    xs, ys = np.meshgrid(grid, grid)
    top.add_patch(Rectangle((-PLATE_HALF_MM, -PLATE_HALF_MM), 2 * PLATE_HALF_MM, 2 * PLATE_HALF_MM,
                            fc="#eef7fc", ec=BLUE))
    top.add_patch(plt.Circle((0, 0), 41, fc="#f4d3cf", ec=RED, lw=1, ls="--"))
    top.text(0, -52, "传感器投影 Ø82", ha="center", fontsize=9, color=RED,
             bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.9))
    top.plot(xs, ys, "o", ms=4, mfc="white", mec=GREY)
    loads = [((-60.0, 40.0), 1.0, GREEN, "$F_1=m_1g$"), ((40.0, -60.0), 0.5, ORANGE, "$F_2=m_2g$")]
    for (x, y), weight, colour, text in loads:
        top.plot(x, y, "o", ms=11, color=colour)
        top.text(x + 6, y + 6, text, fontsize=10, color=colour)
    total = sum(w for _, w, _, _ in loads)
    cx = sum(x * w for (x, _), w, _, _ in loads) / total
    cy = sum(y * w for (_, y), w, _, _ in loads) / total
    top.plot(cx, cy, "*", ms=16, color="black")
    top.text(cx - 66, cy + 12, "合力作用点 C", fontsize=10,
             bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.9))
    arrow(top, (0, 0), (60, 0), BLUE, "$x_s$", offset=(3, -3), size=11)
    arrow(top, (0, 0), (0, 60), BLUE, "$y_s$", offset=(3, 0), size=11)
    top.plot(0, 0, "s", color=BLUE, ms=7)
    top.text(6, -16, "$O_s$", color=BLUE, fontsize=11)
    top.plot(60, 60, "D", color=GREY, ms=7)
    top.text(18, 76, "另选简化中心 $O'$（孔位）", fontsize=10, color=GREY)
    top.text(-PLATE_HALF_MM - 20, PLATE_HALF_MM + 22,
             "主矢 $\\vec{F}_{\\mathrm{R}}=\\sum\\vec{F}_i$；主矩 $\\vec{M}_{O_s}=\\sum\\vec{r}_i\\times\\vec{F}_i$；\n"
             "换简化中心：$\\vec{M}_{O'}=\\vec{M}_{O_s}+\\vec{r}_{O'O_s}\\times\\vec{F}_{\\mathrm{R}}$", fontsize=10.5, va="top")
    top.set_xlim(-105, 110)
    top.set_ylim(PLATE_HALF_MM + 80, -PLATE_HALF_MM - 20)
    top.set_aspect("equal")
    top.set_axis_off()
    top.set_title("(b) 俯视（$z_s$ 垂直纸面向里）：孔位网格与力系简化", fontsize=12)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def rotated_box(base, axis, length, width):
    """Corners of a rectangle starting at base, extending length along axis, width across it."""
    normal = np.array([-axis[1], axis[0]])
    return [base + normal * width / 2, base + normal * width / 2 + axis * length,
            base - normal * width / 2 + axis * length, base - normal * width / 2]


def figure_sand(path):
    """Plate pushing sand: side view with the wedge, the swept sand and the force, top view with the path."""
    fig, (side, top) = plt.subplots(1, 2, figsize=(12.5, 4.9), gridspec_kw={"width_ratios": [1.55, 1]})
    case = CASES["d50_a60_v30"]
    result = wedge.extended(case, hand.STROKE_M)
    depth, alpha, delta = case.depth * 1e3, case.rake_deg, case.sand.wall_friction_deg
    beta, swept = result.beta_deg, hand.STROKE_M * 1e3

    # The box to scale, x from its back wall: 500 mm long, 150 mm deep, 120 mm of sand.
    side.add_patch(Rectangle((0, -120), 500, 120, fc="#f1dfb5", ec="none"))
    side.plot([0, 500], [0, 0], color="#a07b3c", lw=1.5)
    side.plot([0, 0, 500, 500], [30, -120, -120, 30], color="black", lw=2)
    side.text(405, -110, "沙箱（干沙）", fontsize=10)
    # The plate leans back at alpha to the horizontal; its tip is at depth d; push direction +x.
    tip = np.array([PLATE_START_MM + swept, -depth])
    up = np.array([-np.cos(np.radians(alpha)), np.sin(np.radians(alpha))])
    # One plate, its front face through the sensor origin, the upper end bent back onto the sensor face.
    back = np.array([-up[1], up[0]])
    plate, thick = case.plate, case.plate.thickness * 1e3
    head = tip + plate.tip_to_sensor * 1e3 * up
    fold = head + plate.fold * 1e3 * back
    bevel = thick * np.tan(np.radians(30.0))        # the underside is level when the plate leans back 30 degrees
    side.add_patch(Polygon([tip, head, fold, fold - thick * up, head - thick * up + thick * back,
                            tip + thick * back + bevel * up],
                           closed=True, fc="#7f8c8d", ec="#4d5656", lw=0.8, zorder=4))
    side.add_patch(Polygon(rotated_box(head, up, SENSOR_THICKNESS_MM, 82), closed=True, fc="#c0392b", ec="black"))
    side.add_patch(Polygon(rotated_box(head + SENSOR_THICKNESS_MM * up, up, 40, 60), closed=True, fc="#d9d9d9", ec="black"))
    side.plot(*head, "o", color="black", ms=4, zorder=6)
    side.annotate("$O_s$", head, head + np.array([16, -20]), fontsize=11, zorder=6)
    for end in (tip, head):
        side.plot(*zip(end + 8 * back, end + 34 * back), color="black", lw=0.7)
    side.annotate("", tip + 30 * back, head + 30 * back, arrowprops=dict(arrowstyle="<->", color="black", lw=1))
    side.text(*(tip + 140 * up + 36 * back), f"L = {plate.tip_to_sensor * 1e3:.0f} mm", fontsize=10, ha="right", va="center")
    label(side, tip + 125 * up, "推板（一块铝板，宽 100 mm，\n上端折弯，直接固定在传感器上）", (300, 95), size=10)
    label(side, head + 14 * up + 41 * back, "六维力传感器", (-105, 5), color=RED, size=10)
    label(side, head + 48 * up + 30 * back, "法兰（随机械臂运动）", (-125, 22), size=10)
    arrow(side, head + 75 * up + np.array([10, 0]), head + 75 * up + np.array([90, 0]), "black",
          "推进速度 v", offset=(6, -4), size=10)
    # Wedge in front of the plate, with the sand swept up over the stroke (area depth * swept) on top.
    at_surface = tip + up * depth / np.sin(np.radians(alpha))
    toe = tip + np.array([depth / np.tan(np.radians(beta)), depth])
    heap = 2 * depth * swept / (toe[0] - at_surface[0])
    crest = at_surface + up * heap / np.sin(np.radians(alpha))
    side.add_patch(Polygon([at_surface, crest, toe], closed=True, fc="#d9a441", ec="#8e5b10", lw=1.2, alpha=0.85))
    side.annotate("堆沙（推板扫过的沙）", ((crest[0] + 2 * at_surface[0] + 2 * toe[0]) / 5, heap / 4),
                  (toe[0] - 45, 48), fontsize=10, color="#8e5b10", arrowprops=dict(arrowstyle="-", color="#8e5b10", lw=1))
    side.add_patch(Polygon([tip, at_surface, toe], closed=True, fc="#e4b866", ec="#8e5b10", ls="--", lw=1.2, alpha=0.85))
    side.text(tip[0] + 62, tip[1] + 1, f"破坏楔体，β≈{beta:.0f}°", fontsize=10, color="#8e5b10")
    side.annotate("", (tip[0] - 105, tip[1]), (tip[0] - 105, 0), arrowprops=dict(arrowstyle="<->", color="black", lw=1))
    side.plot([tip[0] - 110, tip[0]], [tip[1], tip[1]], ":", color="black", lw=0.8)
    side.text(tip[0] - 100, tip[1] / 2 - 4, "深度 d", fontsize=10)
    side.text(tip[0] - 8, tip[1] - 26, f"倾角 α（图示 {alpha:.0f}°）", fontsize=10)
    # Resultant of the sand on the plate, inclined by delta to the plate normal.
    point = tip + up * result.point_height * 1e3 / np.sin(np.radians(alpha))
    force = -np.array([np.sin(np.radians(alpha + delta)), np.cos(np.radians(alpha + delta))])
    arrow(side, point - 85 * force, point, BLUE)
    side.text(*(point - 45 * force + np.array([-8, 5])), r"$\vec{F}$", color=BLUE, fontsize=14)
    side.text(-60, -140, "沙对板的分布力系可简化为合力 $\\vec{F}$（与板面法线夹角 δ，作用点在板尖以上 h），\n"
              "其水平分量 H 即推进阻力；传感器测出的是这个力系的主矢和对传感器原点 $O_s$ 的主矩。", fontsize=10, va="top")
    side.set_xlim(-120, 510)
    side.set_ylim(-190, 200)
    side.set_aspect("equal")
    side.set_axis_off()
    side.set_title("(a) 侧视：推板、破坏楔体、堆沙与板受的力（推进 40 mm 时）", fontsize=12)

    top.add_patch(Rectangle((0, 0), 500, 350, fc="#f1dfb5", ec="black", lw=2))
    top.add_patch(Rectangle((PLATE_START_MM, 125), 6, 100, fc="#7f8c8d"))
    top.add_patch(Rectangle((PLATE_START_MM + case.stroke * 1e3, 125), 6, 100, fc="#7f8c8d", alpha=0.4))
    arrow(top, (112, 175), (198, 175), "black", None)
    top.text(30, 265, "① 沿板面插入", fontsize=10)
    top.text(153, 92, f"② 匀速推进 {case.stroke * 1e3:.0f} mm", fontsize=10, ha="center")
    top.text(195, 237, "③ 沿板面抬出", fontsize=10)
    top.annotate("", (0, -22), (500, -22), arrowprops=dict(arrowstyle="<->"))
    top.text(250, -45, "约 500 mm", ha="center", fontsize=10)
    top.annotate("", (525, 0), (525, 350), arrowprops=dict(arrowstyle="<->"))
    top.text(535, 175, "约 350 mm\n（箱深约 150 mm，\n装沙 120 mm）", fontsize=10, va="center")
    top.text(216, 170, "板宽 100 mm", fontsize=10)
    top.set_xlim(-20, 650)
    top.set_ylim(-60, 380)
    top.set_aspect("equal")
    top.set_axis_off()
    top.set_title("(b) 俯视：沙箱与运动路径", fontsize=12)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


STEPS = [
    ("1 准备", "阅读原理，认识装置\n与坐标系"),
    ("2 选工况", "从预设工况中选择，\n在限值内调参数"),
    ("3 手算录入", "课上手算指定时刻\n的结果，软件核对"),
    ("4 理论计算", "软件按同一工况\n给出理论曲线"),
    ("5 仿真计算", "Chrono / SPH 计算，\n三维动画预览"),
    ("6 实验测量", "按住「运行」才运动，\n松开即减速停止"),
    ("7 三方对照", "理论为基线，显示\n容差带与合格标记"),
    ("8 实验结果汇总", "数据、误差与曲线图，\n导出后手写报告"),
]


def figure_steps(path):
    fig, ax = plt.subplots(figsize=(13, 3.6))
    width, gap = 1.42, 0.22
    for index, (title, text) in enumerate(STEPS):
        x = index * (width + gap)
        colour = "#fdecea" if index == 5 else "#eaf2fb"
        edge = RED if index == 5 else BLUE
        ax.add_patch(FancyBboxPatch((x, 0), width, 1.5, boxstyle="round,pad=0.03,rounding_size=0.08",
                                    fc=colour, ec=edge, lw=1.5))
        ax.text(x + width / 2, 1.2, title, ha="center", va="center", fontsize=12, weight="bold", color=edge)
        ax.text(x + width / 2, 0.58, text, ha="center", va="center", fontsize=9.5)
        if index < len(STEPS) - 1:
            arrow(ax, (x + width + 0.02, 0.75), (x + width + gap - 0.02, 0.75), GREY)
    x5 = 5 * (width + gap)
    ax.annotate("同一工况的仿真完成后\n才能进行实验测量", (x5 + width / 2, 1.55), (x5 + width / 2 - 1.6, 2.25),
                fontsize=10, color=RED, ha="center", arrowprops=dict(arrowstyle="-|>", color=RED))
    ax.text(0, -0.35, "实验测量时，页面顶部显示控制器、机械臂的连接、模式（自动/手动）、使能、故障和急停", fontsize=10, color=GREY)
    ax.set_xlim(-0.1, len(STEPS) * (width + gap))
    ax.set_ylim(-0.5, 2.6)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main() -> int:
    outputs = {
        "fr5_structure_cad.png": figure_arm_structure,
        "fr5_structure_photo.jpg": figure_arm_photo,
        "statics_hanging_weights.png": figure_statics,
        "dynamics_plate_sand.png": figure_sand,
        "software_steps.png": figure_steps,
    }
    for name, build in outputs.items():
        build(HERE / name)
        print(HERE / name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
