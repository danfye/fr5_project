// What every step of both experiments is built from: the frame of a step with its way on (StepView), the pane
// under the 3D view (Dock), the time slider (Timeline), the reading page with its questions (PrepareView).

import { h, icon, clear, Region, button, busy, chip, tabs, panelFrame, section, mathText, tex } from "./ui.js";
import { destroyCharts } from "./charts.js";

const DOCK_TWO_COLUMNS = 340;      // height in px from which the pane under the 3D view shows two columns

/** Path of a route of the experiment on show. */
export function route(app, path) {
  return `/api/${app.snapshot.experiment}${path}`;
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

  post(path, body = {}) {
    return this.app.post(route(this.app, path), body);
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
  watchDock(minWidth, onChange, minHeight = DOCK_TWO_COLUMNS) {
    const pane = this.app.dom.dock;
    const roomy = () => pane.clientWidth >= minWidth && pane.clientHeight >= minHeight;
    this.roomy = roomy();
    this.dockWatch = new ResizeObserver(() => requestAnimationFrame(() => {
      if (!this.app.isMounted(this) || roomy() === this.roomy) return;
      this.roomy = !this.roomy;
      onChange();
    }));
    this.dockWatch.observe(pane);
  }

  /** What `answer` brings; undefined when the view has gone or has asked for something newer since. */
  async latest(answer) {
    const turn = (this.turn || 0) + 1;
    this.turn = turn;
    const value = await answer;
    return turn === this.turn && this.app.isMounted(this) ? value : undefined;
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

/**
 * Play / scrub bar for the 3D pose; lives in the viewport foot. `times` may also be another quantity that grows
 * during the motion, in `unit`, with `rate` of it going by in a second.
 */
export class Timeline {
  constructor({ times, onChange, unit = "s", digits = 2, rate = 1, name = "时间轴" }) {
    this.times = times;
    this.digits = digits;
    this.rate = rate;
    this.onChange = onChange;
    this.index = 0;
    this.playing = false;
    const end = times[times.length - 1] || 0;
    this.playBtn = h("button.tl-play", { type: "button", "aria-label": "播放或暂停", on: { click: () => this.toggle() } }, icon("play", 16));
    this.range = h("input.tl-range", {
      type: "range", min: 0, max: Math.max(0, times.length - 1), step: 1, value: 0, "aria-label": name,
    });
    this.range.addEventListener("input", () => {
      this.pause();
      this.set(Number(this.range.value));
    });
    this.readout = h("span.tl-time", "");
    this.node = h("div.timeline", this.playBtn, this.range, h("span.tl-times", this.readout, ` / ${end.toFixed(digits)} ${unit}`));
    this.set(0, true);
  }

  /** `t`: the exact time asked for, when it lies between two poses. */
  set(index, silent, t) {
    this.index = Math.max(0, Math.min(this.times.length - 1, index));
    this.range.value = String(this.index);
    const pct = this.times.length > 1 ? (this.index / (this.times.length - 1)) * 100 : 0;
    this.range.style.setProperty("--pct", `${pct}%`);
    const time = t ?? this.times[this.index] ?? 0;
    this.readout.textContent = time.toFixed(this.digits);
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
    const t0 = performance.now() - ((this.times[this.index] - this.times[0]) / this.rate) * 1000;
    const tick = (now) => {
      if (!this.playing) return;
      const t = this.times[0] + ((now - t0) / 1000) * this.rate;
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

/**
 * Results as large readings: the name, the value with its unit, below it the verdict and the limit.
 * items: [{name, value, unit, note, passed}], `columns` of them in a row. With three in a row only a percent sign
 * has room beside the number.
 */
export function figures(items, columns = 3) {
  const beside = (unit) => unit === "%" || columns < 3;
  return h("div.figs", { style: { gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` } }, items.map(({ name, value, unit, note, passed }) => h("div.fig",
    { dataset: { state: passed === false ? "over" : "ok" } }, h("div.fig-name", name),
    h("div.fig-value", value, beside(unit) ? h("span.fig-unit", unit) : null), beside(unit) ? null : h("div.fig-unit", unit),
    note ? h("div.fig-note", verdict(passed), note) : null)));
}

/**
 * Step 1 of an experiment: the text to read and the questions, which are answered once. The experiment
 * adds what the 3D view and the pane below it show: setScene(), dockItems(), renderDock(key, body).
 */
export class PrepareBase extends StepView {
  mount() {
    this.app.layout("split");
    this.app.scene.clearTraces();
    this.setScene();
    this.choice = { ...(this.snap.prepare?.answers || {}) };

    this.f = this.frame();
    this.intro = new Region(h("div.prose"));
    this.quiz = new Region(h("div.quiz"));
    this.f.body.append(section(null, {}, this.intro.node), section("预习题", {}, this.quiz.node));

    this.watchDock(880, () => this.dock.setItems(this.dockItems()));
    const items = this.dockItems();
    this.dock = new Dock(this.app, this.prefix, items, items[0].key, (key, body) => this.renderDock(key, body));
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
    btn.addEventListener("click", () => busy(btn, () => this.post("/quiz", { answers: this.choice })));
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
