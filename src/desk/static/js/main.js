// Application shell: header and menus, status bar, step rail, 3D view, step routing,
// message line and session log, session and maintenance dialogs, WS wiring, test hooks.

import * as link from "./link.js";
import { Link, sent, hasToken } from "./link.js";
import { h, icon, mark, clear, toast, modal, button, isUserStop } from "./ui.js";
import { StatusBar } from "./statusbar.js";
import { Rail } from "./rail.js";
import { Scene3D } from "./scene.js";
import { chartIds, chartSeries } from "./charts.js";
import { KINEMATICS_VIEWS } from "./exp_kinematics.js";
import { CompareView } from "./compare.js";
import { ReportView } from "./report.js";
import { MaintenanceView } from "./maintenance.js";

const VIEWS = { ...KINEMATICS_VIEWS, compare: CompareView, report: ReportView };
const LEVEL_ICON = { info: "info", warn: "warning", error: "error", ok: "check" };

// Test hooks (contract §10).
const hooks = {
  ready: false,
  snapshot: null,
  rail: () => app?.rail?.states() || [],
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
      app: $("app"), hdr: $("hdr"), maint: $("maint-bar"), status: $("statusbar"), workspace: $("workspace"),
      rail: $("rail"), center: $("center"), viewport: $("viewport"), dock: $("dock"), page: $("page"),
      panel: $("panel"), msgbar: $("msgbar"), drawer: $("log-drawer"), boot: $("boot"),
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
    this.localMessages = [];
    this.sessionPrompted = false;
    this.menuOpen = null;

    this.statusbar = new StatusBar(this.dom.status);
    this.rail = new Rail(this.dom.rail, { onSelect: (key) => this.goto(key).catch((e) => toast("warn", e.message)) });
    this.scene = new Scene3D(this.dom.viewport);
    hooks.webgl = this.scene.webgl;
    this.renderHeader();
    this.buildMessageBar();
    document.addEventListener("click", (e) => {
      if (this.menuOpen && !e.target.closest(".menu-wrap")) this.closeMenu();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") this.closeMenu();
    });
  }

  // ------------------------------------------------------------------ boot
  async boot() {
    const [state, scene] = await Promise.allSettled([link.get("/api/state"), link.get("/api/scene")]);
    if (state.status !== "fulfilled") {
      this.bootError(state.reason?.message || "无法读取状态");
      return;
    }
    this.applySnapshot(state.value);
    this.dom.boot.classList.add("is-done");
    setTimeout(() => this.dom.boot.remove(), 300);

    if (scene.status === "fulfilled") {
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
        this.statusbar.setLink({ connected: true, control, rejected: false });
        if (this.snapshot) this.applySnapshot(this.snapshot);
        // A new connection may be to a restarted backend whose revision count starts again;
        // the state message that follows hello is the current snapshot either way.
        this.revisionFloor = null;
      },
      rejected: (reason) => {
        this.readOnly = true;
        this.dom.app.toggleAttribute("data-readonly", true);
        this.statusbar.setLink({ connected: false, control: false, rejected: true });
        toast("warn", reason, { title: "只读" });
      },
      close: ({ wasConnected, rejected }) => {
        this.statusbar.setLink({ connected: false, control: false, rejected });
        if (wasConnected && !rejected) this.pushLocal("warn", "连接中断，正在重连");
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
      button("重试", { kind: "primary", iconName: "refresh", onClick: () => location.reload() }));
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
        const where = payload.k != null ? `（第 ${payload.k} 点，${payload.time || ""}）` : payload.time ? `（${payload.time}）` : "";
        const user = isUserStop(payload.reason);
        toast(user ? "warn" : "error", `${payload.reason || "已停止"}${where}`, { title: user ? "运动已中断" : "运动已停止" });
        break;
      }
      default:
        break;
    }
  }

  applyStatus(status) {
    if (!this.snapshot) return;
    this.snapshot.status = status;
    this.statusbar.render(status);
    const moving = !!status.moving;
    if (moving !== this.moving) {
      this.moving = moving;
      this.dom.app.toggleAttribute("data-moving", moving);
      this.renderRail();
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
    this.snapshot = snap;
    hooks.snapshot = snap;
    this.moving = !!snap.status?.moving;
    this.dom.app.toggleAttribute("data-moving", this.moving);
    this.statusbar.render(snap.status);
    this.renderHeader();
    this.renderMaintenanceBar();
    this.renderRail();
    const c = snap.condition;
    this.scene.setEnvelope(c && Array.isArray(c.start_deg) && Array.isArray(c.end_deg) ? [c.start_deg, c.end_deg] : []);
    this.route();
    this.renderMessageBar();
    this.maybePromptSession();
  }

  renderRail() {
    if (!this.snapshot) return;
    this.rail.render(this.snapshot, { frozen: this.moving || this.readOnly });
  }

  route() {
    const snap = this.snapshot;
    const key = snap.maintenance ? "__maintenance" : snap.current_step;
    if (key !== this.viewKey) {
      this.view?.unmount();
      this.viewKey = key;
      if (key === "__maintenance") {
        this.view = new MaintenanceView(this);
      } else {
        const View = VIEWS[key] || VIEWS.prepare;
        this.view = new View(this, key);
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

  /** GET /api/e2/series/<kind>, cached per condition fingerprint and result state. */
  series(kind) {
    const s = this.snapshot || {};
    const fp = s.condition?.fingerprint || "";
    const versions = {
      condition: [fp],
      theory: [fp, !!s.theory?.done],
      simulation: [fp, s.simulation?.state, s.simulation?.elapsed_s],
      compare: [fp, s.compare?.run, (s.real?.runs || []).length],
    };
    const key = `${kind}|${JSON.stringify(versions[kind] || [])}`;
    if (!this.seriesCache.has(key)) {
      const promise = link.get(`/api/e2/series/${kind}`).catch(() => null);
      this.seriesCache.set(key, promise);
      promise.then((value) => {
        if (value === null) this.seriesCache.delete(key);
      });
      if (this.seriesCache.size > 24) this.seriesCache.delete(this.seriesCache.keys().next().value);
    }
    return this.seriesCache.get(key);
  }

  // ------------------------------------------------------------------ header and menus
  renderHeader() {
    const snap = this.snapshot;
    const hdr = clear(this.dom.hdr);
    const appInfo = snap?.app || { name: "机械臂理论力学实验平台", subtitle: "FR5 · 静力学 · 运动学 · 动力学" };
    const busy = this.moving;
    const menu = h("nav.hdr-menu", { "aria-label": "菜单" },
      this.menu("session", "会话", [
        { label: "开始新实验…", icon: "users", disabled: busy || this.readOnly || snap?.maintenance, action: () => this.sessionDialog(true) },
        { label: "消息记录", icon: "log", action: () => this.toggleDrawer(true) },
      ]),
      this.menu("experiment", "实验", [
        { label: "实验一　静力学", note: "后续版本", disabled: true },
        { label: "实验二　运动学", checked: true },
        { label: "实验三　动力学", note: "后续版本", disabled: true },
      ]),
      this.menu("view", "视图", [
        { label: "等轴视图", action: () => this.scene.setView("iso") },
        { label: "正视", action: () => this.scene.setView("front") },
        { label: "侧视", action: () => this.scene.setView("side") },
        { label: "俯视", action: () => this.scene.setView("top") },
        { sep: true },
        { label: "跟随 J4", checked: this.scene.follow, action: () => this.scene.setFollow(!this.scene.follow) },
      ]),
      h("button.menu-btn", {
        type: "button", disabled: busy || this.readOnly || !!snap?.maintenance,
        title: busy ? "运动中不能进入维护模式" : undefined,
        on: { click: () => this.enterMaintenance() },
      }, "维护模式…"),
      this.menu("help", "帮助", [
        { label: "安全须知", icon: "warning", action: () => this.safetyDialog() },
        { label: "关于本软件", icon: "info", action: () => this.aboutDialog() },
      ]));

    const right = h("div.hdr-right");
    if (snap && !snap.maintenance) {
      right.append(h("span.hdr-exp", h("span.hdr-exp-k", "实验二"), h("span", "运动学")));
    }
    if (snap && !snap.session && !snap.maintenance) {
      right.append(button("开始实验", { kind: "secondary", size: "sm", iconName: "users", disabled: this.readOnly, onClick: () => this.sessionDialog(false) }));
    }

    hdr.append(
      h("div.hdr-brand", mark(30), h("div.hdr-names", h("div.hdr-name", appInfo.name), h("div.hdr-sub", appInfo.subtitle))),
      h("span.hdr-divider"),
      menu,
      h("div.hdr-spacer"),
      right);
  }

  menu(key, label, items) {
    const open = this.menuOpen === key;
    const wrap = h("div.menu-wrap");
    const btn = h("button.menu-btn", {
      type: "button", "aria-haspopup": "menu", "aria-expanded": String(open), class: open ? "is-open" : "",
      on: {
        click: (e) => {
          e.stopPropagation();
          this.menuOpen = open ? null : key;
          this.renderHeader();
        },
      },
    }, label, icon("chevronDown", 14, "menu-chev"));
    wrap.append(btn);
    if (open) {
      const pop = h("div.menu-pop", { role: "menu" });
      for (const item of items) {
        if (item.sep) {
          pop.append(h("div.menu-sep"));
          continue;
        }
        pop.append(h("button.menu-item", {
          type: "button", role: "menuitem", disabled: !!item.disabled,
          on: {
            click: () => {
              this.closeMenu();
              item.action?.();
            },
          },
        }, h("span.menu-ico", item.checked ? icon("check", 15) : item.icon ? icon(item.icon, 15) : null), h("span.menu-label", item.label),
        item.note ? h("span.menu-note", item.note) : null));
      }
      wrap.append(pop);
    }
    return wrap;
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
    bar.hidden = !on;
    clear(bar);
    if (!on) return;
    const exit = button("退出维护模式", { kind: "on-amber", iconName: "close", disabled: this.readOnly });
    exit.addEventListener("click", async () => {
      exit.disabled = true;
      try {
        await this.post("/api/maintenance/exit", {});
        toast("ok", "已退出维护模式，工位配置已重新读取");
      } catch (error) {
        toast("warn", error.message);
        exit.disabled = false;
      }
    });
    bar.append(h("div.maint-inner", icon("wrench", 16), h("strong", "维护模式"),
      h("span.maint-text", "修改工位配置与诊断。学生实验中请勿进入；当前会话已挂起。"), h("span.hdr-spacer"), exit));
  }

  // ------------------------------------------------------------------ dialogs
  maybePromptSession() {
    const snap = this.snapshot;
    if (!snap || snap.maintenance || snap.session || this.readOnly || this.sessionPrompted) return;
    this.sessionPrompted = true;
    setTimeout(() => {
      if (!this.snapshot.session) this.sessionDialog(false);
    }, 150);
  }

  sessionDialog(replacing) {
    const snap = this.snapshot || {};
    const students = h("textarea.textarea", { rows: 3, placeholder: "每行一个学号，或用逗号、空格分隔", spellcheck: "false" });
    const body = h("div.form-stack",
      h("label.field", h("span.field-label", "学号"), students),
      replacing && snap.session ? h("div.banner.banner-info", icon("info", 18), h("div.banner-body", h("div.banner-text", "当前实验会结束，新实验从「准备与概念」开始。"))) : null);
    return modal({
      title: replacing ? "开始新实验" : "开始实验",
      subtitle: "实验二 · 运动学",
      iconName: "users",
      body,
      width: 460,
      dismissable: replacing || !!snap.session,
      actions: [
        ...(replacing || snap.session ? [{ label: "取消", kind: "ghost", value: null }] : []),
        {
          label: "开始实验", kind: "primary", icon: "play",
          submit: async () => {
            const list = students.value.split(/[\s,，、;；]+/).map((s) => s.trim()).filter(Boolean);
            if (!list.length) throw new Error("请至少填写一个学号");
            await this.post("/api/session", { students: list });
            return true;
          },
        },
      ],
    });
  }

  async enterMaintenance() {
    const ok = await modal({
      title: "进入维护模式",
      iconName: "wrench",
      tone: "warn",
      body: h("div.prose",
        h("p", "维护模式会修改工位配置和标定参数，学生实验中请勿进入。"),
        h("p.muted", "进入时若有运动会先受控停止，当前会话保存后挂起；退出时重新读取工位配置。")),
      width: 440,
      actions: [
        { label: "取消", kind: "ghost", value: false },
        { label: "进入维护模式", kind: "warn", icon: "wrench", submit: async () => { await this.post("/api/maintenance/enter", {}); return true; } },
      ],
    });
    return ok;
  }

  safetyDialog() {
    modal({
      title: "安全须知",
      iconName: "warning",
      tone: "warn",
      width: 520,
      body: h("ol.prose-list",
        h("li", "同一工况的仿真完成后，软件才解锁实机步骤。"),
        h("li", "机械臂只在按住「运行」按钮时运动，松开即减速停止；急停按钮始终有效。"),
        h("li", "机械臂运动时，人员不得进入其工作范围；挂砝码、刮平沙面等操作只在机械臂停止后进行，此时软件禁用所有运动按钮。"),
        h("li", "软件的门控和按住运行是第二道防线，不替代急停和现场看管。")),
      actions: [{ label: "知道了", kind: "primary", value: true }],
    });
  }

  aboutDialog() {
    const snap = this.snapshot || {};
    modal({
      title: snap.app?.name || "机械臂理论力学实验平台",
      subtitle: snap.app?.subtitle || "FR5 · 静力学 · 运动学 · 动力学",
      width: 460,
      body: h("div.about", mark(56), h("dl.kv",
        h("dt", "软件版本"), h("dd.mono", snap.app?.commit || "—"),
        h("dt", "三维与曲线"), h("dd", "three.js 0.187 · uPlot 1.6.32（随软件提供）"),
        h("dt", "图形"), h("dd", this.scene.webgl ? "WebGL 2 可用" : "WebGL 不可用"))),
      actions: [{ label: "关闭", kind: "secondary", value: true }],
    });
  }

  // ------------------------------------------------------------------ message line and log
  buildMessageBar() {
    this.dom.msgbar.addEventListener("click", () => this.toggleDrawer());
    this.dom.msgbar.setAttribute("role", "button");
    this.dom.msgbar.tabIndex = 0;
    this.dom.msgbar.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        this.toggleDrawer();
      }
    });
  }

  pushLocal(level, text) {
    const now = new Date();
    const time = now.toTimeString().slice(0, 8);
    this.localMessages.push({ time, level, text, local: true });
    this.renderMessageBar();
  }

  messages() {
    return [...(this.snapshot?.messages || []), ...this.localMessages];
  }

  renderMessageBar() {
    const list = this.messages();
    const last = list[list.length - 1];
    const bar = clear(this.dom.msgbar);
    if (last) {
      bar.dataset.level = last.level;
      bar.append(h("span.msg-ico", icon(LEVEL_ICON[last.level] || "info", 15)), h("span.msg-time.mono", last.time), h("span.msg-text", last.text));
    } else {
      bar.dataset.level = "info";
      bar.append(h("span.msg-ico", icon("info", 15)), h("span.msg-text.muted", "暂无消息"));
    }
    bar.append(h("span.hdr-spacer"), h("span.msg-log", icon("log", 15), `消息 ${list.length}`, icon(this.drawerOpen ? "chevronDown" : "chevronUp", 14)));
    if (this.drawerOpen) this.renderDrawer();
  }

  toggleDrawer(force) {
    this.drawerOpen = force === undefined ? !this.drawerOpen : force;
    this.dom.drawer.hidden = !this.drawerOpen;
    this.renderMessageBar();
    if (this.drawerOpen) this.renderDrawer();
  }

  renderDrawer() {
    const drawer = clear(this.dom.drawer);
    const list = this.messages();
    const body = h("div.log-body");
    for (const m of list) {
      body.append(h("div.log-row", { dataset: { level: m.level } }, h("span.log-time.mono", m.time), h("span.log-ico", icon(LEVEL_ICON[m.level] || "info", 14)), h("span.log-text", m.text)));
    }
    if (!list.length) body.append(h("div.empty-line", "暂无消息"));
    const session = this.snapshot?.session;
    drawer.append(
      h("div.log-head", icon("log", 16), h("strong", "消息记录"),
        session ? null : h("span.muted", "实验尚未开始"),
        h("span.hdr-spacer"),
        h("button.icon-btn", { type: "button", "aria-label": "收起", on: { click: () => this.toggleDrawer(false) } }, icon("close", 16))),
      body);
    requestAnimationFrame(() => {
      body.scrollTop = body.scrollHeight;
    });
  }
}

const app = new App();
window.addEventListener("error", (e) => console.error(e.error || e.message));
app.boot().catch((error) => {
  console.error(error);
  hooks.ready = true;
});
