// Fields for values the student has calculated: every item may be submitted three times. The backend judges;
// here the numbers typed are kept, checked for being numbers and collected.

import { h, chip, parseNumber, mathText, measure, limit, SOURCES } from "./ui.js";

/** passed, exhausted (no try left), failed (may try again) or pending. */
export function itemState(item) {
  if (item.passed) return "passed";
  if (item.tries >= item.max_tries) return "exhausted";
  return item.tries > 0 ? "failed" : "pending";
}

export class AnswerSheet {
  /** `store` keeps what was typed, by item key; `onInput` is called after every change. */
  constructor(store, onInput) {
    this.store = store;
    this.onInput = onInput;
  }

  /** One item: `names` in front of its fields, `answer` (called `answerName`) once it may be shown, `note` below a wrong value. */
  row(item, { label, names = [""], unit = item.unit, answer, answerName = SOURCES.theory, note, disabled = false }) {
    const state = itemState(item);
    const locked = state === "passed" || state === "exhausted" || disabled;
    const typed = this.store[item.key] ||= names.map((_, i) => (item.last ? String(item.last[i]) : ""));
    // x, y, z stand inside their field; a formula needs more room.
    const inputs = h(`div.hc-inputs.hc-n${names.length}`, { class: names.some((name) => name instanceof Node) ? "is-tex" : "" });
    names.forEach((name, i) => {
      const input = h("input.input.hc-input", {
        type: "text", inputmode: "decimal", value: typed[i], disabled: locked,
        "aria-label": `${item.label} ${typeof name === "string" ? name : i + 1}`.trim(), autocomplete: "off", spellcheck: "false",
      });
      const cell = h("label.hc-cell", name ? h("span.hc-axis", name) : null, input);
      const mark = () => cell.classList.toggle("is-invalid", input.value.trim() !== "" && !Number.isFinite(parseNumber(input.value)));
      mark();
      input.addEventListener("input", () => {
        typed[i] = input.value;
        mark();
        this.onInput();
      });
      inputs.append(cell);
    });
    const result = {
      passed: chip("ok", "正确"), failed: chip("warn", `还可提交 ${item.max_tries - item.tries} 次`),
      exhausted: chip("warn", "3 次已用完"), pending: null,
    }[state];
    const j = item.judgement;
    const wrong = !j || item.passed ? null : note || `误差 ${measure(j.value, j.unit)}，应不超过 ${limit(j.threshold, j.unit)}`;
    return h("div.hc-item", { dataset: { state } },
      h("div.hc-head", h("span.hc-label", mathText(label)), unit ? h("span.hc-unit", unit) : null, result),
      inputs, wrong ? h("div.hc-note", wrong) : null, answer ? h("div.hc-note", `${answerName} ${answer}`) : null);
  }

  /** What can be submitted: complete, still open, and not the numbers of the last wrong try. */
  pending(items) {
    const values = {};
    for (const item of items || []) {
      if (item.passed || item.tries >= item.max_tries) continue;
      const nums = (this.store[item.key] || []).map(parseNumber);
      if (!nums.length || !nums.every(Number.isFinite)) continue;
      if (item.last?.length === nums.length && item.last.every((v, i) => Math.abs(v - nums[i]) < 1e-12)) continue;
      values[item.key] = nums;
    }
    return values;
  }
}
