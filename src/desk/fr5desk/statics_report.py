"""The report of experiment 1; layout and helpers are those of :mod:`fr5desk.report`."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from fr5desk import report, statics
from fr5desk.records import Session
from fr5desk.report import _e, _num, _table, _verdict
from fr5desk.station import Station
from fr5lab import ft
from fr5lab.experiments.statics import calibration as sensor
from fr5lab.experiments.statics import presets
from fr5lab.plotting import statics as plotting
from fr5lab.plotting.style import paper_rc
from fr5lab.tolerance import STATICS_POINT_MM

_SYMBOLS = {"Fx": "F<sub>x</sub>", "Fy": "F<sub>y</sub>", "Fz": "F<sub>z</sub>",
            "Mx": "M<sub>x</sub>", "My": "M<sub>y</sub>", "Mz": "M<sub>z</sub>"}
_CENTRES = {"sensor": "O<sub>s</sub>", "hole": "O′", "j4": "J4"}


def _cell(value: Optional[float], digits: int, unit: str = "") -> str:
    if value is None:
        return "<td class='num'>—</td>"
    text = f"{value:.{digits}f}"
    text = text.lstrip("-") if float(text) == 0 else text.replace("-", "−")
    return f"<td class='num'>{text}{' ' + unit if unit else ''}</td>"


def _digits(unit: str) -> int:
    return {"N": 3, "N·m": 4, "mm": 1, "%": 2}.get(unit, 4)


def _mm(value: float) -> str:
    text = f"{value:g}" if float(value).is_integer() else f"{value:.1f}"
    return "0.0" if text == "-0.0" else text.replace("-", "−")


def _hole(point: Sequence[float]) -> str:
    return f"({_mm(point[0])}, {_mm(point[1])})"


def _hung(loads: Sequence[Mapping[str, object]]) -> str:
    return "，".join(f"{1000 * float(load['mass_kg']):g} g 挂孔 {_hole(load['hole'])}" for load in loads) or "空载"


def _point(point: Optional[Sequence[float]]) -> str:
    return "—" if point is None else "({}, {})".format(*(f"{round(value, 1) + 0.0:.1f}".replace("-", "−") for value in point))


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
        {"name": "传感器标定", "ok": bool((page.get("calibration") or {}).get("done"))},
        {"name": "实测", "ok": bool((page.get("measure") or {}).get("complete"))},
        {"name": "三方对照", "ok": bool(result)},
        {"name": "误差分析与结论", "ok": bool(str(result.get("analysis") or "").strip())},
    ]


def _figures(items: Sequence[Tuple[str, Path]], start: int, note: str) -> str:
    return "<div class='figs'>" + "".join(
        f"<figure><img src='{report._image(path)}' alt='{_e(title)}'><figcaption>图 {number} {_e(title)}</figcaption></figure>"
        for number, (title, path) in enumerate(items, start=start)) + f"<p class='muted figs-note'>{note}</p></div>"


def _calibration_figures(session: Session, calibration: Mapping[str, object]) -> List[Tuple[str, Path]]:
    items = []
    for key, series, load, reading, unit, limits in (
            ("force", calibration["force"], "砝码的重力", "读数 Fz", "N", (sensor.RESIDUAL_FORCE_N, sensor.RESIDUAL_FORCE_RELATIVE)),
            ("mx", calibration["moment"]["mx"], "已知力矩", "读数 Mx", "N·m", (sensor.RESIDUAL_MOMENT_NM, sensor.RESIDUAL_MOMENT_RELATIVE)),
            ("my", calibration["moment"]["my"], "已知力矩", "读数 My", "N·m", (sensor.RESIDUAL_MOMENT_NM, sensor.RESIDUAL_MOMENT_RELATIVE))):
        path = session.directory / "report" / "figures" / f"calibration_{key}.png"
        with paper_rc():
            plotting.save(plotting.calibration_figure(
                series["load"], series["reading"], series["line"]["slope"], series["line"]["intercept"], load_label=load,
                reading_label=reading, unit=unit, limit=max(limits[0], limits[1] * max(series["load"]))), path)
        items.append((f"{'力' if key == 'force' else '力矩'}的标定：{reading.split()[1]}", path))
    return items


def _calibration_section(session: Session, calibration: Mapping[str, object]) -> str:
    if not calibration.get("zero"):
        return "<p class='muted'>没有进行。</p>"
    taught = str(session.data["calibration"]["teacher"])        # named after the time it was made, YYYYMMDD-…
    parts = [f"<p>教师标定日期：{_e(f'{taught[:4]}-{taught[4:6]}-{taught[6:8]}')}。</p>"]
    check = calibration.get("check")
    if check:
        rows = [[_SYMBOLS[row["name"]], _cell(row["theory"], _digits(row["unit"]), row["unit"]),
                 _cell(row["measured"], _digits(row["unit"]), row["unit"]), _cell(row["error"], _digits(row["unit"]), row["unit"]),
                 _cell(row["threshold"], 2, row["unit"]), _verdict(row["passed"])] for row in check["rows"]]
        parts.append(f"<div class='block'><h3>自检</h3><p>{sensor.CHECK_G} g 挂孔 {_hole(sensor.CHECK_HOLE)}，重复 {sensor.CHECK_TIMES} 次，"
                     f"平均值与理论值比较。作用点 {_point(check['point_mm'])} mm，偏差 {check['point_error_mm']:.1f} mm。</p>"
                     + _table(["分量", "理论值", "读数", "误差", "允许误差", "结果"], rows) + "</div>")
    hung = {step["key"]: step for step in calibration["steps"]}
    for group, title, channels in (("force", "力的标定", ("Fz",)), ("moment", "力矩的标定", ("Mx", "My"))):
        chosen = [step for step in sensor.steps() if step.group == group]
        if not all(hung[step.key]["load"] for step in chosen):
            continue
        header = ["次序", "砝码 / g", "挂孔 / mm"]
        for name in channels:
            unit = "N" if name == "Fz" else "N·m"
            header += [f"已知 {name} / {unit}", f"读数 {name} / {unit}"]
        rows = []
        for number, step in enumerate(chosen, start=1):
            cells = [str(number), f"<td class='num'>{step.grams}</td>", f"<td class='num'>{_hole(step.hole)}</td>"]
            for name in channels:
                index = ft.COMPONENTS.index(name)
                cells += [_cell(hung[step.key]["wanted"][index], _digits(ft.UNITS[index])),
                          _cell(hung[step.key]["load"][index], _digits(ft.UNITS[index]))]
            rows.append(cells)
        parts.append(f"<h3>{title}</h3>" + _table(header, rows))
    if calibration["measured"] and not calibration["done"]:
        parts.append("<p class='muted'>标定结果还没有计算。</p>")
    if calibration["done"]:
        rows = [[_e(item["label"]), _e(item["unit"] or "—"), _num((item["last"] or [None])[0]), _num(item["answer"]),
                 f"<td class='num'>{item['tries']}</td>", _verdict(item["passed"] if item["tries"] else None)]
                for item in calibration["questions"]]
        parts.append("<div class='block'><h3>标定结果</h3>"
                     + _table(["项目", "单位", "计算值", "核对值", "提交次数", "结果"], rows) + "</div>")
        rows = [[_e(row["label"]), _cell(row["value"], _digits(row["unit"]), row["unit"]),
                 f"<td class='num'>{'1 ± ' if row['nominal'] else ''}{_num(row['threshold'], 3)} {_e(row['unit'])}</td>", _verdict(row["passed"])]
                for row in calibration["findings"]]
        parts.append("<div class='block'><h3>传感器是否合格</h3>" + _table(["项目", "数值", "允许值", "结果"], rows) + "</div>")
        parts.append(_figures(_calibration_figures(session, calibration), 1,
                              "每幅图的上部为读数与拟合直线，下部为读数对直线的偏差，虚线为允许范围。"))
    return "".join(parts)


def _comparison(session: Session, result: Mapping[str, object], first_figure: int) -> str:
    parts = ["<p>实测值是挂砝码时的读数减去空载读数，误差是实测值减去理论值。"
             + ("读数已按传感器的比例系数修正。" if result["corrected"] else "") + "</p>"]
    for case in result["cases"]:
        rows = [[_SYMBOLS[row["name"]], _e(row["unit"]), *(_cell(row[key], _digits(row["unit"])) for key in ("theory", "simulation", "measured", "error", "threshold")),
                 _verdict(row["passed"])] for row in case["rows"]]
        point = case["point"]
        parts.append(f"<div class='block'><h3>{_e(case['title'])}：{_hung(case['loads'])}</h3>"
                     + _table(["分量", "单位", "理论", "仿真", "实测", "误差", "允许误差", "结果"], rows)
                     + (f"<p class='note'>合力作用点：理论 {_point(point['theory'])} mm，实测 {_point(point['measured'])} mm，"
                        f"相距 {point['distance_mm']:.1f} mm，允许 {point['threshold_mm']:g} mm，{_verdict(point['passed'])}。</p>"
                        if point["distance_mm"] is not None else "") + "</div>")
    rows = [[f"{_CENTRES[centre['key']]} {_hole(centre['point_mm'])}" if number == 0 else "", _SYMBOLS[row["name"]], _e(row["unit"]),
             *(_cell(row[key], _digits(row["unit"])) for key in ("theory", "measured", "error", "threshold")), _verdict(row["passed"])]
            for centre in result["centres"] for number, row in enumerate(centre["rows"])]
    parts.append("<h3>S4：换简化中心</h3><p>同一个力系（S2）向三个点简化，主矢不变，主矩随简化中心改变。</p>"
                 + _table(["简化中心 / mm", "分量", "单位", "理论", "由实测换算", "误差", "允许误差", "结果"], rows))
    points = [case["point"] for case in result["cases"]]
    path = session.directory / "report" / "figures" / "points.png"
    with paper_rc():
        plotting.save(plotting.points_figure([point["theory"] for point in points], [point["measured"] for point in points],
                                             STATICS_POINT_MM, presets.PLATE_EDGE_MM, presets.holes()), path)
    parts.append(_figures([("合力作用点", path)], first_figure, f"虚线圆的半径为允许误差 {STATICS_POINT_MM:g} mm。"))
    if result["drift"]:
        parts.append("<div class='block'><h3>零点的变化</h3>" + _table(["测量", "力", "允许值", "力矩", "允许值", "结果"], [
            [_e(row["series"]), _cell(row["force_n"], 3, "N"), _cell(sensor.DRIFT_FORCE_N, 2, "N"), _cell(row["moment_nm"], 4, "N·m"),
             _cell(sensor.DRIFT_MOMENT_NM, 2, "N·m"), _verdict(row["passed"])] for row in result["drift"]]) + "</div>")
    return "".join(parts)


def render(session: Session, station: Station) -> str:
    data = session.data
    condition = statics.condition_payload(session) or {}
    hand = statics.handcalc_payload(session) or {}
    theory = statics.theory_payload(session) or {}
    simulation = statics.simulation_payload(session) or {}
    calibration = statics.calibration_payload(session, station, None)
    result = statics.compare_payload(session)
    parts = [report.opening(session, station)]

    quiz = data.get("quiz")
    parts.append("<h2>1 预习</h2>")
    parts.append(f"<p>预习题答对 {quiz['correct']} / {quiz['total']}。</p>" if quiz else "<p class='muted'>未作答。</p>")

    parts.append("<h2>2 工况</h2>")
    if condition.get("cases"):
        parts.append(_table(["工况", "挂法"], [[_e(case["title"]), _hung(case["loads"])] for case in condition["cases"]], cls="kv"))
        hook = f"砝码质量已计入挂钩 {condition['hook_g']:g} g，" if condition["hook_g"] else ""
        parts.append(f"<p class='muted note'>挂孔坐标以 O<sub>s</sub> 为原点，单位 mm；{hook}g = {condition['gravity']:g} m/s²。</p>")

    parts.append("<h2>3 手算核对</h2>")
    if hand and not any(item["tries"] for item in hand["items"]):
        parts.append("<p>没有提交手算结果。</p>")
    elif hand:
        parts.append(_table(["工况", "项目", "单位", "手算值", "理论值", "误差", "提交次数", "结果"], [
            [_e(item["group"]), _e(item["label"]), _e(item["unit"]), _e(", ".join(_num(value) for value in item["last"] or [])),
             _e(", ".join(_num(value) for value in item["answer"] or [])),
             f"<td class='num'>{_num(item['judgement']['value'], 3) + ' %' if item['judgement'] else ''}</td>",
             f"<td class='num'>{item['tries']}</td>", _verdict(item["passed"] if item["tries"] else None)] for item in hand["items"]]))

    parts.append("<h2>4 理论计算</h2>")
    if theory:
        parts.append(_table(["工况", "Fz / N", "Mx / N·m", "My / N·m", "合力作用点 / mm"], [
            [_e(case["title"]), _cell(case["wrench"][2], 3), _cell(case["wrench"][3], 4), _cell(case["wrench"][4], 4),
             f"<td class='num'>{_point(case['point'])}</td>"] for case in theory["cases"]]))
        parts.append("<p class='muted note'>其余分量为零。</p>")

    parts.append("<h2>5 仿真</h2>")
    if simulation.get("state") == "done":
        parts.append("<p>在三维模型的末端装上开孔板，按各工况挂上砝码，读取传感器处的约束力并扣除板重，与理论结果比较。</p>")
        titles = {case["key"]: case["title"] for case in condition.get("cases", [])}
        parts.append(_table(["工况", "误差", "允许误差", "结果"], [
            [_e(titles.get(key, key)), f"<td class='num'>{_num(case['judgement']['value'], 3)} %</td>",
             f"<td class='num'>{_num(case['judgement']['threshold'], 3)} %</td>", _verdict(case["judgement"]["passed"])]
            for key, case in simulation["cases"].items()]))
    else:
        parts.append("<p class='muted'>未完成。</p>")

    parts.append("<h2>6 传感器标定</h2>" + _calibration_section(session, calibration))
    parts.append("<h2>7 三方对照</h2>")
    parts.append(_comparison(session, result, 4 if calibration["done"] else 1) if result else "<p class='muted'>还没有测完。</p>")
    parts.append("<h2>8 误差分析与结论</h2>")
    parts.append(f"<div class='analysis'>{_e((result or {}).get('analysis') or '未填写。')}</div>")
    parts.append("</body></html>")
    return "".join(parts)


def export(session: Session, station: Station) -> Dict[str, object]:
    return report.write(session, report.base_name(session), render(session, station))
