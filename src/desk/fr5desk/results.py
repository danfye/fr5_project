"""The last step: the results of one experiment to take away, for the report the students write by hand (UI spec §8).

Each experiment says what its results are as :class:`Part`, with tables of numbers and figures
(:mod:`fr5desk.kinematics_results`, ``statics_results``, ``dynamics_results``). This module makes of them the page
that is shown and printed (a single HTML file, figures inside), the workbook for Excel and a zip with everything:

    实验二_工况A_<YYYYMMDD_HHMMSS>.zip
        ….xlsx          every table, and the curves point by point
        ….pdf           the page, printed by the software's window; ….html without one
        曲线图/…png

There is no station, fingerprint or file bookkeeping in it; those stay in the session records.
"""
from __future__ import annotations

import base64
import hashlib
import html
import io
import math
import re
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, Iterable, List, NamedTuple, Optional, Sequence, Tuple, Union

from fr5desk import config
from fr5desk.records import Session
from fr5desk.station import Station
from fr5lab.plotting.style import MEASUREMENT_NAME, SIMULATION_NAME, THEORY_NAME

SOURCES = (THEORY_NAME, SIMULATION_NAME, MEASUREMENT_NAME)
FIGURES = "曲线图"
MISSING = "—"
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
th { font-weight: 600; border-top: 1px solid #1C222B; border-bottom: 1px solid #1C222B; }
th:last-child, td:last-child { padding-right: 0; }
th.num, td.num { text-align: right; }
:is(th, td).num + :is(th, td):last-child:not(.num) { padding-left: 14px; }
tr { break-inside: avoid; page-break-inside: avoid; }
tr:last-child td { border-bottom: 1px solid #1C222B; }
td.num { font-variant-numeric: tabular-nums; white-space: nowrap; }
td.short { white-space: nowrap; }
p.note { break-before: avoid; page-break-before: avoid; font-size: 9pt; margin: -4px 0 10px; color: #4C5563; }
.mx { font-family: "DejaVu Sans", "Segoe UI", "Noto Sans", serif; }
sub { font-size: 75%; }
.fail { color: #96590A; font-weight: 600; }
.figs { display: grid; grid-template-columns: 1fr 1fr; gap: 4mm 6mm; margin: 10px 0; }
figure { margin: 0; text-align: center; break-inside: avoid; page-break-inside: avoid; }
figure img { width: 92%; }
figure:nth-of-type(odd):last-of-type { grid-column: 1 / -1; justify-self: center; width: calc(50% - 3mm); }
figcaption { font-size: 9pt; }
"""
_SUPERSCRIPT = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUBSCRIPT = re.compile(r"(?<=[A-Za-z\u03b1-\u03c9\u0300-\u036f])_([A-Za-z0-9\u03b1-\u03c9]+)")
_ACCENTED = re.compile(r"([A-Za-z][\u0300-\u036f]+)")
_MINUS = re.compile(r"(?<![\w.])-(?=\d)")
_NUMBER = re.compile(r"[-−]?\d+(\.\d+)?")


class N(NamedTuple):
    """A number in a table: its decimals, or four significant figures; None is not there."""
    value: Optional[float]
    digits: Optional[int] = None


Cell = Union[N, str]


@dataclass(frozen=True)
class Table:
    """``columns`` and text cells may have an index after ``_`` (F_x); the unit stands in the head (F_z / N)."""
    title: str
    columns: Sequence[str]
    rows: Sequence[Sequence[Cell]]
    note: str = ""


@dataclass(frozen=True)
class Figure:
    title: str
    path: Path


@dataclass(frozen=True)
class Part:
    """A section of the page and a sheet of the workbook. ``points``: a curve point by point, for the workbook only."""
    title: str
    tables: Sequence[Table] = ()
    figures: Sequence[Figure] = ()
    text: str = ""
    note: str = ""          # below the figures
    points: bool = False


def verdict(passed: Optional[bool]) -> str:
    return MISSING if passed is None else "合格" if passed else "超差"


# --- the page ----------------------------------------------------------------------------------

def _e(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _m(value: object) -> str:
    """Escaped text with its notation set: v_i → v<sub>i</sub>, q̇ in a font that places the dot over the
    letter (as the UI does), and − for negative numbers."""
    text = _MINUS.sub("−", _e(value))
    text = _SUBSCRIPT.sub(r"<sub>\1</sub>", text)
    return _ACCENTED.sub(r'<span class="mx">\1</span>', text)


def number(value: Optional[float], digits: Optional[int] = None) -> str:
    """With ``digits`` decimals, or four significant figures with ×10ⁿ for small and large ones; − for negatives."""
    if value is None or not math.isfinite(float(value)):
        return MISSING
    if digits is not None:
        text = f"{value:.{digits}f}"
        return text.lstrip("-") if float(text) == 0 else text.replace("-", "−")
    text = f"{value:.4g}"
    if "e" in text:
        mantissa, exponent = text.split("e")
        text = f"{mantissa}×10{str(int(exponent)).translate(_SUPERSCRIPT)}"
    return text.replace("-", "−")


def _cell_html(cell: Cell) -> str:
    if isinstance(cell, N):
        return f"<td class='num'>{number(*cell)}</td>"
    if cell == verdict(False):
        return f"<td><span class='fail'>{cell}</span></td>"
    return f"<td{' class=short' if len(cell) <= 8 else ''}>{_m(cell)}</td>"


def _table_html(table: Table) -> str:
    numeric = [isinstance(cell, N) for cell in (table.rows[0] if table.rows else [])]
    numeric += [False] * (len(table.columns) - len(numeric))
    head = "".join(f"<th{' class=num' if right else ''}>{_m(name)}</th>" for name, right in zip(table.columns, numeric))
    body = "".join("<tr>" + "".join(map(_cell_html, row)) + "</tr>" for row in table.rows)
    text = (f"<h3>{_m(table.title)}</h3>" if table.title else "") \
        + f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>" \
        + (f"<p class='note'>{_m(table.note)}</p>" if table.note else "")
    return f"<div class='block'>{text}</div>" if len(table.rows) <= 12 else text


def _image(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _numbered(parts: Sequence[Part]) -> List[Tuple[int, Figure]]:
    return list(enumerate((figure for part in parts for figure in part.figures), start=1))


def _title(session: Session) -> str:
    return f"{config.EXPERIMENT_NAMES[session.experiment]}（{config.EXPERIMENT_SUBJECTS[session.experiment]}）实验结果汇总"


def _about(session: Session) -> List[Tuple[str, str]]:
    students = "、".join(session.data["students"])
    return [("日期", str(session.data["started_at"])[:10]), *([("学号", students)] if students else [])]


def render(session: Session, station: Station, parts: Sequence[Part]) -> str:
    title, institution = _title(session), str(station.get("station.institution") or "")
    numbers = {figure.path: index for index, figure in _numbered(parts)}
    page = ["<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>",
            f"<title>{title}</title><style>{CSS}</style></head><body><h1>{title}</h1>",
            f"<p class='subtitle'>{_e(config.EXPERIMENT_TITLES[session.experiment])}</p>",
            f"<p class='subtitle'>{_e(institution)}</p>" if institution else "",
            "<p class='demo'>演示数据，不是真实的测量结果</p>" if session.demo else "",
            "<div class='meta'>", *(f"<div><span>{_e(key)}</span>{_e(value)}</div>" for key, value in _about(session)), "</div>"]
    for index, part in enumerate((part for part in parts if not part.points), start=1):
        page.append(f"<h2>{index} {_e(part.title)}</h2>")
        if part.text:
            page.append(f"<p>{_m(part.text)}</p>")
        page += map(_table_html, part.tables)
        if part.figures:
            page += ["<div class='figs'>",
                     *(f"<figure><img src='{_image(figure.path)}' alt='{_e(figure.title)}'>"
                       f"<figcaption>图 {numbers[figure.path]} {_e(figure.title)}</figcaption></figure>" for figure in part.figures), "</div>"]
        if part.note:
            page.append(f"<p class='note'>{_m(part.note)}</p>")
    return "".join([*page, "</body></html>"])


# --- the workbook --------------------------------------------------------------------------------

def _plain(text: str) -> str:
    """A cell has no subscripts: F_x is written Fx there."""
    return _SUBSCRIPT.sub(r"\1", text)


def _width(value: object) -> int:
    return sum(2 if ord(char) > 0x2E7F else 1 for char in str(value))


def workbook(session: Session, parts: Sequence[Part]) -> bytes:
    """Every part on its own sheet, its tables one below the other, numbers as numbers."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.properties import PageSetupProperties

    line = Side(style="thin", color="1C222B")
    book = Workbook()
    book.remove(book.active)
    for part in parts:
        if not part.tables:
            continue
        sheet = book.create_sheet(re.sub(r"[\[\]:*?/\\]", "-", part.title)[:31])
        sheet.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)    # as wide as a page of A4
        sheet.page_setup.paperSize, sheet.page_setup.fitToHeight = sheet.PAPERSIZE_A4, 0
        sheet.page_setup.orientation = sheet.ORIENTATION_LANDSCAPE
        widths: Dict[int, int] = {}
        row = 1

        def put(text: str, **font: object) -> None:
            nonlocal row
            sheet.cell(row, 1, _plain(text)).font = Font(**font)
            row += 1

        if len(book.worksheets) == 1:
            put(_title(session), bold=True, size=14)
            for key, value in _about(session):
                put(f"{key}：{value}")
            if session.demo:
                put("演示数据，不是真实的测量结果", bold=True)
            row += 1
        if part.text:
            put(part.text)
        for table in part.tables:
            if table.title:
                put(table.title, bold=True)
            for column, name in enumerate(table.columns, start=1):
                cell = sheet.cell(row, column, _plain(name))
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = Border(top=line, bottom=line)
                widths[column] = max(widths.get(column, 0), min(_width(_plain(name)), 24))
            row += 1
            if part.points:
                sheet.freeze_panes = sheet.cell(row, 1)
            for values in table.rows:
                for column, value in enumerate(values, start=1):
                    cell = sheet.cell(row, column)
                    shown = _fill(cell, value)
                    widths[column] = max(widths.get(column, 0), min(_width(shown), 40))
                row += 1
            if table.note:
                put(table.note, color="4C5563", size=9)
            row += 1
        for column, width in widths.items():
            sheet.column_dimensions[get_column_letter(column)].width = max(width + 3, 9)
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def _number_format(value: float, digits: Optional[int]) -> str:
    """How a cell shows a number, as :func:`number` does; the cell itself keeps all of it."""
    if digits is None:
        size = math.floor(math.log10(abs(value))) if value else 3
        if not -4 <= size <= 5:
            return "0.000E+00"
        digits = max(0, 3 - size)
    return "0." + "0" * digits if digits else "0"


def _fill(cell, value: Cell) -> str:
    """Write a value into a cell of a sheet; what it looks like there."""
    from openpyxl.styles import Alignment

    if isinstance(value, N):
        if value.value is None or not math.isfinite(float(value.value)):
            cell.value = MISSING
            return MISSING
        cell.value = float(value.value)
        cell.number_format = _number_format(*value)
        return number(*value)
    text = _plain(value)
    if _NUMBER.fullmatch(text):                 # the guide's tables come as text
        cell.value = float(text.replace("−", "-"))
        cell.number_format = _number_format(cell.value, len(text.partition(".")[2]))
    else:
        cell.value = text
        cell.data_type = "s"                    # "=…" is no formula
        cell.alignment = Alignment(indent=1)
    return text


# --- the export ----------------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(session: Session, station: Station, parts: Sequence[Part], condition: str = "", printed: bool = False) -> Dict[str, object]:
    """Write page, workbook and zip. ``printed``: the software's window prints the page and :func:`pdf_written` or
    :func:`pdf_failed` puts the last file into the zip; until then the export is not ready to be taken away."""
    fingerprint = session.fingerprint
    directory = session.directory / "report"
    directory.mkdir(parents=True, exist_ok=True)
    students = re.sub(r"[^\w-]+", "_", "-".join(session.data["students"][:4]))
    name = "_".join(filter(None, [config.EXPERIMENT_NAMES[session.experiment], condition, students, f"{datetime.now():%Y%m%d_%H%M%S}"]))
    page, sheet, archive = (directory / f"{name}{suffix}" for suffix in (".html", ".xlsx", ".zip"))
    page.write_text(render(session, station, parts), encoding="utf-8")
    sheet.write_bytes(workbook(session, parts))
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as packed:
        packed.write(sheet, sheet.name)
        for number_, figure in _numbered(parts):
            packed.write(figure.path, f"{FIGURES}/图{number_} {_file_name(figure.title)}.png")
        if not printed:
            packed.write(page, page.name)
    stored = {"base_name": name, "pdf": "pending" if printed else "none",
              "files": {"html": "/files/" + session.relative(page), "xlsx": "/files/" + session.relative(sheet),
                        "zip": "/files/" + session.relative(archive), "pdf": None},
              "pdf_path": str(directory / f"{name}.pdf"),
              "hashes": {"xlsx": _sha256(sheet), "html": _sha256(page)}}
    session.update_progress(fingerprint=fingerprint, report=stored)
    session.event("results_exported", name=name)
    session.complete_step("report", fingerprint)
    return stored


def _file_name(title: str) -> str:
    return re.sub(r"[^0-9A-Za-z\u4e00-\u9fff()°.-]+", " ", title.replace("/", "-")).strip()


def _asked_for(sessions: Iterable[Session], path: Path) -> Optional[Tuple[Session, str, Dict[str, object]]]:
    """The export a PDF belongs to, whichever experiment and condition are on the page now."""
    for session in sessions:
        for fingerprint in session.data["conditions"]:
            stored = session.progress(fingerprint).get("report") or {}
            if stored.get("pdf_path") == str(path):
                return session, fingerprint, dict(stored)
    return None


def _end_printing(sessions: Iterable[Session], path: Path, add: Callable[[Session, Dict[str, object]], Path], state: str) -> None:
    found = _asked_for(sessions, path)
    if found is None:
        return
    session, fingerprint, stored = found
    last = add(session, stored)
    with zipfile.ZipFile(session.directory / str(stored["files"]["zip"]).removeprefix("/files/"), "a", zipfile.ZIP_DEFLATED) as packed:
        if last.name not in packed.namelist():
            packed.write(last, last.name)
    session.update_progress(fingerprint=fingerprint, report={**stored, "pdf": state})
    session.event("results_printed", state=state)


def pdf_written(sessions: Iterable[Session], path: Path) -> None:
    """Put the printed PDF with the other files of its export; OSError when it is not there."""
    def add(session: Session, stored: Dict[str, object]) -> Path:
        stored["files"] = {**stored["files"], "pdf": "/files/" + session.relative(path)}
        stored["hashes"] = {**stored.get("hashes", {}), "pdf": _sha256(path)}
        return path

    if not Path(path).is_file():
        raise FileNotFoundError(f"没有 {Path(path).name}")
    _end_printing(sessions, Path(path), add, "done")


def pdf_failed(sessions: Iterable[Session], path: Path) -> None:
    """Without the PDF the page itself goes into the zip."""
    _end_printing(sessions, Path(path), lambda session, stored: session.directory / str(stored["files"]["html"]).removeprefix("/files/"),
                  "failed")


def settle(session: Session) -> None:
    """The software ended while the window was printing: nobody will say any more how that went."""
    for fingerprint in session.data["conditions"]:
        stored = session.progress(fingerprint).get("report") or {}
        if stored.get("pdf") == "pending":
            path = Path(str(stored["pdf_path"]))
            (pdf_written if path.is_file() else pdf_failed)([session], path)


def payload(session: Session) -> Optional[Dict[str, object]]:
    stored = session.progress().get("report") if session.fingerprint else None
    return None if not stored else {key: value for key, value in stored.items() if key != "pdf_path"}
