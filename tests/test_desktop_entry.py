"""The icon of the desktop software: the install script, the entry it writes and the start script behind it."""

import configparser
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "scripts" / "install_desktop_entry.sh"
START = ROOT / "scripts" / "start_desk.sh"


def has_desktop_modules():
    code = "import PySide6.QtWebEngineWidgets, aiohttp, tomli_w, akai_fr_xmlrpc, fr5lab"
    return subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


class DesktopEntryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "用户 a"          # a home folder may hold spaces and Chinese
        (self.home / "Desktop").mkdir(parents=True)
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith(("XDG_", "FR5", "QT_")) and key not in ("DISPLAY", "WAYLAND_DISPLAY")}
        self.env["HOME"] = str(self.home)
        self.menu = self.home / ".local/share/applications"
        self.settings = self.home / ".config/fr5/fr5-desk.env"

    def run_script(self, script, *args, **env):
        return subprocess.run([str(script), *args], env={**self.env, **env}, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=60)

    def entry(self, path):
        parser = configparser.RawConfigParser()
        parser.optionxform = str
        parser.read(path, encoding="utf-8")
        return dict(parser["Desktop Entry"])

    def test_install_and_remove(self):
        if not has_desktop_modules():
            self.skipTest("this interpreter lacks the modules of the desktop software")
        done = self.run_script(INSTALL, "--demo", "--python", sys.executable)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), f"FR5_PYTHON={sys.executable}\n")
        for name, arguments in (("fr5-desk", ""), ("fr5-desk-demo", " --demo")):
            entry = self.entry(self.menu / f"{name}.desktop")
            self.assertEqual(entry["Exec"], f'"{START}"{arguments}')
            self.assertTrue(Path(entry["Icon"]).is_file())
            self.assertEqual(entry["Terminal"], "false")
            self.assertEqual(entry["StartupWMClass"], name)
            self.assertNotIn("@", "".join(entry.values()))
            on_desktop = self.home / "Desktop" / f"{name}.desktop"
            self.assertEqual(self.entry(on_desktop), entry)
            self.assertTrue(os.access(on_desktop, os.X_OK))
        self.assertIn('name = "fr5-desk-demo" if config.demo() else "fr5-desk"',
                      (ROOT / "src/desk/fr5desk/shell.py").read_text(encoding="utf-8"))

        # A second run needs no interpreter; removing takes away what was installed and nothing else.
        self.assertEqual(self.run_script(INSTALL).returncode, 0)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), f"FR5_PYTHON={sys.executable}\n")
        station = self.settings.with_name("station.toml")
        station.write_text("x", encoding="utf-8")
        other = self.home / "Desktop" / "报告.txt"
        other.write_text("x", encoding="utf-8")
        self.assertEqual(self.run_script(INSTALL, "--remove").returncode, 0)
        self.assertEqual([path for path in self.home.rglob("fr5-desk*")], [])
        self.assertTrue(station.is_file() and other.is_file())

    def test_an_interpreter_without_the_modules_is_refused(self):
        poor = self.home / "python"
        poor.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        poor.chmod(0o755)
        self.assertNotEqual(self.run_script(INSTALL, "--python", str(poor)).returncode, 0)
        self.assertFalse(self.settings.exists() or self.menu.exists())

    def test_start_reads_the_interpreter_of_the_install(self):
        """Without FR5_PYTHON the script runs the installed interpreter, and says so when it cannot."""
        self.settings.parent.mkdir(parents=True)
        self.settings.write_text("FR5_PYTHON=/nowhere/python\n", encoding="utf-8")
        done = self.run_script(START)
        self.assertEqual(done.returncode, 1)
        self.assertIn("/nowhere/python", done.stderr)
        stub = self.home / "python"
        stub.write_text('#!/bin/sh\n[ "$1" = "-c" ] || echo "$QT_QPA_PLATFORM $*"\n', encoding="utf-8")
        stub.chmod(0o755)
        for arguments, expected in ((["--size", "10x10"], "src/desk/app.py --size 10x10"),
                                    (["--demo", "--size", "10x10"], "tests/desk_demo.py --size 10x10")):
            done = self.run_script(START, *arguments, FR5_PYTHON=str(stub))
            self.assertEqual(done.stdout.strip(), f"xcb {ROOT}/{expected}", done.stderr)


if __name__ == "__main__":
    unittest.main()
