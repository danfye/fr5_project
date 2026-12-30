"""Qt shell of the desktop software: window, QtWebEngine, safety events, shell heartbeat (UI spec §3.1).

The shell starts the backend (``python -m fr5desk.backend --shell-pipe``) with a fresh token,
writes ``{"type": "beat"}`` to its stdin every 100 ms from the Qt main thread (a frozen GUI
stops the beats and so the motion), forwards focus loss, minimising and render-process crashes
as events, prints reports to PDF when the backend asks, and saves downloads where the user
chooses. Closing the window closes the backend's stdin; the backend then stops any motion,
restores the station's exit state and exits.

The backend reports whether the arm may be moving (``arm`` lines). Whenever the shell cannot rely
on the arm being at rest it says so first, in a native message that needs no page, backend or
network: 「请立即按下急停按钮」. Only then does it send ServoMoveEnd and StopMotion over its own
XMLRPC connection, on a thread, because that takes seconds when the controller does not answer.
The same message appears when the backend reports (``alert``) that nobody can see the one of the page:
it hangs, the window is minimised, or another program is in front of it (``active`` lines).

The only module that imports PySide6.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, Optional

import shiboken6
from PySide6.QtCore import QMarginsF, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QKeySequence, QPageLayout, QPageSize
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox

from fr5desk import config, station as station_module
from fr5desk.backend import EXIT_IN_USE, SHELL_PREFIX
from fr5desk.motion import DISCONNECTED, MOVING, STOPPED, UNCONFIRMED, emergency_stop

BEAT_MS = 100
BACKEND_EXIT_WAIT_S = 8.0
CLOSE_PROMPT_S = 2.5        # closing: without word that the arm stands by then, call for the emergency stop
CLOSE_TICK_MS = 100
PRESS_ESTOP = "如果机械臂还在运动，请立即按下急停按钮"
NOT_AT_REST = "还没有确认机械臂已经停下，请立即按下急停按钮。"
STOP_SENT = "已发出停止指令，请查看现场确认"
ICON = config.STATIC_DIR / "assets" / "icon-256.png"
MIN_SIZE = (1366, 768)
# The window the page is laid out for. A larger one shows the page enlarged: a 4K screen without system
# scaling (sjtu01) would otherwise give text of half the size and empty panes.
DESIGN_SIZE = (1760, 990)
ZOOM_STEP = 0.05
# Offscreen (tests, screenshots, launcher check) Chromium only gives WebGL with this flag. Not for real
# windows: on a software-GL display (Xvfb, a station without GPU drivers) it leaves the whole window
# blank (compositor dma_buf failure, 2026-12-20), while without it the page renders and the 3D view
# shows its no-WebGL note. A station whose GPU is blocklisted can still opt in through
# QTWEBENGINE_CHROMIUM_FLAGS after checking that the window paints.
OFFSCREEN_CHROMIUM_FLAGS = "--ignore-gpu-blocklist"



def page_zoom(width: int, height: int) -> float:
    """How much the page is enlarged in a window of this size; a small window gets the compact layout instead."""
    ratio = min(width / DESIGN_SIZE[0], height / DESIGN_SIZE[1])
    return max(1.0, round(math.floor(ratio / ZOOM_STEP + 1e-6) * ZOOM_STEP, 2))


def report_page_layout() -> QPageLayout:
    """A4 with the report's margins. Chromium ignores the CSS @page margin when Qt passes
    its own layout, and draws the page-number margin box inside these margins."""
    return QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(14, 16, 14, 18),
                       QPageLayout.Millimeter)


class Backend(QObject):
    """The backend child process and its two pipes. Nothing is read before ``listen``: connect the signals first."""

    control = Signal(dict)      # FR5DESK-SHELL lines
    exited = Signal(int)

    def __init__(self, args: argparse.Namespace, token: str):
        super().__init__()
        command = [sys.executable, "-m", "fr5desk.backend", "--shell-pipe"]
        for option in ("port", "work_dir", "station"):
            value = getattr(args, option)
            if value is not None:
                command += [f"--{option.replace('_', '-')}", str(value)]
        env = dict(os.environ)
        env[config.TOKEN_ENV] = token
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(config.DESK_DIR), env.get("PYTHONPATH")]))
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env,
                                        text=True, encoding="utf-8", bufsize=1)
        self._write_lock = threading.Lock()

    def listen(self) -> None:
        threading.Thread(target=self._read, name="fr5desk-backend-out", daemon=True).start()

    def _read(self) -> None:
        for line in self.process.stdout:
            if line.startswith(SHELL_PREFIX):
                try:
                    self.control.emit(json.loads(line[len(SHELL_PREFIX):]))
                except json.JSONDecodeError:
                    pass
            else:
                sys.stdout.write(line)
        self.exited.emit(self.process.wait())

    def send(self, message: Dict[str, object]) -> bool:
        with self._write_lock:
            if self.process.stdin is None or self.process.stdin.closed or self.process.poll() is not None:
                return False
            try:
                self.process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
                self.process.stdin.flush()
                return True
            except (BrokenPipeError, OSError, ValueError):
                return False

    def close_input(self) -> None:
        """EOF on stdin: the backend stops the arm and exits by itself."""
        with self._write_lock:
            if self.process.stdin is not None and not self.process.stdin.closed:
                try:
                    self.process.stdin.close()
                except OSError:
                    pass


class Window(QMainWindow):
    stop_sent = Signal(bool)        # the shell's own stop is over: whether the controller took StopMotion

    def __init__(self, args: argparse.Namespace):
        super().__init__()
        self.args = args
        self.token = os.environ.get(config.TOKEN_ENV) or secrets.token_urlsafe(24)   # tests may fix it
        self.base_url: Optional[str] = None
        self.closing = False
        self.zoom = 1.0
        self.arm_state: Optional[str] = None        # the backend's last "arm" line
        self._close_started = 0.0
        self._may_close = False                     # everything closing had to wait for is done
        self._page_crashed = False
        self._close_prompted = False
        self._stop_thread: Optional[threading.Thread] = None
        self._prompt: Optional[QMessageBox] = None
        self.stop_sent.connect(self._stop_was_sent, Qt.QueuedConnection)
        self.setWindowTitle(config.APP_NAME)
        if ICON.is_file():
            self.setWindowIcon(QIcon(str(ICON)))
        self.setMinimumSize(*MIN_SIZE)

        self.profile = QWebEngineProfile(self)      # off-the-record: no cache or cookies on disk
        self.profile.downloadRequested.connect(self._download)
        self.view = QWebEngineView(self)
        self.view.setPage(QWebEnginePage(self.profile, self.view))
        self.view.page().renderProcessTerminated.connect(self._render_crashed)
        self.view.setHtml(self._boot_html("正在启动…"))
        self.setCentralWidget(self.view)
        self._pdf_pages = []

        self.addAction(QAction("重新打开页面", self, shortcut=QKeySequence("Ctrl+R"), triggered=self._reopen))

        self.backend = Backend(args, self.token)
        self.backend.control.connect(self._control, Qt.QueuedConnection)
        self.backend.exited.connect(self._backend_exited, Qt.QueuedConnection)
        self.backend.listen()
        self.beat = QTimer(self, interval=BEAT_MS, timerType=Qt.PreciseTimer)
        self.beat.timeout.connect(lambda: self.backend.send({"type": "beat"}))
        self.beat.start()
        QGuiApplication.instance().applicationStateChanged.connect(self._application_state)

    # --- page ----------------------------------------------------------------------------------

    @staticmethod
    def _boot_html(text: str, error: bool = False) -> str:
        colour = "#C62828" if error else "#4C5563"     # --danger, --text-2 of tokens.css
        return (f"<html><body style='margin:0;display:flex;align-items:center;justify-content:center;height:100vh;"
                f"background:#F4F5F7;font-family:\"Noto Sans CJK SC\",sans-serif;color:{colour};font-size:16px'>"
                f"<div>{config.APP_NAME}<br><br>{text}</div></body></html>")

    def _reopen(self) -> None:
        """Ctrl+R: only for a page that crashed; a working one would lose what the student has typed."""
        if self._page_crashed:
            self._load_page()

    def _load_page(self) -> None:
        if self.base_url:
            self._page_crashed = False
            self.view.setUrl(QUrl(f"{self.base_url}/#token={self.token}"))

    def _control(self, message: Dict[str, object]) -> None:
        kind = message.get("type")
        if kind == "ready":
            self.base_url = f"http://127.0.0.1:{message['port']}"
            self._report_active()
            self._load_page()
        elif kind == "print_pdf":
            self._print_pdf(str(message["url"]), str(message["path"]))
        elif kind == "arm":
            self.arm_state = str(message.get("state"))
            if self.arm_state == UNCONFIRMED and (self.closing or self._page_crashed):    # the page cannot say it
                self._show_prompt(NOT_AT_REST)
        elif kind == "alert":
            self._show_prompt(NOT_AT_REST)

    def _print_pdf(self, url: str, path: str) -> None:
        page = QWebEnginePage(self.profile, self)
        self._pdf_pages.append(page)
        layout = report_page_layout()

        def loaded(ok: bool) -> None:
            if not ok:
                finished(path, False)
                return
            page.printToPdf(path, layout)

        def finished(out: str, ok: bool) -> None:
            self.backend.send({"type": "pdf_done", "path": out, "ok": bool(ok),
                               "error": None if ok else "页面加载或打印失败"})
            self._pdf_pages.remove(page)
            page.deleteLater()

        page.loadFinished.connect(loaded)
        page.pdfPrintingFinished.connect(finished)
        page.load(QUrl(self.base_url + url))

    def _download(self, download) -> None:
        target, _ = QFileDialog.getSaveFileName(self, "保存文件", str(Path.home() / download.suggestedFileName()))
        if not target:
            download.cancel()
            return
        download.setDownloadDirectory(str(Path(target).parent))
        download.setDownloadFileName(Path(target).name)
        download.isFinishedChanged.connect(lambda: self.backend.send(
            {"type": "saved", "name": Path(target).name, "ok": download.state() == QWebEngineDownloadRequest.DownloadState.DownloadCompleted}))
        download.accept()

    # --- safety events -------------------------------------------------------------------------

    def _event(self, name: str) -> None:
        self.backend.send({"type": "event", "name": name})

    def _application_state(self, state) -> None:
        self._report_active()
        if state != Qt.ApplicationActive:
            self._event("blur")

    def _report_active(self) -> None:
        """Behind another program the page may show a call for the emergency stop that nobody sees."""
        self.backend.send({"type": "active", "value": QGuiApplication.applicationState() == Qt.ApplicationActive})

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        zoom = page_zoom(self.width(), self.height())
        if zoom != self.zoom:       # else what the user set with Ctrl and the wheel stays
            self.zoom = zoom
            self.view.setZoomFactor(zoom)

    def changeEvent(self, event) -> None:
        if event.type() == event.Type.WindowStateChange and self.windowState() & Qt.WindowMinimized:
            self._event("minimized")
        super().changeEvent(event)

    def hideEvent(self, event) -> None:
        if not self.closing:
            self._event("hidden")
        super().hideEvent(event)

    def _render_crashed(self, status, code) -> None:
        self._page_crashed = True
        self._event("render-crash")
        stopping = f"{STOP_SENT}。" if self.arm_state in (MOVING, UNCONFIRMED) else ""
        self.view.setHtml(self._boot_html(f"页面出错。{stopping}按 Ctrl+R 重新打开页面。", error=True))
        if self.arm_state == UNCONFIRMED:
            self._show_prompt(NOT_AT_REST)

    def _backend_exited(self, code: int) -> None:
        if self.closing:
            return
        self.beat.stop()
        print(f"后端异常退出（退出码 {code}），机械臂状态：{self.arm_state or '未知'}", file=sys.stderr, flush=True)
        if code == EXIT_IN_USE:
            self._show_problem("软件已经打开了，请使用已打开的窗口。")
        elif not self._arm_connected():
            self._show_problem("软件出错，请关闭后重新打开。")
        else:
            self._show_problem(f"软件出错。{PRESS_ESTOP}，并告诉老师。")
            self._send_stop()

    def _show_problem(self, text: str) -> None:
        self.view.setHtml(self._boot_html(text, error=True))
        self._show_prompt(text)

    def _show_prompt(self, text: str) -> None:
        """A native message that does not block the shell; a second text replaces the first."""
        if self.isMinimized():      # it would stay hidden with the window
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()
        if self._prompt is None:
            self._prompt = QMessageBox(QMessageBox.Critical, config.APP_NAME, "", QMessageBox.Ok, self)
            self._prompt.setWindowFlag(Qt.WindowStaysOnTopHint)     # also above another program
            px = [round(size * self.zoom) for size in (24, 16, 6, 18)]
            self._prompt.setStyleSheet(f"QLabel {{ font-size: {px[0]}px; }} "
                                       f"QPushButton {{ font-size: {px[1]}px; padding: {px[2]}px {px[3]}px; }}")
            self._prompt.button(QMessageBox.Ok).setText("知道了")
            self._prompt.finished.connect(self._prompt_closed)
        self._prompt.setText(text)
        self._prompt.open()

    def _prompt_closed(self, result: int) -> None:
        self._prompt = None

    def _arm_connected(self) -> bool:
        """Whether an arm may be connected, i.e. unless the backend said otherwise or the station has none."""
        return self.arm_state != DISCONNECTED and station_module.load(self.args.station).robot_enabled

    def _send_stop(self) -> None:
        """Stop the arm over a new XMLRPC connection, on a thread; ``stop_sent`` tells how it went."""
        # The station file as it is now: maintenance may have changed the address.
        robot_ip = station_module.load(self.args.station).robot_ip

        def send() -> None:
            taken, log = emergency_stop(robot_ip)
            print(f"外壳发停止指令：{log}", file=sys.stderr, flush=True)
            self.stop_sent.emit(taken)

        self._stop_thread = threading.Thread(target=send, name="fr5desk-shell-stop", daemon=True)
        self._stop_thread.start()

    def _stop_was_sent(self, taken: bool) -> None:
        text = f"{STOP_SENT}。" if taken else "没能连上控制器。"
        text = f"{'' if self.closing else '软件出错。'}{text}{PRESS_ESTOP}，并告诉老师。"
        if not self.closing:
            self.view.setHtml(self._boot_html(text, error=True))
        if self._prompt is not None:
            self._prompt.setText(text)

    def closeEvent(self, event) -> None:
        """Close in the background: the window stays, and can say something, until the arm is accounted for."""
        if self._may_close:
            shiboken6.delete(self.view)     # the page before its profile, or Qt warns at exit
            super().closeEvent(event)
            return
        event.ignore()
        if self.closing:
            return
        self.closing = True
        self.beat.stop()
        self.backend.close_input()
        self._close_started = time.monotonic()
        self._close_timer = QTimer(self, interval=CLOSE_TICK_MS)
        self._close_timer.timeout.connect(self._close_tick)
        self._close_timer.start()

    def _close_tick(self) -> None:
        if self._stop_thread is not None:       # after a crash, or below: the last thing to wait for
            if not self._stop_thread.is_alive() and self._prompt is None:
                self._finish_close()
            return
        waited = time.monotonic() - self._close_started
        code = self.backend.process.poll()
        at_rest = self.arm_state in (STOPPED, DISCONNECTED) or not self._arm_connected()
        if code is None and waited < BACKEND_EXIT_WAIT_S:
            if not at_rest and not self._close_prompted and waited >= CLOSE_PROMPT_S:
                self._close_prompted = True
                self._show_prompt(NOT_AT_REST)
            return
        if code is None:
            self.backend.process.kill()
        if at_rest or code == EXIT_IN_USE:      # the arm belongs to the other window then
            self._finish_close()
            return
        self._show_prompt(NOT_AT_REST)
        self._send_stop()

    def _finish_close(self) -> None:
        self._close_timer.stop()
        self._may_close = True
        if self._prompt is not None:
            self._prompt.close()
        self.close()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="src/desk/app.py", description=config.APP_NAME)
    parser.add_argument("--port", type=int, default=None, help="控制站点端口（默认取工位配置；0 为任选空闲端口）")
    parser.add_argument("--work-dir", type=Path, default=None, help="会话目录的上级（默认 work/desk）")
    parser.add_argument("--station", type=Path, default=None, help="工位配置文件")
    parser.add_argument("--size", default=None, help="窗口大小 WxH（默认最大化）")
    parser.add_argument("--screenshot", type=Path, default=None,
                        help="页面就绪（window.fr5desk.ready）后截图到此文件并退出（测试与视觉检查用）")
    parser.add_argument("--eval", default=None,
                        help="与 --screenshot 同用：截图前在页面执行的 JavaScript，结果（JSON 文本）写到截图同名 .json")
    parser.add_argument("--timeout", type=float, default=60.0, help="--screenshot 等待页面就绪的秒数")
    return parser


def _screenshot_when_ready(window: Window, args: argparse.Namespace, app: QApplication) -> None:
    """Poll window.fr5desk.ready; then run --eval, wait a moment, grab the view and quit."""
    result = {"code": 1}
    deadline = QTimer(window, singleShot=True, interval=int(args.timeout * 1000))
    deadline.timeout.connect(lambda: (print("页面未就绪，超时", file=sys.stderr), window.close()))
    deadline.start()
    poll = QTimer(window, interval=250)

    def grab() -> None:
        window.view.grab().save(str(args.screenshot))
        result["code"] = 0
        window.close()

    def check() -> None:
        def ready(value) -> None:
            if value and poll.isActive():
                poll.stop()
                if args.eval:
                    def evaluated(value) -> None:
                        args.screenshot.with_suffix(".json").write_text(str(value), encoding="utf-8")
                        QTimer.singleShot(1500, grab)

                    window.view.page().runJavaScript(args.eval, 0, evaluated)
                else:
                    QTimer.singleShot(800, grab)

        window.view.page().runJavaScript("!!(window.fr5desk && window.fr5desk.ready)", 0, ready)

    poll.timeout.connect(check)
    poll.start()
    app.aboutToQuit.connect(lambda: setattr(app, "fr5desk_exit", result["code"]))


def main(argv: Optional[list] = None) -> int:
    args = build_parser().parse_args(argv)
    flags = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and OFFSCREEN_CHROMIUM_FLAGS not in flags:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{flags} {OFFSCREEN_CHROMIUM_FLAGS}".strip()
    app = QApplication(sys.argv[:1])
    # The desktop finds the icon of a window by this name (StartupWMClass in scripts/fr5-desk.desktop.in); it reads
    # the window class as Latin-1, so no Chinese here.
    name = "fr5-desk-demo" if config.demo() else "fr5-desk"
    app.setApplicationName(name)
    app.setDesktopFileName(name)
    app.setQuitOnLastWindowClosed(True)
    window = Window(args)
    if args.size:
        width, height = (int(value) for value in args.size.lower().split("x"))
        window.resize(width, height)
        window.show()
    else:
        window.showMaximized()
    if args.screenshot is not None:
        _screenshot_when_ready(window, args, app)
    code = app.exec()
    return getattr(app, "fr5desk_exit", code) if args.screenshot is not None else code
