// The steps of the experiment along one track in the head of the window, filled as far as the work has got. Gating is decided by the backend:
// this only shows the state (locked / available / active / done / redo) and asks to switch on click;
// a locked step says why when it is clicked or hovered.

import { h, icon, clear } from "./ui.js";

export class Steps {
  constructor(node, { onSelect, onLocked }) {
    this.onSelect = onSelect;
    this.onLocked = onLocked;
    this.key = "";
    this.list = h("ol.steps-list");
    node.append(this.list);
  }

  /** `frozen`: why no step can be entered now, or "". */
  render(snapshot, { frozen }) {
    const steps = snapshot.steps || [];
    const current = snapshot.current_step;
    const key = JSON.stringify([steps, current, frozen, snapshot.condition?.preset]);
    if (key === this.key) return;
    this.key = key;

    clear(this.list);
    for (const step of steps) {
      const isCurrent = step.key === current;
      const state = step.state; // shown exactly as the backend's gating says; the current step also gets is-current
      const reason = isCurrent ? "" : frozen || (state === "locked" ? step.reason : "");
      const badge = state === "redo" ? icon("redo", 15) : state === "done" && !isCurrent ? icon("check", 15) : String(step.index);
      this.list.append(h("li.step", { dataset: { state, key: step.key }, class: isCurrent ? "is-current" : "" },
        h("button.step-btn", {
          type: "button",
          title: reason || (state === "redo" ? "需重做" : undefined),
          "aria-current": isCurrent ? "step" : undefined,
          "aria-disabled": reason ? "true" : undefined,
          on: {
            click: () => {
              if (isCurrent) return;
              if (reason) this.onLocked(reason);
              else this.onSelect(step.key);
            },
          },
        },
        h("span.step-badge", badge),
        h("span.step-name", step.title),
        step.key === "condition" && snapshot.condition?.preset ? h("span.step-note", snapshot.condition.preset) : null)));
    }
  }

  states() {
    return [...this.list.children].map((li) => ({ key: li.dataset.key, state: li.dataset.state }));
  }
}
