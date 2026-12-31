// The arm on a page that moves it: whether it is connected and enabled, and what to do when it is not.

import { h, button, busy, banner, section } from "./ui.js";
import { route } from "./step_view.js";

/** May the arm be armed: step open, connected, enabled, automatic mode and no arming blocker. */
export function realReady(real) {
  return !!(real.available && real.connected && !real.needs_enable && !real.needs_auto
    && !(real.reasons || []).length && !(real.preflight || []).length);
}

/** What the page has to redraw the block of readinessBlock for. */
export function readinessKey(app, real) {
  return [real.available, real.reasons, real.preflight, real.connected, real.needs_enable, real.needs_auto, app.moving,
    app.snapshot.station?.robot_enabled];
}

/**
 * One block with the next thing to do before the arm can run: connect, clear a problem, enable. `done`: all is
 * measured, so the arm is not what the page asks for next.
 */
export function readinessBlock(app, real, title = null, { done = false } = {}) {
  const block = (...children) => section(title, {}, ...children);
  if (app.snapshot.station && app.snapshot.station.robot_enabled === false) {
    return block(banner("info", "这台电脑没有连接机械臂", "测量数据由老师提供。"));
  }
  const action = (label, path, kind = done ? "secondary" : "primary") => {
    const btn = button(label, { kind, disabled: app.moving });
    btn.addEventListener("click", () => busy(btn, () => app.post(route(app, path), {})));
    return btn;
  };
  if (!real.connected) {
    // A failed 「连接机械臂」 says why; before the first try the live status does.
    const reasons = real.preflight?.length ? real.preflight : real.available ? real.reasons || [] : [];
    return block(h("div.arm-link", h("span", "机械臂未连接"), action("连接机械臂", "/real/prepare")),
      reasons.length ? h("ul.plain.is-warn", reasons.map((r) => h("li", r))) : null);
  }
  const problems = [...(real.preflight || []), ...(real.available ? real.reasons || [] : [])];
  if (problems.length) {
    return block(banner("warn", "机械臂还不能运行", h("ul.plain", problems.map((p) => h("li", p)))), action("重新检查", "/real/prepare", "secondary"));
  }
  if (real.needs_enable || real.needs_auto) {
    const what = [real.needs_enable ? "未使能" : null, real.needs_auto ? "处于手动模式" : null].filter(Boolean).join("，");
    return block(h("div.arm-link", h("span", `机械臂已连接，${what}`), action("使能机械臂", "/real/enable")));
  }
  return block(h("div.arm-link", h("span", "机械臂已就绪"),
    h("button.link-btn", {
      type: "button", disabled: app.moving,
      on: { click: (e) => busy(e.currentTarget, () => app.post(route(app, "/real/prepare"), {})) },
    }, "重新检查")));
}
