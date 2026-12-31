// The coordinates of the point J4 as dimension lines in the 3D view: along x₀, along y₀ and up z₀, from the origin of
// the base frame to the point. Thin lines with slim heads, the value above the line, as on every drawing.

import { fixed } from "./ui.js";
import { s } from "./plate.js";

const OFFSET = 30;                      // px from the measured length to its dimension line
const HEAD = { length: 12, width: 1.9 };
const SHORTEST = 9;                     // px; shorter lengths get no dimension …
const END_ON = 0.95;                    // … nor those one looks along: cosine of the angle to the line of sight
const GAP = 5;                          // px between the line and the value

const line = (cls, [x1, y1], [x2, y2]) => s("line", { class: cls, x1: x1.toFixed(1), y1: y1.toFixed(1), x2: x2.toFixed(1), y2: y2.toFixed(1) });
const plus = ([x, y], [ux, uy], length) => [x + ux * length, y + uy * length];

/** A slim head with its tip at `tip`, pointing along the unit vector `u`. */
function head(tip, u) {
  const back = plus(tip, u, -HEAD.length);
  const side = [-u[1], u[0]];
  return s("path", { class: "dim-head", d: `M${[tip, plus(back, side, HEAD.width), plus(back, side, -HEAD.width)].map((p) => p.map((v) => v.toFixed(1)).join(" ")).join("L")}Z` });
}

export class Dimensions {
  constructor() {
    this.node = s("svg", { class: "dims", "aria-hidden": "true" });
  }

  /**
   * `from`: {origin, axes} of the base frame and `point`, in the room; `toScreen` gives px. Returns what other
   * labels keep clear of: the `boxes` of the values and the `lines`. `sight`: the direction one looks in; `height`
   * of the picture in px. Without `from` nothing is shown.
   */
  update(from, toScreen, { sight, height }) {
    this.node.replaceChildren();
    const taken = { boxes: [], lines: [] };
    if (!from) return taken;
    const { origin, axes, point } = from;
    const reach = axes.map((axis) => point.clone().sub(origin).dot(axis));
    const alongX = origin.clone().addScaledVector(axes[0], reach[0]);
    const foot = alongX.clone().addScaledVector(axes[1], reach[1]);
    // Up to the point the free side is the one towards the base, under the forearm.
    const outward = axes[0].clone().multiplyScalar(Math.sign(reach[0]) || 1);
    const [inward, down] = [outward.clone().negate(), axes[2].clone().negate()];
    [["x", origin, alongX, down], ["y", alongX, foot, outward], ["z", foot, point, inward]].forEach(([name, a, b, away], i) => {
      if (Math.abs(axes[i].dot(sight)) < END_ON) this.measure(taken, name, a, b, away, 1000 * reach[i], toScreen, height);
    });
    return taken;
  }

  measure(taken, name, a, b, away, value, toScreen, height) {
    const [p, q, beside] = [toScreen(a), toScreen(b), toScreen(a.clone().addScaledVector(away, 0.02))];
    if ([p, q].some((at) => Math.abs(at[2]) > 1)) return;
    const length = Math.hypot(q[0] - p[0], q[1] - p[1]);
    if (length < SHORTEST) return;
    const u = [(q[0] - p[0]) / length, (q[1] - p[1]) / length];
    // Off to the side `away` as it shows on the screen; square to the length when one looks along it.
    let off = [beside[0] - p[0], beside[1] - p[1]];
    const size = Math.hypot(...off);
    off = size > 2 && Math.abs(off[0] * u[1] - off[1] * u[0]) > 0.35 * size ? off.map((v) => v / size) : [-u[1], u[0]];
    const [from, to] = [plus(p, off, OFFSET), plus(q, off, OFFSET)];
    this.node.append(line("dim-ext", p, q), line("dim-ext", p, plus(from, off, 5)), line("dim-ext", q, plus(to, off, 5)));
    taken.lines.push([p[0], p[1], q[0], q[1]], [...from, ...to]);

    const text = s("text", { class: "dim-text" }, s("tspan", { class: "dim-symbol" }, name), ` = ${fixed(value, 1)} mm`);
    this.node.append(text);
    const width = text.getComputedTextLength();
    let middle = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2];
    if (length > width + 2 * HEAD.length) {
      this.node.append(line("dim-line", from, to), head(to, u), head(from, [-u[0], -u[1]]));
    } else {
      // Too short for the value: the heads point at it from outside, the value stands on the line drawn on past
      // the first end, or past the other one where the first has no room below the picture's edge.
      const back = [-u[0], -u[1]];
      const long = 2 * HEAD.length + width + 2 * GAP;
      const [at, on, other] = plus(from, back, long)[1] < height - 4 ? [from, back, to] : [to, u, from];
      const end = plus(at, on, long);
      this.node.append(line("dim-line", end, plus(other, on, -2 * HEAD.length)), head(from, u), head(to, back));
      middle = plus(end, on, -width / 2 - GAP);
    }
    // Read from below or from the right.
    let turn = (Math.atan2(u[1], u[0]) * 180) / Math.PI;
    if (turn > 75) turn -= 180;
    else if (turn <= -105) turn += 180;
    text.setAttribute("transform", `translate(${middle.map((v) => v.toFixed(1)).join(" ")}) rotate(${turn.toFixed(1)})`);
    text.setAttribute("y", -GAP);
    const [c, d] = [Math.abs(Math.cos((turn * Math.PI) / 180)), Math.abs(Math.sin((turn * Math.PI) / 180))];
    const box = { w: width * c + 18 * d, h: width * d + 18 * c };
    taken.boxes.push({ x: middle[0] - box.w / 2, y: middle[1] - box.h / 2, ...box });
  }
}
