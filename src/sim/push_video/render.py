"""Render one simulated push with Blender (4.5, Cycles). Runs inside Blender:

    blender -b --factory-startup -P render.py -- --scene scene.json --frames <run>/out/frames \
        --assets src/sim/assets --view overview --out png_overview [--first 0 --last 100 --step 1]

Views: ``overview`` shows arm, plate and box with the sand in its own colour; ``section`` cuts the box
in the middle plane (y = 0) and colours the grains by their speed. A grain is a sphere of half the
particle spacing; every particle is drawn. scene.json comes from scene.py beside this file.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

SAND = np.array([0.80, 0.68, 0.48])
# Speed as a share of the push speed: grey sand at rest, through orange, to dark red.
SPEED_STOPS = (0.0, 0.15, 0.45, 1.0)
SPEED_COLORS = np.array([[0.62, 0.60, 0.55], [0.93, 0.76, 0.36], [0.87, 0.33, 0.10], [0.36, 0.02, 0.05]])


def options():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", type=Path, required=True)
    parser.add_argument("--frames", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--view", choices=("overview", "section"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--last", type=int, default=10 ** 6)
    parser.add_argument("--step", type=int, default=1)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--samples", type=int, default=96)
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1:])


def material(name, color, roughness=0.5, metallic=0.0, alpha=1.0):
    item = bpy.data.materials.new(name)
    item.use_nodes = True
    shader = item.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1.0)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Alpha"].default_value = alpha
    return item


def grain_material():
    item = material("grains", (1, 1, 1), roughness=0.9)
    nodes, links = item.node_tree.nodes, item.node_tree.links
    color = nodes.new("ShaderNodeAttribute")
    color.attribute_name = "grain_color"
    links.new(color.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])
    return item


def add_mesh(name, vertices, faces, look, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in vertices], [], faces)
    mesh.update()
    item = bpy.data.objects.new(name, mesh)
    item.data.materials.append(look)
    bpy.context.collection.objects.link(item)
    if smooth:
        mesh.shade_smooth()
    return item


def add_box(name, low, high, look):
    x, y, z = zip(low, high)
    corners = [(x[i], y[j], z[k]) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    return add_mesh(name, corners, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], look)


def add_prism(name, outline_xz, y_low, y_high, look):
    """A profile in the x-z plane drawn out along y."""
    n = len(outline_xz)
    corners = [(x, y, z) for y in (y_low, y_high) for x, z in outline_xz]
    sides = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    return add_mesh(name, corners, [tuple(range(n))[::-1], tuple(range(n, 2 * n))] + sides, look)


def point_nodes(radius, look):
    """Vertices become spheres, which Cycles renders without meshing them."""
    group = bpy.data.node_groups.new("grains", "GeometryNodeTree")
    group.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    group.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    start, end = group.nodes.new("NodeGroupInput"), group.nodes.new("NodeGroupOutput")
    points, paint = group.nodes.new("GeometryNodeMeshToPoints"), group.nodes.new("GeometryNodeSetMaterial")
    points.inputs["Radius"].default_value = radius
    paint.inputs["Material"].default_value = look
    group.links.new(start.outputs[0], points.inputs["Mesh"])
    group.links.new(points.outputs[0], paint.inputs["Geometry"])
    group.links.new(paint.outputs[0], end.inputs[0])
    return group


def read_frame(path):
    raw = path.read_bytes()
    count = int(np.frombuffer(raw, np.int32, 1)[0])
    return np.frombuffer(raw, np.float32, count * 14, 28).reshape(count, 14)


def to_linear(color):
    """sRGB, as the colours above and the colour bar are given, to the linear values Cycles wants."""
    color = np.asarray(color)
    return np.where(color <= 0.04045, color / 12.92, ((color + 0.055) / 1.055) ** 2.4)


class Sand:
    def __init__(self, first, view, speed, spacing):
        self.view, self.speed = view, speed
        # The choice is made once, on the first frame, so no grain appears or vanishes later.
        self.keep = first[:, 1] > 0 if view == "section" else np.ones(len(first), bool)
        count = int(self.keep.sum())
        self.shade = np.random.default_rng(3).uniform(0.78, 1.12, count)[:, None]
        self.mesh = bpy.data.meshes.new("sand")
        self.mesh.vertices.add(count)
        self.mesh.attributes.new("grain_color", "FLOAT_COLOR", "POINT")
        self.item = bpy.data.objects.new("sand", self.mesh)
        bpy.context.collection.objects.link(self.item)
        self.item.modifiers.new("grains", "NODES").node_group = point_nodes(spacing / 2, grain_material())

    def show(self, table):
        table = table[self.keep]
        self.mesh.vertices.foreach_set("co", table[:, :3].astype(np.float32).ravel())
        if self.view == "section":
            share = np.clip(np.linalg.norm(table[:, 3:6], axis=1) / self.speed, 0, 1)
            color = np.column_stack([np.interp(share, SPEED_STOPS, SPEED_COLORS[:, k]) for k in range(3)])
            color = to_linear(color)
        else:
            color = to_linear(SAND) * self.shade
        rgba = np.ones((len(table), 4), np.float32)
        rgba[:, :3] = color
        self.mesh.attributes["grain_color"].data.foreach_set("color", rgba.ravel())
        self.mesh.update()


def add_tool(scene, view):
    """Plate with its fold and the sensor, about the tip; they only translate."""
    plate, sensor, alpha = scene["plate"], scene["sensor"], math.radians(scene["rake_deg"])
    along, back = np.array([-math.cos(alpha), math.sin(alpha)]), np.array([-math.sin(alpha), -math.cos(alpha)])
    length, thick = plate["length"], plate["thickness"]
    across = np.array([-thick / math.sin(alpha), 0.0])                 # the simulated plate has a level underside
    top = length * along
    outline = [np.zeros(2), top, top + thick * back, across]
    fold = [top, top + plate["fold"] * back, top + plate["fold"] * back - plate["fold_thickness"] * along,
            top - plate["fold_thickness"] * along]
    metal = material("plate", (0.50, 0.55, 0.62), roughness=0.35, metallic=0.6)
    y_low, y_high = (0.0 if view == "section" else -plate["width"] / 2), plate["width"] / 2
    items = [add_prism("plate", outline, y_low, y_high, metal), add_prism("fold", fold, y_low, y_high, metal)]
    if view == "overview":
        bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=sensor["diameter"] / 2, depth=sensor["thickness"])
        cylinder = bpy.context.object
        cylinder.data.materials.append(material("sensor", (0.03, 0.10, 0.28), roughness=0.4, metallic=0.2))
        middle = (length + sensor["thickness"] / 2) * along
        cylinder.data.transform(Matrix.Translation((middle[0], 0, middle[1])) @ Matrix.Rotation(alpha - math.pi / 2, 4, "Y"))
        items.append(cylinder)
    return items


def add_container(scene, view):
    box, wall = scene["box"], 0.006
    x0, x1 = box["back"], box["back"] + box["length"]
    y0, y1 = (0.0 if view == "section" else -box["width"] / 2), box["width"] / 2
    z0, z1 = -box["sand_depth"], box["height"] - box["sand_depth"]
    clear = material("clear", (0.80, 0.90, 0.95), roughness=0.05, alpha=0.08)
    solid = material("floor", (0.55, 0.58, 0.62), roughness=0.5)
    add_box("bottom", (x0 - wall, y0, z0 - wall), (x1 + wall, y1 + wall, z0), solid)
    side = solid if view == "section" else clear
    add_box("left", (x0 - wall, y0, z0), (x0, y1, z1), side)
    add_box("right", (x1, y0, z0), (x1 + wall, y1, z1), side)
    add_box("rear", (x0 - wall, y1, z0), (x1 + wall, y1 + wall, z1), clear)
    if view == "overview":
        add_box("front", (x0 - wall, y0 - wall, z0), (x1 + wall, y0, z1), clear)
        rim = material("rim", (0.40, 0.45, 0.50), roughness=0.4)
        for y in (y0 - wall, y1):
            add_box("rim", (x0 - wall, y, z1), (x1 + wall, y + wall, z1 + 0.003), rim)
        for x in (x0 - wall, x1):
            add_box("rim", (x, y0, z1), (x + wall, y1, z1 + 0.003), rim)
            for y in (y0 - wall, y1):
                add_box("post", (x, y, z0), (x + wall, y + wall, z1), rim)
        top = z0 - wall
        add_box("table", (x0 - 0.12, y0 - 0.10, top - 0.03), (x1 + 0.12, y1 + 0.08, top), material("table", (0.72, 0.70, 0.66)))
        floor = scene["mount"][2] - 0.622 - 0.01
        for x in (x0 - 0.09, x1 + 0.06):
            for y in (y0 - 0.07, y1 + 0.02):
                add_box("leg", (x, y, floor), (x + 0.03, y + 0.03, top - 0.03), material("leg", (0.35, 0.36, 0.38)))
        return floor
    return z0 - wall - 0.001


def add_arm(assets):
    links = []
    for name in ["base"] + [f"child{i}" for i in range(1, 8)]:
        bpy.ops.wm.stl_import(filepath=str(assets / f"{name}.stl"))
        item = bpy.context.object
        item.data.transform(Matrix.Scale(0.001, 4) @ item.matrix_world)       # mm; the poses are set per frame
        light = name != "base"
        item.data.materials.clear()
        item.data.materials.append(material(name, (0.62, 0.64, 0.66) if light else (0.30, 0.33, 0.37), roughness=0.35))
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
        links.append(item)
    return links


def look_at(item, place, target):
    item.location = place
    item.rotation_euler = (Vector(target) - Vector(place)).to_track_quat("-Z", "Y").to_euler()


def add_camera_and_light(view, floor, ratio):
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.93, 0.95, 0.97, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.5
    bpy.context.scene.world = world
    add_mesh("ground", [(-90, -90, floor), (90, -90, floor), (90, 90, floor), (-90, 90, floor)], [(0, 1, 2, 3)],
             material("ground", (0.80, 0.82, 0.84), roughness=0.9))
    for place, strength, softness in (((-1.3, -1.0, 2.2), 1.7, 12), ((1.8, -1.6, 1.6), 0.6, 30)):
        lamp = bpy.data.lights.new("sun", "SUN")
        lamp.energy, lamp.angle = strength, math.radians(softness)
        item = bpy.data.objects.new("sun", lamp)
        look_at(item, place, (0, 0, 0))
        bpy.context.collection.objects.link(item)
    lens = bpy.data.cameras.new("camera")
    camera = bpy.data.objects.new("camera", lens)
    bpy.context.collection.objects.link(camera)
    if view == "overview":
        lens.sensor_fit, lens.angle_y = "VERTICAL", math.radians(31 if ratio >= 1 else 38)
        look_at(camera, (0.98, -1.50, 0.98), (0.13, 0.14, 0.14) if ratio >= 1 else (0.13, 0.14, 0.14))
    else:
        lens.type = "ORTHO"
        lens.ortho_scale = 0.56 if ratio >= 1 else 0.56 / ratio
        look_at(camera, (0.15, -1.5, 0.60), (0.15, 0.0, -0.004))
    bpy.context.scene.camera = camera


def set_render(args):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "OPTIX"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type == "OPTIX"
    assert any(device.use for device in preferences.devices), "no OptiX device"
    scene.cycles.device = "GPU"
    scene.cycles.samples = args.samples
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPTIX"
    scene.cycles.max_bounces = 6
    scene.cycles.transparent_max_bounces = 12
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = args.width, args.height
    scene.render.resolution_percentage = 100
    scene.render.threads_mode, scene.render.threads = "FIXED", 4
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"


def main():
    args = options()
    scene = json.loads(args.scene.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    for item in list(bpy.data.objects):
        bpy.data.objects.remove(item)
    set_render(args)
    first = read_frame(args.frames / scene["frames"][0]["file"])
    sand = Sand(first, args.view, scene["speed"], scene["spacing"])
    tool = add_tool(scene, args.view)
    floor = add_container(scene, args.view)
    arm = add_arm(args.assets) if args.view == "overview" else []
    add_camera_and_light(args.view, floor, args.width / args.height)
    for index in range(args.first, min(args.last, len(scene["frames"]) - 1) + 1, args.step):
        target = args.out / f"{index:04d}.png"
        if target.exists():
            continue
        frame = scene["frames"][index]
        sand.show(read_frame(args.frames / frame["file"]))
        for item in tool:
            item.location = frame["tip"]
        for item, matrix in zip(arm, frame["links"]):
            item.matrix_world = Matrix(matrix)
        bpy.context.scene.render.filepath = str(target.with_suffix(".part.png"))
        bpy.ops.render.render(write_still=True)
        target.with_suffix(".part.png").rename(target)


main()
