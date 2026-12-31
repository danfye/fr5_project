// Step 三方对照 (spec §7): simulation and measurement are compared with the theory. One physical quantity per tab:
// the values with their data list above, the errors (log axis, black limit lines) with theirs below; the largest
// errors are at the side, with what the report has to say about them.

import { h, clear, Region, banner, caption, segmented, tabs, table, measure, limit, num, section, toast, SOURCES } from "./ui.js";
import { lineChart, dataList, destroyCharts } from "./charts.js";
import { StepView } from "./step_view.js";

const QUANTITIES = [
  { key: "position", tab: "位移", name: "位移 |Δr|", digits: 2 },
  { key: "velocity", tab: "速度", name: "速度 |v|", digits: 2 },
  { key: "acceleration", tab: "加速度", name: "加速度 |a|", digits: 1 },
];

const Y_WIDTH = 60;     // both panels, so that their time axes line up

/**
 * The page of the comparison: the figures on the page, the errors in the text beside them. An experiment draws the page
 * (load, renderHead) and the errors (renderSide, once per sideKey), and names what the report should discuss.
 */
export class CompareBase extends StepView {
  get intro() {
    return "以理论计算值为准，看仿真计算值和实验测量值相差多少。";
  }

  get questions() {
    return ["位移、速度、加速度中哪一项的误差最大，为什么？", "误差主要出现在运动的哪一段？", "测量滞后对误差有什么影响？"];
  }

  mount() {
    this.app.layout("page");
    this.page = clear(this.app.dom.page);
    this.head = new Region(h("div.cmp-head"));
    this.plots = h("div.cmp-plots");
    this.page.append(h("div.cmp", this.head.node, this.plots));

    this.f = this.frame(this.intro);
    this.side = new Region(h("div"));
    this.f.body.append(this.side.node,
      section("误差分析", {}, h("p", "写实验报告时，请分析："), h("ol.steps", this.questions.map((text) => h("li", text)))));
    this.load();
  }

  update(snap) {
    const cmp = snap.compare;
    this.renderHead();
    this.side.render([this.sideKey(cmp)], (node) => this.renderSide(node, cmp));
    clear(this.f.foot).append(this.nextButton("下一步：实验结果汇总", "report"));
  }

  /** Two charts under each other, each with its caption and its data list at the right; returns the hosts of the charts. */
  grid(upper, lower, names, first) {
    const [top, bottom] = [h("div.cmp-top"), h("div.cmp-bottom")];
    const [above, below] = names.map((name, i) => caption("图", this.figNo(first + i), name));
    this.plots.append(h("div.cmp-grid", top, upper.node, above, bottom, lower.node, below));
    return [top, bottom];
  }
}

export class CompareView extends CompareBase {
  constructor(app, key) {
    super(app, key);
    this.quantity = "velocity";
  }

  async load() {
    const run = this.snap.compare?.run;
    this.loadedRun = run;
    this.series = run != null ? await this.app.series("compare") : null;
    if (!this.app.isMounted(this)) return;
    this.renderCharts();
  }

  update(snap) {
    if (snap.compare?.run !== this.loadedRun) this.load();
    super.update(snap);
  }

  sideKey(cmp) {
    return [cmp?.rows, cmp?.lag, cmp?.run];
  }

  renderHead() {
    const snap = this.snap;
    const runs = (snap.real?.runs || []).filter((r) => r.outcome === "completed");
    this.head.render([this.quantity, runs.map((r) => r.index), snap.compare?.run], (node) => {
      node.append(tabs(QUANTITIES.map((x) => ({ key: x.key, label: x.tab })), this.quantity, (key) => {
        this.quantity = key;
        this.renderHead();
        this.renderCharts();
      }));
      if (runs.length > 1) {
        node.append(h("div.cmp-runs", h("span", "测量数据"),
          segmented(runs.map((r) => ({ value: r.index, label: `第 ${r.index} 次` })), snap.compare?.run,
            (value) => this.post("/compare/select", { run: value }).catch((e) => toast("warn", e.message)))));
      }
    });
  }

  renderCharts() {
    destroyCharts(this.prefix);
    const s = this.series;
    const q = QUANTITIES.find((x) => x.key === this.quantity);
    const curve = s?.curves?.[this.quantity];
    clear(this.plots);
    if (!s || !curve) {
      if (this.snap.compare?.run == null) this.plots.append(h("div.chart-empty", "没有可以对照的测量数据"));
      return;
    }
    const unit = curve.unit;
    const main = [
      { label: SOURCES.theory, values: curve.theory, style: "theory", unit },
      curve.simulation ? { label: SOURCES.simulation, values: curve.simulation, style: "simulation", unit } : null,
      curve.measured ? { label: SOURCES.measured, values: curve.measured, style: "measured", unit } : null,
    ].filter(Boolean);
    const parts = [];
    const onPick = (t) => parts.forEach((part) => part.setMarker(t));
    const list = dataList(s.time_s, main.slice(), { unit, digits: q.digits, onPick });
    (curve.others || []).forEach((values, i) => main.push({ label: `第 ${s.other_runs[i]} 次测量`, values, style: "other", unit }));
    // Legend order follows the main panel: simulation before measurement. An RMS limit is compared with the RMS
    // over the whole run, not with each point, so its label says so.
    const errSeries = [
      curve.error_sim ? { label: "仿真计算误差", values: curve.error_sim, style: "simulation", unit } : null,
      curve.error_meas ? { label: "实验测量误差", values: curve.error_meas, style: "measured", unit } : null,
    ].filter(Boolean);
    const errors = dataList(s.time_s, errSeries, { unit, digits: q.digits + 1, onPick, title: "误差列表" });
    const [top, bottom] = this.grid(list, errors, [`J4 的${q.tab}`, `${q.tab}的误差`], 1 + 2 * QUANTITIES.indexOf(q));
    const rms = curve.statistic_meas === "rms";
    const thresholds = [
      curve.threshold_sim != null ? { value: curve.threshold_sim, kind: "sim", label: `仿真计算允许 ${limit(curve.threshold_sim, unit)}` } : null,
      curve.threshold_meas != null ? { value: curve.threshold_meas, kind: "meas", label: `实验测量允许 ${limit(curve.threshold_meas, unit)}${rms ? "（均方根）" : ""}` } : null,
    ].filter(Boolean);
    parts.push(list, errors, lineChart(`${this.prefix}main`, top, {
      x: s.time_s, series: main, yLabel: `J4 ${q.name} (${unit})`, unit, digits: q.digits, sync: "cmp", xLabel: "", yWidth: Y_WIDTH, marks: list.marks,
    }), lineChart(`${this.prefix}error`, bottom, {
      x: s.time_s, series: errSeries, thresholds, log: true, yLabel: `误差 (${unit})`, unit, sync: "cmp", yWidth: Y_WIDTH,
    }));
  }

  /** Position, velocity and acceleration as rows; simulation and measurement as columns. */
  renderSide(node, cmp) {
    if (!cmp?.rows?.length) return;
    const cell = (r) => (r
      ? h("div.err", { dataset: { state: r.passed === false ? "over" : "ok" } },
        h("span.err-value", measure(r.value, r.unit)),
        h("span.err-limit", r.passed == null ? "不作判定" : `${r.passed ? "允许" : "超过"} ${limit(r.threshold, r.unit)}`))
      : "—");
    const pick = (source, quantity) => cmp.rows.find((r) => r.source === source && String(r.quantity).replace(source, "") === quantity);
    const rows = QUANTITIES.map((q) => [q.tab, cell(pick("仿真", q.tab)), cell(pick("实测", q.tab))]);
    node.append(section("与理论计算值的误差", {},
      table(["J4", { label: SOURCES.simulation, num: true }, { label: SOURCES.measured, num: true }], rows, { cls: "dtable-err" }),
      h("p.note", "百分比以理论计算值的最大值为准。测量的速度和加速度取均方根误差，其余取最大误差。"),
      cmp.lag?.value != null ? cmp.rows.filter((r) => r.passed === null).map((r) => h("p.note", `${r.note}。`)) : null,
      !cmp.lag ? null
        : cmp.lag.value == null
          ? banner("warn", "测量与理论的时间没有对上", "测量误差不作判定，建议重新运行一次。")
          : cmp.lag.passed === false
            ? banner("warn", `测量比理论滞后 ${num(cmp.lag.value, 0)} ms，超出正常范围`, "这次运行的数据可能有问题，建议重新运行一次。")
            : h("p.note", `测量比理论滞后 ${num(cmp.lag.value, 0)} ms，曲线已按此对齐。`)));
  }
}
