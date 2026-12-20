// Experiment 2 (kinematics), steps 1–6: 准备与概念, 选工况, 手算录入, 理论计算, 仿真, 实机.
// Every view only shows what the backend says; gating and judgements come from the snapshot.

import uPlot from "uplot";
import {
  h, icon, clear, Region, button, busy, banner, chip, passChip, field, parseNumber, segmented, tabs, table,
  num, vec, panelFrame, section, progressBar, kpi, mathText, measure, JOINTS, toast, isUserStop,
} from "./ui.js";
import { lineChart, destroyCharts, JOINT_COLORS, jointColor } from "./charts.js";
import { HoldButton } from "./hold.js";

// The compact layout of app.css (the 1366×768 class of screens).
const COMPACT_QUERY = "(max-width: 1600px), (max-height: 900px)";
// Decimals per quantity, the same in cards, readouts, legends and tables.
export const DIGITS = { position: 2, velocity: 2, acceleration: 1, angle: 3 };
/** The simulation limit, max‖Δ‖ against the theory peak (shown before the backend judges). */
const SIM_LIMIT_PCT = 0.1;
const QUANTITIES = [
  { key: "position", tab: "位置", digits: DIGITS.position },
  { key: "velocity", tab: "速度", digits: DIGITS.velocity },
  { key: "acceleration", tab: "加速度", digits: DIGITS.acceleration },
];

// ------------------------------------------------------------------ shared pieces
/** Why the next step is closed; with a target element it scrolls there and focuses it. */
export function lockLine(reason, getTarget) {
  if (!getTarget) return h("div.foot-lock", icon("lock", 13), h("span", reason));
  return h("button.foot-lock.is-link", {
    type: "button", title: "转到需要填写的地方",
    on: {
      click: () => {
        const el = typeof getTarget === "function" ? getTarget() : getTarget;
        if (!el) return;
        el.scrollIntoView({ block: "center", behavior: "smooth" });
        el.focus({ preventScroll: true });
      },
    },
  }, icon("lock", 13), h("span", reason), icon("chevronRight", 12));
}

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

  frame(desc, badge) {
    const step = this.stepInfo();
    const f = panelFrame({ kicker: `第 ${step.index} 步 · 共 ${(this.snap.steps || []).length || 8} 步`, title: step.title, desc, badge });
    clear(this.app.dom.panel).append(f.node);
    return f;
  }

  /**
   * The way to the next step with, while it is locked, the reason above it. When the view can
   * point at what is missing (lockTarget), the reason is a link that scrolls to and focuses it.
   * kind "secondary" puts reason and button in one row (the real-arm step, where hold is primary).
   */
  nextButton(label, stepKey, { kind = "primary", extra } = {}) {
    const target = (this.snap.steps || []).find((s) => s.key === stepKey);
    const locked = !target || target.state === "locked";
    const btn = button(label, {
      kind, iconName: "chevronRight", cls: kind === "primary" ? "btn-block btn-next" : "btn-next", disabled: locked || this.app.moving,
      title: locked ? target?.reason : undefined,
    });
    btn.addEventListener("click", () => busy(btn, () => this.app.goto(stepKey)));
    const reason = locked ? target?.reason : null;
    const lock = reason ? lockLine(reason, this.lockTarget(reason)) : null;
    if (kind !== "primary") return h("div.foot-row.next-row-inner", lock || h("span.foot-spacer"), btn);
    const main = extra ? h("div.foot-row", extra, btn) : btn;
    if (!lock) return main;
    const frag = document.createDocumentFragment();
    frag.append(lock, main);
    return frag;
  }

  /** Primary action of a step: disabled while the backend is busy with something else. */
  actionButton(label, busyLabel, { iconName = "play", kind = "primary", busyKey, working, onClick } = {}) {
    const busyNow = this.snap.busy || null;
    const mine = working || (busyKey && busyNow === busyKey);
    const btn = button(mine ? busyLabel : label, { kind, iconName, cls: "btn-block", disabled: mine || !!busyNow || this.app.moving });
    if (mine) btn.classList.add("is-working");
    if (onClick) btn.addEventListener("click", () => busy(btn, onClick));
    return btn;
  }

  /** Element a lock reason refers to (overridden by views that hold the missing input). */
  lockTarget() {
    return null;
  }

  mount() {}
  update() {}
  onStatus() {}
  onLive() {}
  onProgress() {}

  unmount() {
    destroyCharts(this.prefix);
    this.timeline?.destroy();
    this.timeline = null;
    this.app.scene.setFoot(null);
    this.app.scene.setCaption("");
  }
}

/** Tabbed chart/table dock under the 3D view. */
export class Dock {
  constructor(app, prefix, items, active, render, extra) {
    this.app = app;
    this.prefix = prefix;
    this.items = items;
    this.active = active;
    this.renderBody = render;
    this.extra = extra;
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
    this.head.append(tabs(this.items, this.active, (key) => this.setActive(key), { extra: this.extra?.() }));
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
  constructor({ times, onChange, label }) {
    this.times = times;
    this.onChange = onChange;
    this.index = 0;
    this.playing = false;
    const end = times[times.length - 1] || 0;
    this.playBtn = h("button.tl-play", { type: "button", title: "播放 / 暂停", on: { click: () => this.toggle() } }, icon("play", 16));
    this.range = h("input.tl-range", {
      type: "range", min: 0, max: Math.max(0, times.length - 1), step: 1, value: 0, "aria-label": "时间轴",
    });
    this.range.addEventListener("input", () => {
      this.pause();
      this.set(Number(this.range.value));
    });
    this.readout = h("span.tl-time", "");
    this.node = h("div.timeline", label ? h("span.tl-label", label) : null, this.playBtn, this.range, this.readout,
      h("span.tl-end", `/ ${end.toFixed(2)} s`));
    this.set(0, true);
  }

  set(index, silent) {
    this.index = Math.max(0, Math.min(this.times.length - 1, index));
    this.range.value = String(this.index);
    const pct = this.times.length > 1 ? (this.index / (this.times.length - 1)) * 100 : 0;
    this.range.style.setProperty("--pct", `${pct}%`);
    this.readout.textContent = `t = ${(this.times[this.index] || 0).toFixed(3)} s`;
    if (!silent) this.onChange(this.index, this.times[this.index]);
  }

  setTime(t) {
    let best = 0;
    for (let i = 0; i < this.times.length; i++) if (Math.abs(this.times[i] - t) < Math.abs(this.times[best] - t)) best = i;
    this.pause();
    this.set(best);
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

/** Wire a series' poses to the viewport timeline and the charts' time marker. */
/** Column label with a math symbol (dot accents need a font that places them, not the CJK UI font). */
function symLabel(symbol, unit) {
  return h("span", h("i.sym", symbol), ` (${unit})`);
}

function attachTimeline(view, series, { label, onTime } = {}) {
  view.timeline?.destroy();
  view.timeline = null;
  const poses = series?.poses;
  if (!poses?.time_s?.length || !poses.matrices?.length) {
    view.app.scene.setFoot(null);
    return;
  }
  view.timeline = new Timeline({
    times: poses.time_s,
    label,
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
    scene.setCaption("基坐标系 O₀x₀y₀z₀ · 关节轴线 J1–J6 · 给定点 J4");
    this.choice = { ...(this.snap.prepare?.answers || {}) };

    this.f = this.frame("阅读实验说明，在三维视图中旋转模型，认识基坐标系、各关节轴线和给定点 J4，然后完成预习题。");
    this.intro = new Region(h("div.prose"));
    this.quiz = new Region(h("div"));
    this.f.body.append(section("实验说明", { iconName: "book" }, this.intro.node), section("预习题", { iconName: "pencil", cls: "quiz-sec" }, this.quiz.node));

    // On a small screen the frame notes get their own tab so the joint table keeps all six rows.
    this.compactQuery = window.matchMedia(COMPACT_QUERY);
    this.onCompact = () => this.dock.setItems(this.dockItems());
    this.compactQuery.addEventListener("change", this.onCompact);
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "joints",
      (key, body) => (key === "frames" ? body.append(h("div.dock-formula", this.framesCard())) : this.renderJoints(body)));
  }

  dockItems() {
    return this.compactQuery.matches
      ? [{ key: "joints", label: "关节", icon: "axes" }, { key: "frames", label: "坐标系与给定点", icon: "book" }]
      : [{ key: "joints", label: "关节与坐标系", icon: "axes" }];
  }

  unmount() {
    this.compactQuery?.removeEventListener("change", this.onCompact);
    super.unmount();
  }

  framesCard() {
    return h("div.note-card",
      h("div.note-title", icon("axes", 16), "坐标系与给定点"),
      h("dl.kv",
        h("dt", "基坐标系"), h("dd", "O₀ 在底座安装面上，z₀ 竖直向上，与控制器一致"),
        h("dt", "关节中心"), h("dd", "关节轴线与连杆中心线的交点"),
        h("dt", "给定点 J4"), h("dd", "第 4 关节的关节中心，J1–J3 转动时它随之运动"),
        h("dt", "单位"), h("dd", "角度 °，长度 mm，时间 s")));
  }

  renderJoints(body) {
    const rows = [
      ["J1", "腰部", "整臂绕竖直轴回转"],
      ["J2", "肩部", "大臂绕水平轴俯仰"],
      ["J3", "肘部", "小臂相对大臂俯仰"],
      ["J4", "腕部 1", "腕部绕与 J2、J3 平行的轴俯仰"],
      ["J5", "腕部 2", "腕部绕与 J4 垂直的轴转动"],
      ["J6", "腕部 3（末端）", "法兰绕自身轴线转动"],
    ].map(([j, part, motion]) => [h("span.jname", h("span.jdot", { style: { background: JOINT_COLORS[JOINTS.indexOf(j)] } }), j), part, motion]);
    const tableNode = table(["关节", "部位", "运动"], rows, { cls: "dtable-wide dtable-compact", rowClass: (r, i) => (i === 3 ? "is-hl" : "") });
    if (this.compactQuery.matches) {
      body.append(h("div.dock-given", tableNode));
      return;
    }
    body.append(h("div.dock-split", h("div.dock-main", tableNode), h("div.dock-side", this.framesCard())));
  }

  update(snap) {
    const prep = snap.prepare || {};
    this.intro.render(prep.intro, (node) => {
      for (const p of prep.intro || []) node.append(h("p", mathText(p)));
    });
    this.quiz.render([prep.questions, prep.answers, prep.correct, this.app.moving], (node) => this.renderQuiz(node, prep));
    this.renderFoot(prep);
  }

  renderFoot(prep) {
    clear(this.f.foot);
    if (prep.answers) {
      this.f.foot.append(this.nextButton("下一步：选工况", "condition"));
      return;
    }
    const questions = prep.questions || [];
    const answered = questions.filter((q) => this.choice[q.key]).length;
    const ready = questions.length > 0 && answered === questions.length;
    const btn = button("提交答案", { kind: "primary", iconName: "check", cls: "btn-block", disabled: !ready || this.app.moving });
    btn.addEventListener("click", () => busy(btn, () => this.app.post("/api/e2/quiz", { answers: this.choice })));
    const firstOpen = () => {
      const q = questions.find((x) => !this.choice[x.key]);
      return q ? this.quiz.node.querySelector(`[data-q="${q.key}"] .option`) : null;
    };
    this.f.foot.append(ready ? h("div.foot-note", "提交后不能再改。")
      : lockLine(`已答 ${answered} / ${questions.length} 题 · 每题选一个答案后提交`, firstOpen), btn);
  }

  renderQuiz(node, prep) {
    const questions = prep.questions || [];
    const submitted = !!prep.answers;
    if (submitted) {
      const total = questions.length;
      node.append(banner(prep.correct === total ? "ok" : "info", `已提交：答对 ${prep.correct ?? "—"} / ${total} 题`,
        "可以继续回看说明和三维模型。"));
    }
    questions.forEach((q, qi) => {
      const list = h("div.options", { role: "radiogroup", "aria-label": q.text });
      for (const option of q.options) {
        const chosen = (submitted ? prep.answers[q.key] : this.choice[q.key]) === option.key;
        const opt = h("button.option", {
          type: "button", role: "radio", "aria-checked": String(chosen), disabled: submitted,
          class: chosen ? "is-on" : "",
          on: {
            click: () => {
              this.choice[q.key] = option.key;
              this.quiz.reset();
              this.update(this.snap);
            },
          },
        }, h("span.option-key", option.key.toUpperCase()), h("span.option-text", mathText(option.text)));
        list.append(opt);
      }
      node.append(h("div.question", { dataset: { q: q.key } }, h("div.question-text", h("span.question-num", `${qi + 1}`), h("span", mathText(q.text))), list));
    });
  }
}

// ================================================================== 2 选工况
export class ConditionView extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.app.scene.setCaption("");
    this.form = this.formFromSnapshot(this.snap.condition?.preset || this.snap.presets?.[0]?.key);
    this.f = this.frame("选择工况 A 或 B，可在建议范围内调整幅度、时长和起始位形。");
    this.formRegion = new Region(h("div"));
    this.result = new Region(h("div"));
    this.f.body.append(this.formRegion.node, this.result.node);
    this.charts = [];
    this.series = null;
    this.dock = new Dock(this.app, this.prefix, [{ key: "q", label: "关节转角 Δq(t)", icon: "chart" }], "q", (key, body) => this.renderChart(body));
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
      attachTimeline(this, this.series, { label: "预演" });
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
      empty: "确定工况后显示各关节相对起始位形的转角",
      legendExtra: s ? "相对起始位形；粗线为运动关节" : null,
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
    const c = snap.condition;
    const check = button("确定工况", { kind: c && !this.isDirty() ? "secondary" : "primary", iconName: "check", cls: "btn-grow", disabled: !!snap.busy || this.app.moving });
    check.addEventListener("click", () => this.submit(check));
    const reset = button("恢复默认", { kind: "ghost", iconName: "refresh", disabled: !!snap.busy || this.app.moving });
    reset.addEventListener("click", () => {
      const preset = presetFor(this.snap, this.form.preset);
      this.form = {
        preset: preset.key,
        amplitudes: preset.moving_joints.map((j) => String(Math.abs(preset.delta_deg[j]))),
        duration: String(preset.duration_s),
        start: preset.start_deg.map(String),
        openStart: this.form.openStart,
      };
      this.update(this.snap);
    });
    const row = h("div.foot-row", reset, check);
    this.f.foot.append(row);
    if (c?.ok && !this.isDirty()) this.f.foot.append(this.nextButton("下一步：手算录入", "handcalc"));
  }

  renderForm(node) {
    const snap = this.snap;
    const presets = snap.presets || [];
    const preset = presetFor(snap, this.form.preset);
    const ranges = snap.ranges || {};
    const [aLo, aHi] = ranges.amplitude_deg || [5, 30];
    const [dLo, dHi] = ranges.duration_s || [1.5, 6];
    const off = ranges.start_offset_deg ?? 20;
    // POST /api/e2/condition is refused while a job runs (正在…，完成后再改工况).
    const disabled = this.app.moving || !!snap.busy;

    const seg = segmented(presets.map((p) => ({ value: p.key, label: `工况 ${p.key}`, disabled })), this.form.preset, (key) => {
      if (key === this.form.preset) return;
      this.form = this.formFromSnapshot(key);
      this.update(this.snap);
    }, { size: "lg" });

    const fields = h("div.field-grid");
    (preset?.moving_joints || []).forEach((j, i) => {
      const sign = preset.delta_deg[j] > 0 ? "+" : "−";
      const value = parseNumber(this.form.amplitudes[i]);
      const { node: f } = field({
        label: `${JOINTS[j]} 幅度`, unit: "°", value: this.form.amplitudes[i],
        hint: `${aLo}–${aHi}°，方向 ${sign}`,
        invalid: !Number.isFinite(value) || value < aLo || value > aHi,
        onInput: (v) => {
          this.form.amplitudes[i] = v;
          this.softRefresh();
        },
      });
      fields.append(f);
    });
    const dur = parseNumber(this.form.duration);
    const { node: durField } = field({
      label: "时长", unit: "s", value: this.form.duration, hint: `${dLo}–${dHi} s`,
      invalid: !Number.isFinite(dur) || dur < dLo || dur > dHi,
      onInput: (v) => {
        this.form.duration = v;
        this.softRefresh();
      },
    });
    fields.append(durField);

    const startGrid = h("div.field-grid.field-grid-3");
    (preset?.start_deg || []).forEach((def, j) => {
      const value = parseNumber(this.form.start[j]);
      const { node: f } = field({
        label: JOINTS[j], unit: "°", value: this.form.start[j], compact: true,
        hint: `默认 ${num(def, 2)}`,
        invalid: !Number.isFinite(value) || Math.abs(value - def) > off,
        onInput: (v) => {
          this.form.start[j] = v;
          this.softRefresh();
        },
      });
      startGrid.append(f);
    });
    const details = h("details.disclosure", { open: this.form.openStart },
      h("summary", icon("chevronRight", 14, "disc-chev"), h("span", "起始位形"), h("span.disc-hint", `6 个关节角，各 ±${off}° 内`)),
      startGrid);
    details.addEventListener("toggle", () => {
      this.form.openStart = details.open;
    });

    if (snap.busy) node.append(banner("info", `正在${snap.busy}`, "完成后再改工况。"));
    node.append(
      section("工况", { iconName: "sliders" },
        seg,
        preset ? h("div.preset-card", h("div.preset-name", preset.name), h("div.preset-sum", preset.summary)) : null),
      section("参数", { iconName: "pencil" }, fields, details),
    );
    if (disabled) node.querySelectorAll("input,button").forEach((el) => (el.disabled = true));
  }

  /** Re-validate field styling without rebuilding inputs (keeps focus and caret). */
  softRefresh() {
    const ranges = this.snap.ranges || {};
    const preset = presetFor(this.snap, this.form.preset);
    const [aLo, aHi] = ranges.amplitude_deg || [5, 30];
    const [dLo, dHi] = ranges.duration_s || [1.5, 6];
    const off = ranges.start_offset_deg ?? 20;
    const fieldsEls = this.formRegion.node.querySelectorAll(".field");
    let k = 0;
    preset.moving_joints.forEach((j, i) => {
      const v = parseNumber(this.form.amplitudes[i]);
      fieldsEls[k++]?.classList.toggle("is-invalid", !Number.isFinite(v) || v < aLo || v > aHi);
    });
    const d = parseNumber(this.form.duration);
    fieldsEls[k++]?.classList.toggle("is-invalid", !Number.isFinite(d) || d < dLo || d > dHi);
    preset.start_deg.forEach((def, j) => {
      const v = parseNumber(this.form.start[j]);
      fieldsEls[k++]?.classList.toggle("is-invalid", !Number.isFinite(v) || Math.abs(v - def) > off);
    });
    this.formRegion.key = JSON.stringify([this.snap.presets, this.snap.ranges, this.form, this.app.moving, this.snap.busy]);
    this.result.render([this.snap.condition, this.isDirty()], (node) => this.renderResult(node));
    clear(this.f.foot);
    this.update(this.snap);
  }

  async submit(btn) {
    const v = this.values();
    const bad = [...v.amplitudes_deg, v.duration_s, ...v.start_deg].some((x) => !Number.isFinite(x));
    if (bad) {
      toast("warn", "请把每个参数填成数字。");
      return;
    }
    await busy(btn, () => this.app.post("/api/e2/condition", v));
  }

  /** Only what the student has to act on: 工况可用, or the checks that did not pass. */
  renderResult(node) {
    const c = this.snap.condition;
    if (!c) {
      node.append(section(null, {}, h("div.empty-line", icon("info", 16), "调整好参数后点「确定工况」。")));
      return;
    }
    if (this.isDirty()) {
      node.append(section(null, {}, banner("info", "参数已改动", "点「确定工况」后生效。")));
      return;
    }
    const list = h("ul.checklist");
    for (const check of c.checks || []) {
      if (check.ok) continue;
      list.append(h("li.ck", { dataset: { state: check.blocking ? "fail" : "hint" } },
        icon(check.blocking ? "warning" : "info", 16),
        h("div.ck-body", h("div.ck-name", check.name, check.blocking ? null : h("span.ck-tag", "提示")), h("div.ck-msg", check.message))));
    }
    if (c.collision && !c.collision.ok) {
      list.append(h("li.ck", { dataset: { state: "fail" } }, icon("warning", 16),
        h("div.ck-body", h("div.ck-name", "碰撞"), h("div.ck-msg", c.collision.message))));
    }
    node.append(section(null, {},
      c.ok ? banner("ok", "工况可用") : banner("warn", "工况不可用", "请按下列提示调整参数。"),
      list.childElementCount ? list : null));
  }
}

// ================================================================== 3 手算录入
export class HandcalcView extends StepView {
  mount() {
    this.app.layout("split");
    this.inputs = {};
    this.app.scene.clearTraces(["ghost"]);
    this.f = this.frame("在给定时刻 t_k，按表 4.2 的思路用基点法手算 J4 的位置、各关节的速度贡献与合成速度、切向与法向加速度。每项最多提交 3 次。");
    this.head = new Region(h("div"));
    this.items = new Region(h("div"));
    this.f.body.append(this.head.node, this.items.node);
    // On a small screen the formula card gets its own tab so the table keeps all six rows.
    this.compactQuery = window.matchMedia(COMPACT_QUERY);
    this.onCompact = () => this.dock.setItems(this.dockItems());
    this.compactQuery.addEventListener("change", this.onCompact);
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "given", (key, body) => {
      if (key === "given") this.renderGiven(body);
      else if (key === "formula") body.append(h("div.dock-formula", this.formulaCard()));
      else this.renderChart(body);
    }, () => (this.snap.handcalc ? h("span.muted.dock-extra-tk", "t", h("sub", "k"), ` = ${num(this.snap.handcalc.time_s, 3)} s`) : null));
    this.loadSeries();
  }

  dockItems() {
    const items = [{ key: "given", label: "已知量", icon: "table" }];
    if (this.compactQuery.matches) items.push({ key: "formula", label: "基点法公式", icon: "book" });
    items.push({ key: "q", label: "关节转角 Δq(t)", icon: "chart" });
    return items;
  }

  unmount() {
    this.compactQuery?.removeEventListener("change", this.onCompact);
    super.unmount();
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
    scene.setCaption(hc ? `t_k = ${num(hc.time_s, 3)} s 时的位形` : "");
    this.head.render([hc?.time_s, hc?.point, hc?.remaining, hc?.items?.length, hc?.unlocked], (node) => this.renderHead(node, hc));
    this.items.render([hc?.items, this.app.moving], (node) => this.renderItems(node, hc));
    this.renderFoot(hc);
    if (this.dock.active === "given") {
      const key = JSON.stringify([hc?.time_s, hc?.q_deg]);
      if (key !== this.givenKey) {
        this.givenKey = key;
        this.dock.refresh();
      }
    }
  }

  renderHead(node, hc) {
    if (!hc) {
      node.append(banner("info", "尚无题目", "请先在「选工况」中确定工况。"));
      return;
    }
    const total = hc.items.length;
    const done = total - (hc.remaining ?? 0);
    node.append(h("div.tk-card",
      h("div.tk-main",
        h("div.tk-label", "给定时刻"),
        h("div.tk-value", h("span", "t"), h("sub", "k"), h("span", ` = ${num(hc.time_s, 3)}`), h("span.tk-unit", "s")),
        h("div.tk-sub", h("span.nw", `给定点 ${hc.point || "J4"}`), " · ", h("span.nw", "已知量见下方表格"))),
      h("div.tk-progress",
        h("div.tk-count", h("strong", String(done)), ` / ${total}`),
        h("div.tk-count-label", "项已完成"),
        progressBar(total ? done / total : 0))));
    if (hc.unlocked) node.append(banner("ok", "手算已完成", "理论值已公开，可进入理论计算。"));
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
      const sec = section(`表 ${group.table}`, { iconName: "calc" });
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
    const names = item.size === 3 ? ["x", "y", "z"] : ["模"];
    const inputs = h(`div.hc-inputs.hc-n${item.size}`);
    names.forEach((n, i) => {
      const input = h("input.input.hc-input", {
        type: "text", inputmode: "decimal", value: this.inputs[item.key][i], disabled: locked,
        "aria-label": `${item.label} ${n}`, autocomplete: "off", spellcheck: "false",
      });
      input.addEventListener("input", () => {
        this.inputs[item.key][i] = input.value;
        this.renderFoot(this.snap.handcalc);
      });
      inputs.append(h("label.hc-cell", h("span.hc-axis", n), input));
    });
    const status = {
      passed: chip("ok", "合格", "check"),
      failed: chip("warn", "超差", "warning"),
      exhausted: chip("warn", "次数用完", "lock"),
      pending: chip("idle", "未提交"),
    }[state];
    const j = item.judgement;
    const meta = [h("span.hc-tries", `第 ${Math.min(item.tries, item.max_tries)} / ${item.max_tries} 次`)];
    if (j) meta.push(h("span.hc-judge", `误差 ${measure(j.value, j.unit)}（≤ ${measure(j.threshold, j.unit)}）`));
    return h("div.hc-item", { dataset: { state } },
      h("div.hc-head", h("span.hc-label", mathText(item.label)), h("span.hc-unit", item.unit), status),
      inputs,
      h("div.hc-meta", meta),
      item.answer ? h("div.hc-answer", h("span.hc-answer-k", "理论值"), h("span.mono", item.size === 3 ? vec(item.answer, 3) : num(item.answer[0], 3)), h("span.hc-unit", item.unit)) : null,
      j?.note && !item.passed ? h("div.hc-note", mathText(j.note)) : null);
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
    const values = this.pending(hc);
    const count = Object.keys(values).length;
    const btn = button(count ? `提交核对（${count} 项）` : "提交核对", { kind: "primary", iconName: "check", cls: "btn-block", disabled: !count || this.app.moving });
    btn.addEventListener("click", () => busy(btn, async () => {
      await this.app.post("/api/e2/handcalc", { values });
    }));
    // The reason is a link to the first input still open.
    const firstOpen = () => [...this.items.node.querySelectorAll("input.hc-input:not(:disabled)")].find((el) => !el.value.trim())
      || this.items.node.querySelector("input.hc-input:not(:disabled)");
    this.f.foot.append(lockLine(`还有 ${hc.remaining} 项未完成 · 只提交填满且改过的项`, firstOpen), btn);
  }

  renderGiven(body) {
    const hc = this.snap.handcalc;
    if (!hc) {
      body.append(h("div.chart-empty", mathText("确定工况后显示 t_k 时刻的已知量")));
      return;
    }
    const moving = movingJoints(this.snap);
    const rows = JOINTS.map((name, j) => [
      h("span.jname", h("span.jdot", { style: { background: jointColor(j, moving) } }), name),
      num(hc.q_deg[j], 3), num(hc.qd_deg_s[j], 3), num(hc.qdd_deg_s2[j], 3),
    ]);
    const tableNode = table(["关节", { label: symLabel("q", "°"), num: true }, { label: symLabel("q̇", "°/s"), num: true }, { label: symLabel("q̈", "°/s²"), num: true }], rows,
      { cls: "dtable-wide dtable-compact", rowClass: (r, i) => (moving.includes(i) ? "is-hl" : "") });
    if (this.compactQuery.matches) {
      body.append(h("div.dock-given", tableNode));
      return;
    }
    body.append(h("div.dock-split",
      h("div.dock-main",
        h("div.given-head", h("span", "t"), h("sub", "k"), ` = ${num(hc.time_s, 3)} s 时各关节的运动量`),
        tableNode),
      h("div.dock-side", this.formulaCard())));
  }

  /** Base-point formulas of guide §4.2; each expression stays on one line. */
  formulaCard() {
    const v = (base, ...subs) => [h("i", base), ...subs.map((x) => h("sub", x))];
    const dot = (sym, sub) => [h("span.mx", sym), sub ? h("sub", sub) : null];
    return h("div.note-card.formula-card",
      h("div.note-title", icon("book", 16), "基点法（指导书 §4.2）"),
      h("div.formula", ...v("v", "i"), " = ", ...dot("q̇", "i"), " ", ...v("e", "i"), " × (", ...v("p", "J4"), " − ", ...v("p", "Ji"), ")"),
      h("div.formula", h("i", "v"), " = Σ ", ...v("v", "i")),
      h("div.formula", ...v("a", "t,i"), " = ", ...dot("q̈", "i"), " ", ...v("e", "i"), " × ", ...v("r", "i")),
      h("div.formula", ...v("a", "n,i"), " = ", ...dot("q̇", "i"), h("sup", "2"), " ", ...v("e", "i"), " × (", ...v("e", "i"), " × ", ...v("r", "i"), ")"),
      h("p.note-text", "多关节同步转动时，",
        h("span.fx", h("i", "a"), " = ", h("b.mat", "J"), " ", h("span.mx", "q̈"), " + ", h("b.mat.has-dot", { "aria-label": "J̇" }, "J"), " ", h("span.mx", "q̇")),
        " 含关节间的耦合项，不等于各单关节项之和。角度换成弧度后再计算。"));
  }

  renderChart(body) {
    const s = this.series;
    const chart = lineChart(`${this.prefix}q`, body, {
      x: s?.time_s || [],
      series: jointSeries(s?.q_deg, movingJoints(this.snap)),
      yLabel: "关节转角 Δq (°)",
      unit: "°",
      sync: "e2",
      empty: "暂无关节曲线",
      legendExtra: "竖线为 t_k",
    });
    if (this.snap.handcalc) chart.setMarker(this.snap.handcalc.time_s);
  }
}

// ================================================================== 4 理论计算
export class TheoryView extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.f = this.frame("软件用基点法计算全过程 J4 的位置、速度和加速度，并给出指导书表 4.2-1～4.2-7。拖动时间轴，三维视图和曲线同步到该时刻。");
    this.body = new Region(h("div"));
    this.readout = h("div.readout");
    this.f.body.append(this.body.node);
    this.tableIndex = 0;
    this.charts = [];
    this.dock = new Dock(this.app, this.prefix, this.dockItems(), "velocity", (key, body) => this.renderDock(key, body));
    this.load();
  }

  dockItems() {
    const done = !!this.snap.theory?.done;
    return [
      ...QUANTITIES.map((q) => ({ key: q.key, label: q.tab, icon: "chart", disabled: !done })),
      { key: "joints", label: "关节", icon: "chart", disabled: !done },
      { key: "tables", label: "表 4.2", icon: "table", disabled: !done },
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
      attachTimeline(this, this.series, { label: "时刻", onTime: (t) => this.updateReadout(t) });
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
      this.f.foot.append(this.actionButton("运行理论计算", "正在计算…", {
        busyKey: "理论计算", onClick: () => this.app.post("/api/e2/theory", {}),
      }));
    }
  }

  renderBody(node) {
    const th = this.snap.theory;
    if (!th?.done) {
      node.append(section("计算", { iconName: "calc" },
        h("p.muted", "以本工况的 8 ms 关节轨迹为输入，逐点计算 J4 的位置、各关节的速度贡献、切向与法向加速度及其合成。点下方「运行理论计算」开始。")));
      return;
    }
    const p = th.peaks || {};
    node.append(
      section("峰值", { iconName: "gauge" },
        h("div.kpi-row",
          kpi("位移 |Δr|", num(p.position_mm, DIGITS.position), "mm"),
          kpi("速度 |v|", num(p.speed_mm_s, DIGITS.velocity), "mm/s"),
          kpi("加速度 |a|", num(p.accel_mm_s2, DIGITS.acceleration), "mm/s²"))),
      section("当前时刻", { iconName: "clock", hint: "拖动三维视图下方的时间轴" }, this.readout),
      section("指导书表格", { iconName: "table" }, this.tableList(th.tables || [])),
    );
  }

  tableList(tables) {
    const list = h("div.link-list");
    tables.forEach((t, i) => {
      list.append(h("button.link-row", {
        type: "button",
        on: {
          click: () => {
            this.tableIndex = i;
            this.dock.setActive("tables");
          },
        },
      }, icon("table", 15), h("span.link-title", mathText(t.title)), icon("chevronRight", 14, "link-chev")));
    });
    return list;
  }

  updateReadout(t) {
    const s = this.series;
    clear(this.readout);
    if (!s) return;
    const i = nearestIndex(s.time_s, t);
    const c = s.curves || {};
    const q = s.q_deg?.[i];
    this.readout.append(
      h("div.readout-t", h("span", "t = "), h("strong", num(s.time_s[i], 3)), h("span", " s")),
      h("dl.readout-grid",
        h("dt", "|Δr|"), h("dd", num(c.position?.theory?.[i], DIGITS.position), h("span.u", "mm")),
        h("dt", "|v|"), h("dd", num(c.velocity?.theory?.[i], DIGITS.velocity), h("span.u", "mm/s")),
        h("dt", "|a|"), h("dd", num(c.acceleration?.theory?.[i], DIGITS.acceleration), h("span.u", "mm/s²")),
        ...(movingJoints(this.snap).flatMap((j) => [h("dt", "q", h("sub", String(j + 1))), h("dd", num(q?.[j], DIGITS.angle), h("span.u", "°"))]))));
  }

  renderDock(key, body) {
    const s = this.series;
    this.charts = [];
    if (!s && key !== "tables") {
      body.append(h("div.chart-empty", "运行理论计算后显示曲线"));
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
      chart = lineChart(`${this.prefix}${key}`, body, {
        x: s.time_s,
        series: [{ label: "理论（基点法）", values: curve?.theory, style: "theory", unit: curve?.unit }],
        yLabel: curveLabel(curve, q.tab), unit: curve?.unit, digits: q.digits, sync: "e2",
        onPick: (t) => this.timeline?.setTime(t),
      });
    }
    this.charts = [chart];
    if (this.markerTime != null) chart.setMarker(this.markerTime);
  }

  renderTables(body) {
    const tables = this.snap.theory?.tables || [];
    if (!tables.length) {
      body.append(h("div.chart-empty", "暂无表格"));
      return;
    }
    const t = tables[Math.min(this.tableIndex, tables.length - 1)];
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
      h("div.tbl-top", nav, h("div.tbl-title", mathText(t.title))),
      h("div.tbl-scroll", table(t.columns.map(mathText), t.rows.map((r) => r.map((c) => (typeof c === "string" ? mathText(c) : c))), { cls: "dtable-wide" })),
      t.notes?.length ? h("div.tbl-notes", t.notes.map((n) => h("p", mathText(n)))) : null));
  }
}

// ================================================================== 5 仿真
export class SimulationView extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.f = this.frame(`按同一关节运动驱动机械臂三维模型，计算 J4 的运动量并播放动画。仿真与理论相差不超过 ${measure(SIM_LIMIT_PCT, "%")} 才算通过。`);
    this.body = new Region(h("div"));
    this.f.body.append(this.body.node);
    this.charts = [];
    this.dock = new Dock(this.app, this.prefix, QUANTITIES.map((q) => ({ key: q.key, label: q.tab, icon: "chart" })), "velocity",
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
    attachTimeline(this, simulation || theory, { label: simulation ? "动画" : "时刻" });
    this.dock.refresh();
  }

  update(snap) {
    if (snap.simulation?.state !== this.loadedState) this.load();
    this.body.render([snap.simulation, this.app.moving], (node) => this.renderBody(node));
    clear(this.f.foot);
    const sim = snap.simulation || { state: "idle" };
    const start = () => this.app.post("/api/e2/simulation", {});
    if (sim.state === "done") {
      const rerun = button("重新仿真", { kind: "secondary", iconName: "refresh", disabled: !!snap.busy || this.app.moving });
      rerun.addEventListener("click", () => busy(rerun, start));
      this.f.foot.append(this.nextButton("下一步：实机", "real", { extra: rerun }));
    } else {
      this.f.foot.append(this.actionButton(sim.state === "failed" ? "重新仿真" : "开始仿真", "仿真中…", {
        iconName: sim.state === "failed" ? "refresh" : "play", busyKey: "仿真", working: sim.state === "running", onClick: start,
      }));
    }
  }

  onProgress(p) {
    if (p.task !== "simulation" || !this.progress) return;
    const sim = this.snap.simulation || {};
    clear(this.progress).append(progressBar(p.fraction, { label: `${Math.round((p.fraction || 0) * 100)}%` }),
      h("div.progress-msg", p.message || sim.message || ""));
  }

  renderBody(node) {
    const sim = this.snap.simulation || { state: "idle" };
    const preview = sim.preview === true;
    const stateText = { idle: "未开始", running: "运行中", done: "已完成", failed: "失败" }[sim.state] || sim.state;
    const stateChip = {
      idle: chip("idle", stateText), running: chip("info", stateText, "refresh"), done: chip("ok", stateText, "check"), failed: chip("warn", stateText, "warning"),
    }[sim.state] || chip("idle", stateText);

    this.progress = h("div.progress-wrap");
    if (sim.state === "running" || sim.state === "done") {
      const f = sim.state === "done" ? 1 : sim.progress || 0;
      this.progress.append(progressBar(f, { label: `${Math.round(f * 100)}%` }),
        preview ? null : h("div.progress-msg", sim.state === "done" ? `用时 ${num(sim.elapsed_s, 1)} s` : sim.message || ""));
    } else if (sim.state === "failed") {
      this.progress.append(banner("warn", "仿真失败", sim.message || "请再试一次；仍失败时请告诉老师。"));
    }

    node.append(section("仿真", { iconName: "sim", aside: stateChip },
      preview ? banner("warn", "仿真暂不可用，下面是理论预览，不参与判定。") : null,
      sim.state === "idle" ? h("p.muted", "点下方「开始仿真」开始计算。") : this.progress));

    const judgements = sim.judgements || [];
    if (judgements.length) {
      const rows = judgements.map((j) => h("div.judge-row",
        h("span.judge-label", mathText(j.label)),
        h("span.judge-val", measure(j.value, j.unit)),
        h("span.judge-th", `≤ ${measure(j.threshold, j.unit)}`),
        passChip(j.passed)));
      node.append(section("仿真对理论", { iconName: "compare", hint: "max‖Δ‖ / 理论峰值" }, h("div.judge-list", rows)));
    } else if (sim.state !== "failed") {
      // Before the solve finishes: show what will be judged and against which reference.
      const peaks = this.snap.theory?.peaks || {};
      const refs = [
        ["仿真位置", peaks.position_mm, "mm", DIGITS.position],
        ["仿真速度", peaks.speed_mm_s, "mm/s", DIGITS.velocity],
        ["仿真加速度", peaks.accel_mm_s2, "mm/s²", DIGITS.acceleration],
      ];
      const waiting = sim.state === "running" ? "计算中" : "待仿真";
      const rows = refs.map(([label, peak, unit, digits]) => h("div.judge-row.is-pending",
        h("span.judge-label", label),
        h("span.judge-val", Number.isFinite(peak) ? `峰值 ${num(peak, digits)} ${unit}` : "—"),
        h("span.judge-th", `≤ ${measure(SIM_LIMIT_PCT, "%")}`),
        chip("idle", waiting)));
      node.append(section("仿真对理论", { iconName: "compare", hint: "max‖Δ‖ / 理论峰值" },
        h("div.judge-list", rows),
        h("p.note-text.judge-note", `仿真完成后逐量给出最大偏差占理论峰值的比例，三项都不超过 ${measure(SIM_LIMIT_PCT, "%")} 即判为通过。`)));
    }
    if (sim.collision && !sim.collision.ok) {
      node.append(section("碰撞", { iconName: "cube" },
        h("div.ck-inline", { dataset: { state: "fail" } }, icon("warning", 16), sim.collision.message)));
    }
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
    const series = [{ label: "理论（基点法）", values: (curve || theory.curves?.[key])?.theory, style: "theory", unit: curve?.unit }];
    if (sim && curve?.simulation) series.push({ label: "仿真", values: curve.simulation, style: "simulation", unit: curve.unit });
    const chart = lineChart(`${this.prefix}${key}`, body, {
      x: (sim || theory).time_s, series, yLabel: curveLabel(curve, q.tab), unit: curve?.unit, digits: q.digits, sync: "e2",
      legendExtra: sim ? null : "仿真完成后叠加仿真曲线",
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
  return !!(real.available && real.connected && !real.needs_enable && !real.needs_auto && !(real.reasons || []).length);
}
const PHASE_TEXT = {
  idle: "待命", moving_to_start: "正在移到起点", at_start: "已在起点", running: "正在执行轨迹", stopping: "正在停止",
};

/** Run result: amber 中断 when the student let go (or the window lost focus), red for a fault-caused stop. */
function outcomeChip(r) {
  if (r.outcome === "completed") return chip("ok", "完成", "check");
  if (r.outcome === "interrupted" && isUserStop(r.reason)) return chip("warn", "中断", "pause");
  return chip("error", r.outcome === "interrupted" ? "停止" : "失败", "error");
}

export class RealView extends StepView {
  mount() {
    this.app.layout("split");
    const scene = this.app.scene;
    scene.clearTraces();
    scene.setFoot(null);
    scene.setActiveJoints(movingJoints(this.snap));
    scene.setCaption("实机位形（实时）");
    this.f = this.frame("准备实机后，按住「运行」先把机械臂移到起点，再执行轨迹。机械臂只在按住时运动，松开即减速停止。");
    this.prep = new Region(h("div"));
    this.runs = new Region(h("div"));
    this.f.body.append(this.prep.node, this.rulesSection(), this.runs.node);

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
      { key: "speed", label: "J4 速度（实时）", icon: "chart" },
      { key: "joints", label: "关节转角（实时）", icon: "chart" },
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
   * the two actions, a state line, the hold-to-run button, the e-stop note and the way on.
   */
  buildRunFoot() {
    this.armRow = h("div.arm-row");
    this.runHelp = h("div.run-help", { role: "status", "aria-live": "polite" });
    this.nextRow = h("div.next-row");
    this.f.foot.classList.add("run-foot");
    this.f.foot.append(this.armRow, this.runHelp, this.hold.node,
      h("div.estop-note", icon("warning", 13), "急停始终有效 · 运动时人员不得进入工作范围"),
      this.nextRow);
  }

  rulesSection() {
    return section("操作要点", { iconName: "info", cls: "rules-sec" },
      h("ol.rules",
        h("li", h("strong", "① 移到起点"), "：上膛后按住「运行」，机械臂以关节运动移到工况起点；松开即停，再按住从停下处继续。"),
        h("li", h("strong", "② 执行轨迹"), "：到达起点后上膛，按住「运行」执行轨迹；中途松开会减速停止，须重新移到起点。"),
        h("li", "上膛后需要一次新的按下才开始运动；运行结束后按钮保持按下也不会再动。"),
        h("li", "软件不会自动使能或切换模式；需要时由你点击按钮执行。")));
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
      node.append(section("实机准备", { iconName: "link" },
        banner("info", "本机没有连接实机", "可以继续完成理论与仿真，实测数据由教师提供。")));
      return;
    }
    const preflight = real.preflight || [];
    const reasons = real.reasons || [];
    const checks = [real.connected && !preflight.length, real.connected && !real.needs_enable, real.connected && !real.needs_auto];
    const passed = checks.filter(Boolean).length;
    const ready = realReady(real) && !preflight.length;
    const prepare = button(real.connected ? "重新预检" : "准备实机", {
      kind: real.connected ? (ready ? "ghost" : "secondary") : "primary", iconName: real.connected ? "refresh" : "link",
      size: ready ? "sm" : undefined, disabled: this.app.moving,
    });
    prepare.addEventListener("click", () => busy(prepare, () => this.app.post("/api/e2/real/prepare", {})));

    if (ready) {
      // Everything passed: one line, so the run controls keep the room.
      node.append(h("section.psec.prep-line",
        h("span.prep-ok", icon("check", 16)), h("span.prep-title", "实机准备"), chip("ok", `就绪 · ${passed}/3`),
        h("span.prep-detail", "已连接 · 已使能 · 自动模式"), prepare));
      return;
    }

    const parts = [];
    if (!real.connected) {
      parts.push(banner("info", "实机未连接",
        "点「准备实机」连接，需要时再使能。离开本步或修改工况后要重新连接。"));
    }
    const items = [];
    const row = (ok, label, detail) => h("li.ck", { dataset: { state: ok ? "ok" : "fail" } }, icon(ok ? "check" : "warning", 16),
      h("div.ck-body", h("div.ck-name", label), detail ? h("div.ck-msg", detail) : null));
    if (real.connected) {
      items.push(row(!preflight.length, "连接", preflight.length ? "已连接，预检有问题" : "已连接，预检完成"));
      for (const reason of preflight) items.push(row(false, "预检", reason));
      items.push(row(!real.needs_enable, "使能", real.needs_enable ? "未使能" : "已使能"));
      items.push(row(!real.needs_auto, "自动模式", real.needs_auto ? "当前为手动模式" : "已切到自动"));
    }
    // With the step open these are the arming blockers (red status items: stale 20004, e-stop …).
    for (const reason of reasons) items.push(row(false, real.available ? "暂不能上膛" : reason, real.available ? reason : null));
    if (items.length) parts.push(h("ul.checklist", items));
    const buttons = h("div.btn-row", prepare);
    if (real.connected && (real.needs_enable || real.needs_auto)) {
      const enable = button("使能并切到自动", { kind: "primary", iconName: "play", disabled: this.app.moving });
      enable.addEventListener("click", () => busy(enable, () => this.app.post("/api/e2/real/enable", {})));
      buttons.append(enable);
    }
    parts.push(buttons);
    node.append(section("实机准备", { iconName: "link", aside: chip("warn", `未就绪 · ${passed}/3`) }, ...parts));
  }

  renderRun(real) {
    const ready = realReady(real);
    const phase = real.phase || "idle";
    const moving = this.app.moving;
    const armed = real.armed;
    const held = this.hold.held;

    const armBtn = (phaseKey, n, label, enabled) => {
      const on = armed === phaseKey;
      const btn = h(`button.btn.btn-grow.arm-btn.btn-${on ? "armed" : "secondary"}`, {
        type: "button", disabled: !enabled || moving || held, "aria-pressed": String(on),
      }, h("span.arm-num", n), h("span", label), on ? h("span.arm-tag", "已上膛") : null);
      btn.addEventListener("click", () => busy(btn, () => this.app.post("/api/e2/real/arm", { phase: phaseKey })));
      return btn;
    };
    clear(this.armRow).append(
      armBtn("start", "1", "移到起点", ready),
      armBtn("trajectory", "2", "执行轨迹", ready && (phase === "at_start" || armed === "trajectory")));

    // One state line between the actions and the hold button: where the arm is and what to do next.
    let text;
    let level = "idle";
    if (!ready) {
      text = !real.available ? "本步尚未开放" : real.connected ? "实机未就绪：先处理上面「实机准备」中的项" : "实机未连接：先点上面的「准备实机」";
      level = "lock";
    } else if (held) {
      text = armed ? "运动中 · 松开即减速停止" : "本段已结束 · 可以松开按钮";
      level = armed ? "motion" : "idle";
    } else if (armed) {
      text = `已上膛「${armed === "start" ? "移到起点" : "执行轨迹"}」· 按住下面的按钮运行`;
      level = "armed";
    } else if (phase === "at_start") {
      text = "点 ② 上膛，再按住下面的按钮执行轨迹";
    } else {
      text = "点 ① 上膛，再按住下面的按钮移到起点";
    }
    clear(this.runHelp).append(
      h("span.run-phase", { dataset: { phase } }, PHASE_TEXT[phase] || phase),
      h("span.run-text", { dataset: { level } }, text));
    if (armed && !moving) {
      const cancel = button("取消上膛", { kind: "ghost", size: "sm", iconName: "close", disabled: held });
      cancel.addEventListener("click", () => busy(cancel, () => this.app.post("/api/e2/real/disarm", {})));
      this.runHelp.append(cancel);
    }

    const sub = !ready ? "实机未就绪" : armed === "start" ? "移到起点 · 松开即停" : armed === "trajectory" ? "执行轨迹 · 松开即减速停止" : "未上膛";
    this.hold.setArmed(!!armed && ready, sub);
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
    if (!runs.length) {
      node.append(section("运行记录", { iconName: "log" }, h("div.empty-line", icon("info", 16), "还没有运行。")));
      return;
    }
    const rows = runs.map((r) => [String(r.index), outcomeChip(r), num(r.duration_s, 2), r.lag_ms == null ? "—" : num(r.lag_ms, 0), h("span.cell-wrap", r.reason || "—")]);
    node.append(section("运行记录", { iconName: "log", hint: `${runs.filter((r) => r.outcome === "completed").length} 次完整` },
      table(["次", "结果", { label: "时长 s", num: true }, { label: "滞后 ms", num: true }, "说明"], rows, { cls: "dtable-runs" })));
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
      if (this.theory?.curves?.velocity?.theory) series.push({ label: "理论（基点法）", values: data.values[0], style: "theory", unit: "mm/s" });
      series.push({ label: "实测", values: data.values[data.values.length - 1], style: "live", unit: "mm/s" });
      this.chart = lineChart(`${this.prefix}speed`, body, {
        x: data.x, series, yLabel: "J4 速度 |v| (mm/s)", unit: "mm/s", digits: DIGITS.velocity,
        legendExtra: live.t.length ? `${live.t.length} 个采样` : "按住运行后实时追加",
      });
    } else {
      const data = this.chartData("joints");
      this.chart = lineChart(`${this.prefix}joints`, body, {
        x: data?.x || [], series: data ? JOINTS.map((name, j) => ({
          label: name, values: data.values[j], style: "theory", color: jointColor(j, movingJoints(this.snap)), dash: null,
          width: movingJoints(this.snap).includes(j) ? 2.2 : 1.2, unit: "°",
        })) : [],
        yLabel: "关节转角 Δq (°)", unit: "°", empty: "按住运行后实时追加",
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
