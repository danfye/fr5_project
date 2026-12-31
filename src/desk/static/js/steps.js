// The steps of the experiment, one under the other in the rail at the left. The line between them is solid as far
// as the experiment has gone. Gating is decided by the backend: this only shows the state (locked / available /
// active / done / redo) and asks to switch on click; a locked step says why when it is clicked or hovered.

import { h, icon, clear } from "./ui.js";

export class Steps {
  constructor(node, { onSelect, onLocked }) {
    this.onSelect = onSelect;
    this.onLocked = onLocked;
    this.key = "";
    this.items = new Map();
    this.list = h("ol.steps-list");
    node.append(this.list);
  }

  /** `frozen`: why no step can be entered now, or "". */
  render(snapshot, { frozen }) {
    const steps = snapshot.steps || [];
    const current = snapshot.current_step;
    const preset = snapshot.condition?.preset;
    const key = JSON.stringify([steps, current, frozen, preset]);
    if (key === this.key) return;
    this.key = key;

    // Within one experiment the nodes stay, so that the line is seen to grow when a step is done.
    if (steps.map((step) => step.key).join() !== [...this.items.keys()].join()) {
      this.items = new Map(steps.map((step) => [step.key, this.item(step)]));
      clear(this.list).append(...[...this.items.values()].map((item) => item.node));
    }
    for (const step of steps) {
      const isCurrent = step.key === current;
      const reason = isCurrent ? "" : frozen || (step.state === "locked" ? step.reason : "");
      const note = step.state === "redo" ? "需重做" : (step.key === "condition" && preset) || "";
      this.show(this.items.get(step.key), step, { isCurrent, reason, note });
    }
  }

  item(step) {
    const item = { reason: "", isCurrent: false, badge: h("span.step-badge"), note: h("span.step-note") };
    item.button = h("button.step-btn", {
      type: "button",
      on: {
        click: () => {
          if (item.isCurrent) return;
          if (item.reason) this.onLocked(item.reason);
          else this.onSelect(step.key);
        },
      },
    }, item.badge, h("span.step-name", step.title), item.note);
    item.node = h("li.step", { dataset: { key: step.key } }, item.button);
    return item;
  }

  show(item, step, { isCurrent, reason, note }) {
    const { node, button, badge } = item;
    Object.assign(item, { isCurrent, reason });
    node.dataset.state = step.state;        // exactly as the backend's gating says; the current step also gets is-current
    node.classList.toggle("is-current", isCurrent);
    node.classList.toggle("is-done", step.done);
    button.title = reason || (step.state === "redo" ? "需重做" : "");
    if (isCurrent) button.setAttribute("aria-current", "step");
    else button.removeAttribute("aria-current");
    if (reason) button.setAttribute("aria-disabled", "true");
    else button.removeAttribute("aria-disabled");
    clear(badge).append(step.state === "redo" ? icon("redo", 14) : step.state === "done" && !isCurrent ? icon("check", 14) : String(step.index));
    item.note.textContent = note;
  }

  states() {
    return [...this.items.values()].map(({ node }) => ({ key: node.dataset.key, state: node.dataset.state }));
  }
}
