"""'New Download' dialog with background URL probing."""

from __future__ import annotations

from pathlib import Path

from .cyber_widgets import scroll_body
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ..engine import DownloadEngine, ProbeResult
from ..models import DownloadCategory, detect_category, extract_filename_from_url, format_bytes
from ..security import SecurityReport, check_url_safety
from .cyber_widgets import CyberBezelFrame, CyberButton, CyberHudCard, CyberTitleBar


class AddDownloadDialog(QDialog):
    """IDM-style 'Download File Info' / Add URL dialog."""

    def __init__(
        self,
        engine: DownloadEngine,
        initial_url: str = "",
        parent=None,
        always_on_top: bool = False,
    ) -> None:
        super().__init__(parent)
        self.engine = engine
        self.probe_result: ProbeResult | None = None
        self.start_immediately = True
        self._probe_future = None
        self._probe_timer = QTimer(self)
        self._probe_timer.timeout.connect(self._poll_probe)
        self.finished.connect(self._cancel_probe)

        self.setWindowTitle("Add New Download")
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog
        if always_on_top:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(360)
        self.setSizeGripEnabled(True)
        self.resize(680, 540)

        theme = self.engine.settings.theme
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        bezel = CyberBezelFrame(self, cut=16, is_dialog=True, theme_mode=theme)
        outer.addWidget(bezel)

        bezel_layout = QVBoxLayout(bezel)
        bezel_layout.setContentsMargins(6, 4, 6, 12)
        bezel_layout.setSpacing(10)
        bezel_layout.addWidget(
            CyberTitleBar(self, title="NEW DOWNLOAD // TARGET ACQUISITION", dialog_mode=True, theme_mode=theme)
        )

        layout = QVBoxLayout()
        layout.setContentsMargins(14, 4, 14, 4)
        bezel_layout.addWidget(scroll_body(layout), 1)
        form_card = CyberHudCard(self, accent_left="#00f0ff", accent_right="#ffb800", theme_mode=theme)
        form = QFormLayout(form_card)
        form.setContentsMargins(16, 14, 16, 16)
        form.setSpacing(10)

        # URL + Probe button
        url_row = QHBoxLayout()
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://example.com/file.zip")
        self.probe_btn = CyberButton("FETCH INFO", self, variant="cyan", theme_mode=theme)
        self.probe_btn.setMinimumWidth(115)
        self.probe_btn.clicked.connect(self._on_probe)
        url_row.addWidget(self.url_edit, 1)
        url_row.addWidget(self.probe_btn)
        form.addRow("URL:", url_row)

        # Filename
        self.filename_edit = QLineEdit()
        self.filename_edit.textChanged.connect(self._on_filename_changed)
        form.addRow("Save As:", self.filename_edit)

        # Category
        self.category_combo = QComboBox()
        for cat in DownloadCategory:
            self.category_combo.addItem(cat.value, cat)
        form.addRow("Category:", self.category_combo)

        # Save Directory
        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit(self.engine.settings.default_save_dir)
        browse_btn = CyberButton("BROWSE...", self, variant="cyan", theme_mode=theme)
        browse_btn.setMinimumWidth(105)
        browse_btn.clicked.connect(self._on_browse)
        dir_row.addWidget(self.dir_edit, 1)
        dir_row.addWidget(browse_btn)
        form.addRow("Save To:", dir_row)

        # Connections
        self.conn_spin = QSpinBox()
        self.conn_spin.setRange(1, 32)
        self.conn_spin.setValue(self.engine.settings.max_connections)
        form.addRow("Connections:", self.conn_spin)

        # Video Quality selector (populated for YouTube / Instagram / video links)
        self.quality_combo = QComboBox()
        self.quality_combo.addItem("Max Available Quality", "max")
        self.quality_combo.setVisible(False)
        self.quality_row_label = QLabel("Video Quality:")
        self.quality_row_label.setVisible(False)
        form.addRow(self.quality_row_label, self.quality_combo)

        # File info summary
        self.info_label = QLabel("Size: Unknown  |  Resume capability: Unknown")
        self.info_label.setTextFormat(Qt.TextFormat.PlainText)
        self.info_label.setWordWrap(True)
        self.info_label.setStyleSheet(
            "color: #0284c7;" if theme == "light_glass" else "color: #00f0ff;"
        )
        form.addRow("File Info:", self.info_label)

        # Pre-download security check
        self.security_label = QLabel("Security: Pending URL check")
        self.security_label.setWordWrap(True)
        self.security_label.setStyleSheet(
            "color: #059669; font-weight: 700;" if theme == "light_glass" else "color: #00ff9d; font-weight: 700;"
        )
        form.addRow("Security:", self.security_label)
        self._last_security_report = SecurityReport()

        layout.addWidget(form_card)

        # Action buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.cancel_btn = CyberButton("CANCEL", self, variant="danger", theme_mode=theme)
        self.cancel_btn.setMinimumWidth(105)
        self.cancel_btn.clicked.connect(self.reject)

        self.queue_btn = CyberButton("QUEUE LATER", self, variant="cyan", theme_mode=theme)
        self.queue_btn.setMinimumWidth(125)
        self.queue_btn.clicked.connect(lambda: self._on_confirm(start_now=False))

        self.start_btn = CyberButton("START DOWNLOAD", self, variant="primary", theme_mode=theme)
        self.start_btn.setMinimumWidth(150)
        self.start_btn.setDefault(True)
        self.start_btn.clicked.connect(lambda: self._on_confirm(start_now=True))

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.queue_btn)
        btn_row.addWidget(self.start_btn)
        layout.addLayout(btn_row)

        self.url_edit.textChanged.connect(self._url_changed)
        # Pre-fill URL only if explicitly passed (or if clipboard monitoring is enabled)
        prefill = initial_url.strip()
        if not prefill and self.engine.settings.clipboard_monitoring:
            clip = QApplication.clipboard().text().strip()
            if clip.startswith(("http://", "https://")):
                prefill = clip

        if prefill:
            self.url_edit.setText(prefill)
            self.filename_edit.setText(extract_filename_from_url(prefill))
            if initial_url.strip():
                self._on_probe()

    def _url_changed(self, url: str) -> None:
        self._cancel_probe()
        self.probe_result = None
        self.quality_combo.clear()
        self.quality_combo.hide()
        self.quality_row_label.hide()
        self.info_label.clear()
        if not self.filename_edit.isModified():
            self.filename_edit.setText(extract_filename_from_url(url.strip()) if url.strip() else "")
        self._refresh_security_check()

    def _on_filename_changed(self, text: str) -> None:
        if self.engine.settings.auto_categorize and text.strip():
            cat = detect_category(text.strip())
            idx = self.category_combo.findText(cat.value)
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)
        self._refresh_security_check()

    def _refresh_security_check(self) -> None:
        url = self.url_edit.text().strip()
        if not url.startswith(("http://", "https://")):
            self.security_label.clear()
            return
        ct = self.probe_result.content_type if self.probe_result else ""
        report = check_url_safety(url, self.filename_edit.text().strip(), ct)
        self._last_security_report = report
        if self.engine.settings.theme == "light_glass":
            color = {"SAFE": "#059669", "CAUTION": "#d97706", "DANGER": "#dc2626"}.get(report.level, "#0284c7")
        else:
            color = {"SAFE": "#00ff9d", "CAUTION": "#e5ff44", "DANGER": "#ff003c"}.get(report.level, "#00f0ff")
        text = f"[{report.level}] {report.summary}"
        if report.warnings:
            text += "\n• " + "\n• ".join(report.warnings)
        self.security_label.setStyleSheet(f"color: {color}; font-weight: 700;")
        self.security_label.setText(text)

    def _on_browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Download Folder", self.dir_edit.text() or str(Path.home())
        )
        if chosen:
            self.dir_edit.setText(chosen)

    def _on_probe(self) -> None:
        url = self.url_edit.text().strip()
        if not url.startswith(("http://", "https://")):
            return
        self.probe_btn.setEnabled(False)
        self.probe_btn.setText("Fetching...")
        self.info_label.setText("Probing URL...")

        self._probe_future = self.engine.submit_probe(url, timeout=35.0)
        self._probe_timer.start(75)

    def _cancel_probe(self) -> None:
        self._probe_timer.stop()
        if self._probe_future is not None:
            self._probe_future.cancel()
            self._probe_future = None
        self.probe_btn.setEnabled(True)
        self.probe_btn.setText("FETCH INFO")

    def _poll_probe(self) -> None:
        future = self._probe_future
        if future is None or not future.done():
            return
        self._cancel_probe()
        try:
            result = future.result()
        except Exception as exc:
            self.info_label.setText(f"Probe failed: {exc or 'Request timed out'}")
            return
        self._on_probe_success(result)

    def _on_probe_success(self, result: ProbeResult) -> None:
        self.probe_result = result
        if result.filename and not self.filename_edit.isModified():
            self.filename_edit.setText(result.filename)
        size_str = format_bytes(result.total_size) if result.total_size > 0 else "Unknown"
        resume_str = "Yes (Multi-connection)" if result.supports_range else "No (Single stream)"
        quality_part = f"  |  Quality: {result.quality_label}" if result.quality_label else ""
        self.info_label.setText(f"Size: {size_str}  |  Resume: {resume_str}{quality_part}")

        if result.available_qualities:
            self.quality_combo.clear()
            for label, fmt_code in result.available_qualities:
                self.quality_combo.addItem(label, fmt_code)
            self.quality_combo.setVisible(True)
            self.quality_row_label.setVisible(True)
        else:
            self.quality_combo.setVisible(False)
            self.quality_row_label.setVisible(False)

        self._refresh_security_check()

    def _on_confirm(self, start_now: bool) -> None:
        url = self.url_edit.text().strip()
        if not url.startswith(("http://", "https://")):
            QMessageBox.warning(self, "Invalid URL", "Please enter a valid http:// or https:// URL.")
            return
        if not self.filename_edit.text().strip():
            self.filename_edit.setText(extract_filename_from_url(url))
        self._refresh_security_check()
        if self._last_security_report.level == "DANGER":
            ans = QMessageBox.warning(
                self,
                "High Risk Download Warning",
                f"{self._last_security_report.summary}\n\n"
                + "\n".join(self._last_security_report.warnings)
                + "\n\nAre you sure you want to download this file?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.start_immediately = start_now
        self.accept()

    def get_values(self) -> dict:
        return {
            "url": self.probe_result.final_url if self.probe_result else self.url_edit.text().strip(),
            "filename": self.filename_edit.text().strip(),
            "save_dir": self.dir_edit.text().strip(),
            "category": DownloadCategory(self.category_combo.currentData() or self.category_combo.currentText()),
            "num_connections": self.conn_spin.value(),
            "total_size": self.probe_result.total_size if self.probe_result else -1,
            "supports_range": self.probe_result.supports_range if self.probe_result else False,
            "etag": self.probe_result.etag if self.probe_result else "",
            "last_modified": self.probe_result.last_modified if self.probe_result else "",
            "quality_format": str(self.quality_combo.currentData() or "max"),
            "start_immediately": self.start_immediately,
        }
