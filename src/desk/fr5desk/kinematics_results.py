"""The results of experiment 2 for the last step (:mod:`fr5desk.results`)."""
from __future__ import annotations

from typing import Iterable, List, Mapping, Sequence

import numpy as np

from fr5desk import compare, kinematics
from fr5desk.records import Session
from fr5desk.results import SOURCES, Figure, N, Part, Table, verdict
from fr5desk.station import Station
from fr5lab.model import JOINT_NAMES

INSTANTS = 11           # rows of the comparison tables, evenly over the motion
# How each error is stated; a relative one is given as a percentage of the largest computed value.
STATISTICS = {"rms/peak": "均方根误差", "max/peak": "最大误差", "max": "最大误差", "rms": "均方根误差"}
OUTCOMES = {"completed": "完成", "interrupted": "中断", "failed": "失败"}
_DIGITS = {"mm": 3, "mm/s": 2, "mm/s²": 1}
_ERROR_HEADS = ("仿真计算误差", "实验测量误差")


def _head(quantity: str, unit: str) -> List[str]:
    return [f"{name} / {unit}" for name in (*SOURCES, *_ERROR_HEADS)]


def _values(curve: Mapping[str, object], index: int) -> List[N]:
    digits = _DIGITS.get(str(curve["unit"]), 3)
    cells = [N(curve[key][index] if curve[key] else None, digits) for key in ("theory", "simulation", "measured")]
    return cells + [N(curve["error_sim"][index] if curve["error_sim"] else None),
                    N(curve["error_meas"][index] if curve["error_meas"] else None, digits)]


def _joined(notes: Iterable[str]) -> str:
    text = "；".join(note.rstrip("。") for note in notes)
    return text and text + "。"


def _condition(session: Session) -> Part:
    condition = kinematics.condition_payload(session)
    rows = [[label, *(N(value, 3) for value in condition[key])]
            for label, key in (("起始", "start_deg"), ("转过", "delta_deg"), ("终止", "end_deg"))]
    return Part("实验条件", [Table("各关节的角度 / °", ["", *JOINT_NAMES], rows)],
                text=f"工况 {condition['preset']}，运动时间 {condition['duration_s']:g} s，测量点为第 4 关节中心 J4。")


def _errors(result: Mapping[str, object]) -> Table:
    names = {"仿真": SOURCES[1], "实测": SOURCES[2]}
    rows = []
    for row in result["rows"]:
        judged = row["passed"] is not None
        unit = row["unit"]
        rows.append([row["quantity"], names[row["source"]], STATISTICS.get(row["statistic"], row["statistic"]), N(row["value"]),
                     N(row["threshold"] if judged else None), unit, verdict(row["passed"]) if judged else "不作判定"])
    notes = ["误差以理论计算值为准，% 表示占理论计算值最大值的百分比"]
    notes += [str(row["note"]) for row in result["rows"] if row["passed"] is None and row["note"]]
    return Table("误差", ["物理量", "与理论计算值比较", "比较方法", "误差", "允许误差", "单位", "结果"], rows, _joined(dict.fromkeys(notes)))


def parts(session: Session, station: Station) -> List[Part]:
    theory, result = kinematics.theory_payload(session), compare.payload(session)
    if not theory or not result:
        raise ValueError("请先完成三方对照")
    series = compare.series(session)
    time_s, curves = series["time_s"], series["curves"]
    lag = (result.get("lag") or {}).get("value")
    shown = np.unique(np.linspace(0, len(time_s) - 1, INSTANTS).round().astype(int))
    tables = [Table(table["title"], table["columns"], table["rows"], _joined(table["notes"])) for table in theory["tables"]]
    compared = [Table(f"J4 的{compare.NAMES[key]}", ["t / s", *_head(key, curve["unit"])], [[N(time_s[index], 3), *_values(curve, index)] for index in shown])
                for key, curve in curves.items()]
    runs = Table("各次运行", ["运行", "结果", "用时 / s", "比理论滞后 / ms"], [
        [f"第 {run['index']} 次", OUTCOMES.get(run["outcome"], run["outcome"]), N(run.get("duration_s"), 2), N(run.get("lag_ms"), 0)]
        for run in session.real_runs()])
    figures = [Figure(figure["title"], session.directory / figure["png"].removeprefix("/files/")) for figure in result["figures"]]
    heads: List[str] = ["t / s"]
    for key, curve in curves.items():
        heads += [f"{compare.NAMES[key]} {head}" for head in _head(key, curve["unit"])]
    points: Sequence[Sequence[N]] = [[N(moment, 3), *(cell for curve in curves.values() for cell in _values(curve, index))]
                                     for index, moment in enumerate(time_s)]
    aligned = f"测量比理论滞后 {lag:.0f} ms，已按此对齐" if lag is not None else "测量与理论的时间没有对上，误差不作判定"
    return [
        _condition(session),
        Part("理论计算", tables, text=f"以下为 t = {theory['tables_time_s']:.3f} s 时的计算结果。"),
        Part("三种结果的比较", [*compared, _errors(result), runs],
             text=f"采用第 {result['run']} 次运行的数据，{aligned}。表中为各矢量的大小，误差为矢量差的大小；测量的加速度由前后 144 ms 内的位置作二次拟合求得。"),
        Part("曲线图", figures=[figure for figure in figures if figure.path.is_file()],
             note="每幅图的上部为三种结果的曲线，下部为与理论计算值的误差（对数坐标），黑线为允许误差。"),
        Part("曲线数据", [Table("", heads, points)], points=True),
    ]


def condition_name(session: Session) -> str:
    return f"工况{(kinematics.condition_payload(session) or {}).get('preset', '')}"
