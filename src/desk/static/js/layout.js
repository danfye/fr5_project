// The dividers of the frame: step rail | centre | step panel, and the 3D view above the curves.
// Dragging one changes the CSS variable its panes are laid out with; the backend keeps the sizes for
// the next start. A double click takes the standard size back (the value in tokens.css).

import * as link from "./link.js";
import { h } from "./ui.js";

const CENTER_MIN = 640;     // the 3D view keeps at least this width
const DIVIDERS = {
  rail: { css: "--w-rail", unit: "px", min: 160, max: 320, hint: "拖动调整宽度，双击恢复" },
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
      let room = max;
      if (key !== "split") {
        const other = (key === "rail" ? this.center.nextElementSibling : this.workspace.firstElementChild)?.offsetWidth || 0;
        room = Math.min(max, window.innerWidth - other - CENTER_MIN);
      }
      style.setProperty(css, `${Math.round(Math.max(min, Math.min(room, size)) * 10) / 10}${unit}`);
    }
  }

  divider(key) {
    const node = h(`div.divider.divider-${key}`, { role: "separator", title: DIVIDERS[key].hint });
    let grip = null;        // where the pointer took the divider, relative to the edge
    const at = (e) => {
      const box = this.workspace.getBoundingClientRect();
      if (key === "rail") return e.clientX - box.left;
      if (key === "panel") return box.right - e.clientX;
      const pane = this.center.getBoundingClientRect();
      return ((e.clientY - pane.top) / pane.height) * 100;
    };
    const edge = () => {
      if (key === "rail") return this.workspace.firstElementChild.offsetWidth;
      if (key === "panel") return this.center.nextElementSibling.offsetWidth;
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
