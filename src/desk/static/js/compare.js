// Step 7 三方对照 (spec §7): theory is the baseline; simulation and measurement are compared
// with it. One physical quantity per tab: magnitude panel on top, error panel (log axis,
// black threshold lines) below, the judgement strip above and the detail table at the side.

import { h, icon, clear, Region, button, busy, banner, chip, passChip, segmented, tabs, table, measure, measureNum, section, toast } from "./ui.js";
import { lineChart, destroyCharts } from "./charts.js";
import { StepView } from "./exp_kinematics.js";

const QUANTITIES = [
  { key: "position", tab: "位置", name: "位移 |Δr|", digits: 2 },
  { key: "velocity", tab: "速度", name: "速度 |v|", digits: 2 },
  { key: "acceleration", tab: "加速度", name: "加速度 |a|", digits: 1 },
];

export class CompareView extends StepView {
  constructor(app, key) {
    super(app, key);
    this.quantity = "velocity";
  }

  mount() {
    this.app.layout("page");
    this.page = clear(this.app.dom.page);
    this.head = new Region(h("div.cmp-head"));
    this.strip = new Region(h("div.cmp-strip"));
    this.chartCard = h("div.card.cmp-card");
    this.page.append(h("div.cmp", this.head.node, this.strip.node, this.chartCard));

    this.f = this.frame("理论为基线。实测按估计滞后对齐，加速度由局部二次拟合得到。");
    this.side = new Region(h("div"));
    this.analysis = h("div");
    this.f.body.append(this.side.node, this.analysis);
    this.analysisText = this.snap.compare?.analysis || "";
    this.renderAnalysis();
    this.load();
  }

  unmount() {
    destroyCharts(this.prefix);
    super.unmount();
  }

  async load() {
    const run = this.snap.compare?.run;
    this.loadedRun = run;
    this.series = run != null ? await this.app.series("compare") : null;
    if (!this.app.isMounted(this)) return;
    this.renderCharts();
  }

  update(snap) {
    const cmp = snap.compare;
    if (cmp?.run !== this.loadedRun) this.load();
    this.head.render([cmp?.run, snap.condition?.fingerprint, snap.condition?.preset, snap.real?.runs, this.app.moving], (node) => this.renderHead(node));
    this.strip.render([cmp?.judgements, cmp?.lag], (node) => this.renderStrip(node, cmp));
    this.side.render([cmp?.rows], (node) => this.renderSide(node, cmp));
    if (!this.dirty && (cmp?.analysis || "") !== this.analysisText) {
      this.analysisText = cmp?.analysis || "";
      this.renderAnalysis();
    }
    clear(this.f.foot);
    this.f.foot.append(this.nextButton("下一步：报告", "report"));
  }

  lockTarget(reason) {
    return /误差分析/.test(reason) ? () => this.analysis.querySelector("textarea") : null;
  }

  renderHead(node) {
    const snap = this.snap;
    const c = snap.condition;
    const runs = (snap.real?.runs || []).filter((r) => r.outcome === "completed");
    const current = snap.compare?.run;
    const selector = runs.length
      ? segmented(runs.map((r) => ({ value: r.index, label: `第 ${r.index} 次`, title: `${r.started_at || ""} · 滞后 ${r.lag_ms ?? "—"} ms` })), current,
        (value) => this.app.post("/api/e2/compare/select", { run: value }).catch((e) => toast("warn", e.message)))
      : h("span.muted", "没有完整的实机运行");
    node.append(
      h("div.cmp-title",
        h("h2", "三方对照"),
        h("div.cmp-meta",
          h("span", "实验二"),
          h("span.sep"),
          h("span", `工况 ${c?.preset || "—"}`),
          h("span.sep"),
          h("span", current != null ? `实机第 ${current} 次` : "未选运行"))),
      h("div.cmp-runs", h("span.cmp-runs-label", "选用运行"), selector));
  }

  renderStrip(node, cmp) {
    const js = cmp?.judgements || [];
    const find = (key) => js.find((j) => j.key === key);
    const sims = js.filter((j) => String(j.key).startsWith("simulation"));
    const simWorst = sims.length ? sims.reduce((a, b) => ((b.value ?? 0) > (a.value ?? 0) ? b : a)) : null;
    const tiles = [
      { label: "位置", j: find("measured_position"), stat: "max", hint: "实测位置 max‖Δp‖" },
      { label: "速度", j: find("measured_velocity"), stat: "RMS/峰值", hint: "实测速度 RMS / 理论峰值" },
      { label: "加速度", j: find("measured_acceleration"), stat: "RMS/峰值", hint: "实测加速度 RMS / 理论峰值" },
      { label: "仿真", j: simWorst && { ...simWorst, passed: sims.every((s) => s.passed) }, stat: "三项最大", hint: "仿真三项 max / 峰值中最大的一项" },
      { label: "滞后", j: cmp?.lag, stat: "估计", range: "0–150 ms", hint: "实测相对理论的估计滞后" },
    ];
    node.append(h("div.strip-title", icon("flag", 15), "判定汇总"));
    for (const tile of tiles) {
      const j = tile.j;
      const state = !j ? "idle" : j.passed ? "ok" : "warn";
      node.append(h("div.tile", { dataset: { state }, title: [tile.hint, j?.note].filter(Boolean).join("\n") },
        h("div.tile-head", h("span.tile-label", tile.label), j ? passChip(j.passed, "合格", tile.label === "滞后" ? "异常" : "超差") : chip("idle", "无数据")),
        h("div.tile-value", h("span", j ? measureNum(j.value, j.unit) : "—"), h("span.tile-unit", j?.unit || "")),
        h("div.tile-sub", tile.range ? `${tile.stat} · ${tile.range}` : j ? `${tile.stat} ≤ ${measure(j.threshold, j.unit)}` : tile.stat)));
    }
  }

  renderCharts() {
    destroyCharts(this.prefix);
    const card = clear(this.chartCard);
    const s = this.series;
    const q = QUANTITIES.find((x) => x.key === this.quantity);
    const curve = s?.curves?.[this.quantity];
    const head = tabs(QUANTITIES.map((x) => ({ key: x.key, label: x.tab, icon: "chart" })), this.quantity, (key) => {
      this.quantity = key;
      this.renderCharts();
    }, { extra: curve ? h("span.muted", `J4 ${q.name}：理论为基线`) : null });
    const top = h("div.cmp-top");
    const bottom = h("div.cmp-bottom");
    card.append(head, h("div.cmp-plots", top, h("div.cmp-divider"), bottom));
    if (!s || !curve) {
      top.append(h("div.chart-empty", this.snap.compare?.run == null ? "选择一次完整的实机运行后显示对照" : "对照数据载入中"));
      return;
    }
    const unit = curve.unit;
    const main = [
      { label: "理论（基点法）", values: curve.theory, style: "theory", unit },
      curve.simulation ? { label: "仿真", values: curve.simulation, style: "simulation", unit } : null,
      curve.measured ? { label: `实测（第 ${this.snap.compare.run} 次，已对齐）`, values: curve.measured, style: "measured", unit } : null,
    ].filter(Boolean);
    const others = s.others?.[this.quantity] || [];
    others.forEach((o, i) => main.push({ label: i === 0 ? "其他运行" : `其他运行 ${i + 1}`, values: o, style: "other", unit }));
    this.mainChart = lineChart(`${this.prefix}main`, top, {
      x: s.time_s, series: main, yLabel: `J4 ${q.name} (${unit})`, unit, digits: q.digits, sync: "cmp", xLabel: "",
    });

    const js = this.snap.compare?.judgements || [];
    const jm = js.find((j) => j.key === `measured_${this.quantity}`);
    const jsim = js.find((j) => j.key === `simulation_${this.quantity}`);
    // Short legend (values and verdicts are in the strip and the detail table); the unit is on the axis.
    // Legend order follows the main panel: 仿真 before 实测. An RMS limit is compared with the RMS
    // over the whole run, not with each point, so its label says so.
    const errSeries = [
      curve.error_sim ? { label: "仿真误差", values: curve.error_sim, style: "simulation", unit } : null,
      curve.error_meas ? { label: "实测误差", values: curve.error_meas, style: "measured", unit } : null,
    ].filter(Boolean);
    const rms = curve.statistic_meas === "rms";
    const thresholds = [
      curve.threshold_sim != null ? { value: curve.threshold_sim, kind: "sim", label: `仿真判据 max ≤ ${measure(curve.threshold_sim, unit)}` } : null,
      curve.threshold_meas != null ? { value: curve.threshold_meas, kind: "meas", label: `实测判据 ${rms ? "RMS" : "max"} ≤ ${measure(curve.threshold_meas, unit)}${rms ? "（与整体 RMS 比较）" : ""}` } : null,
    ].filter(Boolean);
    this.errChart = lineChart(`${this.prefix}error`, bottom, {
      x: s.time_s, series: errSeries, thresholds, log: true, yLabel: `误差 (${unit})`, unit, sync: "cmp",
      empty: "没有误差数据",
    });
  }

  renderSide(node, cmp) {
    const STAT = { "rms/peak": "RMS/峰值", "max/peak": "max/峰值", max: "max", rms: "RMS", lag: "估计值" };
    const withUnit = (v, unit) => h("span", measureNum(v, unit), unit ? h("span.u", unit) : null);
    const mark = (passed) => (passed === null || passed === undefined
      ? h("span.pmark", { dataset: { state: "idle" }, title: "未判定" }, "—")
      : h("span.pmark", { dataset: { state: passed ? "ok" : "warn" }, title: passed ? "合格" : "超差" }, icon(passed ? "check" : "warning", 14), passed ? "合格" : "超差"));
    const rows = (cmp?.rows || []).map((r) => [
      h("div.dq", h("span.dq-name", r.source && !String(r.quantity).startsWith(r.source) ? `${r.source}${r.quantity}` : r.quantity),
        h("span.dq-stat", STAT[r.statistic] || r.statistic)),
      withUnit(r.value, r.unit), withUnit(r.threshold, r.unit), mark(r.passed)]);
    node.append(section("明细", { iconName: "table" },
      rows.length ? table(["量 · 指标", { label: "数值", num: true }, { label: "阈值", num: true }, "判定"], rows, { cls: "dtable-detail" })
        : h("div.empty-line", icon("info", 16), "暂无判定")));
  }

  renderAnalysis() {
    clear(this.analysis);
    const area = h("textarea.textarea", {
      rows: 7, placeholder: "例：实测速度误差主要来自……；加速度在两端偏大是因为……",
      "aria-label": "误差分析",
    });
    area.value = this.analysisText;
    const count = h("span.char-count", `${area.value.length} 字`);
    const save = button("保存分析", { kind: "primary", iconName: "check", disabled: true });
    area.addEventListener("input", () => {
      this.dirty = area.value !== (this.snap.compare?.analysis || "");
      save.disabled = !this.dirty || !area.value.trim();
      count.textContent = `${area.value.length} 字`;
    });
    save.addEventListener("click", () => busy(save, async () => {
      await this.app.post("/api/e2/compare/analysis", { text: area.value });
      this.dirty = false;
      this.analysisText = area.value;
      this.renderAnalysis();
      toast("ok", "误差分析已保存");
    }));
    const saved = (this.snap.compare?.analysis || "").trim();
    this.analysis.append(section("误差分析", { iconName: "pencil", aside: saved ? chip("ok", "已保存", "check") : chip("warn", "未填写") },
      h("p.field-hint", "说明各项误差的来源，以及大小是否合理。"),
      area,
      h("div.ta-foot", count, save)));
  }
}
