// The joint angles J1–J6 of the pose on the stage: the value, and a small bar that shows where the joint is
// between its limits. The 3D view fills it from the pose it draws, so it is always in step with the arm.

import { h, fixed, JOINTS } from "./ui.js";

export const JOINT_LIMITS_DEG = [[-175, 175], [-265, 85], [-160, 160], [-265, 85], [-175, 175], [-175, 175]]; // fr5lab.model.JOINT_LIMITS_DEG
const share = ([low, high], angle) => `${(100 * Math.max(0, Math.min(1, (angle - low) / (high - low)))).toFixed(1)}%`;

export class JointReadout {
  constructor() {
    this.rows = JOINTS.map((name, i) => {
      const at = h("span.vj-at");
      const value = h("span.vj-value");
      return { at, value, limits: JOINT_LIMITS_DEG[i],
        node: h("div.vj", h("span.vj-name", name), h("span.vj-bar", h("span.vj-zero", { style: { left: share(JOINT_LIMITS_DEG[i], 0) } }), at), value) };
    });
    this.shown = false;             // until the stage tells its size
    this.node = h("div.vp-joints.is-off", { "aria-label": "关节角" }, this.rows.map((row) => row.node));
  }

  /** Six angles in degrees. */
  show(angles) {
    this.rows.forEach(({ at, value, limits }, i) => {
      value.textContent = `${fixed(angles[i], 1)}°`;
      at.style.left = share(limits, angles[i]);
    });
  }

  setActive(joints) {
    this.rows.forEach(({ node }, i) => node.classList.toggle("is-active", joints.has(i)));
  }

  /** Only on a stage that has the height for it and room beside it for the arm. */
  fitInto(width, height) {
    this.shown = width >= 700 && this.node.offsetTop + this.node.offsetHeight + 60 <= height;
    this.node.classList.toggle("is-off", !this.shown);
  }

  /** What it takes from the left edge of the stage, px. */
  get reach() {
    return this.shown ? this.node.offsetLeft + this.node.offsetWidth : 0;
  }
}
