"""Build docs/experiments/机械臂理论力学实验.docx from the top-level 机械臂理论力学实验.md.

Run from the repository root after editing the md or regenerating the figures:

    python3 docs/figures/build_formal_docx.py

The existing docx is the style template: its page setup and Normal style (Times New Roman,
SimSun, 12 pt) are kept and its body is replaced. The title is bold 16 pt and centred,
section titles bold 14 pt, body paragraphs justified, as in the original document.
The md may use only: '#'/'##' titles, paragraphs with **bold**, <sub>/<sup> and links,
numbered and '-' lists, pipe tables, '---' separators, and an image line followed by its
caption line. After writing, the docx is read back and checked against the md.
Needs python-docx (doc tooling only, not a runtime dependency).
"""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.shared import Inches, Pt
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "机械臂理论力学实验.md"
TARGET = ROOT / "docs" / "experiments" / "机械臂理论力学实验.docx"
TEXT_WIDTH_IN = 6.0
MAX_IMAGE_HEIGHT_IN = 7.0

IMAGE = re.compile(r"^!\[[^\]]*\]\(([^)]+)\)$")
LINK = re.compile(r"(?<!!)\[([^\]]+)\]\([^)]+\)")
TOKEN = re.compile(r"(\*\*|</?sub>|</?sup>|`)")


def blocks(markdown: str):
    """Yield (kind, payload) for each block of the restricted md."""
    lines = markdown.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        if not line or line == "---":
            index += 1
        elif line.startswith("# "):
            yield "title", line[2:]
            index += 1
        elif line.startswith("## "):
            yield "section", line[3:]
            index += 1
        elif IMAGE.match(line):
            caption = lines[index + 2].strip() if index + 2 < len(lines) and not lines[index + 1].strip() else ""
            yield "image", (IMAGE.match(line).group(1), caption)
            index += 3 if caption else 1
        elif line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                cells = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                    rows.append(cells)
                index += 1
            yield "table", rows
        elif line.startswith("- "):
            yield "bullet", line[2:]
            index += 1
        else:
            yield "paragraph", line
            index += 1


def plain(text: str) -> str:
    """Text of an md fragment as it appears in the docx."""
    return TOKEN.sub("", LINK.sub(r"\1", text))


def add_runs(paragraph, text: str, bold: bool = False, size: Pt | None = None) -> None:
    sub = sup = 0
    for piece in TOKEN.split(LINK.sub(r"\1", text)):
        if piece == "**":
            bold = not bold
        elif piece == "<sub>":
            sub += 1
        elif piece == "</sub>":
            sub -= 1
        elif piece == "<sup>":
            sup += 1
        elif piece == "</sup>":
            sup -= 1
        elif piece and piece != "`":
            run = paragraph.add_run(piece)
            run.bold = bold or None
            # subscript and superscript share one w:vertAlign element: setting either to
            # None clears the other, so set only the one that applies.
            if sub:
                run.font.subscript = True
            elif sup:
                run.font.superscript = True
            if size:
                run.font.size = size


def add_image(document: Document, path: Path) -> None:
    with Image.open(path) as image:
        width, height = image.size
    width_in = min(TEXT_WIDTH_IN, MAX_IMAGE_HEIGHT_IN * width / height)
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.add_run().add_picture(str(path), width=Inches(width_in))


def add_table(document: Document, rows) -> None:
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row_index, cells in enumerate(rows):
        for cell, text in zip(table.rows[row_index].cells, cells):
            paragraph = cell.paragraphs[0]
            add_runs(paragraph, text, bold=row_index == 0, size=Pt(10.5))


def build() -> None:
    document = Document(str(TARGET))
    # The repository is public: the template's author fields must not carry a person's name.
    properties = document.core_properties
    properties.author = properties.last_modified_by = ""
    properties.modified = datetime.now(timezone.utc).replace(microsecond=0)
    properties.revision = 1
    body = document.element.body
    for child in list(body):
        if not child.tag.endswith("sectPr"):
            body.remove(child)
    # The cleared body no longer uses the template's figures; drop them or every rebuild keeps
    # the previous images as unreferenced parts and the file grows.
    for rel_id, rel in list(document.part.rels.items()):
        if rel.reltype == RT.IMAGE:
            document.part.drop_rel(rel_id)
    for kind, payload in blocks(SOURCE.read_text(encoding="utf-8")):
        if kind == "title":
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_runs(paragraph, payload, bold=True, size=Pt(16))
        elif kind == "section":
            paragraph = document.add_paragraph()
            paragraph.paragraph_format.space_before = Pt(12)
            add_runs(paragraph, payload, bold=True, size=Pt(14))
        elif kind == "image":
            path, caption = payload
            add_image(document, ROOT / path)
            if caption:
                paragraph = document.add_paragraph()
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_runs(paragraph, caption, size=Pt(10.5))
        elif kind == "table":
            add_table(document, payload)
        else:
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_runs(paragraph, ("• " + payload) if kind == "bullet" else payload)
    document.save(str(TARGET))


def check() -> str:
    """Read the docx back and compare it with the md; return a one-line summary."""
    expected_paragraphs, expected_tables, images = [], [], 0
    for kind, payload in blocks(SOURCE.read_text(encoding="utf-8")):
        if kind == "image":
            images += 1
            expected_paragraphs.append("")
            if payload[1]:
                expected_paragraphs.append(plain(payload[1]))
        elif kind == "table":
            expected_tables.append([[plain(cell) for cell in row] for row in payload])
        else:
            expected_paragraphs.append(("• " if kind == "bullet" else "") + plain(payload))
    document = Document(str(TARGET))
    paragraphs = [paragraph.text for paragraph in document.paragraphs]
    tables = [[[cell.text for cell in row.cells] for row in table.rows] for table in document.tables]
    assert paragraphs == expected_paragraphs, next(
        (f"段落不一致：{a!r} != {b!r}" for a, b in zip(paragraphs, expected_paragraphs) if a != b),
        f"段落数 {len(paragraphs)} != {len(expected_paragraphs)}")
    assert tables == expected_tables, "表格内容与 md 不一致"
    assert len(document.inline_shapes) == images, f"图片数 {len(document.inline_shapes)} != {images}"
    stored = sum(rel.reltype == RT.IMAGE for rel in document.part.rels.values())
    assert stored <= images, f"文件里存了 {stored} 幅图片，正文只用 {images} 幅"
    headings = [text for text in paragraphs if text.startswith(("实验一", "实验二", "实验三", "实验平台"))]
    return f"{len(paragraphs)} 段、{len(tables)} 个表、{images} 幅图；标题：{headings}"


def main() -> int:
    build()
    print(TARGET.relative_to(ROOT), check())
    return 0


if __name__ == "__main__":
    sys.exit(main())
