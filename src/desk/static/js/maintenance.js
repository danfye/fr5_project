// Maintenance mode (spec §9), for the teacher: 参数设置 (station.toml, with the place of the sand box read off the arm),
// 传感器标定 (maintenance_sensor.js), 历史数据 (maintenance_history.js) and 诊断. The steps are hidden and an amber bar marks the
// mode; leaving it reloads the station file on the backend. Without the password only the way to lift the push plate out
// of the sand is open (`lift_only`).

import { h, clear, button, busy, banner, chip, parseNumber, table, toast, section } from "./ui.js";
import * as link from "./link.js";
import { HistoryPage } from "./maintenance_history.js";
import { SensorPage } from "./maintenance_sensor.js";

const PAGES = [["station", "参数设置"], ["sensor", "传感器标定"], ["history", "历史数据"], ["diagnostics", "诊断"]];
const GROUPS = [
  { prefix: "robot.", title: "机械臂" },
  { prefix: "motion.", title: "运动与停止" },
  { prefix: "ft_sensor.", title: "六维力传感器" },
  { prefix: "statics.", title: "砝码与重力加速度" },
  { prefix: "dynamics.", title: "推板、沙与沙箱" },
  { prefix: "station.", title: "实验室" },
  { prefix: "server.", title: "软件" },
];

export class MaintenanceView {
  constructor(app) {
    this.app = app;
    this.pages = app.snapshot.lift_only ? [["sensor", "抬出推板"]] : PAGES;
    this.page = this.pages[0][0];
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
    clear(this.nav).append(...this.pages.map(([key, label]) => h("button.mnav-item", {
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
      else if (key === "history") await new HistoryPage(shell).load();
      else await this.renderDiagnostics(shell);
    } catch (error) {
      clear(shell).append(banner("warn", "读取失败", error.message));
    }
  }

  // ------------------------------------------------------------------ 参数设置
  /** `values`: what is in the fields and not saved yet. */
  async renderStation(shell, data, values = {}) {
    data = data || (await link.get("/api/maintenance/station"));
    this.station = data;
    this.values = { ...(data.values || {}), ...values };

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
      if (!fields.length) continue;
      const push = group.prefix === "dynamics.";
      const found = push ? h("div.mpush") : null;
      const taught = push ? button("由推板的位置得到", { kind: "secondary" }) : null;
      taught?.addEventListener("click", () => busy(taught, () => this.takePlace(shell)));
      shell.append(section(group.title, {}, h("div.mfields", fields.map((f) => this.fieldNode(f))),
        push ? h("div.mplace", taught, h("p.note", "把推板移到推沙的起点：板面竖直，前表面朝推进方向，板尖刚好接触沙面。起点、沙面高度和推进方向由机械臂的位置算出，保存后生效。")) : null, found));
      if (push) this.showPush(found, values);
    }
    shell.append(this.passwordSection(data.password_set ?? this.passwordSet));
  }

  // ------------------------------------------------------------------ 教师密码
  passwordSection(set) {
    this.passwordSet = set;
    const input = (label) => {
      const node = h("input.input", { type: "password", autocomplete: "new-password" });
      return { node, field: h("label.field", h("span.field-label", label), node) };
    };
    const [first, second] = [input("新密码"), input("再输入一次")];
    const save = button(set ? "修改密码" : "设置密码", { kind: "secondary" });
    const section_ = section("教师密码", {},
      h("p.note", set ? "进入教师维护时要输入这个密码。" : "还没有设置密码，任何人都可以进入教师维护。"),
      h("div.mfields", first.field, second.field, h("div.mpassword", save)));
    save.addEventListener("click", () => busy(save, async () => {
      if (first.node.value !== second.node.value) throw new Error("两次输入的密码不一样");
      const { password_set: done } = await link.post("/api/maintenance/password", { password: first.node.value });
      toast("ok", "密码已保存");
      section_.replaceWith(this.passwordSection(done));
    }));
    return section_;
  }

  // ------------------------------------------------------------------ 推板、沙与沙箱
  /** The place of the box from where the arm holds the plate now, into the fields. */
  async takePlace(shell) {
    try {
      const { values, blocked } = await link.post("/api/maintenance/dynamics/place", {});
      this.blocked = blocked;
      const page = this.root.scrollTop;
      await this.renderStation(shell, this.station, { ...this.values, ...values });
      this.root.scrollTop = page;
      toast("ok", "已填入，检查后请保存");
    } catch (error) {
      toast("warn", error.message, { title: "没有得到位置" });
    }
  }

  /** Whether the arm reaches every push where the box stands, and which simulated results there are. */
  async showPush(node, unsaved) {
    const about = (name) => name.replace(/^d(\d+)_a(\d+)_v(\d+)$/, "深 $1\u00a0mm、倾角 $2°、$3\u00a0mm/s");
    try {
      const { library, blocked: saved } = await link.get("/api/maintenance/dynamics");
      const blocked = Object.keys(unsaved).length ? this.blocked || [] : saved;
      const reach = blocked.length ? [chip("warn", `${blocked.length} 个工况不能做`), blocked.map((item) => `${about(item.key)}：${item.message}`).join("；")]
        : [chip("ok", "正常"), "8 个工况的推沙路径都能走完"];
      const missing = library.missing || [];
      const results = library.text ? [chip("warn", "读不出"), library.text]
        : [missing.length ? chip("warn", `缺 ${missing.length} 个工况`) : library.fits ? chip("ok", "正常") : chip("warn", "沙的参数不同"),
          [missing.length ? `缺少：${missing.map(about).join("；")}。` : "8 个工况都有。",
            library.fits ? "计算所用的沙与已保存的参数一致。" : `计算所用的沙：γ = ${library.sand.unit_weight_kn_m3} kN/m³，φ = ${library.sand.friction_deg}°，δ = ${library.sand.wall_friction_deg}°，与已保存的参数不同，学生只能比较趋势。`].join("")];
      clear(node).append(table(["项目", "结果", "说明"], [["沙箱的位置", reach[0], h("span.cell-wrap", reach[1])], ["仿真结果", results[0], h("span.cell-wrap", results[1])]]));
    } catch (error) {
      clear(node).append(banner("warn", "读取失败", error.message));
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
    const field = h("label.field", h("span.field-label", f.label),
      h("div.input-box", input, f.unit ? h("span.input-unit", f.unit) : null), hintNode);
    /** What is no number stays as it was typed, for the teacher to correct. */
    const take = () => {
      const v = f.type === "number" ? parseNumber(input.value) : 0;
      this.values[f.key] = f.type !== "number" || Number.isNaN(v) ? input.value : v;
      field.classList.toggle("is-invalid", Number.isNaN(v) || (f.type === "number" && ((f.min != null && v < f.min) || (f.max != null && v > f.max))));
    };
    input.addEventListener("input", take);
    if (f.type === "number" && typeof value === "string") take();
    return field;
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
