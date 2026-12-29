// Maintenance mode (spec §9), for the teacher: 参数设置 (station.toml), 传感器标定 (maintenance_sensor.js) and 诊断. The steps are
// hidden and an amber bar marks the mode; leaving it reloads the station file on the backend.

import { h, clear, button, busy, banner, chip, parseNumber, table, toast, section } from "./ui.js";
import * as link from "./link.js";
import { SensorPage } from "./maintenance_sensor.js";

const PAGES = [["station", "参数设置"], ["sensor", "传感器标定"], ["diagnostics", "诊断"]];
const GROUPS = [
  { prefix: "robot.", title: "机械臂" },
  { prefix: "motion.", title: "运动与停止" },
  { prefix: "ft_sensor.", title: "六维力传感器" },
  { prefix: "statics.", title: "砝码与重力加速度" },
  { prefix: "station.", title: "实验室" },
  { prefix: "server.", title: "软件" },
];

export class MaintenanceView {
  constructor(app) {
    this.app = app;
    this.page = "station";
    this.values = null;
  }

  mount() {
    this.app.layout("maintenance");
    this.nav = clear(this.app.dom.mnav);
    this.navKey = null;
    this.root = clear(this.app.dom.page);
    this.open(this.page);
  }

  unmount() {
    this.closeSensor();
    clear(this.app.dom.mnav);
    clear(this.app.dom.page);
  }

  closeSensor() {
    this.sensor?.destroy();
    this.sensor = null;
  }

  update(snap) {
    this.renderNav();
    this.sensor?.update(snap);
  }

  onStatus(status) {
    this.sensor?.onStatus(status);
  }

  onLive() {}
  onProgress() {}

  /** The arm must not move, or be about to, while the page with the run button is left. */
  get fixed() {
    const { busy: working, real } = this.app.snapshot;
    return this.app.moving || !!working || !!real?.armed;
  }

  renderNav() {
    const { fixed } = this;
    const key = `${this.page} ${fixed}`;
    if (key === this.navKey) return;
    this.navKey = key;
    clear(this.nav).append(...PAGES.map(([key, label]) => h("button.mnav-item", {
      type: "button", class: this.page === key ? "is-on" : "", "aria-current": this.page === key ? "page" : undefined, disabled: fixed && this.page !== key,
      on: { click: () => this.open(key) },
    }, label)));
  }

  async open(key) {
    this.page = key;
    this.closeSensor();
    this.renderNav();
    const shell = h("div.mpage", h("p.note", "正在读取…"));
    clear(this.root).append(shell);
    try {
      if (key === "station") await this.renderStation(shell);
      else if (key === "sensor") this.sensor = new SensorPage(this.app, shell);
      else await this.renderDiagnostics(shell);
    } catch (error) {
      clear(shell).append(banner("warn", "读取失败", error.message));
    }
  }

  // ------------------------------------------------------------------ 参数设置
  async renderStation(shell, data) {
    data = data || (await link.get("/api/maintenance/station"));
    this.station = data;
    this.values = { ...(data.values || {}) };

    this.testOut = h("div");
    const test = button("测试连接", { kind: "secondary" });
    test.addEventListener("click", () => busy(test, async () => this.showTest(await link.post("/api/maintenance/station/test", {}))));
    const revert = button("还原", { kind: "ghost", onClick: () => this.renderStation(shell, this.station) });
    const save = button("保存", { kind: "primary" });
    save.addEventListener("click", () => busy(save, async () => {
      try {
        const result = await link.post("/api/maintenance/station", { values: { ...this.values } });
        toast("ok", "参数已保存");
        await this.renderStation(shell, result);
      } catch (error) {
        const problems = error.body?.problems || [];
        toast("warn", problems.length ? problems.join("；") : error.message, { title: "没有保存" });
      }
    }));

    clear(shell).append(h("div.mpage-head",
      h("div", h("h2", "参数设置"), h("p.note.mono", data.path || "")),
      h("div.mpage-actions", revert, test, save)));
    if (data.problems?.length) shell.append(banner("warn", "参数有问题", data.problems.join("；")));
    shell.append(this.testOut);
    for (const group of GROUPS) {
      const fields = (data.fields || []).filter((f) => f.key.startsWith(group.prefix));
      if (fields.length) shell.append(section(group.title, {}, h("div.mfields", fields.map((f) => this.fieldNode(f)))));
    }
  }

  fieldNode(f) {
    const value = this.values[f.key];
    const range = f.min != null || f.max != null ? `范围 ${f.min ?? ""}～${f.max ?? ""}` : "";
    const hint = [f.help, range].filter(Boolean).join("；");
    const hintNode = hint ? h("span.field-hint", hint) : null;
    if (f.type === "bool") {
      const input = h("input", { type: "checkbox", checked: !!value });
      input.addEventListener("change", () => {
        this.values[f.key] = input.checked;
      });
      return h("label.field", h("span.field-label", f.label), h("span.switch-row", input, h("span", "启用")), hintNode);
    }
    const input = h("input.input", { type: "text", value: value ?? "", inputmode: f.type === "number" ? "decimal" : undefined, spellcheck: "false", autocomplete: "off" });
    input.addEventListener("input", () => {
      this.values[f.key] = f.type === "number" ? (input.value.trim() === "" ? null : parseNumber(input.value)) : input.value;
      const v = this.values[f.key];
      const bad = f.type === "number" && (v === null || Number.isNaN(v) || (f.min != null && v < f.min) || (f.max != null && v > f.max));
      input.closest(".field").classList.toggle("is-invalid", bad);
    });
    return h("label.field", h("span.field-label", f.label),
      h("div.input-box", input, f.unit ? h("span.input-unit", f.unit) : null), hintNode);
  }

  showTest(result) {
    clear(this.testOut).append(section("连接测试", { aside: result.ok ? chip("ok", "正常") : chip("warn", "有问题") },
      h("pre.console", (result.lines || []).join("\n"))));
  }

  // ------------------------------------------------------------------ 诊断
  async renderDiagnostics(shell) {
    const data = await link.get("/api/maintenance/diagnostics");
    const refresh = button("重新检查", { kind: "secondary" });
    refresh.addEventListener("click", () => busy(refresh, () => this.renderDiagnostics(shell)));
    clear(shell).append(
      h("div.mpage-head", h("h2", "诊断"), h("div.mpage-actions", refresh)),
      section("检查", {}, table(["项目", "结果", "说明"],
        (data.checks || []).map((c) => [c.label, c.ok ? chip("ok", "正常") : chip("warn", "异常"), h("span.cell-wrap", c.detail || "")]))),
      section("版本与环境", {}, table(["项目", "内容"], (data.rows || []).map((r) => [r.label, h("span.cell-wrap", String(r.value))]))));
  }
}
