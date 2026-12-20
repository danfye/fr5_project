"""Step 8: the report (UI spec §8): a single-file HTML, a data zip and, with the shell, a PDF.

The HTML embeds the paper-style three-way PNGs as data URIs so it opens anywhere. It is written for
the student: results only, no station, fingerprint, engine or file bookkeeping (those stay in the
session records and the zip). File names: ``实验二_<condition>_<student ids>_<YYYYMMDD_HHMMSS>``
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
from typing import Dict, Iterable, List, Optional, Tuple

from fr5desk import compare, config, kinematics
from fr5desk.records import Session
from fr5desk.station import Station

ICON = config.STATIC_DIR / "assets" / "icon.svg"
ZIP_SUFFIXES = {".csv", ".txt", ".json", ".md"}
CSS = """
@page { size: A4; margin: 16mm 14mm 18mm;
        @bottom-center { content: "第 " counter(page) " / " counter(pages) " 页";
                         font: 8pt "Noto Sans CJK SC", sans-serif; color: #7B8696; } }
body { font-family: "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", sans-serif; color: #18212F;
       font-size: 10.5pt; line-height: 1.55; margin: 0 auto; max-width: 182mm; }
h1 { font-size: 22pt; color: #1F3A5F; margin: 6px 0 2px; }
h2 { font-size: 13pt; color: #1F3A5F; border-bottom: 1.5px solid #1F3A5F; padding-bottom: 3px; margin: 22px 0 10px; }
h3 { font-size: 11pt; margin: 14px 0 6px; }
h2, h3 { break-after: avoid; page-break-after: avoid; }
h2 + p, h3 + p { break-after: avoid; page-break-after: avoid; }
.block { break-inside: avoid; page-break-inside: avoid; }
.cover { display: flex; gap: 18px; align-items: center; padding: 26px 0 18px; border-bottom: 3px solid #1F3A5F; }
.cover svg, .cover img { width: 64px; height: 64px; flex: none; }
.subtitle { color: #4A5566; font-size: 11pt; }
.nowrap { white-space: nowrap; }
.meta { display: grid; grid-template-columns: repeat(3, auto); gap: 6px 24px; margin: 16px 0;
        border: 1px solid #DDE3EA; background: #F8FAFC; border-radius: 6px; padding: 12px 14px; }
.meta div span { color: #7B8696; margin-right: 8px; white-space: nowrap; }
ol.toc { list-style: none; padding: 0; margin: 14px 0; }
ol.toc li { display: flex; gap: 10px; align-items: baseline; padding: 4px 0; border-bottom: 1px dotted #C5CDD8; }
ol.toc .n { color: #1F3A5F; font-weight: 600; width: 1.4em; }
ol.toc .name { flex: 1; }
ol.toc .detail { color: #4A5566; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 10px; font-size: 9.5pt; }
th, td { border: 1px solid #DDE3EA; padding: 3px 6px; text-align: left; vertical-align: top; }
th { background: #F3F5F8; font-weight: 600; white-space: nowrap; }
th.num { text-align: right; }
tr { break-inside: avoid; page-break-inside: avoid; }
table.keep { break-inside: avoid; page-break-inside: avoid; }
table.kv td:first-child { white-space: nowrap; width: 1%; color: #4A5566; }
td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
p.note { break-before: avoid; page-break-before: avoid; font-size: 9pt; margin: -4px 0 10px; }
.mx { font-family: "DejaVu Sans", "Segoe UI", "Noto Sans", serif; }
sub { font-size: 75%; }
.pass { color: #2E7D5B; font-weight: 600; } .fail { color: #C62828; font-weight: 600; }
.muted { color: #7B8696; }
.figs { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm 6mm; margin: 10px 0; }
figure { margin: 0; text-align: center; break-inside: avoid; page-break-inside: avoid; }
figure img { width: 100%; }
figcaption { font-size: 9pt; color: #4A5566; }
.figs-note { grid-column: 1 / -1; font-size: 9pt; margin: 0; }
.analysis { white-space: pre-wrap; border: 1px solid #DDE3EA; background: #F8FAFC; padding: 8px 10px; border-radius: 6px; }
"""
STATISTICS = {"rms/peak": "RMS/峰值", "max/peak": "max/峰值", "max": "max", "rms": "RMS", "lag": "估计值"}
BLANK = {"", "—", "-"}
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
    return '<span class="pass">合格</span>' if passed else '<span class="fail">超差</span>'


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


def base_name(session: Session, preset: str, when: Optional[datetime] = None) -> str:
    when = when or datetime.now()
    students = re.sub(r"[^\w-]+", "_", "-".join(session.data["students"]))
    return f"{config.EXPERIMENT_NAMES['e2']}_{preset}_{students}_{when:%Y%m%d_%H%M%S}"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prune(columns: List[str], rows: List[List[str]]) -> Tuple[List[str], List[List[str]]]:
    """Drop the guide-table columns the platform leaves empty, and rows with nothing but a label
    (and unit); a lone "-" becomes "—"."""
    rows = [["—" if str(cell).strip() == "-" else str(cell) for cell in row] for row in rows]
    keep = [index for index in range(len(columns))
            if index == 0 or any(row[index].strip() not in BLANK for row in rows)]
    label_columns = {0} | {index for index in keep if columns[index] == "单位"}
    rows = [[row[index] for index in keep] for row in rows]
    columns = [columns[index] for index in keep]
    rows = [row for row in rows if any(cell.strip() not in BLANK
                                       for position, cell in enumerate(row) if keep[position] not in label_columns)]
    return columns, rows


def _judged(rows: Iterable[Dict[str, object]]) -> str:
    rows = list(rows)
    return f"合格 {sum(bool(row.get('passed')) for row in rows)} / {len(rows)} 项"


def _measured_rows(result: Dict[str, object]) -> List[Dict[str, object]]:
    """Measured-vs-theory judgements and the lag (the simulation rows have their own section)."""
    rows = [row for row in result.get("rows", []) if row.get("source") != "仿真"]
    return rows + ([dict(result["lag"], quantity="滞后", statistic="lag")] if result.get("lag") else [])


def outline(session: Optional[Session], condition: Optional[Dict[str, object]], hand: Optional[Dict[str, object]],
            theory: Optional[Dict[str, object]], simulation: Optional[Dict[str, object]],
            result: Optional[Dict[str, object]]) -> List[Dict[str, object]]:
    """The report's sections with a one-line result each; the app's report step shows the same list."""
    if session is None:
        return []
    quiz = session.data.get("quiz")
    runs = session.real_runs() if session.fingerprint else []
    completed = sum(run["outcome"] == "completed" for run in runs)
    hand, theory, simulation, result = hand or {}, theory or {}, simulation or {}, result or {}
    analysis = str(result.get("analysis") or "").strip()
    simulated = simulation.get("state") == "done"
    return [
        {"name": "预习", "ok": bool(quiz), "detail": f"答对 {quiz['correct']} / {quiz['total']}" if quiz else "未作答"},
        {"name": "工况", "ok": bool(condition and condition.get("ok")),
         "detail": f"工况 {condition.get('preset')}" if condition else "未确定"},
        {"name": "手算核对", "ok": bool(hand.get("unlocked")),
         "detail": _judged({"passed": item.get("passed")} for item in hand.get("items", [])) if hand else "未完成"},
        {"name": "理论计算", "ok": bool(theory), "detail": "表 4.2-1～4.2-7" if theory else "未计算"},
        {"name": "仿真", "ok": simulated, "detail": _judged(simulation.get("judgements", [])) if simulated else "未完成"},
        {"name": "实机运行", "ok": completed > 0, "detail": f"完成 {completed} 次" if runs else "未运行"},
        {"name": "三方对照", "ok": bool(result), "detail": _judged(_measured_rows(result)) if result else "未生成"},
        {"name": "误差分析与结论", "ok": bool(analysis), "detail": "已填写" if analysis else "未填写"},
    ]


def render(session: Session, station: Station) -> str:
    data = session.data
    condition = kinematics.condition_payload(session) or {}
    hand = kinematics.handcalc_payload(session) or {}
    theory = kinematics.theory_payload(session) or {}
    simulation = kinematics.simulation_payload(session) or {}
    result = compare.payload(session) or {}
    runs = session.real_runs()
    quiz = data.get("quiz")
    icon = ICON.read_text(encoding="utf-8") if ICON.is_file() else ""
    institution = str(station.get("station.institution") or "")
    parts: List[str] = [f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
                        f"<title>实验二（运动学）实验报告</title><style>{CSS}</style></head><body>"]
    parts.append(f"<div class='cover'>{icon}<div><h1>实验二（运动学）实验报告</h1>"
                 f"<div class='subtitle'>{_e(config.EXPERIMENT_TITLES['e2'])}</div>"
                 + (f"<div class='subtitle nowrap'>{_e(institution)}</div>" if institution else "") + "</div></div>")
    meta = [("日期", data["started_at"][:10]), ("学号", "、".join(data["students"])),
            ("工况", condition.get("preset", "—"))]
    parts.append("<div class='meta'>" + "".join(f"<div><span>{_e(k)}</span>{_e(v)}</div>" for k, v in meta) + "</div>")
    parts.append("<ol class='toc'>" + "".join(
        f"<li><span class='n'>{number}</span><span class='name'>{_e(item['name'])}</span>"
        f"<span class='detail'>{_e(item['detail'])}</span></li>"
        for number, item in enumerate(outline(session, condition, hand, theory, simulation, result), 1))
        + "</ol>")

    parts.append("<h2>1 预习</h2>")
    parts.append(f"<p>预习题答对 {quiz['correct']} / {quiz['total']}。</p>" if quiz else "<p class='muted'>未作答。</p>")

    parts.append("<h2>2 工况</h2>")
    if condition:
        parts.append(_table(["项目", "值"], [
            ["工况", _e(condition.get("preset"))],
            ["幅度", _e("、".join(f"{v:g}°" for v in condition.get("amplitudes_deg", [])))],
            ["时长", _e(f"{condition.get('duration_s', 0):g} s")],
            ["起始位形 / °", _e(_fixed(condition.get("start_deg", [])))],
            ["终止位形 / °", _e(_fixed(condition.get("end_deg", [])))],
        ], cls="kv"))

    parts.append("<h2>3 手算核对</h2>")
    if hand:
        parts.append(f"<p>时刻 t<sub>k</sub> = {_num(hand['time_s'])} s，目标点 {_e(hand['point'])}。</p>")
        rows = []
        for item in hand["items"]:
            judgement = item.get("judgement") or {}
            rows.append([_m(item["label"]), _e(item["unit"]), _e(", ".join(_num(v) for v in (item.get("last") or []))),
                         _e(", ".join(_num(v) for v in (item.get("answer") or []))),
                         f"<td class='num'>{_num(judgement.get('value'), 3)} %</td>", _e(item["tries"]),
                         _verdict(item["passed"] if item["tries"] else None)])
        parts.append(_table(["项目", "单位", "学生值", "理论值", "相对误差", "提交次数", "判定"], rows))

    parts.append("<h2>4 理论计算</h2>")
    if theory:
        peaks = theory.get("peaks", {})
        parts.append(f"<p>J4 位移峰值 {_num(peaks.get('position_mm'))} mm，速度峰值 {_num(peaks.get('speed_mm_s'))} mm/s，"
                     f"加速度峰值 {_num(peaks.get('accel_mm_s2'))} mm/s²。</p>")
        for table in theory.get("tables", []):
            columns, rows = _prune(table["columns"], table["rows"])
            parts.append(f"<div class='block'><h3>{_m(table['title'])}</h3>"
                         + _table(columns, [[_m(cell) for cell in row] for row in rows], cls="kv")
                         + "".join(f"<p class='muted note'>{_m(note)}</p>" for note in table.get("notes", []))
                         + "</div>")

    parts.append("<h2>5 仿真</h2>")
    if simulation.get("state") == "done":
        parts.append("<p>仿真按同一关节运动驱动机械臂三维模型，与理论比较最大误差。</p>"
                     if not simulation.get("preview") else f"<p class='muted'>{_e(simulation.get('message'))}</p>")
        parts.append(_table(["物理量", "指标", "数值", "阈值", "判定"], [
            [_e(j["label"].removeprefix("仿真")), _e(STATISTICS.get(j["statistic"], j["statistic"])),
             f"<td class='num'>{_num(j['value'], 3)} {_e(j['unit'])}</td>",
             f"<td class='num'>≤ {_num(j['threshold'], 3)} {_e(j['unit'])}</td>", _verdict(j["passed"])]
            for j in simulation.get("judgements", [])]))
    else:
        parts.append("<p class='muted'>未完成。</p>")

    parts.append("<h2>6 实机运行</h2>")
    if runs:
        parts.append(_table(["次", "结果", "时长 / s", "滞后 / ms"], [
            [_e(run["index"]), _e(OUTCOMES.get(run["outcome"], run["outcome"])
                                  + ("" if run["outcome"] == "completed" else f"（{run['reason']}）")),
             f"<td class='num'>{_num(run.get('duration_s'))}</td>", f"<td class='num'>{_num(run.get('lag_ms'))}</td>"]
            for run in runs]))
    else:
        parts.append("<p class='muted'>没有实机运行。</p>")

    parts.append("<h2>7 三方对照</h2>")
    if result:
        parts.append(f"<p>选用第 {result['run']} 次运行。实测按估计滞后对齐，加速度由 ±144 ms 局部二次拟合得到；"
                     "速度、加速度用整段误差的 RMS 与判据比较。</p>")
        rows = []
        for r in _measured_rows(result):
            threshold = (f"≤ {_num(r['threshold'], 3)} {_e(r['unit'])}" if r["statistic"] != "lag"
                         else _e(r.get("note") or "0–150 ms"))
            rows.append([_e(r["quantity"]), _e(STATISTICS.get(r["statistic"], r["statistic"])),
                         f"<td class='num'>{_num(r['value'], 3)} {_e(r['unit'])}</td>",
                         f"<td class='num'>{threshold}</td>", _verdict(r["passed"])])
        parts.append(_table(["物理量", "指标", "数值", "阈值", "判定"], rows))
        figures = [(figure["title"], session.directory / figure["png"].removeprefix("/files/"))
                   for figure in result.get("figures", [])]
        figures = [(title, path) for title, path in figures if path.is_file()]
        if figures:
            parts.append("<div class='figs'>" + "".join(
                f"<figure><img src='{_image(path)}' alt='{_e(title)}'><figcaption>图 {number} {_e(title)}</figcaption></figure>"
                for number, (title, path) in enumerate(figures, start=1))
                + "<p class='muted figs-note'>各图上为理论、仿真与实测，下为相对理论的误差与判据线（对数坐标）。</p></div>")
    else:
        parts.append("<p class='muted'>未生成。</p>")

    parts.append("<h2>8 误差分析与结论</h2>")
    parts.append(f"<div class='analysis'>{_e(result.get('analysis') or '（未填写）')}</div>")

    parts.append("</body></html>")
    return "".join(parts)


def export(session: Session, station: Station) -> Dict[str, object]:
    """Write the HTML and the zip; the PDF path is returned for the shell to print into."""
    fingerprint = session.fingerprint
    preset = (kinematics.condition_payload(session) or {}).get("preset", "x")
    name = base_name(session, preset)
    directory = session.directory / "report"
    directory.mkdir(parents=True, exist_ok=True)
    html_path = directory / f"{name}.html"
    html_path.write_text(render(session, station), encoding="utf-8")
    zip_path = directory / f"{name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(session.directory / "session.json", "session.json")
        for path in sorted(session.directory.joinpath("conditions").rglob("*")):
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
