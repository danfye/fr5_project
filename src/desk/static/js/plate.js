// The perforated plate seen from above, as in figure 4.3-1 of the manual: x_s to the right, y_s down, holes 20 mm
// apart. Used to choose holes, to show where the next weight goes and to compare points of action.

import { h, num } from "./ui.js";

const NS = "http://www.w3.org/2000/svg";
const MARGIN = 24;          // mm around the plate, for the axes and their numbers

export function s(tag, attrs = {}, ...children) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attrs)) if (value != null) node.setAttribute(key, value);
  node.append(...children);
  return node;
}

export const holeName = ([x, y]) => `(${num(x, 0)}, ${num(y, 0)})`;

/** Radius of a weight in the plan, mm; the area goes with the mass. */
const weightRadius = (mass) => 3.6 + 4.6 * Math.sqrt(Math.min(mass, 2) / 1);

/**
 * planView({form, …}): the plate as an SVG that fills its container.
 *   loads   [{hole, mass_kg, label}]           weights on the plate
 *   wanted  [{hole}]                           holes the next weights go to
 *   picks   [{hole, text, open}]               numbered holes; open: a ring with the number beside it
 *   centre  [x, y]                             the new centre O′
 *   points  [{at: [x, y], kind: "theory" | "measured", radius}]  points of action, with the allowed distance
 *   onPick(hole), label(hole)                  makes the holes buttons
 */
export function planView({ form, loads = [], wanted = [], picks = [], centre = null, points = [], onPick = null }) {
  const reach = form.reach * form.pitch_mm;
  const half = reach + form.pitch_mm;
  const size = half + MARGIN;
  const svg = s("svg", { viewBox: `${-size} ${-size} ${2 * size} ${2 * size}`, class: `plan${onPick ? " is-active" : ""}`, role: onPick ? "group" : "img",
    "aria-label": "开孔板俯视图" });
  svg.append(s("rect", { x: -half, y: -half, width: 2 * half, height: 2 * half, rx: 3, class: "plan-plate" }));

  // Numbers of the grid along the upper and the left edge.
  for (let v = -reach; v <= reach; v += form.pitch_mm) {
    svg.append(s("text", { x: v, y: -half - 5, class: "plan-num", "text-anchor": "middle" }, num(v, 0)),
      s("text", { x: -half - 5, y: v + 2.6, class: "plan-num", "text-anchor": "end" }, num(v, 0)));
  }
  // The axes run from the origin beyond the edge.
  const tip = half + 13;
  svg.append(s("path", { d: `M0 0H${tip}M${tip - 5} -2.6L${tip} 0L${tip - 5} 2.6`, class: "plan-axis plan-x" }),
    s("path", { d: `M0 0V${tip}M-2.6 ${tip - 5}L0 ${tip}L2.6 ${tip - 5}`, class: "plan-axis plan-y" }),
    symbol(tip - 3, -6, "x", "s", "plan-x"), symbol(9, tip + 2, "y", "s", "plan-y"));

  const taken = new Set([...loads, ...picks.filter((item) => !item.open)].map((item) => String(item.hole)));
  const target = new Set(wanted.map((item) => String(item.hole)));
  for (let y = -reach; y <= reach; y += form.pitch_mm) {
    for (let x = -reach; x <= reach; x += form.pitch_mm) {
      const key = String([x, y]);
      if (target.has(key)) svg.append(s("circle", { cx: x, cy: y, r: 8, class: "plan-wanted" }));
      if (!taken.has(key)) svg.append(s("circle", { cx: x, cy: y, r: 3, class: "plan-hole" }));
    }
  }
  if (!taken.has("0,0")) svg.append(symbol(-15, -5, "O", "s", "plan-origin"));

  for (const { hole: [x, y], mass_kg: mass, label } of loads) {
    const r = weightRadius(mass);
    svg.append(s("circle", { cx: x, cy: y, r, class: "plan-weight" }));
    if (label) svg.append(s("text", { x, y: y + r + 7, class: "plan-label", "text-anchor": "middle" }, label));
  }
  for (const { hole: [x, y], text, open } of picks) {
    svg.append(s("circle", { cx: x, cy: y, r: 7.5, class: open ? "plan-wanted" : "plan-pick" }),
      s("text", open ? { x: x + 9, y: y - 6, class: "plan-label" } : { x, y: y + 3, class: "plan-pick-num", "text-anchor": "middle" }, text));
  }
  if (centre) {
    const [x, y] = centre;
    svg.append(s("circle", { cx: x, cy: y, r: 7, class: "plan-centre" }), s("circle", { cx: x, cy: y, r: 1.8, class: "plan-centre-dot" }),
      symbol(x + 9, y - 6, "O′", "", "plan-centre-name"));
  }
  for (const { at, kind, radius } of points) {
    if (!at) continue;
    const [x, y] = at;
    if (radius) svg.append(s("circle", { cx: x, cy: y, r: radius, class: "plan-limit" }));
    svg.append(s("path", { d: kind === "theory" ? `M${x - 3} ${y - 3}l6 6M${x + 3} ${y - 3}l-6 6` : `M${x - 4} ${y}h8M${x} ${y - 4}v8`, class: `plan-${kind}` }));
  }

  if (onPick) {
    for (let y = -reach; y <= reach; y += form.pitch_mm) {
      for (let x = -reach; x <= reach; x += form.pitch_mm) {
        const hit = s("circle", { cx: x, cy: y, r: 9.5, class: "plan-hit", tabindex: 0, role: "button", "aria-label": `孔 ${holeName([x, y])}`, "data-hole": `${x},${y}` },
          s("title", {}, `孔 ${holeName([x, y])}`));
        hit.addEventListener("click", () => onPick([x, y]));
        hit.addEventListener("keydown", (e) => {
          if (e.key !== "Enter" && e.key !== " ") return;
          e.preventDefault();
          onPick([x, y]);
        });
        svg.append(hit);
      }
    }
  }
  return h("div.plan-box", svg);
}

/** An italic letter with an upright index, as the formulas set it. */
export function symbol(x, y, letter, index, cls) {
  const node = s("text", { x, y, class: `plan-symbol ${cls}` }, letter);
  if (index) node.append(s("tspan", { dy: 2.4, class: "plan-index" }, index));
  return node;
}

/** Legend of the points of action: × theory, ＋ measured, the circle of the allowed distance. */
export function pointLegend(limit) {
  const mark = (cls, d) => {
    const svg = s("svg", { width: 18, height: 18, viewBox: "-6 -6 12 12", class: "lg-sw" });
    svg.append(d ? s("path", { d, class: cls }) : s("circle", { r: 5, class: cls }));
    return svg;
  };
  return h("div.lg-items.plan-legend",
    h("span.lg-item.lg-static", mark("plan-theory", "M-3 -3L3 3M3 -3L-3 3"), "理论计算的作用点"),
    h("span.lg-item.lg-static", mark("plan-measured", "M-4 0H4M0 -4V4"), "实验测量的作用点"),
    limit == null ? null : h("span.lg-item.lg-static", mark("plan-limit"), `允许偏差 ${num(limit, 0)} mm`));
}
