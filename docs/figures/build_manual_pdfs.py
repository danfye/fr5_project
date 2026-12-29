"""Typeset the three student manuals (docs/experiments/实验手册/*.pdf) from the Markdown beside them.

Run from the repository root after editing a manual or its figures, together with build_manuals.py:

    python3 docs/figures/build_manual_pdfs.py

The md is read by build_manuals.blocks, so the PDF and the docx hold the same text; here it is
turned into LaTeX and set by tectonic (a single program; the first run downloads the packages).
Fonts: Times New Roman, Noto Serif CJK SC and Noto Sans CJK SC from the system, STIX Two Math from
the packages. Each PDF keeps the fingerprint of the md and the figures it was made from, and is
read back: every piece of text must be there and nothing may stick out of the text area.
"""

from __future__ import annotations

import datetime
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_formal_docx import MATH, ROOT, TOKEN  # noqa: E402
from build_manuals import CAPTION, CITED, CONTINUES, blocks, check_numbers, image_widths, sources  # noqa: E402

EMU_PER_CM = 360000
FINGERPRINT = "SourceSHA256"
LONG_TABLE = 24                     # tables with more rows may go over a page break
ITEM = re.compile(r"^(\d+)(\. |．|）)(.*)$")
BLANK = re.compile("＿+")
SPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "%": r"\%", "&": r"\&", "#": r"\#", "_": r"\_", "$": r"\$",
           "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}

PREAMBLE = r"""
\documentclass[a4paper,zihao=5,fontset=none]{ctexart}
\usepackage[top=2.7cm,bottom=2.5cm,left=3.0cm,right=3.0cm,headheight=14pt,headsep=14pt,footskip=28pt]{geometry}
\usepackage{amsmath,graphicx,xcolor}
\usepackage[export]{adjustbox}
\usepackage{fancyhdr,tabularray,placeins,needspace}
\usepackage[mathbf=sym]{unicode-math}
\setmainfont{Times New Roman}
\setmathfont{STIXTwoMath-Regular.otf}
\setCJKmainfont[BoldFont={Noto Serif CJK SC Bold}]{Noto Serif CJK SC}
\setCJKsansfont[BoldFont={Noto Sans CJK SC Bold}]{Noto Sans CJK SC Medium}
\renewcommand{\boldsymbol}[1]{\symbfit{#1}}
\usepackage[hidelinks,bookmarksopen,pdfpagemode=UseOutlines,pdfstartview=FitH]{hyperref}

\linespread{1.42}\selectfont
\setlength{\parskip}{0pt}
\setcounter{secnumdepth}{0}
\allowdisplaybreaks
\widowpenalty=10000 \clubpenalty=10000 \emergencystretch=3em
\definecolor{rule}{gray}{0.62}
\definecolor{head}{gray}{0.945}
\ctexset{
  section={format=\sffamily\zihao{-4}, beforeskip=17pt plus 3pt minus 2pt, afterskip=7pt},
  subsection={format=\sffamily\zihao{5}, beforeskip=10pt plus 2pt minus 1pt, afterskip=4pt}}
\xeCJKsetup{CJKglue={\hskip 0pt plus 0.12em}}
\AtBeginDocument{%
  \thickmuskip=5mu plus 1mu \medmuskip=4mu plus 1mu minus 2mu
  \abovedisplayskip=7pt plus 2pt minus 2pt \belowdisplayskip=7pt plus 2pt minus 2pt
  \abovedisplayshortskip=5pt plus 2pt minus 1pt \belowdisplayshortskip=7pt plus 2pt minus 2pt}

\pagestyle{fancy}\fancyhf{}
\renewcommand{\headrulewidth}{0.4pt}
\fancyfoot[C]{\zihao{-5}\thepage}

\newcommand{\chaptertitle}[1]{\begin{center}\sffamily\zihao{3}#1\end{center}}
\newcommand{\experimenttitle}[1]{\begin{center}\sffamily\zihao{4}#1\end{center}\vspace{2pt}}
\newcommand{\items}[2]{\par\noindent\hangindent=2em\hangafter=1\makebox[2em][l]{#1}#2\par}
\newcommand{\blank}[1]{\rule[-2.5pt]{#1em}{0.4pt}}
\newcommand{\anchor}[1]{\raisebox{14pt}[0pt][0pt]{\hypertarget{#1}{}}}
\newcommand{\figurecaption}[1]{\par\vspace{5pt}{\zihao{-5}#1\par}}

\setcounter{topnumber}{3}\setcounter{bottomnumber}{2}\setcounter{totalnumber}{4}
\renewcommand{\topfraction}{0.9}\renewcommand{\bottomfraction}{0.75}
\renewcommand{\textfraction}{0.08}\renewcommand{\floatpagefraction}{0.75}
\setlength{\textfloatsep}{14pt plus 3pt minus 3pt}
\setlength{\intextsep}{11pt plus 3pt minus 2pt}
\setlength{\floatsep}{12pt plus 2pt minus 2pt}

\SetTblrInner{rowsep=1.5pt,colsep=3pt}
\DefTblrTemplate{caption-tag}{default}{}
\DefTblrTemplate{caption-sep}{default}{}
\DefTblrTemplate{conthead-text}{default}{（续）}
\DefTblrTemplate{contfoot-text}{default}{}
\DefTblrTemplate{caption}{default}{\centering\zihao{-5}\InsertTblrText{caption}\par}
\DefTblrTemplate{capcont}{default}{\centering\zihao{-5}\InsertTblrText{caption}（续）\par}
"""


def fingerprint(source: Path) -> str:
    """SHA-256 of the md and of the pictures it shows."""
    markdown = source.read_text(encoding="utf-8")
    digest = hashlib.sha256(markdown.encode("utf-8"))
    for kind, payload in blocks(markdown):
        if kind == "images":
            for path, _ in payload:
                digest.update((source.parent / path).read_bytes())
    return digest.hexdigest()


# --- md to LaTeX -----------------------------------------------------------------------------------


def escape(text: str) -> str:
    text = "".join(SPECIAL.get(char, char) for char in text)
    return BLANK.sub(lambda match: rf"\blank{{{len(match.group())}}}", text)


def link(match) -> str:
    """A cited figure, table or equation, as a link to it."""
    letter, number, equation = match.groups()
    if equation:
        return rf"\hyperlink{{式{equation}}}{{（{equation}）}}"
    return rf"\hyperlink{{{letter}{number}}}{{{letter} {number}}}"


def tex(text: str, links: bool = True) -> str:
    """An md fragment as LaTeX."""
    out, bold = [], False
    marks = {"<sub>": r"\textsubscript{", "</sub>": "}", "<sup>": r"\textsuperscript{", "</sup>": "}", "`": ""}
    for index, segment in enumerate(MATH.split(text)):
        if index % 2:
            out.append(f"${segment}$")
            continue
        for piece in TOKEN.split(segment):
            if piece == "**":
                out.append("}" if bold else r"\textbf{")
                bold = not bold
            elif piece in marks:
                out.append(marks[piece])
            else:
                piece = escape(piece)
                out.append(CITED.sub(link, piece) if links else piece)
    return "".join(out)


def heading(text: str) -> str:
    """A chapter or experiment title: its number stands apart from the words."""
    number, words = text.split(" ", 1)
    return rf"{escape(number)}\hspace{{0.7em}}{escape(words)}"


def caption_tex(text: str) -> str:
    letter, number = CAPTION.match(text).groups()
    label, rest = text.split("** ", 1)
    return rf"\anchor{{{letter}{number}}}\textbf{{{label[2:]}}}\quad {tex(rest)}"


def images_tex(folder: Path, images, caption: str) -> str:
    widths = image_widths([(folder / path, width) for path, width in images])
    pictures = [rf"\includegraphics[width={width / EMU_PER_CM:.2f}cm,valign=c]{{{(folder / path).resolve().as_posix()}}}"
                for (path, _), width in zip(images, widths)]
    return "\n".join([r"\begin{figure}[!htb]\centering", r"\hspace{0.6cm}".join(pictures),
                      rf"\figurecaption{{{caption_tex(caption)}}}", r"\end{figure}"])


def spans(rows: List[List[str]], column: int, groups) -> List[range]:
    """The runs of equal, non-empty cells of a column inside the given groups of rows."""
    out = []
    for group in groups:
        start = group.start
        for row in range(group.start + 1, group.stop + 1):
            if row == group.stop or rows[row][column] != rows[start][column] or not rows[start][column]:
                if row - start > 1:
                    out.append(range(start, row))
                start = row
    return out


def table_tex(rule: List[str], rows: List[List[str]], caption: str) -> str:
    """A table with room to write; equal cells below each other in the first columns become one."""
    shares = [column.count("-") for column in rule]
    columns = "".join(f"X[{share},{'c' if column.endswith(':') else 'l'},m]" for share, column in zip(shares, rule))
    first = spans(rows, 0, [range(1, len(rows))])
    merged = [(group, 0) for group in first] + [(group, 1) for group in spans(rows, 1, first)]
    cells = [[tex(cell) for cell in row] for row in rows]
    options = [rf"cell{{{group.start + 1}}}{{{column + 1}}}={{r={len(group)}}}{{c}}" for group, column in merged]
    for group, column in merged:
        for row in group[1:]:
            cells[row][column] = ""
    together = {row for group in first for row in group[:-1]}
    body = "\n".join(" & ".join(row) + (r" \\*" if index in together or index == 0 else r" \\")
                     for index, row in enumerate(cells))
    long = len(rows) > LONG_TABLE
    kind = "longtblr" if long else "talltblr"
    outer = f"caption={{{caption}}},entry=none,label=none," if caption else ""
    inner = ",\n".join([
        rf"width=\linewidth,colspec={{{columns}}},rows={{ht=20pt,font=\zihao{{-5}}\linespread{{1.15}}\selectfont}}",
        "hlines={0.35pt,rule}",
        *[rf"vline{{{index + 2}}}={{0.35pt,rule}}" for index in range(len(rule) - 1)],
        "hline{1,Z}={0.9pt,black},hline{2}={0.5pt,black}",
        r"row{1}={bg=head,c}", "rowhead=1" if long else "", *options]).replace(",\n,", ",")
    table = "\n".join([rf"\begin{{{kind}}}[{outer}presep=0pt,postsep=0pt]{{{inner}}}", body, rf"\end{{{kind}}}"])
    if long:
        return "\n".join([r"\par\vspace{10pt}\needspace{6\baselineskip}", table, r"\par\vspace{10pt}"])
    return "\n".join([r"\par\addvspace{10pt}\noindent" + table, r"\par\addvspace{10pt}"])


def document_tex(source: Path) -> str:
    content = blocks(source.read_text(encoding="utf-8"))
    titles = {kind: payload for kind, payload in content if kind in ("chapter", "title")}
    out = [PREAMBLE, rf"\hypersetup{{pdftitle={{{escape(titles['title'])}}}}}",
           rf"\fancyhead[L]{{\zihao{{-5}}{heading(titles['chapter'])}}}\fancyhead[R]{{\zihao{{-5}}{heading(titles['title'])}}}",
           r"\begin{document}",
           rf"\special{{pdf:docinfo << /{FINGERPRINT} ({fingerprint(source)}) >>}}", r"\thispagestyle{plain}"]
    previous, waiting = None, ""
    for index, (kind, payload) in enumerate(content):
        follows = content[index + 1] if index + 1 < len(content) else (None, None)
        if kind == "chapter":
            out.append(rf"\chaptertitle{{{heading(payload)}}}")
        elif kind == "title":
            out.append(rf"\experimenttitle{{{heading(payload)}}}")
        elif kind in ("section", "subsection"):
            if kind == "section":           # the record sheets start on a page of their own
                out.append(r"\clearpage" if "数据记录" in payload else r"\FloatBarrier")
            out.append(rf"\{kind}{{{tex(payload)}}}")
        elif kind == "equation":
            latex, tag = payload
            number = rf"\tag*{{\hypertarget{{式{tag}}}{{}}（{tag}）}}" if tag else r"\notag"
            lines = [] if previous != "equation" else [out.pop().removesuffix(r"\end{gather*}") + r"\\"]
            if not lines:           # the equation belongs to the paragraph before it
                lines = [out.pop().removesuffix(r"\par"), r"\begin{gather*}"]
            out.append("\n".join([*lines, latex + number + r"\end{gather*}"]))
        elif kind == "images":
            assert follows[0] == "caption", f"{source.name}：图片没有图题 {payload}"
            out.append(images_tex(source.parent, payload, follows[1]))
        elif kind == "caption":
            waiting = "" if previous == "images" else caption_tex(payload)
        elif kind == "table":
            out.append(table_tex(*payload, waiting))
            waiting = ""
        elif ITEM.match(payload):
            number, mark, rest = ITEM.match(payload).groups()
            out.append(rf"\items{{{number}{mark.strip()}}}{{{tex(rest)}}}")
        elif previous == "equation" and payload.startswith(CONTINUES):
            out.append(rf"\noindent {tex(payload)}\par")
        else:
            out.append(tex(payload) + r"\par")
        previous = kind
    out.append(r"\end{document}")
    return "\n\n".join(out) + "\n"


# --- setting and checks ------------------------------------------------------------------------------


def build(source: Path) -> Path:
    midnight = datetime.datetime.combine(datetime.date.today(), datetime.time(), datetime.timezone.utc)
    environment = {**os.environ, "SOURCE_DATE_EPOCH": str(int(midnight.timestamp()))}
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "manual.tex"
        page.write_text(document_tex(source), encoding="utf-8")
        done = subprocess.run(["tectonic", "--keep-logs", str(page)], env=environment, capture_output=True, text=True)
        if done.returncode:
            shutil.copy(page, Path(tempfile.gettempdir()) / "manual_failed.tex")
            errors = [line for line in done.stderr.splitlines() if "absolute path" not in line]
            raise RuntimeError(f"{source.name} 排版失败：\n" + "\n".join(errors[-15:]))
        log = page.with_suffix(".log").read_text(encoding="utf-8", errors="replace")
        wide = [line for line in log.splitlines() if (m := re.match(r"Overfull \\hbox \(([\d.]+)pt", line)) and float(m.group(1)) > 1]
        missing = sorted(set(re.findall(r"Missing character: .*", log)))
        assert not wide, f"{source.name}：有内容超出版心 {wide}"
        assert not missing, f"{source.name}：字体缺字 {missing}"
        target = source.with_suffix(".pdf")
        shutil.copyfile(page.with_suffix(".pdf"), target)
    return target


def built_from(target: Path) -> str:
    """The fingerprint stored in a PDF."""
    listing = subprocess.run(["pdfinfo", "-custom", str(target)], check=True, capture_output=True, text=True).stdout
    match = re.search(rf"{FINGERPRINT}:\s+(\w+)", listing)
    return match.group(1) if match else ""


def check(source: Path) -> str:
    """The PDF is made from the present md and figures and holds all of its text; return a summary."""
    check_numbers(source)
    target = source.with_suffix(".pdf")
    assert built_from(target) == fingerprint(source), f"{target.name} 不是由现在的 md 和图片生成的"
    raw = subprocess.run(["pdftotext", "-raw", "-nopgbrk", "-x", "0", "-y", "62", "-W", "596", "-H", "715", str(target), "-"],
                         check=True, capture_output=True, text=True).stdout
    found, gaps = re.sub(r"\s", "", raw), 0
    for kind, payload in blocks(source.read_text(encoding="utf-8")):
        texts = [cell for row in payload[1] for cell in row] if kind == "table" else [payload] if isinstance(payload, str) else []
        for text in texts:
            for piece in MATH.split(text)[::2]:
                for part in BLANK.split(TOKEN.sub("", piece)):
                    part = re.sub(r"\s", "", part)
                    lost = [part[at:at + 8] for at in range(0, len(part), 8) if part[at:at + 8] not in found]
                    assert len(lost) <= 1, f"{target.name} 缺少：{lost}"
                    gaps += len(lost)
    listing = subprocess.run(["pdfinfo", str(target)], check=True, capture_output=True, text=True).stdout
    assert not re.search(r"^Author:\s*\S", listing, re.M), f"{target.name}：文件属性里有姓名"
    pages = int(re.search(r"Pages:\s+(\d+)", listing).group(1))
    assert gaps <= pages, f"{target.name} 有 {gaps} 处文字对不上"        # a figure may stand inside a paragraph
    return f"{pages} 页"


def main() -> int:
    with ThreadPoolExecutor() as pool:
        for source, target in zip(sources(), pool.map(build, sources())):
            print(target.relative_to(ROOT), check(source))
    return 0


if __name__ == "__main__":
    sys.exit(main())
