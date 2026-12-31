// The push seen from the side, as in figure 4.4-2 of the manual: the plate, the wedge of sand in front of it, the
// sand it has swept up, the rupture plane, the forces on the plate. Lengths are in mm and to scale.

import { h, num } from "./ui.js";
import { s, symbol } from "./plate.js";

const PLATE = 5;                // thickness
const HEAD = { length: 6, half: 2.5 };          // of an arrow
const SLIM = { length: 8, half: 1.2 };          // of a dimension line
const BELOW = 20;               // sand shown under the tip
const FORCE = { longest: 52, shortest: 14 };

export const cot = (deg) => 1 / Math.tan((deg * Math.PI) / 180);
const path = (points, close = true) => `M${points.map(([x, z]) => `${x.toFixed(2)} ${(-z).toFixed(2)}`).join("L")}${close ? "Z" : ""}`;

function arrow(from, to, cls, { length: size, half } = HEAD) {
  const [dx, dz] = [to[0] - from[0], to[1] - from[1]];
  const length = Math.hypot(dx, dz) || 1;
  const [ux, uz] = [dx / length, dz / length];
  const neck = [to[0] - ux * size, to[1] - uz * size];
  return s("g", { class: cls }, s("path", { d: path([from, neck], false), class: "wd-shaft" }),
    s("path", { d: path([to, [neck[0] - uz * half, neck[1] + ux * half], [neck[0] + uz * half, neck[1] - ux * half]]), class: "wd-head" }));
}

/** A length between two points, an arrow head at both ends. */
const dimension = (from, to) => {
  const middle = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2];
  return s("g", {}, arrow(middle, to, "wd-dim", SLIM), arrow(middle, from, "wd-dim", SLIM));
};

/** An arc about the tip from one angle to another, degrees from the direction of the push. */
function arc(tip, radius, from, to) {
  const at = (deg) => [tip[0] + radius * Math.cos((deg * Math.PI) / 180), tip[1] + radius * Math.sin((deg * Math.PI) / 180)];
  const steps = Array.from({ length: 13 }, (_, i) => at(from + ((to - from) * i) / 12));
  return s("path", { d: path(steps, false), class: "wd-arc" });
}

const letter = (x, z, text, index = "", cls = "") => symbol(x, -z, text, index, `wd-sym ${cls}`);

/**
 * wedgeView({depth, rake, stroke, beta, …}):
 *   forces  {H, V, height}   on the plate, in N; height of the point of action over the tip in mm
 *   sensor  true: the whole plate with the sensor and its axes; otherwise the part near the sand
 *   weight  true: the weight G of the wedge
 */
export function wedgeView({ depth, rake, stroke = 0, beta = null, forces = null, sensor = false, weight = false }) {
  const lean = cot(rake);
  const up = [-Math.cos((rake * Math.PI) / 180), Math.sin((rake * Math.PI) / 180)];
  const back = [-up[1], up[0]];                             // from the front face into the plate
  const tip = [0, -depth];
  const along = (length, off = 0, from = 0) => [from + up[0] * length + back[0] * off, -depth + up[1] * length + back[1] * off];
  const shown = sensor ? 160 : 118;
  const window = { left: sensor ? -124 : -112, right: 262, top: sensor ? 128 : 84, bottom: 50 + BELOW };
  const svg = s("svg", { viewBox: `${window.left} ${-window.top} ${window.right - window.left} ${window.top + window.bottom}`, class: "wd", role: "img",
    "aria-label": `推板与沙的侧视图，插入深度 ${depth} mm，倾角 ${rake}°，推进 ${num(stroke, 0)} mm` });
  const add = (...nodes) => svg.append(...nodes);

  add(s("rect", { x: window.left, y: 0, width: window.right - window.left, height: window.bottom, class: "wd-sand" }));
  const surface = [-depth * lean, 0];
  if (stroke > 0) {
    // What the plate has gone through is on the wedge now.
    add(s("path", { d: path([[surface[0] - stroke, 0], surface, tip, [-stroke, -depth]]), class: "wd-swept" }),
      s("path", { d: path([along(shown, 0, -stroke), [-stroke, -depth]], false), class: "wd-start" }));
  }
  if (beta) {
    const front = [depth * cot(beta), 0];
    if (stroke > 0) {
      const heap = (2 * stroke) / (lean + cot(beta));
      add(s("path", { d: path([surface, [-(depth + heap) * lean, heap], front]), class: "wd-heap" }));
    }
    add(s("path", { d: path([tip, surface, front]), class: "wd-wedge" }), s("path", { d: path([tip, front], false), class: "wd-slip" }));
  }
  add(s("path", { d: path([[window.left, 0], [window.right, 0]], false), class: "wd-surface" }));
  add(s("path", { d: path([tip, [beta ? 74 : 40, -depth]], false), class: "wd-level" }), s("path", { d: path([tip, [-40, -depth]], false), class: "wd-level" }));
  add(s("path", { d: path([along(0), along(shown), along(shown, PLATE), along(0, PLATE)]), class: "wd-plate" }));

  add(arc(tip, 24, 180, 180 - rake), letter(-31, -depth + 11, "α"));
  if (beta) add(arc(tip, 58, 0, beta), letter(62, -depth + 58 * Math.sin((beta * Math.PI) / 360) - 2, "β"));
  const left = Math.min(surface[0] - stroke - 12, -46);       // clear of the angle
  add(dimension([left, 0], [left, -depth]), letter(left - 9, -depth / 2 - 2.5, "d"),
    s("path", { d: path([[left - 4, -depth], [-stroke, -depth]], false), class: "wd-level" }));
  if (stroke > 0) add(dimension([-stroke, -depth - 9], [0, -depth - 9]), letter(-stroke / 2 - 2, -depth - 18, "s"));
  if (!forces) {
    const from = along(sensor ? 112 : 96);
    add(arrow([from[0] + 4, from[1]], [from[0] + 40, from[1]], "wd-push"), s("text", { x: from[0] + 44, y: -from[1] + 2.6, class: "wd-text" }, "推进"));
  }
  if (weight && beta) {
    const g = [(surface[0] + depth * cot(beta)) / 3 + 6, -2];
    add(arrow(g, [g[0], g[1] - 24], "wd-force"), letter(g[0] + 5, g[1] - 14, "G", "", "wd-force"));
  }
  if (forces) {
    const { H, V, height } = forces;
    const most = Math.max(Math.abs(H), Math.abs(V), 1e-9);
    const size = (value) => FORCE.shortest + (FORCE.longest - FORCE.shortest) * (Math.abs(value) / most);
    const at = [-height * lean, -depth + height];
    add(arrow([at[0] + size(H) + 2, at[1]], [at[0] + 2, at[1]], "wd-force"), letter(at[0] + size(H) - 8, at[1] + 4, "H", "", "wd-force"));
    if (Math.abs(V) > 0.02 * most) {
      // Above the point in both cases, clear of a leaning plate: up from it, or down onto it.
      const ends = [[at[0] + 2, at[1]], [at[0] + 2, at[1] + size(V)]];
      add(arrow(...(V > 0 ? ends : ends.reverse()), "wd-force"), letter(at[0] + 7, at[1] + size(V) - 6, "V", "", "wd-force"));
    }
  }
  if (sensor) {
    const origin = along(shown);
    const axis = (d, length) => [origin[0] + d[0] * length, origin[1] + d[1] * length];
    const ahead = [up[1], -up[0]];
    add(s("rect", { x: -16, y: -9, width: 32, height: 9, class: "wd-sensor", transform: `translate(${origin[0]} ${-origin[1]}) rotate(${rake - 90})` }),
      arrow(origin, axis(ahead, 32), "wd-axis"), arrow(origin, axis([-up[0], -up[1]], 32), "wd-axis"),
      letter(...axis(ahead, 37), "x", "s", "wd-axis"), letter(axis([-up[0], -up[1]], 32)[0] + 5, axis([-up[0], -up[1]], 32)[1], "z", "s", "wd-axis"),
      letter(origin[0] - 33, origin[1] - 9, "O", "s"));
  }
  return h("div.wd-box", svg);
}
