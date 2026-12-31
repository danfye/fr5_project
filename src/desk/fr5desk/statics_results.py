"""The results of experiment 1 for the last step (:mod:`fr5desk.results`)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence

from fr5desk import statics
from fr5desk.records import Session
from fr5desk.results import SOURCES, Figure, N, Part, Table, verdict
from fr5desk.station import Station
from fr5lab import ft
from fr5lab.experiments.statics import calibration as sensor
from fr5lab.experiments.statics import presets
from fr5lab.plotting import statics as plotting
from fr5lab.plotting.style import paper_rc
from fr5lab.tolerance import STATICS_POINT_MM

_CENTRES = {"sensor": "O_s", "hole": "O′", "j4": "J4"}
_COMPONENT = re.compile(r"(?<![A-Za-z])([FM])([xyz])(?![A-Za-z])")
_DIGITS = {"N": 3, "N·m": 4, "mm": 1, "%": 2}


def _symbols(text: str) -> str:
    return _COMPONENT.sub(r"\1_\2", text)


def _values(row: Mapping[str, object], *names: str) -> List[N]:
    return [N(row[name], _DIGITS.get(row["unit"], 4)) for name in names]


def _hole(point: Optional[Sequence[float]]) -> List[N]:
    return [N(value, 1) for value in (point or (None, None))]


def _condition(session: Session) -> Part:
    condition = statics.condition_payload(session)
    rows = [[case["title"] if number == 0 else "", N(1e3 * load["mass_kg"], 1), *_hole(load["hole"])]
            for case in condition["cases"] for number, load in enumerate(case["loads"])]
    hook = f"质量已计入挂钩 {condition['hook_g']:g} g；" if condition["hook_g"] else ""
    return Part("实验条件", [Table("各工况的挂法", ["工况", "质量 / g", "挂孔 x / mm", "挂孔 y / mm"], rows,
                             f"{hook}挂孔坐标以传感器原点 O_s 为原点，g = {condition['gravity']:g} m/s²。")])


def _calibration_figures(session: Session, calibration: Mapping[str, object]) -> List[Figure]:
    figures = []
    for key, series, load, reading, unit, limits in (
            ("force", calibration["force"], "砝码的重力", "读数 Fz", "N", (sensor.RESIDUAL_FORCE_N, sensor.RESIDUAL_FORCE_RELATIVE)),
            ("mx", calibration["moment"]["mx"], "已知力矩", "读数 Mx", "N·m", (sensor.RESIDUAL_MOMENT_NM, sensor.RESIDUAL_MOMENT_RELATIVE)),
            ("my", calibration["moment"]["my"], "已知力矩", "读数 My", "N·m", (sensor.RESIDUAL_MOMENT_NM, sensor.RESIDUAL_MOMENT_RELATIVE))):
        path = session.directory / "report" / "figures" / f"calibration_{key}.png"
        with paper_rc():
            plotting.save(plotting.calibration_figure(
                series["load"], series["reading"], series["line"]["slope"], series["line"]["intercept"], load_label=load,
                reading_label=reading, unit=unit, limit=max(limits[0], limits[1] * max(series["load"]))), path)
        figures.append(Figure(f"{'力' if key == 'force' else '力矩'}的标定：{reading.split()[1]}", path))
    return figures


def _calibration(session: Session, station: Station) -> List[Part]:
    calibration = statics.calibration_payload(session, station, None)
    if not calibration["done"]:
        return []
    check = calibration["check"]
    tables = [Table(f"自检：{sensor.CHECK_G} g 挂孔 ({sensor.CHECK_HOLE[0]:g}, {sensor.CHECK_HOLE[1]:g}) mm，重复 {sensor.CHECK_TIMES} 次的平均值",
                    ["分量", "单位", SOURCES[0], "读数", "误差", "允许误差", "结果"],
                    [[_symbols(row["name"]), row["unit"], *_values(row, "theory", "measured", "error"), N(row["threshold"], 2),
                      verdict(row["passed"])] for row in check["rows"]])]
    hung = {step["key"]: step for step in calibration["steps"]}
    for group, title, channels in (("force", "力的标定", ("Fz",)), ("moment", "力矩的标定", ("Mx", "My"))):
        header, rows = ["次序", "砝码 / g", "挂孔 x / mm", "挂孔 y / mm"], []
        for name in channels:
            unit = ft.UNITS[ft.COMPONENTS.index(name)]
            header += [f"已知 {_symbols(name)} / {unit}", f"读数 {_symbols(name)} / {unit}"]
        for number, step in enumerate((step for step in sensor.steps() if step.group == group), start=1):
            row: List[object] = [N(number, 0), N(step.grams, 0), *_hole(step.hole)]
            for index in map(ft.COMPONENTS.index, channels):
                row += [N(hung[step.key][key][index], _DIGITS[ft.UNITS[index]]) for key in ("wanted", "load")]
            rows.append(row)
        tables.append(Table(title, header, rows))
    tables.append(Table("标定结果", ["项目", "数值", "单位"], [
        [_symbols(item["label"]), N(item["answer"], 4), item["unit"] or "—"] for item in calibration["questions"]]))
    tables.append(Table("传感器是否合格", ["项目", "数值", "允许值", "单位", "结果"], [
        [_symbols(row["label"]), N(row["value"], _DIGITS.get(row["unit"], 4)),
         f"{'1 ± ' if row['nominal'] else ''}{row['threshold']:.3g}", row["unit"] or "—", verdict(row["passed"])]
        for row in calibration["findings"]]))
    return [Part("传感器标定", tables, _calibration_figures(session, calibration),
                 note="每幅图的上部为读数与拟合直线，下部为读数对直线的偏差，虚线为允许范围。")]


def _comparison(session: Session, result: Mapping[str, object]) -> Part:
    heads = ["分量", "单位", *SOURCES, "误差", "允许误差", "结果"]
    tables = [Table(case["title"], heads, [
        [_symbols(row["name"]), row["unit"], *_values(row, "theory", "simulation", "measured", "error", "threshold"),
         verdict(row["passed"])] for row in case["rows"]]) for case in result["cases"]]
    points: Dict[str, Mapping[str, object]] = {case["title"]: case["point"] for case in result["cases"]}
    tables.append(Table("合力作用点 / mm", ["工况", *(f"{name} {axis}" for name in (SOURCES[0], SOURCES[2]) for axis in "xy"), "相距", "允许", "结果"], [
        [title, *_hole(point["theory"]), *_hole(point["measured"]), N(point["distance_mm"], 1), N(point["threshold_mm"], 1),
         verdict(point["passed"])] for title, point in points.items()]))
    tables.append(Table("S4：换简化中心", ["简化中心", "x / mm", "y / mm", "z / mm", "分量", "单位", SOURCES[0], "由实验测量值换算", "误差", "允许误差", "结果"], [
        [_CENTRES[centre["key"]], *_hole(centre["point_mm"]), _symbols(row["name"]), row["unit"],
         *_values(row, "theory", "measured", "error", "threshold"), verdict(row["passed"])]
        for centre in result["centres"] for row in centre["rows"]],
        "同一个力系（S2）向三个点简化，主矢不变，主矩随简化中心改变。"))
    if result["drift"]:
        tables.append(Table("零点的变化", ["测量", "力 / N", "允许 / N", "力矩 / N·m", "允许 / N·m", "结果"], [
            [row["series"], N(row["force_n"], 3), N(sensor.DRIFT_FORCE_N, 2), N(row["moment_nm"], 4), N(sensor.DRIFT_MOMENT_NM, 2),
             verdict(row["passed"])] for row in result["drift"]]))
    path: Path = session.directory / "report" / "figures" / "points.png"
    with paper_rc():
        plotting.save(plotting.points_figure([point["theory"] for point in points.values()], [point["measured"] for point in points.values()],
                                             STATICS_POINT_MM, presets.PLATE_EDGE_MM, presets.holes()), path)
    return Part("三种结果的比较", tables, [Figure("合力作用点", path)],
                text="实验测量值为挂砝码时的读数减去空载读数，误差为实验测量值减去理论计算值。"
                + ("读数已按传感器的比例系数修正。" if result["corrected"] else ""),
                note=f"虚线圆的半径为允许误差 {STATICS_POINT_MM:g} mm。")


def parts(session: Session, station: Station) -> List[Part]:
    result = statics.compare_payload(session)
    if not result:
        raise ValueError("请先完成三方对照")
    return [_condition(session), *_calibration(session, station), _comparison(session, result)]
