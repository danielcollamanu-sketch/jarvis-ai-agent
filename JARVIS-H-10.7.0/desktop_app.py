"""Lanzador de escritorio opcional. Requiere: pip install -r requirements-desktop.txt"""
from __future__ import annotations

import sys
import threading
import logging
import urllib.error
import urllib.request
import json
from pathlib import Path

import uvicorn
from core.settings import get_config, resolve_bind

logger = logging.getLogger("jarvis.desktop")

try:
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QAction, QIcon
    from PySide6.QtWidgets import QApplication, QMainWindow, QMenu, QSystemTrayIcon, QMessageBox, QStyle
    from PySide6.QtWebEngineWidgets import QWebEngineView
except ImportError as exc:
    raise SystemExit(
        "Falta PySide6 con QtWebEngine. Instala los extras con: "
        "pip install -r requirements-desktop.txt"
    ) from exc


class JarvisDesktop(QMainWindow):
    def __init__(self, server: uvicorn.Server | None, server_thread: threading.Thread | None,
                 port: int, owns_server: bool) -> None:
        super().__init__()
        self.server = server
        self.server_thread = server_thread
        self.port = port
        self.owns_server = owns_server
        self.background_on_close = bool(get_config().get("desktop", {}).get("open_in_tray_on_close", True))
        self.exiting = False
        self.setWindowTitle("JARVIS-H | Personal Intelligence System")
        icon_path = Path(__file__).resolve().parent / "assets" / "jarvis_h_icon.ico"
        if icon_path.is_file():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.resize(1440, 900)
        self.setMinimumSize(900, 620)

        self.browser = QWebEngineView(self)
        self.setCentralWidget(self.browser)
        self.browser.setUrl(QUrl(f"http://127.0.0.1:{port}/"))

        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip("JARVIS-H — asistente personal")
        self.tray.setIcon(QIcon(str(icon_path)) if icon_path.is_file() else self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        menu = QMenu()
        show_action = QAction("Mostrar JARVIS-H", self)
        show_action.triggered.connect(self.show_window)
        hide_action = QAction("Ocultar en segundo plano", self)
        hide_action.triggered.connect(self.hide)
        exit_action = QAction("Salir completamente", self)
        exit_action.triggered.connect(self.exit_application)
        menu.addAction(show_action)
        menu.addAction(hide_action)
        menu.addSeparator()
        menu.addAction(exit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray.show()

        # Espera a que uvicorn esté listo antes de volver a cargar la página local.
        self._retry_count = 0
        self.retry_timer = QTimer(self)
        self.retry_timer.timeout.connect(self._ensure_server_page)
        self.retry_timer.start(500)
        self.browser.loadFinished.connect(self._page_loaded)

    def _ensure_server_page(self) -> None:
        if self.server is None:
            if self._probe_backend(self.port):
                self.retry_timer.stop()
                self.browser.setUrl(QUrl(f"http://127.0.0.1:{self.port}/"))
                return
        elif self.server.started:
            self.retry_timer.stop()
            self.browser.setUrl(QUrl(f"http://127.0.0.1:{self.port}/"))
            return
        self._retry_count += 1
        if ((self.server_thread is not None and not self.server_thread.is_alive()) or self._retry_count >= 30):
            self.retry_timer.stop()
            QMessageBox.warning(self, "JARVIS-H", "El backend no pudo iniciarse. Revisa data/logs/jarvis.log.")

    @staticmethod
    def _probe_backend(port: int) -> bool:
        request = urllib.request.Request(f"http://127.0.0.1:{port}/api/health", headers={"Accept": "application/json"})
        try:
            response = urllib.request.urlopen(request, timeout=0.7)
        except urllib.error.HTTPError as exc:
            if exc.code != 503:
                return False
            response = exc
        except (OSError, urllib.error.URLError):
            return False
        try:
            with response:
                payload = json.loads(response.read(8192).decode("utf-8"))
            return payload.get("status") in {"ok", "degraded"}
        except (OSError, ValueError, UnicodeDecodeError):
            return False

    def _page_loaded(self, ok: bool) -> None:
        backend_ready = self.server.started if self.server is not None else self._probe_backend(self.port)
        if not ok and backend_ready and self._retry_count < 32:
            self._retry_count += 1
            QTimer.singleShot(800, lambda: self.browser.setUrl(QUrl(f"http://127.0.0.1:{self.port}/")))

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_window()

    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:
        tray = getattr(self, "tray", None)
        try:
            tray_visible = tray is not None and tray.isVisible()
        except RuntimeError:
            tray_visible = False
        if self.background_on_close and not self.exiting and tray_visible:
            self.hide()
            try:
                tray.showMessage("JARVIS-H", "Sigo activo en segundo plano. Usa el menú de la bandeja para salir.")
            except RuntimeError:
                logger.debug("No se pudo mostrar el aviso de bandeja durante el cierre.", exc_info=True)
            event.ignore()
            return
        self.exit_application()
        event.accept()

    def exit_application(self) -> None:
        if self.exiting:
            return
        self.exiting = True
        try:
            tray = getattr(self, "tray", None)
            if tray is not None and tray.isVisible():
                tray.hide()
        except RuntimeError:
            logger.debug("La bandeja ya fue destruida durante el cierre.", exc_info=True)
        if self.owns_server and self.server is not None:
            self.server.should_exit = True
        app = QApplication.instance()
        if app is not None:
            QTimer.singleShot(150, app.quit)


def main() -> None:
    try:
        config = get_config()
        app_config = config.get("app", {})
        # v44: mismo puerto que el servidor web (JARVIS_PORT > config > 8000).
        _host, port = resolve_bind(config)
        if not 1 <= port <= 65535:
            raise ValueError("El puerto debe estar entre 1 y 65535.")
    except (TypeError, ValueError, OSError) as exc:
        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, "JARVIS-H", f"La configuración de escritorio no es válida: {exc}")
        return

    app = QApplication.instance() or QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    server = None
    server_thread = None
    owns_server = False
    # In headless mode the local backend is already running; connect rather than
    # attempting to start a second Runtime on the same port/data directory.
    if not JarvisDesktop._probe_backend(port):
        uv_config = uvicorn.Config(
            "backend.main:app", host="127.0.0.1", port=port,
            log_level=str(app_config.get("log_level", "info")).lower(), reload=False,
        )
        server = uvicorn.Server(uv_config)
        server_thread = threading.Thread(target=server.run, name="jarvis-backend", daemon=True)
        try:
            server_thread.start()
            owns_server = True
        except RuntimeError as exc:
            QMessageBox.critical(None, "JARVIS-H", f"No se pudo iniciar el backend: {exc}")
            return

    try:
        window = JarvisDesktop(server, server_thread, port, owns_server)
        window.show()
    except Exception as exc:
        logger.exception("No se pudo crear la ventana de escritorio.")
        if owns_server and server is not None:
            server.should_exit = True
            if server_thread is not None and server_thread.is_alive():
                server_thread.join(timeout=3)
        QMessageBox.critical(None, "JARVIS-H", f"No se pudo crear la interfaz: {exc}")
        return
    try:
        code = app.exec()
    finally:
        if owns_server and server is not None:
            server.should_exit = True
            if server_thread is not None and server_thread.is_alive():
                server_thread.join(timeout=5)
            if server_thread is not None and server_thread.is_alive():
                logger.error("El backend no terminó dentro del tiempo de cierre.")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
