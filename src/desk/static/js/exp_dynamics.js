// Experiment 3 (dynamics): 准备与概念, 选工况, 手算录入, 理论计算, 仿真计算, 实验测量, 三方对照. Two pushes that differ in one
// factor go through all steps. Every view only shows what the backend says; gating and judgements come from the snapshot.

import {
  h, clear, Region, button, busy, banner, chip, segmented, tabs, table, num, fixed, section, progressBar, mathText, tex, measure, limit, modal, SOURCES,
} from "./ui.js";
import { CHART } from "./theme.js";
import { lineChart, dataList, destroyCharts } from "./charts.js";
import { StepView, PrepareBase, Dock, Timeline, figures, verdict } from "./step_view.js";
import { AnswerSheet } from "./answers.js";
import { CompareBase } from "./compare.js";
import { groupBars } from "./bars.js";
import { LiveLoad, ReadingControl } from "./reading.js";
import { readinessBlock, readinessKey, realReady } from "./arm.js";
import { cot, wedgeView } from "./wedge.js";
import { SandCloud, speedLegend } from "./push3d.js";

const FACTORS = [
  { value: "depth", field: "depth_mm", label: "插入深度", symbol: "d", unit: " mm" },
  { value: "rake", field: "rake_deg", label: "推板倾角", symbol: "\\alpha", unit: "°" },
  { value: "speed", field: "speed_mm_s", label: "推进速度", symbol: "v", unit: " mm/s" },
];
const QUANTITIES = [
  { key: "H", name: "水平阻力", unit: "N", digits: 2 }, { key: "V", name: "竖直力", unit: "N", digits: 2 },
  { key: "M", name: "力矩", unit: "N·m", digits: 3 }, { key: "W", name: "阻力功", unit: "J", digits: 2 },
];
const CURVES = QUANTITIES.slice(0, 3);
const TABS = CURVES.map(({ key, name }) => ({ key, label: `${name} $${key}$` }));
const STROKE_MM = 100;
const SHOWN_MM = 40;            // the push distance the theory is worked out at
const GRID = Array.from({ length: STROKE_MM + 1 }, (_, i) => i);
const FINE = Array.from({ length: 2 * STROKE_MM + 1 }, (_, i) => i / 2);
const BAND = { from: 20, to: 60, label: "求平均值的一段" };
const SECOND = { color: CHART.second, dash: [12, 4, 3, 4] };       // the theory of the second push beside that of the first
const Y_WIDTH = 60;

const about = (item) => `深 ${item.depth_mm}\u00a0mm，倾角 ${item.rake_deg}°，${item.speed_mm_s}\u00a0mm/s`;
const quantity = (key) => QUANTITIES.find((item) => item.key === key);
const symbolOf = ({ key, name, unit }) => h("span", `${name} `, tex(key), ` (${unit})`);

/** Values of a curve at the points of `grid`, null where the curve does not reach. */
function onGrid(xs, ys, grid) {
  let i = 0;
  return grid.map((x) => {
    if (!xs?.length || x < xs[0] - 1e-6 || x > xs[xs.length - 1] + 1e-6) return null;
    while (i < xs.length - 2 && xs[i + 1] < x) i++;
    const share = xs[i + 1] > xs[i] ? (x - xs[i]) / (xs[i + 1] - xs[i]) : 0;
    return ys[i] + (ys[i + 1] - ys[i]) * Math.max(0, Math.min(1, share));
  });
}

/** The mean of several curves where all of them have a value. */
const meanOf = (curves) => GRID.map((_, i) => (curves.every((c) => c[i] != null) ? curves.reduce((sum, c) => sum + c[i], 0) / curves.length : null));

const strokeAxis = { xLabel: "推进距离 s (mm)", xUnit: "mm", xName: "s", band: BAND };

// The sand files are large and do not change while the software runs: the last two stay here.
const sandFiles = new Map();
async function sandFile(url) {
  if (!sandFiles.has(url)) {
    const loading = fetch(url, { cache: "no-store" }).then((response) => {
      if (!response.ok) throw new Error("没有沙粒数据");
      return response.arrayBuffer();
    });
    sandFiles.set(url, loading);
    loading.catch(() => sandFiles.delete(url));
    if (sandFiles.size > 2) sandFiles.delete(sandFiles.keys().next().value);
  }
  return sandFiles.get(url);
}

// ================================================================== the 3D view of every step
/** Mixed into every step: the arm with the push plate over the sand box. */
const Box3D = (Base) => class extends Base {
  get plate() {
    return this.app.scene.plateOf("push");
  }

  /** The arm above the box, or with the plate in the sand (`where`: above or inside), held for a push. */
  pose(item, where = "above") {
    const { scene } = this.app;
    const poses = this.plate?.shape.poses[`${item.depth_mm} ${item.rake_deg}`];
    if (poses) scene.setPose(poses[where]);
  }

  /** Nothing of the last step left, the box in the picture. */
  clearScene() {
    const { scene } = this.app;
    scene.clearTraces();
    scene.setFoot(null);
    scene.setActiveJoints([]);
    scene.setCloseUp(true);
  }

  /** Subclasses draw their picture here; again when the plate comes on the arm later. */
  draw() {}

  onPlate() {
    this.draw();
  }

  unmount() {
    this.plate?.setForces(null);
    this.plate?.setWeight(0);
    this.plate?.setSand(null);
    this.app.scene.setLegend(null);
    super.unmount();
  }
};

/** A step that looks at one of the two pushes at a time. */
class PushStep extends Box3D(StepView) {
  constructor(app, key) {
    super(app, key);
    this.chosen = 0;
  }

  get cases() {
    return this.snap.condition?.cases || [];
  }

  get case() {
    return this.cases[this.chosen] || this.cases[0];
  }

  picker() {
    return h("div", segmented(this.cases.map((item, i) => ({ value: i, label: `工况 ${i + 1}`, title: about(item) })), this.chosen, (i) => this.choose(i), { size: "lg" }),
      h("p.preset-sum.case-line", about(this.case)));
  }

  choose(index) {
    this.chosen = index;
    this.draw();
    this.update(this.snap);
    this.dock?.refresh();
  }

  /** The forces of the theory at SHOWN_MM on the plate in the sand. */
  drawTheory() {
    const item = this.case;
    const result = this.snap.theory?.cases[item?.key];
    if (!item || !this.plate) return;
    this.pose(item, "inside");
    this.plate.setForces(result || null, { at: [SHOWN_MM / 1000, -item.depth_mm / 1000], rake: item.rake_deg, height: result?.height_mm / 1000 });
  }
}

// ================================================================== 1 准备与概念
const EXAMPLE = { depth_mm: 50, rake_deg: 60 };

class PrepareView extends Box3D(PrepareBase) {
  setScene() {
    this.clearScene();
    this.draw();
  }

  draw() {
    this.pose(EXAMPLE);
  }

  dockItems() {
    return this.roomy ? [{ key: "wedge", label: "推板与楔体" }] : [{ key: "wedge", label: "推板与楔体" }, { key: "notes", label: "符号与单位" }];
  }

  renderDock(key, body) {
    if (key === "notes") {
      body.append(this.notes());
      return;
    }
    const sketch = wedgeView({ depth: 50, rake: 60, stroke: 40, beta: 21, sensor: true, weight: true });
    body.append(this.roomy ? h("div.dock-split.is-given", sketch, h("div.dock-side", this.notes())) : sketch);
  }

  notes() {
    const rows = [
      ["$d$", "插入深度，板尖到沙面的距离"], ["$\\alpha$", "推板倾角，板面与水平面的夹角"], ["$\\beta$", "滑动面与水平面的夹角"],
      ["$s$", "推进距离，全程 $s_m=100$ mm"], ["$G$", "楔体连同堆沙的重力"], ["$w$", "板宽"], ["$\\gamma$", "沙的重度"],
      ["$\\delta$", "板与沙的摩擦角"], ["$\\varphi_r$", "滑动面上的摩擦角，$\\tan\\varphi_r=\\sin\\varphi$，$\\varphi$ 为沙的内摩擦角"],
      ["$H_1,\\ H_0$", "楔体公式的水平力，$H_0$ 为 $s=0$ 时的值"], ["$k,\\ R$", "滑动面系数、板宽系数"],
      ["$x_s,\\ z_s$", "传感器坐标轴，$z_s$ 沿板面指向板尖"], ["单位", "力 N，力矩 N·m，功 J"],
    ];
    return h("dl.notes.is-wide", rows.map(([name, text]) => h("div", h("dt", mathText(name)), h("dd", mathText(text)))));
  }
}

// ================================================================== 2 选工况
class ConditionView extends Box3D(StepView) {
  mount() {
    this.app.layout("split");
    this.clearScene();
    const pair = this.snap.condition?.cases || this.snap.form.default.map((key) => this.snap.form.cases.find((item) => item.key === key));
    this.first = this.sizes(pair[0]);
    this.factor = (FACTORS.find(({ field }) => pair[0][field] !== pair[1][field]) || FACTORS[0]).value;
    this.shown = 0;
    this.f = this.frame("选定第一个工况，再选一个因素改变，得到第二个工况。");
    this.region = new Region(h("div"));
    this.result = new Region(h("div"));
    this.f.body.append(this.region.node, this.result.node);
    this.dock = new Dock(this.app, this.prefix, [{ key: "pair", label: "本组的两个工况" }], "pair", (key, body) => this.renderPair(body));
    this.draw();
  }

  sizes(item) {
    return Object.fromEntries(FACTORS.map(({ field }) => [field, item[field]]));
  }

  levels(field) {
    return [...new Set(this.snap.form.cases.map((item) => item[field]))].sort((a, b) => a - b);
  }

  /** Both pushes: the second has the other value of the factor. */
  get pair() {
    const { field } = FACTORS.find((item) => item.value === this.factor);
    const second = { ...this.first, [field]: this.levels(field).find((value) => value !== this.first[field]) };
    return [this.first, second].map((wanted) => this.snap.form.cases.find((item) => FACTORS.every((f) => item[f.field] === wanted[f.field])));
  }

  isDirty() {
    const c = this.snap.condition;
    return !c || JSON.stringify(c.cases.map((item) => item.key)) !== JSON.stringify(this.pair.map((item) => item.key));
  }

  draw() {
    this.pose(this.pair[this.shown], "inside");
  }

  change(edit) {
    edit();
    this.draw();
    this.update(this.snap);
    this.dock.refresh();
  }

  update(snap) {
    const settled = snap.condition?.ok && !this.isDirty();
    this.region.render([this.first, this.factor, snap.form, this.app.moving, snap.busy], (node) => this.renderForm(node));
    this.result.render([snap.condition?.problems, this.isDirty()], (node) => {
      const problems = this.isDirty() ? [] : snap.condition.problems;
      if (problems.length) node.append(banner("warn", "这两个工况不能用", h("ul.plain", problems.map((line) => h("li", line)))));
    });
    clear(this.f.foot);
    if (settled) {
      this.f.foot.append(this.nextButton("下一步：手算录入", "handcalc"));
      return;
    }
    const check = button("确定工况", { kind: "primary", cls: "btn-block", disabled: !!snap.busy || this.app.moving });
    check.addEventListener("click", () => busy(check, () => this.post("/condition", { cases: this.pair.map((item) => item.key) })));
    this.f.foot.append(check);
  }

  renderForm(node) {
    const disabled = this.app.moving || !!this.snap.busy;
    const rows = FACTORS.map(({ field, label, unit }) => h("div.pick-row", h("span", label),
      segmented(this.levels(field).map((value) => ({ value, label: `${value}${unit}`, disabled })), this.first[field],
        (value) => this.change(() => {
          this.first[field] = value;
          this.shown = 0;
        }))));
    const changed = FACTORS.find((item) => item.value === this.factor);
    node.append(section("工况 1", {}, h("div.pick-rows", rows)),
      section("工况 2", {}, h("div.pick-rows", h("div.pick-row", h("span", "改变"),
        segmented(FACTORS.map(({ value, label }) => ({ value, label: label.slice(2), disabled, title: label })), this.factor, (value) => this.change(() => {
          this.factor = value;
          this.shown = 1;
        }))), h("p.pick-sum", `${changed.label}改为 ${this.pair[1][changed.field]}${changed.unit}，其余与工况 1 相同。`))),
      section("沙的参数", {}, h("p", mathText(sandText(this.snap.form.sand)))));
  }

  renderPair(body) {
    body.append(h("div.wd-pair", this.pair.map((item, i) => sketchOf(item, i, {
      stroke: 0, off: i !== this.shown, onClick: () => {
        this.shown = i;
        this.draw();
        this.dock.refresh();
      },
    }))));
  }
}

const sandText = (sand) => `重度 $\\gamma=${num(sand.unit_weight_kn_m3, 2)}$ kN/m³，内摩擦角 $\\varphi=${num(sand.friction_deg, 1)}^\\circ$，板与沙的摩擦角 $\\delta=${num(sand.wall_friction_deg, 1)}^\\circ$`;

/** One of the two pushes from the side with its caption; a click shows it in the 3D view. */
function sketchOf(item, index, { stroke, beta, forces, off = false, onClick }) {
  return h("div.wd-one", { class: off ? "is-off" : "", on: onClick ? { click: onClick } : undefined },
    wedgeView({ depth: item.depth_mm, rake: item.rake_deg, stroke, beta, forces }), h("div.wd-caption", h("b", `工况 ${index + 1}`), `　${about(item)}`));
}

// ================================================================== 3 手算录入
class HandcalcView extends Box3D(StepView) {
  mount() {
    this.app.layout("split");
    this.clearScene();
    const typed = this.app.handcalcInputs[`${this.snap.session?.id} ${this.snap.condition?.fingerprint}`] ||= {};
    this.sheet = new AnswerSheet(typed, () => this.renderFoot(this.snap.handcalc));
    this.f = this.frame("计算水平阻力、竖直力、力矩和阻力功。可以分次提交，每项有 3 次机会，也可以直接进入下一步。");
    this.items = new Region(h("div"));
    this.f.body.append(this.items.node);
    this.watchDock(1080, () => this.dock.setItems(this.dockItems()));
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "given", (key, body) => this.renderDock(key, body));
    this.draw();
  }

  dockItems() {
    const sketch = { key: "wedge", label: "示意图" };
    return this.roomy ? [{ key: "given", label: "已知量与公式" }, sketch] : [{ key: "given", label: "已知量" }, { key: "formula", label: "公式" }, sketch];
  }

  draw() {
    const item = this.snap.handcalc?.case;
    if (item) this.pose(item, "inside");
  }

  update(snap) {
    const hc = snap.handcalc;
    this.items.render([hc?.items, hc?.case, this.app.moving], (node) => this.renderItems(node, hc));
    this.renderFoot(hc);
    const key = JSON.stringify([hc?.case, hc?.given, hc?.sand]);
    if (key !== this.givenKey) {
      this.givenKey = key;
      this.draw();
      this.dock.refresh();
    }
  }

  renderItems(node, hc) {
    if (!hc) return;
    node.append(section(null, {}, h("p.pick-sum", `手算的工况：${about(hc.case)}`),
      hc.own ? null : h("p.note", "本组两个工况的深度和倾角都与手册的算例相同，所以手算另一种倾角。")));
    for (const group of [...new Set(hc.items.map((item) => item.group))]) {
      node.append(section(group, {}, hc.items.filter((item) => item.group === group).map((item) => this.sheet.row(item, {
        label: item.label, names: item.names.map((name) => tex(name)), disabled: this.app.moving,
        note: item.names.length > 1 && item.judgement?.value <= item.judgement?.threshold ? "力正确，$\\beta$ 应相差不超过 2°" : undefined,
        answer: item.answer?.map((v, i) => (i ? `${num(v, 0)}°` : num(v, { N: 2, mm: 1, "N·m": 3, J: 2 }[item.unit]))).join("，"),
      }))));
    }
  }

  renderFoot(hc) {
    clear(this.f.foot);
    if (!hc) return;
    if (hc.unlocked) {
      this.f.foot.append(this.nextButton("下一步：理论计算", "theory"));
      return;
    }
    const values = this.sheet.pending(hc.items);
    const count = Object.keys(values).length;
    const btn = button(count ? `提交 ${count} 项` : "提交", { kind: "primary", cls: "btn-block", disabled: !count || this.app.moving });
    btn.addEventListener("click", () => busy(btn, () => this.post("/handcalc", { values })));
    this.f.foot.append(btn, this.nextButton("下一步：理论计算", "theory", { kind: "secondary" }));
  }

  renderDock(key, body) {
    const hc = this.snap.handcalc;
    if (!hc) return;
    if (key === "wedge") body.append(wedgeView({ depth: hc.case.depth_mm, rake: hc.case.rake_deg, stroke: SHOWN_MM, beta: 20, weight: true }));
    else if (key === "formula") body.append(this.formulas());
    else body.append(this.roomy ? h("div.dock-split.is-push", this.given(hc), this.formulas()) : this.given(hc));
  }

  given({ case: item, given, sand }) {
    const rows = [
      ["插入深度", `d=${item.depth_mm}\\ \\mathrm{mm}`], ["重度", `\\gamma=${num(sand.unit_weight_kn_m3, 2)}\\ \\mathrm{kN/m^3}`],
      ["推板倾角", `\\alpha=${item.rake_deg}^\\circ`], ["内摩擦角", `\\varphi=${num(sand.friction_deg, 1)}^\\circ`],
      ["推进速度", `v=${item.speed_mm_s}\\ \\mathrm{mm/s}`], ["板与沙的摩擦角", `\\delta=${num(sand.wall_friction_deg, 1)}^\\circ`],
      ["板宽", `w=${num(given.width_mm, 0)}\\ \\mathrm{mm}`], ["滑动面系数", `k=${fixed(given.k, 2)}`],
      ["板长", `L=${num(given.length_mm, 0)}\\ \\mathrm{mm}`], ["板宽系数", `R=${fixed(given.R, 2)}`],
      ["推进全程", `s_m=${num(given.stroke_mm, 0)}\\ \\mathrm{mm}`], ["推板质量", `m=${num(given.plate_kg, 3)}\\ \\mathrm{kg}`],
      ["起步时间", `t_0=${num(given.ramp_s, 1)}\\ \\mathrm{s}`],
    ];
    return h("dl.given-list", rows.map(([name, value]) => [h("dt", name), h("dd", tex(value))]));
  }

  formulas() {
    return h("div.formulas.is-push",
      tex("G=\\gamma wd^2\\left(\\dfrac{\\cot\\alpha+\\cot\\beta}{2}+\\dfrac{s}{d}\\right)"),
      tex("H_1=\\min\\limits_\\beta\\dfrac{G}{\\cot(\\alpha+\\delta)+\\cot(\\beta+\\varphi_r)}"),
      tex("\\tan\\varphi_r=\\sin\\varphi,\\quad H_0=H_1\\big|_{s=0}"), tex("H=k\\,[RH_0+H_1-H_0]"),
      tex("V=-H\\cot(\\alpha+\\delta)"), tex("h=\\dfrac13\\left(d+\\dfrac{s}{\\cot\\alpha+\\cot\\beta}\\right)"),
      tex("F_n=H\\sin\\alpha-V\\cos\\alpha"), tex("M=F_n\\left(L-\\dfrac{h}{\\sin\\alpha}\\right)"),
      tex("W\\approx\\dfrac{s_m}{6}\\left[H(0)+4H\\left(\\tfrac{s_m}{2}\\right)+H(s_m)\\right]"), tex("F^*=m\\,\\dfrac{\\pi v}{2t_0}"));
  }
}

// ================================================================== 4 理论计算
class TheoryView extends PushStep {
  mount() {
    this.app.layout("split");
    this.clearScene();
    this.stroke = SHOWN_MM;
    this.f = this.frame("比较两个工况的受力，看改变的因素有什么影响。");
    this.body = new Region(h("div"));
    this.f.body.append(this.body.node);
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "H", (key, body) => this.renderDock(key, body));
    this.draw();
    this.load();
  }

  dockItems() {
    const disabled = !this.snap.theory;
    return [...TABS, { key: "wedge", label: "楔体" }, { key: "all", label: "8 个工况" }].map((item) => ({ ...item, disabled }));
  }

  draw() {
    this.drawTheory();
  }

  async load() {
    this.loadedFor = !!this.snap.theory;
    const series = await this.latest(this.loadedFor ? this.app.series("theory") : null);
    if (series === undefined) return;
    this.series = series;
    this.dock.setItems(this.dockItems());
  }

  update(snap) {
    const done = !!snap.theory;
    if (done !== this.loadedFor) {
      this.load();
      this.draw();
    }
    this.body.render([snap.theory, this.chosen], (node) => (done ? this.renderValues(node) : null));
    clear(this.f.foot);
    if (done) this.f.foot.append(this.nextButton("下一步：仿真计算", "simulation"));
    else this.f.foot.append(this.actionButton("开始计算", "正在计算…", { busyKey: "理论计算", onClick: () => this.post("/theory") }));
  }

  renderValues(node) {
    const results = this.cases.map((item) => this.snap.theory.cases[item.key]);
    const rows = QUANTITIES.map((item) => [symbolOf(item), ...results.map((result) => fixed(result[item.key], item.digits))]);
    rows.push([h("span", "惯性力 ", tex("F^*"), " (N)"), ...results.map((result) => fixed(result.inertia, 3))]);
    const ratio = results[1].H / results[0].H;
    const { label } = FACTORS.find((item) => item.value === this.snap.condition.factor);
    const more = Math.abs(ratio - 1) < 0.005 ? "两个工况的水平阻力相同" : `工况 2 的水平阻力是工况 1 的 ${num(ratio, 2)} 倍`;
    node.append(section(null, {}, this.picker()),
      section(`${label}的影响`, {}, figures(results.map((result, i) => ({ name: h("span", `工况 ${i + 1} 的 `, tex("H")), value: fixed(result.H, quantity("H").digits), unit: "N" })), 2),
        h("p", `${more}。`),
        h("p", `起步时的惯性力不到水平阻力的 ${num(Math.max(0.1, Math.ceil(1000 * Math.max(...results.map((r) => r.inertia / r.H))) / 10), 1)}%，推沙过程可以看作准静态过程。`)),
      section(SOURCES.theory, {}, table(["", { label: "工况 1", num: true }, { label: "工况 2", num: true }], rows, { cls: "dtable-values" }),
        h("p.note", mathText(`$H$、$V$、$M$ 取推进 ${SHOWN_MM} mm 时的值，$W$ 是推进全程的值。`))));
  }

  renderDock(key, body) {
    const { theory } = this.snap;
    if (!theory || !this.series) {
      body.append(h("div.chart-empty", theory ? "" : "计算后显示结果"));
      return;
    }
    if (key === "all") this.renderAll(body, theory);
    else if (key === "wedge") this.renderWedges(body);
    else this.renderCurve(body, quantity(key));
  }

  renderCurve(body, item) {
    const curves = this.cases.map((found) => onGrid(this.series.stroke_mm, this.series.cases[found.key][item.key], GRID));
    const series = curves.map((values, i) => ({ label: `工况 ${i + 1}`, values, style: "theory", unit: item.unit, ...(i ? SECOND : {}) }));
    const plot = h("div.listed-plot");
    const list = dataList(GRID, series, { ...item, ...strokeAxis, onPick: (s) => [this.chart, list].forEach((part) => part.setMarker(s)) });
    body.append(h("div.listed.listed-2", plot, list.node));
    this.chart = lineChart(`${this.prefix}${item.key}`, plot, { x: GRID, series, yLabel: `${item.name} ${item.key} (${item.unit})`, ...item, ...strokeAxis, band: null, marks: list.marks });
  }

  /** Both wedges at a push distance the student moves: the rupture plane turns and the sand piles up. */
  renderWedges(body) {
    const pair = h("div.wd-pair");
    const value = h("span");
    const range = h("input.tl-range", { type: "range", min: 0, max: STROKE_MM, step: 2, value: this.stroke, "aria-label": "推进距离" });
    const show = () => {
      range.style.setProperty("--pct", `${this.stroke}%`);
      value.textContent = `s = ${this.stroke} mm`;
      clear(pair).append(...this.cases.map((item, i) => {
        const at = (values) => onGrid(this.series.stroke_mm, values, [this.stroke])[0];
        const beta = at(this.series.beta_deg[item.key]);
        const height = (item.depth_mm + this.stroke / (cot(item.rake_deg) + cot(beta))) / 3;
        const { H, V } = this.series.cases[item.key];
        const node = sketchOf(item, i, { stroke: this.stroke, beta, forces: { H: at(H), V: at(V), height } });
        node.lastChild.append(h("span", "，", tex(`\\beta=${num(beta, 0)}^\\circ`)));
        return node;
      }));
    };
    range.addEventListener("input", () => {
      this.stroke = Number(range.value);
      show();
    });
    show();
    body.append(h("div.wd-slide", pair, h("label.wd-slider", h("span", "推进距离"), range, value)));
  }

  renderAll(body, theory) {
    const mine = this.cases.map((item) => item.key);
    body.append(h("div.dock-scroll", table(["", "深度 (mm)", "倾角 (°)", "速度 (mm/s)", ...QUANTITIES.map((item) => ({ label: h("span", tex(item.key), ` (${item.unit})`), num: true }))],
      theory.table.map((row) => [mine.includes(row.key) ? `工况 ${mine.indexOf(row.key) + 1}` : "", String(row.depth_mm), String(row.rake_deg), String(row.speed_mm_s),
        ...QUANTITIES.map((item) => fixed(row[item.key], item.digits))]), { rowClass: (row, i) => (mine.includes(theory.table[i].key) ? "is-hl" : "") })));
  }
}

// ================================================================== 5 仿真计算
class SimulationView extends PushStep {
  mount() {
    this.app.layout("split");
    this.clearScene();
    this.f = this.frame("仿真用大量沙粒算出推板受到的力，计算时间长，结果已经事先算好。观察推板前方的堆沙和滑动面。");
    this.body = new Region(h("div"));
    this.f.body.append(this.body.node);
    this.dock = new Dock(this.app, this.prefix, TABS, "H", (key, body) => this.renderChart(key, body));
    this.draw();
    this.load();
  }

  async load() {
    const { simulation } = this.snap;
    const done = simulation?.state === "done";
    this.loadedFor = this.stateOf(simulation);
    this.series = null;
    this.empty = done ? "正在读取…" : "查看仿真结果后显示曲线";
    this.dock.refresh();
    const found = await this.latest(done ? Promise.all([this.app.series("simulation"), this.app.series("theory")]) : []);
    if (!found) return;
    [this.series, this.theory] = found;
    if (done && !this.series) this.empty = "没有读到仿真曲线，请告诉老师";
    this.dock.refresh();
    this.draw();
  }

  stateOf(simulation) {
    return JSON.stringify([simulation?.state, simulation?.place]);
  }

  /** The poses of the push with the time slider, and the sand when there is any. */
  draw() {
    const item = this.case;
    const curve = this.series?.cases[item?.key];
    this.timeline?.destroy();
    this.timeline = null;
    if (!curve?.poses?.matrices?.length) {
      this.app.scene.setFoot(null);
      if (item) this.pose(item, "inside");
      return;
    }
    const { stroke_mm: strokes, matrices } = curve.poses;
    this.timeline = new Timeline({
      times: strokes, unit: "mm", digits: 0, rate: item.speed_mm_s, name: "推进距离",
      onChange: (i, s) => {
        this.app.scene.setPose(matrices[i]);
        this.plate?.showSand(i);
        this.marker = s;
        this.chart?.setMarker(s);
      },
    });
    this.app.scene.setFoot(this.timeline.node);
    this.app.scene.setPose(matrices[0]);
    this.marker = strokes[0];
    this.chart?.setMarker(this.marker);
    this.pour(curve.sand, item.key);
  }

  async pour(sand, key) {
    this.plate?.setSand(null);
    this.app.scene.setLegend(null);
    this.cloud?.dispose();
    this.cloud = null;
    this.noSand = false;
    if (!sand || !this.plate) return;
    try {
      const buffer = await sandFile(sand.url);
      if (!this.app.isMounted(this) || this.case.key !== key || !this.plate || this.cloud) return;
      this.cloud = new SandCloud(sand, buffer);
    } catch (error) {
      console.error(error);
      if (this.app.isMounted(this) && this.case.key === key) {
        this.noSand = true;
        this.update(this.snap);
      }
      return;
    }
    this.plate.setSand(this.cloud);
    this.plate.showSand(this.timeline?.index || 0);
    this.app.scene.setLegend(speedLegend(1000 * sand.speed_m_s));
  }

  unmount() {
    super.unmount();
    this.cloud?.dispose();
    this.cloud = null;
  }

  update(snap) {
    const sim = snap.simulation || { state: "idle" };
    if (this.stateOf(snap.simulation) !== this.loadedFor) this.load();
    this.body.render([sim, this.chosen, snap.theory, this.noSand], (node) => this.renderBody(node, sim));
    clear(this.f.foot);
    if (sim.state === "done") this.f.foot.append(this.nextButton("下一步：实验测量", "real"));
    else {
      this.f.foot.append(this.actionButton("查看仿真结果", "正在读取…", {
        busyKey: "仿真计算", working: sim.state === "running", onClick: () => this.post("/simulation"),
      }));
    }
  }

  renderBody(node, sim) {
    if (sim.state === "running") node.append(section(null, {}, progressBar(NaN)));
    else if (sim.state === "failed") node.append(section(null, {}, banner("warn", "没有读到仿真结果", "请告诉老师。")));
    if (sim.state !== "done") return;
    const item = this.case;
    const [got, wanted] = [sim.cases[item.key], this.snap.theory?.cases[item.key]];
    node.append(section(null, {}, this.picker()));
    if (sim.collision && !sim.collision.ok) node.append(banner("warn", "现在的沙箱位置不能做这组工况", sim.collision.message));
    if (!sim.fits) node.append(banner("info", "仿真用的是另一组沙的参数", "数值与理论计算值的差别不能说明问题，只看变化的趋势。"));
    node.append(section("与理论计算值比较", {}, table(["", { label: SOURCES.theory, num: true }, { label: SOURCES.simulation, num: true }],
      QUANTITIES.map((q) => [symbolOf(q), fixed(wanted?.[q.key], q.digits), fixed(got[q.key], q.digits)]), { cls: "dtable-values" }),
    h("p.note", mathText(`仿真的 $H$、$V$、$M$ 取推进 ${BAND.from}～${BAND.to} mm 的平均值，理论取推进 ${SHOWN_MM} mm 时的值。`)),
    item.speed_mm_s <= 10 ? h("p.note", "推进速度为 10 mm/s 时，仿真计算值因计算误差偏低 5%～14%，不是速度的影响。") : null,
    got.sand && !this.noSand ? null : h("p.note", "没有读到这个工况的沙粒，只显示曲线。需要看沙粒时请告诉老师。")));
  }

  renderChart(key, body) {
    const item = quantity(key);
    const [found, curve] = [this.case?.key, this.series?.cases[this.case?.key]];
    const series = curve ? [
      { label: SOURCES.theory, values: onGrid(this.theory?.stroke_mm, this.theory?.cases[found]?.[key], GRID), style: "theory", unit: item.unit },
      { label: SOURCES.simulation, values: onGrid(curve.stroke_mm, curve[key], GRID), style: "simulation", unit: item.unit },
    ] : [];
    const opts = { x: curve ? GRID : [], series, yLabel: `${item.name} ${key} (${item.unit})`, ...item, ...strokeAxis, empty: this.empty };
    if (!curve) {
      this.chart = lineChart(`${this.prefix}${key}`, body, opts);
      return;
    }
    const plot = h("div.listed-plot");
    const list = dataList(GRID, series, { ...item, ...strokeAxis, onPick: (s) => this.timeline?.setTime(s) });
    body.append(h("div.listed.listed-2", plot, list.node));
    const handle = lineChart(`${this.prefix}${key}`, plot, { ...opts, marks: list.marks, onPick: (s) => this.timeline?.setTime(s) });
    this.chart = {
      setMarker: (s) => {
        handle.setMarker(s);
        list.setMarker(s);
      },
    };
    this.chart.setMarker(this.marker);
  }
}

// ================================================================== 6 实验测量
const START = { label: "移到起点", path: "/api/e3/real/arm", body: { phase: "start" } };
const PUSH = { label: "推沙", path: "/api/e3/real/arm", body: { phase: "push" } };
const LIFT = { label: "抬出推板", path: "/api/e3/lift", body: {} };
const LIFT_TEXT = "推板停在沙里。请老师在场，先点「抬出推板」，再按住运行按钮，推板沿板面慢慢抬出，到沙面上方停下。";

class RealView extends PushStep {
  mount() {
    this.app.layout("split");
    this.clearScene();
    this.live3 = null;              // H and V of the push under way, on the grid FINE
    this.tabFor = undefined;        // what the tab below was chosen for
    this.f = this.frame("每个工况先自检，再推沙 3 次。每次推沙前都要刮平沙面并清零。");
    this.notes = new Region(h("div"));
    this.prep = new Region(h("div"));
    this.now = new Region(h("div"));
    this.live = new LiveLoad("还没有清零，读数包括推板的重力", [0, 2, 4]);
    this.liveBlock = section("传感器读数", {}, this.live.node);
    this.stages = new Region(h("div"));
    this.f.body.append(this.notes.node, this.prep.node, this.now.node, this.liveBlock, this.stages.node);
    this.control = new ReadingControl(this.app, {
      paths: { arm: START.path, disarm: "/api/e3/real/disarm", reading: "/api/e3/reading", cancel: "/api/e3/reading/cancel" },
      poseName: "起点", body: START.body, onHold: () => this.update(this.snap),
    });
    this.extra = h("div.read-extra");
    this.nextRow = h("div");
    this.f.foot.append(this.control.node, this.extra, this.nextRow);
    this.watchDock(1000, () => this.dock.refresh(), 200);
    this.dock = new Dock(this.app, this.prefix, [...TABS.slice(0, 2), { key: "check", label: "自检" }], "H", (key, body) => this.renderDock(key, body));
    this.load();
  }

  unmount() {
    this.control.destroy();
    super.unmount();
  }

  get data() {
    return this.snap.measure;
  }

  get index() {
    return Math.max(0, this.cases.findIndex((item) => item.key === this.data?.active));
  }

  get case() {
    return this.cases[this.index];
  }

  get item() {
    return this.data?.cases[this.data.active];
  }

  get last() {
    return this.item?.runs[this.item.runs.length - 1];
  }

  /** A push is under way: the arm is down in the box because it has to be. */
  get pushing() {
    return this.last?.state === "running" && (this.app.moving || !!this.snap.status?.armed);
  }

  /** Nothing about the records can be changed now. */
  get occupied() {
    const { status, busy: working } = this.snap;
    return this.app.moving || !!working || !!status?.armed || !!status?.low;
  }

  async load() {
    this.loadedFor = this.runsKey();
    const found = await this.latest(Promise.all([this.app.series("theory"), this.app.series("measure")]));
    if (!found) return;
    [this.theory, this.measured] = found;
    // The curve of the last push stays until it is one of the valid ones or given up.
    if (!["running", "waiting", "failed"].includes(this.last?.state)) this.live3 = null;
    this.dock.refresh();
  }

  runsKey() {
    return JSON.stringify([this.data?.active, Object.values(this.data?.cases || {}).map((item) => item.runs.map((run) => run.state))]);
  }

  // ---------------------------------------------------------------- what comes next
  /** {key, title, text, reading, motion, done}: the one thing to do now, from the backend's stage and where the arm is. */
  todo() {
    const { status } = this.snap;
    const { at_pose: ready, at_start: atStart } = status?.sensor || {};
    const { stage, runs } = this.item;
    const { last } = this;
    const number = 1 + Math.max(0, ...runs.map((run) => run.number));
    if (this.pushing) return { key: "pushing", title: `第 ${last.number} 次推沙`, motion: PUSH };
    if (status?.low || this.control.lifting) return { key: "lift", title: "抬出推板", text: LIFT_TEXT, motion: LIFT };
    if (last?.state === "running") return { key: "settling", title: `第 ${last.number} 次推沙`, text: "正在处理这次推沙的数据…", motion: PUSH };
    if (stage === "done") return { key: "done" };
    if (stage === "level") {
      return { key: "level", title: "刮平沙面", text: runs.length ? "用刮板把沙面刮平，不要碰推板。" : "取下砝码，再用刮板把沙面刮平，不要碰推板。", confirm: "沙面已刮平" };
    }
    if (!ready || (!atStart && (stage === "zero" || stage === "push"))) {
      return { key: "start", title: "移到起点", text: "推板移到沙面上方的起点。先确认推板上没有挂着砝码。", motion: START };
    }
    return {
      check_zero: { key: stage, title: "自检：清零", text: "推板上不挂砝码", reading: "清零" },
      check: { key: stage, title: "自检：挂砝码", text: `用细绳在推板的挂孔上挂 ${this.data.check.grams} g 砝码。细绳从板的背面垂下，砝码要低于板尖，不碰板、沙和箱壁。`, reading: "读数" },
      zero: { key: stage, title: `第 ${number} 次推沙：清零`, text: "推板上不挂砝码，也不碰到沙", reading: "清零" },
      push: { key: stage, title: `第 ${number} 次推沙`, text: `推板插入沙中，推进 100 mm 后抬出，约 ${num(this.item.push_s, 0)} s。全程按住按钮，中途松开这一次就作废。`, motion: PUSH },
      after: { key: stage, title: `第 ${last?.number} 次推沙：复查零点`, text: "推板已离开沙面，再读一次空载", reading: "读数" },
    }[stage];
  }

  update(snap) {
    if (!this.data || !this.item) return;
    const real = snap.real || {};
    const todo = this.todo();
    const taking = snap.busy === "读数";
    const { occupied } = this;
    this.prep.render([...readinessKey(this.app, real), todo.key, !!todo.motion], (node) => {
      if (!todo.motion && realReady(real)) return;          // a reading: nothing to do about the arm
      if (todo.key !== "level" && todo.key !== "done") node.append(readinessBlock(this.app, real, "机械臂"));
    });
    this.now.render([todo, this.index], (node) => this.renderNow(node, todo));
    this.stages.render([this.data, this.index, occupied], (node) => this.renderStages(node));
    this.notes.render([this.item, todo.key, occupied], (node) => {
      const list = this.notesOf(todo);
      if (list.length) node.append(section(null, {}, list));
    });
    this.showLive(snap.status);
    const weight = todo.key === "check";
    this.plate?.setWeight(weight ? this.data.check.mass_kg : 0, this.data.check.hole_mm / 1000, this.case.rake_deg, weight && !taking);
    this.control.node.hidden = !todo.motion && !todo.reading && !this.app.moving;
    if (todo.key !== "pushing") this.control.progress = null;
    this.control.render(todo.reading ? { key: todo.key, label: todo.reading } : null, todo.motion || null);
    this.renderExtra(todo);
    clear(this.nextRow).append(this.nextButton("下一步：三方对照", "compare", { kind: this.data.complete ? "primary" : "secondary" }));
    if (this.runsKey() !== this.loadedFor) this.load();
    const key = JSON.stringify([this.item.check, todo.key]);
    if (key !== this.tabFor) {
      const wanted = todo.key === "check" || todo.key === "check_zero" || (todo.key === "level" && !this.item.runs.length) ? "check" : this.dock.active === "check" ? "H" : this.dock.active;
      if (this.tabFor === undefined || wanted !== this.dock.active || wanted === "check") this.dock.setActive(wanted);
      this.tabFor = key;
    }
  }

  renderNow(node, todo) {
    if (todo.key === "done") {
      node.append(section("两个工况都已测完", {}, h("p", "进入下一步，与理论计算值和仿真计算值比较。")));
      return;
    }
    node.append(section(todo.title, {}, h("p.case-line", `工况 ${this.index + 1}：${about(this.case)}`),
      todo.key === "pushing" ? h("div.push-far", this.phase = h("span", "正在运行"), this.far = h("b", "")) : h("div.hang", todo.text)));
    if (todo.key === "pushing") this.showFar(null);
  }

  renderExtra(todo) {
    clear(this.extra);
    if (!todo.confirm) return;
    const done = button(todo.confirm, { kind: "primary", cls: "btn-block", disabled: this.app.moving || !!this.snap.busy });
    done.addEventListener("click", () => busy(done, () => this.post("/levelled")));
    this.extra.append(done);
  }

  linkButton(label, onClick) {
    const btn = h("button.link-btn", { type: "button", disabled: this.occupied }, label);
    btn.addEventListener("click", () => busy(btn, onClick));
    return btn;
  }

  notesOf(todo) {
    const { check, checked } = this.item;
    const { last } = this;
    if (check && !checked && todo.key !== "check_zero") {
      const wrong = check.filter((row) => !row.passed).map((row) => h("span", tex(row.name.replace(/^(.)(.)$/, "$1_$2")), ` 相差 ${measure(Math.abs(row.error), row.unit)}，允许 ${limit(row.threshold, row.unit)}`));
      return [banner("warn", "自检不合格", h("span", wrong.map((item, i) => [i ? "；" : "", item]), "。请检查砝码的质量和挂孔，然后重新读数，或者",
        this.linkButton("重新清零和自检", () => this.post("/check/clear")), "。仍不合格时告诉老师。"))];
    }
    if (last?.state === "drifted" && todo.key !== "after") {
      return [banner("warn", `第 ${last.number} 次推沙要重做`, `推沙前后零点变了 ${measure(last.drift_n, "N")}，允许 ${limit(this.data.drift_limit_n, "N")}。请检查推板有没有松动、有没有粘着沙。`)];
    }
    if (last?.state === "failed") return [banner("warn", `第 ${last.number} 次推沙没有完成`, `${last.text}。`)];
    return [];
  }

  renderStages(node) {
    const groups = this.cases.map((found, i) => {
      const item = this.data.cases[found.key];
      const on = i === this.index && item.stage !== "done";
      const again = item.checked && on && ["level", "zero", "push"].includes(item.stage) ? this.linkButton("重测", () => this.post("/check/clear")) : null;
      const state = item.checked ? chip("ok", "合格") : item.check ? chip("warn", "不合格") : "";
      return h("div.case-group", { class: i > this.index ? "is-off" : "" },
        h("div.case-title", h("span", `工况 ${i + 1}：${about(found)}`), item.valid >= this.data.repeats ? chip("ok", "完成") : h("span.note", `${item.valid} / ${this.data.repeats}`)),
        h("div.stages", h("div.stage.is-run", h("span.stage-name", "自检"), h("span.stage-count", state), h("span.stage-again", again)),
          item.runs.map((run) => this.runRow(found, run))));
    });
    node.append(section("进度", {}, groups));
  }

  runRow(found, run) {
    const value = run.result ? h("span.stage-value", tex("H"), ` = ${fixed(run.result.H, 2)} N`) : null;
    const state = { valid: chip("ok", "有效"), waiting: "等待复查零点", running: "正在推沙", discarded: "已作废", drifted: chip("warn", "重做"), failed: chip("warn", "重做") }[run.state];
    const give = run.state === "valid" ? this.linkButton("作废", () => this.askDiscard(found, run)) : null;
    return h("div.stage.is-run", h("span.stage-name", `第 ${run.number} 次`), h("span.stage-count", value, state), h("span.stage-again", give));
  }

  async askDiscard(found, run) {
    await modal({
      title: `第 ${run.number} 次推沙作废`, body: h("p", "沙面没有刮平或有人碰过沙箱时，这一次作废，另做一次。作废后不能恢复。"),
      actions: [{ label: "取消", kind: "ghost", value: false, start: true }, { label: "作废", kind: "primary", submit: async () => {
        await this.post("/runs/discard", { case: found.key, number: run.number });
        return true;
      } }],
    });
  }

  // ---------------------------------------------------------------- live
  onPlate() {
    this.update(this.snap);
  }

  draw() {}

  onStatus(status) {
    if (status.q_deg) this.app.scene.setPoseQ(status.q_deg);
    const key = JSON.stringify([status.low, status.sensor?.at_pose, status.sensor?.at_start, status.moving, status.armed]);
    if (key !== this.statusKey) {
      this.statusKey = key;
      this.update(this.snap);
    }
    this.showLive(status);
    this.control.onStatus(status);
  }

  showLive(status) {
    this.live.show(status?.sensor);
    this.liveBlock.hidden = !status?.sensor?.active;
  }

  onLive(batch) {
    const { q, t } = this.app.live;
    if (q.length) this.app.scene.setPoseQ(q[q.length - 1]);
    if (!this.pushing || !batch.force) return;
    if (!this.live3 || t.length <= (batch.t || []).length) {
      this.live3 = { H: FINE.map(() => null), V: FINE.map(() => null) };
      if (this.dock.active === "check") this.dock.setActive("H");
      else this.dock.refresh();
    }
    const { stroke_mm: strokes } = batch.force;
    strokes.forEach((s, i) => {
      const at = s == null ? -1 : Math.round(2 * s);
      if (at < 0 || at >= FINE.length) return;
      this.live3.H[at] = batch.force.H[i];
      this.live3.V[at] = batch.force.V[i];
    });
    const last = strokes[strokes.length - 1];
    this.showFar(last);
    this.control.progress = this.item.push_s ? Math.min(1, (t[t.length - 1] - t[0]) / this.item.push_s) : null;
    this.control.hold.setProgress(this.control.progress);
    if (this.chartKey) this.chart.setData(FINE, [...this.chartRest, this.live3[this.chartKey]]);
  }

  /** Where the push is: going in, how far along, coming out. */
  showFar(stroke) {
    if (!this.far?.isConnected) return;
    const begun = this.live3?.H.some((value) => value !== null);
    this.phase.textContent = stroke != null ? "推进" : begun ? "抬出" : "插入";
    this.far.textContent = stroke != null ? `${num(Math.max(0, Math.min(STROKE_MM, stroke)), 0)} / ${STROKE_MM} mm` : "";
  }

  // ---------------------------------------------------------------- the pane below
  renderDock(key, body) {
    this.chart = this.chartKey = null;
    if (key === "check") {
      this.renderCheck(body);
      return;
    }
    const item = quantity(key);
    const found = this.case?.key;
    const all = this.measured?.cases[found] || [];
    const runs = all.filter((run) => run.valid);
    const waiting = this.last?.state === "waiting" && all.find((run) => run.number === this.last.number);
    const now = this.live3?.[key] || (waiting && onGrid(waiting.stroke_mm, waiting[key], FINE));
    const rest = [{ label: SOURCES.theory, values: onGrid(this.theory?.stroke_mm, this.theory?.cases[found]?.[key], FINE), style: "theory", unit: item.unit },
      ...runs.map((run) => ({ label: `第 ${run.number} 次`, values: onGrid(run.stroke_mm, run[key], FINE), style: "other", unit: item.unit }))];
    const live = now ? [{ label: "本次", values: now, style: "live", unit: item.unit }] : [];
    this.chartRest = rest.map((line) => line.values);
    this.chartKey = key;
    this.chart = lineChart(`${this.prefix}${key}`, body, {
      x: FINE, series: [...rest, ...live], yLabel: `${item.name} ${key} (${item.unit})`, ...item, ...strokeAxis,
    });
  }

  renderCheck(body) {
    if (!this.item) return;
    const { check } = this.item;
    const { hole_mm: hole, plate_mm: thick, mass_kg: mass } = this.data.check;
    const rows = (check || []).map((row) => [tex(row.name.replace(/^(.)(.)$/, "$1_$2")), fixed(row.theory, row.unit === "N" ? 2 : 3), fixed(row.measured, row.unit === "N" ? 2 : 3),
      fixed(row.error, row.unit === "N" ? 2 : 3), limit(row.threshold), verdict(row.passed), row.unit]);
    const result = check ? table(["", { label: SOURCES.theory, num: true }, { label: SOURCES.measured, num: true }, { label: "误差", num: true }, { label: "允许", num: true }, "", "单位"], rows, { cls: "dtable-cmp" })
      : h("div.chart-empty", "挂上砝码读数后，与理论计算值比较");
    const formulas = h("div.formulas", tex("F_x=-m_cg\\cos\\alpha"), "", tex("F_z=m_cg\\sin\\alpha"), "", tex("M_y=F_x\\,l+F_z\\,t"), "",
      h("p", mathText(`$m_c=${num(mass, 3)}$ kg，$\\alpha=${this.case.rake_deg}^\\circ$，挂孔到传感器原点 $l=${num(hole, 0)}$ mm，板厚 $t=${num(thick, 0)}$ mm。`)));
    body.append(this.roomy ? h("div.dock-split.is-check", h("div", { style: { position: "relative" } }, result), formulas) : h("div.dock-scroll", check ? result : null, formulas));
  }
}

// ================================================================== 7 三方对照
class CompareView extends CompareBase {
  constructor(app, key) {
    super(app, key);
    this.chosen = 0;
    this.quantity = "H";
  }

  get intro() {
    return "以实验测量值为准，看理论计算值和仿真计算值相差多少。";
  }

  get questions() {
    return ["阻力随推进距离怎样变化，原因是什么？", "两个工况的阻力为什么不同？", "3 次测量的差别有多大，主要来自哪里？"];
  }

  get cases() {
    return this.snap.compare?.cases || [];
  }

  async load() {
    const wanted = !!this.snap.compare;
    this.loadedFor = JSON.stringify([wanted, this.snap.measure?.cases]);
    this.empty = "正在读取…";
    const series = await this.latest(wanted ? this.app.series("compare") : null);
    if (series === undefined) return;
    this.series = series;
    this.empty = "没有读到曲线，请告诉老师";
    this.update(this.snap);
    this.renderPlots();
  }

  update(snap) {
    if (JSON.stringify([!!snap.compare, snap.measure?.cases]) !== this.loadedFor) this.load();
    super.update(snap);
  }

  sideKey(cmp) {
    return [cmp?.cases, cmp?.fits, this.chosen, this.series?.simulated];
  }

  show(edit) {
    edit();
    this.update(this.snap);
    this.renderPlots();
  }

  renderHead() {
    this.head.render([this.cases.map((item) => item.key), this.chosen, this.quantity], (node) => {
      const items = this.cases.map((item, i) => ({ key: i, label: `工况 ${i + 1}：${about(item)}` }));
      node.append(tabs([...items, { key: "class", label: "8 个工况" }], this.chosen, (key) => this.show(() => (this.chosen = key))));
      if (this.chosen !== "class") {
        node.append(h("div.cmp-runs", segmented(CURVES.map(({ key, name }) => ({ value: key, label: name })), this.quantity, (key) => this.show(() => (this.quantity = key)))));
      }
    });
  }

  renderPlots() {
    destroyCharts(this.prefix);
    clear(this.plots);
    if (!this.snap.compare) {
      this.plots.append(h("div.chart-empty", "没有可以对照的测量数据"));
      return;
    }
    if (!this.series) {
      this.plots.append(h("div.chart-empty", this.empty));
      return;
    }
    if (this.chosen === "class") this.renderClass();
    else this.renderCurves(this.series.cases[this.cases[this.chosen].key]);
  }

  /** Above the three curves, the mean of the pushes standing for the measurement; below what the others differ from it. */
  renderCurves({ theory, simulation, runs }) {
    const item = quantity(this.quantity);
    const { key, unit } = item;
    const [wanted, computed] = [theory, simulation].map((curve) => onGrid(curve.stroke_mm, curve[key], GRID));
    const each = runs.map((run) => onGrid(run.stroke_mm, run[key], GRID));
    const measured = meanOf(each);
    const main = [{ label: SOURCES.theory, values: wanted, style: "theory", unit }, { label: SOURCES.simulation, values: computed, style: "simulation", unit },
      { label: SOURCES.measured, values: measured, style: "measured", unit }];
    const less = (values) => values.map((v, i) => (v == null || measured[i] == null ? null : v - measured[i]));
    const apart = [{ label: "理论计算值与测量值之差", short: "理论计算", values: less(wanted), style: "theory", unit },
      { label: "仿真计算值与测量值之差", short: "仿真计算", values: less(computed), style: "simulation", unit }];
    const parts = [];
    const onPick = (s) => parts.forEach((part) => part.setMarker(s));
    const list = dataList(GRID, main, { ...item, ...strokeAxis, onPick });
    const differences = dataList(GRID, apart, { ...item, ...strokeAxis, onPick, title: "与测量值之差" });
    const [top, bottom] = this.grid(list, differences);
    parts.push(list, differences, lineChart(`${this.prefix}main`, top, {
      x: GRID, series: [...main, ...each.map((values, i) => ({ label: `第 ${runs[i].number} 次`, values, style: "other", unit }))],
      yLabel: `${item.name} ${key} (${unit})`, ...item, ...strokeAxis, xLabel: "", sync: "cmp", yWidth: Y_WIDTH, marks: list.marks,
    }));
    parts.push(lineChart(`${this.prefix}error`, bottom, {
      x: GRID, series: apart,
      yLabel: `差值 (${unit})`, ...item, ...strokeAxis, sync: "cmp", yWidth: Y_WIDTH,
    }));
  }

  renderClass() {
    const mine = this.cases.map((item) => item.key);
    const rows = this.series.class;
    this.plots.append(h("div.cmp-class", section("水平阻力的平均值", {},
      groupBars(rows.map((row) => ({ label: [`深 ${row.depth_mm}，${row.rake_deg}°`, `${row.speed_mm_s} mm/s`], on: mine.includes(row.key), values: row })),
        { names: SOURCES, yLabel: "水平阻力 H 的平均值 (N)" }),
      table(["深度 (mm)", "倾角 (°)", "速度 (mm/s)", { label: "理论计算值 (N)", num: true }, { label: "仿真计算值 (N)", num: true }, { label: "实验测量值 (N)", num: true }, { label: "已测的组数", num: true }, ""],
        rows.map((row) => [String(row.depth_mm), String(row.rake_deg), String(row.speed_mm_s), fixed(row.theory, 2), fixed(row.simulation, 2), fixed(row.measured, 2),
          String(row.groups || "—"), mine.includes(row.key) ? "本组" : ""]), { rowClass: (row, i) => (mine.includes(rows[i].key) ? "is-hl" : "") }),
      h("p.note", "实验测量值是在这台电脑上做过的各组的平均值。其他电脑上的结果由全班汇总。"))));
  }

  renderSide(node, cmp) {
    if (!cmp) return;
    if (this.series?.simulated === false) node.append(section(null, {}, banner("warn", "没有读到仿真曲线", "请告诉老师。")));
    const found = cmp.cases[this.chosen === "class" ? 0 : this.chosen];
    const index = cmp.cases.indexOf(found) + 1;
    const measured = (row, digits) => h("span", fixed(row.measured, digits), h("span.spread", `± ${fixed(row.spread, digits)}`));
    const error = (value) => (value == null ? ["—"] : value < -100 ? ["方向相反"] : [`${value > 0 ? "+" : ""}${num(value, 0)}`, "%"]);
    const reading = (source, value, more) => ({ name: h("span", `${source}的 `, tex("H")), value: error(value)[0], unit: error(value)[1], ...more });
    const [resistance, ...others] = found.rows;         // H comes first; it is the only one that is judged
    const { passed } = resistance;
    node.append(section(`工况 ${index} 的结果`, {}, table(["", { label: "理论计算", num: true }, { label: "仿真计算", num: true }, { label: "实验测量", num: true }],
      found.rows.map((row) => {
        const { digits } = quantity(row.key);
        return [symbolOf(row), fixed(row.theory, digits), fixed(row.simulation, digits), measured(row, digits)];
      }), { cls: "dtable-triple" }), h("p.note", `实验测量值是 3 次的平均值，± 后是最大与最小之差的一半。`)),
    section("与实验测量值相差", {}, figures([
      reading("理论计算", resistance.theory_error),
      reading("仿真计算", resistance.simulation_error, passed == null ? {} : { passed, note: `允许 ${limit(cmp.limits.simulation, "%")}` }),
    ], 2), table(["", { label: "理论计算", num: true }, { label: "仿真计算", num: true }],
      others.map((row) => [h("span", `${row.name} `, tex(row.key)), error(row.theory_error).join(""), error(row.simulation_error).join("")]), { cls: "dtable-triple" }),
    h("p.note", `仿真的水平阻力允许相差 ${cmp.limits.simulation}%。理论只要求量级一致，${found.same_order ? "这一工况符合" : "这一工况相差较大，请分析原因"}。`),
    cmp.notes.map((text) => h("p.note", text))));
  }
}

export const DYNAMICS_VIEWS = {
  prepare: PrepareView,
  condition: ConditionView,
  handcalc: HandcalcView,
  theory: TheoryView,
  simulation: SimulationView,
  real: RealView,
  compare: CompareView,
};
