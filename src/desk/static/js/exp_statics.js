// Experiment 1 (statics): 准备与概念, 选工况, 手算录入, 理论计算, 仿真计算, 传感器标定, 实验测量, 三方对照.
// Every view only shows what the backend says; gating and judgements come from the snapshot.

import {
  h, clear, Region, button, busy, banner, figure, segmented, tabs, table, num, fixed, section, progressBar,
  mathText, tex, measure, limit, judged, toast, SOURCES,
} from "./ui.js";
import { lineChart } from "./charts.js";
import { StepView, PrepareBase, Dock, verdict } from "./step_view.js";
import { AnswerSheet } from "./answers.js";
import { CompareBase } from "./compare.js";
import { errorBars } from "./bars.js";
import { planView, pointLegend, holeName } from "./plate.js";
import { LiveLoad, ReadingControl } from "./reading.js";
import { readinessBlock, readinessKey, realReady } from "./arm.js";

const COMPONENTS = [["F_x", "N", 2], ["F_y", "N", 2], ["F_z", "N", 2], ["M_x", "N·m", 3], ["M_y", "N·m", 3], ["M_z", "N·m", 3]];
const DIGITS = { N: 2, "N·m": 3, mm: 1 };

const point = (p) => (p ? `(${fixed(p[0], 1)}, ${fixed(p[1], 1)})` : "—");
/** Fx → F_x, set as a formula. */
const symbolOf = (row) => tex(row.name.replace(/^(.)(.)$/, "$1_$2"));
const grams = (load) => `${num(1000 * load.mass_kg, 0)} g`;
const heading = (symbol, unit) => ({ label: h("span", tex(symbol), unit ? ` (${unit})` : ""), num: true });
/** S1 挂点 2 → S1-2, for buttons side by side. */
const short = (title) => title.replace(" 挂点 ", "-");

/** What the steps of this experiment have in common: the arm in the measuring pose with weights on the plate. */
class PlateStep extends StepView {
  get plate() {
    return this.app.scene.plateOf("holes");
  }

  /** The arm in the measuring pose, unless the page follows the real one. */
  pose() {
    const { scene } = this.app;
    scene.clearTraces();
    scene.setFoot(null);
    scene.setActiveJoints([]);
    scene.setCloseUp(true);
    if (scene.plateOf("holes")) scene.setPose(scene.sceneJson.shape.pose);
  }

  /** The plate is on the arm only now, or sits there differently. */
  onPlate() {
    this.pose();
    this.update(this.snap);
  }

  show(loads, { wanted = false, wrench = null, at = null } = {}) {
    this.plate?.setLoads(loads, { wanted });
    this.plate?.setSystem(wrench, at);
  }

  unmount() {
    this.show([]);
    super.unmount();
  }
}

// ================================================================== 1 准备与概念
class PrepareView extends PrepareBase {
  setScene() {
    const { pose, show } = PlateStep.prototype;
    pose.call(this);
    show.call(this, this.example());
  }

  get plate() {
    return this.app.scene.plateOf("holes");
  }

  onPlate() {
    this.setScene();
  }

  example() {
    const { default: first, hook_g: hook } = this.snap.form;
    return first.several.map(({ g, hole }) => ({ hole, mass_kg: (g + hook) / 1000 }));
  }

  unmount() {
    PlateStep.prototype.show.call(this, []);
    super.unmount();
  }

  dockItems() {
    return this.roomy ? [{ key: "plate", label: "开孔板与传感器坐标系" }]
      : [{ key: "plate", label: "开孔板" }, { key: "notes", label: "坐标系与单位", plain: true }];
  }

  renderDock(key, body) {
    if (key === "notes") {
      body.append(this.notes());
      return;
    }
    const plan = planView({ form: this.snap.form });
    body.append(this.roomy ? h("div.dock-split.is-plan", plan, h("div.dock-side", this.notes())) : plan);
  }

  notes() {
    const { pitch_mm: pitch, hook_g: hook } = this.snap.form;
    const rows = [
      ["坐标系", "原点 $O_s$ 在传感器下端面的中心，$z_s$ 轴垂直于板面，测量时竖直向下"],
      ["俯视图", "$z_s$ 轴指向纸内，$x_s$ 轴向右时 $y_s$ 轴向下"],
      ["孔的位置", `用坐标 $(x,\\,y)$ 表示，相邻两孔相距 ${pitch} mm`],
      ["读数", "砝码对传感器的作用力系的主矢，以及对 $O_s$ 的主矩"],
      hook ? ["挂钩", `每个挂钩 ${hook} g，计算时与砝码的质量相加`] : null,
      ["单位", "力 N，力矩 N·m，长度 mm"],
    ].filter(Boolean);
    return h("dl.notes", rows.map(([name, text]) => [h("dt", name), h("dd", mathText(text))]));
  }
}

// ================================================================== 2 选工况
const PARTS = [
  { value: "s1", label: "S1", text: "把同一个砝码依次挂在几个孔中，其中有靠近板中心的孔，也有偏离中心的孔。点板上的孔选取，再点一次取消。" },
  { value: "s2", label: "S2", text: "把几个砝码同时挂在不同的孔中。先选一个砝码，再点它要挂的孔。" },
  { value: "s4", label: "S4", text: "不另做测量，用 S2 的数据改变简化中心。点一个孔作为新的简化中心 $O^\\prime$；另一个新的简化中心是 $J_4$。" },
];

class ConditionView extends PlateStep {
  mount() {
    this.app.layout("split");
    this.pose();
    this.part = "s1";
    this.active = 0;
    this.form = this.initial(this.snap.condition || this.snap.form.default);
    this.f = this.frame("为 S1、S2、S4 选择砝码和挂点，也可以直接使用给出的一组。");
    this.region = new Region(h("div"));
    this.result = new Region(h("div"));
    this.f.body.append(this.region.node, this.result.node);
    this.dock = new Dock(this.app, this.prefix, [{ key: "cases", label: "已选的工况", table: true }], "cases", (key, body) => this.renderCases(body));
  }

  initial({ single_g, single_holes, several, centre }) {
    return structuredClone({ single_g, single_holes, several: several.map(({ g, hole }) => ({ g, hole })), centre });
  }

  isDirty() {
    const c = this.snap.condition;
    return !c || JSON.stringify(this.initial(c)) !== JSON.stringify(this.form);
  }

  change(edit) {
    edit(this.form);
    this.update(this.snap);
    this.dock.refresh();
  }

  update(snap) {
    this.region.render([this.form, this.part, this.active, snap.form, this.app.moving, snap.busy], (node) => this.renderForm(node));
    this.result.render([snap.condition?.problems, this.isDirty()], (node) => {
      const problems = this.isDirty() ? [] : snap.condition.problems;
      if (problems.length) node.append(banner("warn", "这组挂法不能用，请调整", h("ul.plain", problems.map((line) => h("li", line)))));
    });
    this.showWeights();
    clear(this.f.foot);
    if (snap.condition?.ok && !this.isDirty()) {
      this.f.foot.append(this.nextButton("下一步：手算录入", "handcalc"));
      return;
    }
    const check = button("确定工况", { kind: "primary", cls: "btn-block", disabled: !!snap.busy || this.app.moving });
    check.addEventListener("click", () => busy(check, async () => {
      await this.post("/condition", this.form);
      this.result.node.scrollIntoView({ block: "nearest" });
    }));
    this.f.foot.append(check);
  }

  mass(g) {
    return (g + this.snap.form.hook_g) / 1000;
  }

  /** The 3D view hangs what the open part is about. */
  showWeights() {
    const { form } = this;
    const last = form.single_holes[form.single_holes.length - 1];
    this.show(this.part === "s1"
      ? (last ? [{ hole: last, mass_kg: this.mass(form.single_g) }] : [])
      : form.several.map(({ g, hole }) => ({ hole, mass_kg: this.mass(g) })));
  }

  renderForm(node) {
    const { form, part } = this;
    const options = this.snap.form;
    const disabled = this.app.moving || !!this.snap.busy;
    const seg = segmented(PARTS, part, (key) => {
      this.part = key;
      this.update(this.snap);
    }, { size: "lg" });
    const weights = [...new Set(options.weights_g)].sort((a, b) => a - b);
    const body = [];
    const plan = { form: options, onPick: disabled ? null : (hole) => this.pick(hole) };
    if (part === "s1") {
      body.push(h("div.weight-row", h("span", "砝码"),
        segmented(weights.map((g) => ({ value: g, label: `${g} g`, disabled })), form.single_g, (g) => this.change((f) => (f.single_g = g)))));
      plan.picks = form.single_holes.map((hole, i) => ({ hole, text: String(i + 1) }));
    } else {
      plan.loads = form.several.map(({ g, hole }) => ({ hole, mass_kg: this.mass(g), label: `${g} g` }));
      if (part === "s2") {
        body.push(this.renderLoads(weights, disabled));
        plan.wanted = [form.several[this.active]].filter(Boolean);
      } else {
        plan.centre = form.centre;
      }
    }
    const reset = h("button.link-btn", { type: "button", disabled, on: { click: () => {
      this.active = 0;
      this.form = this.initial(options.default);
      this.change(() => {});
    } } }, "恢复默认值");
    node.append(section(null, {}, seg, h("p.preset-sum", mathText(PARTS.find((item) => item.value === part).text))),
      section("挂法", { aside: reset }, body, planView(plan)));
  }

  /** The weights of S2: one is active, its hole is picked on the plate. */
  renderLoads(weights, disabled) {
    const { several } = this.form;
    const [fewest, most] = this.snap.form.several_weights;
    const rows = several.map((load, i) => {
      const select = h("select.input", { disabled, "aria-label": `砝码 ${i + 1} 的质量` },
        weights.map((g) => h("option", { value: String(g), selected: g === load.g }, `${g} g`)));
      select.addEventListener("change", () => {
        this.active = i;
        this.change((f) => (f.several[i].g = Number(select.value)));
      });
      return h("div.load-row", { class: i === this.active ? "is-on" : "" },
        h("button.load-pick", { type: "button", disabled, "aria-pressed": String(i === this.active), on: { click: () => {
          this.active = i;
          this.update(this.snap);
        } } }, h("span.option-radio"), `砝码 ${i + 1}`), select, h("span.load-hole", `孔 ${holeName(load.hole)}`),
        h("button.link-btn", { type: "button", disabled: disabled || several.length <= fewest, on: { click: () => {
          this.active = 0;
          this.change((f) => f.several.splice(i, 1));
        } } }, "去掉"));
    });
    const add = several.length < most ? h("button.link-btn", { type: "button", disabled, on: { click: () => {
      const used = new Set(several.map((load) => String(load.hole)));
      const free = [[0, 0], [20, 0], [0, 20], [-20, 0]].find((hole) => !used.has(String(hole)));
      this.active = several.length;
      this.change((f) => f.several.push({ g: weights[0], hole: free }));
    } } }, "再加一个砝码") : null;
    return h("div.load-rows", rows, add);
  }

  pick(hole) {
    const same = (other) => String(other) === String(hole);
    if (this.part === "s1") {
      const most = this.snap.form.single_holes[1];
      const at = this.form.single_holes.findIndex(same);
      if (at < 0 && this.form.single_holes.length >= most) toast("info", `最多选 ${most} 个孔，先取消一个`);
      else this.change((f) => (at < 0 ? f.single_holes.push(hole) : f.single_holes.splice(at, 1)));
    } else if (this.part === "s2") {
      const at = this.form.several.findIndex((load) => same(load.hole));
      if (at >= 0) {
        this.active = at;
        this.update(this.snap);
      } else {
        this.change((f) => (f.several[this.active].hole = hole));
      }
    } else {
      this.change((f) => (f.centre = hole));
    }
  }

  renderCases(body) {
    const { form } = this;
    const rows = form.single_holes.map((hole, i) => [`S1 挂点 ${i + 1}`, `${form.single_g} g`, `孔 ${holeName(hole)}`]);
    rows.push(["S2", form.several.map(({ g }) => `${g} g`).join(" ＋ "), form.several.map(({ hole }) => `孔 ${holeName(hole)}`).join("，")],
      ["S4", "同 S2", h("span", "简化中心 ", tex("O^\\prime"), ` 取孔 ${holeName(form.centre)}，另一个取 `, tex("J_4"))]);
    body.append(h("div.dock-scroll", table(["工况", "砝码", "挂点或简化中心 (mm)"], rows, { cls: "dtable-cases" })));
  }
}

// ================================================================== 3 手算录入
class HandcalcView extends PlateStep {
  mount() {
    this.app.layout("split");
    this.pose();
    // Numbers typed but not submitted stay when the student goes to another step and back.
    const typed = this.app.handcalcInputs[`${this.snap.session?.id} ${this.snap.condition?.fingerprint}`] ||= {};
    this.sheet = new AnswerSheet(typed, () => this.renderFoot(this.snap.handcalc));
    this.f = this.frame("计算各工况的主矢、主矩和合力作用点。可以分次提交，每项有 3 次机会，也可以直接进入下一步。");
    this.items = new Region(h("div"));
    this.f.body.append(this.items.node);
    this.watchDock(1000, () => this.dock.setItems(this.dockItems()));
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "given", (key, body) => this.renderDock(key, body));
  }

  dockItems() {
    return this.roomy ? [{ key: "given", label: "已知量与公式", table: true }] : [{ key: "given", label: "已知量", table: true }, { key: "formula", label: "公式", plain: true }];
  }

  update(snap) {
    const hc = snap.handcalc;
    this.items.render([hc?.items, this.app.moving], (node) => this.renderItems(node, hc?.items || []));
    if (hc) this.show(hc.given[1].loads);
    this.renderFoot(hc);
    const key = JSON.stringify([hc?.given, hc?.centre]);
    if (key !== this.givenKey) {
      this.givenKey = key;
      this.dock.refresh();
    }
  }

  renderItems(node, items) {
    for (const group of [...new Set(items.map((item) => item.group))]) {
      node.append(section(group, {}, items.filter((item) => item.group === group).map((item) => this.sheet.row(item, {
        label: item.label, names: item.names.map((name) => tex(name)), disabled: this.app.moving,
        answer: item.answer?.map((v) => fixed(v, DIGITS[item.unit])).join(", "),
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
    if (key === "formula") {
      body.append(this.formulas());
      return;
    }
    const given = this.given(hc);
    body.append(this.roomy ? h("div.dock-split.is-given", h("div.dock-main", given), h("div.dock-side", this.formulas())) : given);
  }

  given(hc) {
    const rows = hc.given.flatMap(({ title, loads }) => loads.map((load, i) => [i ? "" : title, num(load.mass_kg, 3), num(load.hole[0], 0), num(load.hole[1], 0)]));
    const centres = [["O^\\prime", [...hc.centre, 0], 0], ["J_4", hc.j4_mm, 1]].map(([name, at, digits]) => [tex(name), ...at.map((v) => fixed(v, digits))]);
    return h("div.given",
      table(["工况", heading("m", "kg"), heading("x", "mm"), heading("y", "mm")], rows),
      table(["新的简化中心", heading("x^\\prime", "mm"), heading("y^\\prime", "mm"), heading("z^\\prime", "mm")], centres),
      h("p.note", this.snap.form.hook_g ? "质量包括挂钩。" : null, mathText(`重力加速度 $g=${num(hc.gravity, 2)}\\ \\mathrm{m/s^2}$。`)));
  }

  formulas() {
    return h("div.formulas.is-statics",
      tex("F_z=\\sum_{i=1}^{n}m_ig"),
      tex("M_x=\\sum_{i=1}^{n}m_ig\\,y_i,\\qquad M_y=-\\sum_{i=1}^{n}m_ig\\,x_i"),
      tex("x_C=-\\dfrac{M_y}{F_z},\\qquad y_C=\\dfrac{M_x}{F_z}"),
      tex("M_x^\\prime=M_x-y^\\prime F_z,\\qquad M_y^\\prime=M_y+x^\\prime F_z"),
      h("p", mathText("后一行由 $\\vec M_{O^\\prime}=\\vec M_{O_s}+\\vec r_{O^\\prime O_s}\\times\\vec F_{\\mathrm R}$ 写成坐标式得到，$\\vec r_{O^\\prime O_s}$ 从 $O^\\prime$ 指向 $O_s$。计算力矩时，坐标的单位先换成 m。")));
  }
}

// ================================================================== 4 理论计算
/** A step that looks at one case at a time. */
class CaseStep extends PlateStep {
  constructor(app, key) {
    super(app, key);
    this.chosen = "s2";
  }

  get cases() {
    return this.snap.theory?.cases || [];
  }

  get case() {
    return this.cases.find((item) => item.key === this.chosen) || this.cases[this.cases.length - 1];
  }

  picker() {
    return segmented(this.cases.map((item) => ({ value: item.key, label: short(item.title), title: item.title })), this.case.key,
      (key) => this.choose(key), { size: "lg" });
  }

  choose(key) {
    this.chosen = key;
    this.update(this.snap);
    this.dock.refresh();
  }

  showCase() {
    const item = this.case;
    if (item) this.show(item.loads, { wrench: item.wrench, at: item.point });
  }
}

const loadsText = (loads) => loads.map((load) => `孔 ${holeName(load.hole)} 挂 ${grams(load)}`).join("，");

class TheoryView extends CaseStep {
  mount() {
    this.app.layout("split");
    this.pose();
    this.f = this.frame("计算各工况的主矢、主矩和合力作用点，在三维视图中检查方向。");
    this.body = new Region(h("div"));
    this.f.body.append(this.body.node);
    this.watchDock(1100, () => this.dock.refresh());
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "cases", (key, body) => this.renderDock(key, body));
  }

  dockItems() {
    const disabled = !this.snap.theory;
    return [{ key: "cases", label: "主矢和主矩" }, { key: "centres", label: "改变简化中心" }].map((item) => ({ ...item, disabled, table: true }));
  }

  update(snap) {
    const done = !!snap.theory;
    if (done !== this.loadedFor) {
      this.loadedFor = done;
      this.dock.setItems(this.dockItems());
    }
    this.showCase();
    this.body.render([snap.theory, this.chosen], (node) => (done ? this.renderCase(node) : null));
    clear(this.f.foot);
    if (done) this.f.foot.append(this.nextButton("下一步：仿真计算", "simulation"));
    else this.f.foot.append(this.actionButton("开始计算", "正在计算…", { busyKey: "理论计算", onClick: () => this.post("/theory") }));
  }

  renderCase(node) {
    const item = this.case;
    const rows = COMPONENTS.map(([symbol, unit, digits], i) => [tex(symbol), fixed(item.wrench[i], digits), unit]);
    rows.push([tex("x_C"), fixed(item.point?.[0], 1), "mm"], [tex("y_C"), fixed(item.point?.[1], 1), "mm"]);
    node.append(section(null, {}, this.picker(), h("p.preset-sum", loadsText(item.loads))),
      section(item.title, {}, table(["", { label: SOURCES.theory, num: true }, "单位"], rows, { cls: "dtable-values" })));
  }

  renderDock(key, body) {
    const { theory } = this.snap;
    if (!theory) {
      body.append(h("div.chart-empty", "计算后显示结果"));
      return;
    }
    if (key === "centres") {
      body.append(h("div.dock-scroll", h("p.note.dock-note", "S2 的力系向三个不同的点简化。主矢不变，主矩随简化中心改变。"),
        table(["简化中心", { label: "坐标 (mm)", num: true }, heading("F_z", "N"), heading("M_x", "N·m"), heading("M_y", "N·m"), heading("M_z", "N·m")],
          theory.centres.map((item) => [mathText(item.name), `(${item.point_mm.map((v) => fixed(v, 1)).join(", ")})`, ...[2, 3, 4, 5].map((i) => fixed(item.wrench[i], COMPONENTS[i][2]))]))));
      return;
    }
    const list = h("div.dock-scroll", table(["工况", heading("F_z", "N"), heading("M_x", "N·m"), heading("M_y", "N·m"), { label: h("span", tex("(x_C,\\ y_C)"), " (mm)"), num: true }],
      theory.cases.map((item) => [item.title, fixed(item.wrench[2], 2), fixed(item.wrench[3], 3), fixed(item.wrench[4], 3), point(item.point)]),
      { rowClass: (row, i) => `is-pick${theory.cases[i].key === this.case.key ? " is-hl" : ""}` }));
    list.querySelectorAll("tbody tr").forEach((row, i) => row.addEventListener("click", () => this.choose(theory.cases[i].key)));
    if (!this.roomy) {
      body.append(list);
      return;
    }
    const item = this.case;
    body.append(h("div.dock-split.is-plan", planView({
      form: this.snap.form, loads: item.loads.map((load) => ({ ...load, label: grams(load) })), points: [{ at: item.point, kind: "theory" }],
    }), list));
  }
}

// ================================================================== 5 仿真计算
const CURVES = [{ key: 2, label: "力 $F_z$" }, { key: 3, label: "力矩 $M_x$" }, { key: 4, label: "力矩 $M_y$" }];

class SimulationView extends CaseStep {
  mount() {
    this.app.layout("split");
    this.pose();
    this.f = this.frame("模拟砝码挂上后的摆动，求出传感器处的约束力系，与理论计算值比较。");
    this.body = new Region(h("div"));
    this.f.body.append(this.body.node);
    this.dock = new Dock(this.app, this.prefix, CURVES, 2, (key, body) => this.renderChart(key, body));
    this.load();
  }

  async load() {
    this.loadedState = this.snap.simulation?.state;
    this.series = this.loadedState === "done" ? await this.app.series("simulation") : null;
    if (this.app.isMounted(this)) this.dock.refresh();
  }

  update(snap) {
    const sim = snap.simulation || { state: "idle" };
    if (sim.state !== (this.loadedState || "idle")) this.load();
    this.showCase();
    this.body.render([sim, this.chosen], (node) => this.renderBody(node, sim));
    clear(this.f.foot);
    if (sim.state === "done") this.f.foot.append(this.nextButton("下一步：传感器标定", "calibration"));
    else {
      this.f.foot.append(this.actionButton(sim.state === "failed" ? "重新仿真" : "开始仿真", "正在仿真…", {
        busyKey: "仿真计算", working: sim.state === "running", onClick: () => this.post("/simulation"),
      }));
    }
  }

  renderBody(node, sim) {
    if (sim.state === "running") node.append(section(null, {}, progressBar(NaN)));
    else if (sim.state === "failed") node.append(section(null, {}, banner("warn", "仿真没有完成", "请再试一次。仍不成功时告诉老师。")));
    if (sim.state !== "done") return;
    const item = this.case;
    const got = sim.cases[item.key].wrench;
    node.append(section(null, {}, this.picker(), h("p.preset-sum", loadsText(item.loads))),
      section(item.title, {}, table(["", { label: SOURCES.theory, num: true }, { label: SOURCES.simulation, num: true }, "单位"],
        COMPONENTS.map(([symbol, unit, digits], i) => [tex(symbol), fixed(item.wrench[i], digits), fixed(got[i], digits), unit]), { cls: "dtable-values" })),
      section("与理论计算值的最大误差", {}, table(["工况", { label: "误差", num: true }, { label: "允许", num: true }, ""],
        this.cases.map(({ key, title }) => [title, ...((j) => [measure(j.value, j.unit), limit(j.threshold, j.unit), verdict(j.passed)])(sim.cases[key].judgement)]))));
  }

  renderChart(key, body) {
    const curve = this.series?.cases[this.case?.key];
    const [, unit, digits] = COMPONENTS[key];
    lineChart(`${this.prefix}load`, body, {
      x: curve?.time_s || [],
      series: curve ? [
        { label: SOURCES.theory, values: curve.time_s.map(() => this.case.wrench[key]), style: "theory", unit },
        { label: SOURCES.simulation, values: curve.load[key], style: "simulation", unit },
      ] : [],
      yLabel: `${["", "", "Fz", "Mx", "My"][key]} (${unit})`, unit, digits: digits + 1, empty: "仿真后显示砝码从摆动到静止时传感器的读数",
    });
  }
}

// ================================================================== 6 传感器标定，7 实验测量
/** Readings one after the other, each with weights the page asks for. */
class ReadingView extends PlateStep {
  constructor(app, key) {
    super(app, key);
    this.again = null;          // key of a reading to take once more, and when it was taken last
    this.takenAt = null;
  }

  mount() {
    this.app.layout("split");
    this.pose();
    this.f = this.frame(this.description);
    this.notes = new Region(h("div"));      // what has to be put right first: at the top, where it is seen
    this.prep = new Region(h("div"));
    this.stages = new Region(h("div"));
    this.now = new Region(h("div"));
    this.live = new LiveLoad();
    this.liveBlock = section("传感器读数", {}, this.live.node);
    this.f.body.append(this.notes.node, this.prep.node, this.now.node, this.liveBlock, this.stages.node);
    this.control = new ReadingControl(this.app, {
      paths: { arm: "/api/e1/real/arm", disarm: "/api/e1/real/disarm", reading: "/api/e1/reading", cancel: "/api/e1/reading/cancel" },
    });
    this.extra = h("div.read-extra");
    this.nextRow = h("div");
    this.f.foot.append(this.control.node, this.extra, this.nextRow);
  }

  unmount() {
    this.control.destroy();
    super.unmount();
  }

  /** The reading to take now, a step of the list. */
  step(data) {
    return data.steps.find((item) => item.key === (this.again || data.next)) || null;
  }

  retake(key) {
    this.again = key;
    this.takenAt = this.timeOf(this.data);
    this.update(this.snap);
  }

  timeOf(data) {
    return data.steps.find((item) => item.key === this.again)?.time;
  }

  /** The reading that was to be taken again is there. */
  settle(data) {
    if (this.again && this.timeOf(data) !== this.takenAt) this.again = null;
  }

  retakeButton(key, label = "重测") {
    return h("button.link-btn", { type: "button", on: { click: () => this.retake(key) } }, label);
  }

  /** `step` with what to hang; `title` names it. */
  updateReading(step, title) {
    const { snap } = this;
    const at = !!snap.status?.sensor?.at_pose;
    const real = snap.real || {};
    this.prep.render([...readinessKey(this.app, real), at], (node) => {
      if (at && realReady(real)) return;      // the arm stands where it has to: nothing to do about it
      node.append(readinessBlock(this.app, real, "机械臂"));
    });
    const wanted = !!step?.loads.length;
    const taking = snap.busy === "读数";
    this.now.render([at, step, title, this.again], (node) => {
      if (!step) return;
      if (!at) {
        node.append(section("移到测量位形", {}, h("div.hang", "先取下板上的全部砝码")));
        return;
      }
      const back = this.again ? h("button.link-btn", { type: "button", on: { click: () => this.retake(null) } }, "不重测了") : null;
      node.append(section(title, { aside: back },
        h("div.hang", step.hang),
        wanted ? h("div.plan-mini", planView({ form: snap.form, loads: step.loads, wanted: step.loads })) : null));
    });
    this.liveBlock.hidden = !snap.status?.sensor?.active;
    this.live.show(snap.status?.sensor);
    this.show(at ? step?.loads || [] : [], { wanted: wanted && !taking });
    this.control.render(step ? { key: step.key, label: this.again ? "重新读数" : "读数" } : null);
  }

  showNotes(key, notes) {
    this.notes.render(key, (node) => {
      const list = notes();
      if (list.length) node.append(section(null, {}, list));
    });
  }

  /** A reading that does not fit what should hang there. */
  hints(steps) {
    return steps.filter((item) => item.hint).map((item) => banner("warn", item.hang, h("span", `${item.hint}。`, this.retakeButton(item.key))));
  }

  onStatus(status) {
    if (status.q_deg) this.app.scene.setPoseQ(status.q_deg);
    const at = !!status.sensor?.at_pose;
    if (at !== this.wasAt) {
      this.wasAt = at;
      this.app.scene.setCloseUp(at);
      this.update(this.snap);
    }
    this.live.show(status.sensor);
    this.liveBlock.hidden = !status.sensor?.active;
    this.control.onStatus(status);
  }
}

const GROUPS = ["zero", "check", "force", "moment"];
/** The plots of the calibration: which readings, which component. */
const PLOTS = {
  force: { group: "force", axis: 2, symbol: "F_z", name: "Fz", load: "砝码的重力", test: () => true },
  mx: { group: "moment", axis: 3, symbol: "M_x", name: "Mx", load: "砝码的力矩 Mx", test: (load) => load.hole[1] },
  my: { group: "moment", axis: 4, symbol: "M_y", name: "My", load: "砝码的力矩 My", test: (load) => load.hole[0] },
};

class CalibrationView extends ReadingView {
  get description() {
    return "挂上已知的砝码，看传感器的读数与砝码的作用是否一致。";
  }

  get data() {
    return this.snap.calibration;
  }

  mount() {
    super.mount();
    const typed = this.app.handcalcInputs[`${this.snap.session?.id} calibration`] ||= {};
    this.sheet = new AnswerSheet(typed, () => this.renderAnswers(this.snap.calibration));
    this.rest = new Region(h("div"));
    this.f.body.append(this.rest.node);
    this.dataKey = null;
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "check", (key, body) => this.renderDock(key, body));
  }

  dockItems() {
    return [{ key: "check", label: "自检", table: true }, { key: "force", label: "力 $F_z$" }, { key: "mx", label: "力矩 $M_x$" }, { key: "my", label: "力矩 $M_y$" }];
  }

  step(data) {
    if (data.zero && !data.zero.passed) return data.steps[0];
    const step = super.step(data);
    return step && !data.closed[step.group] ? step : null;
  }

  update(snap) {
    const data = snap.calibration;
    if (!data) return;
    this.settle(data);
    const step = this.step(data);
    this.updateReading(step, step && this.titleOf(data, step));
    this.stages.render([data.steps, data.closed, data.titles, data.zero, data.renewed, step?.key, snap.busy], (node) => this.renderStages(node, data, step));
    this.showNotes([data, snap.busy, this.again], () => this.notesOf(data));
    this.rest.render([data, snap.busy], (node) => this.renderRest(node, data));
    this.control.node.hidden = data.measured && !this.again && this.control.reading;
    this.renderAnswers(data);
    clear(this.nextRow).append(this.nextButton("下一步：实验测量", "real", { kind: data.done ? "primary" : "secondary" }));
    const key = JSON.stringify([data.steps.map((item) => item.time), data.check, data.force, data.moment, data.renewed]);
    if (key !== this.dataKey) {
      this.dataKey = key;
      const tab = !step || step.group === "zero" ? this.dock.active : { check: "check", force: "force", moment: step.loads[0]?.hole[1] ? "mx" : "my" }[step.group];
      this.dock.setActive(tab);
    }
  }

  titleOf(data, step) {
    if (step.group === "zero") return data.titles.zero;
    const group = data.steps.filter((item) => item.group === step.group);
    return `${data.titles[step.group]}　第 ${group.indexOf(step) + 1} 次，共 ${group.length} 次`;
  }

  renderStages(node, data, step) {
    const rows = GROUPS.map((group) => {
      const items = data.steps.filter((item) => item.group === group);
      const done = items.filter((item) => item.done).length;
      const whole = done === items.length;
      const bad = whole && ((group === "zero" && !data.zero.passed) || (group === "check" && !data.check?.passed));
      const again = !done || this.snap.busy || data.renewed ? null : group === "zero" ? this.retakeButton("zero") : this.clearButton(group);
      return h("div.stage", { class: step?.group === group ? "is-on" : "" }, h("span.stage-name", data.titles[group]),
        h("span.stage-count", bad ? h("span.chip.chip-warn", "不合格") : whole ? h("span.chip.chip-ok", "完成") : `${done} / ${items.length}`),
        h("span.stage-again", again));
    });
    node.append(section("进度", {}, h("div.stages", rows)));
  }

  /** Take a whole group again; what rests on it goes too. */
  clearButton(group, label = "重测") {
    const btn = h("button.link-btn", { type: "button" }, label);
    btn.addEventListener("click", () => busy(btn, async () => {
      this.again = null;
      await this.post("/calibration/clear", { group });
    }));
    return btn;
  }

  notesOf(data) {
    const notes = [];
    if (data.problem) notes.push(banner("warn", data.problem));
    if (data.renewed && !this.again) {
      notes.push(banner("warn", "老师重新标定了传感器", h("span", "已测得的结果仍然有效。需要重新测量时，请先",
        this.retakeButton("zero", "重新清零"), "，原来的标定读数随之作废。")));
    }
    if (data.zero && !data.zero.passed) {
      const rows = data.zero.rows.filter((row) => !row.passed);
      notes.push(banner("warn", "清零不合格", `${rows.map((row) => `${row.name} 变了 ${measure(Math.abs(row.error), row.unit)}（允许 ${limit(row.threshold, row.unit)}）`).join("，")}。请检查板上有没有砝码、板有没有松动，然后重新读数；仍不合格时告诉老师。`));
    }
    if (data.check && !data.check.passed) {
      notes.push(banner("warn", "自检不合格", h("span", "请检查砝码的质量和挂孔，然后", this.clearButton("check", "重新清零和自检"), "；仍不合格时告诉老师。")));
    }
    for (const [group, drift] of Object.entries(data.drift)) {
      if (!drift.passed) {
        notes.push(banner("warn", "测量前后空载读数变化太大", h("span", `变了 ${measure(drift.force_n, "N")}、${measure(drift.moment_nm, "N·m")}。请`, this.clearButton(group, group === "check" ? "重新清零和自检" : `重测${data.titles[group]}`), "。")));
      }
    }
    if (!data.renewed) notes.push(...this.hints(data.steps));
    return notes;
  }

  renderRest(node, data) {
    if (!data.measured) return;
    this.answers = h("div.answers");
    node.append(section("计算", {}, h("p.note", mathText("由三张图的数据求各直线的斜率 $k$，由自检的 5 次读数求重复性 $s$。每项有 3 次机会。")),
      tex("k=\\dfrac{n\\sum XY-\\sum X\\sum Y}{n\\sum X^2-\\left(\\sum X\\right)^2}", { display: true }),
      tex("\\delta_L=\\dfrac{|\\Delta|_{\\max}}{X_{\\max}}\\times100\\%,\\quad s=\\sqrt{\\dfrac{\\sum(Y_i-\\bar{Y})^2}{n-1}}", { display: true }),
      h("p.note", mathText("$X$ 是砝码的重力或力矩，$Y$ 是读数，$|\\Delta|_{\\max}$ 是读数对直线的最大偏差，$X_{\\max}$ 是最大的砝码重力。")),
      data.questions.map((item) => this.sheet.row(item, {
        label: `${item.label} $${item.symbol}$`, note: "与软件算得的值不符，请检查", answerName: "软件算得", disabled: this.app.moving,
        answer: item.answer == null ? null : `${num(item.answer, item.unit === "%" ? 3 : 4)} ${item.unit}`.trim(),
      }))));
    if (data.findings) {
      node.append(section("标定结果", {}, table(["", { label: "结果", num: true }, { label: "允许", num: true }, ""], data.findings.map((row) => [
        mathText(row.label), ...judged(row), verdict(row.passed)]), { cls: "dtable-found" }),
      h("p.note", "结果交给老师审核。老师采用后，比例系数才用于以后的测量。")));
    }
  }

  renderAnswers(data) {
    clear(this.extra);
    if (!data.measured || data.done || this.again) return;
    const values = this.sheet.pending(data.questions);
    const count = Object.keys(values).length;
    const btn = button(count ? `提交 ${count} 项` : "提交", { kind: "primary", cls: "btn-block", disabled: !count || !!this.snap.busy || this.app.moving });
    btn.addEventListener("click", () => busy(btn, () => this.post("/calibration/answers", { values })));
    this.extra.append(btn);
  }

  renderDock(key, body) {
    const data = this.snap.calibration;
    if (key === "check") this.renderCheck(body, data);
    else this.renderPlot(body, data, key);
  }

  /** The five hangings, their mean and the theory. */
  renderCheck(body, data) {
    const steps = data.steps.filter((item) => item.group === "check");
    const names = COMPONENTS.map(([symbol, unit]) => heading(symbol, unit));
    const row = (name, values) => [name, ...COMPONENTS.map(([, , digits], i) => fixed(values?.[i], digits + 1))];
    const rows = steps.map((item, i) => row(`第 ${i + 1} 次`, item.load));
    if (data.check) {
      rows.push(row("平均值", data.check.rows.map((item) => item.measured)));
      rows.push(["允许误差", ...data.check.rows.map((item) => limit(item.threshold))]);
    }
    rows.push(row(SOURCES.theory, steps[0].wanted));
    const { check } = data;
    body.append(h("div.dock-scroll", table(["", ...names], rows, { rowClass: (r) => (r[0] === "平均值" ? "is-hl" : "") }),
      check ? h("p.note.dock-note", `由平均值求得作用点 ${point(check.point_mm)} mm，挂孔 ${holeName(check.wanted_mm)} mm，相距 ${num(check.point_error_mm, 1)} mm，允许 ${num(check.point_limit_mm, 0)} mm　`,
        verdict(check.passed)) : null));
  }

  renderPlot(body, data, key) {
    const { group, axis, symbol, name, load, test } = PLOTS[key];
    const [, unit, digits] = COMPONENTS[axis];
    const steps = data.steps.filter((item) => item.group === group && (item.loads.length ? test(item.loads[0]) : group === "force"));
    const taken = steps.filter((item) => item.load);
    const line = (key === "force" ? data.force : data.moment?.[key])?.line;
    const sorted = [...taken].sort((a, b) => a.wanted[axis] - b.wanted[axis]);
    const x = sorted.map((item) => item.wanted[axis]);
    const plot = h("div.listed-plot");
    const rows = steps.map((item, i) => {
      const cells = [String(i + 1), item.loads.length ? (key === "force" ? grams(item.loads[0]) : holeName(item.loads[0].hole)) : "空载",
        fixed(item.wanted[axis], digits + 1), fixed(item.load?.[axis], digits + 1)];
      if (line) cells.push(fixed(line.residuals[taken.indexOf(item)], digits + 1));
      cells.push(item.done && !this.snap.busy && !data.renewed ? this.retakeButton(item.key) : "");
      return cells;
    });
    const list = h("div.data-list", h("div.data-list-head", h("span", "读数"), h("span.data-list-unit", `单位 ${unit}`)),
      h("div.data-list-body", table(["序号", key === "force" ? "砝码" : "挂孔", { label: key === "force" ? "重力" : "力矩", num: true },
        { label: h("span", "读数 ", tex(symbol)), num: true }, ...(line ? [{ label: "偏差", num: true }] : []), ""], rows,
      { cls: "dtable-list", rowClass: (row, i) => (steps[i].key === this.again ? "is-hl" : "") })));
    body.append(h("div.listed.listed-readings", plot, list));
    lineChart(`${this.prefix}${key}`, plot, {
      x, xUnit: unit, xLabel: `${load} (${unit})`, yLabel: `读数 ${name} (${unit})`, unit, digits: digits + 1, empty: "读数后显示读数与砝码的关系",
      series: sorted.length ? [
        { label: "读数", values: sorted.map((item) => item.load[axis]), style: "measured", pointsOnly: true, unit },
        { label: "读数等于载荷", values: x, style: "theory", unit },
        line && x.length > 1 ? { label: `拟合直线，斜率 ${num(line.slope, 4)}`, values: x.map((v) => line.intercept + line.slope * v), style: "ghost", unit } : null,
      ] : [],
    });
  }
}

class MeasureView extends ReadingView {
  get description() {
    return "按提示挂好砝码，等它停止摆动后读数。";
  }

  get data() {
    return this.snap.measure;
  }

  /** The zero and the self check are those of an earlier calibration, or were taken back. */
  get closed() {
    return !this.snap.calibration.checked;
  }

  step(data) {
    return this.closed ? null : super.step(data);
  }

  mount() {
    super.mount();
    this.watchDock(1000, () => this.dock.refresh());
    this.drawn = null;
    this.dock = new Dock(this.app, this.prefix, [{ key: "readings", label: "测量的主矢和主矩", table: true }], "readings", (key, body) => this.renderReadings(body));
  }

  update(snap) {
    const data = snap.measure;
    if (!data) return;
    this.settle(data);
    const step = this.step(data);
    this.updateReading(step, step?.title);
    this.stages.render([data.steps, step?.key, snap.busy, this.closed], (node) => this.renderStages(node, data, step));
    const renewed = snap.calibration.renewed;
    this.showNotes([data.steps, data.drift, this.closed, renewed], () => (this.closed
      ? [banner("warn", renewed ? "老师重新标定了传感器" : "传感器还没有清零和自检",
        h("span", data.complete ? "已测得的结果仍然有效。需要重新测量时，请先回到" : "请先回到",
          h("button.link-btn", { type: "button", on: { click: (e) => busy(e.currentTarget, () => this.app.goto("calibration")) } }, "传感器标定"), "清零和自检。"))]
      : [...data.drift.filter((item) => !item.passed).map((item) => banner("warn", `${item.series} 前后空载读数变化太大`,
        h("span", `变了 ${measure(item.force_n, "N")}、${measure(item.moment_nm, "N·m")}，允许 ${data.drift_limits[0]} N、${data.drift_limits[1]} N·m。请`,
          this.retakeButton(item.series === "S1" ? "zero_1" : "zero_2", `重新清零并重测 ${item.series}`), "。"))), ...this.hints(data.steps)]));
    this.control.node.hidden = data.complete && !this.again && this.control.reading;
    clear(this.nextRow).append(this.nextButton("下一步：三方对照", "compare", { kind: data.complete ? "primary" : "secondary" }));
    const key = JSON.stringify(data.steps.map((item) => item.time));
    if (key !== this.drawn) {
      this.drawn = key;
      this.dock.refresh();
    }
  }

  renderStages(node, data, step) {
    node.append(section("测量顺序", {}, h("div.stages", data.steps.map((item) => h("div.stage", { class: item.key === step?.key ? "is-on" : "" },
      h("span.stage-name", item.title), h("span.stage-count", item.done ? h("span.chip.chip-ok", "完成") : ""),
      h("span.stage-again", item.done && !this.snap.busy && !this.closed ? this.retakeButton(item.key) : null))))));
  }

  renderReadings(body) {
    const cases = this.snap.measure.steps.filter((item) => item.loads.length);
    const list = h("div.dock-scroll", table(["工况", ...COMPONENTS.map(([symbol, unit]) => heading(symbol, unit)), { label: h("span", tex("(x_C,\\ y_C)"), " (mm)"), num: true }],
      cases.map((item) => [short(item.title), ...COMPONENTS.map(([, , digits], i) => fixed(item.load?.[i], digits)), point(item.point)])));
    if (!this.roomy) {
      body.append(list);
      return;
    }
    body.append(h("div.dock-split.is-plan", planView({
      form: this.snap.form, picks: cases.filter((item) => item.key !== "s2").map((item, i) => ({ hole: item.loads[0].hole, text: String(i + 1), open: true })),
      points: cases.map((item) => ({ at: item.point, kind: "measured" })),
    }), list));
  }
}

// ================================================================== 8 三方对照
class CompareView extends CompareBase {
  constructor(app, key) {
    super(app, key);
    this.chosen = "s2";
  }

  get questions() {
    return ["同一个砝码换到不同的孔时，哪些分量不变，哪些分量改变？", "改变简化中心后，主矢是否改变，主矩怎样改变？", "误差主要来自哪里？"];
  }

  load() {
    this.drawn = null;
  }

  update(snap) {
    super.update(snap);
    const key = JSON.stringify([snap.compare, this.chosen]);
    if (key === this.drawn) return;
    this.drawn = key;
    this.renderTables();
  }

  sideKey(cmp) {
    return [cmp?.cases, cmp?.centres, cmp?.drift];
  }

  renderHead() {
    const cases = this.snap.compare?.cases || [];
    this.head.render([cases.map((item) => item.key), this.chosen], (node) => {
      node.append(tabs([...cases.map((item) => ({ key: item.key, label: item.title })), { key: "s4", label: "S4 改变简化中心" }], this.chosen, (key) => {
        this.chosen = key;
        this.update(this.snap);
      }));
    });
  }

  renderTables() {
    const cmp = this.snap.compare;
    clear(this.plots);
    if (!cmp) {
      this.plots.append(h("div.chart-empty", "没有可以对照的测量数据"));
      return;
    }
    const rows = (list, simulated) => list.map((row) => {
      const digits = DIGITS[row.unit];
      return [symbolOf(row), fixed(row.theory, digits), ...(simulated ? [fixed(row.simulation, digits)] : []), fixed(row.measured, digits),
        fixed(row.error, digits + 1), limit(row.threshold), verdict(row.passed), row.unit];
    });
    const head = (simulated) => ["", { label: SOURCES.theory, num: true }, ...(simulated ? [{ label: SOURCES.simulation, num: true }] : []), { label: SOURCES.measured, num: true },
      { label: "误差", num: true }, { label: "允许", num: true }, "", "单位"];
    if (this.chosen === "s4") {
      this.plots.append(h("div.cmp-centres", cmp.centres.map((item, i) => figure("表", this.figNo(cmp.cases.length + 1 + i), `向 ${item.name} 简化`,
        { more: `坐标 (${item.point_mm.map((v) => fixed(v, 1)).join(", ")}) mm` }, table(head(false), rows(item.rows, false), { cls: "dtable-cmp" })))));
      return;
    }
    const index = cmp.cases.findIndex((found) => found.key === this.chosen);
    const item = cmp.cases[index];
    const at = item.point;
    this.plots.append(h("div.cmp-case",
      figure("表", this.figNo(index + 1), "主矢和主矩", { more: loadsText(item.loads) }, table(head(true), rows(item.rows, true), { cls: "dtable-cmp" })),
      h("div.cmp-plan", figure("图", this.figNo(2 * index + 2), "合力作用点", {}, planView({
        form: this.snap.form, loads: item.loads.map((load) => ({ ...load, label: grams(load) })),
        points: [{ at: at.theory, kind: "theory", radius: at.threshold_mm }, { at: at.measured, kind: "measured" }],
      }), pointLegend(at.threshold_mm)),
      table(["", SOURCES.theory, SOURCES.measured, { label: "相距", num: true }, ""],
        [["坐标 (mm)", point(at.theory), point(at.measured), `${num(at.distance_mm, 1)} mm`, verdict(at.passed)]])),
      figure("图", this.figNo(2 * index + 1), "误差与允许值", {}, errorBars(item.rows.map((row) => ({
        name: symbolOf(row), ratio: row.error / row.threshold, over: !row.passed, text: `${fixed(row.error, DIGITS[row.unit] + 1)} ${row.unit}`,
      }))))));
  }

  /** One line per case: the largest errors and the distance of the points. */
  renderSide(node, cmp) {
    if (!cmp) return;
    const worst = (rows, unit) => Math.max(...rows.filter((row) => row.unit === unit).map((row) => Math.abs(row.error)));
    const line = (title, rows, distance, passed) => [title, num(worst(rows, "N"), 2), num(worst(rows, "N·m"), 3), distance == null ? "—" : num(distance, 1), verdict(passed)];
    node.append(section("实验测量值与理论计算值的最大误差", {},
      table(["", { label: "力 (N)", num: true }, { label: "力矩 (N·m)", num: true }, { label: "作用点 (mm)", num: true }, ""], [
        ...cmp.cases.map((item) => line(short(item.title), item.rows, item.point.distance_mm, item.passed)),
        ...cmp.centres.slice(1).map((item) => line(mathText(`S4 ${item.name}`), item.rows, null, item.passed)),
      ], { cls: "dtable-sum" }),
      cmp.corrected ? h("p.note", "实验测量值已用标定得到的比例系数修正。") : null));
  }
}

export const STATICS_VIEWS = {
  prepare: PrepareView,
  condition: ConditionView,
  handcalc: HandcalcView,
  theory: TheoryView,
  simulation: SimulationView,
  calibration: CalibrationView,
  real: MeasureView,
  compare: CompareView,
};
