// Experiment 2 (kinematics), steps 1–6: 准备与概念, 选工况, 手算录入, 理论计算, 仿真计算, 实验测量.
// Every view only shows what the backend says; gating and judgements come from the snapshot.

import uPlot from "uplot";
import {
  h, icon, clear, Region, button, busy, banner, chip, parseNumber, segmented, table,
  num, vec, section, progressBar, mathText, tex, measure, limit, JOINTS, toast, isUserStop, SOURCES,
} from "./ui.js";
import { lineChart, listedChart, jointColor } from "./charts.js";
import { StepView, PrepareBase, Dock, Timeline, verdict } from "./step_view.js";
import { AnswerSheet } from "./answers.js";
import { realReady, readinessBlock, readinessKey } from "./arm.js";
import { HoldButton } from "./hold.js";

// Decimals per quantity, the same in cards, readouts, legends and tables.
const DIGITS = { position: 2, velocity: 2, acceleration: 1, angle: 3 };
const QUANTITIES = [
  { key: "position", tab: "位移", digits: DIGITS.position },
  { key: "velocity", tab: "速度", digits: DIGITS.velocity },
  { key: "acceleration", tab: "加速度", digits: DIGITS.acceleration },
];

function presetFor(snap, key) {
  return (snap.presets || []).find((p) => p.key === key) || (snap.presets || [])[0];
}

function movingJoints(snap) {
  const preset = presetFor(snap, snap.condition?.preset);
  return preset?.moving_joints || [];
}

/** Δq = q − q(0) per joint, as chart series. */
function jointSeries(qDeg, moving) {
  if (!qDeg || !qDeg.length) return [];
  const q0 = qDeg[0];
  return JOINTS.map((name, j) => ({
    label: name,
    values: qDeg.map((row) => row[j] - q0[j]),
    style: "theory",
    color: jointColor(j, moving),
    dash: null,
    width: moving.includes(j) || !moving.length ? 2.2 : 1.2,
    unit: "°",
  }));
}

function curveLabel(curve, fallback) {
  return `${curve?.label || fallback} (${curve?.unit || ""})`;
}

function nearestIndex(times, t) {
  if (!times?.length) return 0;
  let lo = 0;
  let hi = times.length - 1;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (times[mid] < t) lo = mid;
    else hi = mid;
  }
  return Math.abs(times[lo] - t) <= Math.abs(times[hi] - t) ? lo : hi;
}

/** Column label: a symbol and its unit. */
function symLabel(symbol, unit) {
  return h("span", tex(symbol), ` (${unit})`);
}

/** Wire a series' poses to the viewport timeline and the charts' time marker. */
function attachTimeline(view, series, { onTime } = {}) {
  view.timeline?.destroy();
  view.timeline = null;
  const poses = series?.poses;
  if (!poses?.time_s?.length || !poses.matrices?.length) {
    view.app.scene.setFoot(null);
    return;
  }
  view.timeline = new Timeline({
    times: poses.time_s,
    onChange: (i, t) => {
      view.app.scene.setPose(poses.matrices[i]);
      view.markerTime = t;
      for (const chart of view.charts || []) chart?.setMarker(t);
      onTime?.(t);
    },
  });
  view.app.scene.setFoot(view.timeline.node);
  view.app.scene.setPose(poses.matrices[0]);
  view.markerTime = poses.time_s[0];
}

// ================================================================== 1 准备与概念
class PrepareView extends PrepareBase {
  setScene() {
    const preset = (this.snap.presets || [])[0];
    if (preset) this.app.scene.setPoseQ(preset.start_deg);
    this.app.scene.setActiveJoints([0, 1, 2, 3, 4, 5]);
  }

  dockItems() {
    return this.roomy
      ? [{ key: "joints", label: "关节与坐标系" }]
      : [{ key: "joints", label: "关节" }, { key: "frames", label: "坐标系与单位" }];
  }

  renderDock(key, body) {
    if (key === "frames") body.append(this.framesNote());
    else this.renderJoints(body);
  }

  framesNote() {
    return h("dl.notes",
      h("dt", "基坐标系"), h("dd", mathText("原点 $O_0$ 在底座安装面上，$z_0$ 轴竖直向上")),
      h("dt", "关节中心"), h("dd", "关节轴线与连杆中心线的交点"),
      h("dt", "给定点 J4"), h("dd", "第 4 关节的中心，随 J1–J3 转动"),
      h("dt", "单位"), h("dd", "角度 °，长度 mm，时间 s"));
  }

  renderJoints(body) {
    const rows = [
      ["J1", "腰部", "整臂绕竖直轴回转"],
      ["J2", "肩部", "大臂绕水平轴俯仰"],
      ["J3", "肘部", "小臂相对大臂俯仰"],
      ["J4", "腕部 1", "绕与 J2、J3 平行的轴俯仰"],
      ["J5", "腕部 2", "绕与 J4 垂直的轴转动"],
      ["J6", "腕部 3", "法兰绕自身轴线转动"],
    ].map(([j, part, motion]) => [h("strong", j), part, motion]);
    const tableNode = table(["关节", "部位", "运动"], rows);
    if (!this.roomy) {
      body.append(tableNode);
      return;
    }
    body.append(h("div.dock-split", h("div.dock-main", tableNode), h("div.dock-side", this.framesNote())));
  }
}

// ================================================================== 2 选工况
class ConditionView extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.form = this.formFromSnapshot(this.snap.condition?.preset || this.snap.presets?.[0]?.key);
    this.f = this.frame("选择一种工况，参数可在给出的范围内调整。");
    this.formRegion = new Region(h("div"));
    this.result = new Region(h("div"));
    this.f.body.append(this.formRegion.node, this.result.node);
    this.charts = [];
    this.series = null;
    this.dock = new Dock(this.app, this.prefix, [{ key: "q", label: "关节转角" }], "q", (key, body) => this.renderChart(body));
    this.loadSeries();
  }

  formFromSnapshot(presetKey) {
    const preset = presetFor(this.snap, presetKey);
    const c = this.snap.condition;
    if (c && c.preset === preset?.key) {
      return {
        preset: c.preset,
        amplitudes: c.amplitudes_deg.map((v) => String(v)),
        duration: String(c.duration_s),
        start: c.start_deg.map((v) => String(v)),
        openStart: false,
      };
    }
    return {
      preset: preset?.key,
      amplitudes: (preset?.moving_joints || []).map((j) => String(Math.abs(preset.delta_deg[j]))),
      duration: String(preset?.duration_s ?? ""),
      start: (preset?.start_deg || []).map((v) => String(v)),
      openStart: false,
    };
  }

  values() {
    return {
      preset: this.form.preset,
      amplitudes_deg: this.form.amplitudes.map(parseNumber),
      duration_s: parseNumber(this.form.duration),
      start_deg: this.form.start.map(parseNumber),
    };
  }

  isDirty() {
    const c = this.snap.condition;
    if (!c) return true;
    const v = this.values();
    const same = (a, b) => a.length === b.length && a.every((x, i) => Math.abs(x - b[i]) < 1e-9);
    return v.preset !== c.preset || !same(v.amplitudes_deg, c.amplitudes_deg) || Math.abs(v.duration_s - c.duration_s) > 1e-9 || !same(v.start_deg, c.start_deg);
  }

  async loadSeries() {
    const fp = this.snap.condition?.fingerprint;
    this.seriesKey = fp;
    this.series = fp ? await this.app.series("condition") : null;
    if (this.seriesKey !== fp || !this.app.isMounted(this)) return;
    const scene = this.app.scene;
    scene.setTrace("ghost", this.series?.j4_cad || null);
    scene.setActiveJoints(movingJoints(this.snap));
    if (this.series) {
      attachTimeline(this, this.series);
    } else {
      const preset = presetFor(this.snap, this.form.preset);
      scene.setPoseQ(this.values().start_deg.map((v, i) => (Number.isFinite(v) ? v : preset.start_deg[i])));
      scene.setFoot(null);
    }
    this.dock.refresh();
  }

  renderChart(body) {
    const s = this.series;
    const chart = lineChart(`${this.prefix}q`, body, {
      x: s?.time_s || [],
      series: jointSeries(s?.q_deg, movingJoints(this.snap)),
      yLabel: "关节转角 Δq (°)",
      unit: "°",
      digits: 2,
      sync: "e2",
      empty: "确定工况后显示各关节的转角",
      onPick: (t) => this.timeline?.setTime(t),
    });
    this.charts = [chart];
    if (this.markerTime != null) chart.setMarker(this.markerTime);
  }

  update(snap) {
    if ((snap.condition?.fingerprint || null) !== (this.seriesKey || null)) this.loadSeries();
    this.formRegion.render([snap.presets, snap.ranges, this.form, this.app.moving, snap.busy], (node) => this.renderForm(node));
    this.result.render([snap.condition, this.isDirty()], (node) => this.renderResult(node));
    clear(this.f.foot);
    if (snap.condition?.ok && !this.isDirty()) {
      this.f.foot.append(this.nextButton("下一步：手算录入", "handcalc"));
      return;
    }
    const check = button("确定工况", { kind: "primary", cls: "btn-block", disabled: !!snap.busy || this.app.moving });
    check.addEventListener("click", () => this.submit(check));
    this.f.foot.append(check);
  }

  /** The preset's own numbers, for 恢复默认值. */
  defaults(preset) {
    return {
      preset: preset.key,
      amplitudes: preset.moving_joints.map((j) => String(Math.abs(preset.delta_deg[j]))),
      duration: String(preset.duration_s),
      start: preset.start_deg.map(String),
      openStart: this.form.openStart,
    };
  }

  renderForm(node) {
    const snap = this.snap;
    const presets = snap.presets || [];
    const preset = presetFor(snap, this.form.preset);
    if (!preset) return;
    const ranges = snap.ranges || {};
    const [dLo, dHi] = ranges.duration_s;
    // The condition is refused while a job runs (正在…，完成后再改工况).
    const disabled = this.app.moving || !!snap.busy;

    const seg = segmented(presets.map((p) => ({ value: p.key, label: `工况 ${p.key}`, disabled })), this.form.preset, (key) => {
      if (key === this.form.preset) return;
      this.form = this.formFromSnapshot(key);
      this.update(this.snap);
    }, { size: "lg" });

    const row = (label, unit, value, range, valid, onInput) => {
      const input = h("input.input", {
        type: "text", inputmode: "decimal", value, "aria-label": `${label}（${unit}）`, autocomplete: "off", spellcheck: "false",
      });
      input.addEventListener("input", () => {
        onInput(input.value);
        this.softRefresh();
      });
      return h(`label.prow${valid(parseNumber(value)) ? "" : ".is-invalid"}`,
        h("span.prow-label", label), input, h("span.prow-unit", unit), h("span.prow-range", range));
    };
    this.checks = [];
    const add = (host, ...args) => {
      this.checks.push(args[4]);
      host.append(row(...args));
    };
    const rows = h("div.prows");
    preset.moving_joints.forEach((j, i) => {
      const way = preset.delta_deg[j] > 0 ? "正向" : "负向";
      const [lo, hi] = preset.amplitude_range_deg[i];
      add(rows, `${JOINTS[j]} ${way}转角`, "°", this.form.amplitudes[i], `${lo}～${hi}`, (v) => v >= lo && v <= hi,
        (v) => (this.form.amplitudes[i] = v));
    });
    add(rows, "时长", "s", this.form.duration, `${dLo}～${dHi}`, (v) => v >= dLo && v <= dHi, (v) => (this.form.duration = v));

    const starts = h("div.prows");
    preset.start_range_deg.forEach(([lo, hi], j) => {
      add(starts, JOINTS[j], "°", this.form.start[j], `${num(lo, 1)}～${num(hi, 1)}`, (v) => v >= lo && v <= hi,
        (v) => (this.form.start[j] = v));
    });
    const details = h("details.disclosure", { open: this.form.openStart },
      h("summary", icon("chevronRight", 14, "disc-chev"), "起始角度"), starts);
    details.addEventListener("toggle", () => {
      this.form.openStart = details.open;
    });
    const reset = h("button.link-btn", { type: "button", on: { click: () => {
      this.form = this.defaults(preset);
      this.update(this.snap);
    } } }, "恢复默认值");

    node.append(section(null, {}, seg, h("p.preset-sum", preset.summary)), section("参数", { aside: reset }, rows, details));
    if (disabled) node.querySelectorAll("input,button").forEach((el) => (el.disabled = true));
  }

  /** Mark out-of-range fields without rebuilding the inputs (keeps focus and caret). */
  softRefresh() {
    const values = [...this.form.amplitudes, this.form.duration, ...this.form.start].map(parseNumber);
    this.formRegion.node.querySelectorAll(".prow").forEach((el, k) => el.classList.toggle("is-invalid", !this.checks[k]?.(values[k])));
    this.formRegion.key = JSON.stringify([this.snap.presets, this.snap.ranges, this.form, this.app.moving, this.snap.busy]);
    this.update(this.snap);
  }

  async submit(btn) {
    const v = this.values();
    const bad = [...v.amplitudes_deg, v.duration_s, ...v.start_deg].some((x) => !Number.isFinite(x));
    if (bad) {
      toast("warn", "每个参数都要填数字。");
      return;
    }
    await busy(btn, () => this.post("/condition", v));
    this.result.node.scrollIntoView({ block: "nearest" });      // the start angles may have pushed it out of view
  }

  /** Only what the student has to act on: the checks that did not pass. */
  renderResult(node) {
    const c = this.snap.condition;
    if (!c || this.isDirty()) return;
    const failed = (c.checks || []).filter((check) => !check.ok);
    const lines = failed.map((check) => check.message);
    if (c.collision && !c.collision.ok) lines.push(c.collision.message);
    if (!lines.length) return;
    node.append(section(null, {}, c.ok
      ? banner("info", lines.join("；"))
      : banner("warn", "这组参数不能用，请调整", h("ul.plain", lines.map((line) => h("li", line))))));
  }
}

// ================================================================== 3 手算录入
// What each group of the guide's tables is about.
const TABLE_NAMES = { "4.2-1": "位置", "4.2-3": "各关节的速度贡献", "4.2-4": "合成速度", "4.2-6": "切向加速度与向心加速度", "4.2-7": "加速度" };

/** The vector symbol at the end of an item's name with its arrow, as in the formulas: 速度贡献 v_2. */
function vectorLabel(label) {
  return String(label).replace(/ ([rva])(?:_(\d))?$/, (_, symbol, index) => ` $\\vec ${symbol}${index ? `_${index}` : ""}$`);
}

const coordinates = (values, digits) => values.map((v) => num(Math.abs(v) < 0.5 / 10 ** digits ? 0 : v, digits)).join(", ");

class HandcalcView extends StepView {
  mount() {
    this.app.layout("split");
    // Numbers typed but not submitted stay when the student goes to another step and back.
    const typed = this.app.handcalcInputs[`${this.snap.session?.id} ${this.snap.condition?.fingerprint}`] ||= {};
    this.sheet = new AnswerSheet(typed, () => this.renderFoot(this.snap.handcalc));
    this.app.scene.clearTraces(["ghost"]);
    this.f = this.frame("用基点法计算给定时刻 J4 的位置、速度和加速度。可以分次提交，每项有 3 次机会，也可以直接进入下一步。");
    this.head = new Region(h("div"));
    this.items = new Region(h("div"));
    this.f.body.append(this.head.node, this.items.node);
    this.watchDock(1080, () => this.dock.setItems(this.dockItems()));
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "given", (key, body) => {
      if (key === "given") this.renderGiven(body);
      else if (key === "formula") body.append(this.formulas());
      else this.renderChart(body);
    });
    this.loadSeries();
  }

  dockItems() {
    const items = [{ key: "given", label: "已知量" }];
    if (!this.roomy) items.push({ key: "formula", label: "公式" });
    items.push({ key: "q", label: "关节转角" });
    return items;
  }

  async loadSeries() {
    this.series = await this.app.series("condition");
    if (!this.app.isMounted(this)) return;
    this.app.scene.setTrace("ghost", this.series?.j4_cad || null);
    if (this.dock.active === "q") this.dock.refresh();
  }

  update(snap) {
    const hc = snap.handcalc;
    const scene = this.app.scene;
    scene.setActiveJoints(movingJoints(snap));
    if (hc?.q_deg) scene.setPoseQ(hc.q_deg);
    this.head.render([hc?.time_s, hc?.point, hc?.remaining, hc?.items?.length, hc?.unlocked], (node) => this.renderHead(node, hc));
    this.items.render([hc?.items, this.app.moving], (node) => this.renderItems(node, hc));
    this.renderFoot(hc);
    if (this.dock.active === "given") {
      const key = JSON.stringify([hc?.time_s, hc?.q_deg, hc?.centers_mm]);
      if (key !== this.givenKey) {
        this.givenKey = key;
        this.dock.refresh();
      }
    }
  }

  renderHead(node, hc) {
    if (!hc) return;
    const total = hc.items.length;
    node.append(h("div.tk-row",
      h("span.tk-label", "给定时刻"), tex(`t_k=${num(hc.time_s, 3)}\\ \\mathrm{s}`),
      h("span.tk-count", `已完成 ${total - (hc.remaining ?? 0)} / ${total}`)));
  }

  renderItems(node, hc) {
    if (!hc) return;
    const groups = [];
    let current = null;
    for (const item of hc.items) {
      if (!current || current.table !== item.table) {
        current = { table: item.table, items: [] };
        groups.push(current);
      }
      current.items.push(item);
    }
    for (const group of groups) {
      const sec = section(TABLE_NAMES[group.table] || `表 ${group.table}`, { aside: `表 ${group.table}` });
      const body = sec.querySelector(".psec-body");
      for (const item of group.items) body.append(this.renderItem(item));
      node.append(sec);
    }
  }

  renderItem(item) {
    return this.sheet.row(item, {
      label: vectorLabel(item.label), names: item.size === 3 ? ["x", "y", "z"] : [""], disabled: this.app.moving,
      answer: item.answer ? (item.size === 3 ? vec(item.answer, 3) : num(item.answer[0], 3)) : null,
    });
  }

  renderFoot(hc) {
    clear(this.f.foot);
    if (!hc) return;
    if (hc.unlocked) {
      this.f.foot.append(this.nextButton("下一步：理论计算", "theory"));
      return;
    }
    // The hand calculation may be left as it is: the way on is always open.
    const values = this.sheet.pending(hc.items);
    const count = Object.keys(values).length;
    const btn = button(count ? `提交 ${count} 项` : "提交", { kind: "primary", cls: "btn-block", disabled: !count || this.app.moving });
    btn.addEventListener("click", () => busy(btn, async () => {
      await this.post("/handcalc", { values });
    }));
    this.f.foot.append(btn, this.nextButton("下一步：理论计算", "theory", { kind: "secondary" }));
  }

  renderGiven(body) {
    const hc = this.snap.handcalc;
    if (!hc) return;
    const moving = movingJoints(this.snap);
    const rowClass = (r, i) => (moving.includes(i) ? "is-hl" : "");
    // J1–J3 only: J4 lies on the axis of joint 4, so the joints from there on do not move it.
    const joints = JOINTS.slice(0, hc.centers_mm.length);
    const column = (label) => ({ label, num: true });
    const motion = table(["关节", column(symLabel("q", "°")), column(symLabel("\\dot q", "°/s")), column(symLabel("\\ddot q", "°/s²"))],
      joints.map((name, j) => [h("strong", name), num(hc.q_deg[j], 3), num(hc.qd_deg_s[j], 3), num(hc.qdd_deg_s2[j], 3)]), { rowClass });
    const place = table(["关节", column(h("span", "中心 ", symLabel("\\boldsymbol r", "mm"))), column(h("span", "转轴 ", tex("\\boldsymbol k")))],
      joints.map((name, j) => [h("strong", name), coordinates(hc.centers_mm[j], 2), coordinates(hc.axes[j], 4)]), { rowClass });
    const given = h("div.given", motion, place, h("p.note", "J4、J5、J6 的转动不改变 J4 中心的位置。"));
    if (!this.roomy) {
      body.append(given);
      return;
    }
    body.append(h("div.dock-split.is-given", h("div.dock-main", given), h("div.dock-side", this.formulas())));
  }

  /** Where J4 is, and the formulas of the manual for the joints that move. A is given as a formula only: its numbers are the student's. */
  formulas() {
    const link = (this.snap.handcalc?.link_zero_mm || []).map((v) => num(v, 0).replace("−", "-")).join(",\\ ");
    return h("div.formulas",
      tex(`\\boldsymbol r_{J_4}=\\boldsymbol r_{J_3}+\\boldsymbol A\\boldsymbol\\rho^\\prime,\\quad \\boldsymbol\\rho^\\prime=(${link})^{\\mathrm T}\\ \\mathrm{mm}`),
      tex("\\boldsymbol A=\\begin{pmatrix}c_1c_{23}&-s_1&-c_1s_{23}\\\\ s_1c_{23}&c_1&-s_1s_{23}\\\\ s_{23}&0&c_{23}\\end{pmatrix}"),
      h("p", mathText("$\\boldsymbol A$ 是小臂的方向余弦阵，$s_1=\\sin q_1$，$c_{23}=\\cos(q_2+q_3)$，其余类推；$\\boldsymbol\\rho^\\prime$ 是从 J3 指向 J4 的矢量在小臂连体基中的坐标阵。")),
      tex("\\vec v_i=\\dot q_i\\,\\vec k_i\\times\\vec\\rho_i,\\quad \\vec\\rho_i=\\vec r_{J_4}-\\vec r_{J_i}"),
      tex("\\vec v=\\textstyle\\sum_i\\vec v_i"),
      tex("\\vec a_{\\alpha i}=\\ddot q_i\\,\\vec k_i\\times\\vec\\rho_i"),
      tex("\\vec a_{\\omega i}=\\dot q_i^{\\,2}\\,\\vec k_i\\times(\\vec k_i\\times\\vec\\rho_i)"),
      this.acceleration(movingJoints(this.snap)),
      h("p", "角速度和角加速度先换成弧度。"));
  }

  /** The acceleration of J4 with J1 alone, with J2 and J3, and with all three (manual, eqs 4.2-6, 4.2-9a and 4.2-9c). */
  acceleration(moving) {
    if (moving.length === 1) return tex(`\\vec a=\\vec a_{\\alpha ${moving[0] + 1}}+\\vec a_{\\omega ${moving[0] + 1}}`);
    const forearm = "\\vec a_{J_3}+\\vec\\alpha\\times\\vec\\rho_3+\\vec\\omega\\times(\\vec\\omega\\times\\vec\\rho_3)";
    const rates = "\\vec\\omega=(\\dot q_2+\\dot q_3)\\vec k_3,\\quad \\vec\\alpha=(\\ddot q_2+\\ddot q_3)\\vec k_3";
    if (!moving.includes(0)) {
      return [tex(`\\vec a=${forearm}`), tex(rates),
        h("p", mathText("以 J3 为基点，$\\vec a_{J_3}$ 由大臂绕 J2 的转动求得。"))];
    }
    return [tex("\\vec a=\\vec a^{\\,\\mathrm e}+\\vec a^{\\,\\mathrm r}+\\vec a^{\\,\\mathrm C}"),
      tex("\\vec a^{\\,\\mathrm e}=\\vec a_{\\alpha 1}+\\vec a_{\\omega 1},\\quad \\vec a^{\\,\\mathrm C}=2\\vec\\omega_1\\times(\\vec v_2+\\vec v_3)"),
      tex(`\\vec a^{\\,\\mathrm r}=${forearm}`), tex(rates),
      h("p", mathText("动基随 J1 转动，$\\vec\\omega_1=\\dot q_1\\vec k_1$。$\\vec a^{\\,\\mathrm e}$ 为牵连加速度，$\\vec a^{\\,\\mathrm C}$ 为科氏加速度；相对加速度 $\\vec a^{\\,\\mathrm r}$ 按 J1 不动计算，以 J3 为基点，$\\vec a_{J_3}$ 由大臂绕 J2 的转动求得。"))];
  }

  renderChart(body) {
    const s = this.series;
    const chart = lineChart(`${this.prefix}q`, body, {
      x: s?.time_s || [],
      series: jointSeries(s?.q_deg, movingJoints(this.snap)),
      yLabel: "关节转角 Δq (°)",
      unit: "°",
      sync: "e2",
    });
    if (this.snap.handcalc) chart.setMarker(this.snap.handcalc.time_s);
  }
}

// ================================================================== 4 理论计算
class TheoryView extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.f = this.frame("计算整个运动过程中 J4 的位置、速度和加速度。拖动时间轴可查看任一时刻。");
    this.body = new Region(h("div"));
    this.readout = h("div");
    this.f.body.append(this.body.node);
    this.tableIndex = 0;
    this.charts = [];
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "velocity", (key, body) => this.renderDock(key, body));
    this.load();
  }

  dockItems() {
    const done = !!this.snap.theory?.done;
    return [
      ...QUANTITIES.map((q) => ({ key: q.key, label: q.tab, disabled: !done })),
      { key: "joints", label: "关节转角", disabled: !done },
      { key: "tables", label: "计算表", disabled: !done },
    ];
  }

  async load() {
    const done = !!this.snap.theory?.done;
    this.loadedFor = done;
    this.series = done ? await this.app.series("theory") : null;
    if (!this.app.isMounted(this)) return;
    const scene = this.app.scene;
    scene.setActiveJoints(movingJoints(this.snap));
    scene.setTrace("theory", this.series?.j4_cad || null);
    if (this.series) {
      attachTimeline(this, this.series, { onTime: (t) => this.updateReadout(t) });
      this.updateReadout(this.series.poses?.time_s?.[0] ?? 0);
    } else {
      const c = this.snap.condition;
      if (c) scene.setPoseQ(c.start_deg);
    }
    this.dock.setItems(this.dockItems());
  }

  update(snap) {
    if (!!snap.theory?.done !== this.loadedFor) this.load();
    this.body.render([snap.theory, snap.handcalc?.unlocked, this.app.moving], (node) => this.renderBody(node));
    clear(this.f.foot);
    if (snap.theory?.done) this.f.foot.append(this.nextButton("下一步：仿真计算", "simulation"));
    else {
      this.f.foot.append(this.actionButton("开始计算", "正在计算…", {
        busyKey: "理论计算", onClick: () => this.post("/theory"),
      }));
    }
  }

  renderBody(node) {
    if (this.snap.theory?.done) node.append(section(null, {}, this.readout));
  }

  /** J4 at the time of the slider next to the peak of the whole motion. */
  updateReadout(t) {
    const s = this.series;
    clear(this.readout);
    if (!s) return;
    const i = nearestIndex(s.time_s, t);
    const c = s.curves || {};
    const p = this.snap.theory?.peaks || {};
    const row = (name, symbol, unit, now, peak) => [h("span", name, " ", tex(symbol)), now, peak, unit];
    const rows = [
      row("位移", "|\\Delta\\vec r|", "mm", num(c.position?.theory?.[i], DIGITS.position), num(p.position_mm, DIGITS.position)),
      row("速度", "|\\vec v|", "mm/s", num(c.velocity?.theory?.[i], DIGITS.velocity), num(p.speed_mm_s, DIGITS.velocity)),
      row("加速度", "|\\vec a|", "mm/s²", num(c.acceleration?.theory?.[i], DIGITS.acceleration), num(p.accel_mm_s2, DIGITS.acceleration)),
      ...movingJoints(this.snap).map((j) => row("转角", `q_${j + 1}`, "°", num(s.q_deg?.[i]?.[j], DIGITS.angle), "")),
    ];
    this.readout.append(table(["J4", { label: `${num(s.time_s[i], 3)} s 时`, num: true }, { label: "最大值", num: true }, "单位"], rows, { cls: "dtable-values" }));
  }

  renderDock(key, body) {
    const s = this.series;
    this.charts = [];
    if (!s && key !== "tables") {
      body.append(h("div.chart-empty", "计算后显示曲线"));
      return;
    }
    if (key === "tables") {
      this.renderTables(body);
      return;
    }
    let chart;
    if (key === "joints") {
      chart = lineChart(`${this.prefix}joints`, body, {
        x: s.time_s, series: jointSeries(s.q_deg, movingJoints(this.snap)), yLabel: "关节转角 Δq (°)", unit: "°", sync: "e2",
        onPick: (t) => this.timeline?.setTime(t),
      });
    } else {
      const q = QUANTITIES.find((x) => x.key === key);
      const curve = s.curves?.[key];
      chart = listedChart(`${this.prefix}${key}`, body, {
        x: s.time_s,
        series: [{ label: SOURCES.theory, values: curve?.theory, style: "theory", unit: curve?.unit }],
        yLabel: curveLabel(curve, q.tab), unit: curve?.unit, digits: q.digits, sync: "e2",
        onPick: (t) => this.timeline?.setTime(t),
      });
    }
    this.charts = [chart];
    if (this.markerTime != null) chart.setMarker(this.markerTime);
  }

  renderTables(body) {
    const tables = this.snap.theory?.tables || [];
    if (!tables.length) return;
    const t = tables[Math.min(this.tableIndex, tables.length - 1)];
    const time = this.snap.theory.tables_time_s;
    const nav = h("div.tbl-nav");
    tables.forEach((item, i) => {
      const m = /表\s*([\d.\-–]+)/.exec(item.title);
      nav.append(h("button.tbl-tab", {
        type: "button", class: i === this.tableIndex ? "is-on" : "", title: item.title,
        on: {
          click: () => {
            this.tableIndex = i;
            this.dock.refresh();
          },
        },
      }, m ? m[1] : `${i + 1}`));
    });
    body.append(h("div.tbl-view",
      h("div.tbl-top", nav, h("div.tbl-title", mathText(t.title)),
        time == null ? null : h("span.tbl-time", tex(`t=${num(time, 3)}\\ \\mathrm{s}`))),
      h("div.tbl-scroll", table(t.columns.map(mathText), t.rows.map((r) => r.map((c) => (typeof c === "string" && /[A-Za-z]/.test(c) ? mathText(c) : c))))),
      t.notes?.length ? h("div.tbl-notes", t.notes.map((n) => h("p", mathText(n)))) : null));
  }
}

// ================================================================== 5 仿真计算
class SimulationView extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.f = this.frame("让机械臂的三维模型按同样的关节运动转动，把得到的 J4 运动与理论计算值比较。");
    this.body = new Region(h("div"));
    this.f.body.append(this.body.node);
    this.charts = [];
    this.dock = new Dock(this.app, this.prefix, QUANTITIES.map((q) => ({ key: q.key, label: q.tab })), "velocity",
      (key, body) => this.renderChart(key, body));
    this.load();
  }

  async load() {
    const sim = this.snap.simulation;
    this.loadedState = sim?.state;
    const [theory, simulation] = await Promise.all([
      this.app.series("theory"),
      sim?.state === "done" ? this.app.series("simulation") : Promise.resolve(null),
    ]);
    if (!this.app.isMounted(this)) return;
    this.theory = theory;
    this.simSeries = simulation;
    const scene = this.app.scene;
    scene.setActiveJoints(movingJoints(this.snap));
    scene.setTrace("theory", theory?.j4_cad || null);
    scene.setTrace("simulation", simulation?.j4_cad || null);
    attachTimeline(this, simulation || theory);
    this.dock.refresh();
  }

  update(snap) {
    if (snap.simulation?.state !== this.loadedState) this.load();
    this.body.render([snap.simulation, this.app.moving], (node) => this.renderBody(node));
    clear(this.f.foot);
    const sim = snap.simulation || { state: "idle" };
    const start = () => this.post("/simulation");
    if (sim.state === "done") {
      this.f.foot.append(this.nextButton("下一步：实验测量", "real"));
    } else {
      this.f.foot.append(this.actionButton(sim.state === "failed" ? "重新仿真" : "开始仿真", "正在仿真…", {
        busyKey: "仿真计算", working: sim.state === "running", onClick: start,
      }));
    }
  }

  onProgress(p) {
    if (p.task === "simulation" && this.progress?.isConnected) clear(this.progress).append(progressBar(p.fraction));
  }

  renderBody(node) {
    const sim = this.snap.simulation || { state: "idle" };
    if (sim.state === "running") {
      this.progress = h("div", progressBar(sim.progress ?? NaN));
      node.append(section(null, {}, this.progress));
      return;
    }
    if (sim.state === "failed") {
      node.append(section(null, {}, banner("warn", "仿真没有完成", "请再试一次。仍不成功时告诉老师，仿真完成后才能测量。")));
      return;
    }
    const judgements = sim.judgements || [];
    if (judgements.length) {
      node.append(section("与理论计算值的最大误差", {},
        table(["J4", { label: "误差", num: true }, { label: "允许", num: true }, ""],
          judgements.map((j) => [String(j.label).replace("仿真", ""), measure(j.value, j.unit), limit(j.threshold, j.unit), verdict(j.passed)])),
        h("p.note", "误差以理论计算值的最大值的百分比表示。")));
    }
    if (sim.collision && !sim.collision.ok) node.append(section(null, {}, banner("warn", "机械臂会发生碰撞", sim.collision.message)));
  }

  renderChart(key, body) {
    const q = QUANTITIES.find((x) => x.key === key);
    const theory = this.theory;
    const sim = this.simSeries;
    if (!theory) {
      body.append(h("div.chart-empty", "理论结果载入中"));
      return;
    }
    const curve = (sim || theory).curves?.[key];
    const series = [{ label: SOURCES.theory, values: (curve || theory.curves?.[key])?.theory, style: "theory", unit: curve?.unit }];
    if (sim && curve?.simulation) series.push({ label: SOURCES.simulation, values: curve.simulation, style: "simulation", unit: curve.unit });
    const chart = listedChart(`${this.prefix}${key}`, body, {
      x: (sim || theory).time_s, series, yLabel: curveLabel(curve, q.tab), unit: curve?.unit, digits: q.digits, sync: "e2",
      onPick: (t) => this.timeline?.setTime(t),
    });
    this.charts = [chart];
    if (this.markerTime != null) chart.setMarker(this.markerTime);
  }
}

// ================================================================== 6 实验测量
const MOTION_PHASES = ["moving_to_start", "running", "stopping"];

const PHASE_LABEL = { start: "移到起点", trajectory: "执行轨迹" };

/** Run result: amber 中断 when the student let go (or the window lost focus), red for a fault-caused stop. */
function outcomeChip(r) {
  if (r.outcome === "completed") return chip("ok", "完成");
  if (r.outcome === "interrupted" && isUserStop(r.reason)) return chip("warn", "中断");
  return chip("error", r.outcome === "interrupted" ? "停止" : "失败");
}

class RealView extends StepView {
  mount() {
    this.app.layout("split");
    const scene = this.app.scene;
    scene.clearTraces();
    scene.setFoot(null);
    scene.setActiveJoints(movingJoints(this.snap));
    this.f = this.frame("机械臂只在按住按钮时运动，松开就减速停止。");
    this.prep = new Region(h("div"));
    this.runs = new Region(h("div"));
    this.f.body.append(this.prep.node, this.stepsSection(), this.runs.node);

    this.hold = new HoldButton({
      send: (msg) => this.app.send(msg),
      onChange: (down) => {
        this.app.setHolding(down);
        // The arm and cancel buttons are disabled while the run button is held.
        if (this.app.isMounted(this)) this.renderRun(this.realNow());
      },
    });
    this.buildRunFoot();
    this.dock = new Dock(this.app, this.prefix, [
      { key: "speed", label: "J4 速度" },
      { key: "joints", label: "关节转角" },
    ], "speed", (key, body) => this.renderChart(key, body));
    this.load();
  }

  async load() {
    this.theory = await this.app.series("theory");
    if (!this.app.isMounted(this)) return;
    this.app.scene.setTrace("theory", this.theory?.j4_cad || null);
    this.refreshLive(true);
  }

  /**
   * The step footer holds everything needed while the arm moves, so it never scrolls away:
   * the two actions, the hold-to-run button, the safety line and the way on.
   */
  buildRunFoot() {
    this.armRow = h("div.arm-row");
    this.nextRow = h("div.next-row");
    this.f.foot.append(this.armRow, this.hold.node,
      h("p.safety-note", "机械臂运动时，任何人不得进入工作范围。遇到异常立即按下急停按钮。"), this.nextRow);
  }

  stepsSection() {
    return section("操作步骤", {},
      h("ol.steps",
        h("li", "确认法兰上只装着传感器，没有装板，也没有挂砝码。"),
        h("li", "点「移到起点」，按住下方按钮，直到机械臂停在起点。"),
        h("li", "点「执行轨迹」，按住下方按钮，直到这次运动结束。"),
        h("li", "执行轨迹时中途松开，要从第 2 步重新开始。")));
  }

  unmount() {
    this.hold?.destroy();
    super.unmount();
  }

  /** snapshot.real with the motion phase taken from the 10 Hz status while the arm moves. */
  realNow() {
    const real = this.snap.real || {};
    const phase = this.snap.status?.phase;
    return MOTION_PHASES.includes(phase) ? { ...real, phase } : real;
  }

  update(snap) {
    const real = this.realNow();
    const done = this.isMeasured(real);
    this.prep.render([...readinessKey(this.app, real), done], (node) => node.append(readinessBlock(this.app, real, null, { done })));
    this.renderRun(real);
    this.runs.render([real.runs], (node) => this.renderRuns(node, real.runs || []));
    this.lastPhase = real.phase;
    clear(this.nextRow).append(this.nextButton("下一步：三方对照", "compare", { kind: done ? "primary" : "secondary" }));
  }

  /** A run is complete and none is being prepared: the way on is the thing to do next. */
  isMeasured(real) {
    return !real.armed && (real.runs || []).some((run) => run.outcome === "completed");
  }

  renderRun(real) {
    const ready = realReady(real);
    const phase = real.phase || "idle";
    const moving = this.app.moving;
    const armed = real.armed;
    const held = this.hold.held;

    // Choosing an action makes the hold button live for it; choosing never moves the arm.
    const next = armed || moving || this.isMeasured(real) ? null : phase === "at_start" ? "trajectory" : "start";
    const armBtn = (phaseKey, n, enabled) => {
      const on = armed === phaseKey;
      const btn = button(`${n}  ${PHASE_LABEL[phaseKey]}`, { kind: on ? "armed" : phaseKey === next ? "primary" : "secondary", cls: "btn-grow", disabled: !enabled || moving || held });
      btn.setAttribute("aria-pressed", String(on));
      btn.addEventListener("click", () => busy(btn, () => this.post("/real/arm", { phase: phaseKey })));
      return btn;
    };
    clear(this.armRow).append(
      armBtn("start", "1", ready),
      armBtn("trajectory", "2", ready && (phase === "at_start" || armed === "trajectory")));
    if (armed && !moving) {
      const cancel = button("取消", { kind: "ghost", disabled: held });
      cancel.addEventListener("click", () => busy(cancel, () => this.post("/real/disarm")));
      this.armRow.append(cancel);
    }

    // The hold button itself says what is missing, so there is one place to look.
    const sub = !ready ? "机械臂就绪后可用" : armed ? PHASE_LABEL[armed] : phase === "at_start" ? "已到起点，先点「执行轨迹」" : "先点「移到起点」";
    this.hold.setArmed(!!armed && ready, sub, phase === "stopping" || (moving && !ready));
    if (phase === "running") {
      const dur = this.snap.condition?.duration_s || 1;
      const t = this.app.live.t;
      this.hold.setProgress(t.length ? Math.min(1, (t[t.length - 1] - t[0]) / dur) : 0);
    } else if (phase === "moving_to_start") {
      this.hold.setProgress(null);
    } else {
      this.hold.setProgress(0);
    }
  }

  renderRuns(node, runs) {
    if (!runs.length) return;
    const rows = runs.map((r) => [`第 ${r.index} 次`, outcomeChip(r), h("span.cell-wrap", r.outcome === "completed" ? `${num(r.duration_s, 2)} s` : r.reason || "")]);
    node.append(section("运行记录", {}, table(["", "结果", "用时或停止原因"], rows)));
  }

  onStatus(status) {
    if (status?.q_deg) this.app.scene.setPoseQ(status.q_deg);
    const real = this.realNow();
    if (real.phase !== this.lastPhase) {
      this.lastPhase = real.phase;
      this.renderRun(real);
    }
  }

  onLive() {
    this.refreshLive(false);
    const real = this.realNow();
    if (real.phase === "running") {
      const dur = this.snap.condition?.duration_s || 1;
      const t = this.app.live.t;
      if (t.length) this.hold.setProgress(Math.min(1, (t[t.length - 1] - t[0]) / dur));
    }
  }

  refreshLive(rebuild) {
    const live = this.app.live;
    this.app.scene.setTrace("measured", live.j4.length > 1 ? live.j4 : null);
    if (live.q.length) this.app.scene.setPoseQ(live.q[live.q.length - 1]);
    if (rebuild || !this.chart || !this.chart.plot) {
      this.dock.refresh();
      return;
    }
    const data = this.chartData(this.dock.active);
    if (data) this.chart.setData(data.x, data.values);
  }

  chartData(key) {
    const live = this.app.live;
    const t0 = live.t.length ? live.t[0] : 0;
    const tLive = live.t.map((t) => t - t0);
    if (key === "speed") {
      const theory = this.theory?.curves?.velocity?.theory;
      const tables = [];
      if (theory) tables.push([this.theory.time_s, theory]);
      tables.push([tLive.length ? tLive : [0], tLive.length ? live.speed : [null]]);
      const joined = tables.length > 1 ? uPlot.join(tables) : tables[0];
      return { x: joined[0], values: joined.slice(1) };
    }
    if (!live.q.length) return null;
    const q0 = live.q[0];
    return { x: tLive, values: JOINTS.map((_, j) => live.q.map((row) => row[j] - q0[j])) };
  }

  renderChart(key, body) {
    const live = this.app.live;
    if (key === "speed") {
      const data = this.chartData("speed");
      const series = [];
      if (this.theory?.curves?.velocity?.theory) series.push({ label: SOURCES.theory, values: data.values[0], style: "theory", unit: "mm/s" });
      series.push({ label: SOURCES.measured, values: data.values[data.values.length - 1], style: "live", unit: "mm/s" });
      this.chart = lineChart(`${this.prefix}speed`, body, {
        x: data.x, series, yLabel: "J4 速度 |v| (mm/s)", unit: "mm/s", digits: DIGITS.velocity,
      });
    } else {
      const data = this.chartData("joints");
      this.chart = lineChart(`${this.prefix}joints`, body, {
        x: data?.x || [], series: data ? JOINTS.map((name, j) => ({
          label: name, values: data.values[j], style: "theory", color: jointColor(j, movingJoints(this.snap)), dash: null,
          width: movingJoints(this.snap).includes(j) ? 2.2 : 1.2, unit: "°",
        })) : [],
        yLabel: "关节转角 Δq (°)", unit: "°", empty: "机械臂运动时显示各关节的转角",
      });
    }
  }
}

export const KINEMATICS_VIEWS = {
  prepare: PrepareView,
  condition: ConditionView,
  handcalc: HandcalcView,
  theory: TheoryView,
  simulation: SimulationView,
  real: RealView,
};
