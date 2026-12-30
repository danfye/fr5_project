// Experiment 3 in the 3D view: the push plate below the force sensor, the sand box in front of the arm with its
// sand, the forces of the sand on the plate, and the sand of the simulation as particles. The plate is placed in
// the sensor frame S (z_s along the plate to its tip, x_s out of its front face) and moves with the last link;
// everything else stands in the frame B of the box (x the direction of the push, z up, origin on the flat sand
// above the tip where the push begins). Metres.

import * as THREE from "three";
import { h, tex } from "./ui.js";
import { disposeAll } from "./plate3d.js";

const COLORS = { plate: 0xaab6c4, weight: 0xc2a36b, wanted: 0x3d6fa8, sand: 0xd9c49e, wall: 0x8fa3b8, wallEdge: 0x64748b, force: 0x1f3a5f };
const LOWER = 0.006;                    // the bent end sits this far below the face of the sensor
const WEIGHT = { radius: 0.024, height: 0.062, below: 0.012 };      // it hangs on a cord, clear of the tip
const ARROW = { longest: 0.115, shortest: 0.045, push: 0.075 };
const CLOSE_UP = { ahead: 0.04, above: 0.27 };      // what is framed beyond the box

/** Speed colours of the particles, from sand at rest to the fastest: [share, r, g, b]. Also the bar of the legend. */
const RAMP = [[0, 217, 196, 158], [0.12, 176, 203, 187], [0.42, 62, 152, 186], [0.8, 27, 78, 140], [1, 19, 45, 96]];
export const SPEED_GRADIENT = `linear-gradient(90deg, ${RAMP.map(([at, ...rgb]) => `rgb(${rgb.join(",")}) ${100 * at}%`).join(", ")})`;

export class PushModel {
  /** `shape`: the shape of GET /api/scene for the push plate; `scene`: the Scene3D that draws arrows and labels. */
  constructor(scene, shape) {
    this.kind = "push";
    this.scene = scene;
    this.shape = shape;
    this.labels = [];
    this.cut = false;
    this.plane = new THREE.Plane();
    this.clipped = [];

    this.group = new THREE.Group();             // in S, on the last link
    this.group.matrixAutoUpdate = false;
    this.group.matrix.fromArray(shape.matrix);
    this.group.add(this.buildPlate(shape.plate));
    this.weights = new THREE.Group();
    this.group.add(this.weights);

    this.box = new THREE.Group();               // in B, in the room
    this.box.matrixAutoUpdate = false;
    this.box.matrix.fromArray(shape.box.matrix);
    this.box.updateMatrixWorld(true);
    this.side = this.outside();
    this.buildBox(shape.box);
    this.forces = new THREE.Group();
    this.axes = new THREE.Group();
    this.box.add(this.forces, this.axes);
    this.points = {};
    this.buildAxes(shape.box);
    for (const [key, symbol] of [["H", "H"], ["V", "V"]]) {
      this.label(tex(symbol), key, "lbl-system", () => !!this.points[key], { priority: 1 });
    }
    this.updatePlane();
  }

  /** On the last link the plate; in the room the box. */
  attach(link, world) {
    link.add(this.group);
    world.add(this.box);
    this.updatePlane();
  }

  dispose() {
    this.setSand(null);
    for (const label of this.labels) this.scene.removeLabel(label);
    for (const group of [this.group, this.box]) {
      disposeAll(group);
      group.removeFromParent();
    }
  }

  setVisible(on) {
    this.group.visible = this.box.visible = on;
  }

  /** The side of the box, along its y axis, that faces away from the arm: from there one looks at the push. */
  outside() {
    const y = new THREE.Vector3().setFromMatrixColumn(this.box.matrixWorld, 1);
    const at = new THREE.Vector3().setFromMatrixPosition(this.box.matrixWorld);
    const base = this.scene.sceneJson?.frames?.base?.origin || [0, 0, 0];
    return y.dot(at.sub(new THREE.Vector3(...base))) >= 0 ? 1 : -1;
  }

  /** A direction of B in the room. */
  direction(x, y, z) {
    return new THREE.Vector3(x, y, z).transformDirection(this.box.matrixWorld);
  }

  // ---------------------------------------------------------------- plate and box
  metal(color) {
    const material = new THREE.MeshStandardMaterial({ color, metalness: 0.3, roughness: 0.45, side: THREE.DoubleSide });
    this.clipped.push(material);
    return material;
  }

  block(size, centre, material, edge = 0x4b5563, opacity = 0.6) {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(...size), material);
    mesh.position.set(...centre);
    const line = new THREE.LineBasicMaterial({ color: edge, transparent: true, opacity });
    this.clipped.push(line);
    mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry), line));
    mesh.castShadow = mesh.receiveShadow = true;
    return mesh;
  }

  /** One strip, its upper end bent back and screwed to the sensor. */
  buildPlate({ width, length, thickness, fold }) {
    const group = new THREE.Group();
    const material = this.metal(COLORS.plate);
    group.add(this.block([thickness, width, length - LOWER], [-thickness / 2, 0, (length + LOWER) / 2], material),
      this.block([fold, width, thickness], [-fold / 2, 0, LOWER + thickness / 2], material),
      this.block([fold, width * 0.6, LOWER], [-fold / 2, 0, LOWER / 2], this.metal(0x5b6674)));
    return group;
  }

  buildBox({ length, width, height, sand_depth: depth, start, wall }) {
    const glass = new THREE.MeshStandardMaterial({ color: COLORS.wall, transparent: true, opacity: 0.2, depthWrite: false, roughness: 0.4, side: THREE.DoubleSide });
    this.clipped.push(glass);
    const middle = length / 2 - start;
    const z = height / 2 - depth;
    const walls = [
      [[wall, width + 2 * wall, height], [-start - wall / 2, 0, z]], [[wall, width + 2 * wall, height], [length - start + wall / 2, 0, z]],
      [[length, wall, height], [middle, -(width + wall) / 2, z]], [[length, wall, height], [middle, (width + wall) / 2, z]],
      [[length + 2 * wall, width + 2 * wall, wall], [middle, 0, -depth - wall / 2]],
    ].map(([size, centre]) => this.block(size, centre, glass, COLORS.wallEdge, 0.75));
    for (const mesh of walls) {
      mesh.castShadow = false;
      mesh.renderOrder = 2;
    }
    this.box.add(...walls);
    // The sand as one block, halved when the box is cut open.
    const sand = new THREE.MeshStandardMaterial({ color: COLORS.sand, roughness: 1, emissive: COLORS.sand, emissiveIntensity: 0.18 });
    this.bed = new THREE.Mesh(new THREE.BoxGeometry(length - 0.001, 1, depth), sand);
    this.bed.position.set(middle, 0, -depth / 2);
    this.bed.receiveShadow = true;
    this.width = width - 0.001;
    this.box.add(this.bed);
  }

  buildAxes({ length, start, width }) {
    const at = new THREE.Vector3(length - start - 0.13, this.side * (width / 2 + 0.05), 0.03);
    this.axes.add(this.scene.arrow(at, new THREE.Vector3(1, 0, 0), ARROW.push, COLORS.force));
    this.points.push = at.clone().add(new THREE.Vector3(ARROW.push / 2, 0, 0.045));
    this.label("推进方向", "push", "lbl-push", () => true, { priority: 1 }, this.axes);
  }

  label(text, key, cls, visible, options, group = this.box) {
    this.labels.push(this.scene.addLabel(text, () => group.localToWorld(this.points[key].clone()), cls,
      () => this.box.visible && visible(), options));
  }

  // ---------------------------------------------------------------- the cut
  updatePlane() {
    this.box.updateMatrixWorld(true);
    const normal = this.direction(0, -this.side, 0);
    this.plane.setFromNormalAndCoplanarPoint(normal, new THREE.Vector3().setFromMatrixPosition(this.box.matrixWorld));
    this.halve();
  }

  /** Everything in front of the middle plane of the push is taken away. */
  setCut(on) {
    if (on === this.cut) return;
    this.cut = on;
    for (const material of this.clipped) {
      material.clippingPlanes = on ? [this.plane] : null;
      material.needsUpdate = true;
    }
    this.halve();
    this.sand?.setCut(on ? this.side : 0);
    this.axes.position.y = on ? (-this.side * this.width) / 2 : 0;        // stays in front of what is left
    this.scene.dirty = true;
  }

  halve() {
    this.bed.scale.y = this.cut ? this.width / 2 : this.width;
    this.bed.position.y = this.cut ? (-this.side * this.width) / 4 : 0;
  }

  // ---------------------------------------------------------------- forces and weight
  /** H and V on the plate (N) with the point of action `height` over the tip; `at`: the tip in B; null clears them. */
  setForces(force, { at = [0, 0], rake = 90, height = 0 } = {}) {
    disposeAll(this.forces);
    this.points.H = this.points.V = null;
    if (force) {
      const back = height / Math.tan((rake * Math.PI) / 180);
      const point = new THREE.Vector3(at[0] - back, 0, at[1] + height);
      const most = Math.max(Math.abs(force.H), Math.abs(force.V), 1e-9);
      for (const [key, x, z] of [["H", -Math.sign(force.H), 0], ["V", 0, Math.sign(force.V)]]) {
        const share = Math.abs(force[key]) / most;
        if (share < 0.02) continue;
        const size = ARROW.shortest + (ARROW.longest - ARROW.shortest) * share;
        const d = new THREE.Vector3(x, 0, z);
        this.forces.add(this.scene.arrow(point, d, size, COLORS.force));
        this.points[key] = point.clone().addScaledVector(d, size + 0.014);
      }
    }
    this.scene.dirty = true;
  }

  /** The weight of the self check on its cord, which leaves the plate at the back, `hole` m below the sensor; `wanted`: still to be hung. */
  setWeight(mass, hole, rake, wanted) {
    disposeAll(this.weights);
    if (mass) {
      const size = Math.cbrt(Math.min(1, mass));
      const material = new THREE.MeshStandardMaterial(wanted
        ? { color: COLORS.wanted, transparent: true, opacity: 0.55, depthWrite: false } : { color: COLORS.weight, metalness: 0.45, roughness: 0.4 });
      const hang = new THREE.Group();
      const part = (radius, from, to) => {
        const mesh = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, to - from, 36), material);
        mesh.position.y = -(from + to) / 2;
        mesh.castShadow = !wanted;
        return mesh;
      };
      const angle = (rake * Math.PI) / 180;         // straight down, seen from the plate
      const cord = (this.shape.plate.length - hole) * Math.sin(angle) + WEIGHT.below;
      hang.add(part(0.0015, 0, cord), part(WEIGHT.radius * size, cord, cord + WEIGHT.height * size));
      hang.quaternion.setFromUnitVectors(new THREE.Vector3(0, -1, 0), new THREE.Vector3(-Math.cos(angle), 0, Math.sin(angle)));
      hang.position.set(-this.shape.plate.thickness, 0, hole);
      this.weights.add(hang);
    }
    this.scene.dirty = true;
  }

  // ---------------------------------------------------------------- particles
  /** `sand`: SandCloud, or null for the flat bed. */
  setSand(sand) {
    if (this.sand === sand) return;
    if (this.sand) this.box.remove(this.sand.points);
    this.sand = sand;
    this.bed.visible = !sand;
    if (sand) {
      this.box.add(sand.points);
      sand.setCut(this.cut ? this.side : 0);
    }
    this.scene.dirty = true;
  }

  showSand(frame) {
    this.sand?.show(frame);
    this.scene.dirty = true;
  }

  // ---------------------------------------------------------------- the camera
  /** The view directions of this experiment look at the box: from outside, from ahead, from above. */
  views() {
    const s = this.side;
    return {
      iso: { dir: this.direction(0.62, s, 0.62), up: new THREE.Vector3(0, 1, 0) },
      front: { dir: this.direction(0, s, 0.05), up: new THREE.Vector3(0, 1, 0) },
      side: { dir: this.direction(1, 0, 0.08), up: new THREE.Vector3(0, 1, 0) },
      top: { dir: this.direction(0, 0, 1), up: this.direction(0, -s, 0) },
    };
  }

  /** The corners of what the close-up shows, in the room. */
  corners() {
    const { length, width, sand_depth: depth, start } = this.shape.box;
    const points = [];
    for (const x of [-start, length - start - 0.1 + CLOSE_UP.ahead]) for (const y of [-width / 2, width / 2]) {
      points.push(new THREE.Vector3(x, y, -depth), new THREE.Vector3(x, y, 0.03));
    }
    for (const x of [-0.06, 0.12]) points.push(new THREE.Vector3(x, 0, CLOSE_UP.above));
    return points.map((point) => this.box.localToWorld(point));
  }
}

const VERTEX = `
  attribute vec4 grain;
  uniform vec3 origin; uniform float span, size, height, cut, spacing;
  uniform vec3 ramp[${RAMP.length}]; uniform float stops[${RAMP.length}];
  varying vec3 tint;
  void main() {
    vec3 place = origin + grain.xyz * span;
    vec4 seen = modelViewMatrix * vec4(place, 1.0);
    gl_Position = projectionMatrix * seen;
    if (cut * place.y > 0.6 * spacing) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
    gl_PointSize = max(1.5, height * projectionMatrix[1][1] * size / -seen.z);
    tint = ramp[0];
    for (int i = 1; i < ${RAMP.length}; i++) tint = mix(tint, ramp[i], clamp((grain.w - stops[i - 1]) / (stops[i] - stops[i - 1]), 0.0, 1.0));
  }`;
const FRAGMENT = `
  varying vec3 tint;
  void main() {
    vec2 p = 2.0 * gl_PointCoord - 1.0;
    float r = dot(p, p);
    if (r > 1.0) discard;
    vec3 normal = vec3(p.x, -p.y, sqrt(1.0 - r));
    float light = 0.72 + 0.34 * max(0.0, dot(normal, normalize(vec3(0.35, 0.75, 0.55))));
    gl_FragColor = vec4(tint * light, 1.0);
  }`;

/** The sand of one simulated push: frames of particles read as they were stored (fr5lab…dynamics.library). */
export class SandCloud {
  /** `spec`: the sand of the simulation series; `buffer`: its file. */
  constructor(spec, buffer) {
    this.count = spec.count;
    this.frames = spec.strokes_mm.length;
    this.values = new Uint16Array(buffer);
    if (this.values.length !== 4 * this.count * this.frames) throw new Error("沙粒数据不完整");
    this.attribute = new THREE.BufferAttribute(this.values.slice(0, 4 * this.count), 4, true);
    this.attribute.setUsage(THREE.DynamicDrawUsage);
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("grain", this.attribute);
    geometry.setDrawRange(0, this.count);       // no "position": three.js would draw no more than that holds
    this.material = new THREE.ShaderMaterial({
      vertexShader: VERTEX, fragmentShader: FRAGMENT,
      uniforms: {
        origin: { value: new THREE.Vector3(...spec.origin_m) }, span: { value: spec.span_m }, spacing: { value: 2 * spec.radius_m },
        size: { value: 1.25 * spec.radius_m }, height: { value: 600 }, cut: { value: 0 },
        ramp: { value: RAMP.map(([, r, g, b]) => new THREE.Vector3(r / 255, g / 255, b / 255)) }, stops: { value: RAMP.map(([at]) => at) },
      },
    });
    this.points = new THREE.Points(geometry, this.material);
    this.points.frustumCulled = false;
    this.points.onBeforeRender = (renderer) => {
      this.material.uniforms.height.value = renderer.domElement.height;
    };
    this.frame = 0;
  }

  show(frame) {
    const index = Math.max(0, Math.min(this.frames - 1, frame));
    if (index === this.frame) return;
    this.frame = index;
    this.attribute.array.set(this.values.subarray(4 * this.count * index, 4 * this.count * (index + 1)));
    this.attribute.needsUpdate = true;
  }

  setCut(side) {
    this.material.uniforms.cut.value = side;
  }

  dispose() {
    this.points.geometry.dispose();
    this.material.dispose();
  }
}

/** The bar that says what the colours mean, for the corner of the 3D view. */
export function speedLegend(fastestMmS) {
  return h("div.vp-speed", h("span", "沙粒速度 (mm/s)"), h("span.vp-speed-bar", { style: { background: SPEED_GRADIENT } }),
    h("span.vp-speed-ends", h("span", "0"), h("span", String(Math.round(fastestMmS)))));
}
