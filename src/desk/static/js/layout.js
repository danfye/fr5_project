// The dividers of the frame: centre | step panel, and the 3D view above the curves.
// Dragging one changes the CSS variable its panes are laid out with; the backend keeps the sizes for
// the next start. A double click takes the standard size back (the value in tokens.css).

import * as link from "./link.js";
import { h } from "./ui.js";

const CENTER_MIN = 642;     // the 3D view keeps at least 640 px inside the edge of its card
const DIVIDERS = {
  panel: { css: "--w-panel", unit: "px", min: 340, max: 800, hint: "拖动调整宽度，双击恢复" },
  split: { css: "--split", unit: "%", min: 25, max: 75, hint: "拖动调整高度，双击恢复" },
};

export class Layout {
  constructor(workspace, center) {
    this.workspace = workspace;
    this.center = center;
    this.sizes = {};        // only what was dragged
    for (const key of Object.keys(DIVIDERS)) {
      (key === "split" ? center : workspace).append(this.divider(key));
    }
    window.addEventListener("resize", () => this.apply());
  }

  async load() {
    this.sizes = await link.get("/api/layout").catch(() => ({}));
    this.apply();
  }

  /** The sizes as far as this window has room for them. */
  apply() {
    const style = document.documentElement.style;
    for (const [key, { css, unit, min, max }] of Object.entries(DIVIDERS)) {
      const size = this.sizes[key];
      if (size == null) {
        style.removeProperty(css);
        continue;
      }
      const room = key === "split" ? max : Math.min(max, this.width() - CENTER_MIN);
      style.setProperty(css, `${Math.round(Math.max(min, Math.min(room, size)) * 10) / 10}${unit}`);
    }
  }

  /** What the 3D view and the step panel share: the workspace without the gaps around and between them. */
  width() {
    const { paddingLeft, paddingRight, columnGap } = getComputedStyle(this.workspace);
    return this.workspace.clientWidth - [paddingLeft, paddingRight, columnGap].reduce((sum, gap) => sum + parseFloat(gap), 0);
  }

  divider(key) {
    const node = h(`div.divider.divider-${key}`, { role: "separator", title: DIVIDERS[key].hint });
    let grip = null;        // where the pointer took the divider, relative to the edge
    const at = (e) => {
      if (key === "panel") return this.workspace.getBoundingClientRect().right - e.clientX;
      const pane = this.center.getBoundingClientRect();
      return ((e.clientY - pane.top) / pane.height) * 100;
    };
    const edge = () => {
      if (key === "panel") return this.workspace.querySelector(".panel").offsetWidth;
      return (this.center.firstElementChild.offsetHeight / this.center.offsetHeight) * 100;
    };
    node.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      node.setPointerCapture(e.pointerId);
      grip = { off: edge() - at(e), moved: false };
      node.classList.add("is-dragged");
    });
    node.addEventListener("pointermove", (e) => {
      if (!grip) return;
      grip.moved = true;
      this.sizes[key] = at(e) + grip.off;
      this.apply();
    });
    node.addEventListener("lostpointercapture", () => {
      const moved = grip?.moved;
      grip = null;
      node.classList.remove("is-dragged");
      if (!moved) return;
      this.sizes[key] = edge();       // as far as it went, not where the pointer ended
      this.save();
    });
    node.addEventListener("dblclick", () => {
      delete this.sizes[key];
      this.apply();
      this.save();
    });
    return node;
  }

  /** A window that only watches may be arranged too, but does not decide how the software starts. */
  save() {
    if (link.hasToken()) link.post("/api/layout", this.sizes).catch((error) => console.error(error));
  }
}
