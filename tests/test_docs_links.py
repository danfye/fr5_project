"""Docs stay consistent: relative links resolve, and the formal docx matches its Markdown source."""

import importlib.util
import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"!?\[[^\]]*\]\((<[^>]+>|[^)\s]+)(?:\s+\"[^\"]*\")?\)")


def ignored(path):
    """Links into git-ignored local-only material (the course mirror) are allowed."""
    result = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(path)])
    return result.returncode == 0


def tracked_markdown():
    try:
        output = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "*.md"],
            check=True, capture_output=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [ROOT / name for name in output.decode("utf-8").split("\0") if name]


class MarkdownLinkTest(unittest.TestCase):
    def test_relative_links_resolve(self):
        files = tracked_markdown()
        if files is None:
            self.skipTest("not a git checkout")
        broken = []
        for path in files:
            if not path.exists():
                continue
            text = path.read_text(encoding="utf-8")
            text = re.sub(r"```.*?```", "", text, flags=re.S)
            for target in LINK.findall(text):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                    continue
                file_part = unquote(target.strip("<>").split("#", 1)[0])
                resolved = path.parent / file_part
                if file_part and not resolved.exists() and not ignored(resolved):
                    broken.append(f"{path.relative_to(ROOT)} -> {target}")
        self.assertEqual(broken, [], "broken links:\n" + "\n".join(broken))


class FormalDocxTest(unittest.TestCase):
    def setUp(self):
        if importlib.util.find_spec("docx") is None:
            self.skipTest("python-docx not installed")
        spec = importlib.util.spec_from_file_location("build_formal_docx", ROOT / "docs" / "figures" / "build_formal_docx.py")
        self.builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.builder)

    def test_docx_matches_outline(self):
        """机械臂理论力学实验.docx is rebuilt whenever the md changes (docs/figures/build_formal_docx.py)."""
        self.builder.check()

    def test_latex_becomes_word_equations(self):
        """Inline LaTeX turns into OMML: scripts, fonts, degree and prime signs, minus, operator spacing."""
        builder = self.builder
        self.assertEqual(builder.math_text(r"\mathbf{M}_{O^\prime}=\mathbf{M}_{O_s}+\overrightarrow{O^\prime O_s}\times\mathbf{F}_R"),
                         "MO′=MOs+O′Os×FR")
        self.assertEqual(builder.math_text(r"K_p=\tan^2(45^\circ+\varphi/2)"), "Kp=tan2(45°+φ/2)")
        self.assertEqual(builder.math_text(r"x_C=-M_y/F_z"), "xC=\u2212My/Fz")
        self.assertEqual(builder.math_text(r"\cot\alpha"), "cot\u2009α")
        omml = builder._Latex(r"\mathbf{F}_R\,\mathrm{N}\,\boldsymbol{\omega}\,\frac{a}{b}\,\dot{q}").omml()
        m = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
        styles = [(run.find(f"{m}t").text, run.find(f"{m}rPr/{m}sty").get(f"{m}val")) for run in omml.iter(f"{m}r")]
        self.assertIn(("F", "b"), styles)
        self.assertIn(("R", "i"), styles)
        self.assertIn(("N", "p"), styles)
        self.assertIn(("ω", "bi"), styles)
        self.assertEqual(len(omml.findall(f".//{m}f")), 1)
        self.assertEqual(omml.find(f".//{m}acc/{m}accPr/{m}chr").get(f"{m}val"), "\u0307")
        for broken in (r"\unknown", "{a", "a}", "_i", r"\frac{a}"):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                builder.math_text(broken)


if __name__ == "__main__":
    unittest.main()
