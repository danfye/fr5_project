"""The report of experiment 3; layout and helpers are those of :mod:`fr5desk.report`."""
from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Tuple

import numpy as np

from fr5desk import dynamics, report
from fr5desk.records import Session
from fr5desk.report import _e, _num, _table, _verdict
from fr5desk.station import Station
from fr5lab.plotting import dynamics as plotting
from fr5lab.plotting.style import DIAGNOSTIC_DPI, paper_rc

_DIGITS = {"N": 2, "N·m": 3, "J": 3, "mm": 1, "mm/s": 1}
_COMPONENTS = {"Fz": "F<sub>z</sub>", "Fx": "F<sub>x</sub>", "My": "M<sub>y</sub>"}
_KEYS = (*dynamics.QUANTITIES, "W")


def _cell(value: Optional[float], unit: str = "", digits: Optional[int] = None) -> str:
    if value is None:
        return "<td class='num'>—</td>"
    text = f"{value:.{_DIGITS.get(unit, 2) if digits is None else digits}f}"
    return f"<td class='num'>{text.lstrip('-') if float(text) == 0 else text.replace('-', '−')}</td>"


def _name(case: Mapping[str, object]) -> str:
    return f"深度 {case['depth_mm']} mm，倾角 {case['rake_deg']}°，速度 {case['speed_mm_s']} mm/s"


def _heads(keys=_KEYS) -> List[str]:
    return [f"{dynamics.NAMES[key]} {key} / {dynamics.UNITS[key]}" for key in keys]


def outline(session: Optional[Session], page: Mapping[str, object]) -> List[Dict[str, object]]:
    """The sections and whether each has its results, from the parts of the snapshot."""
    if session is None:
        return []
    result = page.get("compare") or {}
    return [
        {"name": "预习", "ok": bool(session.data.get("quiz"))},
        {"name": "工况", "ok": bool((page.get("condition") or {}).get("ok"))},
        {"name": "手算核对", "ok": bool((page.get("handcalc") or {}).get("unlocked"))},
        {"name": "理论计算", "ok": bool(page.get("theory"))},
        {"name": "仿真", "ok": (page.get("simulation") or {}).get("state") == "done"},
        {"name": "实测", "ok": bool((page.get("measure") or {}).get("complete"))},
        {"name": "三方对照", "ok": bool(result)},
        {"name": "误差分析与结论", "ok": bool(str(result.get("analysis") or "").strip())},
    ]


def _figures(session: Session, station: Station, result: Mapping[str, object]) -> str:
    series, items = dynamics.compare_series(session, station), []
    if not series["simulated"]:
        raise ValueError("没有读到仿真曲线，不能生成报告，请告诉老师")
    curves = series["cases"]
    folder = session.directory / "report" / "figures"
    limit = dynamics.SIMULATION_LIMIT_PERCENT if result["fits"] else None
    for case in result["cases"]:
        data = curves[case["key"]]
        for key in dynamics.QUANTITIES:
            def line(source: Mapping[str, object]) -> Tuple[np.ndarray, np.ndarray]:
                return np.array(source["stroke_mm"]), np.array(source[key])

            path = folder / f"{case['key']}_{key}.png"
            with paper_rc():
                plotting.save(plotting.measured_figure(
                    f"{dynamics.NAMES[key]} {key}", dynamics.UNITS[key], line(data["theory"]), line(data["simulation"]),
                    [line(run) for run in data["runs"]], tuple(result["window_mm"]), limit if key == "H" else None), path, DIAGNOSTIC_DPI)
            items.append((f"{dynamics.NAMES[key]}：{_name(case)}", path))
    return "<div class='figs'>" + "".join(
        f"<figure><img src='{report._image(path)}' alt='{_e(title)}'><figcaption>图 {number} {_e(title)}</figcaption></figure>"
        for number, (title, path) in enumerate(items, start=1)) + (
        "<p class='muted figs-note'>每幅图的上部为理论、仿真和实测曲线，下部为理论和仿真与实测之差，灰色区域为比较所取的"
        f" {result['window_mm'][0]:g}～{result['window_mm'][1]:g} mm。</p></div>")


def _measured(measure: Mapping[str, object], cases: Mapping[str, Mapping[str, object]]) -> str:
    check = measure["check"]
    parts = [f"<p>自检时用细绳在推板的挂孔上挂 {check['mass_kg']:g} kg，挂孔到 O<sub>s</sub> 的距离为 {check['hole_mm']:g} mm，板厚 {check['plate_mm']:g} mm。</p>"]
    for key, item in measure["cases"].items():
        parts.append(f"<h3>{_e(_name(cases[key]))}</h3>")
        if item["check"]:
            parts.append(_table(["自检", "单位", "理论", "读数", "误差", "允许误差", "结果"], [
                [_COMPONENTS[row["name"]], _e(row["unit"]), *(_cell(row[name], row["unit"], 4 if row["unit"] == "N·m" else 3)
                                                              for name in ("theory", "measured", "error")),
                 _cell(row["threshold"], row["unit"], 2), _verdict(row["passed"])] for row in item["check"]]))
        rows = [[f"第 {run['number']} 次", *(_cell((run["result"] or {}).get(name), dynamics.UNITS[name]) for name in _KEYS),
                 _cell((run["result"] or {}).get("depth_mm"), "mm"), _cell((run["result"] or {}).get("speed_mm_s"), "mm/s"),
                 _cell(run["drift_n"], "N"), _e(run["text"])] for run in item["runs"]]
        if rows:
            parts.append(_table(["测量", *(f"{name} / {dynamics.UNITS[name]}" for name in _KEYS), "深度 / mm", "速度 / (mm/s)",
                                 "零点变化 / N", "说明"], rows))
    parts.append(f"<p class='muted note'>H、V、M 为推进 20～60 mm 的平均值，W 为全程的阻力功；零点变化超过 {measure['drift_limit_n']:g} N 的测量重做。</p>")
    return "".join(parts)


def _error_cell(percent: Optional[float]) -> str:
    return "<td class='num'>方向相反</td>" if percent is not None and percent < -100.0 else _cell(percent, digits=1)


def _comparison(session: Session, station: Station, result: Mapping[str, object]) -> str:
    limits = result["limits"]
    parts = ["<p>实测值为 3 次测量的平均值，± 后为最大值与最小值之差的一半；误差以实测值为准。"
             + (f"水平阻力的仿真误差允许 {limits['simulation']:g}%，" if result["fits"] else "")
             + f"理论误差在 {limits['theory']:g}% 以内说明量级一致。</p>"]
    for case in result["cases"]:
        rows = [[f"{_e(row['name'])} {row['key']}", _e(row["unit"]), _cell(row["theory"], row["unit"]), _cell(row["simulation"], row["unit"]),
                 _cell(row["measured"], row["unit"]).replace("</td>", f" ± {row['spread']:.{_DIGITS[row['unit']]}f}</td>"),
                 _error_cell(row["simulation_error"]), _error_cell(row["theory_error"]), _verdict(row["passed"])] for row in case["rows"]]
        parts.append(f"<div class='block'><h3>{_e(_name(case))}</h3>"
                     + _table(["物理量", "单位", "理论", "仿真", "实测", "仿真误差 / %", "理论误差 / %", "结果"], rows)
                     + f"<p class='note'>起步时推板的惯性力为 {case['inertia']:.3f} N，远小于水平阻力。</p></div>")
    parts += [f"<p class='muted note'>{_e(note)}</p>" for note in result["notes"]]
    parts.append(_figures(session, station, result))
    rows = [[_e(_name(row)), _cell(row["theory"], "N"), _cell(row["simulation"], "N"), _cell(row["measured"], "N"),
             f"<td class='num'>{row['groups'] or '—'}</td>"] for row in dynamics.class_table(session, station)]
    parts.append("<div class='block'><h3>各工况的水平阻力</h3>"
                 + _table(["工况", "理论 / N", "仿真 / N", "实测 / N", "测量组数"], rows) + "</div>")
    return "".join(parts)


def render(session: Session, station: Station) -> str:
    condition = dynamics.condition_payload(session) or {}
    hand = dynamics.handcalc_payload(session) or {}
    theory = dynamics.theory_payload(session) or {}
    simulation = dynamics.simulation_payload(session) or {}
    measure = dynamics.measure_payload(session, station)
    result = dynamics.compare_payload(session)
    cases = {case["key"]: case for case in condition.get("cases", [])}
    parts = [report.opening(session, station)]

    quiz = session.data.get("quiz")
    parts.append("<h2>1 预习</h2>")
    parts.append(f"<p>预习题答对 {quiz['correct']} / {quiz['total']}。</p>" if quiz else "<p class='muted'>未作答。</p>")

    parts.append("<h2>2 工况</h2>")
    if condition:
        sand = condition["sand"]
        parts.append(_table(["工况", "深度 / mm", "倾角 / °", "速度 / (mm/s)"], [
            [str(number), *(f"<td class='num'>{case[key]}</td>" for key in ("depth_mm", "rake_deg", "speed_mm_s"))]
            for number, case in enumerate(cases.values(), start=1)]))
        parts.append(f"<p class='note'>沙的重度 γ = {sand['unit_weight_kn_m3']:g} kN/m³，内摩擦角 φ = {sand['friction_deg']:g}°，"
                     f"板面摩擦角 δ = {sand['wall_friction_deg']:g}°。</p>")

    parts.append("<h2>3 手算核对</h2>")
    if hand and not any(item["tries"] for item in hand["items"]):
        parts.append("<p>没有提交手算结果。</p>")
    elif hand:
        parts.append(f"<p>计算的工况：{_e(_name(hand['case']))}。</p>")
        parts.append(_table(["项目", "单位", "手算值", "理论值", "误差", "提交次数", "结果"], [
            [_e(item["label"] + ("与滑动面倾角 / °" if item["size"] == 2 else "")), _e(item["unit"]),
             _e(", ".join(_num(value) for value in item["last"] or [])), _e(", ".join(_num(value) for value in item["answer"] or [])),
             f"<td class='num'>{_num(item['judgement']['value'], 3) + ' %' if item['judgement'] else ''}</td>",
             f"<td class='num'>{item['tries']}</td>", _verdict(item["passed"] if item["tries"] else None)] for item in hand["items"]]))

    parts.append("<h2>4 理论计算</h2>")
    if theory:
        parts.append(_table(["工况", *_heads()], [
            [_e(_name(cases[key])), *(_cell(values[name], dynamics.UNITS[name]) for name in _KEYS)] for key, values in theory["cases"].items()]))
        parts.append("<p class='muted note'>H、V、M 取推进 40 mm 时的数值，W 为全程的阻力功。</p>")

    parts.append("<h2>5 仿真</h2>")
    if simulation.get("state") == "done":
        parts.append("<p>用大量粒子表示沙，推板按实验的路径运动，求出推板受到的力，再向传感器原点简化。</p>")
        parts.append(_table(["工况", *_heads()], [
            [_e(_name(cases[key])), *(_cell(values[name], dynamics.UNITS[name]) for name in _KEYS)] for key, values in simulation["cases"].items()]))
        parts.append("<p class='muted note'>H、V、M 为推进 20～60 mm 的平均值，W 为全程的阻力功。</p>")
    else:
        parts.append("<p class='muted'>未完成。</p>")

    parts.append("<h2>6 实测</h2>" + (_measured(measure, cases) if measure else "<p class='muted'>没有进行。</p>"))
    parts.append("<h2>7 三方对照</h2>" + (_comparison(session, station, result) if result else "<p class='muted'>还没有测完。</p>"))
    parts.append("<h2>8 误差分析与结论</h2>")
    parts.append(f"<div class='analysis'>{_e((result or {}).get('analysis') or '未填写。')}</div>")
    parts.append("</body></html>")
    return "".join(parts)


def export(session: Session, station: Station) -> Dict[str, object]:
    return report.write(session, report.base_name(session), render(session, station))
