// Maintenance mode (spec §9), this slice: 工位配置 and 诊断. The step rail is hidden and an
// orange bar marks the mode; leaving it reloads the station config on the backend.

import { h, icon, clear, button, busy, banner, chip, table, toast, section } from "./ui.js";
import * as link from "./link.js";

const GROUPS = [
  { prefix: "station.", title: "工位", icon: "flag" },
  { prefix: "robot.", title: "机械臂", icon: "robot" },
  { prefix: "motion.", title: "运动与停止", icon: "gauge" },
  { prefix: "server.", title: "服务", icon: "link" },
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
    this.root = clear(this.app.dom.page);
    this.renderNav();
    this.open(this.page);
  }

  unmount() {
    clear(this.app.dom.mnav);
    clear(this.app.dom.page);
  }

  update() {}
  onStatus() {}
  onLive() {}
  onProgress() {}

  renderNav() {
    clear(this.nav);
    const item = (key, label, iconName, sub) => h("button.mnav-item", {
      type: "button", class: this.page === key ? "is-on" : "", "aria-current": this.page === key ? "page" : undefined,
      on: { click: () => this.open(key) },
    }, icon(iconName, 18), h("span.mnav-text", h("span.mnav-label", label), h("span.mnav-sub", sub)));
    this.nav.append(
      h("div.rail-head", h("div.rail-kicker", "维护模式"), h("div.rail-title", "工位维护"), h("div.rail-sub", "教师使用。学生实验中请勿进入。")),
      h("div.mnav-list",
        item("station", "工位配置", "sliders", "station.toml"),
        item("diagnostics", "诊断", "gauge", "版本与环境检查")),
      h("div.mnav-foot", h("div.muted", "第一层标定、SPH 库、课上运算、历史数据在后续版本加入。")));
  }

  async open(key) {
    this.page = key;
    this.renderNav();
    clear(this.root);
    const shell = h("div.mpage");
    this.root.append(shell);
    shell.append(h("div.mpage-loading", "正在读取…"));
    try {
      if (key === "station") await this.renderStation(shell);
      else await this.renderDiagnostics(shell);
    } catch (error) {
      clear(shell).append(banner("warn", "读取失败", error.message));
    }
  }

  // ------------------------------------------------------------------ 工位配置
  async renderStation(shell, data) {
    data = data || (await link.get("/api/maintenance/station"));
    this.station = data;
    this.values = { ...(data.values || {}) };
    clear(shell);
    const header = h("div.mpage-head",
      h("div", h("h2", "工位配置"),
        h("div.mpage-path", icon("file", 14), h("span.mono", data.path || "—"), data.exists ? chip("ok", "已存在") : chip("warn", "尚未创建"))),
      h("div.mpage-actions"));
    shell.append(header);
    if (data.problems?.length) {
      shell.append(banner("warn", "配置有问题", data.problems.join("；")));
    }
    const grid = h("div.mgrid");
    const fields = data.fields || [];
    const used = new Set();
    for (const group of GROUPS) {
      const groupFields = fields.filter((f) => f.key.startsWith(group.prefix));
      if (!groupFields.length) continue;
      groupFields.forEach((f) => used.add(f.key));
      grid.append(this.groupCard(group.title, group.icon, groupFields));
    }
    const rest = fields.filter((f) => !used.has(f.key));
    if (rest.length) grid.append(this.groupCard("其他", "sliders", rest));
    shell.append(grid);

    this.testOut = h("div.test-out");
    const actions = header.querySelector(".mpage-actions");
    const test = button("测试连接", { kind: "secondary", iconName: "link" });
    test.addEventListener("click", () => busy(test, async () => {
      const result = await link.post("/api/maintenance/station/test", {});
      this.showTest(result);
    }));
    const revert = button("还原", { kind: "ghost", iconName: "refresh" });
    revert.addEventListener("click", () => this.renderStation(shell, this.station));
    const save = button("保存", { kind: "primary", iconName: "check" });
    save.addEventListener("click", () => busy(save, async () => {
      try {
        const result = await link.post("/api/maintenance/station", { values: this.collect() });
        toast("ok", "工位配置已保存，旧文件已备份");
        await this.renderStation(shell, result);
      } catch (error) {
        const problems = error.body?.problems || [];
        toast("warn", problems.length ? problems.join("；") : error.message, { title: "未保存" });
      }
    }));
    actions.append(revert, test, save);
    shell.append(section("测试连接结果", { iconName: "log", hint: "只读：20004 采 2 s，XMLRPC 读配置" }, this.testOut));
    this.showTest(null);
  }

  groupCard(title, iconName, fields) {
    const body = h("div.mfields");
    for (const f of fields) body.append(this.fieldNode(f));
    return h("div.card.mcard", h("div.mcard-head", icon(iconName, 16), h("h3", title)), body);
  }

  fieldNode(f) {
    const value = this.values[f.key];
    const range = f.min != null || f.max != null ? `范围 ${f.min ?? "—"}–${f.max ?? "—"}${f.unit ? " " + f.unit : ""}` : "";
    const hint = [f.help, range].filter(Boolean).join("；");
    if (f.type === "bool") {
      const input = h("input.switch-input", { type: "checkbox", checked: !!value, role: "switch" });
      input.addEventListener("change", () => {
        this.values[f.key] = input.checked;
      });
      return h("label.field.field-switch",
        h("span.switch-row", h("span.field-label", f.label), h("span.switch", input, h("span.switch-track", h("span.switch-thumb")))),
        hint ? h("span.field-hint", hint) : null,
        h("span.field-key.mono", f.key));
    }
    const input = h("input.input", { type: "text", value: value ?? "", inputmode: f.type === "number" ? "decimal" : undefined, spellcheck: "false", autocomplete: "off" });
    input.addEventListener("input", () => {
      this.values[f.key] = f.type === "number" ? (input.value.trim() === "" ? null : Number(input.value)) : input.value;
      const v = this.values[f.key];
      const bad = f.type === "number" && (v === null || Number.isNaN(v) || (f.min != null && v < f.min) || (f.max != null && v > f.max));
      input.closest(".field").classList.toggle("is-invalid", bad);
    });
    return h("label.field",
      h("span.field-label", f.label),
      h("div.input-box", input, f.unit ? h("span.input-unit", f.unit) : null),
      hint ? h("span.field-hint", hint) : null,
      h("span.field-key.mono", f.key));
  }

  collect() {
    return { ...this.values };
  }

  showTest(result) {
    clear(this.testOut);
    if (!result) {
      this.testOut.append(h("div.empty-line", icon("info", 16), "点「测试连接」检查 20004 与 XMLRPC，不会让机械臂运动。"));
      return;
    }
    this.testOut.append(h("div.test-status", result.ok ? chip("ok", "通过", "check") : chip("warn", "有问题", "warning")),
      h("pre.console", (result.lines || []).join("\n")));
  }

  // ------------------------------------------------------------------ 诊断
  async renderDiagnostics(shell) {
    const data = await link.get("/api/maintenance/diagnostics");
    clear(shell);
    const refresh = button("重新检查", { kind: "secondary", iconName: "refresh" });
    refresh.addEventListener("click", () => busy(refresh, () => this.renderDiagnostics(shell)));
    shell.append(h("div.mpage-head", h("div", h("h2", "诊断"), h("div.mpage-path", "软件版本、运行环境与依赖检查")), h("div.mpage-actions", refresh)));
    const checks = data.checks || [];
    const okCount = checks.filter((c) => c.ok).length;
    const checkRows = checks.map((c) => [c.label, c.ok ? chip("ok", "正常", "check") : chip("warn", "异常", "warning"), h("span.cell-wrap", c.detail || "")]);
    shell.append(h("div.mgrid.mgrid-2",
      h("div.card.mcard", h("div.mcard-head", icon("info", 16), h("h3", "版本与环境")),
        table(["项目", "值"], (data.rows || []).map((r) => [r.label, h("span.mono.cell-wrap", String(r.value))]), { cls: "dtable-wide" })),
      h("div.card.mcard", h("div.mcard-head", icon("check", 16), h("h3", "检查"), h("span.mcard-aside", chip(okCount === checks.length ? "ok" : "warn", `${okCount} / ${checks.length} 正常`))),
        table(["检查", "结果", "说明"], checkRows, { cls: "dtable-wide" }))));
  }
}
