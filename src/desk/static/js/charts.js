// uPlot wrappers with the encoding of fr5lab.plotting (the group's paper style):
// theory black dashed; simulation #0072B2 solid with filled circles; measured #D55E00 dashed
// with open squares; raw measured pale; thresholds black (measured long-dash, simulation
// dotted); error panels on a log axis.

import uPlot from "uplot";
import { h, clear, num, sci, tex } from "./ui.js";

/** Axis text follows the caption size of the stylesheet (larger on large screens). */
function axisFont(weight = "") {
  const css = getComputedStyle(document.documentElement);
  return `${weight} ${css.getPropertyValue("--fs-caption").trim() || "12px"} ${css.getPropertyValue("--font").trim() || "sans-serif"}`.trim();
}
// Joint hues kept apart from the status colours (navy primary, green ok, amber warning, red
// danger) and from the theory/simulation/measured encoding; joints that do not move are grey.
export const JOINT_COLORS = ["#7B3FA0", "#0E7C86", "#B03A7A", "#4E5BB8", "#7A6A1E", "#6D4C41"];
export const JOINT_IDLE = "#A3ADBA";

/** Colour of joint j given the moving joints (all coloured when none is given). */
export function jointColor(j, moving) {
  return !moving || !moving.length || moving.includes(j) ? JOINT_COLORS[j] : JOINT_IDLE;
}

const MARK_COLOR = "#7A1FA2";     // the numbered points of the data list

export const STYLES = {
  theory: { stroke: "#000000", width: 1.8, dash: [7, 5], marker: null },
  simulation: { stroke: "#0072B2", width: 2, dash: null, marker: "circle", phase: 0.3 },
  measured: { stroke: "#D55E00", width: 1.8, dash: [10, 5], marker: "square", phase: 0.75 },
  live: { stroke: "#D55E00", width: 2, dash: [12, 5], marker: null },
  raw: { stroke: "rgba(213,94,0,0.35)", width: 1, dash: null, marker: null },
  other: { stroke: "rgba(213,94,0,0.5)", width: 1.2, dash: [10, 5], marker: null },
  ghost: { stroke: "#1F3A5F", width: 1.6, dash: [6, 4], marker: null },
};

const registry = new Map();

export function chartIds() {
  return [...registry.keys()];
}

export function chartSeries(id) {
  const handle = registry.get(id);
  return handle ? handle.seriesCount() : 0;
}

export function destroyCharts(prefix = "") {
  for (const [id, handle] of [...registry.entries()]) {
    if (id.startsWith(prefix)) handle.destroy();
  }
}

// ------------------------------------------------------------------ markers
function markerFilter(count, phase) {
  return (u, seriesIdx) => {
    const data = u.data[seriesIdx];
    if (!data) return null;
    const n = data.length;
    const step = Math.max(1, Math.round(n / count));
    const idxs = [];
    for (let i = Math.round(step * phase); i < n; i += step) if (data[i] != null) idxs.push(i);
    return idxs;
  };
}

function squarePaths(u, seriesIdx, idx0, idx1, filtIdxs) {
  const s = u.series[seriesIdx];
  const size = (s.points.size || 7) * uPlot.pxRatio;
  const half = size / 2;
  const fill = new Path2D();
  const xs = u.data[0];
  const ys = u.data[seriesIdx];
  const draw = (i) => {
    if (ys[i] == null) return;
    const x = Math.round(u.valToPos(xs[i], "x", true));
    const y = Math.round(u.valToPos(ys[i], s.scale, true));
    fill.rect(x - half, y - half, size, size);
  };
  if (filtIdxs) filtIdxs.forEach(draw);
  else for (let i = idx0; i <= idx1; i++) draw(i);
  return { stroke: fill, fill };
}

/** uPlot takes line widths in CSS px but dashes in device px: keep them in step on an enlarged page. */
function scaleDashes(u) {
  for (const line of [...u.series, ...u.axes.map((axis) => axis.grid)]) {
    if (!line.dash?.length) continue;
    line.cssDash ||= line.dash;
    line.dash = line.cssDash.map((v) => v * uPlot.pxRatio);
  }
}

function seriesOpts(spec, markers) {
  const style = { ...STYLES[spec.style || "theory"], ...(spec.styleOverride || {}) };
  const opt = {
    label: spec.label,
    stroke: spec.color || style.stroke,
    width: spec.width || style.width,
    dash: spec.dash !== undefined ? spec.dash : style.dash || undefined,
    spanGaps: !spec.gaps,
    points: { show: false },
    alpha: spec.alpha ?? 1,
  };
  if (spec.pointsOnly) opt.paths = () => null;
  if (style.marker && markers !== false) {
    const filter = spec.pointsOnly
      ? (u, i) => u.data[i].map((v, n) => (v == null ? null : n)).filter((n) => n !== null)
      : markerFilter(spec.markerCount || 13, style.phase ?? 0.5);
    if (style.marker === "circle") {
      opt.points = { show: false, filter, size: 6.5, width: 1.4, stroke: style.stroke, fill: style.stroke, dash: [] };
    } else {
      opt.points = { show: false, filter, size: 7, width: 1.5, stroke: style.stroke, fill: "#FFFFFF", dash: [], paths: squarePaths };
    }
  }
  return opt;
}

// ------------------------------------------------------------------ legend swatch
export function swatch(styleKey, color, dash, line = true) {
  const style = { ...(STYLES[styleKey] || STYLES.theory) };
  if (dash !== undefined) style.dash = dash;
  const stroke = color || style.stroke;
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "30");
  svg.setAttribute("height", "12");
  svg.setAttribute("viewBox", "0 0 30 12");
  svg.setAttribute("class", "lg-sw");
  if (line) {
    const l = document.createElementNS(ns, "line");
    l.setAttribute("x1", "1");
    l.setAttribute("x2", "29");
    l.setAttribute("y1", "6");
    l.setAttribute("y2", "6");
    l.setAttribute("stroke", stroke);
    l.setAttribute("stroke-width", String(Math.max(1.6, style.width)));
    if (style.dash) l.setAttribute("stroke-dasharray", style.dash.map((d) => d * 0.7).join(" "));
    svg.append(l);
  }
  if (style.marker === "circle") {
    const c = document.createElementNS(ns, "circle");
    c.setAttribute("cx", "15");
    c.setAttribute("cy", "6");
    c.setAttribute("r", "3.2");
    c.setAttribute("fill", stroke);
    svg.append(c);
  } else if (style.marker === "square") {
    const r = document.createElementNS(ns, "rect");
    r.setAttribute("x", "11.5");
    r.setAttribute("y", "2.5");
    r.setAttribute("width", "7");
    r.setAttribute("height", "7");
    r.setAttribute("fill", "#fff");
    r.setAttribute("stroke", stroke);
    r.setAttribute("stroke-width", "1.5");
    svg.append(r);
  }
  return svg;
}

export function thresholdSwatch(kind) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", "30");
  svg.setAttribute("height", "12");
  svg.setAttribute("class", "lg-sw");
  const line = document.createElementNS(ns, "line");
  line.setAttribute("x1", "1");
  line.setAttribute("x2", "29");
  line.setAttribute("y1", "6");
  line.setAttribute("y2", "6");
  line.setAttribute("stroke", "#000");
  line.setAttribute("stroke-width", "1.6");
  line.setAttribute("stroke-dasharray", kind === "sim" ? "1.5 3" : "8 4");
  svg.append(line);
  return svg;
}

// ------------------------------------------------------------------ ranges and axes
function linearRange(min, max, headroom = 0.1) {
  if (min == null || max == null) return [0, 1];
  if (min === max) {
    const pad = Math.abs(min) * 0.1 || 1;
    return [min - pad, max + pad];
  }
  const span = max - min;
  let lo = min - span * 0.06;
  const hi = max + span * headroom;
  if (min >= 0 && min < span * 0.15) lo = 0 - span * 0.03;
  return [lo, hi];
}

/** Every log tick as 10ⁿ (10⁰ and 10¹ too, so the column reads alike). */
function powLabel(e) {
  return "10" + String(e).replace("-", "⁻").replace(/[0-9]/g, (d) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[d]);
}

/** A split at every whole decade inside the range (the grid keeps every decade). */
function logSplits(u, axisIdx, min, max) {
  const out = [];
  for (let e = Math.ceil(Math.log10(min) - 1e-9); e <= Math.floor(Math.log10(max) + 1e-9); e++) out.push(10 ** e);
  return out;
}

/** Labels on every decade while they fit at 20 px apart, else every 2nd, 3rd … decade. */
function logLabels(u, splits) {
  const px = u.bbox?.height ? u.bbox.height / uPlot.pxRatio : Math.max(60, u.height - 40);
  const k = [1, 2, 3, 4, 5, 6].find((step) => (splits.length / step) * 20 <= px) || 6;
  return splits.map((v) => {
    const e = Math.round(Math.log10(v));
    return e % k === 0 ? powLabel(e) : null;
  });
}

function axisValues(u, splits) {
  const span = Math.abs(splits[splits.length - 1] - splits[0]);
  const digits = span >= 50 ? 0 : span >= 5 ? 1 : span >= 0.5 ? 2 : 3;
  return splits.map((v) => (v == null ? null : num(v, digits)));
}

function baseAxis(label, extra = {}) {
  return {
    stroke: "#4A5566",
    font: axisFont(),
    labelFont: axisFont("500"),
    label,
    labelGap: 2,
    grid: { stroke: "#E3E8EE", width: 1, dash: [2, 3] },
    ticks: { stroke: "#C5CDD8", width: 1, size: 4 },
    gap: 4,
    ...extra,
  };
}

// ------------------------------------------------------------------ chart
/**
 * lineChart(id, container, {x, series:[{label, values, style, color, unit}], yLabel,
 *   xLabel, log, thresholds:[{value, kind:"meas"|"sim", label}], sync, markers,
 *   marks:[index…] (numbered points on the first curve), onPick(t), empty,
 *   xUnit (not time: the cursor shows this unit, and the points at both ends get room), xName (its symbol),
 *   band: {from, to, label} (a stretch of the x axis with a grey ground)})
 * A series with `pointsOnly` is drawn as its markers alone.
 */
export function lineChart(id, container, opts) {
  registry.get(id)?.destroy();
  clear(container);
  const wrap = h("div.chart");
  const legend = h("div.chart-legend");
  const plotHost = h("div.chart-plot");
  wrap.append(legend, plotHost);
  container.append(wrap);

  const handle = {
    id,
    plot: null,
    marker: null,
    opts,
    seriesCount: () => (handle.plot ? handle.plot.series.length - 1 : 0),
    destroy() {
      handle.ro?.disconnect();
      handle.plot?.destroy();
      handle.plot = null;
      registry.delete(id);
    },
    setMarker(t) {
      handle.marker = t;
      handle.plot?.redraw(false, false);
    },
    setData(x, values) {
      if (!handle.plot) return;
      handle.raw = values;
      handle.plot.setData([x, ...values]);
    },
  };
  registry.set(id, handle);

  const x = opts.x || [];
  const series = (opts.series || []).filter((s) => s && s.values && s.values.length);
  if (!x.length || !series.length) {
    plotHost.append(h("div.chart-empty", opts.empty || "尚无数据"));
    buildLegend(legend, [], opts);
    return handle;
  }

  const log = !!opts.log;
  const thresholds = (opts.thresholds || []).filter((t) => t && t.value != null);
  // On the log axis an error at or below zero (one that rounds to zero) is drawn on a floor a
  // quarter decade under the smallest positive value, so the line stays whole instead of breaking
  // into pieces; only missing samples (null) are gaps. The legend reads the values themselves.
  let posMin = Infinity;
  if (log) {
    for (const s of series) for (const v of s.values) if (v > 0 && v < posMin) posMin = v;
    for (const t of thresholds) if (t.value > 0 && t.value < posMin) posMin = t.value;
  }
  const floor = Number.isFinite(posMin) ? posMin / 10 ** 0.25 : null;
  const data = [x, ...series.map((s) => (log
    ? s.values.map((v) => (v == null || !Number.isFinite(v) ? null : v > 0 ? v : floor))
    : s.values))];
  handle.raw = series.map((s) => s.values);
  const minWidth = opts.yWidth ?? 48;    // panels one above the other pass the same width to line up
  const yAxis = baseAxis(opts.yLabel, {
    size: (u, values) => {
      if (!values) return 56;
      const longest = values.reduce((m, v) => Math.max(m, v ? String(v).length : 0), 0);
      return Math.max(minWidth, longest * 8 + 22);
    },
    labelSize: 18,
  });
  if (log) {
    // uPlot's own log filter would thin the decades again; the labels already skip as needed.
    const all = (u, splits) => splits;
    yAxis.splits = logSplits;
    yAxis.filter = all;
    yAxis.values = logLabels;
    yAxis.grid = { ...yAxis.grid, filter: all };
    yAxis.ticks = { ...yAxis.ticks, filter: all };
  } else {
    yAxis.values = axisValues;
  }

  const scales = {
    x: opts.xUnit
      ? { time: false, range: (u, min, max) => { const pad = (max - min || 1) * 0.04; return [min - pad, max + pad]; } }
      : { time: false },
    y: log
      ? {
        distr: 3,
        log: 10,
        // Room beyond the data and the limit lines at both ends: half a decade, and at least
        // 14 px when many decades share a short panel, so no line runs along the frame.
        range: (u, min, max) => {
          const vals = [min, max, ...thresholds.map((t) => t.value)].filter((v) => v != null && v > 0);
          if (!vals.length) return [1e-3, 1];
          // The floor stands in for zeros and does not widen the axis.
          const lo = Math.log10(Math.max(Math.min(...vals), Number.isFinite(posMin) ? posMin : 0));
          const hi = Math.log10(Math.max(...vals));
          const px = u.bbox?.height ? u.bbox.height / uPlot.pxRatio : Math.max(60, u.height - 40);
          const pad = Math.max(0.5, ((hi - lo) * 14) / Math.max(40, px - 28));
          return [10 ** (lo - pad), 10 ** (hi + pad)];
        },
      }
      : { range: (u, min, max) => linearRange(opts.yMin ?? min, opts.yMax ?? max, opts.marks ? 0.18 : 0.1)     /* the marks have numbers above them */ },
  };

  const uopts = {
    width: 400,
    height: 200,
    pxAlign: 0,
    legend: { show: false },
    scales,
    axes: [baseAxis(opts.xLabel ?? "时间 t (s)", { values: axisValues, size: 30, labelSize: 18 }), yAxis],
    series: [{ label: "t" }, ...series.map((s) => seriesOpts(log ? { ...s, gaps: true } : s, opts.markers))],
    cursor: {
      sync: opts.sync ? { key: opts.sync, setSeries: false } : undefined,
      points: { size: 7, width: 1.5, fill: "#fff" },
      drag: { x: true, y: false, setScale: true },
      focus: { prox: 16 },
    },
    focus: { alpha: 0.35 },
    hooks: {
      drawClear: [scaleDashes, (u) => drawBand(u, opts.band)],
      draw: [(u) => drawOverlay(u, handle, thresholds)],
      setCursor: [(u) => updateLegendValues(u, handle)],
    },
  };

  const size = () => ({ width: Math.max(200, plotHost.clientWidth), height: Math.max(120, plotHost.clientHeight) });
  const plot = new uPlot({ ...uopts, ...size() }, data, plotHost);
  handle.plot = plot;
  handle.series = series;
  buildLegend(legend, series, opts, handle, thresholds);

  // Resize in the next frame, not inside the observer callback: setSize changes the canvas
  // in the observed box, which would otherwise re-trigger the observer in the same frame.
  let resizeFrame = 0;
  handle.ro = new ResizeObserver(() => {
    if (resizeFrame) return;
    resizeFrame = requestAnimationFrame(() => {
      resizeFrame = 0;
      if (!handle.plot) return;
      const s = size();
      if (Math.abs(s.width - plot.width) > 1 || Math.abs(s.height - plot.height) > 1) plot.setSize(s);
    });
  });
  handle.ro.observe(plotHost);

  if (opts.onPick) {
    let down = null;
    plot.over.addEventListener("mousedown", (e) => {
      down = [e.clientX, e.clientY];
    });
    plot.over.addEventListener("mouseup", (e) => {
      if (!down) return;
      const moved = Math.hypot(e.clientX - down[0], e.clientY - down[1]);
      down = null;
      if (moved < 4 && plot.cursor.left != null && plot.cursor.left >= 0) opts.onPick(plot.posToVal(plot.cursor.left, "x"));
    });
  }
  plot.over.addEventListener("dblclick", () => {
    plot.setScale("x", { min: x[0], max: x[x.length - 1] });
  });
  return handle;
}

function drawBand(u, band) {
  if (!band) return;
  const { ctx, bbox: { left, top, width, height } } = u;
  const at = (x) => Math.max(left, Math.min(left + width, u.valToPos(x, "x", true)));
  const [from, to] = [at(band.from), at(band.to)];
  ctx.save();
  ctx.fillStyle = "#EEF1F5";
  ctx.fillRect(from, top, to - from, height);
  ctx.fillStyle = "#5E6775";
  ctx.font = `${11 * uPlot.pxRatio}px ${getComputedStyle(document.body).fontFamily}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  if (band.label && ctx.measureText(band.label).width < to - from) ctx.fillText(band.label, (from + to) / 2, top + height - 5 * uPlot.pxRatio);
  ctx.restore();
}

function drawOverlay(u, handle, thresholds) {
  const ctx = u.ctx;
  const { left, top, width, height } = u.bbox;
  ctx.save();
  // Threshold lines (black): measured long-dash, simulation dotted.
  for (const t of thresholds) {
    const y = Math.round(u.valToPos(t.value, "y", true)) + 0.5;
    if (y < top || y > top + height) continue;
    ctx.beginPath();
    ctx.strokeStyle = "#000000";
    ctx.lineWidth = 1.4 * uPlot.pxRatio;
    ctx.setLineDash(t.kind === "sim" ? [2 * uPlot.pxRatio, 4 * uPlot.pxRatio] : [12 * uPlot.pxRatio, 6 * uPlot.pxRatio]);
    ctx.moveTo(left, y);
    ctx.lineTo(left + width, y);
    ctx.stroke();
  }
  drawMarks(u, handle);
  // Time marker (3D scrubber / t_k).
  if (handle.marker != null) {
    const x = Math.round(u.valToPos(handle.marker, "x", true)) + 0.5;
    if (x >= left && x <= left + width) {
      ctx.setLineDash([]);
      ctx.strokeStyle = "#1F3A5F";
      ctx.lineWidth = 1.5 * uPlot.pxRatio;
      ctx.beginPath();
      ctx.moveTo(x, top);
      ctx.lineTo(x, top + height);
      ctx.stroke();
      ctx.fillStyle = "#1F3A5F";
      const s = 5 * uPlot.pxRatio;
      ctx.beginPath();
      ctx.moveTo(x - s, top);
      ctx.lineTo(x + s, top);
      ctx.lineTo(x, top + s * 1.3);
      ctx.closePath();
      ctx.fill();
    }
  }
  // Plot frame.
  ctx.setLineDash([]);
  ctx.strokeStyle = "#AEB8C5";
  ctx.lineWidth = 1 * uPlot.pxRatio;
  ctx.strokeRect(left + 0.5, top + 0.5, width - 1, height - 1);
  ctx.restore();
}

/** The points of the data list on the first curve, numbered as in the list. */
function drawMarks(u, handle) {
  const { ctx, bbox } = u;
  const px = uPlot.pxRatio;
  ctx.setLineDash([]);
  ctx.strokeStyle = ctx.fillStyle = MARK_COLOR;
  ctx.lineWidth = 1.3 * px;
  ctx.font = `${11 * px}px ${getComputedStyle(document.body).fontFamily}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "alphabetic";
  (handle.opts.marks || []).forEach((i, n) => {
    if (u.data[1][i] == null) return;
    const x = u.valToPos(u.data[0][i], "x", true);
    const y = u.valToPos(u.data[1][i], "y", true);
    if (x < bbox.left - 1 || x > bbox.left + bbox.width + 1) return;
    const r = 4 * px;
    ctx.beginPath();
    for (const [dx, dy] of [[r, 0], [r * 0.5, r * 0.87], [r * 0.5, -r * 0.87]]) {
      ctx.moveTo(x - dx, y - dy);
      ctx.lineTo(x + dx, y + dy);
    }
    ctx.stroke();
    ctx.fillText(String(n + 1), Math.max(bbox.left + 6 * px, Math.min(bbox.left + bbox.width - 8 * px, x)), y - 8 * px);
  });
}

// ------------------------------------------------------------------ data list
const LIST_POINTS = 11;     // from the start to the end of the motion, evenly spaced

/**
 * The values of the series at numbered instants, to be copied into the tables of the handout:
 * {node, marks, setMarker}. `marks` are the indices of the instants for lineChart; `onPick(t)` is called
 * for a clicked row; setMarker(t) highlights the row of that instant.
 */
export function dataList(x, series, { unit, digits = 2, onPick, xName = "t", xUnit = "s", title = "数据列表" }) {
  const count = Math.min(LIST_POINTS, x.length);
  const marks = Array.from({ length: count }, (_, n) => {
    const t = x[0] + ((x[x.length - 1] - x[0]) * n) / (count - 1);
    return x.reduce((best, v, i) => (Math.abs(v - t) < Math.abs(x[best] - t) ? i : best), 0);
  });
  const rows = marks.map((i, n) => h("tr", { on: { click: () => onPick?.(x[i]) } },
    h("td", String(n + 1)), h("td.num", num(x[i], xUnit === "s" ? 3 : 0)), series.map((s) => h("td.num", num(s.values[i], digits)))));
  const node = h("div.data-list",
    h("div.data-list-head", h("span", title), h("span.data-list-unit", `单位 ${unit}`)),
    h("div.data-list-body", h("table.dtable.dtable-list",
      h("thead", h("tr", h("th", "序号"), h("th.num", tex(xName), ` (${xUnit})`), series.map((s) => h("th.num", s.short || s.label)))),
      h("tbody", rows))));
  return {
    node, marks,
    setMarker: (t) => marks.forEach((i, n) => rows[n].classList.toggle("is-hl", Math.abs(x[i] - t) < 1e-6)),
  };
}

/** A chart with its data list beside it; takes what lineChart takes and returns the chart's handle. */
export function listedChart(id, container, opts) {
  const series = (opts.series || []).filter((s) => s?.values?.length);
  if (!opts.x?.length || !series.length) return lineChart(id, container, opts);
  const list = dataList(opts.x, series, opts);
  const plot = h("div.listed-plot");
  container.append(h(`div.listed.listed-${series.length}`, plot, list.node));
  const handle = lineChart(id, plot, { ...opts, series, marks: list.marks });
  const setMarker = handle.setMarker;
  handle.setMarker = (t) => {
    setMarker(t);
    list.setMarker(t);
  };
  return handle;
}

function buildLegend(node, series, opts, handle, thresholds = []) {
  clear(node);
  const items = h("div.lg-items");
  series.forEach((s, i) => {
    const value = h("span.lg-val");
    const item = h("button.lg-item", {
      type: "button", title: "点击显示或隐藏",
      on: {
        click: () => {
          if (!handle?.plot) return;
          const shown = handle.plot.series[i + 1].show;
          handle.plot.setSeries(i + 1, { show: !shown });
          item.classList.toggle("is-off", shown);
        },
      },
    }, swatch(s.style || "theory", s.color, s.dash, !s.pointsOnly), h("span.lg-label", s.label), s.note ? h("span.lg-note", s.note) : null, value);
    if (handle) (handle.legendValues ||= []).push({ value, unit: s.unit ?? opts.unit ?? "", digits: s.digits ?? opts.digits ?? 2, log: !!opts.log });
    items.append(item);
  });
  for (const t of thresholds) {
    items.append(h("span.lg-item.lg-static", thresholdSwatch(t.kind), h("span.lg-label", t.label || "判据")));
  }
  node.append(items);
  if (handle) node.append(handle.cursorTime = h("span.lg-time"));
}

function updateLegendValues(u, handle) {
  const idx = u.cursor.idx;
  const { xUnit, xName } = handle.opts;
  if (handle.cursorTime) {
    handle.cursorTime.textContent = idx == null ? ""
      : `光标 ${xName || !xUnit ? `${xName || "t"} = ` : ""}${num(u.data[0][idx], 3)} ${xUnit || "s"}`;
  }
  (handle.legendValues || []).forEach((slot, i) => {
    const v = idx == null ? null : (handle.raw?.[i] ?? u.data[i + 1])?.[idx];
    const text = v == null ? "" : `${slot.log ? sci(v, 2) : num(v, slot.digits)} ${slot.unit}`.trim();
    if (slot.value.textContent !== text) slot.value.textContent = text;
  });
}
