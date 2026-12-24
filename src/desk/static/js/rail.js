// The vertical step rail. Gating is decided by the backend: the rail only shows the state
// (locked / available / active / done / redo) and asks to switch on click; a locked step says
// why when it is clicked or hovered.

import { h, icon, clear } from "./ui.js";

export class Rail {
  constructor(node, { onSelect, onLocked }) {
    this.node = node;
    this.onSelect = onSelect;
    this.onLocked = onLocked;
    this.key = "";
    this.list = h("ol.rail-list");
    this.foot = h("div.rail-foot");
    node.append(h("div.rail-head", h("div.rail-kicker", "实验二"), h("div.rail-title", "运动学")), this.list, this.foot);
  }

  render(snapshot, { frozen, moving }) {
    const steps = snapshot.steps || [];
    const current = snapshot.current_step;
    const key = JSON.stringify([steps, current, frozen, moving, snapshot.condition?.preset]);
    if (key === this.key) return;
    this.key = key;

    clear(this.list);
    for (const step of steps) {
      const isCurrent = step.key === current;
      const state = step.state; // shown exactly as the backend's gating says; the current step also gets is-current
      const locked = state === "locked";
      const note = state === "redo" ? "需重做" : step.key === "condition" && snapshot.condition ? snapshot.condition.preset : "";
      this.list.append(h("li.rail-item", { dataset: { state, key: step.key }, class: isCurrent ? "is-current" : "" },
        h("button.rail-btn", {
          type: "button",
          title: locked ? step.reason : undefined,
          "aria-current": isCurrent ? "step" : undefined,
          "aria-disabled": locked || frozen ? "true" : undefined,
          on: {
            click: () => {
              if (frozen || isCurrent) return;
              if (locked) this.onLocked(step.reason);
              else this.onSelect(step.key);
            },
          },
        },
        h("span.rail-badge", state === "done" && !isCurrent ? icon("check", 14) : String(step.index)),
        h("span.rail-name", step.title),
        note ? h("span.rail-note", note) : null)));
    }
    this.foot.textContent = moving ? "运动中不能切换步骤" : "";
  }

  states() {
    return [...this.list.querySelectorAll(".rail-item")].map((li) => ({ key: li.dataset.key, state: li.dataset.state }));
  }
}
