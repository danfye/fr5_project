"""A synchronous wrapper around one QWebEngineView, for the frontend test and the screenshot tool.

The page is enlarged with the window the way the shell does it (``page_zoom``).

``Page`` loads the desk page, waits for ``window.fr5desk.ready`` (contract §10), evaluates
JavaScript, presses and releases elements with real mouse events (so the page's pointer
capture works) and saves screenshots. All calls block while running a local Qt event loop;
create the QApplication first (``app()``), with QT_QPA_PLATFORM=offscreen when headless.
"""

import json
import os
import sys
import time

from _support import REPO_ROOT
from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer, QUrl
from PySide6.QtTest import QTest
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(REPO_ROOT / "src" / "desk"))

_APP = None


def app() -> QApplication:
    global _APP
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--ignore-gpu-blocklist" not in flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (flags + " --ignore-gpu-blocklist").strip()
    _APP = QApplication.instance() or QApplication([])
    return _APP


def pump(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


class _WebPage(QWebEnginePage):
    """Keeps the errors the page writes to its console."""

    def __init__(self, profile, parent):
        super().__init__(profile, parent)
        self.errors = []

    def javaScriptConsoleMessage(self, level, message, line, source) -> None:
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            self.errors.append(f"{source.rsplit('/', 1)[-1]}:{line} {message}")


class Page:
    def __init__(self, width: int = 1920, height: int = 1080):
        app()
        self.profile = QWebEngineProfile()
        self.view = QWebEngineView()
        self.view.setPage(_WebPage(self.profile, self.view))
        self._size(width, height)
        self.view.show()

    def _size(self, width: int, height: int) -> None:
        from fr5desk.shell import page_zoom

        self.view.resize(width, height)
        self.view.setZoomFactor(page_zoom(width, height))

    def resize(self, width: int, height: int) -> None:
        self._size(width, height)
        pump(1.0)

    def load(self, url: str, timeout_s: float = 60.0) -> None:
        self.view.setUrl(QUrl(url))
        self.wait("!!(window.fr5desk && window.fr5desk.ready)", timeout_s)

    @property
    def errors(self) -> list:
        return self.view.page().errors

    def unload(self) -> None:
        """Leave the page, closing its control WebSocket."""
        self.view.setUrl(QUrl("about:blank"))
        pump(0.8)

    def js(self, script: str, timeout_s: float = 10.0):
        loop, result = QEventLoop(), {}

        def done(value) -> None:
            result["value"] = value
            loop.quit()

        self.view.page().runJavaScript(script, 0, done)
        QTimer.singleShot(int(timeout_s * 1000), loop.quit)
        loop.exec()
        if "value" not in result:
            raise TimeoutError(f"JavaScript did not answer: {script[:80]}")
        return result["value"]

    def json(self, expression: str):
        return json.loads(self.js(f"JSON.stringify({expression})"))

    def wait(self, expression: str, timeout_s: float = 30.0):
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            value = self.js(expression)
            if value:
                return value
            pump(0.2)
        raise TimeoutError(f"page condition not met: {expression}")

    def centre(self, selector: str) -> QPoint:
        box = self.json(f"(() => {{ const e = document.querySelector({json.dumps(selector)}); if (!e) return null;"
                        f" e.scrollIntoView({{block: 'center'}}); const r = e.getBoundingClientRect();"
                        f" return [r.left + r.width / 2, r.top + r.height / 2]; }})()")
        if box is None:
            raise LookupError(f"no element {selector}")
        zoom = self.view.zoomFactor()
        return QPoint(round(box[0] * zoom), round(box[1] * zoom))

    def _target(self):
        return self.view.focusProxy() or self.view

    def press(self, selector: str) -> None:
        point = self.centre(selector)
        QTest.mouseMove(self._target(), point)
        QTest.mousePress(self._target(), Qt.LeftButton, Qt.NoModifier, point)
        pump(0.1)

    def release(self, selector: str) -> None:
        QTest.mouseRelease(self._target(), Qt.LeftButton, Qt.NoModifier, self.centre(selector))
        pump(0.1)

    def drag(self, selector: str, dx: int, dy: int) -> None:
        """Take the element at its centre and let go dx, dy CSS px further."""
        start, zoom = self.centre(selector), self.view.zoomFactor()
        QTest.mouseMove(self._target(), start)
        QTest.mousePress(self._target(), Qt.LeftButton, Qt.NoModifier, start)
        pump(0.1)
        for part in (0.5, 1.0):
            point = start + QPoint(round(dx * part * zoom), round(dy * part * zoom))
            QTest.mouseMove(self._target(), point)
            pump(0.1)
        QTest.mouseRelease(self._target(), Qt.LeftButton, Qt.NoModifier, point)
        pump(0.3)

    def click(self, selector: str) -> None:
        self.wait("!document.querySelector('.modal-backdrop.is-leaving')", 5)       # it takes the clicks until it is gone
        QTest.mouseClick(self._target(), Qt.LeftButton, Qt.NoModifier, self.centre(selector))
        pump(0.3)

    def key(self, key) -> None:
        """One stroke on the keyboard, for whatever has the focus in the page."""
        QTest.keyClick(self._target(), key)
        pump(0.3)

    def screenshot(self, path) -> None:
        pump(0.3)
        self.view.grab().save(str(path))

    def close(self) -> None:
        self.unload()
        self.view.close()
        self.view.deleteLater()
        pump(0.2)
