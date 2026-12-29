"""Build the three student manuals (docs/experiments/实验手册/*.docx) from the Markdown beside them.

Run from the repository root after editing a manual or its figures:

    python3 docs/figures/build_manuals.py

The layout is that of the course's 工程力学实验讲义: A4, body in SimSun and Times New Roman 10.5 pt
on an 18 pt line, section titles in SimHei 12 pt, displayed equations with their number at the
right margin, captions with a bold number, the page number at the bottom right.

The md may use only:

    # chapter, ## experiment, ### section (一、…), #### sub-section (1. …)
    paragraphs with **bold**, <sub>/<sup>, `…` and $inline LaTeX$
    $$ LaTeX \\tag{4.2-1} $$         a displayed equation, on one or more lines; \\tag is optional
    ![…](a.png) ![…](b.png "8cm")   one or more figures in a row, then "**图 4.2-1** caption"
    **表 4.2-1** caption             above a pipe table; the number of dashes under a column is
                                    its relative width, ":---:" centres it

A figure is as wide as its title says, or as its resolution makes it, up to the text width. After writing, each docx is
read back and compared with its md, and the numbers of equations, figures and tables are checked:
none twice, figures and tables in order, and every one the text cites is there. LaTeX is read by
build_formal_docx. Needs python-docx (doc tooling only).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import List, NamedTuple

from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Emu, Pt
from docx import Document
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_formal_docx import MATH, ROOT, _Latex, _math, add_runs, blank_document, math_text, plain, text_of  # noqa: E402

FOLDER = ROOT / "docs" / "experiments" / "实验手册"
PAGE, MARGIN_SIDE, MARGIN_TOP = (Cm(21.0), Cm(29.7)), Cm(3.17), Cm(2.54)
TEXT_WIDTH = PAGE[0] - 2 * MARGIN_SIDE
MAX_IMAGE_HEIGHT = Cm(19)
BODY, LINE = Pt(10.5), Pt(18)
RECORD_ROW = Pt(20.5)
IMAGE_GAP = Cm(0.6)
DEFAULT_DPI = 200
TABLE_PROPERTIES = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW",
                    "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"]

IMAGES = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?: \"([\d.]+)cm\")?\)")
CAPTION = re.compile(r"^\*\*([图表]) (\d\.\d-\d+)\*\* \S")
TAG = re.compile(r"\\tag\{([^}]+)\}")
CITED = re.compile(r"(?<!\*)([图表]) ?(\d\.\d-\d+[a-z]?)|（(\d\.\d-\d+[a-z]?)）")
RANGE = re.compile(r"([图表]) ?(\d\.\d)-(\d+)[～~](?:\2-)?(\d+)")
CONTINUES = ("其中", "式中", "这里", "而", "即", "得", "则", "代入", "于是")     # goes on after an equation


class Block(NamedTuple):
    kind: str
    payload: object


def blocks(markdown: str) -> List[Block]:
    """The blocks of the restricted md in order; an unknown construction is an error."""
    lines, out, index = markdown.splitlines(), [], 0
    while index < len(lines):
        line = lines[index].strip()
        index += 1
        if not line:
            continue
        level = len(line) - len(line.lstrip("#"))
        if level:
            out.append(Block(("chapter", "title", "section", "subsection")[level - 1], line[level:].strip()))
        elif line.startswith("$$"):
            formula = line[2:]
            while not formula.rstrip().endswith("$$"):
                formula += " " + lines[index].strip()
                index += 1
            formula = formula.rstrip()[:-2]
            tag = TAG.search(formula)
            out.append(Block("equation", (TAG.sub("", formula).strip(), tag.group(1) if tag else "")))
        elif line.startswith("!["):
            if IMAGES.sub("", line).strip():
                raise ValueError(f"图片行里还有别的内容：{line}")
            out.append(Block("images", IMAGES.findall(line)))
        elif line.startswith("|"):
            rows = [line]
            while index < len(lines) and lines[index].startswith("|"):
                rows.append(lines[index].strip())
                index += 1
            cells = [[cell.strip() for cell in row[1:-1].split("|")] for row in rows]
            if len({len(row) for row in cells}) != 1:
                raise ValueError(f"表格各行的列数不同：{rows[0]}")
            out.append(Block("table", (cells[1], [cells[0], *cells[2:]])))
        elif CAPTION.match(line):
            out.append(Block("caption", line))
        elif line.startswith(("- ", "* ", "> ", "---", "```")):
            raise ValueError(f"手册里不用这种写法：{line}")
        else:
            out.append(Block("paragraph", line))
    return out


# --- layout --------------------------------------------------------------------------------------


def set_fonts(run_or_style, east_asia: str) -> None:
    properties = run_or_style.element.get_or_add_rPr()
    fonts = properties.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        properties.insert(0, fonts)
    for name in list(fonts.attrib):
        del fonts.attrib[name]
    for name, value in (("ascii", "Times New Roman"), ("hAnsi", "Times New Roman"), ("cs", "Times New Roman"),
                        ("eastAsia", east_asia)):
        fonts.set(qn(f"w:{name}"), value)


def set_page(document) -> None:
    section = document.sections[0]
    section.page_width, section.page_height = PAGE
    section.left_margin = section.right_margin = MARGIN_SIDE
    section.top_margin = section.bottom_margin = MARGIN_TOP
    grid = section._sectPr.find(qn("w:docGrid"))
    if grid is not None:                    # the line pitch comes from the paragraphs
        section._sectPr.remove(grid)
    normal = document.styles["Normal"]
    normal.font.size = BODY
    set_fonts(normal, "SimSun")
    normal.paragraph_format.space_before = normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.AT_LEAST
    normal.paragraph_format.line_spacing = LINE
    footer = section.footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for kind in ("begin", None, "end"):
        run = paragraph.add_run()
        if kind:
            mark = OxmlElement("w:fldChar")
            mark.set(qn("w:fldCharType"), kind)
        else:
            mark = OxmlElement("w:instrText")
            mark.text = "PAGE"
        run._r.append(mark)


def indent(paragraph) -> None:
    """Two characters on the first line."""
    paragraph.paragraph_format.first_line_indent = 2 * BODY
    paragraph._p.get_or_add_pPr().find(qn("w:ind")).set(qn("w:firstLineChars"), "200")


def add_title(document, text: str, size: Pt, before: float, after: float) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before, paragraph.paragraph_format.space_after = Pt(before), Pt(after)
    paragraph.paragraph_format.keep_with_next = True
    add_runs(paragraph, text, bold=True, size=size)


def add_section(document, text: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.paragraph_format.space_before, paragraph.paragraph_format.space_after = Pt(16), Pt(3)
    paragraph.paragraph_format.keep_with_next = True
    run = paragraph.add_run(text)
    run.bold, run.font.size = True, Pt(12)
    set_fonts(run, "SimHei")


def add_property(table, element) -> None:
    """Put a table property where the schema wants it; Word refuses some files with another order."""
    properties = table._tbl.tblPr
    later = {qn(f"w:{name}") for name in TABLE_PROPERTIES[TABLE_PROPERTIES.index(element.tag.split("}")[1]) + 1:]}
    before = next((child for child in properties if child.tag in later), None)
    if before is None:
        properties.append(element)
    else:
        before.addprevious(element)


def borders(table, value: str) -> None:
    box = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        line = OxmlElement(f"w:{side}")
        line.set(qn("w:val"), value)
        if value != "nil":
            line.set(qn("w:sz"), "4")
        box.append(line)
    add_property(table, box)


def no_cell_margins(table) -> None:
    margins = OxmlElement("w:tblCellMar")
    for name in ("left", "right"):
        margin = OxmlElement(f"w:{name}")
        margin.set(qn("w:w"), "0")
        margin.set(qn("w:type"), "dxa")
        margins.append(margin)
    add_property(table, margins)


def set_widths(table, widths) -> None:
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for column, width in zip(table.columns, widths):
        column.width = width
        for cell in column.cells:
            cell.width = width
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_equation(document, latex: str, tag: str) -> None:
    """The equation in the middle and its number at the right margin: a borderless row of three cells."""
    formula = _math("oMathPara", _Latex(latex, display=True).omml())
    if not tag:
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.space_before = paragraph.paragraph_format.space_after = Pt(4)
        paragraph._p.append(formula)
        return
    table = document.add_table(rows=1, cols=3)
    borders(table, "nil")
    side = Cm(1.9)
    set_widths(table, (side, TEXT_WIDTH - 2 * side, side))
    row = table.rows[0]
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    middle, right = row.cells[1].paragraphs[0], row.cells[2].paragraphs[0]
    middle.paragraph_format.space_before = middle.paragraph_format.space_after = Pt(4)
    middle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    middle._p.append(formula)
    right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    right.add_run(f"（{tag}）")
    no_cell_margins(table)


def image_size(path: Path, width_cm: str):
    with Image.open(path) as image:
        width = Cm(float(width_cm)) if width_cm else image.width / image.info.get("dpi", (DEFAULT_DPI,))[0] * 914400
        return width, width * image.height / image.width


def image_widths(images) -> List[int]:
    """The widths on the page of the pictures of one row, in EMU."""
    sizes = [image_size(*image) for image in images]
    room = TEXT_WIDTH - IMAGE_GAP * len(images) if len(images) > 1 else TEXT_WIDTH
    scale = min(1.0, room / sum(width for width, _ in sizes), MAX_IMAGE_HEIGHT / max(height for _, height in sizes))
    return [round(width * scale) for width, _ in sizes]


def add_images(document, images):
    """One picture in the middle of the page, or several side by side in a borderless row.

    Returns the paragraph for the caption: under several pictures it is a second row of their
    table, because LibreOffice may otherwise put the caption on the next page.
    """
    widths = image_widths(images)
    if len(images) == 1:
        paragraphs = [document.add_paragraph()]
    else:
        table = document.add_table(rows=2, cols=len(images))
        borders(table, "nil")
        no_cell_margins(table)
        set_widths(table, [Emu(width + IMAGE_GAP) for width in widths])
        for row in table.rows:
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        paragraphs = [cell.paragraphs[0] for cell in table.rows[0].cells]
    for paragraph, (path, _), width in zip(paragraphs, images, widths):
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.keep_with_next = True        # its caption
        paragraph.paragraph_format.space_before = Pt(6)
        paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        paragraph.add_run().add_picture(str(path), width=Emu(width))
    if len(images) == 1:
        return document.add_paragraph()
    first, *_, last = table.rows[1].cells
    return first.merge(last).paragraphs[0]


def add_caption(paragraph, text: str) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if CAPTION.match(text).group(1) == "表":
        paragraph.paragraph_format.keep_with_next = True
        paragraph.paragraph_format.space_before = Pt(8)
    else:
        paragraph.paragraph_format.space_after = Pt(8)
    add_runs(paragraph, text)


def add_table(document, rule: List[str], rows: List[List[str]]) -> None:
    table = document.add_table(rows=len(rows), cols=len(rule))
    table.style = "Table Grid"
    shares = [column.count("-") for column in rule]
    set_widths(table, [round(TEXT_WIDTH * share / sum(shares)) for share in shares])
    head = OxmlElement("w:tblHeader")
    table.rows[0]._tr.get_or_add_trPr().append(head)
    for row, cells in zip(table.rows, rows):
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        row.height, row.height_rule = RECORD_ROW, WD_ROW_HEIGHT_RULE.AT_LEAST
        for cell, text, column in zip(row.cells, cells, rule):
            paragraph = cell.paragraphs[0]
            if row._tr is table.rows[0]._tr or column.endswith(":"):
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.line_spacing = Pt(15)
            paragraph.paragraph_format.keep_with_next = row._tr is not table.rows[-1]._tr and len(rows) <= 13
            add_runs(paragraph, text)


def build(source: Path) -> Path:
    document = blank_document()
    set_page(document)
    previous = under_images = None
    for block in blocks(source.read_text(encoding="utf-8")):
        kind, payload = block
        if kind == "chapter":
            add_title(document, payload, Pt(16), 0, 12)
        elif kind == "title":
            document.core_properties.title = payload
            add_title(document, payload, Pt(14), 6, 14)
        elif kind == "section":
            add_section(document, payload)
        elif kind == "equation":
            add_equation(document, *payload)
        elif kind == "images":
            under_images = add_images(document, [(source.parent / path, width) for path, width in payload])
        elif kind == "caption":
            add_caption(under_images if previous == "images" else document.add_paragraph(), payload)
        elif kind == "table":
            add_table(document, *payload)
        else:
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            if kind == "subsection":
                indent(paragraph)
                paragraph.paragraph_format.keep_with_next = True
                paragraph.paragraph_format.space_before = Pt(4)
                add_runs(paragraph, payload, bold=True)
            else:
                if not (previous == "equation" and payload.startswith(CONTINUES)):
                    indent(paragraph)
                if previous == "table":
                    paragraph.paragraph_format.space_before = Pt(6)
                add_runs(paragraph, payload)
        previous = kind
    target = source.with_suffix(".docx")
    document.save(str(target))
    return target


# --- checks --------------------------------------------------------------------------------------


def written(target: Path) -> List[str]:
    """The text of the docx body, one entry per paragraph or table cell, in order."""
    body = Document(str(target)).element.body
    return [text_of(paragraph) for paragraph in body.iter(qn("w:p"))]


def expected(source: Path) -> List[str]:
    out = []
    for kind, payload in blocks(source.read_text(encoding="utf-8")):
        if kind == "equation":
            latex, tag = payload
            text = math_text(latex, display=True)
            out.extend(["", text, f"（{tag}）"] if tag else [text])
        elif kind == "images":
            out.extend([""] * len(payload))
        elif kind == "table":
            out.extend(plain(cell) for row in payload[1] for cell in row)
        else:
            out.append(plain(payload))
    return out


def check_numbers(source: Path) -> None:
    """Every equation, figure and table number is used once, and everything the text cites exists."""
    defined, cited = {"图": [], "表": [], "式": []}, set()
    for kind, payload in blocks(source.read_text(encoding="utf-8")):
        if kind == "caption":
            letter, number = CAPTION.match(payload).groups()
            defined[letter].append(number)
        elif kind == "equation" and payload[1]:
            defined["式"].append(payload[1])
        texts = [cell for row in payload[1] for cell in row] if kind == "table" else [payload] if isinstance(payload, str) else []
        for text in texts:
            for letter, chapter, first, last in RANGE.findall(text):
                cited.update((letter, f"{chapter}-{number}") for number in range(int(first), int(last) + 1))
            cited.update((letter or "式", number or equation) for letter, number, equation in CITED.findall(text))
    for letter, numbers in defined.items():
        assert len(set(numbers)) == len(numbers), f"{source.name}：{letter}的编号重复 {numbers}"
        if letter != "式":
            order = [int(number.split("-")[1]) for number in numbers]
            assert order == list(range(1, len(order) + 1)), f"{source.name}：{letter}的编号不连续 {numbers}"
    missing = sorted((letter, number) for letter, number in cited if number not in defined[letter])
    assert not missing, f"{source.name}：正文引用了不存在的编号 {missing}"
    unused = [f"{letter} {number}" for letter in "图表" for number in defined[letter] if (letter, number) not in cited]
    assert not unused, f"{source.name}：正文没有提到 {unused}"


def check(source: Path) -> str:
    """Compare the docx with its md and check the numbering; return a one-line summary."""
    check_numbers(source)
    target = source.with_suffix(".docx")
    found, wanted = written(target), expected(source)
    difference = next((f"{a!r} != {b!r}" for a, b in zip(found, wanted) if a != b), f"段落数 {len(found)} != {len(wanted)}")
    assert found == wanted, f"{target.name} 与 md 不一致：{difference}"
    document = Document(str(target))
    pictures = sum(len(payload) for kind, payload in blocks(source.read_text(encoding="utf-8")) if kind == "images")
    assert len(document.inline_shapes) == pictures, f"{target.name}：图片数 {len(document.inline_shapes)} != {pictures}"
    author = document.core_properties
    assert not (author.author or author.last_modified_by), f"{target.name}：文件属性里有姓名"
    equations = len(document.element.body.findall(".//" + qn("m:oMath")))
    return f"{len(found)} 段、{pictures} 幅图片、{equations} 个公式"


def sources() -> List[Path]:
    return sorted(FOLDER.glob("*.md"))


def main() -> int:
    for source in sources():
        target = build(source)
        print(target.relative_to(ROOT), check(source))
    return 0


if __name__ == "__main__":
    sys.exit(main())
