"""The results of experiment 3 for the last step (:mod:`fr5desk.results`)."""
from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from fr5desk import dynamics
from fr5desk.records import Session
from fr5desk.results import SOURCES, Cell, Figure, N, Part, Table, verdict
from fr5desk.station import Station
from fr5lab.plotting import dynamics as plotting
from fr5lab.plotting.style import DIAGNOSTIC_DPI, paper_rc

_DIGITS = {"N": 2, "N·m": 3, "J": 3}
_COMPONENTS = {"Fz": "F_z", "Fx": "F_x", "My": "M_y"}
_KEYS = (*dynamics.QUANTITIES, "W")
STROKES_MM = np.arange(0.0, 100.5, 1.0)         # rows of the curves in the workbook


def _name(case: Mapping[str, object]) -> str:
    return f"深度 {case['depth_mm']} mm，倾角 {case['rake_deg']}°，速度 {case['speed_mm_s']} mm/s"


def _condition(session: Session) -> Part:
    condition = dynamics.condition_payload(session)
    sand = condition["sand"]
    return Part("实验条件", [
        Table("工况", ["工况", "深度 / mm", "倾角 / °", "速度 / (mm/s)"], [
            [N(number, 0), *(N(case[key], 0) for key in ("depth_mm", "rake_deg", "speed_mm_s"))]
            for number, case in enumerate(condition["cases"], start=1)]),
        Table("沙的参数", ["重度 γ / (kN/m³)", "内摩擦角 φ / °", "板面摩擦角 δ / °"], [
            [N(sand["unit_weight_kn_m3"], 2), N(sand["friction_deg"], 1), N(sand["wall_friction_deg"], 1)]])])


def _measured(measure: Mapping[str, object], cases: Mapping[str, Mapping[str, object]]) -> Part:
    check, tables = measure["check"], []
    for key, item in measure["cases"].items():
        if item["check"]:
            tables.append(Table(f"自检：{_name(cases[key])}", ["分量", "单位", SOURCES[0], "读数", "误差", "允许误差", "结果"], [
                [_COMPONENTS[row["name"]], row["unit"], *(N(row[name], 4 if row["unit"] == "N·m" else 3) for name in ("theory", "measured", "error")),
                 N(row["threshold"], 2), verdict(row["passed"])] for row in item["check"]]))
        if item["runs"]:
            tables.append(Table(f"推沙：{_name(cases[key])}", [
                "测量", *(f"{name} / {dynamics.UNITS[name]}" for name in _KEYS), "深度 / mm", "速度 / (mm/s)", "零点变化 / N", "说明"], [
                [f"第 {run['number']} 次", *(N((run["result"] or {}).get(name), _DIGITS[dynamics.UNITS[name]]) for name in _KEYS),
                 N((run["result"] or {}).get("depth_mm"), 1), N((run["result"] or {}).get("speed_mm_s"), 1), N(run["drift_n"], 2), run["text"]]
                for run in item["runs"]]))
    return Part("各次测量", tables,
                text=f"自检时用细绳在推板的挂孔上挂 {check['mass_kg']:g} kg，挂孔到 O_s 的距离为 {check['hole_mm']:g} mm，板厚 {check['plate_mm']:g} mm。",
                note=f"H、V、M 为推进 20～60 mm 的平均值，W 为全程的阻力功；零点变化超过 {measure['drift_limit_n']:g} N 的测量重做。")


def _error(percent: Optional[float]) -> Cell:
    return "方向相反" if percent is not None and percent < -100.0 else N(percent, 1)


def _comparison(session: Session, station: Station, result: Mapping[str, object]) -> Part:
    limits, tables = result["limits"], []
    for case in result["cases"]:
        rows = []
        for row in case["rows"]:
            digits = _DIGITS[row["unit"]]
            rows.append([f"{row['name']} {row['key']}", row["unit"], *(N(row[key], digits) for key in ("theory", "simulation", "measured", "spread")),
                         _error(row["simulation_error"]), _error(row["theory_error"]), verdict(row["passed"])])
        tables.append(Table(_name(case), ["物理量", "单位", *SOURCES, "±", "仿真计算误差 / %", "理论计算误差 / %", "结果"], rows,
                            f"起步时推板的惯性力为 {case['inertia']:.3f} N，远小于水平阻力。"))
    tables.append(Table("各工况的水平阻力 H", ["深度 / mm", "倾角 / °", "速度 / (mm/s)", *(f"{name} / N" for name in SOURCES), "测量组数"], [
        [*(N(row[key], 0) for key in ("depth_mm", "rake_deg", "speed_mm_s")), *(N(row[key], 2) for key in ("theory", "simulation", "measured")),
         N(row["groups"] or None, 0)] for row in dynamics.class_table(session, station)]))
    return Part("三种结果的比较", tables, text="".join([
        "实验测量值为 3 次测量的平均值，± 为最大值与最小值之差的一半；误差以实验测量值为准。",
        f"水平阻力的仿真计算误差允许 {limits['simulation']:g}%，" if result["fits"] else "",
        f"理论计算误差在 {limits['theory']:g}% 以内说明量级一致。", *result["notes"]]))


def _figures(session: Session, result: Mapping[str, object], curves: Mapping[str, Mapping[str, object]]) -> Part:
    folder, figures = session.directory / "report" / "figures", []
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
            figures.append(Figure(f"{dynamics.NAMES[key]} {key}：{_name(case)}", path))
    first, last = result["window_mm"]
    return Part("曲线图", figures=figures, note="每幅图的上部为三种结果的曲线，下部为理论计算值和仿真计算值与实验测量值之差，"
                f"灰色区域为比较所取的 {first:g}～{last:g} mm。")


def _points(number: int, case: Mapping[str, object], data: Mapping[str, object]) -> Part:
    """The curves of one case at every millimetre of the push."""
    lines = [(SOURCES[0], data["theory"]), (SOURCES[1], data["simulation"]),
             *((f"{SOURCES[2]}（第 {run['number']} 次）", run) for run in data["runs"])]
    heads, columns = ["推进距离 / mm"], [STROKES_MM]
    for key in dynamics.QUANTITIES:
        for name, source in lines:
            heads.append(f"{key} {name} / {dynamics.UNITS[key]}")
            columns.append(_at(source["stroke_mm"], source[key]))
    digits = [0, *(_DIGITS[dynamics.UNITS[key]] + 1 for key in dynamics.QUANTITIES for _ in lines)]
    return Part(f"曲线数据（工况 {number}）", [Table(_name(case), heads, [
        [N(None if np.isnan(value) else float(value), size) for value, size in zip(row, digits)] for row in np.column_stack(columns)])], points=True)


def _at(strokes: Sequence[float], values: Sequence[float]) -> np.ndarray:
    strokes, values = np.asarray(strokes, dtype=float), np.asarray(values, dtype=float)
    order = np.argsort(strokes, kind="stable")
    return np.interp(STROKES_MM, strokes[order], values[order], left=np.nan, right=np.nan)


def parts(session: Session, station: Station) -> List[Part]:
    result = dynamics.compare_payload(session)
    if not result:
        raise ValueError("请先完成三方对照")
    series = dynamics.compare_series(session, station)
    if not series["simulated"]:
        raise ValueError("没有读到仿真曲线，不能汇总结果，请告诉老师")
    cases: Dict[str, Mapping[str, object]] = {case["key"]: case for case in result["cases"]}
    return [_condition(session), _measured(dynamics.measure_payload(session, station), cases), _comparison(session, station, result),
            _figures(session, result, series["cases"]),
            *(_points(number, case, series["cases"][key]) for number, (key, case) in enumerate(cases.items(), start=1))]
