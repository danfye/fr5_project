// Experiment 1 in the 3D view: the perforated plate below the force sensor, the weights hanging from it, the
// axes of the sensor and the force system drawn as arrows. Everything is placed in the sensor frame S
// (origin O_s on the lower face of the sensor, z_s out of the arm, metres), which moves with the last link.

import * as THREE from "three";
import { h, tex } from "./ui.js";

// Heights along z_s and sizes in m. The weights are drawn as brass-like cylinders of the right proportion.
const ADAPTER = { radius: 0.024, to: 0.022 };
const PLATE = { from: 0.022, thickness: 0.005, hole: 0.003 };
const HOOK = 0.036;
const KILOGRAM = { radius: 0.024, height: 0.062 };
const ARROW = { force: 0.125, moment: 0.085, axis: 0.115 };
const COLORS = { plate: 0xb9c3cf, adapter: 0x5b6674, weight: 0xc2a36b, wanted: 0x3d6fa8, system: 0x1f3a5f, resultant: 0x7a1fa2 };
const FRAME = { reach: 0.08, from: -0.03, to: 0.13 };      // what the close-up shows, about the axis of the sensor
const AXIS_BESIDE_SYSTEM = 0.55;    // the axes step back when a force system is drawn

export class PlateModel {
  /** `spec`: the shape of GET /api/scene; `scene`: the Scene3D that draws arrows and labels. */
  constructor(scene, spec) {
    this.kind = "holes";
    this.scene = scene;
    this.shape = spec;
    this.labels = [];
    this.group = new THREE.Group();
    this.group.matrixAutoUpdate = false;
    this.group.matrix.fromArray(spec.matrix);
    this.group.add(this.disc(ADAPTER.radius, 0, ADAPTER.to, COLORS.adapter), this.plate(spec));
    this.axes = new THREE.Group();
    this.weights = new THREE.Group();
    this.system = new THREE.Group();
    this.group.add(this.axes, this.weights, this.system);
    this.loads = [];
    this.points = {};               // where the labels are, in S
    this.directions = {};
    this.buildAxes();
    for (const [key, text, cls] of [["force", tex("\\vec F_{\\mathrm R}"), "lbl-system"], ["moment", tex("\\vec M"), "lbl-system"],
      ["resultant", "C", "lbl-resultant"]]) {
      this.label(text, key, cls, () => !!this.points[key], { priority: 1 });
    }
  }

  attach(link) {
    link.add(this.group);
  }

  dispose() {
    for (const label of this.labels) this.scene.removeLabel(label);
    disposeAll(this.group);
    this.group.removeFromParent();
  }

  setVisible(on) {
    this.group.visible = on;
  }

  /** A cylinder about an axis along z_s. */
  disc(radius, from, to, color, metalness = 0.3) {
    const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, to - from, 40),
      new THREE.MeshStandardMaterial({ color, metalness, roughness: 0.45 }));
    mesh.rotation.x = Math.PI / 2;
    mesh.position.z = (from + to) / 2;
    mesh.castShadow = mesh.receiveShadow = true;
    return mesh;
  }

  plate(spec) {
    const half = spec.edge_mm / 2000;
    const shape = new THREE.Shape([[-half, -half], [half, -half], [half, half], [-half, half]].map(([x, y]) => new THREE.Vector2(x, y)));
    for (const [x, y] of spec.holes) {
      shape.holes.push(new THREE.Path().absarc(x / 1000, y / 1000, PLATE.hole, 0, 2 * Math.PI, true));
    }
    const geometry = new THREE.ExtrudeGeometry(shape, { depth: PLATE.thickness, bevelEnabled: false, curveSegments: 10 });
    const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({
      color: COLORS.plate, metalness: 0.25, roughness: 0.5, transparent: true, opacity: 0.88,
    }));
    mesh.position.z = PLATE.from;
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 40),
      new THREE.LineBasicMaterial({ color: 0x4b5563, transparent: true, opacity: 0.55 })));
    return mesh;
  }

  buildAxes() {
    const origin = new THREE.Vector3();
    for (const [name, direction] of [["x", [1, 0, 0]], ["y", [0, 1, 0]], ["z", [0, 0, 1]]]) {
      const d = new THREE.Vector3(...direction);
      this.axes.add(this.scene.arrow(origin, d, ARROW.axis, this.scene.axisColor(name)));
      this.directions[name] = d;
      this.label([name, h("sub", "s")], name, `lbl-axis lbl-${name}`, () => this.axes.visible, { priority: 1, offset: name === "z" ? [16, 0] : [0, 0] });
    }
    this.points.origin = origin;
    this.sizeAxes(1);
    this.label(["O", h("sub", "s")], "origin", "lbl-origin", () => this.axes.visible, { priority: 2, offset: [-20, -14] });
  }

  label(text, key, cls, visible, options) {
    this.labels.push(this.scene.addLabel(text, () => this.group.localToWorld(this.points[key].clone()), cls, () => this.group.visible && visible(), options));
  }

  sizeAxes(scale) {
    this.axes.scale.setScalar(scale);
    for (const [name, d] of Object.entries(this.directions)) this.points[name] = d.clone().multiplyScalar(ARROW.axis * scale + 0.012);
  }

  setAxes(on) {
    this.axes.visible = on;
  }

  /** Weights [{hole: [x, y] in mm, mass_kg}]; `wanted`: they still have to be hung, drawn as outlines. */
  setLoads(loads, { wanted = false } = {}) {
    disposeAll(this.weights);
    this.loads = loads || [];
    for (const { hole: [x, y], mass_kg: mass } of this.loads) {
      const size = Math.cbrt(Math.min(1, mass));
      const radius = KILOGRAM.radius * size;
      const height = KILOGRAM.height * size * Math.max(1, mass);     // several weights on one hook
      const top = PLATE.from + PLATE.thickness + HOOK;
      const weight = new THREE.Group();
      weight.add(this.disc(0.0015, PLATE.from - 0.004, top, COLORS.adapter), this.disc(radius, top, top + height, COLORS.weight, 0.45));
      if (wanted) {
        for (const mesh of weight.children) {
          mesh.castShadow = false;
          Object.assign(mesh.material, { transparent: true, opacity: 0.3, depthWrite: false });
          mesh.material.color.setHex(COLORS.wanted);
        }
        const ring = new THREE.Mesh(new THREE.TorusGeometry(0.0075, 0.0016, 10, 28), new THREE.MeshBasicMaterial({ color: COLORS.wanted }));
        ring.position.z = PLATE.from - 0.001;
        weight.add(ring);
      }
      weight.position.set(x / 1000, y / 1000, 0);
      this.weights.add(weight);
    }
    this.scene.dirty = true;
  }

  /** Principal vector and moment at O_s, and the single resultant through `point` (mm); null clears them. */
  setSystem(wrench, point) {
    disposeAll(this.system);
    for (const key of ["force", "moment", "resultant"]) this.points[key] = null;
    this.sizeAxes(wrench ? AXIS_BESIDE_SYSTEM : 1);
    if (wrench) {
      const origin = new THREE.Vector3();
      const force = new THREE.Vector3(...wrench.slice(0, 3));
      const moment = new THREE.Vector3(...wrench.slice(3));
      if (force.length() > 1e-6) {
        const d = force.clone().normalize();
        this.system.add(this.scene.arrow(origin, d, ARROW.force, COLORS.system));
        this.points.force = d.clone().multiplyScalar(ARROW.force + 0.012);
        if (point) {
          const at = new THREE.Vector3(point[0] / 1000, point[1] / 1000, 0);
          this.system.add(this.scene.arrow(at, d, ARROW.force, COLORS.resultant), dot(at, COLORS.resultant));
          this.points.resultant = at.clone().addScaledVector(d, -0.014);
        }
      }
      if (moment.length() > 1e-3) {
        const d = moment.normalize();
        this.system.add(this.scene.arrow(origin, d, ARROW.moment, COLORS.system, 2));
        this.points.moment = d.clone().multiplyScalar(ARROW.moment + 0.014);
      }
    }
    this.scene.dirty = true;
  }

  /** The corners of what the close-up shows, in world coordinates. */
  corners() {
    const points = [];
    for (const x of [-FRAME.reach, FRAME.reach]) for (const y of [-FRAME.reach, FRAME.reach]) for (const z of [FRAME.from, FRAME.to]) {
      points.push(this.group.localToWorld(new THREE.Vector3(x, y, z)));
    }
    for (const name of ["x", "y"]) {      // with the ends of the axes, or the top view cuts one off
      points.push(this.group.localToWorld(this.directions[name].clone().multiplyScalar(ARROW.axis + 0.02)));
    }
    return points;
  }
}

function dot(position, color) {
  const mesh = new THREE.Mesh(new THREE.SphereGeometry(0.0045, 20, 14), new THREE.MeshBasicMaterial({ color, depthTest: false, transparent: true }));
  mesh.position.copy(position);
  mesh.renderOrder = 16;
  return mesh;
}

/** Free what a group has on the graphics card and empty it. */
export function disposeAll(group) {
  group.traverse((item) => {
    item.geometry?.dispose();
    item.material?.dispose();
  });
  group.clear();
}
