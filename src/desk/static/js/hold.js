// Hold-to-run (spec §6.2). Pointer Events only (mouse, pen, touch); no keyboard hold.
// pointerdown → setPointerCapture, {type:"hold",down:true}, then {type:"beat"} every 50 ms.
// pointerup / pointercancel / lostpointercapture / window blur / visibilitychange(hidden)
// → {type:"hold",down:false} and the beats stop. The backend decides whether motion starts
// (only a fresh press after real/arm counts) and when a job ends; a job that ends while the
// button is still pressed (start pose reached, trajectory done) does not release the hold —
// the beats go on until the pointer lets go, then the button follows the armed state again.

import { h } from "./ui.js";

const BEAT_MS = 50;
const RING_R = 15;
const RING_C = 2 * Math.PI * RING_R;

export class HoldButton {
  constructor({ send, label = "按住运行", onChange }) {
    this.send = send;
    this.onChange = onChange;
    this.label = label;
    this.subText = "";
    this.armed = false;
    this.stopping = false;
    this.held = false;
    this.pointerId = null;
    this.timer = null;

    const ns = "http://www.w3.org/2000/svg";
    this.ring = document.createElementNS(ns, "svg");
    this.ring.setAttribute("viewBox", "0 0 36 36");
    this.ring.setAttribute("class", "hold-ring");
    this.ring.innerHTML = `<circle cx="18" cy="18" r="${RING_R}" class="hold-ring-bg"/>
      <circle cx="18" cy="18" r="${RING_R}" class="hold-ring-fg" stroke-dasharray="${RING_C}" stroke-dashoffset="${RING_C}"/>
      <path class="hold-ring-play" d="M15 12.5v11l8.5-5.5z"/>`;
    this.ringFg = this.ring.querySelector(".hold-ring-fg");

    this.title = h("span.hold-title", label);
    this.sub = h("span.hold-sub", this.subText);
    this.node = h("button.hold", {
      type: "button", disabled: true, "aria-disabled": "true",
    }, this.ring, h("span.hold-text", this.title, this.sub));

    this.node.addEventListener("pointerdown", (e) => this.down(e));
    this.node.addEventListener("pointerup", () => this.up("pointerup"));
    this.node.addEventListener("pointercancel", () => this.up("pointercancel"));
    this.node.addEventListener("lostpointercapture", () => this.up("lostpointercapture"));
    this.node.addEventListener("contextmenu", (e) => e.preventDefault());
    // No keyboard hold: swallow Space/Enter activation.
    this.node.addEventListener("keydown", (e) => {
      if (e.key === " " || e.key === "Enter") e.preventDefault();
    });
    this.onBlur = () => this.up("blur");
    this.onVisibility = () => {
      if (document.visibilityState === "hidden") this.up("hidden");
    };
    window.addEventListener("blur", this.onBlur);
    document.addEventListener("visibilitychange", this.onVisibility);
  }

  /** `stopping` only chooses the words while the button is held: the arm is still slowing down. */
  setArmed(armed, subText, stopping = false) {
    this.armed = !!armed;
    this.stopping = !!stopping;
    this.node.disabled = !this.armed && !this.held;
    this.node.setAttribute("aria-disabled", String(!this.armed));
    this.node.classList.toggle("is-armed", this.armed);
    if (subText !== undefined) {
      this.subText = subText;
      if (!this.held) this.sub.textContent = subText;
    }
    if (this.held) this.renderHeld();
  }

  renderHeld() {
    const [title, sub] = this.stopping ? ["正在停止", "请等机械臂停稳"]
      : this.armed ? ["正在运行", "松开就停止"] : ["已结束", "可以松开按钮"];
    this.title.textContent = title;
    this.sub.textContent = sub;
  }

  /** fraction in [0, 1] for a known duration; null for an indeterminate phase (MoveJ). */
  setProgress(fraction) {
    if (fraction === null || fraction === undefined) {
      this.node.classList.add("is-indeterminate");
      this.ringFg.setAttribute("stroke-dashoffset", String(RING_C * 0.72));
      return;
    }
    this.node.classList.remove("is-indeterminate");
    const f = Math.max(0, Math.min(1, fraction));
    this.ringFg.setAttribute("stroke-dashoffset", String(RING_C * (1 - f)));
  }

  down(event) {
    if (!this.armed || this.held) return;
    if (event.button !== undefined && event.button !== 0 && event.pointerType === "mouse") return;
    event.preventDefault();
    try {
      this.node.setPointerCapture(event.pointerId);
    } catch {
      /* capture may fail on synthetic events */
    }
    this.pointerId = event.pointerId;
    this.held = true;
    this.node.classList.add("is-held");
    this.renderHeld();
    this.send({ type: "hold", down: true });
    this.timer = setInterval(() => this.send({ type: "beat" }), BEAT_MS);
    this.onChange?.(true);
  }

  up(reason) {
    if (!this.held) return;
    this.held = false;
    clearInterval(this.timer);
    this.timer = null;
    if (this.pointerId !== null) {
      try {
        if (this.node.hasPointerCapture(this.pointerId)) this.node.releasePointerCapture(this.pointerId);
      } catch {
        /* ignore */
      }
    }
    this.pointerId = null;
    this.node.classList.remove("is-held");
    this.title.textContent = this.label;
    this.sub.textContent = this.subText;
    this.send({ type: "hold", down: false });
    this.node.disabled = !this.armed;
    this.onChange?.(false, reason);
  }

  destroy() {
    this.up("destroy");
    window.removeEventListener("blur", this.onBlur);
    document.removeEventListener("visibilitychange", this.onVisibility);
  }
}
