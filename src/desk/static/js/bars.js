// The two bar charts of the comparison pages, in plain HTML so that they fill the space they get: errors beside
// their limits (experiment 1) and the three results of every condition side by side (experiment 3).

import { CHART } from "./theme.js";
import { h, fixed } from "./ui.js";

const face = (key, style = {}) => ({ style: { background: CHART.bars[key].fill, border: `1px solid ${CHART.bars[key].line}`, ...style } });

/**
 * One line per quantity: the error from zero to the left or right, the limits as dashed lines.
 *   rows [{name: Node, ratio, text, over}]     ratio: error / limit, with its sign
 */
export function errorBars(rows) {
  const reach = Math.max(1.25, ...rows.map((row) => 1.08 * Math.abs(row.ratio)));
  const at = (ratio) => `${50 + (50 * ratio) / reach}%`;
  const line = (ratio, cls) => h(`span.ebar-line.${cls}`, { style: { left: at(ratio) } });
  return h("div.ebars",
    rows.map(({ name, ratio, text, over }) => h(`div.ebar${over ? ".is-over" : ""}`,
      h("span.ebar-name", name),
      h("div.ebar-track", line(-1, "is-limit"), line(0, "is-zero"), line(1, "is-limit"),
        h("span.ebar-fill", face("measured", { left: at(Math.min(ratio, 0)), width: `${(50 * Math.abs(ratio)) / reach}%` }))),
      h("span.ebar-text", text))),
    h("div.ebar.is-axis", h("span"), h("div.ebar-track",
      h("span.ebar-span", { style: { left: at(-1), width: `${100 / reach}%` } }),
      [[-1, "−允许值"], [0, "0"], [1, "允许值"]].map(([ratio, label]) => h("span.ebar-tick", { style: { left: at(ratio) } }, label))), h("span")));
}

/** Steps of 1, 2 or 5 times a power of ten: at most `count` of them reach `top`. */
function ticks(top, count = 6) {
  const raw = top / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * power).find((value) => value >= raw);
  return Array.from({ length: Math.ceil(top / step) + 1 }, (_, i) => i * step);
}

/**
 * Groups of upright bars over one axis.
 *   groups [{label: [lines], on, values: {theory, simulation, measured}}]   on: marked; a value may be missing
 *   names  {theory, …}                                                       for the legend
 */
export function groupBars(groups, { names, yLabel, digits = 1 }) {
  const keys = Object.keys(names);
  const marks = ticks(1.06 * Math.max(...groups.flatMap(({ values }) => keys.map((key) => values[key] ?? 0)), 1e-9));
  const top = marks[marks.length - 1];
  const share = (value) => `${(100 * value) / top}%`;
  return h("div.gbars",
    h("div.lg-items", keys.map((key) => h("span.lg-item.lg-static", h("span.gbar-key", face(key)), names[key]))),
    h("div.gbars-y", yLabel),
    h("div.gbars-plot",
      marks.map((value) => h("div.gbars-grid", { style: { bottom: share(value) } }, h("span", String(Number(value.toPrecision(3)))))),
      h("div.gbars-groups", groups.map(({ values, on }) => h(`div.gbars-group${on ? ".is-on" : ""}`,
        keys.map((key) => (values[key] == null ? h("div.gbar") : h("div.gbar", face(key, { height: share(values[key]) }),
          h("span", fixed(values[key], digits))))))))),
    h("div.gbars-names", groups.map(({ label, on }) => h(`div${on ? ".is-on" : ""}`, label.map((line) => h("div", line))))));
}
