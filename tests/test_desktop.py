import os
from concurrent.futures import Future
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication

from idm_downloader import bridge
from idm_downloader.ui.add_dialog import AddDownloadDialog
from idm_downloader.ui.main_window import MainWindow


def test_desktop_search_actions_and_probe(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(bridge, "BRIDGE_PORT", 0)
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    try:
        window.show()
        app.processEvents()
        assert not window.btn_delete.isEnabled()
        for name in ["Report.pdf", "Archive.zip"]:
            window.engine.add_download(url=f"https://example.org/{name}", filename=name,
                                       save_dir=str(tmp_path), start_immediately=False)
        window.search.setText("REPORT")
        assert window.table.rowCount() == 1
        window.table.selectRow(0)
        assert window.btn_pause.isEnabled()
        window.btn_pause.click()
        assert window.btn_resume.isEnabled()
        window.search.setText("missing")
        assert window.empty_hint.isVisible()
        assert not window.btn_delete.isEnabled()
        window.search.clear()
        assert window.table.rowCount() == 2
        for theme in ("light_glass", "cyberpunk"):
            window._toggle_theme()
            assert window.engine.settings.theme == theme
            assert sorted(t.status.value for t in window.engine.tasks.values()) == ["Paused", "Queued"]
            app.processEvents()
            if os.getenv("XIPH_SCREEN"):
                window.grab().save(os.path.join(os.environ["XIPH_SCREEN"], theme + ".png"))
        pending = Future()
        monkeypatch.setattr(window.engine, "submit_probe", lambda *a, **kw: pending)
        dlg = AddDownloadDialog(window.engine, initial_url="https://example.org/old.zip", parent=window)
        dlg.show()
        dlg.url_edit.setText("https://example.org/new.pdf")
        assert pending.cancelled()
        assert dlg.get_values()["url"].endswith("new.pdf")
        assert dlg.filename_edit.text() == "new.pdf"
        dlg.reject()

        # Deliver a second request while the first modal dialog processes events.
        from PySide6.QtCore import QTimer
        seen = []
        monkeypatch.setattr(window.engine, "submit_probe", lambda *a, **kw: Future())

        def receive_next():
            current = window._active_add_dialog
            seen.append(current.url_edit.text())
            window._on_extension_download("https://example.org/second", "two.zip")
            current.reject()

        def close_next():
            current = window._active_add_dialog
            if current:
                seen.append(current.url_edit.text())
                current.reject()

        QTimer.singleShot(0, receive_next)
        window._on_extension_download("https://example.org/first", "one.zip")
        QTimer.singleShot(50, close_next)
        app.processEvents()
        assert seen == ["https://example.org/first", "https://example.org/second"]
    finally:
        window._force_quit = True
        window.close()
        app.processEvents()
