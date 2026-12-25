"""Entrypoint for the IDM-inspired multi-connection download manager."""

from __future__ import annotations

import ctypes
import sys
import urllib.request
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from idm_downloader.bridge import BRIDGE_HOST, BRIDGE_PORT
from idm_downloader.storage import StorageManager
from idm_downloader.ui.main_window import MainWindow
from idm_downloader.ui.styles import get_stylesheet


def _resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def _focus_existing_instance() -> bool:
    """If Download Manager is already running in tray, bring it to front and return True."""
    try:
        req = urllib.request.Request(
            f"http://{BRIDGE_HOST}:{BRIDGE_PORT}/show",
            data=b"{}",
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=0.4) as resp:
            return resp.status == 200
    except Exception:
        return False


def _apply_windows_taskbar_icon(window: MainWindow, ico_path: Path) -> None:
    """Force Windows taskbar to display our custom .ico instead of python.exe's icon."""
    if sys.platform != "win32" or not ico_path.exists():
        return
    try:
        user32 = ctypes.windll.user32
        IMAGE_ICON = 1
        LR_LOADFROMFILE = 0x0010
        WM_SETICON = 0x0080
        ICON_SMALL = 0
        ICON_BIG = 1

        hwnd = int(window.winId())
        hicon_big = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
        hicon_small = user32.LoadImageW(None, str(ico_path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
        if hicon_big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, hicon_big)
        if hicon_small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, hicon_small)
    except Exception:
        pass


def main() -> int:
    if _focus_existing_instance():
        return 0

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("XiphLoad.App.1")
        except Exception:
            pass

    app = QApplication(sys.argv)
    app.setApplicationName("XiphLoad")
    app.setQuitOnLastWindowClosed(False)
    saved_theme = StorageManager().load_settings().theme
    app.setStyleSheet(get_stylesheet(saved_theme))

    ico_path = _resource_path("icon.ico")
    app_icon = QIcon(str(ico_path))
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    window = MainWindow()
    if not app_icon.isNull():
        window.setWindowIcon(app_icon)
    if "--tray" not in sys.argv:
        window.show()
    _apply_windows_taskbar_icon(window, ico_path)
    QTimer.singleShot(150, lambda: _apply_windows_taskbar_icon(window, ico_path))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
