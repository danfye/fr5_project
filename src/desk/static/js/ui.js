// Small DOM helpers, inline SVG icons, formulas, toasts, modal dialogs and number formatting.

import katex from "katex";
import { MARK, PAPER } from "./theme.js";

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
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.5h.01"/>',
  warning: '<path d="M12 3.5L2.5 20h19z"/><path d="M12 10v4.5"/><path d="M12 17.5h.01"/>',
  error: '<path d="M8.2 3h7.6L21 8.2v7.6L15.8 21H8.2L3 15.8V8.2z"/><path d="M12 7.5v5.5"/><path d="M12 16.5h.01"/>',
  play: '<path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/>',
  pause: '<path d="M8.5 5.5v13M15.5 5.5v13"/>',
  axes: '<path d="M5 19V5"/><path d="M5 19h14"/><path d="M5 19l-2.5 3"/><path d="M3 7.5L5 5l2 2.5"/><path d="M16.5 17L19 19l-2.5 2"/>',
  chevronDown: '<path d="M6 9.5l6 6 6-6"/>',
  chevronRight: '<path d="M9.5 6l6 6-6 6"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  redo: '<path d="M19 12a7 7 0 1 1-2.2-5.1"/><path d="M19.5 3.5V8H15"/>',
  cube: '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M4 7.5l8 4.5 8-4.5"/><path d="M12 12v9"/>',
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

/** The product mark: a tile in the colour of the look with a minimal arm wireframe and an axes triad. */
export function mark(size = 28) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 64 64");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "mark");
  svg.innerHTML = `<rect width="64" height="64" rx="14" fill="${MARK.ground}"/>
    <g fill="none" stroke-linecap="round" stroke-linejoin="round">
      <g stroke="${MARK.axes}" stroke-width="2.2"><path d="M43 50.5H54.5"/><path d="M43 50.5V39.5"/><path d="M43 50.5L37.5 55.5"/>
        <path d="M52 48L54.5 50.5L52 53"/><path d="M40.5 42L43 39.5L45.5 42"/></g>
      <path d="M11 51.5H29" stroke="${MARK.line}" stroke-width="3.4"/>
      <path d="M14.5 51.5V46.5H25.5V51.5" stroke="${MARK.line}" stroke-width="2.6"/>
      <path d="M20 46.5V32L35.5 19L47.5 28.5V34" stroke="${MARK.line}" stroke-width="3.4"/>
      <g stroke="${MARK.line}" stroke-width="2.6" fill="${MARK.ground}"><circle cx="20" cy="32" r="4.2"/>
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

/** Fixed decimals, however small the value is; a rounded zero has no sign. For columns of readings. */
export function fixed(value, digits) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return (Math.abs(value) < 0.5 / 10 ** digits ? 0 : value).toFixed(digits).replace("-", "−");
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
 * The one format for a judged value and its limit, wherever a pair is shown: three significant
 * figures, whole milliseconds; a percentage too small to matter reads "< 0.01".
 */
export function measureNum(value, unit) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  if (unit === "ms") return num(value, 0);
  if (unit === "%" && value >= 0 && value < 0.01) return "< 0.01";
  if (unit === "N") return fixed(value, 3);
  if (unit === "N·m") return fixed(value, 4);
  return smart(value);
}

export function measure(value, unit) {
  const text = measureNum(value, unit);
  return unit && text !== "—" ? `${text} ${unit}` : text;
}

/** A limit as it is stated, without padding zeros: 0.5 mm, 5 %. */
export function limit(value, unit) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${Number(Number(value).toPrecision(3))} ${unit || ""}`.trim();
}

/** Columns 结果 and 允许 of one check {value, unit, nominal, threshold}; a nominal value other than 0 is stated with it. */
export function judged({ value, unit, nominal, threshold }) {
  if (typeof value === "string") return [value, ""];
  if (!nominal) return [unit === "°" ? `${fixed(value, 3)}°` : measure(value, unit), unit === "°" ? `${limit(threshold)}°` : limit(threshold, unit)];
  return [unit ? measure(value, unit) : fixed(value, 4), `${limit(nominal)} ± ${limit(threshold, unit)}`];
}

// ---------------------------------------------------------------- stop reasons
/**
 * Stops the student or the window caused (fr5desk.motion: RELEASED, DISARMED, DISCONNECTING,
 * CLOSING and the window shell events): shown amber as 中断. Everything else — faults, e-stop,
 * heartbeat or 20004 timeouts, a lost control link — is a red stop.
 */
const USER_STOPS = ["松开运行按钮", "已取消运行", "断开实机连接", "软件退出", "窗口失去焦点", "窗口被最小化", "窗口被隐藏"];
/** What fr5desk.motion adds (SLOW_STOP, SLOW_PROOF) when the arm did not stand in time, whoever caused the stop. */
const LATE_STOPS = ["机械臂没有及时停下", "没能及时确认机械臂已经停住"];
export function isUserStop(reason) {
  const text = String(reason || "");
  return USER_STOPS.some((r) => text.startsWith(r)) && !LATE_STOPS.some((r) => text.includes(r));
}

// ---------------------------------------------------------------- formulas
/** A LaTeX formula as a DOM node (KaTeX, vendored). */
export function tex(source, { display = false } = {}) {
  const node = h(display ? "div.tex.tex-display" : "span.tex");
  katex.render(source, node, { displayMode: display, throwOnError: false, output: "html" });
  return node;
}

/**
 * Text with formulas: $…$ is LaTeX; the plain notation of the guide's tables (q̇_i, v_2, a_α2,
 * ρ_ix, e_i⁺) is turned into LaTeX too, so every symbol on the page is set in the same font.
 */
const MATH = /\$([^$]+)\$|([A-Za-z\u0394\u03b1-\u03c9])([\u0307\u0308]?)(?:_([A-Za-z0-9\u03b1\u03c9]+)|([\u1d62\u2c7c]))?([\u207a\u00b2]?)/gu;
const SUPER = { "\u207a": "^{+}", "\u00b2": "^{2}" };
const LETTERS = { "\u0394": "\\Delta ", "\u03b1": "\\alpha ", "\u03b5": "\\varepsilon ", "\u03c1": "\\rho ", "\u03c9": "\\omega " };
export function mathText(text) {
  const str = String(text ?? "");
  const frag = document.createDocumentFragment();
  let at = 0;
  for (const m of str.matchAll(MATH)) {
    let source = m[1];
    if (source === undefined) {
      const [, , letter, dot, sub, index, sup] = m;
      const part = str[m.index - 1] || "";
      const next = str[m.index + m[0].length] || "";
      // A bare letter is a symbol only with an accent or an index; words and units stay text.
      if (!(dot || sub || index) || /[A-Za-z]/.test(part) || /[A-Za-z]/.test(next)) continue;
      const base = LETTERS[letter] || letter;
      source = (dot ? `${dot === "\u0307" ? "\\dot" : "\\ddot"}{${base}}` : base) + subscript(sub || (index ? "i" : "")) + (SUPER[sup] || "");
    }
    if (m.index > at) frag.append(document.createTextNode(str.slice(at, m.index)));
    frag.append(tex(source));
    at = m.index + m[0].length;
  }
  if (at < str.length) frag.append(document.createTextNode(str.slice(at)));
  return frag;
}

/** J4 upright; α, ω before the index: the tangential and the centripetal part of an acceleration. */
function subscript(sub) {
  if (!sub) return "";
  if (/^J\d$/.test(sub)) return `_{J_${sub[1]}}`;
  if (/^[\u03b1\u03c9]/.test(sub)) return `_{${LETTERS[sub[0]]}${sub.slice(1)}}`;
  return `_{${sub}}`;
}

// ---------------------------------------------------------------- status words and notices
/** A short status word, told apart by colour only. */
export function chip(level, text) {
  return h(`span.chip.chip-${level}`, text);
}

/** A notice the student has to act on. */
export function banner(level, title, text) {
  const names = { warn: "warning", error: "error", info: "info" };
  return h(`div.banner.banner-${level}`, icon(names[level] || "info", 16),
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
 * modal({title, body: Node, actions: [{label, kind, value, submit, start}], dismissable})
 * Resolves with the value of the chosen action (null when dismissed). An action with
 * `submit` runs it first; if it throws, the dialog stays open and shows the error.
 * Enter takes the last action, or the one with `start`: 「取消」 where the other cannot be undone. In a
 * one-line field it takes the last action.
 */
export function modal({ title, body, actions = [], dismissable = true, width, onOpen }) {
  const root = document.getElementById("modal-root");
  return new Promise((resolve) => {
    const error = h("div.modal-error", { hidden: true });
    const footer = h("div.modal-actions");
    const dialog = h("div.modal", { role: "dialog", "aria-modal": "true", style: width ? { width: `${width}px` } : null },
      title ? h("div.modal-head",
        h("div.modal-title", title),
        dismissable ? h("button.icon-btn.modal-x", { type: "button", "aria-label": "关闭", on: { click: () => close(null) } }, icon("close", 16)) : null) : null,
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
    let start = null;
    for (const action of actions) {
      const btn = button(action.label, { kind: action.kind || "secondary" });
      if (action.start) start = btn;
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
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.isComposing && event.target.matches("input")) footer.lastChild.click();
    });
    root.append(backdrop);
    onOpen?.(close);
    const first = dialog.querySelector("input, textarea, select") || start || footer.lastChild;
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

/**
 * A typed number, or NaN. A Chinese input method may give full-width characters, 。 for the point
 * and − for the minus; commas are only taken between groups of three digits (1,234.5).
 */
const NUMBER = /^[+-]?([1-9]\d{0,2}(,\d{3})+|\d+)?(\.\d*)?(e[+-]?\d+)?$/i;
export function parseNumber(text) {
  const clean = String(text ?? "").normalize("NFKC").trim().replace("\u2212", "-").replace("\u3002", ".");
  if (!NUMBER.test(clean) || !/^[+-]?\.?\d/.test(clean)) return NaN;
  return Number(clean.replaceAll(",", ""));
}

export function segmented(options, value, onChange, { size } = {}) {
  const node = h(`div.segmented${size ? ".seg-" + size : ""}`, { role: "radiogroup" });
  for (const option of options) {
    const btn = h("button.seg", {
      type: "button", role: "radio", "aria-checked": String(option.value === value),
      disabled: !!option.disabled, title: option.title,
      on: { click: () => onChange(option.value) },
    }, h("span", option.label));
    if (option.value === value) btn.classList.add("is-on");
    node.append(btn);
  }
  return node;
}

export function tabs(items, active, onChange) {
  const bar = h("div.tabs", { role: "tablist" });
  for (const item of items) {
    const tab = h("button.tab", {
      type: "button", role: "tab", "aria-selected": String(item.key === active), disabled: !!item.disabled,
      on: { click: () => onChange(item.key) },
    }, h("span", mathText(item.label)));
    if (item.key === active) tab.classList.add("is-on");
    bar.append(tab);
  }
  return bar;
}

/** Compact data table; numeric cells are right-aligned with tabular figures. */
export function table(columns, rows, { cls, rowClass } = {}) {
  // A column is right-aligned when it is declared so, or when it holds nothing but numbers.
  const isNum = (cell) => typeof cell === "number" || (typeof cell === "string" && /^[−\-+]?\d[\d.,\s]*([eE][−\-+]?\d+)?$/.test(cell.trim()));
  const blank = (cell) => cell == null || cell === "" || cell === "—";
  const numeric = columns.map((col, c) => isNumericColumn(col)
    || (rows.some((row) => isNum(row[c])) && rows.every((row) => isNum(row[c]) || blank(row[c]))));
  const thead = h("thead", h("tr", columns.map((col, c) => h(`th${numeric[c] ? ".num" : ""}`, colLabel(col)))));
  const tbody = h("tbody");
  rows.forEach((row, index) => {
    const tr = h("tr");
    if (rowClass) {
      const extra = rowClass(row, index);
      if (extra) tr.className = extra;
    }
    row.forEach((cell, c) => {
      const td = h(`td${numeric[c] ? ".num" : ""}`);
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

export const JOINTS = ["J1", "J2", "J3", "J4", "J5", "J6"];

/** The three results as every legend and table head names them (`fr5lab.plotting.style` has the same names). */
export const SOURCES = { theory: "理论计算值", simulation: "仿真计算值", measured: "实验测量值" };

// ---------------------------------------------------------------- figures and tables
/** 图 5-1 …, 表 5-1 …: `number` is that of the step and the order on it; `more` follows in plain type. */
export function caption(kind, number, name, more) {
  return h(`figcaption.caption${kind === "表" ? ".is-table" : ""}`, h("span.caption-no", `${kind} ${number}`), h("span", mathText(name)), more ? h("span.caption-more", more) : null);
}

/** A figure with its caption beneath, or a table with its caption above. */
export function figure(kind, number, name, { more, cls } = {}, ...children) {
  const body = h("div.fig-body", children);
  const line = caption(kind, number, name, more);
  return h(`figure.fig${cls ? "." + cls : ""}`, kind === "表" ? [line, body] : [body, line]);
}

// ---------------------------------------------------------------- panel scaffolding
/** The text page: number and title of the step, one line on what to do, scrolling body and a fixed footer. */
export function panelFrame({ number, title, desc }) {
  const body = h("div.panel-body");
  const foot = h("div.panel-foot");
  const head = h("div.panel-head", h("div.chapter", h("span.chapter-no", { "aria-hidden": "true" }, String(number)), h("h2.panel-title", title)),
    desc ? h("p.panel-desc", mathText(desc)) : null);
  const node = h("div.panel-frame", head, body, foot);
  return { node, head, body, foot };
}

/** A titled section of the text page or of a page of the maintenance. */
export function section(title, { aside, cls } = {}, ...children) {
  const head = title
    ? h("div.psec-head", h("h3.psec-title", mathText(title)), aside ? h("div.psec-aside", aside) : null)
    : null;
  return h(`section.psec${cls ? "." + cls : ""}`, head, h("div.psec-body", children));
}

/**
 * A page of results in a frame. The page, which is also exported and printed, has a cold ground of its own; inside the
 * software it lies on the paper of the book. It shows once that is done, so the cold ground never flashes.
 */
export function paperFrame(cls, src, title) {
  const frame = h(`iframe.${cls}`, { src, title });
  frame.addEventListener("load", () => {
    frame.contentDocument?.head.append(h("style", `html { background: ${PAPER.ground}; } body { border-color: ${PAPER.edge}; }
      ::-webkit-scrollbar-thumb { background-color: ${PAPER.scroll}; } ::-webkit-scrollbar-thumb:hover { background-color: ${PAPER.scrollHover}; }`));
    frame.classList.add("is-ready");
  });
  return frame;
}

export function progressBar(fraction) {
  const known = Number.isFinite(fraction);
  const pct = known ? Math.round(Math.max(0, Math.min(1, fraction)) * 100) : 0;
  return h(`div.progress${known ? "" : ".is-indeterminate"}`, { role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100 },
    h("div.progress-track", h("div.progress-fill", { style: { width: `${pct}%` } })));
}

/** Number with digits chosen by magnitude (tables of mixed quantities). */
export function smart(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const a = Math.abs(value);
  if (a === 0) return "0";
  if (a < 0.01) return sci(value, 2);
  return num(value, a >= 100 ? 0 : a >= 10 ? 1 : a >= 1 ? 2 : 3);
}
