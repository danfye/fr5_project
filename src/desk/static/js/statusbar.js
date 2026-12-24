// The arm's status bar: live data (20004), arm link, mode, enable, faults and e-stop. It is
// shown on the real-arm step, and on any step while the arm moves or is armed, or when a
// fault or the e-stop is reported. `moving` turns the whole bar blue with 「运动中」; level
// "error" is the only red. The link flag (reconnecting, read-only) lives in the header.

import { h, clear } from "./ui.js";

const SAFETY = ["fault", "estop"];

export class StatusBar {
  constructor(node) {
    this.node = node;
    this.items = new Map();
    this.key = "";
    this.link = { connected: false, control: true, rejected: false, first: true };
    this.lead = h("div.sb-lead");
    this.list = h("div.sb-items");
    this.flag = h("span.link-flag", { role: "status", hidden: true });
    node.append(this.lead, this.list);
    node.hidden = true;
  }

  setLink({ connected, control, rejected }) {
    Object.assign(this.link, { connected, control, rejected });
    if (connected) this.link.first = false;
    this.renderFlag();
  }

  render(status, { real } = {}) {
    if (!status) return;
    const items = status.items || [];
    const moving = !!status.moving;
    const alarm = items.some((item) => SAFETY.includes(item.key) && item.level === "error");
    this.node.hidden = !(real || moving || status.armed || alarm);
    this.node.classList.toggle("is-moving", moving);
    this.node.classList.toggle("has-red", !!status.red);

    clear(this.lead);
    if (moving) this.lead.append(h("span.sb-moving", h("span.sb-pulse"), "运动中"));

    const key = items.map((item) => item.key).join("|");
    if (key !== this.key) {
      this.key = key;
      clear(this.list);
      this.items.clear();
      for (const item of items) {
        const value = h("span.sb-value");
        const node = h("div.sb-item", h("span.sb-label", item.label), value);
        this.items.set(item.key, { node, value });
        this.list.append(node);
      }
    }
    for (const item of items) {
      const slot = this.items.get(item.key);
      if (!slot) continue;
      if (slot.value.textContent !== String(item.value)) slot.value.textContent = item.value;
      const level = item.level || "idle";
      if (slot.node.dataset.level !== level) slot.node.dataset.level = level;
      const title = item.title || "";
      if (slot.node.title !== title) slot.node.title = title;
    }
  }

  renderFlag() {
    const { connected, control, rejected, first } = this.link;
    const text = rejected ? "只能查看：软件已在另一个窗口中打开"
      : !connected && !first ? "连接中断，正在重新连接…"
        : connected && !control ? "只能查看" : "";
    this.flag.textContent = text;
    this.flag.hidden = !text;
  }
}
