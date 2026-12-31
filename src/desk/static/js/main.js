// Application shell: header with the choice of the experiment, the help menu and the steps, arm status bar,
// 3D view, step routing, the dialogs, session log, WS wiring, test hooks.

import * as link from "./link.js";
import { Link, sent, hasToken } from "./link.js";
import { h, icon, mark, clear, toast, modal, busy, button, isUserStop } from "./ui.js";
import { StatusBar } from "./statusbar.js";
import { Steps } from "./steps.js";
import { Layout } from "./layout.js";
import { Scene3D } from "./scene.js";
import { chartIds, chartSeries } from "./charts.js";
import { route } from "./step_view.js";
import { KINEMATICS_VIEWS } from "./exp_kinematics.js";
import { STATICS_VIEWS } from "./exp_statics.js";
import { DYNAMICS_VIEWS } from "./exp_dynamics.js";
import { CompareView } from "./compare.js";
import { ReportView } from "./report.js";
import { MaintenanceView } from "./maintenance.js";

const VIEWS = {
  e1: { ...STATICS_VIEWS, report: ReportView },
  e2: { ...KINEMATICS_VIEWS, compare: CompareView, report: ReportView },
  e3: { ...DYNAMICS_VIEWS, report: ReportView },
};
const ARM_STEPS = ["calibration", "real"];
/** Which plate is on the arm, how it sits there and where the sand box stands, as a snapshot and the scene give it. */
const placement = (plate) => JSON.stringify([plate?.kind, plate?.psi0_deg, plate?.thickness_mm, plate?.box?.start_mm, plate?.box?.push_deg]);

// Test hooks (contract §10).
const hooks = {
  ready: false,
  snapshot: null,
  steps: () => app?.steps?.states() || [],
  sceneMeshCount: () => app?.scene?.meshCount || 0,
  webgl: false,
  chartSeries,
  chartIds,
  sent,
  token: hasToken(),
};
window.fr5desk = hooks;

class App {
  constructor() {
    const $ = (id) => document.getElementById(id);
    this.dom = {
      app: $("app"), hdr: $("hdr"), maint: $("maint-bar"), resume: $("resume-bar"), status: $("statusbar"), workspace: $("workspace"),
      center: $("center"), viewport: $("viewport"), dock: $("dock"), page: $("page"),
      panel: $("panel"), boot: $("boot"),
    };
    this.dom.mnav = h("nav.mnav", { "aria-label": "维护页面" });
    this.dom.workspace.insertBefore(this.dom.mnav, this.dom.center);
    this.snapshot = null;
    this.view = null;
    this.viewKey = null;
    this.moving = false;
    this.control = false;
    this.readOnly = false;
    this.live = { t: [], speed: [], q: [], j4: [] };
    this.seriesCache = new Map();
    this.handcalcInputs = {};       // per session and condition
    this.menuOpen = null;           // "experiment" or "help"
    this.resumeClosed = false;

    this.statusbar = new StatusBar(this.dom.status);
    this.dom.steps = h("nav.steps", { "aria-label": "实验步骤" });
    this.steps = new Steps(this.dom.steps, {
      onSelect: (key) => this.goto(key).catch((e) => toast("warn", e.message)),
      onLocked: (reason) => toast("info", reason),
    });
    this.scene = new Scene3D(this.dom.viewport);
    this.dividers = new Layout(this.dom.workspace, this.dom.panel, this.dom.center);
    hooks.webgl = this.scene.webgl;
    this.dom.menus = h("div.hdr-menus");
    this.dom.hdr.append(
      h("div.hdr-line", h("div.hdr-brand", mark(26), h("div.hdr-name", "机械臂理论力学实验平台")), this.dom.exp = h("div.hdr-exp"),
        h("div.hdr-spacer"), this.dom.demo = h("span.link-flag", { hidden: true }, "演示数据"), this.statusbar.flag, this.dom.menus),
      this.dom.steps);
    this.renderHeader();
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".menu-wrap")) this.closeMenu();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") this.closeMenu();
    });
    document.addEventListener("visibilitychange", () => this.reportStopCall());
  }

  // ------------------------------------------------------------------ boot
  async boot() {
    const [state, scene] = await Promise.allSettled([link.get("/api/state"), link.get("/api/scene"), this.dividers.load()]);
    if (state.status !== "fulfilled") {
      this.bootError(state.reason?.message || "无法读取状态");
      return;
    }
    this.applySnapshot(state.value);
    this.dom.boot.classList.add("is-done");
    setTimeout(() => this.dom.boot.remove(), 300);

    if (scene.status === "fulfilled") {
      this.placed = placement(scene.value.plate);
      try {
        await this.scene.load(scene.value);
      } catch (error) {
        console.error(error);
      }
    }
    // Views mounted before the meshes existed re-apply their pose and traces.
    if (this.view) this.remountView();
    hooks.ready = true;
    document.documentElement.dataset.ready = "true";

    this.ws = new Link({
      open: () => this.statusbar.setLink({ connected: true, control: this.control, rejected: false }),
      control: (control) => {
        this.control = control;
        this.readOnly = !control;
        this.dom.app.toggleAttribute("data-readonly", !control);
        this.statusbar.setLink({ connected: true, control, rejected: this.ws.rejected });
        if (this.snapshot) this.applySnapshot(this.snapshot);
        // A new connection may be to a restarted backend whose revision count starts again;
        // the state message that follows hello is the current snapshot either way.
        this.revisionFloor = null;
        this.stopCall = null;       // and it does not know what this page shows
      },
      // The link comes back as a viewer: `control` renders the page read-only, the header says why.
      rejected: () => (this.readOnly = true),
      close: ({ rejected }) => {
        this.statusbar.setLink({ connected: false, control: false, rejected });
      },
      message: (type, payload) => this.onMessage(type, payload),
    });
    this.ws.start();
  }

  bootError(text) {
    const boot = this.dom.boot;
    clear(boot).append(
      h("img", { src: "/static/assets/icon.svg", width: 48, height: 48, alt: "" }),
      h("div.boot-name", "机械臂理论力学实验平台"),
      h("div.boot-sub.is-error", text),
      button("重试", { kind: "primary", onClick: () => location.reload() }));
  }

  // ------------------------------------------------------------------ messages from WS
  onMessage(type, payload) {
    switch (type) {
      case "state":
        this.applySnapshot(payload);
        break;
      case "status":
        this.applyStatus(payload);
        break;
      case "live":
        this.appendLive(payload);
        break;
      case "progress":
        if (this.snapshot?.simulation && payload.task === "simulation") {
          this.snapshot.simulation.progress = payload.fraction;
          this.snapshot.simulation.message = payload.message;
        }
        this.view?.onProgress(payload);
        break;
      case "toast":
        toast(payload.level || "info", payload.text || "");
        break;
      case "stopped": {
        const user = isUserStop(payload.reason);
        toast(user ? "warn" : "error", payload.reason || "", { title: user ? "运动已中断" : "机械臂已停止" });
        break;
      }
      default:
        break;
    }
  }

  applyStatus(status) {
    if (!this.snapshot) return;
    this.snapshot.status = status;
    this.renderStatus();
    const moving = !!status.moving;
    if (moving !== this.moving) {
      this.moving = moving;
      this.dom.app.toggleAttribute("data-moving", moving);
      this.renderSteps();
      this.renderHeader();
      this.view?.update(this.snapshot);
    }
    this.view?.onStatus(status);
  }

  appendLive(batch) {
    const n = (batch.t || []).length;
    // Each motion's live time starts again at 0: a batch that goes back in time begins a new
    // motion (move to start, then the trajectory), so the curves restart with it.
    const last = this.live.t.length ? this.live.t[this.live.t.length - 1] : null;
    if (n && last !== null && batch.t[0] + 1e-6 < last) this.resetLive();
    for (let i = 0; i < n; i++) {
      this.live.t.push(batch.t[i]);
      if (batch.speed_mm_s) this.live.speed.push(batch.speed_mm_s[i]);
      if (batch.q_deg) this.live.q.push(batch.q_deg[i]);
      if (batch.j4_cad) this.live.j4.push(batch.j4_cad[i]);
    }
    const cap = 6000;
    if (this.live.t.length > cap) for (const key of Object.keys(this.live)) this.live[key].splice(0, this.live[key].length - cap);
    this.view?.onLive(batch);
  }

  resetLive() {
    for (const key of Object.keys(this.live)) this.live[key].length = 0;
  }

  // ------------------------------------------------------------------ snapshot
  applySnapshot(snap) {
    if (!snap || !snap.steps) return;
    // HTTP replies and WS pushes can cross: never go back to an older snapshot (backend `revision`).
    const rev = typeof snap.revision === "number" ? snap.revision : null;
    if (rev !== null && this.revisionFloor != null && rev < this.revisionFloor) return;
    if (rev !== null) this.revisionFloor = rev;
    // Started over on the first step, where the page stays the same: what was chosen on it must go.
    if (this.snapshot?.session && !snap.session && snap.experiment === this.snapshot.experiment) {
      this.viewKey = null;
      this.resetLive();
    }
    this.snapshot = snap;
    hooks.snapshot = snap;
    this.moving = !!snap.status?.moving;
    this.dom.app.toggleAttribute("data-moving", this.moving);
    this.renderStatus();
    this.renderHeader();
    this.renderMaintenanceBar();
    this.renderResumeBar();
    this.renderSteps();
    this.dom.demo.hidden = !snap.app.demo;
    const c = snap.condition;
    this.scene.setExperiment(snap.experiment);
    this.scene.setEnvelope(c && Array.isArray(c.start_deg) && Array.isArray(c.end_deg) ? [c.start_deg, c.end_deg] : []);
    this.placePlate(snap.plate);
    this.route();
  }

  /** Another experiment with another plate, or the teacher calibrated the sensor or moved the sand box. */
  async placePlate(plate) {
    if (!this.placed || placement(plate) === this.placed) return;
    const wanted = this.placed = placement(plate);
    try {
      const scene = await link.get("/api/scene");
      if (this.placed !== wanted) return;         // it has changed again meanwhile
      this.scene.placePlate(scene);
    } catch (error) {
      this.placed = "unknown";                    // the next snapshot tries again
      console.error(error);
      return;
    }
    // A step mounted before drew nothing on the plate that was not there yet.
    this.view?.onPlate?.();
  }

  renderStatus() {
    const snap = this.snapshot;
    this.renderStop(snap.status?.stop);
    const atArm = snap.maintenance ? !!snap.procedure || !!snap.real?.connected : ARM_STEPS.includes(snap.current_step);
    this.statusbar.render(snap.status, { real: atArm });
  }

  /**
   * A stop the controller's data have not confirmed within 1 s (status.stop): the whole page asks for
   * the emergency stop, and tells the backend once that is on the screen (else the window itself asks).
   * While the data show the arm standing it only says that this is being checked, and lets a teacher
   * end the check when it takes long, or asks for the emergency stop (and tells the backend) when no
   * stop command got through.
   */
  renderStop(stop) {
    const kind = !stop ? null : stop.alert ? "alert" : "checking";
    if (kind !== this.stopKind) {
      this.stopKind = kind;
      this.stopNode?.remove();
      this.stopNode = this.stopConfirm = this.stopAsk = this.stopEstop = null;
      if (kind === "checking") {
        this.stopAsk = h("div.stop-ask", ...this.stopQuestion("机械臂不动时，请老师点下面的按钮。"));
        this.stopEstop = h("div.stop-note", { hidden: true }, "没能发出停止指令，请按下急停按钮。");
        this.stopNode = h("div.stop-check", { role: "status" }, h("div", "正在确认机械臂已停住…"), this.stopEstop, this.stopAsk);
      } else if (kind === "alert") {
        this.stopNode = h("div.stop-alert", { role: "alertdialog", "aria-label": "机械臂没有停下" },
          h("div.stop-title", "机械臂没有停下"), h("div.stop-title", "请立即按下急停按钮"),
          ...this.stopQuestion("按下急停按钮并确认机械臂不再运动后，请老师点下面的按钮。"));
      }
      if (this.stopNode) document.body.append(this.stopNode);
    }
    if (this.stopConfirm) this.stopConfirm.disabled = !stop.can_confirm;
    if (this.stopAsk) this.stopAsk.hidden = this.readOnly || !stop.can_confirm;
    if (this.stopEstop) this.stopEstop.hidden = !stop.estop_first;
    const call = kind === "alert" ? "alert" : stop?.estop_first ? "estop_first" : null;
    if (call !== this.stopCall) {
      this.stopCall = call;
      this.reportStopCall();
    }
  }

  /** Which call for the emergency stop is on the screen now, or none: a minimised window shows nothing. */
  reportStopCall() {
    const report = () => this.ws?.send({ type: "alert_shown", call: document.hidden ? null : this.stopCall });
    if (document.hidden) report();
    else requestAnimationFrame(() => requestAnimationFrame(report));       // the second frame starts after the first was painted
  }

  /** What a teacher at the arm can say about it; a window that only watches does not ask. */
  stopQuestion(text) {
    if (this.readOnly) return [];
    const note = h("p.stop-note", text);
    const confirm = button("已确认机械臂停止", { kind: "secondary" });
    confirm.addEventListener("click", async () => {
      confirm.disabled = true;
      try {
        await this.post(route(this, "/real/confirm-stopped"), {});
      } catch (error) {
        note.textContent = error.message;
      }
      confirm.disabled = !this.snapshot?.status?.stop?.can_confirm;
    });
    this.stopConfirm = confirm;
    return [note, confirm];
  }

  renderSteps() {
    if (!this.snapshot) return;
    this.steps.render(this.snapshot, {
      frozen: this.moving ? "运动中不能切换步骤" : this.readOnly ? "这个窗口只能查看，不能操作" : "",
    });
  }

  route() {
    const snap = this.snapshot;
    const key = snap.maintenance ? "__maintenance" : `${snap.experiment} ${snap.current_step}`;
    if (key !== this.viewKey) {
      this.view?.unmount();
      this.viewKey = key;
      if (key === "__maintenance") {
        this.view = new MaintenanceView(this);
      } else {
        const views = VIEWS[snap.experiment];
        this.view = new (views[snap.current_step] || views.prepare)(this, snap.current_step);
      }
      this.scene.requestFit();
      this.view.mount();
    }
    this.view.update(snap);
  }

  remountView() {
    if (!this.view || !this.snapshot) return;
    this.view.unmount();
    this.scene.requestFit();
    this.view.mount();
    this.view.update(this.snapshot);
  }

  isMounted(view) {
    return this.view === view;
  }

  layout(mode) {
    this.dom.app.dataset.mode = mode;
    this.dom.page.hidden = mode === "split";
    requestAnimationFrame(() => this.scene.invalidate());
  }

  // ------------------------------------------------------------------ actions
  async post(path, body) {
    if (this.readOnly) throw new Error("这个窗口只能查看，不能操作");
    const result = await link.post(path, body);
    if (result && result.steps) this.applySnapshot(result);
    return result;
  }

  goto(step) {
    if (this.moving) return Promise.reject(new Error("运动中不能切换步骤"));
    return this.post("/api/step", { step });
  }

  send(msg) {
    this.ws?.send(msg);
  }

  setHolding(down) {
    this.dom.app.toggleAttribute("data-holding", down);
  }

  /** GET /api/<experiment>/series/<kind>, cached per session, condition fingerprint and result state. */
  series(kind) {
    const s = this.snapshot || {};
    const fp = s.condition?.fingerprint || "";
    const pushes = Object.values(s.measure?.cases || {}).map((item) => (item.runs || []).map((run) => run.state));
    const versions = {
      condition: [fp],
      theory: [fp, s.theory?.done ?? !!s.theory],
      simulation: [fp, s.simulation?.state, s.simulation?.elapsed_s, s.simulation?.place],
      measure: [fp, pushes],
      compare: [fp, s.compare?.run, (s.real?.runs || []).length, pushes],
    };
    const key = JSON.stringify([kind, s.session?.id, ...(versions[kind] || [])]);
    if (!this.seriesCache.has(key)) {
      const promise = link.get(route(this, `/series/${kind}`)).catch(() => null);
      this.seriesCache.set(key, promise);
      promise.then((value) => {
        if (value === null) this.seriesCache.delete(key);
      });
      if (this.seriesCache.size > 24) this.seriesCache.delete(this.seriesCache.keys().next().value);
    }
    return this.seriesCache.get(key);
  }

  // ------------------------------------------------------------------ header
  renderHeader() {
    const snap = this.snapshot;
    clear(this.dom.exp);
    clear(this.dom.menus);
    const locked = this.moving || this.readOnly || !!snap?.maintenance;
    if (snap) {
      this.dom.exp.append(this.menu("experiment", this.experimentName(snap.experiment), snap.app.experiments.map(({ key }) => ({
        label: this.experimentName(key),
        current: key === snap.experiment, note: key === snap.experiment ? "当前" : snap.begun.includes(key) ? "已开始" : "",
        action: () => key !== snap.experiment && this.post("/api/experiment", { experiment: key }).catch((e) => toast("warn", e.message)),
      })), { disabled: locked, title: "点击切换实验" }));
      this.dom.menus.append(h("button.menu-btn", {
        type: "button", disabled: locked || !(snap.begun.length || snap.students.length), on: { click: () => this.startOver() },
      }, "重新开始"));
    }
    this.dom.menus.append(this.menu("help", "帮助", [
      { label: "安全须知", action: () => this.safetyDialog() },
      { label: "运行日志", action: () => this.logDialog() },
      { label: "教师维护", action: () => this.enterMaintenance(), disabled: locked },
      { label: "关于", action: () => this.aboutDialog() },
    ]));
  }

  /** A button of the header with its menu; one menu is open at a time. */
  menu(key, label, items, { disabled = false, title } = {}) {
    const open = this.menuOpen === key && !disabled;
    return h("div.menu-wrap",
      h("button.menu-btn", {
        type: "button", "aria-haspopup": "menu", "aria-expanded": String(open), class: open ? "is-open" : "", disabled, title,
        on: {
          click: () => {
            this.menuOpen = open ? null : key;
            this.renderHeader();
          },
        },
      }, h("span", label), icon("chevronDown", 14)),
      open ? h("div.menu-pop", { role: "menu" }, items.map((item) => h("button.menu-item", {
        type: "button", role: "menuitem", disabled: !!item.disabled, class: item.current ? "is-on" : "",
        on: {
          click: () => {
            this.closeMenu();
            item.action();
          },
        },
      }, h("span", item.label), item.note ? h("span.menu-note", item.note) : null))) : null);
  }

  closeMenu() {
    if (!this.menuOpen) return;
    this.menuOpen = null;
    this.renderHeader();
  }

  renderMaintenanceBar() {
    const bar = this.dom.maint;
    const on = !!this.snapshot?.maintenance;
    this.dom.app.toggleAttribute("data-maintenance", on);
    this.dom.app.toggleAttribute("data-lift", on && !!this.snapshot.lift_only);
    bar.hidden = !on;
    clear(bar);
    if (!on) return;
    const exit = button("退出维护", { kind: "on-amber", disabled: this.readOnly });
    exit.addEventListener("click", async () => {
      exit.disabled = true;
      try {
        await this.post("/api/maintenance/exit", {});
      } catch (error) {
        toast("warn", error.message);
        exit.disabled = false;
      }
    });
    bar.append(h("div.maint-inner", h("strong", this.snapshot.lift_only ? "抬出推板" : "教师维护"), h("span.hdr-spacer"), exit));
  }

  /** What the software was closed in the middle of, until something new is begun or the bar is closed. */
  renderResumeBar() {
    const { resume, maintenance } = this.snapshot;
    const on = !!resume && !maintenance && !this.readOnly && !this.resumeClosed;
    this.dom.resume.hidden = !on;
    clear(this.dom.resume);
    if (!on) return;
    const [, month, day, time] = /^\d+-(\d+)-(\d+)[T ](\d+:\d+)/.exec(resume.started_at) || [];
    const again = button("继续上次实验", { kind: "secondary" });
    again.addEventListener("click", () => busy(again, () => this.post("/api/session/resume", {})));
    this.dom.resume.append(
      h("span", `上次的实验没有做完（${resume.experiments.map((key) => this.experimentName(key, "")).join("、")}，${Number(month)} 月 ${Number(day)} 日 ${time} 开始）`),
      again,
      h("button.icon-btn", { type: "button", "aria-label": "关闭", on: { click: () => {
        this.resumeClosed = true;
        this.renderResumeBar();
      } } }, icon("close", 16)));
  }

  /** 实验一　静力学 */
  experimentName(key, subject) {
    const found = this.snapshot.app.experiments.find((item) => item.key === key);
    return `${found.name}${subject ?? `　${found.subject}`}`;
  }

  // ------------------------------------------------------------------ dialogs
  /** The experiment on the page from its first step, or all of them for another group. */
  startOver() {
    const { begun, experiment } = this.snapshot;
    const action = (label, all, kind) => ({ label, kind, submit: async () => {
      await this.post("/api/session", { all });
      return true;
    } });
    const mine = begun.includes(experiment);
    const others = begun.some((key) => key !== experiment);
    return modal({
      title: "重新开始",
      width: 500,
      body: h("div.prose", h("p", others ? "可以只重做当前的实验，也可以换一组，三个实验都从第一步开始。" : "从第一步重新开始实验。"),
        h("p.note", "已完成的数据会保留在这台电脑上。")),
      actions: [
        { label: "取消", kind: "ghost", start: true, value: null },
        ...(mine && others ? [action(`重做${this.experimentName(experiment, "")}`, false, "secondary")] : []),
        action(others ? "换一组" : "重新开始", true, "primary"),
      ],
    });
  }

  enterMaintenance() {
    const { password, lift } = this.snapshot.entry;
    const input = h("input.input", { type: "password", autocomplete: "off", "aria-label": "密码" });
    const enter = (label, kind, body) => ({ label, kind, submit: async () => {
      await this.post("/api/maintenance/enter", body());
      return true;
    } });
    return modal({
      title: "进入教师维护",
      width: 440,
      body: h("div.prose", h("p", "这里可以修改机械臂的连接和运动参数，供老师使用。"),
        lift ? h("p", "推板还停在沙箱里。只把它抬出来时不用输入密码。") : null,
        password ? h("label.field", h("span.field-label", "密码"), input) : null),
      actions: [
        { label: "取消", kind: "ghost", value: false },
        ...(lift ? [enter("抬出推板", "secondary", () => ({ lift: true }))] : []),
        enter("进入", "primary", () => ({ password: input.value })),
      ],
    });
  }

  safetyDialog() {
    return modal({
      title: "安全须知",
      width: 480,
      body: h("ol.steps",
        h("li", "机械臂运动时，任何人不得进入它的工作范围。"),
        h("li", "机械臂只在按住运行按钮时运动，松开就减速停止。"),
        h("li", "遇到异常立即按下急停按钮，不要只依靠软件停止。"),
        h("li", "操作时必须有人在现场看护。")),
      actions: [{ label: "知道了", kind: "primary", value: true }],
    });
  }

  aboutDialog() {
    const app = this.snapshot?.app || {};
    return modal({
      title: "关于",
      width: 420,
      body: h("div.start-brand", mark(44), h("div", h("div.start-name", app.name), h("div.start-sub", app.subtitle))),
      actions: [{ label: "关闭", kind: "secondary", value: true }],
    });
  }

  /** What happened in this session, for the teacher when something went wrong. */
  logDialog() {
    const list = this.snapshot?.messages || [];
    return modal({
      title: "运行日志",
      width: 640,
      body: list.length
        ? h("div.log", list.map((m) => h("div.log-row", { dataset: { level: m.level } }, h("span.log-time", m.time), h("span", m.text))))
        : h("p.note", "还没有记录。"),
      actions: [{ label: "关闭", kind: "secondary", value: true }],
    });
  }
}

const app = new App();
window.addEventListener("error", (e) => console.error(e.error || e.message));
app.boot().catch((error) => {
  console.error(error);
  hooks.ready = true;
});
