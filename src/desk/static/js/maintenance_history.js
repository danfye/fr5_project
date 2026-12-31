// 历史数据 in maintenance mode, for the teacher: the experiments recorded on this computer, their results, a zip of
// the results or of all data to take away, and deletion.

import { h, clear, button, busy, chip, modal, paperFrame, section, segmented, table, toast } from "./ui.js";
import * as link from "./link.js";

const BASE = "/api/maintenance/history";
const NAMES = { e1: "实验一", e2: "实验二", e3: "实验三" };

function size(bytes) {
  const mb = bytes / 1e6;
  if (mb >= 1000) return `${(mb / 1000).toFixed(1)} GB`;
  return mb < 0.1 ? "< 0.1 MB" : `${mb.toFixed(1)} MB`;
}

export class HistoryPage {
  constructor(root) {
    this.root = root;
    this.filter = { experiment: "", day: "", text: "" };
    this.chosen = new Set();
  }

  async load() {
    this.show(await link.get(BASE));
  }

  show(data) {
    this.data = data;
    const there = new Set(data.sessions.map((item) => item.id));
    this.chosen = new Set([...this.chosen].filter((id) => there.has(id)));
    if (this.filter.day && !this.days().includes(this.filter.day)) this.filter.day = "";
    this.render();
  }

  days() {
    return [...new Set(this.data.sessions.map((item) => item.started.slice(0, 10)))];
  }

  shown() {
    const { experiment, day, text } = this.filter;
    return this.data.sessions.filter((item) => (!experiment || item.experiment === experiment) && (!day || item.started.startsWith(day))
      && (!text || item.students.some((name) => name.includes(text))));
  }

  render() {
    const { sessions, free_bytes: free } = this.data;
    this.actions = h("div.mpage-actions");
    this.list = h("div");
    const total = sessions.reduce((sum, item) => sum + item.bytes, 0);
    clear(this.root).append(h("div.mpage-head",
      h("div", h("h2", "历史数据"), h("p.note", sessions.length ? `共 ${sessions.length} 次实验，占 ${size(total)}，磁盘还可用 ${size(free)}` : "这台电脑上还没有实验记录")),
      this.actions));
    if (!sessions.length) return;
    this.root.append(this.renderFilter(), this.list);
    this.renderList();
  }

  renderFilter() {
    const set = (key, value) => {
      this.filter[key] = value;
      this.renderList();
    };
    const kinds = h("div");
    const showKinds = () => clear(kinds).append(segmented([{ value: "", label: "全部" }, ...Object.entries(NAMES).map(([value, label]) => ({ value, label }))],
      this.filter.experiment, (value) => { set("experiment", value); showKinds(); }));
    showKinds();
    const day = h("select.input", { "aria-label": "日期" }, h("option", { value: "" }, "全部日期"),
      this.days().map((value) => h("option", { value, selected: value === this.filter.day }, value)));
    day.addEventListener("change", () => set("day", day.value));
    const text = h("input.input", { type: "text", placeholder: "按学号查找", value: this.filter.text, spellcheck: "false", autocomplete: "off", "aria-label": "学号" });
    text.addEventListener("input", () => set("text", text.value.trim()));
    return h("div.mfilter", kinds, day, text);
  }

  /** What is chosen but filtered out does not count: the buttons act on what can be seen. */
  picked() {
    return this.shown().filter((item) => this.chosen.has(item.id));
  }

  renderList() {
    const shown = this.shown();
    const pick = (ids, on) => {
      for (const id of ids) this.chosen[on ? "add" : "delete"](id);
      this.renderList();
    };
    const box = (checked, label, ids) => h("input.pick", { type: "checkbox", checked, "aria-label": label, on: { change: (event) => pick(ids, event.target.checked) } });
    const all = shown.length > 0 && shown.every((item) => this.chosen.has(item.id));
    const rows = shown.map((item) => [box(this.chosen.has(item.id), `选择 ${item.started}`, [item.id]), item.started, NAMES[item.experiment] || "—",
      h("span.cell-wrap", item.students.join("、") || "—"), this.data.open.includes(item.id) ? chip("info", "正在做") : item.state, size(item.bytes),
      item.results.length ? button("查看", { kind: "ghost", onClick: () => this.view(item) }) : ""]);
    clear(this.list).append(section(null, {}, shown.length
      ? table([box(all, "全部选择", shown.map((item) => item.id)), "开始时间", "实验", "学号", "完成情况", { label: "数据量", num: true }, "结果"], rows,
        { cls: "dtable-history", rowClass: (row, i) => (this.chosen.has(shown[i].id) ? "is-hl" : "") })
      : h("p.note", "没有符合条件的实验")));
    this.renderActions();
  }

  renderActions() {
    const picked = this.picked();
    const pack = (what, label, kind, possible) => {
      const btn = button(label, { kind, disabled: !possible });
      btn.addEventListener("click", () => busy(btn, () => this.pack(what)));
      return btn;
    };
    clear(this.actions).append(picked.length ? h("span.note", `已选 ${picked.length} 次`) : "",
      button("删除", { kind: "ghost", disabled: !picked.length, onClick: () => this.askToDelete() }),
      pack("data", "导出全部数据", "secondary", picked.length), pack("results", "导出实验结果", "primary", picked.some((item) => item.results.length)));
  }

  /** The window asks where to save it, for example on a USB stick. */
  async pack(what) {
    try {
      const { url, name } = await link.post(`${BASE}/pack`, { what, sessions: this.picked().map((item) => item.id) });
      const anchor = h("a", { href: url, download: name, hidden: true });
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
    } catch (error) {
      toast("warn", error.message, { title: "没有导出" });
    }
  }

  askToDelete() {
    const picked = this.picked();
    if (picked.some((item) => this.data.open.includes(item.id))) {
      toast("warn", "正在做的实验不能删除");
      return;
    }
    modal({
      title: `删除 ${picked.length} 次实验`,
      body: h("div", h("p", "这些实验的数据和结果都会删除，不能恢复。需要保留的请先导出。"),
        h("ul.mdelete", picked.slice(0, 6).map((item) => h("li", [item.started, NAMES[item.experiment], item.students.join("、")].filter(Boolean).join("　"))),
          picked.length > 6 ? h("li", `……共 ${picked.length} 次`) : null),
        picked.some((item) => item.experiment === "e3") ? h("p", "删除后，实验三「8 个工况」的平均值不再包括这些结果。") : null),
      actions: [{ label: "取消", kind: "ghost", start: true }, { label: "删除", kind: "primary", submit: async () => {
        try {
          this.show(await link.post(`${BASE}/delete`, { sessions: picked.map((item) => item.id) }));
        } catch (error) {
          await this.load().catch(() => {});      // some may be gone
          throw error;
        }
        toast("ok", `已删除 ${picked.length} 次实验`);
        return true;
      } }],
    });
  }

  view(item, index = 0) {
    const src = `${BASE}/results/${item.id.split("/").map(encodeURIComponent).join("/")}/${encodeURIComponent(item.results[index])}`;
    clear(this.root).append(h("div.mpage-head", h("div", h("h2", "实验结果"), h("p.note", `${NAMES[item.experiment] || ""}　${item.students.join("、")}　${item.started}`)),
      h("div.mpage-actions", item.results.length > 1 ? segmented(item.results.map((name, i) => ({ value: i, label: `第 ${i + 1} 份` })), index, (i) => this.view(item, i)) : "",
        button("返回", { kind: "secondary", onClick: () => this.render() }))),
      paperFrame("mreport", src, "实验结果"));
  }
}
