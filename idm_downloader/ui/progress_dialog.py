"""Classic IDM-style Download Progress window with live per-segment visualization."""

from __future__ import annotations

from .cyber_widgets import scroll_body
from PySide6.QtCore import QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..engine import DownloadEngine
from ..models import (
    DownloadStatus,
    DownloadTask,
    SegmentInfo,
    format_bytes,
    format_eta,
    format_speed,
)
from ..security import SecurityReport
from .cyber_widgets import (
    CyberBezelFrame,
    CyberButton,
    CyberHudCard,
    CyberLoadingBar,
    CyberTitleBar,
    draw_diagonal_stripes,
)


class SegmentBarWidget(QWidget):
    """Visualizes all download segments side-by-side with animated diagonal hazard stripes."""

    def __init__(self, parent=None, height: int = 24, theme_mode: str = "cyberpunk") -> None:
        super().__init__(parent)
        self.segments: list[SegmentInfo] = []
        self.theme_mode = theme_mode
        self._phase = 0.0
        self._is_animating = False
        self.setMinimumHeight(height)
        self.setMaximumHeight(height + 6)

        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def set_theme_mode(self, mode: str) -> None:
        self.theme_mode = mode
        self.update()

    def set_segments(self, segments: list[SegmentInfo]) -> None:
        self.segments = segments
        has_active = any(s.status == "Downloading" for s in segments)
        if has_active != self._is_animating:
            self._is_animating = has_active
            if has_active and self.isVisible():
                self._timer.start()
            else:
                self._timer.stop()
        self.update()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        if self._is_animating and not self._timer.isActive():
            self._timer.start()
        super().showEvent(event)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.045) % 1.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        rect = self.rect()
        is_glass = self.theme_mode == "light_glass"
        painter.fillRect(rect, QColor(226, 232, 240, 190) if is_glass else QColor("#080b12"))

        if not self.segments:
            painter.setPen(QColor(148, 163, 184, 150) if is_glass else QColor(0, 240, 255, 110))
            painter.drawRect(rect.adjusted(0, 0, -1, -1))
            return

        total_width = rect.width()
        count = len(self.segments)
        seg_width = total_width / count

        for idx, seg in enumerate(self.segments):
            x = int(idx * seg_width)
            w = int((idx + 1) * seg_width) - x
            fill_w = int(w * seg.progress)

            if fill_w > 0:
                if is_glass:
                    color = QColor("#059669") if seg.is_finished else QColor("#0284c7")
                else:
                    color = QColor("#e5ff44") if seg.is_finished else QColor("#00f0ff")
                seg_rect = rect.adjusted(0, 1, 0, -1)
                seg_rect.setLeft(x)
                seg_rect.setWidth(fill_w)
                draw_diagonal_stripes(
                    painter,
                    QRectF(seg_rect),
                    color,
                    phase=self._phase if seg.status == "Downloading" else 0.0,
                    stripe_w=8.0,
                    gap_w=6.0,
                )

            # Segment divider
            if idx > 0:
                painter.setPen(QColor(255, 255, 255, 200) if is_glass else QColor("#07090f"))
                painter.drawLine(x, 0, x, rect.height())

        painter.setPen(QColor(148, 163, 184, 170) if is_glass else QColor(0, 240, 255, 140))
        painter.drawRect(rect.adjusted(0, 0, -1, -1))


class ActiveDownloadView(QWidget):
    """Single-screen embedded view for monitoring a single active download."""

    back_requested = Signal()

    def __init__(self, engine: DownloadEngine, parent=None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.task_id: str | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        layout = QVBoxLayout()
        outer.addWidget(scroll_body(layout))
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Header row with Back button + large HUD percent readout (inspired by idea.jpg)
        header_row = QHBoxLayout()
        self.back_btn = CyberButton("<<< ALL DOWNLOADS", self, variant="cyan")
        self.back_btn.setMinimumWidth(165)
        self.back_btn.clicked.connect(self.back_requested.emit)
        self.title_label = QLabel("LOADING...")
        self.title_label.setStyleSheet("font-size: 18px; font-weight: 800; color: #fcee0a;")
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.setWordWrap(True)
        self.big_pct_label = QLabel("0%")
        self.big_pct_label.setStyleSheet(
            "font-size: 28px; font-weight: 900; color: #e5ff44; letter-spacing: 2px;"
        )
        header_row.addWidget(self.back_btn)
        header_row.addSpacing(12)
        header_row.addWidget(self.title_label, 1)
        header_row.addWidget(self.big_pct_label)
        layout.addLayout(header_row)

        # Info form inside a notched dot-matrix Cyberpunk HUD card / Pure Glass card
        self.info_card = CyberHudCard(self, accent_left="#00f0ff", accent_right="#ffb800")
        self.info_form = QFormLayout(self.info_card)
        self.info_form.setContentsMargins(18, 16, 18, 18)
        self.info_form.setSpacing(8)

        self.url_label = QLabel()
        self.url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.url_label.setTextFormat(Qt.TextFormat.PlainText)
        self.url_label.setWordWrap(True)
        self.url_label.setMaximumHeight(self.url_label.fontMetrics().lineSpacing() * 3)
        self.url_label.setStyleSheet("color: #00f0ff;")
        self.info_form.addRow("URL:", self.url_label)

        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        self.info_form.addRow("Status:", self.status_label)

        self.size_label = QLabel()
        self.info_form.addRow("File Size:", self.size_label)

        self.downloaded_label = QLabel()
        self.info_form.addRow("Downloaded:", self.downloaded_label)

        self.speed_label = QLabel()
        self.speed_label.setStyleSheet("color: #fcee0a; font-weight: 800;")
        self.info_form.addRow("Transfer Rate:", self.speed_label)

        self.eta_label = QLabel()
        self.info_form.addRow("Time Left:", self.eta_label)

        self.resume_label = QLabel()
        self.info_form.addRow("Resume Capability:", self.resume_label)

        layout.addWidget(self.info_card)

        # Overall Cyberpunk HUD loading bar (modeled on loading.png)
        self.progress_bar = CyberLoadingBar(self)
        layout.addWidget(self.progress_bar)

        # Visual segment bar + connection details inside a CyberHudCard
        self.seg_group = CyberHudCard(self, accent_left="#38ef7d", accent_right="#00f0ff")
        seg_layout = QVBoxLayout(self.seg_group)
        seg_layout.setContentsMargins(16, 14, 16, 16)
        seg_layout.setSpacing(8)
        self.seg_hdr = QLabel(">>> CONNECTION SEGMENTS")
        self.seg_hdr.setStyleSheet("color: #e5ff44; font-weight: 800; font-size: 12px;")
        seg_layout.addWidget(self.seg_hdr)
        self.segment_bar = SegmentBarWidget(height=30)
        seg_layout.addWidget(self.segment_bar)

        self.seg_table = QTableWidget(0, 4)
        self.seg_table.setHorizontalHeaderLabels(["Conn #", "Downloaded", "Status", "Speed"])
        self.seg_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.seg_table.verticalHeader().setVisible(False)
        self.seg_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        seg_layout.addWidget(self.seg_table, 1)

        layout.addWidget(self.seg_group, 1)

        # Action buttons
        btn_row = QHBoxLayout()
        self.open_folder_btn = CyberButton("OPEN FOLDER", self, variant="cyan")
        self.open_folder_btn.setMinimumWidth(130)
        self.open_folder_btn.clicked.connect(self._on_open_folder)
        btn_row.addWidget(self.open_folder_btn)
        btn_row.addStretch()

        self.pause_resume_btn = CyberButton("PAUSE", self, variant="primary")
        self.pause_resume_btn.setMinimumWidth(115)
        self.pause_resume_btn.clicked.connect(self._on_pause_resume)

        self.cancel_btn = CyberButton("CANCEL", self, variant="danger")
        self.cancel_btn.setMinimumWidth(115)
        self.cancel_btn.clicked.connect(self._on_cancel)

        btn_row.addWidget(self.pause_resume_btn)
        btn_row.addWidget(self.cancel_btn)
        layout.addLayout(btn_row)

    def set_theme_mode(self, mode: str) -> None:
        is_glass = mode == "light_glass"
        self.info_card.set_theme_mode(mode)
        self.seg_group.set_theme_mode(mode)
        self.segment_bar.set_theme_mode(mode)
        self.progress_bar.set_theme_mode(mode)
        for btn in (self.back_btn, self.open_folder_btn, self.pause_resume_btn, self.cancel_btn):
            btn.set_theme_mode(mode)
        if is_glass:
            self.title_label.setStyleSheet("font-size: 18px; font-weight: 700; color: #0f172a;")
            self.big_pct_label.setStyleSheet("font-size: 28px; font-weight: 800; color: #0284c7;")
            self.url_label.setStyleSheet("color: #0284c7;")
            self.speed_label.setStyleSheet("color: #059669; font-weight: 700;")
            self.seg_hdr.setText("CONNECTION SEGMENTS")
            self.seg_hdr.setStyleSheet("color: #334155; font-weight: 700; font-size: 12px;")
        else:
            self.title_label.setStyleSheet("font-size: 18px; font-weight: 800; color: #fcee0a;")
            self.big_pct_label.setStyleSheet("font-size: 28px; font-weight: 900; color: #e5ff44; letter-spacing: 2px;")
            self.url_label.setStyleSheet("color: #00f0ff;")
            self.speed_label.setStyleSheet("color: #fcee0a; font-weight: 800;")
            self.seg_hdr.setText(">>> CONNECTION SEGMENTS")
            self.seg_hdr.setStyleSheet("color: #e5ff44; font-weight: 800; font-size: 12px;")

    def set_task(self, task: DownloadTask) -> None:
        self.task_id = task.id
        self.url_label.setText(self.url_label.fontMetrics().elidedText(
            task.url, Qt.TextElideMode.ElideMiddle, max(300, self.width() - 240)))
        self.refresh(task)

    def refresh(self, task: DownloadTask) -> None:
        if task.id != self.task_id:
            return

        self.title_label.setText(task.filename)
        self.big_pct_label.setText(f"{int(task.progress_percent):02d}%")
        if task.status == DownloadStatus.ERROR and task.error_message:
            self.status_label.setText(f"Error: {task.error_message}")
        else:
            self.status_label.setText(task.status.value)
        self.size_label.setText(format_bytes(task.total_size) if task.total_size > 0 else "Unknown")
        self.downloaded_label.setText(
            f"{format_bytes(task.downloaded_size)} ({task.progress_percent:.1f}%)"
        )
        self.speed_label.setText(format_speed(task.speed_bps))
        self.eta_label.setText(format_eta(task.eta_seconds))
        self.resume_label.setText("Yes" if task.supports_range else "No")

        is_completed = task.status == DownloadStatus.COMPLETED
        is_active = task.status in (
            DownloadStatus.DOWNLOADING,
            DownloadStatus.CONNECTING,
        )
        pct = 100.0 if is_completed else task.progress_percent
        conn_count = len(task.segments) if task.segments else task.num_connections
        self.progress_bar.set_state(
            percent=pct,
            badge_text=f"{conn_count:02d}",
            is_downloading=(task.status == DownloadStatus.DOWNLOADING),
            label_text=f"TRANSFER INDICATOR // {task.status.value.upper()}",
        )

        self.segment_bar.set_segments(task.segments)

        if self.seg_table.rowCount() != len(task.segments):
            self.seg_table.setRowCount(len(task.segments))
        for row, seg in enumerate(task.segments):
            self.seg_table.setItem(row, 0, QTableWidgetItem(f"#{seg.index + 1}"))
            dl_text = (
                f"{format_bytes(seg.downloaded_bytes)} / {format_bytes(seg.total_bytes)}"
                if seg.total_bytes > 0
                else format_bytes(seg.downloaded_bytes)
            )
            self.seg_table.setItem(row, 1, QTableWidgetItem(dl_text))
            self.seg_table.setItem(row, 2, QTableWidgetItem(seg.status))
            self.seg_table.setItem(row, 3, QTableWidgetItem(format_speed(seg.speed_bps)))

        self.info_form.setRowVisible(self.speed_label, not is_completed)
        self.info_form.setRowVisible(self.eta_label, not is_completed)
        self.pause_resume_btn.setVisible(not is_completed)
        self.cancel_btn.setVisible(not is_completed)
        self.pause_resume_btn.setText("Start" if task.status == DownloadStatus.QUEUED else "Pause" if is_active else "Resume")

    def _on_pause_resume(self) -> None:
        if not self.task_id:
            return
        task = self.engine.tasks.get(self.task_id)
        if not task:
            return
        if task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING):
            self.engine.pause_download(self.task_id)
        else:
            self.engine.start_download(self.task_id)

    def _on_cancel(self) -> None:
        if self.task_id:
            self.engine.cancel_download(self.task_id, delete_files=False)
        self.back_requested.emit()

    def _on_open_folder(self) -> None:
        if not self.task_id:
            return
        task = self.engine.tasks.get(self.task_id)
        if task:
            QDesktopServices.openUrl(QUrl.fromLocalFile(task.save_dir))


class DownloadProgressDialog(QDialog):
    """Live progress window for an individual DownloadTask."""

    def __init__(self, engine: DownloadEngine, task: DownloadTask, parent=None) -> None:
        super().__init__(parent)
        self.engine = engine
        self.task_id = task.id

        self.setWindowTitle(f"Downloading {task.filename}")
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Info form
        info_form = QFormLayout()
        info_form.setSpacing(6)

        self.url_label = QLabel(task.url)
        self.url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.url_label.setTextFormat(Qt.TextFormat.PlainText)
        self.url_label.setWordWrap(True)
        self.url_label.setMaximumHeight(self.url_label.fontMetrics().lineSpacing() * 3)
        info_form.addRow("URL:", self.url_label)

        self.status_label = QLabel()
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)
        info_form.addRow("Status:", self.status_label)

        self.size_label = QLabel()
        info_form.addRow("File Size:", self.size_label)

        self.downloaded_label = QLabel()
        info_form.addRow("Downloaded:", self.downloaded_label)

        self.speed_label = QLabel()
        info_form.addRow("Transfer Rate:", self.speed_label)

        self.eta_label = QLabel()
        info_form.addRow("Time Left:", self.eta_label)

        self.resume_label = QLabel()
        info_form.addRow("Resume Capability:", self.resume_label)

        layout.addLayout(info_form)

        # Overall Cyberpunk HUD loading bar (modeled on loading.png)
        self.progress_bar = CyberLoadingBar(self)
        layout.addWidget(self.progress_bar)

        # Visual segment bar + connection details inside a CyberHudCard
        seg_group = CyberHudCard(self, accent_left="#38ef7d", accent_right="#00f0ff")
        seg_layout = QVBoxLayout(seg_group)
        seg_layout.setContentsMargins(14, 12, 14, 14)
        seg_layout.setSpacing(8)
        seg_hdr = QLabel(">>> CONNECTION SEGMENTS")
        seg_hdr.setStyleSheet("color: #e5ff44; font-weight: 800; font-size: 12px;")
        seg_layout.addWidget(seg_hdr)
        self.segment_bar = SegmentBarWidget(height=30)
        seg_layout.addWidget(self.segment_bar)

        self.seg_table = QTableWidget(0, 4)
        self.seg_table.setHorizontalHeaderLabels(["Conn #", "Downloaded", "Status", "Speed"])
        self.seg_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.seg_table.verticalHeader().setVisible(False)
        self.seg_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.seg_table.setMaximumHeight(160)
        seg_layout.addWidget(self.seg_table)

        layout.addWidget(seg_group)

        # Buttons
        btn_row = QHBoxLayout()
        self.open_file_btn = QPushButton("Open File")
        self.open_file_btn.clicked.connect(self._on_open_file)
        self.open_file_btn.setVisible(False)

        self.open_folder_btn = QPushButton("Open Folder")
        self.open_folder_btn.clicked.connect(self._on_open_folder)

        btn_row.addWidget(self.open_file_btn)
        btn_row.addWidget(self.open_folder_btn)
        btn_row.addStretch()

        self.pause_resume_btn = QPushButton("Pause")
        self.pause_resume_btn.clicked.connect(self._on_pause_resume)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("dangerBtn")
        self.cancel_btn.clicked.connect(self._on_cancel)

        self.close_btn = QPushButton("Hide")
        self.close_btn.clicked.connect(self.hide)

        btn_row.addWidget(self.pause_resume_btn)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row)

        self.refresh(task)

    def refresh(self, task: DownloadTask) -> None:
        if task.id != self.task_id:
            return

        self.setWindowTitle(f"{task.progress_percent:.1f}% - {task.filename}")
        if task.status == DownloadStatus.ERROR and task.error_message:
            self.status_label.setText(f"Error: {task.error_message}")
        else:
            self.status_label.setText(task.status.value)
        self.size_label.setText(format_bytes(task.total_size) if task.total_size > 0 else "Unknown")
        self.downloaded_label.setText(
            f"{format_bytes(task.downloaded_size)} ({task.progress_percent:.1f}%)"
        )
        self.speed_label.setText(format_speed(task.speed_bps))
        self.eta_label.setText(format_eta(task.eta_seconds))
        self.resume_label.setText("Yes" if task.supports_range else "No")

        if task.total_size > 0:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(int(task.progress_percent))
        elif task.status == DownloadStatus.COMPLETED:
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(100)
        elif task.status == DownloadStatus.DOWNLOADING:
            self.progress_bar.setRange(0, 0)  # Indeterminate

        self.segment_bar.set_segments(task.segments)

        # Update segment table
        if self.seg_table.rowCount() != len(task.segments):
            self.seg_table.setRowCount(len(task.segments))
        for row, seg in enumerate(task.segments):
            self.seg_table.setItem(row, 0, QTableWidgetItem(f"#{seg.index + 1}"))
            dl_text = (
                f"{format_bytes(seg.downloaded_bytes)} / {format_bytes(seg.total_bytes)}"
                if seg.total_bytes > 0
                else format_bytes(seg.downloaded_bytes)
            )
            self.seg_table.setItem(row, 1, QTableWidgetItem(dl_text))
            self.seg_table.setItem(row, 2, QTableWidgetItem(seg.status))
            self.seg_table.setItem(row, 3, QTableWidgetItem(format_speed(seg.speed_bps)))

        # Button states
        is_completed = task.status == DownloadStatus.COMPLETED
        is_active = task.status in (
            DownloadStatus.DOWNLOADING,
            DownloadStatus.CONNECTING,
        )
        self.open_file_btn.setVisible(is_completed)
        self.pause_resume_btn.setVisible(not is_completed)
        self.cancel_btn.setVisible(not is_completed)
        self.pause_resume_btn.setText("Start" if task.status == DownloadStatus.QUEUED else "Pause" if is_active else "Resume")
        self.close_btn.setText("Close" if is_completed else "Hide")

    def _on_pause_resume(self) -> None:
        task = self.engine.tasks.get(self.task_id)
        if not task:
            return
        if task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING):
            self.engine.pause_download(self.task_id)
        else:
            self.engine.start_download(self.task_id)

    def _on_cancel(self) -> None:
        self.engine.cancel_download(self.task_id, delete_files=False)
        self.close()

    def _on_open_file(self) -> None:
        task = self.engine.tasks.get(self.task_id)
        if task and task.target_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(task.target_path)))

    def _on_open_folder(self) -> None:
        task = self.engine.tasks.get(self.task_id)
        if task:
            QDesktopServices.openUrl(QUrl.fromLocalFile(task.save_dir))


class DownloadFinishedDialog(QDialog):
    """Frameless Cyberpunk / White-Glass completion & security scan dialog."""

    def __init__(
        self,
        task: DownloadTask,
        report: SecurityReport,
        theme_mode: str = "cyberpunk",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.action_taken = "close"  # "open_file" | "open_folder" | "delete" | "close"
        is_light = theme_mode == "light_glass"

        self.setWindowTitle("Download Finished")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Dialog
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumWidth(360)
        self.setSizeGripEnabled(True)
        self.resize(660, 400)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        bezel = CyberBezelFrame(self, cut=16, is_dialog=True, theme_mode=theme_mode)
        outer.addWidget(bezel)

        bezel_layout = QVBoxLayout(bezel)
        bezel_layout.setContentsMargins(6, 4, 6, 12)
        bezel_layout.setSpacing(10)

        if report.level == "DANGER":
            title_txt = "ALERT // SECURITY THREAT DETECTED"
        elif report.level == "CAUTION":
            title_txt = "DOWNLOAD COMPLETE // CAUTION"
        else:
            title_txt = "DOWNLOAD COMPLETE // VERIFIED CLEAN"

        bezel_layout.addWidget(
            CyberTitleBar(self, title=title_txt, dialog_mode=True, theme_mode=theme_mode)
        )

        body = QVBoxLayout()
        body.setContentsMargins(14, 4, 14, 4)
        body.setSpacing(12)
        bezel_layout.addWidget(scroll_body(body), 1)

        card = CyberHudCard(self, accent_left="#00f0ff", accent_right="#e5ff44", theme_mode=theme_mode)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 16)
        card_layout.setSpacing(8)

        file_lbl = QLabel(task.filename)
        file_lbl.setTextFormat(Qt.TextFormat.PlainText)
        file_lbl.setWordWrap(True)
        file_lbl.setStyleSheet(
            f"font-size: 16px; font-weight: 800; color: {'#0f172a' if is_light else '#fcee0a'};"
        )
        card_layout.addWidget(file_lbl)

        if is_light:
            sec_colors = {"SAFE": "#059669", "CAUTION": "#d97706", "DANGER": "#dc2626"}
        else:
            sec_colors = {"SAFE": "#00ff9d", "CAUTION": "#e5ff44", "DANGER": "#ff003c"}
        sec_col = sec_colors.get(report.level, "#00f0ff")

        sec_lbl = QLabel(f"[{report.level}] {report.summary}")
        sec_lbl.setTextFormat(Qt.TextFormat.PlainText)
        sec_lbl.setWordWrap(True)
        sec_lbl.setStyleSheet(f"font-weight: 700; color: {sec_col};")
        card_layout.addWidget(sec_lbl)

        detail_lines = [f"Saved to: {task.target_path}"]
        if report.defender_status:
            detail_lines.append(report.defender_status)
        if report.sha256:
            detail_lines.append(f"SHA-256: {report.sha256[:32]}...")
        if report.warnings:
            detail_lines.extend(f"• {w}" for w in report.warnings)

        details_lbl = QLabel("\n".join(detail_lines))
        details_lbl.setTextFormat(Qt.TextFormat.PlainText)
        details_lbl.setWordWrap(True)
        details_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details_lbl.setStyleSheet(
            f"font-size: 12px; color: {'#334155' if is_light else '#9bb4cc'};"
        )
        card_layout.addWidget(details_lbl)
        body.addWidget(card)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        if report.level != "DANGER":
            open_file_btn = CyberButton("OPEN FILE", self, variant="primary", theme_mode=theme_mode)
            open_file_btn.setMinimumWidth(115)
            open_file_btn.clicked.connect(lambda: self._finish("open_file"))
            btn_row.addWidget(open_file_btn)

        open_folder_btn = CyberButton("OPEN FOLDER", self, variant="cyan", theme_mode=theme_mode)
        open_folder_btn.setMinimumWidth(125)
        open_folder_btn.clicked.connect(lambda: self._finish("open_folder"))
        btn_row.addWidget(open_folder_btn)

        if report.level in ("DANGER", "CAUTION"):
            del_btn = CyberButton("DELETE FILE", self, variant="danger", theme_mode=theme_mode)
            del_btn.setMinimumWidth(115)
            del_btn.clicked.connect(lambda: self._finish("delete"))
            btn_row.addWidget(del_btn)

        close_btn = CyberButton("CLOSE", self, variant="cyan", theme_mode=theme_mode)
        close_btn.setMinimumWidth(95)
        close_btn.clicked.connect(lambda: self._finish("close"))
        btn_row.addWidget(close_btn)

        body.addLayout(btn_row)

    def _finish(self, action: str) -> None:
        self.action_taken = action
        self.accept()
