"""The three student manuals: docx equals md, numbering, and numbers that agree with fr5lab."""

import importlib.util
import math
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "docs" / "figures"
sys.path.insert(0, str(ROOT / "src"))

from fr5lab.experiments.dynamics import hand, wedge  # noqa: E402
from fr5lab.experiments.dynamics.presets import CASES  # noqa: E402
from fr5lab.experiments.dynamics.theory import solve as solve_theory  # noqa: E402
from fr5lab.model import ZERO_CENTERS_MM  # noqa: E402

MATH_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
G = 9.80


def number(text):
    """The number in a table cell: "**14.48**", "$15^\\circ$", "−0.196"."""
    return float(re.search(r"-?\d+(?:\.\d+)?", text.replace("−", "-")).group())


class ManualTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if importlib.util.find_spec("docx") is None:
            raise unittest.SkipTest("python-docx not installed")
        spec = importlib.util.spec_from_file_location("build_manuals", FIGURES / "build_manuals.py")
        cls.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.builder)
        cls.texts = {source.stem: source.read_text(encoding="utf-8") for source in cls.builder.sources()}

    def table(self, manual, name):
        """The body rows of the table under the caption ``name``."""
        blocks = self.builder.blocks(self.texts[manual])
        at = next(index for index, (kind, payload) in enumerate(blocks) if kind == "caption" and payload.startswith(f"**{name}**"))
        return blocks[at + 1].payload[1][1:]

    # --- the documents -----------------------------------------------------------------------

    def test_docx_matches_md(self):
        """Every docx is rebuilt whenever its md changes; numbers of figures, tables and equations are in order."""
        self.assertEqual(sorted(self.texts), ["实验一_静力学", "实验三_动力学", "实验二_运动学"])
        for source in self.builder.sources():
            with self.subTest(source.stem):
                self.builder.check(source)

    def test_pdf_matches_md(self):
        """Every PDF is rebuilt whenever its md or a figure changes and holds all of the text."""
        if not (shutil.which("pdfinfo") and shutil.which("pdftotext")):
            self.skipTest("poppler not installed")
        spec = importlib.util.spec_from_file_location("build_manual_pdfs", FIGURES / "build_manual_pdfs.py")
        pdfs = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pdfs)
        for source in self.builder.sources():
            with self.subTest(source.stem):
                pdfs.check(source)

    def test_sections_are_those_of_the_handout(self):
        wanted = ["一、实验目的", "二、仪器、设备及装置", "三、实验原理与方法", "四、实验内容与步骤", "五、实验数据记录与结果",
                  "六、实验报告", "七、思考题"]
        for name, text in self.texts.items():
            with self.subTest(name):
                self.assertEqual(re.findall(r"^### (.*)$", text, flags=re.M), wanted)

    def test_numbering_mistakes_are_found(self):
        good = ("见图 1.1-1、表 1.1-1 和式（1.1-1）。\n\n$$ a=b \\tag{1.1-1} $$\n\n![x](x.png)\n\n**图 1.1-1** 图\n\n"
                "**表 1.1-1** 表\n\n| a |\n| --- |\n| 1 |\n")
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "m.md"
            source.write_text(good, encoding="utf-8")
            self.builder.check_numbers(source)
            for old, new in (("和式（1.1-1）", "和式（1.1-2）"), ("见图 1.1-1、", "见"), ("**表 1.1-1**", "**表 1.1-2**"),
                             ("\\tag{1.1-1} $$\n", "\\tag{1.1-1} $$\n\n$$ c \\tag{1.1-1} $$\n")):
                source.write_text(good.replace(old, new), encoding="utf-8")
                with self.subTest(new), self.assertRaises(AssertionError):
                    self.builder.check_numbers(source)

    def test_symbols_are_those_of_the_textbook(self):
        """Vectors with an arrow, column matrices in bold italic between round brackets (docs/experiments/教材符号对照.md)."""
        outline = (ROOT / "机械臂理论力学实验.md").read_text(encoding="utf-8")
        for name, text in {**self.texts, "总纲": outline}.items():
            with self.subTest(name):
                self.assertNotRegex(text, r"\\mathbf|bmatrix|\\overrightarrow|位置矢量|运动副|转动副")
                self.assertIn(r"\vec ", text)

    def test_unknown_markdown_is_refused(self):
        for line in ("- 列表", "> 引用", "| a | b |\n| --- |", "![a](a.png) 文字"):
            with self.subTest(line), self.assertRaises(ValueError):
                self.builder.blocks(line)

    # --- displayed equations -----------------------------------------------------------------

    def omml(self, latex):
        return self.builder._Latex(latex, display=True).omml()

    def test_bars_and_single_signs(self):
        """|v| is a pair of brackets and the sign of e⁺ or F* plain text; LibreOffice shows ¿ for them otherwise."""
        bars = self.omml(r"h=|\vec k\times\vec\rho|+\left|a\right|").findall(f"{MATH_NS}d")
        self.assertEqual([[mark.get(f"{MATH_NS}val") for mark in pair.find(f"{MATH_NS}dPr")] for pair in bars], [["|", "|"]] * 2)
        for latex in (r"\vec e^{\,+}", r"\vec F^{\,*}", "F^{*}", "e^{-}"):
            with self.subTest(latex):
                sign = self.omml(latex).find(f".//{MATH_NS}sup/{MATH_NS}r")
                self.assertIsNotNone(sign.find(f"{MATH_NS}rPr/{MATH_NS}nor"))

    def test_operand_of_a_sum_keeps_its_brackets(self):
        operand = self.omml(r"\sum_{i=1}^{n}(\vec r_i-\vec r_O)\times\vec F_i+a").find(f"{MATH_NS}nary/{MATH_NS}e")
        text = "".join(run.text for run in operand.iter(f"{MATH_NS}t"))
        self.assertEqual(text, "(ri−rO)×Fi")

    def test_display_constructions(self):
        for latex, tag in ((r"\min_\beta\frac{a}{b}", "limLow"), (r"\begin{pmatrix} a \\ b \end{pmatrix}", "m"),
                           (r"\vec F^{\,\mathrm{n}}", "acc"),
                           (r"\left(\frac{a}{b}\right)", "d"), (r"\sqrt{a}", "rad"), (r"\int_0^sH\,\mathrm{d}s", "nary")):
            with self.subTest(latex):
                self.assertIsNotNone(self.omml(latex).find(f".//{MATH_NS}{tag}"))

    # --- experiment 1 ------------------------------------------------------------------------

    def test_statics_example(self):
        """Two weights: principal vector and moment, the point of the resultant, another centre."""
        points, weights = np.array([[0.040, 0.020, 0], [-0.040, -0.020, 0]]), np.array([0.5, 1.0]) * G
        forces = np.array([[0, 0, w] for w in weights])
        total, moment = forces.sum(axis=0), np.cross(points, forces).sum(axis=0)
        centre = np.array([0.060, 0.060, 0])
        moved = np.cross(points - centre, forces).sum(axis=0)
        np.testing.assert_allclose(moved, moment + np.cross(-centre, total), atol=1e-12)
        text = self.texts["实验一_静力学"]
        for value in (f"={total[2]:.2f}\\,", f"={moment[0]:.3f}\\,", f"={moment[1]:.3f}\\,", f"={moved[0]:.3f}\\,", f"={moved[1]:.3f}\\,",
                      f"$x_C={-1000 * moment[1] / total[2]:.1f}$ mm", f"$y_C={1000 * moment[0] / total[2]:.1f}$ mm"):
            self.assertIn(value, text)

    # --- experiment 2 ------------------------------------------------------------------------

    def test_position_vectors_are_those_of_the_model(self):
        text = self.texts["实验二_运动学"]
        for joint in (1, 2):                # J2 to J3, J3 to J4
            vector = np.asarray(ZERO_CENTERS_MM[joint + 1], dtype=float) - np.asarray(ZERO_CENTERS_MM[joint], dtype=float)
            self.assertIn("$(" + ",\\,".join(f"{value:.0f}" for value in vector) + ")$ mm", text)

    # --- experiment 3 ------------------------------------------------------------------------

    def test_wedge_trials(self):
        case = CASES["d50_a90_v30"]
        friction = wedge.davis_friction_deg(case.sand.friction_deg)
        unit = case.sand.unit_weight * case.depth ** 2 * case.plate.width
        cot = lambda degrees: 1 / math.tan(math.radians(degrees))  # noqa: E731
        for row in self.table("实验三_动力学", "表 4.4-2"):
            beta, *values = map(number, row)
            below = cot(case.rake_deg + case.sand.wall_friction_deg) + cot(beta + friction)
            flat = cot(case.rake_deg) + cot(beta)
            wanted = (cot(beta), below, unit * flat / 2 / below, unit * (flat / 2 + hand.STROKE_M / case.depth) / below)
            with self.subTest(beta=beta):
                np.testing.assert_allclose(values, wanted, atol=0.0051)

    def test_factors(self):
        rows = self.table("实验三_动力学", "表 4.4-1")
        self.assertEqual(len(rows), 4)
        for row in rows:
            depth, rake, curvature, width = map(number, row)
            with self.subTest(depth=depth, rake=rake):
                self.assertEqual(hand.table_factors(CASES[f"d{depth:.0f}_a{rake:.0f}_v30"]), (curvature, width))

    def test_push_example(self):
        result, text = hand.solve(CASES["d50_a90_v30"]), self.texts["实验三_动力学"]
        case, friction = CASES["d50_a90_v30"], result.friction_deg
        middle, end = (wedge.plane_push(case, friction, stroke) for stroke in (0.050, 0.100))
        for force, beta in (middle, end):
            self.assertIn(f"{force:.2f} N（$\\beta\\approx{math.degrees(beta):.0f}^\\circ$）", text)
        for value in (f"$\\varphi_r={result.friction_deg:.1f}^\\circ$", f"$H_0={result.flat:.2f}$ N", f"$H_1={result.loaded:.2f}$ N",
                      f"={result.horizontal:.2f}\\,\\mathrm{{N}}", f"={result.vertical:.2f}\\,\\mathrm{{N}}",
                      f"={result.moment:.2f}\\,\\mathrm{{N\\cdot m}}", "、".join(f"{force:.2f} N" for force in result.work_forces),
                      f"$H(0)=kRH_0={result.work_forces[0]:.2f}$ N", f"$W={result.work:.2f}$ J"):
            with self.subTest(value):
                self.assertIn(value, text)
        # The manual takes the whole degree of the trials for beta; the height differs by 0.1 mm.
        height = (50 + 40 * math.tan(math.radians(15))) / 3
        self.assertIn(f"={height:.1f}\\,\\mathrm{{mm}}", text)
        self.assertAlmostEqual(height, 1000 * result.point_height, delta=0.2)

    def test_plate_mass_and_inertia(self):
        case, text = CASES["d50_a90_v30"], self.texts["实验三_动力学"]
        self.assertIn(f"质量约 {case.plate.mass:.2f} kg", text)
        largest = case.plate.mass * math.pi * case.speed / (2 * case.ramp_s)       # as the manual writes it
        self.assertAlmostEqual(largest, solve_theory(case).inertia_force, places=9)
        self.assertIn(f"$ma_{{\\mathrm{{m}}}}$ 约 {largest:.2f} N", text)
        self.assertIn(f"$t_0={case.ramp_s:g}$ s", text)


if __name__ == "__main__":
    unittest.main()
