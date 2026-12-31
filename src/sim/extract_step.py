"""Extract the FR5 STEP assembly into mesh files and record CAD properties."""

import json
import os
import sys
from pathlib import Path

freecad_lib = os.environ.get("FREECAD_LIB")
if freecad_lib:
    sys.path.insert(0, freecad_lib)
import FreeCAD
import MeshPart
import numpy as np
import Part
from OCC.Core.Bnd import Bnd_OBB
from OCC.Core.BRepBndLib import brepbndlib
from OCC.Core.BRepMesh import BRepMesh_IncrementalMesh
from OCC.Core.STEPControl import STEPControl_Reader
from OCC.Core.TopoDS import TopoDS_Iterator


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "assets"
SOURCE_DIR = Path(
    os.environ.get("FR5_STEP_DIR", ROOT / "assets" / "step")
)
ARM_PATH = Path(os.environ.get("FR5_ARM_STEP", SOURCE_DIR / "FR5-V6.0 Model.STEP"))
BASE_PATH = Path(
    os.environ.get(
        "FR5_BASE_STEP",
        SOURCE_DIR / "FR5基座模型-上海交大-70cm高-V20260410.STEP",
    )
)


def load_occt(path):
    reader = STEPControl_Reader()
    if reader.ReadFile(str(path)) != 1 or not reader.TransferRoots():
        raise RuntimeError("OpenCASCADE could not read " + str(path))
    root = reader.OneShape()
    BRepMesh_IncrementalMesh(root, 0.5, False, 0.35, True).Perform()
    return root


def occt_children(root):
    iterator = TopoDS_Iterator(root)
    children = []
    while iterator.More():
        children.append(iterator.Value())
        iterator.Next()
    return children


def export_shape(name, shape, occt_shape):
    mesh = MeshPart.meshFromShape(
        Shape=shape,
        LinearDeflection=0.5,
        AngularDeflection=0.35,
        Relative=False,
    )
    mesh.write(str(OUTPUT / (name + ".stl")))
    solids = shape.Solids
    volume = sum(solid.Volume for solid in solids)
    center = [
        sum(solid.Volume * getattr(solid.CenterOfMass, axis) for solid in solids) / volume / 1000
        for axis in "xyz"
    ]
    box = Bnd_OBB()
    brepbndlib.AddOBB(occt_shape, box, True, False, True)
    if box.IsVoid():
        raise ValueError("OpenCASCADE returned an empty bounding box for " + name)
    center_point = box.Center()
    directions = (box.XDirection(), box.YDirection(), box.ZDirection())
    axes = np.array([[axis.X(), axis.Y(), axis.Z()] for axis in directions]).T
    found = {
        "name": name,
        "volume_m3": volume / 1e9,
        "center_m": center,
        "triangles": mesh.CountFacets,
        "obb_center_m": [center_point.X() / 1000, center_point.Y() / 1000, center_point.Z() / 1000],
        "obb_axes": axes.tolist(),
        "obb_half_m": [box.XHSize() / 1000, box.YHSize() / 1000, box.ZHSize() / 1000],
    }
    if name == "child7":
        # OpenCASCADE lays the box of this disc askew and 7 mm too thick, so that it seemed to touch the forearm
        # 37 mm away when the sand plate leans; along its own axes the box fits.
        bounds = mesh.BoundBox
        low, high = np.array([bounds.XMin, bounds.YMin, bounds.ZMin]), np.array([bounds.XMax, bounds.YMax, bounds.ZMax])
        found.update(obb_center_m=((low + high) / 2000).tolist(), obb_axes=np.eye(3).tolist(),
                     obb_half_m=((high - low) / 2000).tolist(),
                     disc_radius_m=max(np.hypot(point.x - bounds.Center.x, point.y - bounds.Center.y) for point in mesh.Points) / 1000)
    return found


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    arm = Part.read(str(ARM_PATH))
    children = arm.childShapes()
    if len(children) != 7:
        raise ValueError("Expected seven top-level FR5 components, got %d" % len(children))
    base = Part.read(str(BASE_PATH))
    arm_occt = occt_children(load_occt(ARM_PATH))
    if len(arm_occt) != len(children):
        raise ValueError("FreeCAD and OpenCASCADE disagree on arm component count")
    base_occt = load_occt(BASE_PATH)
    metadata = {
        "arm_source": str(ARM_PATH),
        "base_source": str(BASE_PATH),
        "arm_volume_m3": arm.Volume / 1e9,
        "obb_method": "OpenCASCADE BRepBndLib.AddOBB; child7 along the axes of the part",
        "base": export_shape("base", base, base_occt),
        "children": [export_shape("child%d" % (i + 1), child, arm_occt[i]) for i, child in enumerate(children)],
    }
    (OUTPUT / "geometry.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
