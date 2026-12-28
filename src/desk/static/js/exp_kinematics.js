// Experiment 2 (kinematics), steps 1–6: 准备与概念, 选工况, 手算录入, 理论计算, 仿真, 实机.
// Every view only shows what the backend says; gating and judgements come from the snapshot.

import uPlot from "uplot";
import {
  h, icon, clear, Region, button, busy, banner, chip, parseNumber, segmented, tabs, table,
  num, vec, panelFrame, section, progressBar, mathText, tex, measure, limit, JOINTS, toast, isUserStop,
} from "./ui.js";
import { lineChart, listedChart, destroyCharts, jointColor } from "./charts.js";
import { HoldButton } from "./hold.js";

// Decimals per quantity, the same in cards, readouts, legends and tables.
export const DIGITS = { position: 2, velocity: 2, acceleration: 1, angle: 3 };
const DOCK_TWO_COLUMNS = 340;      // height in px from which the pane under the 3D view shows two columns
const QUANTITIES = [
  { key: "position", tab: "位置", digits: DIGITS.position },
  { key: "velocity", tab: "速度", digits: DIGITS.velocity },
  { key: "acceleration", tab: "加速度", digits: DIGITS.acceleration },
];

// ------------------------------------------------------------------ shared pieces
export class StepView {
  constructor(app, key) {
    this.app = app;
    this.key = key;
    this.prefix = `${key}-`;
  }

  get snap() {
    return this.app.snapshot;
  }

  stepInfo() {
    return (this.snap.steps || []).find((s) => s.key === this.key) || { index: 0, title: "" };
  }

  frame(desc) {
    const f = panelFrame({ title: this.stepInfo().title, desc });
    clear(this.app.dom.panel).append(f.node);
    return f;
  }

  /** The way to the next step; while it is closed the line above the button says what is missing. */
  nextButton(label, stepKey, { kind = "primary" } = {}) {
    const target = (this.snap.steps || []).find((s) => s.key === stepKey);
    const locked = !target || target.state === "locked";
    const btn = button(label, { kind, cls: "btn-block", disabled: locked || this.app.moving });
    btn.addEventListener("click", () => busy(btn, () => this.app.goto(stepKey)));
    return h("div.next", locked && target?.reason ? h("p.next-why", target.reason) : null, btn);
  }

  /** Primary action of a step: disabled while the backend is busy with something else. */
  actionButton(label, busyLabel, { kind = "primary", busyKey, working, onClick } = {}) {
    const busyNow = this.snap.busy || null;
    const mine = working || (busyKey && busyNow === busyKey);
    const btn = button(mine ? busyLabel : label, { kind, cls: "btn-block", disabled: mine || !!busyNow || this.app.moving });
    if (onClick) btn.addEventListener("click", () => busy(btn, onClick));
    return btn;
  }

  /**
   * Whether the pane under the 3D view has room for two columns; without it their contents get tabs of
   * their own. It changes with the window and with the dividers.
   */
  watchDock(minWidth, onChange) {
    const pane = this.app.dom.dock;
    const roomy = () => pane.clientWidth >= minWidth && pane.clientHeight >= DOCK_TWO_COLUMNS;
    this.roomy = roomy();
    this.dockWatch = new ResizeObserver(() => requestAnimationFrame(() => {
      if (!this.app.isMounted(this) || roomy() === this.roomy) return;
      this.roomy = !this.roomy;
      onChange();
    }));
    this.dockWatch.observe(pane);
  }

  mount() {}
  update() {}
  onStatus() {}
  onLive() {}
  onProgress() {}

  unmount() {
    destroyCharts(this.prefix);
    this.dockWatch?.disconnect();
    this.timeline?.destroy();
    this.timeline = null;
    this.app.scene.setFoot(null);
  }
}

/** Charts and tables under the 3D view: tabs, or a plain heading when there is one item. */
export class Dock {
  constructor(app, prefix, items, active, render) {
    this.app = app;
    this.prefix = prefix;
    this.items = items;
    this.active = active;
    this.renderBody = render;
    this.node = clear(app.dom.dock);
    this.head = h("div.dock-head");
    this.body = h("div.dock-body");
    this.node.append(this.head, this.body);
    this.draw();
  }

  setItems(items) {
    this.items = items;
    if (!items.find((i) => i.key === this.active && !i.disabled)) this.active = items.find((i) => !i.disabled)?.key;
    this.draw();
  }

  setActive(key) {
    this.active = key;
    this.draw();
  }

  draw() {
    clear(this.head);
    this.head.append(this.items.length > 1
      ? tabs(this.items, this.active, (key) => this.setActive(key))
      : h("h3.dock-title", mathText(this.items[0].label)));
    destroyCharts(this.prefix);
    clear(this.body);
    this.renderBody(this.active, this.body);
  }

  refresh() {
    this.draw();
  }
}

/** Play / scrub bar for the 3D pose; lives in the viewport foot. */
export class Timeline {
  constructor({ times, onChange }) {
    this.times = times;
    this.onChange = onChange;
    this.index = 0;
    this.playing = false;
    const end = times[times.length - 1] || 0;
    this.playBtn = h("button.tl-play", { type: "button", "aria-label": "播放或暂停", on: { click: () => this.toggle() } }, icon("play", 16));
    this.range = h("input.tl-range", {
      type: "range", min: 0, max: Math.max(0, times.length - 1), step: 1, value: 0, "aria-label": "时间轴",
    });
    this.range.addEventListener("input", () => {
      this.pause();
      this.set(Number(this.range.value));
    });
    this.readout = h("span.tl-time", "");
    this.node = h("div.timeline", this.playBtn, this.range, h("span.tl-times", this.readout, ` / ${end.toFixed(2)} s`));
    this.set(0, true);
  }

  /** `t`: the exact time asked for, when it lies between two poses. */
  set(index, silent, t) {
    this.index = Math.max(0, Math.min(this.times.length - 1, index));
    this.range.value = String(this.index);
    const pct = this.times.length > 1 ? (this.index / (this.times.length - 1)) * 100 : 0;
    this.range.style.setProperty("--pct", `${pct}%`);
    const time = t ?? this.times[this.index] ?? 0;
    this.readout.textContent = time.toFixed(2);
    if (!silent) this.onChange(this.index, time);
  }

  setTime(t) {
    let best = 0;
    for (let i = 0; i < this.times.length; i++) if (Math.abs(this.times[i] - t) < Math.abs(this.times[best] - t)) best = i;
    this.pause();
    this.set(best, false, t);
  }

  toggle() {
    if (this.playing) this.pause();
    else this.play();
  }

  play() {
    if (this.times.length < 2) return;
    if (this.index >= this.times.length - 1) this.set(0);
    this.playing = true;
    clear(this.playBtn).append(icon("pause", 16));
    const t0 = performance.now() - (this.times[this.index] - this.times[0]) * 1000;
    const tick = (now) => {
      if (!this.playing) return;
      const t = this.times[0] + (now - t0) / 1000;
      let i = this.index;
      while (i < this.times.length - 1 && this.times[i + 1] <= t) i++;
      if (i !== this.index) this.set(i);
      if (i >= this.times.length - 1) {
        this.pause();
        return;
      }
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  }

  pause() {
    this.playing = false;
    cancelAnimationFrame(this.raf);
    clear(this.playBtn).append(icon("play", 16));
  }

  destroy() {
    this.pause();
  }
}

/** Whether an error stays within its limit. */
export function verdict(passed) {
  if (passed === null || passed === undefined) return "";
  return passed ? chip("ok", "合格") : chip("warn", "超差");
}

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
export class PrepareView extends StepView {
  mount() {
    this.app.layout("split");
    const scene = this.app.scene;
    scene.clearTraces();
    const preset = (this.snap.presets || [])[0];
    if (preset) scene.setPoseQ(preset.start_deg);
    scene.setActiveJoints([0, 1, 2, 3, 4, 5]);
    this.choice = { ...(this.snap.prepare?.answers || {}) };

    this.f = this.frame();
    this.intro = new Region(h("div.prose"));
    this.quiz = new Region(h("div.quiz"));
    this.f.body.append(section(null, {}, this.intro.node), section("预习题", {}, this.quiz.node));

    this.watchDock(880, () => this.dock.setItems(this.dockItems()));
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "joints",
      (key, body) => (key === "frames" ? body.append(this.framesNote()) : this.renderJoints(body)));
  }

  dockItems() {
    return this.roomy
      ? [{ key: "joints", label: "关节与坐标系" }]
      : [{ key: "joints", label: "关节" }, { key: "frames", label: "坐标系与单位" }];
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

  update(snap) {
    const prep = snap.prepare || {};
    this.intro.render(prep.intro, (node) => {
      // A block written as $$…$$ is a formula on its own line.
      for (const p of prep.intro || []) {
        node.append(p.startsWith("$$") ? tex(p.slice(2, -2), { display: true }) : h("p", mathText(p)));
      }
    });
    this.quiz.render([prep.questions, prep.answers, prep.solutions, this.app.moving], (node) => this.renderQuiz(node, prep));
    this.renderFoot(prep);
  }

  renderFoot(prep) {
    clear(this.f.foot);
    if (prep.answers) {
      this.f.foot.append(this.nextButton("下一步：选工况", "condition"));
      return;
    }
    const questions = prep.questions || [];
    const ready = questions.length > 0 && questions.every((q) => this.choice[q.key]);
    const btn = button("提交答案", { kind: "primary", cls: "btn-block", disabled: !ready || this.app.moving });
    btn.addEventListener("click", () => busy(btn, () => this.app.post("/api/e2/quiz", { answers: this.choice })));
    this.f.foot.append(btn);
  }

  renderQuiz(node, prep) {
    const submitted = !!prep.answers;
    (prep.questions || []).forEach((q, qi) => {
      const list = h("div.options", { role: "radiogroup" });
      const right = prep.solutions?.[q.key];
      for (const option of q.options) {
        const chosen = (submitted ? prep.answers[q.key] : this.choice[q.key]) === option.key;
        // After submitting: the right answer is marked, and a wrong choice next to it.
        const mark = !submitted ? "" : option.key === right ? "is-right" : chosen ? "is-wrong" : "";
        list.append(h("button.option", {
          type: "button", role: "radio", "aria-checked": String(chosen), disabled: submitted,
          class: [chosen ? "is-on" : "", mark].join(" "),
          on: {
            click: () => {
              this.choice[q.key] = option.key;
              this.quiz.reset();
              this.update(this.snap);
            },
          },
        }, h("span.option-radio"), h("span.option-text", mathText(option.text)),
        mark === "is-right" ? chip("ok", "正确答案") : mark === "is-wrong" ? chip("warn", "你的答案") : null));
      }
      node.append(h("div.question", h("div.question-text", h("span.question-num", `${qi + 1}.`), h("span", mathText(q.text))), list));
    });
  }
}

// ================================================================== 2 选工况
export class ConditionView extends StepView {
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
    const [aLo, aHi] = ranges.amplitude_deg || [5, 30];
    const [dLo, dHi] = ranges.duration_s || [1.5, 4];
    // POST /api/e2/condition is refused while a job runs (正在…，完成后再改工况).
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
      add(rows, `${JOINTS[j]} ${way}转角`, "°", this.form.amplitudes[i], `${aLo}～${aHi}`, (v) => v >= aLo && v <= aHi,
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
    await busy(btn, () => this.app.post("/api/e2/condition", v));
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
const TABLE_NAMES = { "4.2-1": "位置", "4.2-3": "各关节的速度贡献", "4.2-4": "合成速度", "4.2-6": "切向项与法向项", "4.2-7": "加速度" };

/** The vector symbol at the end of an item's name in bold, as in the formulas: 速度贡献 v_2. */
function vectorLabel(label) {
  return String(label).replace(/ ([pva])(?:_(\d))?$/, (_, symbol, index) => ` $\\mathbf ${symbol}${index ? `_${index}` : ""}$`);
}

const coordinates = (values, digits) => values.map((v) => num(Math.abs(v) < 0.5 / 10 ** digits ? 0 : v, digits)).join(", ");

export class HandcalcView extends StepView {
  mount() {
    this.app.layout("split");
    // Numbers typed but not submitted stay when the student goes to another step and back.
    this.inputs = this.app.handcalcInputs[`${this.snap.session?.id} ${this.snap.condition?.fingerprint}`] ||= {};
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

  itemState(item) {
    if (item.passed) return "passed";
    if (item.tries >= item.max_tries) return "exhausted";
    if (item.tries > 0) return "failed";
    return "pending";
  }

  renderItem(item) {
    const state = this.itemState(item);
    const locked = state === "passed" || state === "exhausted" || this.app.moving;
    if (!this.inputs[item.key]) {
      this.inputs[item.key] = Array.from({ length: item.size }, (_, i) => (item.last ? String(item.last[i]) : ""));
    }
    const names = item.size === 3 ? ["x", "y", "z"] : [""];
    const inputs = h(`div.hc-inputs.hc-n${item.size}`);
    names.forEach((n, i) => {
      const input = h("input.input.hc-input", {
        type: "text", inputmode: "decimal", value: this.inputs[item.key][i], disabled: locked,
        "aria-label": `${item.label} ${n}`.trim(), autocomplete: "off", spellcheck: "false",
      });
      const cell = h("label.hc-cell", n ? h("span.hc-axis", n) : null, input);
      const mark = () => cell.classList.toggle("is-invalid", input.value.trim() !== "" && !Number.isFinite(parseNumber(input.value)));
      mark();
      input.addEventListener("input", () => {
        this.inputs[item.key][i] = input.value;
        mark();
        this.renderFoot(this.snap.handcalc);
      });
      inputs.append(cell);
    });
    const j = item.judgement;
    const left = item.max_tries - item.tries;
    const result = {
      passed: chip("ok", "正确"),
      failed: chip("warn", `还可提交 ${left} 次`),
      exhausted: chip("warn", "3 次已用完"),
      pending: null,
    }[state];
    return h("div.hc-item", { dataset: { state } },
      h("div.hc-head", h("span.hc-label", mathText(vectorLabel(item.label))), h("span.hc-unit", item.unit), result),
      inputs,
      j && !item.passed ? h("div.hc-note", `误差 ${measure(j.value, j.unit)}，应不超过 ${limit(j.threshold, j.unit)}`) : null,
      item.answer ? h("div.hc-note", `理论值 ${item.size === 3 ? vec(item.answer, 3) : num(item.answer[0], 3)}`) : null);
  }

  pending(hc) {
    const values = {};
    for (const item of hc?.items || []) {
      const state = this.itemState(item);
      if (state === "passed" || state === "exhausted") continue;
      const raw = this.inputs[item.key] || [];
      const nums = raw.map(parseNumber);
      if (nums.length !== item.size || !nums.every(Number.isFinite)) continue;
      // The same numbers as the last (failed) try would only use up a try.
      if (item.last && item.last.length === nums.length && item.last.every((v, i) => Math.abs(v - nums[i]) < 1e-12)) continue;
      values[item.key] = nums;
    }
    return values;
  }

  renderFoot(hc) {
    clear(this.f.foot);
    if (!hc) return;
    if (hc.unlocked) {
      this.f.foot.append(this.nextButton("下一步：理论计算", "theory"));
      return;
    }
    // The hand calculation may be left as it is: the way on is always open.
    const values = this.pending(hc);
    const count = Object.keys(values).length;
    const btn = button(count ? `提交 ${count} 项` : "提交", { kind: "primary", cls: "btn-block", disabled: !count || this.app.moving });
    btn.addEventListener("click", () => busy(btn, async () => {
      await this.app.post("/api/e2/handcalc", { values });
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
    const place = table(["关节", column(h("span", "中心 ", symLabel("\\mathbf p", "mm"))), column(h("span", "转轴 ", tex("\\mathbf k")))],
      joints.map((name, j) => [h("strong", name), coordinates(hc.centers_mm[j], 2), coordinates(hc.axes[j], 4)]), { rowClass });
    const given = h("div.given", motion, place, h("p.note", "J4、J5、J6 的转动不改变 J4 中心的位置。"));
    if (!this.roomy) {
      body.append(given);
      return;
    }
    body.append(h("div.dock-split.is-given", h("div.dock-main", given), h("div.dock-side", this.formulas())));
  }

  /** Where J4 is, and the base-point formulas of guide §4.2. A is given as a formula only: its numbers are the student's. */
  formulas() {
    const link = (this.snap.handcalc?.link_zero_mm || []).map((v) => num(v, 0).replace("−", "-")).join(",\\ ");
    return h("div.formulas",
      tex(`\\mathbf p_{J_4}=\\mathbf p_{J_3}+\\mathbf A\\,(${link})^{\\mathrm T}\\ \\mathrm{mm}`),
      tex("\\mathbf A=\\begin{bmatrix}c_1c_{23}&-s_1&-c_1s_{23}\\\\ s_1c_{23}&c_1&-s_1s_{23}\\\\ s_{23}&0&c_{23}\\end{bmatrix}"),
      h("p", mathText("$\\mathbf A$ 是小臂的方向余弦阵，$s_1=\\sin q_1$，$c_{23}=\\cos(q_2+q_3)$，其余类推；括号里是各关节转角为零时从 J3 指向 J4 的矢量。")),
      tex("\\mathbf v_i=\\dot q_i\\,\\mathbf k_i\\times\\mathbf r_i,\\quad \\mathbf r_i=\\mathbf p_{J_4}-\\mathbf p_{J_i}"),
      tex("\\mathbf v=\\textstyle\\sum_i\\mathbf v_i"),
      tex("\\mathbf a_{\\mathrm t i}=\\ddot q_i\\,\\mathbf k_i\\times\\mathbf r_i"),
      tex("\\mathbf a_{\\mathrm n i}=\\dot q_i^{\\,2}\\,\\mathbf k_i\\times(\\mathbf k_i\\times\\mathbf r_i)"),
      tex("\\mathbf a=\\mathbf J\\ddot{\\mathbf q}+\\dot{\\mathbf J}\\dot{\\mathbf q}"),
      h("p", mathText("单个关节转动时，加速度等于切向项与法向项之和。多个关节同时转动时用最后一式，也可以先求 J3 的加速度，再以 J3 为基点求 J4 的加速度。角速度和角加速度先换成弧度。")));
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
export class TheoryView extends StepView {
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
    if (snap.theory?.done) this.f.foot.append(this.nextButton("下一步：仿真", "simulation"));
    else {
      this.f.foot.append(this.actionButton("开始计算", "正在计算…", {
        busyKey: "理论计算", onClick: () => this.app.post("/api/e2/theory", {}),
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
      row("位移", "|\\Delta\\mathbf r|", "mm", num(c.position?.theory?.[i], DIGITS.position), num(p.position_mm, DIGITS.position)),
      row("速度", "|\\mathbf v|", "mm/s", num(c.velocity?.theory?.[i], DIGITS.velocity), num(p.speed_mm_s, DIGITS.velocity)),
      row("加速度", "|\\mathbf a|", "mm/s²", num(c.acceleration?.theory?.[i], DIGITS.acceleration), num(p.accel_mm_s2, DIGITS.acceleration)),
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
        series: [{ label: "理论", values: curve?.theory, style: "theory", unit: curve?.unit }],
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

// ================================================================== 5 仿真
export class SimulationView extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.f = this.frame("让机械臂的三维模型按同样的关节运动转动，把得到的 J4 运动与理论结果比较。");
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
    const start = () => this.app.post("/api/e2/simulation", {});
    if (sim.state === "done") {
      this.f.foot.append(this.nextButton("下一步：实机", "real"));
    } else {
      this.f.foot.append(this.actionButton(sim.state === "failed" ? "重新仿真" : "开始仿真", "正在仿真…", {
        busyKey: "仿真", working: sim.state === "running", onClick: start,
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
      node.append(section(null, {}, banner("warn", "仿真没有完成", "请再试一次。仍不成功时告诉老师，仿真完成后才能做实机。")));
      return;
    }
    const judgements = sim.judgements || [];
    if (judgements.length) {
      node.append(section("与理论的最大误差", {},
        table(["J4", { label: "误差", num: true }, { label: "允许", num: true }, ""],
          judgements.map((j) => [String(j.label).replace("仿真", ""), measure(j.value, j.unit), limit(j.threshold, j.unit), verdict(j.passed)])),
        h("p.note", "误差以理论最大值的百分比表示。")));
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
    const series = [{ label: "理论", values: (curve || theory.curves?.[key])?.theory, style: "theory", unit: curve?.unit }];
    if (sim && curve?.simulation) series.push({ label: "仿真", values: curve.simulation, style: "simulation", unit: curve.unit });
    const chart = listedChart(`${this.prefix}${key}`, body, {
      x: (sim || theory).time_s, series, yLabel: curveLabel(curve, q.tab), unit: curve?.unit, digits: q.digits, sync: "e2",
      onPick: (t) => this.timeline?.setTime(t),
    });
    this.charts = [chart];
    if (this.markerTime != null) chart.setMarker(this.markerTime);
  }
}

// ================================================================== 6 实机
const MOTION_PHASES = ["moving_to_start", "running", "stopping"];

/** May the arm be armed: step open, connected, enabled, automatic mode and no arming blocker. */
function realReady(real) {
  return !!(real.available && real.connected && !real.needs_enable && !real.needs_auto
    && !(real.reasons || []).length && !(real.preflight || []).length);
}
const PHASE_LABEL = { start: "移到起点", trajectory: "执行轨迹" };

/** Run result: amber 中断 when the student let go (or the window lost focus), red for a fault-caused stop. */
function outcomeChip(r) {
  if (r.outcome === "completed") return chip("ok", "完成");
  if (r.outcome === "interrupted" && isUserStop(r.reason)) return chip("warn", "中断");
  return chip("error", r.outcome === "interrupted" ? "停止" : "失败");
}

export class RealView extends StepView {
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
        h("li", "点「移到起点」，按住下方按钮，直到机械臂停在起点。"),
        h("li", "点「执行轨迹」，按住下方按钮，直到这次运动结束。"),
        h("li", "执行轨迹时中途松开，要从第 1 步重新开始。")));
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
    this.prep.render([real.available, real.reasons, real.preflight, real.connected, real.needs_enable, real.needs_auto, this.app.moving, snap.station?.robot_enabled],
      (node) => this.renderPrep(node, real));
    this.renderRun(real);
    this.runs.render([real.runs], (node) => this.renderRuns(node, real.runs || []));
    this.lastPhase = real.phase;
    clear(this.nextRow).append(this.nextButton("下一步：三方对照", "compare", { kind: "secondary" }));
  }

  renderPrep(node, real) {
    if (this.snap.station && this.snap.station.robot_enabled === false) {
      node.append(section(null, {}, banner("info", "这台电脑没有连接机械臂", "实测数据由老师提供。")));
      return;
    }
    const prepare = (label, kind) => {
      const btn = button(label, { kind, disabled: this.app.moving });
      btn.addEventListener("click", () => busy(btn, () => this.app.post("/api/e2/real/prepare", {})));
      return btn;
    };
    if (!real.connected) {
      // A failed 「连接机械臂」 says why; before the first try the live status does.
      const reasons = real.preflight?.length ? real.preflight : real.available ? real.reasons || [] : [];
      node.append(section(null, {}, h("div.arm-link", h("span", "机械臂未连接"), prepare("连接机械臂", "primary")),
        reasons.length ? h("ul.plain.is-warn", reasons.map((r) => h("li", r))) : null));
      return;
    }
    const problems = [...(real.preflight || []), ...(real.available ? real.reasons || [] : [])];
    if (problems.length) {
      node.append(section(null, {}, banner("warn", "机械臂还不能运行", h("ul.plain", problems.map((p) => h("li", p)))), prepare("重新检查", "secondary")));
      return;
    }
    if (real.needs_enable || real.needs_auto) {
      const enable = button("使能机械臂", { kind: "primary", disabled: this.app.moving });
      enable.addEventListener("click", () => busy(enable, () => this.app.post("/api/e2/real/enable", {})));
      const what = [real.needs_enable ? "未使能" : null, real.needs_auto ? "处于手动模式" : null].filter(Boolean).join("，");
      node.append(section(null, {}, h("div.arm-link", h("span", `机械臂已连接，${what}`), enable)));
      return;
    }
    node.append(section(null, {}, h("div.arm-link", h("span", "机械臂已就绪"),
      h("button.link-btn", { type: "button", disabled: this.app.moving, on: { click: (e) => busy(e.currentTarget, () => this.app.post("/api/e2/real/prepare", {})) } }, "重新检查"))));
  }

  renderRun(real) {
    const ready = realReady(real);
    const phase = real.phase || "idle";
    const moving = this.app.moving;
    const armed = real.armed;
    const held = this.hold.held;

    // Choosing an action makes the hold button live for it; choosing never moves the arm.
    const armBtn = (phaseKey, n, enabled) => {
      const on = armed === phaseKey;
      const btn = button(`${n}  ${PHASE_LABEL[phaseKey]}`, { kind: on ? "armed" : "secondary", cls: "btn-grow", disabled: !enabled || moving || held });
      btn.setAttribute("aria-pressed", String(on));
      btn.addEventListener("click", () => busy(btn, () => this.app.post("/api/e2/real/arm", { phase: phaseKey })));
      return btn;
    };
    clear(this.armRow).append(
      armBtn("start", "1", ready),
      armBtn("trajectory", "2", ready && (phase === "at_start" || armed === "trajectory")));
    if (armed && !moving) {
      const cancel = button("取消", { kind: "ghost", disabled: held });
      cancel.addEventListener("click", () => busy(cancel, () => this.app.post("/api/e2/real/disarm", {})));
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
      if (this.theory?.curves?.velocity?.theory) series.push({ label: "理论", values: data.values[0], style: "theory", unit: "mm/s" });
      series.push({ label: "实测", values: data.values[data.values.length - 1], style: "live", unit: "mm/s" });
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
