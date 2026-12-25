"""Build docs/experiments/机械臂理论力学实验.docx from the top-level 机械臂理论力学实验.md.

Run from the repository root after editing the md or regenerating the figures:

    python3 docs/figures/build_formal_docx.py

The existing docx is the style template: its page setup and Normal style (Times New Roman,
SimSun, 12 pt) are kept and its body is replaced. The title is bold 16 pt and centred,
section titles bold 14 pt, body paragraphs justified, as in the original document. Titles stay
on the page of the text after them, and table rows are not split between pages.
The md may use only: '#'/'##' titles, paragraphs with **bold**, <sub>/<sup>, $inline LaTeX$
and links, numbered and '-' lists, pipe tables, '---' separators, and an image line followed
by its caption line. Symbols and formulas are written as inline LaTeX and become Word
equations; the LaTeX reader covers the commands the guide uses and stops on any other, so add
a command to its tables before using it. After writing, the docx is read back and checked
against the md. Needs python-docx (doc tooling only, not a runtime dependency).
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
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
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
HEADING_LINE = re.compile(r"\*\*[^*]+\*\*：?")      # a paragraph that is only a bold title
MATH = re.compile(r"\$([^$]+)\$")

GREEK = dict(zip(
    "alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi "
    "pi rho sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma "
    "Upsilon Phi Psi Omega".split(),
    "αβγδϵεζηθϑικλμνξπρστυϕφχψωΓΔΘΛΞΠΣΥΦΨΩ"))
SYMBOLS = {
    "times": "×", "cdot": "⋅", "approx": "≈", "pm": "±", "le": "≤", "leq": "≤", "ge": "≥",
    "geq": "≥", "ne": "≠", "neq": "≠", "infty": "∞", "partial": "∂", "nabla": "∇", "to": "→",
    "rightarrow": "→", "circ": "∘", "prime": "′", "cdots": "⋯", "ldots": "…", "%": "%",
    ",": "\u2009", ";": "\u2005", ":": "\u2005", "!": "", "quad": "\u2003", "qquad": "\u2003\u2003",
}
LARGE_OPERATORS = {"sum": "∑", "prod": "∏", "int": "∫"}
FUNCTIONS = set("sin cos tan cot sec csc arcsin arccos arctan sinh cosh tanh exp ln log lg "
                "max min lim det".split())
FONTS = {"mathbf": "b", "boldsymbol": "bi", "mathrm": "p", "mathit": None}
ACCENTS = {"dot": "\u0307", "ddot": "\u0308", "hat": "\u0302", "bar": "\u0305", "tilde": "\u0303",
           "vec": "\u20d7", "overrightarrow": "\u20d7"}
# A superscript \circ or \prime is the degree or prime sign, not a raised symbol.
SCRIPT_SIGNS = {"∘": "°", "′": "′"}


def _math(tag: str, *children):
    element = OxmlElement(f"m:{tag}")
    for child in children:
        element.append(child)
    return element


class _Latex:
    """Reads one inline LaTeX formula and builds the Word equation (OMML) for it.

    An atom is (kind, payload, style, operator): kind "text" carries a string to be merged
    with neighbouring text of the same style, kind "node" a list of finished elements.
    Style is the OMML m:sty value; letters are italic and everything else upright unless a
    font command says otherwise, as in TeX. operator marks function names and large
    operators, which get a thin space before an operand as TeX gives them.
    """

    def __init__(self, source: str, size: Pt | None = None):
        self.source, self.at, self.size = source, 0, size

    def omml(self):
        return _math("oMath", *self.elements(self.sequence(None, "")))

    def fail(self, why: str):
        raise ValueError(f"{why}（第 {self.at} 个字符）：${self.source}$")

    def peek(self) -> str:
        return self.source[self.at] if self.at < len(self.source) else ""

    @staticmethod
    def style(char: str, font: str | None) -> str:
        if font:
            return font
        letter = char.isalpha() and (char.isascii() or char.islower())
        return "i" if letter else "p"

    def sequence(self, font, closing: str) -> list:
        atoms = []
        while True:
            char = self.peek()
            if char == closing:
                self.at += len(closing)
                return atoms
            if not char:
                self.fail("缺少 }")
            if char.isspace():
                self.at += 1
            elif char in "_^":
                if not atoms:
                    self.fail("上下标前面没有内容")
                atoms.extend(self.scripts(atoms.pop(), font))
            else:
                atoms.append(self.atom(font))

    def argument(self, font) -> list:
        while self.peek().isspace():
            self.at += 1
        if self.peek() == "{":
            self.at += 1
            return self.sequence(font, "}")
        if not self.peek():
            self.fail("命令缺少参数")
        return [self.atom(font)]

    def atom(self, font):
        char = self.peek()
        self.at += 1
        if char == "{":
            return ("node", self.elements(self.sequence(font, "}")), None, False)
        if char == "}":
            self.fail("多余的 }")
        if char == "\\":
            return self.control(font)
        char = {"-": "\u2212", "'": "′"}.get(char, char)
        return ("text", char, self.style(char, font), False)

    def control(self, font):
        start = self.at
        while self.peek().isalpha():
            self.at += 1
        if self.at == start:
            self.at += 1
        name = self.source[start:self.at]
        if name in FONTS:
            return ("node", self.elements(self.argument(FONTS[name])), None, False)
        if name in ACCENTS:
            mark = _math("chr")
            mark.set(qn("m:val"), ACCENTS[name])
            accent = _math("acc", _math("accPr", mark), _math("e", *self.elements(self.argument(font))))
            return ("node", [accent], None, False)
        if name == "frac":
            numerator = self.elements(self.argument(font))
            denominator = self.elements(self.argument(font))
            return ("node", [_math("f", _math("num", *numerator), _math("den", *denominator))], None, False)
        if name in FUNCTIONS:
            return ("text", name, "p", True)
        if name in LARGE_OPERATORS:
            return ("text", LARGE_OPERATORS[name], "p", True)
        if name in GREEK:
            return ("text", GREEK[name], self.style(GREEK[name], font), False)
        if name in SYMBOLS:
            return ("text", SYMBOLS[name], font if font in ("b", "bi") else "p", False)
        if name in ("left", "right"):
            return self.atom(font)
        self.fail(f"不支持的命令 \\{name}")

    def scripts(self, base, font) -> list:
        lower = upper = None
        sign = ""
        while self.peek() in ("_", "^"):
            mark = self.peek()
            self.at += 1
            script = self.argument(font)
            if mark == "^" and len(script) == 1 and script[0][0] == "text" and script[0][1] in SCRIPT_SIGNS:
                sign += SCRIPT_SIGNS[script[0][1]]
            elif mark == "_":
                lower = self.elements(script)
            else:
                upper = self.elements(script)
        result = [base]
        if lower is not None or upper is not None:
            parts = [_math("e", *self.elements([base]))]
            if lower is not None:
                parts.append(_math("sub", *lower))
            if upper is not None:
                parts.append(_math("sup", *upper))
            tag = "sSubSup" if lower is not None and upper is not None else "sSub" if lower is not None else "sSup"
            result = [("node", [_math(tag, *parts)], None, base[3])]
        if sign:
            result.append(("text", sign, "p", False))
        return result

    def elements(self, atoms) -> list:
        spaced = []
        for index, atom in enumerate(atoms):
            spaced.append(atom)
            following = atoms[index + 1] if index + 1 < len(atoms) else None
            if atom[3] and following and not (following[0] == "text" and following[1][:1] in "([|\u2009\u2005\u2003"):
                spaced.append(("text", "\u2009", "p", False))
        out, text, style = [], "", None
        for kind, payload, atom_style, _ in spaced + [("end", None, None, False)]:
            if kind == "text" and atom_style == style:
                text += payload
                continue
            if text:
                out.append(self.run(text, style))
            text, style = (payload, atom_style) if kind == "text" else ("", None)
            if kind == "node":
                out.extend(payload)
        return out

    def run(self, text: str, style: str):
        sty = _math("sty")
        sty.set(qn("m:val"), style)
        run = _math("r", _math("rPr", sty))
        if self.size:
            properties = OxmlElement("w:rPr")
            for tag in ("w:sz", "w:szCs"):
                size = OxmlElement(tag)
                size.set(qn("w:val"), str(round(self.size.pt * 2)))
                properties.append(size)
            run.append(properties)
        content = _math("t")
        content.text = text
        if text != text.strip():
            content.set(qn("xml:space"), "preserve")
        run.append(content)
        return run


def math_text(latex: str) -> str:
    """The text Word holds for a formula: the characters of its runs in order."""
    return "".join(node.text for node in _Latex(latex).omml().iter(qn("m:t")))


def text_of(element) -> str:
    """Paragraph text including the characters inside its equations."""
    return "".join(node.text or "" for node in element.iter(qn("w:t"), qn("m:t")))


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
    return TOKEN.sub("", MATH.sub(lambda match: math_text(match.group(1)), LINK.sub(r"\1", text)))


def add_runs(paragraph, text: str, bold: bool = False, size: Pt | None = None) -> None:
    for index, segment in enumerate(MATH.split(LINK.sub(r"\1", text))):
        if index % 2:
            paragraph._p.append(_Latex(segment, size).omml())
        else:
            bold = add_text_runs(paragraph, segment, bold, size)


def add_text_runs(paragraph, text: str, bold: bool, size: Pt | None) -> bool:
    """Add the runs of a formula-free fragment; return the bold state after it."""
    sub = sup = 0
    for piece in TOKEN.split(text):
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
    return bold


def add_image(document: Document, path: Path) -> None:
    with Image.open(path) as image:
        width, height = image.size
    width_in = min(TEXT_WIDTH_IN, MAX_IMAGE_HEIGHT_IN * width / height)
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.keep_with_next = True        # its caption
    paragraph.add_run().add_picture(str(path), width=Inches(width_in))


def add_table(document: Document, rows) -> None:
    table = document.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row_index, cells in enumerate(rows):
        table.rows[row_index]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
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
            paragraph.paragraph_format.keep_with_next = True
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
            if HEADING_LINE.fullmatch(payload):
                paragraph.paragraph_format.keep_with_next = True
            add_runs(paragraph, ("• " + payload) if kind == "bullet" else payload)
    document.save(str(TARGET))


def check() -> str:
    """Read the docx back and compare it with the md; return a one-line summary."""
    expected_paragraphs, expected_tables, images, formulas = [], [], 0, 0
    for kind, payload in blocks(SOURCE.read_text(encoding="utf-8")):
        if kind == "image":
            images += 1
            expected_paragraphs.append("")
            if payload[1]:
                expected_paragraphs.append(plain(payload[1]))
                formulas += len(MATH.findall(payload[1]))
        elif kind == "table":
            expected_tables.append([[plain(cell) for cell in row] for row in payload])
            formulas += sum(len(MATH.findall(cell)) for row in payload for cell in row)
        else:
            expected_paragraphs.append(("• " if kind == "bullet" else "") + plain(payload))
            formulas += len(MATH.findall(payload))
    document = Document(str(TARGET))
    paragraphs = [text_of(paragraph._p) for paragraph in document.paragraphs]
    tables = [[["\n".join(text_of(paragraph._p) for paragraph in cell.paragraphs) for cell in row.cells]
               for row in table.rows] for table in document.tables]
    assert paragraphs == expected_paragraphs, next(
        (f"段落不一致：{a!r} != {b!r}" for a, b in zip(paragraphs, expected_paragraphs) if a != b),
        f"段落数 {len(paragraphs)} != {len(expected_paragraphs)}")
    assert tables == expected_tables, "表格内容与 md 不一致"
    assert len(document.inline_shapes) == images, f"图片数 {len(document.inline_shapes)} != {images}"
    equations = len(document.element.body.findall(".//" + qn("m:oMath")))
    assert equations == formulas, f"公式数 {equations} != {formulas}"
    stored = sum(rel.reltype == RT.IMAGE for rel in document.part.rels.values())
    assert stored <= images, f"文件里存了 {stored} 幅图片，正文只用 {images} 幅"
    headings = [text for text in paragraphs if text.startswith(("实验一", "实验二", "实验三", "实验平台"))]
    return f"{len(paragraphs)} 段、{len(tables)} 个表、{images} 幅图、{equations} 个公式；标题：{headings}"


def main() -> int:
    build()
    print(TARGET.relative_to(ROOT), check())
    return 0


if __name__ == "__main__":
    sys.exit(main())
