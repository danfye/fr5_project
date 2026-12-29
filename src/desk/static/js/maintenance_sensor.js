// 传感器标定 in maintenance mode, for the teacher: the calibration in use; the procedure that finds the sensor's
// axes, its zero and the mass and centre of the plate from ten poses; the students' results, one of which can be
// taken into use. The readings are taken with the same control as the students' (reading.js).

import { h, clear, Region, button, busy, banner, chip, table, section, toast, tex, num, fixed, judged, modal } from "./ui.js";
import * as link from "./link.js";
import { LiveLoad, ReadingControl } from "./reading.js";
import { readinessBlock, readinessKey, realReady } from "./arm.js";

const BASE = "/api/maintenance/calibration";
const CHANNELS = [["F_x", "N"], ["F_y", "N"], ["F_z", "N"], ["M_x", "N·m"], ["M_y", "N·m"], ["M_z", "N·m"]];
const FACTORS = [["force", "k_F"], ["mx", "k_{M_x}"], ["my", "k_{M_y}"]];

export class SensorPage {
  constructor(app, root) {
    this.app = app;
    this.overview = null;
    this.current = new Region(h("div"));
    this.head = h("div.mpage-actions");
    this.intro = new Region(h("div"));
    this.steps = new Region(h("div"));
    this.now = new Region(h("div"));
    this.live = new LiveLoad("传感器的原始读数，包括零点和板的重力");
    this.control = new ReadingControl(app, {
      paths: { arm: `${BASE}/arm`, disarm: "/api/e1/real/disarm", reading: `${BASE}/reading`, cancel: `${BASE}/reading/cancel` },
      poseName: "标定位形",
    });
    this.work = h("div.mcal", this.steps.node, h("div.mcal-now", this.now.node, this.live.node, this.control.node));
    this.result = new Region(h("div"));
    this.students = new Region(h("div"));
    clear(root).append(h("div.mpage-head", h("h2", "传感器标定"), this.head),
      this.current.node, this.intro.node, this.work, this.result.node, this.students.node);
    this.update(app.snapshot);
    this.load();
  }

  destroy() {
    this.control.destroy();
  }

  async load() {
    this.overview = await link.get(BASE);
    this.update(this.app.snapshot);
  }

  post(path, body = {}) {
    return this.app.post(`${BASE}${path}`, body);
  }

  onStatus(status) {
    this.live.show(status.sensor);
    this.control.onStatus(status);
  }

  update(snap) {
    const { procedure } = snap;
    const real = snap.real || {};
    const working = !!snap.busy || this.app.moving || !!real.armed;
    // Stored or given up: the calibration in use may be another one now.
    if (this.running && !procedure) this.load();
    this.running = !!procedure;
    this.renderHead(procedure, working);
    this.current.render([this.overview?.current, this.overview?.error], (node) => this.renderCurrent(node));
    const ready = realReady(real);
    this.intro.render([!!procedure, ready, working, ...readinessKey(this.app, real)], (node) => {
      if (!procedure) this.renderIntro(node, real, ready, working);
      else if (!ready) node.append(readinessBlock(this.app, real, "机械臂"));
    });
    // While the poses are gone through, the page only shows what there is to do.
    this.work.hidden = !procedure;
    this.current.node.hidden = this.students.node.hidden = !!procedure;
    if (procedure) {
      const step = procedure.steps.find((item) => item.key === procedure.next);
      this.steps.render([procedure.steps, procedure.next], (node) => this.renderSteps(node, procedure));
      this.now.render([step?.key, procedure.doubt], (node) => {
        const weight = step?.key === "weight";
        if (procedure.doubt) node.append(banner("warn", procedure.doubt, "没有换过开孔板和传感器时，请检查砝码是否已全部取下，然后从头重测。"));
        node.append(section(step ? step.title : "读数已测完", {}, step ? h("div.hang", weight ? "在板的中心孔挂 1 kg 砝码" : "板上不挂砝码")
          : h("p.note", "请取下砝码，然后查看下面的检查结果。")));
      });
      this.live.show(snap.status?.sensor);
      this.control.node.hidden = !step;
      this.control.render(step ? { key: step.key, label: "读数" } : null);
    }
    this.result.render([procedure?.rows, procedure?.error, procedure?.plate, working], (node) => this.renderResult(node, procedure, working));
    this.students.render([this.overview?.students, working], (node) => this.renderStudents(node, working));
  }

  renderHead(procedure, working) {
    clear(this.head);
    if (!procedure) return;
    const taken = procedure.steps.some((item) => item.raw);
    const back = button("重测上一个", { kind: "secondary", disabled: working || !taken });
    back.addEventListener("click", () => busy(back, () => this.post("/back")));
    const again = button("从头重测", { kind: "ghost", disabled: working || !taken });
    again.addEventListener("click", () => this.askToBegin("从头重测", "这次已经测得的读数都不再使用。"));
    this.head.append(again, back);
  }

  /** The software cannot tell the plate from weights before the first reading; the teacher looks. */
  askToBegin(title, text = "") {
    modal({
      title, body: h("div", text ? h("p", text) : null, h("p", "标定时开孔板会倾斜，挂着的砝码会掉落。请确认板已装好，砝码已全部取下。")),
      actions: [{ label: "取消", kind: "ghost" }, { label: "已取下砝码，开始", kind: "primary", submit: async () => { await this.post("/begin"); return true; } }],
    });
  }

  renderCurrent(node) {
    if (!this.overview) {
      node.append(h("p.note", "正在读取…"));
      return;
    }
    const { current, error } = this.overview;
    if (!current) {
      node.append(banner("warn", "传感器还没有标定", error || "老师完成标定后，学生才能读数。"));
      return;
    }
    const expired = current.days_left < 0;
    const scale = current.corrected
      ? h("span", FACTORS.map(([key, symbol], i) => [i ? "，" : "", tex(symbol), ` = ${num(current.scale[key], 4)}`]), h("span.note", `（${current.source?.join("、") || "学生"}测得）`))
      : "没有修正，按 1 计算";
    node.append(section("现在使用的标定", { aside: expired ? chip("warn", "已过期") : null }, table(["项目", "内容"], [
      ["标定日期", `${current.date}，${expired ? `已过期 ${-current.days_left} 天` : `还可使用 ${current.days_left} 天`}`],
      ["开孔板的质量", `${num(current.mass_g, 1)} g`], ["比例系数", scale]], { cls: "dtable-pairs" })));
  }

  renderIntro(node, real, ready, working) {
    const begin = button("开始标定", { kind: "primary", disabled: !ready || working });
    begin.addEventListener("click", () => this.askToBegin("开始标定"));
    node.append(section("重新标定", {},
      h("ol.steps", h("li", "装好开孔板，取下全部砝码。"), h("li", "机械臂依次转到 10 个位形，每个位形读一次数。"), h("li", "在板的中心孔挂 1 kg 砝码，再读一次数。")),
      h("p.note", "由这些读数求出传感器的坐标方向、零点，以及板的质量和质心。更换传感器、重新安装开孔板后都要重新标定。"),
      readinessBlock(this.app, real), h("div.mpage-actions", begin)));
  }

  renderSteps(node, { steps, next }) {
    const rows = steps.map((item, i) => [String(i + 1), item.title, ...CHANNELS.map(([, unit], axis) => fixed(item.raw?.[axis], unit === "N" ? 2 : 3))]);
    node.append(section("读数", {}, table(["", "位形", ...CHANNELS.map(([symbol, unit]) => ({ label: h("span", tex(symbol), ` (${unit})`), num: true }))], rows,
      { cls: "dtable-poses", rowClass: (row, i) => (steps[i].key === next ? "is-hl" : "") })));
  }

  renderResult(node, procedure, working) {
    if (procedure?.error) node.append(banner("warn", "这些读数不能用", `${procedure.error}。请查明原因后重测。`));
    if (!procedure?.rows) return;
    const { plate, rows, passed } = procedure;
    const store = button("采用", { kind: "primary", disabled: !passed || working });
    store.addEventListener("click", () => busy(store, async () => {
      await this.post("/store");
      toast("ok", "新的标定已采用");
    }));
    node.append(section("检查结果", {}, table(["项目", { label: "结果", num: true }, { label: "允许", num: true }, ""], rows.map((row) => [
      row.label, ...judged(row),
      row.passed ? chip("ok", "合格") : chip("warn", "不合格")]))),
    section("开孔板", {}, table(["质量", "质心", "安装角"], [[`${num(plate.mass_g, 1)} g`,
      `(${plate.centroid_mm.map((v) => fixed(v, 1)).join(", ")}) mm`, `${fixed(plate.psi0_deg, 2)}°`]])),
    ...(passed ? [] : [banner("warn", "有不合格的项目，不能采用", "请查明原因后重测。")]), h("div.mpage-actions", store));
  }

  renderStudents(node, working) {
    const list = this.overview?.students || [];
    const rows = list.map((item) => {
      const failed = item.findings.filter((row) => !row.passed && !String(row.key).endsWith("_scale"));
      const accept = button("采用", { kind: "secondary", disabled: working || !item.acceptable });
      accept.addEventListener("click", () => busy(accept, async () => {
        await this.post("/accept", { session: item.session });
        toast("ok", "已采用这一组的比例系数");
        await this.load();
      }));
      const action = item.used ? chip("ok", "使用中") : !item.current ? h("span.note", "板已重新标定") : failed.length || !item.acceptable
        ? h("span.note", failed.length ? `${failed.map((row) => row.label).join("、")}不合格` : "比例系数与 1 相差太大") : accept;
      return [item.date, item.students.join("、"), ...FACTORS.map(([key]) => num(item.scale[key], 4)), action];
    });
    node.append(section("学生的标定结果", {},
      list.length ? table(["日期", "学号", ...FACTORS.map(([, symbol]) => ({ label: tex(symbol), num: true })), ""], rows, { cls: "dtable-students" })
        : h("p.note", "还没有学生完成标定。"),
      list.length ? h("p.note", "采用后，以后的测量用这组比例系数修正读数。") : null));
  }
}
