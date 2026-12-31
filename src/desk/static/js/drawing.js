// Drawing the solids of the 3D view as a technical drawing does: the visible outline as a thick line, the edges
// as thin ones. The outline is the solid once more, seen from the inside and a little larger on the screen, so that
// it needs no second picture and stays quick without a graphics card.

import * as THREE from "three";
import { SCENE } from "./theme.js";

const STEP = 2e-5;                      // m; corners closer than this are one
const EDGE_ANGLE = 32;                  // degrees between two faces from which their edge is drawn
const DETAIL = 0.012;                   // m; edges of screw heads, letters and small holes are left out

const pixel = { value: new THREE.Vector2(1, 1) };       // of the canvas, in the units of the picture (−1 … 1)
const outlineMaterial = new THREE.ShaderMaterial({
  side: THREE.BackSide,
  uniforms: { pixel, width: { value: SCENE.outline }, ink: { value: new THREE.Color(SCENE.ink) } },
  vertexShader: `
    attribute vec3 outward;
    uniform vec2 pixel; uniform float width;
    void main() {
      vec4 at = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      vec2 away = (normalMatrix * outward).xy;
      at.xy += away / max(length(away), 1e-4) * width * pixel * at.w;
      gl_Position = at;
    }`,
  fragmentShader: `
    uniform vec3 ink;
    void main() {
      gl_FragColor = vec4(ink, 1.0);
      #include <colorspace_fragment>
    }`,
});
const edgeMaterial = new THREE.LineBasicMaterial({ color: SCENE.ink, transparent: true, opacity: SCENE.edgeOpacity });

/** For the material of a solid that is drawn: its faces step back a little, so that the edges on them stay whole. */
export const EDGES_IN_FRONT = { polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 };

outlineMaterial.userData.shared = edgeMaterial.userData.shared = true;

/** The size of the canvas in px: the outline keeps its width when the window or the pane changes. */
export function setOutlineSize(width, height) {
  pixel.value.set(2 / width, 2 / height);
}

/** Adds outline and edges to a solid with triangles that do not share corners, as STL files have them. */
export function draw(mesh, { detail = DETAIL } = {}) {
  const { corner, count } = corners(mesh.geometry);
  const outline = new THREE.Mesh(outward(mesh.geometry, corner, count), outlineMaterial);
  mesh.add(outline, new THREE.LineSegments(edges(mesh.geometry, detail), edgeMaterial));
}

/** For every vertex the number of its corner, the same for all triangles that meet there. */
function corners(geometry) {
  const at = geometry.getAttribute("position");
  if (!geometry.boundingBox) geometry.computeBoundingBox();
  const { min } = geometry.boundingBox;
  const known = new Map();
  const corner = new Uint32Array(at.count);
  for (let i = 0; i < at.count; i++) {
    const key = Math.round((at.getX(i) - min.x) / STEP) + 2 ** 17 * (Math.round((at.getY(i) - min.y) / STEP) + 2 ** 17 * Math.round((at.getZ(i) - min.z) / STEP));
    let number = known.get(key);
    if (number === undefined) known.set(key, number = known.size);
    corner[i] = number;
  }
  return { corner, count: known.size };
}

/** The solid with the mean direction of the faces at each corner, along which the outline moves out. */
function outward(geometry, corner, count) {
  const at = geometry.getAttribute("position").array;
  const sums = new Float32Array(3 * count);
  for (let i = 0; i < at.length; i += 9) {
    const [ux, uy, uz] = [at[i + 3] - at[i], at[i + 4] - at[i + 1], at[i + 5] - at[i + 2]];
    const [vx, vy, vz] = [at[i + 6] - at[i], at[i + 7] - at[i + 1], at[i + 8] - at[i + 2]];
    const [nx, ny, nz] = [uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx];
    for (let k = 0; k < 3; k++) {
      const c = 3 * corner[i / 3 + k];
      sums[c] += nx;
      sums[c + 1] += ny;
      sums[c + 2] += nz;
    }
  }
  const directions = new Float32Array(at.length);
  corner.forEach((c, i) => {
    const length = Math.hypot(sums[3 * c], sums[3 * c + 1], sums[3 * c + 2]) || 1;
    for (let k = 0; k < 3; k++) directions[3 * i + k] = sums[3 * c + k] / length;
  });
  const result = new THREE.BufferGeometry();
  result.setAttribute("position", geometry.getAttribute("position"));
  result.setAttribute("outward", new THREE.BufferAttribute(directions, 3));
  return result;
}

/** The sharp edges, without those that only make up a small detail. */
function edges(geometry, detail) {
  const all = new THREE.EdgesGeometry(geometry, EDGE_ANGLE);
  const { corner, count } = corners(all);
  const root = Uint32Array.from({ length: count }, (_, i) => i);
  const find = (i) => {
    while (root[i] !== i) i = root[i] = root[root[i]];
    return i;
  };
  for (let i = 0; i < corner.length; i += 2) root[find(corner[i])] = find(corner[i + 1]);
  const at = all.getAttribute("position").array;
  const boxes = new Map();
  corner.forEach((c, i) => {
    const key = find(c);
    if (!boxes.has(key)) boxes.set(key, new THREE.Box3());
    boxes.get(key).expandByPoint(new THREE.Vector3(at[3 * i], at[3 * i + 1], at[3 * i + 2]));
  });
  const size = new THREE.Vector3();
  const kept = [];
  for (let i = 0; i < corner.length; i += 2) {
    if (boxes.get(find(corner[i])).getSize(size).length() >= detail) kept.push(...at.subarray(3 * i, 3 * i + 6));
  }
  all.dispose();
  return new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(kept, 3));
}
