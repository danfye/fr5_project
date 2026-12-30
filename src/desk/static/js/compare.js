// Step 7 三方对照 (spec §7): theory is the baseline; simulation and measurement are compared
// with it. One physical quantity per tab: magnitude panel on top, error panel (log axis,
// black limit lines) below; the largest errors and the student's analysis are at the side.

import { h, clear, Region, button, busy, banner, segmented, tabs, table, measure, limit, num, section, toast } from "./ui.js";
import { lineChart, dataList, destroyCharts } from "./charts.js";
import { StepView } from "./step_view.js";

const QUANTITIES = [
  { key: "position", tab: "位置", name: "位移 |Δr|", digits: 2 },
  { key: "velocity", tab: "速度", name: "速度 |v|", digits: 2 },
  { key: "acceleration", tab: "加速度", name: "加速度 |a|", digits: 1 },
];

const Y_WIDTH = 60;     // both panels, so that their time axes line up

/**
 * The page of the comparison: what is compared at the left; the errors and the student's analysis at the
 * side. An experiment draws the page (load, renderHead) and the errors (renderSide, once per sideKey).
 */
export class CompareBase extends StepView {
  get intro() {
    return "把仿真和实测结果与理论比较，分析误差的来源。";
  }

  mount() {
    this.app.layout("page");
    this.page = clear(this.app.dom.page);
    this.head = new Region(h("div.cmp-head"));
    this.plots = h("div.cmp-plots");
    this.page.append(h("div.cmp", this.head.node, this.plots));

    this.f = this.frame(this.intro);
    this.side = new Region(h("div"));
    this.analysisText = this.snap.compare?.analysis || "";
    this.area = h("textarea.textarea", { rows: window.innerHeight > 900 ? 8 : 5, "aria-label": "误差分析" });
    this.area.value = this.analysisText;
    this.area.addEventListener("input", () => this.renderFoot());
    this.f.body.append(this.side.node, section("误差分析", {},
      h("p.note", "写出各项误差的主要来源，并说明误差大小是否合理。"), this.area));
    this.load();
  }

  update(snap) {
    const cmp = snap.compare;
    this.renderHead();
    this.side.render([this.sideKey(cmp), this.overtaken(cmp)], (node) => this.renderSide(node, cmp));
    const saved = cmp?.analysis || "";
    if (saved !== this.analysisText) {
      // Another save arrived: take it over unless the student has typed something newer.
      if (this.area.value === this.analysisText) this.area.value = saved;
      this.analysisText = saved;
    }
    this.renderFoot();
  }

  /** The saved analysis was written for other data than those shown now. */
  overtaken(cmp) {
    return !!cmp?.analysis && !cmp.analysis_done;
  }

  /** One action at a time: save the analysis while it has changes, then go on to the report. */
  renderFoot() {
    clear(this.f.foot);
    const text = this.area.value.trim();    // the backend stores it trimmed
    if (text && text === this.analysisText.trim() && this.snap.compare?.analysis_done) {
      this.f.foot.append(this.nextButton("下一步：报告", "report"));
      return;
    }
    const save = button("保存误差分析", { kind: "primary", cls: "btn-block", disabled: !text || !this.snap.compare });
    save.addEventListener("click", () => busy(save, async () => {
      await this.post("/compare/analysis", { text });
    }));
    this.f.foot.append(save);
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
        node.append(h("div.cmp-runs", h("span", "实测数据"),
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
    const top = h("div.cmp-top");
    const bottom = h("div.cmp-bottom");
    clear(this.plots).append(h("div.cmp-charts", top, bottom));
    if (!s || !curve) {
      if (this.snap.compare?.run == null) top.append(h("div.chart-empty", "没有可以对照的实测数据"));
      return;
    }
    const unit = curve.unit;
    const main = [
      { label: "理论", values: curve.theory, style: "theory", unit },
      curve.simulation ? { label: "仿真", values: curve.simulation, style: "simulation", unit } : null,
      curve.measured ? { label: "实测", values: curve.measured, style: "measured", unit } : null,
    ].filter(Boolean);
    const list = dataList(s.time_s, main.slice(), {
      unit, digits: q.digits, onPick: (t) => [this.mainChart, this.errChart, list].forEach((part) => part.setMarker(t)),
    });
    this.plots.append(list.node);
    (curve.others || []).forEach((values, i) => main.push({ label: `第 ${s.other_runs[i]} 次实测`, values, style: "other", unit }));
    this.mainChart = lineChart(`${this.prefix}main`, top, {
      x: s.time_s, series: main, yLabel: `J4 ${q.name} (${unit})`, unit, digits: q.digits, sync: "cmp", xLabel: "", yWidth: Y_WIDTH, marks: list.marks,
    });

    // Legend order follows the main panel: 仿真 before 实测. An RMS limit is compared with the RMS
    // over the whole run, not with each point, so its label says so.
    const errSeries = [
      curve.error_sim ? { label: "仿真误差", values: curve.error_sim, style: "simulation", unit } : null,
      curve.error_meas ? { label: "实测误差", values: curve.error_meas, style: "measured", unit } : null,
    ].filter(Boolean);
    const rms = curve.statistic_meas === "rms";
    const thresholds = [
      curve.threshold_sim != null ? { value: curve.threshold_sim, kind: "sim", label: `仿真允许 ${limit(curve.threshold_sim, unit)}` } : null,
      curve.threshold_meas != null ? { value: curve.threshold_meas, kind: "meas", label: `实测允许 ${limit(curve.threshold_meas, unit)}${rms ? "（均方根）" : ""}` } : null,
    ].filter(Boolean);
    this.errChart = lineChart(`${this.prefix}error`, bottom, {
      x: s.time_s, series: errSeries, thresholds, log: true, yLabel: `误差 (${unit})`, unit, sync: "cmp", yWidth: Y_WIDTH,
    });
  }

  /** Position, velocity and acceleration as rows; simulation and measurement as columns. */
  renderSide(node, cmp) {
    if (this.overtaken(cmp)) {
      node.append(section(null, {}, banner("info", `现在对照的是第 ${cmp.run} 次运行`, "请检查下面的误差分析是否仍然合适，然后重新保存。")));
    }
    if (!cmp?.rows?.length) return;
    const cell = (r) => (r
      ? h("div.err", { dataset: { state: r.passed === false ? "over" : "ok" } },
        h("span.err-value", measure(r.value, r.unit)),
        h("span.err-limit", r.passed == null ? "不作判定" : `${r.passed ? "允许" : "超过"} ${limit(r.threshold, r.unit)}`))
      : "—");
    const pick = (source, quantity) => cmp.rows.find((r) => r.source === source && String(r.quantity).replace(source, "") === quantity);
    const rows = QUANTITIES.map((q) => [q.tab, cell(pick("仿真", q.tab)), cell(pick("实测", q.tab))]);
    node.append(section("与理论的误差", {},
      table(["J4", { label: "仿真", num: true }, { label: "实测", num: true }], rows, { cls: "dtable-err" }),
      h("p.note", "百分比以理论最大值为准。实测的速度和加速度取均方根误差，其余取最大误差。"),
      cmp.lag?.value != null ? cmp.rows.filter((r) => r.passed === null).map((r) => h("p.note", `${r.note}。`)) : null,
      !cmp.lag ? null
        : cmp.lag.value == null
          ? banner("warn", "实测与理论的时间没有对上", "实测误差不作判定，建议重新运行一次。")
          : cmp.lag.passed === false
            ? banner("warn", `实测比理论滞后 ${num(cmp.lag.value, 0)} ms，超出正常范围`, "这次运行的数据可能有问题，建议重新运行一次。")
            : h("p.note", `实测比理论滞后 ${num(cmp.lag.value, 0)} ms，曲线已按此对齐。`)));
  }
}
