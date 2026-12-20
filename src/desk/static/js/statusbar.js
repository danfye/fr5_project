// The always-visible status bar: live data (20004), arm link, mode, enable, motion, faults,
// e-stop. `moving` turns the whole bar blue with 「运动中」; level "error" is the only red.

import { h, icon, clear } from "./ui.js";

export class StatusBar {
  constructor(node) {
    this.node = node;
    this.items = new Map();
    this.key = "";
    this.link = { connected: false, control: true, rejected: false, first: true };
    this.lead = h("div.sb-lead");
    this.list = h("div.sb-items");
    this.tail = h("div.sb-tail");
    node.append(this.lead, this.list, this.tail);
  }

  setLink({ connected, control, rejected }) {
    Object.assign(this.link, { connected, control, rejected });
    if (connected) this.link.first = false;
    this.renderTail();
  }

  render(status) {
    if (!status) return;
    const items = status.items || [];
    const moving = !!status.moving;
    this.node.classList.toggle("is-moving", moving);
    this.node.classList.toggle("has-red", !!status.red);

    clear(this.lead);
    if (moving) {
      this.lead.append(h("span.sb-moving", h("span.sb-pulse"), "运动中"));
    }

    const key = items.map((item) => item.key).join("|");
    if (key !== this.key) {
      this.key = key;
      clear(this.list);
      this.items.clear();
      for (const item of items) {
        const dot = h("span.sb-dot");
        const value = h("span.sb-value");
        const node = h("div.sb-item", h("span.sb-label", item.label), dot, value);
        this.items.set(item.key, { node, dot, value });
        this.list.append(node);
      }
    }
    // Mode and enable come from 20004 even with no command link; while the arm is not connected
    // they describe nothing the student can act on, so they stay grey instead of green.
    const command = items.find((item) => item.key === "command");
    const offline = !!command && command.level !== "ok";
    for (const item of items) {
      const slot = this.items.get(item.key);
      if (!slot) continue;
      if (slot.value.textContent !== String(item.value)) slot.value.textContent = item.value;
      let level = item.level || "idle";
      if (offline && level === "ok" && (item.key === "mode" || item.key === "enable")) level = "idle";
      if (slot.node.dataset.level !== level) slot.node.dataset.level = level;
      const title = item.title ? `${item.label}：${item.value}（${item.title}）` : `${item.label}：${item.value}`;
      if (slot.node.title !== title) slot.node.title = title;
    }
    this.renderTail();
  }

  renderTail() {
    clear(this.tail);
    const { connected, control, rejected, first } = this.link;
    if (rejected) {
      this.tail.append(h("span.sb-flag.flag-warn", { title: "本窗口只能查看，不能操作" }, icon("eye", 14), "只读：已有一个控制连接"));
    } else if (!connected && !first) {
      this.tail.append(h("span.sb-flag.flag-warn", icon("refresh", 14), "连接中断，正在重连…"));
    } else if (connected && !control) {
      this.tail.append(h("span.sb-flag.flag-warn", icon("eye", 14), "只读"));
    }
  }
}
