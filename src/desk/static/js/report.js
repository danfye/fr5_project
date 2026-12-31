// The last step 实验结果汇总 (spec §8): the data and curves of the three results as they will be exported, and the
// export with its files: everything in one zip, the tables for Excel, and the page as PDF (printed by the shell).

import { h, icon, clear, Region, section } from "./ui.js";
import { StepView, route } from "./step_view.js";

const numbers = (text) => text.split(/[\s,，、;；]+/).filter(Boolean);

export class ReportView extends StepView {
  mount() {
    this.app.layout("page");
    this.preview = new Region(h("div.report-page"));
    clear(this.app.dom.page).append(this.preview.node);
    this.f = this.frame("这里汇总了数据和曲线图，导出后用来写实验报告。");
    this.files = new Region(h("div"));
    this.students = h("textarea.textarea", { rows: 2, spellcheck: "false", "aria-label": "学号" });
    this.students.value = this.snap.students.join("\n");
    this.students.addEventListener("change", () => this.saveStudents().catch(() => {}));
    this.f.body.append(section("学号（选填）", {}, this.students, h("p.note", "填写后会印在结果上。多人一组时每行填一个。")), this.files.node);
  }

  update(snap) {
    this.preview.render([snap.condition?.fingerprint, snap.compare, snap.students, snap.session?.id],
      (node) => node.append(h("iframe.report-frame", { src: `${route(this.app, "/results/page")}?r=${snap.revision ?? 0}`, title: "实验结果汇总" })));
    this.files.render([snap.report], (node) => this.renderFiles(node, snap.report));
    const exported = !!snap.report?.files?.zip;
    clear(this.f.foot).append(this.actionButton(exported ? "重新导出" : "导出数据", "正在导出…", {
      kind: exported ? "secondary" : "primary", busyKey: "导出数据", onClick: async () => {
        await this.saveStudents();
        await this.post("/results/export");
      },
    }));
  }

  async saveStudents() {
    const students = numbers(this.students.value);
    if (JSON.stringify(students) !== JSON.stringify(this.snap.students)) await this.app.post("/api/students", { students });
  }

  renderFiles(node, report) {
    const row = (name, what, href) => h(href ? "a.file-row" : "div.file-row", href ? { href, download: "" } : {},
      h("span", h("span.file-name", name), h("span.file-what", what)), href ? icon("chevronRight", 14) : null);
    const files = report?.files;
    if (!files?.zip) {
      node.append(section("导出的内容", {}, h("div.file-list",
        row("数据表", "Excel 文件，工况、三种计算值和误差"), row("曲线图", "图片，可以打印后贴在报告里"), row("结果汇总", "PDF 文件，与右边的内容相同"))));
      return;
    }
    // The software window prints the PDF after the export; the page opened in a browser has the same as HTML.
    const page = { pending: row("结果汇总", "正在生成 PDF…"), failed: row("结果汇总", "PDF 没有生成，请重新导出"),
      done: row("结果汇总", "PDF 文件", files.pdf) }[report.pdf] || row("结果汇总", "网页文件", files.html);
    node.append(section("保存到 U 盘", {}, h("div.file-list",
      row("全部数据", "压缩包，包括数据表、曲线图和结果汇总", files.zip), row("数据表", "Excel 文件", files.xlsx), page),
    h("p.note", "换一组做实验时，请点右上角的「重新开始」。")));
  }
}
