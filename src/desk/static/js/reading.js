// Taking a reading of the force sensor: the arm is moved to the pose the reading needs while the run button is
// held; then the backend waits until the weights are at rest and averages (fr5desk.sensing). Used by the
// students' calibration, by the measurement and by the teacher's calibration.

import { h, clear, Region, button, busy, fixed, progressBar, tex } from "./ui.js";
import { HoldButton } from "./hold.js";
import { realReady } from "./arm.js";
import { figures } from "./step_view.js";

const SLOW = { swinging: "砝码摆动较久时，用手轻轻扶稳再松开。", moving: "机械臂应当停着不动，请告诉老师。" };

const CHANNELS = [["F_x", "N", 2], ["F_y", "N", 2], ["F_z", "N", 2], ["M_x", "N·m", 3], ["M_y", "N·m", 3], ["M_z", "N·m", 3]];

/** What the sensor shows now, ten times a second: the three channels `main` large, the others small. */
export class LiveLoad {
  constructor(note = "还没有清零，读数包括板的重力", main = [2, 3, 4]) {
    this.values = {};
    const cell = (index) => {
      const [symbol, unit, digits] = CHANNELS[index];
      const value = h("span", "—");
      this.values[index] = { value, digits };
      return { name: tex(symbol), value, unit };
    };
    const small = ({ name, value, unit }) => h("div.live-cell", name, value, h("span.live-unit", unit));
    this.note = h("p.note", { hidden: true }, note);
    this.node = h("div.live",
      figures(main.map(cell)), h("div.live-rest", CHANNELS.map((_, i) => i).filter((i) => !main.includes(i)).map(cell).map(small)), this.note);
  }

  show(sensor) {
    for (const [index, { value, digits }] of Object.entries(this.values)) {
      const text = fixed(sensor?.load?.[index], digits);
      if (value.textContent !== text) value.textContent = text;
    }
    this.note.hidden = !sensor?.load || sensor.zeroed;
  }
}

/** The foot of a step with readings: the way to the pose, then the button that takes the reading. */
export class ReadingControl {
  /**
   * Paths of the routes: arm, disarm, reading, cancel. `poseName`: what the arm is moved to; `body` goes with arm;
   * `onHold`: the button was pressed or let go.
   */
  constructor(app, { paths, poseName = "测量位形", body = {}, onHold }) {
    this.app = app;
    this.paths = paths;
    this.toPose = { label: `移到${poseName}`, path: paths.arm, body };
    this.motion = null;             // another motion that comes first: {label, path, body}
    this.progress = null;           // of a motion that is not the way to a pose
    this.wanted = null;             // {key, label} of the reading the button takes
    this.hold = new HoldButton({
      send: (msg) => app.send(msg),
      onChange: (down) => {
        app.setHolding(down);
        if (!this.node.isConnected) return;
        this.render();
        onHold?.();
      },
    });
    this.armRow = h("div.arm-row");
    this.move = h("div.read-move", this.armRow, this.hold.node,
      h("p.safety-note", "机械臂运动时，任何人不得进入工作范围。遇到异常立即按下急停按钮。"));
    this.take = new Region(h("div.read-take"));
    this.node = h("div.read-control", this.move, this.take.node);
  }

  destroy() {
    this.hold.destroy();
  }

  /** The plate is on its way out of the sand, or just out with the button still pressed. */
  get lifting() {
    return this.app.snapshot.real?.motion === "lift" && (this.app.moving || this.hold.held);
  }

  get sensor() {
    return this.app.snapshot.status?.sensor || null;
  }

  /** The arm stands where the reading is taken and nothing is about to move it. */
  get reading() {
    return !this.motion && !!this.sensor?.at_pose && !this.app.moving && !this.app.snapshot.real?.armed && !this.hold.held;
  }

  render(wanted = this.wanted, motion = this.motion) {
    this.wanted = wanted;
    this.motion = motion;
    const reading = this.reading;
    this.move.hidden = reading;
    this.take.node.hidden = !reading;
    if (reading) this.renderTake();
    else this.renderMove();
  }

  renderMove() {
    const { real, busy: working } = this.app.snapshot;
    const { moving } = this.app;
    const ready = realReady(real) && !working;
    const { held } = this.hold;
    const armed = !!real.armed;
    const { label, path, body } = this.motion || this.toPose;
    const go = button(label, { kind: armed ? "armed" : "secondary", cls: "btn-grow", disabled: !ready || moving || held });
    go.setAttribute("aria-pressed", String(armed));
    go.addEventListener("click", () => busy(go, () => this.app.post(path, body)));
    clear(this.armRow).append(go);
    if (armed && !moving) {
      const cancel = button("取消", { kind: "ghost", disabled: held });
      cancel.addEventListener("click", () => busy(cancel, () => this.app.post(this.paths.disarm, {})));
      this.armRow.append(cancel);
    }
    const phase = this.app.snapshot.status?.phase || real.phase;
    this.hold.setArmed(armed && ready, !ready ? "机械臂就绪后可用" : armed ? label : `先点「${label}」`,
      phase === "stopping" || (moving && !ready));
    this.hold.setProgress(phase === "moving_to_start" ? null : phase === "running" ? this.progress : 0);
  }

  renderTake() {
    const { sensor } = this;
    const state = sensor.reading;
    const { busy: working } = this.app.snapshot;
    this.take.render([this.wanted, sensor.active, working, state && [state.reason, state.text, state.slow]], (node) => {
      if (working === "读数" || state) {
        this.fill = h("div", progressBar(state?.fraction ?? 0));
        const cancel = button("取消", { kind: "ghost" });
        cancel.addEventListener("click", () => busy(cancel, () => this.app.post(this.paths.cancel, {})));
        node.append(h("div.read-state", h("span", state?.text || "正在读数…"), cancel), this.fill,
          state?.slow && SLOW[state.reason] ? h("p.note", SLOW[state.reason]) : null);
        return;
      }
      if (!sensor.active) node.append(h("p.next-why", "传感器没有数据，请告诉老师。"));
      if (!this.wanted) return;
      const take = button(this.wanted.label || "读数", { kind: "primary", cls: "btn-block btn-read", disabled: !sensor.active || !!working });
      take.addEventListener("click", () => busy(take, () => this.app.post(this.paths.reading, { key: this.wanted.key })));
      node.append(take);
    });
    const bar = this.fill?.isConnected && this.fill.querySelector(".progress-fill");
    if (bar && state) bar.style.width = `${Math.round(100 * state.fraction)}%`;
  }

  /** Ten times a second: the buttons are drawn again only when something about them changed. */
  onStatus(status) {
    const { sensor } = this;
    const key = JSON.stringify([this.reading, status.phase, status.armed, sensor?.active, sensor?.reading?.reason]);
    if (key !== this.statusKey || sensor?.reading) {
      if (this.reading || key !== this.statusKey) this.render();
      this.statusKey = key;
    }
  }
}
