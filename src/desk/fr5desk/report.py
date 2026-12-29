"""The last step: the report (UI spec §8), a single-file HTML, a data zip and, with the shell, a PDF.

The HTML embeds the paper-style three-way PNGs as data URIs so it opens anywhere. It is written for
the student: results only, no station, fingerprint, engine or file bookkeeping (those stay in the
session records and the zip). This module writes that of experiment 2 and has what both reports share.
File names: ``实验二_<condition>_<student ids>_<YYYYMMDD_HHMMSS>``
with suffixes ``.html``, ``.pdf`` and ``.zip``. The PDF is printed by the
Qt shell (``QWebEnginePage.printToPdf``); a headless backend leaves it out and says so.
"""
from __future__ import annotations

import base64
import hashlib
import html
import math
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from fr5desk import compare, config, kinematics
from fr5desk.records import Session
from fr5desk.station import Station
from fr5lab.model import JOINT_NAMES

ZIP_SUFFIXES = {".csv", ".txt", ".json", ".md"}
CSS = """
@page { size: A4; margin: 16mm 16mm 18mm;
        @bottom-center { content: counter(page) " / " counter(pages);
                         font: 8.5pt "Noto Sans CJK SC", sans-serif; color: #6B7482; } }
body { font-family: "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", sans-serif; color: #1C222B;
       font-size: 10.5pt; line-height: 1.6; margin: 0 auto; max-width: 178mm; }
@media screen { html { background: #F4F5F7; }
                ::-webkit-scrollbar { width: 10px; } ::-webkit-scrollbar-track { background: transparent; }
                ::-webkit-scrollbar-thumb { background: #CDD2D9; border-radius: 6px; border: 2px solid transparent;
                                            background-clip: content-box; }
                body { box-sizing: border-box; max-width: 210mm; margin: 20px auto; padding: 18mm 16mm; background: #FFFFFF;
                       border: 1px solid #D9DDE3; } }
h1 { font-size: 20pt; font-weight: 600; text-align: center; margin: 0; }
h2 { font-size: 13pt; font-weight: 600; margin: 24px 0 8px; }
h3 { font-size: 10.5pt; font-weight: 600; margin: 14px 0 4px; }
p { margin: 6px 0; }
h2, h3 { break-after: avoid; page-break-after: avoid; }
h2 + p, h3 + p { break-after: avoid; page-break-after: avoid; }
.block { break-inside: avoid; page-break-inside: avoid; }
.subtitle { text-align: center; color: #4C5563; margin: 4px 0 0; }
.demo { text-align: center; color: #96560A; font-weight: 600; margin: 8px 0 0; }
.meta { display: flex; justify-content: center; gap: 36px; margin: 18px 0 0; padding: 8px 0;
        border: solid #B9C0CA; border-width: 1px 0; }
.meta span { color: #4C5563; margin-right: 8px; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 10px; font-size: 9.5pt; }
th, td { padding: 4px 10px 4px 0; text-align: left; vertical-align: top; border-bottom: 1px solid #E7E9ED; }
th { font-weight: 600; white-space: nowrap; border-top: 1px solid #1C222B; border-bottom: 1px solid #1C222B; }
th:last-child, td:last-child { padding-right: 0; }
th.num, td.num { text-align: right; }
:is(th, td).num + :is(th, td):last-child:not(.num) { padding-left: 14px; }
tr { break-inside: avoid; page-break-inside: avoid; }
table.keep { break-inside: avoid; page-break-inside: avoid; }
table.kv td:first-child { white-space: nowrap; width: 1%; }
tr:last-child td { border-bottom: 1px solid #1C222B; }
td.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
p.note { break-before: avoid; page-break-before: avoid; font-size: 9pt; margin: -4px 0 10px; }
.mx { font-family: "DejaVu Sans", "Segoe UI", "Noto Sans", serif; }
sub { font-size: 75%; }
.fail { color: #96590A; font-weight: 600; }
.muted { color: #4C5563; }
.figs { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm 6mm; margin: 10px 0; }
figure { margin: 0; text-align: center; break-inside: avoid; page-break-inside: avoid; }
figure img { width: 92%; }
figure:nth-of-type(odd):last-of-type { grid-column: 1 / -1; justify-self: center; width: calc(50% - 3mm); }
figcaption, .figs-note { font-size: 9pt; }
.figs-note { grid-column: 1 / -1; margin: 0; }
.analysis { white-space: pre-wrap; }
"""
# How each error is stated; a relative one is given as a percentage of the theory maximum.
STATISTICS = {"rms/peak": "均方根误差", "max/peak": "最大误差", "max": "最大误差", "rms": "均方根误差", "lag": "—"}
OUTCOMES = {"completed": "完成", "interrupted": "中断", "failed": "失败"}
_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUBSCRIPT = re.compile(r"(?<=[A-Za-z\u0300-\u036f])_([A-Za-z0-9]+)")
_ACCENTED = re.compile(r"([A-Za-z][\u0300-\u036f]+)")
_MINUS = re.compile(r"(?<![\w.])-(?=\d)")


def _e(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _m(value: object) -> str:
    """Escaped text of the guide's tables with its notation set: v_i → v<sub>i</sub>, q̇ in a font
    that places the dot over the letter (as the UI does), and − for negative numbers."""
    text = _MINUS.sub("−", _e(value))
    text = _SUBSCRIPT.sub(r"<sub>\1</sub>", text)
    return _ACCENTED.sub(r'<span class="mx">\1</span>', text)


def _num(value: object, digits: int = 4) -> str:
    """``digits`` significant figures, small or large values as mantissa ×10ⁿ, − for negatives."""
    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return _e(value)
    if not math.isfinite(number):
        return "—"
    text = f"{number:.{digits}g}"
    if "e" in text:
        mantissa, exponent = text.split("e")
        text = f"{mantissa}×10{str(int(exponent)).translate(_SUPERSCRIPT)}"
    return text.replace("-", "−")


def _fixed(values: Iterable[float], digits: int = 3) -> str:
    return ", ".join(f"{float(v):.{digits}f}".replace("-", "−") for v in values)


def _verdict(passed: Optional[bool]) -> str:
    if passed is None:
        return '<span class="muted">—</span>'
    return "合格" if passed else '<span class="fail">超差</span>'


def _table(header: Iterable[str], rows: Iterable[Iterable[str]], cls: str = "") -> str:
    """Header cells are plain text (notation set by _m); body cells are HTML already.
    A column whose first cell is right-aligned (``td.num``) gets a right-aligned header too."""
    rows = [list(row) for row in rows]
    classes = " ".join(filter(None, [cls, "keep" if len(rows) <= 12 else ""]))
    numeric = {index for index, cell in enumerate(rows[0] if rows else []) if cell.startswith("<td class='num'")}
    head = "".join(f"<th class='num'>{_m(cell)}</th>" if index in numeric else f"<th>{_m(cell)}</th>"
                   for index, cell in enumerate(header))
    body = "".join("<tr>" + "".join(cell if cell.startswith("<td") else f"<td>{cell}</td>" for cell in row) + "</tr>"
                   for row in rows)
    return f"<table class='{classes}'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _image(path: Path) -> str:
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"


def base_name(session: Session, preset: str = "", when: Optional[datetime] = None) -> str:
    when = when or datetime.now()
    students = re.sub(r"[^\w-]+", "_", "-".join(session.data["students"]))
    return "_".join(filter(None, [config.EXPERIMENT_NAMES[session.experiment], preset, students, f"{when:%Y%m%d_%H%M%S}"]))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _measured_rows(result: Dict[str, object]) -> List[Dict[str, object]]:
    """Measured-vs-theory judgements and the lag, when one was found (the simulation has its own section)."""
    rows = [row for row in result.get("rows", []) if row.get("source") != "仿真"]
    return rows + ([dict(result["lag"], quantity="滞后", statistic="lag")] if _aligned(result) else [])


def _aligned(result: Dict[str, object]) -> bool:
    return (result.get("lag") or {}).get("value") is not None


def outline(session: Optional[Session], condition: Optional[Dict[str, object]], hand: Optional[Dict[str, object]],
            theory: Optional[Dict[str, object]], simulation: Optional[Dict[str, object]],
            result: Optional[Dict[str, object]]) -> List[Dict[str, object]]:
    """The report's sections and whether each has its results; the app's report step names the missing ones."""
    if session is None:
        return []
    runs = session.real_runs() if session.fingerprint else []
    analysis = str((result or {}).get("analysis") or "").strip()
    return [
        {"name": "预习", "ok": bool(session.data.get("quiz"))},
        {"name": "工况", "ok": bool(condition and condition.get("ok"))},
        {"name": "手算核对", "ok": bool((hand or {}).get("unlocked"))},
        {"name": "理论计算", "ok": bool(theory)},
        {"name": "仿真", "ok": (simulation or {}).get("state") == "done"},
        {"name": "实机运行", "ok": any(run["outcome"] == "completed" for run in runs)},
        {"name": "三方对照", "ok": bool(result)},
        {"name": "误差分析与结论", "ok": bool(analysis)},
    ]


def opening(session: Session, station: Station) -> str:
    """Everything before the first section."""
    title = f"{config.EXPERIMENT_NAMES[session.experiment]}（{config.EXPERIMENT_SUBJECTS[session.experiment]}）实验报告"
    institution = str(station.get("station.institution") or "")
    meta = [("学号", "、".join(session.data["students"])), ("日期", session.data["started_at"][:10])]
    return ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
            f"<title>{title}</title><style>{CSS}</style></head><body><h1>{title}</h1>"
            f"<p class='subtitle'>{_e(config.EXPERIMENT_TITLES[session.experiment])}</p>"
            + (f"<p class='subtitle'>{_e(institution)}</p>" if institution else "")
            + ("<p class='demo'>演示数据，不是实测结果</p>" if session.data.get("demo") else "")
            + "<div class='meta'>" + "".join(f"<div><span>{_e(k)}</span>{_e(v)}</div>" for k, v in meta) + "</div>")


def render(session: Session, station: Station) -> str:
    data = session.data
    condition = kinematics.condition_payload(session) or {}
    hand = kinematics.handcalc_payload(session) or {}
    theory = kinematics.theory_payload(session) or {}
    simulation = kinematics.simulation_payload(session) or {}
    result = compare.payload(session) or {}
    runs = session.real_runs()
    quiz = data.get("quiz")
    parts: List[str] = [opening(session, station)]

    parts.append("<h2>1 预习</h2>")
    parts.append(f"<p>预习题答对 {quiz['correct']} / {quiz['total']}。</p>" if quiz else "<p class='muted'>未作答。</p>")

    parts.append("<h2>2 工况</h2>")
    if condition:
        turns = [f"{name} 转 {delta:+g}°".replace("-", "−")
                 for name, delta in zip(JOINT_NAMES, condition.get("delta_deg", [])) if delta]
        parts.append(f"<p>工况 {_e(condition.get('preset'))}：{_e('、'.join(turns))}，用时 {condition.get('duration_s', 0):g} s。</p>")
        parts.append(_table(["关节角 / °", *JOINT_NAMES], [
            [label, *(f"<td class='num'>{_fixed([value], 3)}</td>" for value in condition.get(key, []))]
            for label, key in (("起始", "start_deg"), ("终止", "end_deg"))], cls="kv"))

    parts.append("<h2>3 手算核对</h2>")
    if hand and not any(item["tries"] for item in hand["items"]):
        parts.append("<p>没有提交手算结果。</p>")
    elif hand:
        parts.append(f"<p>计算时刻 t<sub>k</sub> = {hand['time_s']:.3f} s 时 {_e(hand['point'])} 的运动。</p>")
        rows = []
        for item in hand["items"]:
            judgement = item.get("judgement") or {}
            rows.append([_m(item["label"]), _e(item["unit"]), _e(", ".join(_num(v) for v in (item.get("last") or []))),
                         _e(", ".join(_num(v) for v in (item.get("answer") or []))),
                         f"<td class='num'>{_num(judgement['value'], 3) + ' %' if judgement else ''}</td>", f"<td class='num'>{_e(item['tries'])}</td>",
                         _verdict(item["passed"] if item["tries"] else None)])
        parts.append(_table(["项目", "单位", "手算值", "理论值", "误差", "提交次数", "结果"], rows))

    parts.append("<h2>4 理论计算</h2>")
    if theory:
        peaks = theory.get("peaks", {})
        parts.append(f"<p>J4 的最大位移 {_num(peaks.get('position_mm'))} mm，最大速度 {_num(peaks.get('speed_mm_s'))} mm/s，"
                     f"最大加速度 {_num(peaks.get('accel_mm_s2'))} mm/s²。</p>")
        if theory.get("tables") and theory.get("tables_time_s") is not None:
            parts.append(f"<p>以下各表为 t = {theory['tables_time_s']:.3f} s 时的计算结果。</p>")
        for table in theory.get("tables", []):
            parts.append(f"<div class='block'><h3>{_m(table['title'])}</h3>"
                         + _table(table["columns"], [[_m(cell) for cell in row] for row in table["rows"]], cls="kv")
                         + "".join(f"<p class='muted note'>{_m(note)}</p>" for note in table.get("notes", []))
                         + "</div>")

    parts.append("<h2>5 仿真</h2>")
    if simulation.get("state") == "done":
        parts.append("<p>让机械臂的三维模型按同样的关节运动转动，与理论结果比较。误差以理论最大值的百分比表示。</p>")
        parts.append(_table(["物理量", "比较方法", "误差", "允许误差", "结果"], [
            [_e(j["label"].removeprefix("仿真")), _e(STATISTICS.get(j["statistic"], j["statistic"])),
             f"<td class='num'>{_num(j['value'], 3)} {_e(j['unit'])}</td>",
             f"<td class='num'>{_num(j['threshold'], 3)} {_e(j['unit'])}</td>", _verdict(j["passed"])]
            for j in simulation.get("judgements", [])]))
    else:
        parts.append("<p class='muted'>未完成。</p>")

    parts.append("<h2>6 实机运行</h2>")
    if runs:
        parts.append(_table(["运行", "结果", "用时 / s", "比理论滞后 / ms"], [
            [f"第 {_e(run['index'])} 次", _e(OUTCOMES.get(run["outcome"], run["outcome"])
                                  + ("" if run["outcome"] == "completed" else f"（{run['reason']}）")),
             f"<td class='num'>{_num(run.get('duration_s'))}</td>", f"<td class='num'>{_num(run.get('lag_ms'))}</td>"]
            for run in runs]))
    else:
        parts.append("<p class='muted'>没有实机运行。</p>")

    parts.append("<h2>7 三方对照</h2>")
    if result:
        parts.append(f"<p>采用第 {result['run']} 次运行的实测数据，"
                     + ("已按滞后时间与理论曲线对齐。" if _aligned(result) else "它与理论曲线的时间没有对上，误差不作判定。")
                     + "实测加速度由前后 144 ms 内的实测位置作二次拟合求得。</p>")
        rows = []
        for r in _measured_rows(result):
            judged = r["passed"] is not None
            threshold = ("—" if not judged else f"{_num(r['threshold'], 3)} {_e(r['unit'])}" if r["statistic"] != "lag"
                         else _e(r.get("note") or "0～150 ms"))
            rows.append([_e(r["quantity"]), _e(STATISTICS.get(r["statistic"], r["statistic"])),
                         f"<td class='num'>{_num(r['value'], 3)} {_e(r['unit'])}</td>",
                         f"<td class='num'>{threshold}</td>", _verdict(r["passed"]) if judged else "不作判定"])
        parts.append(_table(["物理量", "比较方法", "误差", "允许误差", "结果"], rows))
        parts.extend(f"<p class='muted note'>{_e(r['note'])}。</p>" for r in result["rows"]
                     if r["passed"] is None and _aligned(result))
        figures = [(figure["title"], session.directory / figure["png"].removeprefix("/files/"))
                   for figure in result.get("figures", [])]
        figures = [(title, path) for title, path in figures if path.is_file()]
        if figures:
            parts.append("<div class='figs'>" + "".join(
                f"<figure><img src='{_image(path)}' alt='{_e(title)}'><figcaption>图 {number} {_e(title)}</figcaption></figure>"
                for number, (title, path) in enumerate(figures, start=1))
                + "<p class='muted figs-note'>每幅图的上部为理论、仿真和实测曲线，下部为与理论的误差（对数坐标），黑线为允许误差。</p></div>")
    else:
        parts.append("<p class='muted'>未生成。</p>")

    parts.append("<h2>8 误差分析与结论</h2>")
    parts.append(f"<div class='analysis'>{_e(result.get('analysis') or '未填写。')}</div>")

    parts.append("</body></html>")
    return "".join(parts)


def export(session: Session, station: Station) -> Dict[str, object]:
    preset = (kinematics.condition_payload(session) or {}).get("preset", "x")
    return write(session, base_name(session, preset), render(session, station))


def write(session: Session, name: str, page: str) -> Dict[str, object]:
    """Write the HTML and the zip; the PDF path is returned for the shell to print into."""
    fingerprint = session.fingerprint
    directory = session.directory / "report"
    directory.mkdir(parents=True, exist_ok=True)
    html_path = directory / f"{name}.html"
    html_path.write_text(page, encoding="utf-8")
    zip_path = directory / f"{name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(session.directory / "session.json", "session.json")
        for folder in ("conditions", "calibration"):
            for path in sorted(session.directory.joinpath(folder).rglob("*")):
                if path.is_file() and path.suffix in ZIP_SUFFIXES:
                    archive.write(path, session.relative(path))
        archive.write(html_path, html_path.name)
    stored = {"ready": True, "base_name": name,
              "files": {"html": "/files/" + session.relative(html_path), "zip": "/files/" + session.relative(zip_path),
                        "pdf": None},
              "pdf_path": str(directory / f"{name}.pdf"),
              "hashes": {"html": _sha256(html_path), "zip": _sha256(zip_path)}}
    session.update_progress(fingerprint=fingerprint, report=stored)
    session.event("report_exported", name=name, html_sha256=stored["hashes"]["html"])
    session.complete_step("report", fingerprint)
    return stored


def pdf_written(session: Session, path: Path) -> None:
    """Attach the printed PDF to the export that asked for it, whichever condition is current now."""
    if not Path(path).is_file():
        return
    for fingerprint in session.data["conditions"]:
        stored = dict(session.progress(fingerprint).get("report") or {})
        if stored.get("pdf_path") == str(path):
            break
    else:
        return
    stored["files"] = {**stored["files"], "pdf": "/files/" + session.relative(Path(path))}
    stored["hashes"] = {**stored.get("hashes", {}), "pdf": _sha256(Path(path))}
    session.update_progress(fingerprint=fingerprint, report=stored)
    session.event("report_pdf", sha256=stored["hashes"]["pdf"])


def payload(session: Optional[Session]) -> Optional[Dict[str, object]]:
    if session is None or session.fingerprint is None:
        return None
    stored = session.progress().get("report")
    return None if not stored else {key: value for key, value in stored.items() if key != "pdf_path"}
