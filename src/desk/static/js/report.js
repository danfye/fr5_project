// Step 8 报告 (spec §8): the report as it will be exported, and the export with its files
// (PDF via the shell, HTML without it, data ZIP).

import { h, icon, clear, Region, banner, section } from "./ui.js";
import { StepView } from "./exp_kinematics.js";

export class ReportView extends StepView {
  mount() {
    this.app.layout("page");
    this.preview = new Region(h("div.report-page"));
    clear(this.app.dom.page).append(this.preview.node);
    this.f = this.frame("检查报告内容，确认后导出。");
    this.files = new Region(h("div"));
    this.f.body.append(this.files.node);
  }

  update(snap) {
    // The preview is the report itself; it changes only with what the report is made of.
    const list = Array.isArray(snap.report_outline) ? snap.report_outline : [];
    this.preview.render([list, snap.condition?.fingerprint, snap.compare?.run, snap.compare?.analysis],
      (node) => node.append(h("iframe.report-frame", { src: `/api/e2/report/preview?r=${snap.revision ?? 0}`, title: "实验报告" })));
    this.files.render([snap.report?.files, list], (node) => this.renderFiles(node, snap.report?.files, list));
    const exported = !!snap.report?.files?.html;
    clear(this.f.foot).append(this.actionButton(exported ? "重新导出" : "导出报告", "正在导出…", {
      kind: exported ? "secondary" : "primary", busyKey: "导出报告", onClick: () => this.app.post("/api/e2/report/export", {}),
    }));
  }

  renderFiles(node, files, list) {
    const missing = list.filter((item) => !item.ok).map((item) => item.name);
    if (missing.length) node.append(section(null, {}, banner("warn", "报告还不完整", `缺少：${missing.join("、")}`)));
    if (!files?.html) return;
    const link = (label, href) => (href ? h("a.file-row", { href, download: "" }, h("span", label), icon("chevronRight", 14)) : null);
    // The software window prints the PDF; the page opened in a browser has the same report as HTML.
    const inShell = !!this.snap.real?.shell_attached;
    node.append(section("已导出", {}, h("div.file-list",
      link("PDF 报告", files.pdf), inShell ? null : link("网页报告", files.html), link("实验数据", files.zip))));
  }
}
