// The vertical step rail. Gating is decided by the backend: the rail only shows the state
// (locked / available / active / done / redo) and asks to switch on click.

import { h, icon, clear } from "./ui.js";

const STATE_TEXT = { done: "已完成", active: "进行中", available: "可进入", redo: "需重做", locked: "" };

export class Rail {
  constructor(node, { onSelect }) {
    this.node = node;
    this.onSelect = onSelect;
    this.key = "";
    this.head = h("div.rail-head");
    this.list = h("ol.rail-list");
    this.foot = h("div.rail-foot");
    node.append(this.head, this.list, this.foot);
  }

  render(snapshot, { frozen }) {
    const steps = snapshot.steps || [];
    const current = snapshot.current_step;
    const key = JSON.stringify([steps, current, frozen, snapshot.condition?.fingerprint, snapshot.condition?.preset,
      snapshot.session?.group]);
    if (key === this.key) return;
    this.key = key;

    clear(this.head);
    this.head.append(
      h("div.rail-kicker", "实验二"),
      h("div.rail-title", "运动学"),
      h("div.rail-sub", "多关节机械臂上给定点 J4 的位置、速度与加速度"),
    );

    clear(this.list);
    steps.forEach((step, i) => {
      const isCurrent = step.key === current;
      const state = step.state; // shown exactly as the backend's gating says; the current step also gets is-current
      const clickable = !frozen && step.state !== "locked" && !isCurrent;
      const badge = h("span.rail-badge");
      if (state === "done") badge.append(icon("check", 14));
      else if (state === "locked") badge.append(icon("lock", 13));
      else if (state === "redo") badge.append(icon("refresh", 13));
      else badge.append(String(step.index));

      const sub = state === "locked" ? step.reason || "未解锁" : STATE_TEXT[state] || "";
      const item = h("li.rail-item", {
        dataset: { state, key: step.key },
        title: state === "locked" ? `${step.title}：${step.reason || "未解锁"}` : step.title,
        class: [isCurrent ? "is-current" : "", i === steps.length - 1 ? "is-last" : ""].join(" "),
      },
      h("button.rail-btn", {
        type: "button",
        disabled: !clickable && !isCurrent,
        "aria-current": isCurrent ? "step" : undefined,
        "aria-disabled": clickable || isCurrent ? undefined : "true",
        on: { click: () => clickable && this.onSelect(step.key) },
      },
      h("span.rail-track", badge),
      h("span.rail-text",
        h("span.rail-name", step.title),
        sub ? h("span.rail-state", sub) : null)));
      this.list.append(item);
    });

    clear(this.foot);
    const condition = snapshot.condition;
    if (condition) {
      this.foot.append(h("div.rail-cond",
        h("div.rail-cond-row", h("span.rail-cond-k", "工况"), h("span.rail-cond-v", `${condition.preset}`))));
    }
    if (frozen) {
      this.foot.append(h("div.rail-frozen", icon("lock", 13), "运动中，步骤切换已暂停"));
    }
  }

  states() {
    return [...this.list.querySelectorAll(".rail-item")].map((li) => ({ key: li.dataset.key, state: li.dataset.state }));
  }
}
