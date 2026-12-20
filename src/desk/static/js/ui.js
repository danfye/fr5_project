// Small DOM helpers, inline SVG icons, toasts, modal dialogs and number formatting.

const SVG_NS = "http://www.w3.org/2000/svg";

/** h("div.card.wide", {title: "…", on: {click}}, child, "text", …) */
export function h(spec, attrs, ...children) {
  const [tag, ...classes] = spec.split(".");
  const node = document.createElement(tag || "div");
  if (classes.length) node.className = classes.join(" ");
  if (attrs && (typeof attrs !== "object" || attrs instanceof Node || Array.isArray(attrs))) {
    children.unshift(attrs);
    attrs = null;
  }
  if (attrs) applyAttrs(node, attrs);
  append(node, children);
  return node;
}

function applyAttrs(node, attrs) {
  for (const [key, value] of Object.entries(attrs)) {
    if (value === undefined || value === null || value === false) continue;
    if (key === "on") {
      for (const [type, fn] of Object.entries(value)) node.addEventListener(type, fn);
    } else if (key === "class") {
      node.className = [node.className, value].filter(Boolean).join(" ");
    } else if (key === "text") {
      node.textContent = value;
    } else if (key === "style" && typeof value === "object") {
      Object.assign(node.style, value);
    } else if (key === "dataset") {
      Object.assign(node.dataset, value);
    } else if (key in node && typeof value !== "string") {
      node[key] = value;
    } else if (value === true) {
      node.setAttribute(key, "");
    } else {
      node.setAttribute(key, value);
    }
  }
}

export function append(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

export function clear(node) {
  while (node.firstChild) node.firstChild.remove();
  return node;
}

/** A container that re-renders only when the JSON of its inputs changes. */
export class Region {
  constructor(node) {
    this.node = node || h("div");
    this.key = undefined;
  }
  render(deps, fn) {
    const key = JSON.stringify(deps);
    if (key === this.key) return false;
    this.key = key;
    clear(this.node);
    fn(this.node);
    return true;
  }
  reset() {
    this.key = undefined;
  }
}

// ---------------------------------------------------------------- icons (24 × 24, stroke)
const ICONS = {
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.5h.01"/>',
  warning: '<path d="M12 3.5L2.5 20h19z"/><path d="M12 10v4.5"/><path d="M12 17.5h.01"/>',
  error: '<path d="M8.2 3h7.6L21 8.2v7.6L15.8 21H8.2L3 15.8V8.2z"/><path d="M12 7.5v5.5"/><path d="M12 16.5h.01"/>',
  play: '<path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/>',
  pause: '<path d="M8.5 5.5v13M15.5 5.5v13"/>',
  stop: '<rect x="6.5" y="6.5" width="11" height="11" rx="1.5" fill="currentColor"/>',
  axes: '<path d="M5 19V5"/><path d="M5 19h14"/><path d="M5 19l-2.5 3"/><path d="M3 7.5L5 5l2 2.5"/><path d="M16.5 17L19 19l-2.5 2"/>',
  chevronDown: '<path d="M6 9.5l6 6 6-6"/>',
  chevronRight: '<path d="M9.5 6l6 6-6 6"/>',
  chevronUp: '<path d="M6 14.5l6-6 6 6"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4.5V11h-6.5"/>',
  download: '<path d="M12 4v11"/><path d="M7 10.5l5 5 5-5"/><path d="M4.5 19.5h15"/>',
  external: '<path d="M14 4.5h5.5V10"/><path d="M19.5 4.5L11 13"/><path d="M18 14v5.5H4.5V6H10"/>',
  file: '<path d="M6 3.5h8l4.5 4.5v12.5H6z"/><path d="M14 3.5V8h4.5"/>',
  user: '<circle cx="12" cy="8" r="3.8"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0"/>',
  users: '<circle cx="9" cy="8.5" r="3.4"/><path d="M2.5 19.5a6.5 6.5 0 0 1 13 0"/><path d="M15.5 5.3a3.4 3.4 0 0 1 0 6.4"/><path d="M18 13.6a6.5 6.5 0 0 1 3.5 5.9"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  target: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3"/><path d="M12 1.5V4M12 20v2.5M1.5 12H4M20 12h2.5"/>',
  cube: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5"/><path d="M12 12v9"/>',
  wrench: '<path d="M14.5 6.5a4.5 4.5 0 0 0 5.6 5.6l-8.4 8.4a2.1 2.1 0 0 1-3-3l8.4-8.4"/><path d="M14.5 6.5L17 4"/>',
  gauge: '<path d="M4 17a8.5 8.5 0 1 1 16 0"/><path d="M12 14l4-5"/><circle cx="12" cy="14.5" r="1.3"/>',
  fingerprint: '<path d="M6 10a6 6 0 0 1 12 0v2"/><path d="M9 10.5a3 3 0 0 1 6 0V14a9 9 0 0 1-1.5 5"/><path d="M12 10.5v3.5a12 12 0 0 1-2 6.5"/><path d="M6 13.5V15a10 10 0 0 0 1 4.5"/>',
  pencil: '<path d="M4.5 19.5l1-4.5L16 4.5l3.5 3.5L9 18.5z"/><path d="M13.5 7l3.5 3.5"/>',
  flag: '<path d="M5.5 21V4"/><path d="M5.5 4.5h12l-2.5 4 2.5 4h-12"/>',
  log: '<path d="M5 6.5h14M5 12h14M5 17.5h9"/>',
  menu: '<path d="M4.5 7h15M4.5 12h15M4.5 17h15"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  eye: '<path d="M2.5 12s3.5-6.5 9.5-6.5 9.5 6.5 9.5 6.5-3.5 6.5-9.5 6.5S2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
  table: '<rect x="3.5" y="4.5" width="17" height="15" rx="1.5"/><path d="M3.5 9.5h17M3.5 14.5h17M9.5 9.5v10"/>',
  chart: '<path d="M4 4.5v15h16"/><path d="M7 15l3.5-4.5 3 2.5L19 7"/>',
  calc: '<rect x="5" y="3.5" width="14" height="17" rx="2"/><path d="M8 7.5h8"/><path d="M8.5 12h.01M12 12h.01M15.5 12h.01M8.5 16h.01M12 16h.01M15.5 16h.01"/>',
  sim: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
  robot: '<path d="M5 20.5h9"/><path d="M7 20.5v-3h5v3"/><path d="M9.5 17.5V11l6-5 4 3.5v2.5"/><circle cx="9.5" cy="11" r="1.8"/><circle cx="15.5" cy="6" r="1.8"/>',
  compare: '<path d="M4 18.5l4.5-6 3.5 3 3.5-6.5 4.5 5"/><path d="M4 8.5h5"/><path d="M15 4.5h5"/>',
  report: '<path d="M6 3.5h8l4.5 4.5v12.5H6z"/><path d="M9 12.5h6M9 16h6M9 9h3"/>',
  book: '<path d="M4.5 5.5A2 2 0 0 1 6.5 3.5h12v14h-12a2 2 0 0 0-2 2z"/><path d="M4.5 19.5a2 2 0 0 0 2 2h12v-4"/>',
  sliders: '<path d="M5 6.5h9M18 6.5h1M5 12h3M12 12h7M5 17.5h11M20 17.5h-1"/><circle cx="16" cy="6.5" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="17.5" r="2"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  dot: '<circle cx="12" cy="12" r="4" fill="currentColor"/>',
};

export function icon(name, size = 16, cls = "") {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.8");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", ("ico " + cls).trim());
  svg.innerHTML = ICONS[name] || ICONS.dot;
  return svg;
}

/** The product mark: navy tile with a minimal arm wireframe and an axes triad. */
export function mark(size = 28) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 64 64");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "mark");
  svg.innerHTML = `<rect width="64" height="64" rx="14" fill="#1F3A5F"/>
    <g fill="none" stroke-linecap="round" stroke-linejoin="round">
      <g stroke="#8DB0D9" stroke-width="2.2"><path d="M43 50.5H54.5"/><path d="M43 50.5V39.5"/><path d="M43 50.5L37.5 55.5"/>
        <path d="M52 48L54.5 50.5L52 53"/><path d="M40.5 42L43 39.5L45.5 42"/></g>
      <path d="M11 51.5H29" stroke="#fff" stroke-width="3.4"/>
      <path d="M14.5 51.5V46.5H25.5V51.5" stroke="#fff" stroke-width="2.6"/>
      <path d="M20 46.5V32L35.5 19L47.5 28.5V34" stroke="#fff" stroke-width="3.4"/>
      <g stroke="#fff" stroke-width="2.6" fill="#1F3A5F"><circle cx="20" cy="32" r="4.2"/>
        <circle cx="35.5" cy="19" r="4.2"/><circle cx="47.5" cy="28.5" r="3.6"/></g>
    </g>`;
  return svg;
}

// ---------------------------------------------------------------- formatting
export function num(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (typeof value !== "number") return String(value);
  const abs = Math.abs(value);
  if (abs !== 0 && (abs < 1e-3 || abs >= 1e6)) return sci(value, 2);
  return value.toFixed(digits).replace("-", "−");
}

/** 4.4×10⁻⁶ style. */
export function sci(value, digits = 2) {
  if (value === 0) return "0";
  const exp = Math.floor(Math.log10(Math.abs(value)));
  const mant = value / 10 ** exp;
  const sup = String(exp).replace("-", "⁻").replace(/[0-9]/g, (d) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[d]);
  return `${mant.toFixed(digits - 1).replace("-", "−")}×10${sup}`;
}

export function vec(values, digits = 2) {
  if (!values) return "—";
  return "(" + values.map((v) => num(v, digits)).join(", ") + ")";
}

/**
 * The one format for a judged value and its limit, wherever a pair is shown (judgement cards,
 * detail tables, the simulation and hand-calculation steps): three significant figures (0.278,
 * 0.500, 5.00), scientific below 0.01, whole milliseconds. measure() adds the unit after a space.
 */
export function measureNum(value, unit) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return unit === "ms" ? num(value, 0) : smart(value);
}

export function measure(value, unit) {
  const text = measureNum(value, unit);
  return unit && text !== "—" ? `${text} ${unit}` : text;
}

// ---------------------------------------------------------------- stop reasons
/**
 * Stops the student or the window caused (fr5desk.motion: RELEASED, DISARMED, DISCONNECTING,
 * CLOSING and the window shell events): shown amber as 中断. Everything else — faults, e-stop,
 * heartbeat or 20004 timeouts, a lost control link — is a red stop.
 */
const USER_STOPS = ["松开运行按钮", "取消上膛", "断开实机连接", "软件退出", "窗口失去焦点", "窗口被最小化", "窗口被隐藏"];
export function isUserStop(reason) {
  const text = String(reason || "");
  return USER_STOPS.some((r) => text.startsWith(r));
}

// ---------------------------------------------------------------- chips and banners
export function chip(level, text, iconName) {
  const node = h(`span.chip.chip-${level}`);
  if (iconName) node.append(icon(iconName, 14));
  node.append(text);
  return node;
}

/**
 * Text with math symbols such as q̇ᵢ or p_J4, the one helper for every formula-bearing text the
 * backend sends: letters carrying combining accents go into a span whose font places the accent
 * over the letter (the CJK UI font shifts it to the right), and X_abc becomes X<sub>abc</sub>,
 * the same rule the exported report applies (report._SUBSCRIPT).
 */
const MATH = /([A-Za-z\u03b1-\u03c9\u0391-\u03a9][\u0300-\u036f]+[\u1d62-\u1d6a\u2080-\u209c]*)|(?<=[A-Za-z\u03b1-\u03c9\u0391-\u03a9\u0300-\u036f])_([A-Za-z0-9]+)/g;
export function mathText(text) {
  const str = String(text ?? "");
  const matches = [...str.matchAll(MATH)];
  if (!matches.length) return str;
  const frag = document.createDocumentFragment();
  let at = 0;
  for (const m of matches) {
    if (m.index > at) frag.append(document.createTextNode(str.slice(at, m.index)));
    frag.append(m[1] ? h("span.mx", m[1]) : h("sub.ms", m[2]));
    at = m.index + m[0].length;
  }
  if (at < str.length) frag.append(document.createTextNode(str.slice(at)));
  return frag;
}

export function passChip(passed, okText = "合格", failText = "超差") {
  if (passed === null || passed === undefined) return chip("idle", "未判定");
  return passed ? chip("ok", okText, "check") : chip("warn", failText, "warning");
}

export function banner(level, title, text, iconName) {
  const names = { ok: "check", warn: "warning", error: "error", info: "info" };
  return h(`div.banner.banner-${level}`, icon(iconName || names[level] || "info", 18),
    h("div.banner-body", title ? h("div.banner-title", title) : null, text ? h("div.banner-text", text) : null));
}

export function button(label, { kind = "secondary", iconName, onClick, disabled, title, size, type = "button", cls } = {}) {
  const node = h(`button.btn.btn-${kind}`, { type, title, disabled: !!disabled });
  if (size) node.classList.add(`btn-${size}`);
  if (cls) node.classList.add(...cls.split(" "));
  if (iconName) node.append(icon(iconName, 16));
  if (label) node.append(h("span", label));
  if (onClick) node.addEventListener("click", onClick);
  return node;
}

/** Run an async action with the button showing a busy state; errors become a toast. */
export async function busy(btn, fn) {
  if (btn) {
    btn.disabled = true;
    btn.classList.add("is-busy");
  }
  try {
    return await fn();
  } catch (error) {
    toast("warn", error.message || String(error));
    return undefined;
  } finally {
    if (btn && btn.isConnected) {
      btn.disabled = false;
      btn.classList.remove("is-busy");
    }
  }
}

// ---------------------------------------------------------------- toasts
export function toast(level, text, { title, timeout } = {}) {
  const root = document.getElementById("toasts");
  if (!root) return;
  const names = { info: "info", ok: "check", warn: "warning", error: "error" };
  const node = h(`div.toast.toast-${level}`, { role: level === "error" ? "alert" : "status" },
    icon(names[level] || "info", 18),
    h("div.toast-body", title ? h("div.toast-title", title) : null, h("div.toast-text", text)),
    h("button.toast-close", { type: "button", "aria-label": "关闭", on: { click: () => dismiss() } }, icon("close", 14)));
  root.prepend(node);
  while (root.children.length > 4) root.lastChild.remove();
  const dismiss = () => {
    node.classList.add("is-leaving");
    setTimeout(() => node.remove(), 180);
  };
  setTimeout(dismiss, timeout || (level === "error" ? 9000 : 5000));
}

// ---------------------------------------------------------------- modal dialogs
/**
 * modal({title, body: Node, actions: [{label, kind, value, submit}], dismissable})
 * Resolves with the value of the chosen action (null when dismissed). An action with
 * `submit` runs it first; if it throws, the dialog stays open and shows the error.
 */
export function modal({ title, subtitle, body, actions = [], dismissable = true, width, iconName, tone }) {
  const root = document.getElementById("modal-root");
  return new Promise((resolve) => {
    const error = h("div.modal-error", { hidden: true });
    const footer = h("div.modal-actions");
    const dialog = h("div.modal", { role: "dialog", "aria-modal": "true", style: width ? { width: `${width}px` } : null },
      h("div.modal-head",
        iconName ? h(`div.modal-icon${tone ? ".tone-" + tone : ""}`, icon(iconName, 20)) : null,
        h("div.modal-titles", h("div.modal-title", title), subtitle ? h("div.modal-subtitle", subtitle) : null),
        dismissable ? h("button.icon-btn.modal-x", { type: "button", "aria-label": "关闭", on: { click: () => close(null) } }, icon("close", 16)) : null),
      body ? h("div.modal-body", body) : null, error, footer);
    const backdrop = h("div.modal-backdrop", dialog);
    const close = (value) => {
      backdrop.classList.add("is-leaving");
      setTimeout(() => backdrop.remove(), 150);
      document.removeEventListener("keydown", onKey);
      resolve(value);
    };
    const onKey = (event) => {
      if (event.key === "Escape" && dismissable) close(null);
    };
    for (const action of actions) {
      const btn = button(action.label, { kind: action.kind || "secondary", iconName: action.icon });
      btn.addEventListener("click", async () => {
        if (action.submit) {
          btn.disabled = true;
          btn.classList.add("is-busy");
          try {
            const value = await action.submit();
            close(value === undefined ? action.value : value);
          } catch (err) {
            error.hidden = false;
            error.textContent = err.message || String(err);
            btn.disabled = false;
            btn.classList.remove("is-busy");
          }
        } else {
          close(action.value);
        }
      });
      footer.append(btn);
    }
    document.addEventListener("keydown", onKey);
    root.append(backdrop);
    const first = dialog.querySelector("input, textarea, select") || footer.lastChild;
    if (first) setTimeout(() => first.focus(), 30);
  });
}

// ---------------------------------------------------------------- form fields
/** Label above, input with unit suffix, hint below. Returns {node, input}. */
export function field({ label, unit, hint, value, type = "number", step, min, max, placeholder, onInput, id, compact, invalid }) {
  const input = h("input.input", {
    type: type === "number" ? "text" : type,
    inputmode: type === "number" ? "decimal" : undefined,
    value: value === undefined || value === null ? "" : String(value),
    placeholder, id, "data-min": min, "data-max": max, step,
    autocomplete: "off", spellcheck: "false",
  });
  if (onInput) input.addEventListener("input", () => onInput(input.value));
  const box = h("div.input-box", input, unit ? h("span.input-unit", unit) : null);
  const node = h(`label.field${compact ? ".field-compact" : ""}${invalid ? ".is-invalid" : ""}`,
    label ? h("span.field-label", label) : null, box, hint ? h("span.field-hint", hint) : null);
  return { node, input };
}

export function parseNumber(text) {
  if (text === null || text === undefined) return NaN;
  const clean = String(text).trim().replace("−", "-").replace("，", ".").replace(",", ".");
  if (clean === "" || clean === "-" || clean === ".") return NaN;
  return Number(clean);
}

export function segmented(options, value, onChange, { size } = {}) {
  const node = h(`div.segmented${size ? ".seg-" + size : ""}`, { role: "radiogroup" });
  for (const option of options) {
    const btn = h("button.seg", {
      type: "button", role: "radio", "aria-checked": String(option.value === value),
      disabled: !!option.disabled, title: option.title,
      on: { click: () => onChange(option.value) },
    }, option.icon ? icon(option.icon, 15) : null, h("span", option.label));
    if (option.value === value) btn.classList.add("is-on");
    node.append(btn);
  }
  return node;
}

export function tabs(items, active, onChange, { extra } = {}) {
  const bar = h("div.tabs", { role: "tablist" });
  for (const item of items) {
    const tab = h("button.tab", {
      type: "button", role: "tab", "aria-selected": String(item.key === active), disabled: !!item.disabled,
      on: { click: () => onChange(item.key) },
    }, item.icon ? icon(item.icon, 15) : null, h("span", item.label));
    if (item.key === active) tab.classList.add("is-on");
    bar.append(tab);
  }
  if (extra) bar.append(h("div.tabs-extra", extra));
  return bar;
}

/** Compact data table; numeric cells are right-aligned with tabular figures. */
export function table(columns, rows, { cls, rowClass } = {}) {
  const thead = h("thead", h("tr", columns.map((col) => h(`th${isNumericColumn(col) ? ".num" : ""}`, colLabel(col)))));
  const tbody = h("tbody");
  rows.forEach((row, index) => {
    const tr = h("tr");
    if (rowClass) {
      const extra = rowClass(row, index);
      if (extra) tr.className = extra;
    }
    row.forEach((cell, c) => {
      const numeric = typeof cell === "number" || (typeof cell === "string" && /^[−\-+]?\d[\d.,\s]*([eE][−\-+]?\d+)?$/.test(cell.trim()));
      const td = h(`td${numeric || isNumericColumn(columns[c]) ? ".num" : ""}`);
      append(td, [cell instanceof Node ? cell : typeof cell === "number" ? num(cell, 3) : cell ?? "—"]);
      tr.append(td);
    });
    tbody.append(tr);
  });
  return h(`table.dtable${cls ? "." + cls : ""}`, thead, tbody);
}

function colLabel(col) {
  return typeof col === "object" && col !== null && !(col instanceof Node) ? col.label : col;
}

function isNumericColumn(col) {
  return typeof col === "object" && col !== null && !(col instanceof Node) && col.num;
}

export function kv(rows) {
  return h("dl.kv", rows.filter(Boolean).flatMap(([k, v]) => [h("dt", k), h("dd", v instanceof Node ? v : String(v ?? "—"))]));
}

export const JOINTS = ["J1", "J2", "J3", "J4", "J5", "J6"];

// ---------------------------------------------------------------- panel scaffolding
/** Right panel frame: kicker, title, description, scrolling body and a sticky footer. */
export function panelFrame({ kicker, title, desc, badge }) {
  const body = h("div.panel-body");
  const foot = h("div.panel-foot");
  const head = h("div.panel-head",
    kicker ? h("div.panel-kicker", kicker) : null,
    h("div.panel-title-row", h("h2.panel-title", title), badge || null),
    desc ? h("p.panel-desc", typeof desc === "string" ? mathText(desc) : desc) : null);
  const node = h("div.panel-frame", head, body, foot);
  return { node, head, body, foot };
}

/** A titled section of the right panel or a page. */
export function section(title, { iconName, aside, cls, hint } = {}, ...children) {
  const head = title
    ? h("div.psec-head", iconName ? icon(iconName, 16) : null, h("h3.psec-title", title),
      hint ? h("span.psec-hint", hint) : null, aside ? h("div.psec-aside", aside) : null)
    : null;
  return h(`section.psec${cls ? "." + cls : ""}`, head, h("div.psec-body", children));
}

export function progressBar(fraction, { label, indeterminate } = {}) {
  const pct = Math.round(Math.max(0, Math.min(1, fraction || 0)) * 100);
  return h(`div.progress${indeterminate ? ".is-indeterminate" : ""}`, { role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100 },
    h("div.progress-track", h("div.progress-fill", { style: { width: `${pct}%` } })),
    label !== undefined ? h("span.progress-label", label) : null);
}

/** Stat card: label on top, the value with its unit after it (the unit wraps under the number when narrow). */
export function kpi(label, value, unit, sub) {
  return h("div.kpi", h("div.kpi-label", label),
    h("div.kpi-value", h("span.kpi-num", value), unit ? h("span.kpi-unit", unit) : null),
    sub ? h("div.kpi-sub", sub) : null);
}

/** Number with digits chosen by magnitude (tables of mixed quantities). */
export function smart(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const a = Math.abs(value);
  if (a === 0) return "0";
  if (a < 0.01) return sci(value, 2);
  return num(value, a >= 100 ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 3);
}
