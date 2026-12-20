// Step 8 报告 (spec §8): checklist, export (HTML, PDF via the shell, data ZIP) and a preview.

import { h, icon, clear, Region, chip, section, kv } from "./ui.js";
import { StepView } from "./exp_kinematics.js";

// The checklist and the preview contents come from the backend (snapshot.report_outline), the same
// outline the exported report is built from, so the two always match.
function outline(snap) {
  return Array.isArray(snap.report_outline) ? snap.report_outline : [];
}

export class ReportView extends StepView {
  mount() {
    this.app.layout("page");
    this.page = clear(this.app.dom.page);
    this.preview = new Region(h("div.report-page"));
    this.page.append(this.preview.node);
    this.f = this.frame("核对报告内容后导出，导出后可以打开和打印。");
    this.check = new Region(h("div"));
    this.files = new Region(h("div"));
    this.f.body.append(this.check.node, this.files.node);
  }

  update(snap) {
    const list = outline(snap);
    this.check.render([list], (node) => {
      const ul = h("ul.checklist.checklist-report");
      for (const item of list) {
        ul.append(h("li.ck", { dataset: { state: item.ok ? "ok" : "fail" } }, icon(item.ok ? "check" : "warning", 16),
          h("div.ck-body", h("div.ck-name", item.name), item.detail ? h("div.ck-msg", item.detail) : null)));
      }
      const done = list.filter((i) => i.ok).length;
      node.append(section("报告内容", { iconName: "report", aside: list.length ? chip(done === list.length ? "ok" : "warn", `${done} / ${list.length}`) : null }, ul));
    });
    this.files.render([snap.report, this.app.moving], (node) => this.renderFiles(node, snap.report));
    // The step's one action sits in the footer, as on every other step.
    const exported = !!snap.report?.files?.html;
    clear(this.f.foot).append(this.actionButton(exported ? "重新导出" : "导出报告", "正在导出…", {
      iconName: "download", kind: exported ? "secondary" : "primary", busyKey: "导出报告",
      onClick: () => this.app.post("/api/e2/report/export", {}),
    }));
    this.preview.render([snap.report?.files?.html, list, snap.session, snap.condition?.preset],
      (node) => this.renderPreview(node, snap, list));
  }

  renderFiles(node, report) {
    const files = report?.files || {};
    // Plain names only: no file names, paths or hashes.
    const link = (kind, label, href) => href
      ? h("a.file-row", { href, target: "_blank", rel: "noopener", download: kind === "html" ? undefined : "" },
        h("span.file-kind", kind.toUpperCase()), h("span.file-name", label), icon(kind === "html" ? "external" : "download", 15))
      : h("div.file-row.is-off", h("span.file-kind", kind.toUpperCase()), h("span.file-name", `${label}（暂不可用）`));
    node.append(section("导出", { iconName: "download" },
      files.html || files.zip ? h("div.file-list",
        link("html", "报告", files.html),
        link("pdf", "报告（打印版）", files.pdf),
        link("zip", "数据包", files.zip)) : h("p.field-hint", "导出后可以在这里打开报告。")));
  }

  renderPreview(node, snap, list) {
    const html = snap.report?.files?.html;
    if (html) {
      node.classList.add("has-frame");
      node.append(h("div.report-frame-head", icon("file", 15), h("span", "报告预览"), h("a.btn.btn-ghost.btn-sm", { href: html, target: "_blank", rel: "noopener" }, icon("external", 14), h("span", "新窗口打开"))),
        h("iframe.report-frame", { src: html, title: "报告预览" }));
      return;
    }
    node.classList.remove("has-frame");
    const s = snap.session || {};
    const c = snap.condition;
    const sheet = h("article.sheet",
      h("div.sheet-top", h("span", "机械臂理论力学实验平台"), h("span", "实验报告 · 预览")),
      h("h1.sheet-title", "实验二（运动学）"),
      h("p.sheet-sub", "多关节机械臂上给定点的位置、速度与加速度测量实验"),
      h("div.sheet-cover", kv([
        ["日期", (s.started_at || "").slice(0, 10) || "—"],
        ["学号", (s.students || []).join("、") || "—"],
        ["工况", c ? c.preset : "—"],
      ])),
      h("ol.sheet-toc", list.map((item, i) => h("li", { dataset: { ok: String(item.ok) } },
        h("span.toc-num", String(i + 1)), h("span.toc-name", item.name), h("span.toc-dots"), h("span.toc-detail", item.detail || ""),
        icon(item.ok ? "check" : "minus", 14, "toc-ico")))),
      h("div.sheet-foot", "导出后此处显示完整报告。"));
    node.append(sheet);
  }
}
