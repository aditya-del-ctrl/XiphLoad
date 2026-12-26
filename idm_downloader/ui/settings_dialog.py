"""Settings dialog for configuring download defaults and limits."""

from __future__ import annotations

from pathlib import Path

from .cyber_widgets import scroll_body
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ..models import AppSettings
from .cyber_widgets import CyberBezelFrame, CyberButton, CyberHudCard, CyberTitleBar


class SettingsDialog(QDialog):
    """Configures connections, concurrency, speed limit, and clipboard monitoring."""

    def __init__(self, settings: AppSettings, parent=None) -> None:
        super().__init__(parent)
        self._theme = settings.theme
        self.setWindowTitle("XiphLoad Settings")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(360)
        self.setSizeGripEnabled(True)
        self.resize(600, 480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        bezel = CyberBezelFrame(self, cut=16, is_dialog=True, theme_mode=self._theme)
        outer.addWidget(bezel)

        bezel_layout = QVBoxLayout(bezel)
        bezel_layout.setContentsMargins(6, 4, 6, 12)
        bezel_layout.setSpacing(10)
        bezel_layout.addWidget(
            CyberTitleBar(self, title="SYSTEM CONFIG // PARAMETERS", dialog_mode=True, theme_mode=self._theme)
        )

        layout = QVBoxLayout()
        layout.setContentsMargins(14, 4, 14, 4)
        bezel_layout.addWidget(scroll_body(layout), 1)
        form_card = CyberHudCard(self, accent_left="#00f0ff", accent_right="#ffb800", theme_mode=self._theme)
        form = QFormLayout(form_card)
        form.setContentsMargins(16, 14, 16, 16)
        form.setSpacing(10)

        # Default folder
        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit(settings.default_save_dir)
        browse_btn = CyberButton("BROWSE...", self, variant="cyan", theme_mode=self._theme)
        browse_btn.setMinimumWidth(105)
        browse_btn.clicked.connect(self._on_browse)
        dir_row.addWidget(self.dir_edit, 1)
        dir_row.addWidget(browse_btn)
        form.addRow("Default Save Folder:", dir_row)

        # Max connections per download
        self.conn_spin = QSpinBox()
        self.conn_spin.setRange(1, 32)
        self.conn_spin.setValue(settings.max_connections)
        form.addRow("Default Connections / File:", self.conn_spin)

        # Max concurrent downloads
        self.concurrent_spin = QSpinBox()
        self.concurrent_spin.setRange(1, 10)
        self.concurrent_spin.setValue(settings.max_concurrent_downloads)
        form.addRow("Max Concurrent Downloads:", self.concurrent_spin)

        # Speed limit
        self.speed_spin = QSpinBox()
        self.speed_spin.setRange(0, 1_000_000)
        self.speed_spin.setSuffix(" KB/s (0 = unlimited)")
        self.speed_spin.setValue(settings.speed_limit_kbps)
        form.addRow("Speed Limit:", self.speed_spin)

        # Checkboxes
        self.clipboard_chk = QCheckBox("Prefill Add URL from clipboard")
        self.clipboard_chk.setChecked(settings.clipboard_monitoring)
        form.addRow("", self.clipboard_chk)

        self.categorize_chk = QCheckBox("Auto-detect file category by extension")
        self.categorize_chk.setChecked(settings.auto_categorize)
        form.addRow("", self.categorize_chk)

        layout.addWidget(form_card)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = CyberButton("CANCEL", self, variant="danger", theme_mode=self._theme)
        cancel_btn.setMinimumWidth(105)
        cancel_btn.clicked.connect(self.reject)
        save_btn = CyberButton("SAVE CONFIG", self, variant="primary", theme_mode=self._theme)
        save_btn.setMinimumWidth(130)
        save_btn.clicked.connect(self.accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

    def _on_browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Default Download Folder", self.dir_edit.text() or str(Path.home())
        )
        if chosen:
            self.dir_edit.setText(chosen)

    def get_settings(self) -> AppSettings:
        return AppSettings(
            default_save_dir=self.dir_edit.text().strip() or str(Path.home() / "Downloads"),
            max_connections=self.conn_spin.value(),
            max_concurrent_downloads=self.concurrent_spin.value(),
            speed_limit_kbps=self.speed_spin.value(),
            clipboard_monitoring=self.clipboard_chk.isChecked(),
            auto_categorize=self.categorize_chk.isChecked(),
            theme=self._theme,
        )
