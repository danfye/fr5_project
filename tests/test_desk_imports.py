"""fr5desk layering and imports: a module imports only fr5desk modules listed before it.

The order is the one in src/desk/fr5desk/__init__.py (UI spec §3.3); only fr5desk.shell may
import PySide6. The import check runs for the modules whose dependencies are installed.
"""

import ast
import importlib
import importlib.util
import sys
import unittest

from _support import REPO_ROOT

DESK = REPO_ROOT / "src" / "desk"
PACKAGE = DESK / "fr5desk"
ORDER = ["config", "words", "password", "station", "records", "history", "gating", "exercises", "motion", "sensing", "kinematics", "compare", "results",
         "kinematics_results", "calibration", "pushing", "dynamics", "statics", "statics_results", "dynamics_results", "experiments", "desk",
         "api_history", "api_statics", "api_dynamics", "api", "backend", "shell"]
NEEDS = {"desk": ["aiohttp"], "api_history": ["aiohttp"], "api_statics": ["aiohttp"], "api_dynamics": ["aiohttp"], "api": ["aiohttp"], "backend": ["aiohttp"], "shell": ["PySide6"]}

sys.path.insert(0, str(DESK))


def fr5desk_imports(path):
    """Top-level names of fr5desk modules (and third-party roots) a file imports."""
    internal, external = set(), set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module == "fr5desk":
                internal.update(alias.name for alias in node.names)
            elif node.module.startswith("fr5desk."):
                internal.add(node.module.split(".")[1])
            else:
                external.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("fr5desk."):
                    internal.add(alias.name.split(".")[1])
                else:
                    external.add(alias.name.split(".")[0])
    return internal, external


class DeskLayeringTest(unittest.TestCase):
    def test_every_module_is_in_the_order(self):
        modules = sorted(path.stem for path in PACKAGE.glob("*.py") if path.stem != "__init__")
        self.assertEqual(sorted(set(modules) - set(ORDER)), [])
        docstring = (PACKAGE / "__init__.py").read_text(encoding="utf-8")
        self.assertIn(" → ".join(name for name in ORDER if name != "shell"), " ".join(docstring.split()))

    def test_modules_import_only_earlier_modules(self):
        for path in PACKAGE.glob("*.py"):
            if path.stem == "__init__":
                continue
            internal, external = fr5desk_imports(path)
            position = ORDER.index(path.stem)
            with self.subTest(module=path.stem):
                later = sorted(name for name in internal if ORDER.index(name) >= position)
                self.assertEqual(later, [], f"{path.stem} imports later modules")
                if path.stem != "shell":
                    self.assertNotIn("PySide6", external)

    def test_modules_import(self):
        for name in ORDER:
            if not (PACKAGE / f"{name}.py").exists():
                continue
            missing = [dep for dep in NEEDS.get(name, []) if importlib.util.find_spec(dep) is None]
            with self.subTest(module=name):
                if missing:
                    self.skipTest(f"needs {', '.join(missing)}")
                importlib.import_module(f"fr5desk.{name}")


if __name__ == "__main__":
    unittest.main()
