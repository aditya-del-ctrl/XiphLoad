"""Main IDM-style application window."""

from __future__ import annotations

from collections import deque
import ctypes
import sys

from PySide6.QtCore import QTimer, QEasingCurve, QObject, QProcess, QThread, Qt, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QStyle,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..bridge import ExtensionBridgeServer
from ..engine import DownloadEngine
from ..models import (
    DownloadCategory,
    DownloadStatus,
    DownloadTask,
    format_bytes,
    format_eta,
    format_speed,
)
from ..security import SecurityReport, scan_downloaded_file
from PySide6.QtWidgets import QGridLayout
from .add_dialog import AddDownloadDialog
from .cyber_widgets import (
    CyberBarcodeWidget,
    CyberBezelFrame,
    CyberButton,
    CyberHudCard,
    CyberStripeBar,
    CyberTitleBar,
)
from .progress_dialog import ActiveDownloadView, DownloadFinishedDialog, SegmentBarWidget
from .settings_dialog import SettingsDialog
from .styles import get_stylesheet


class _EngineBridge(QObject):
    """Marshals background engine callbacks onto the Qt GUI thread."""

    task_updated = Signal(object)
    task_completed = Signal(object)
    task_error = Signal(object, str)
    extension_download = Signal(str, str)
    show_window = Signal()


class _ScanWorker(QThread):
    """Runs post-download Windows Defender + magic-byte scan off the GUI thread."""

    scan_finished = Signal(object, object)  # (DownloadTask, SecurityReport)

    def __init__(self, task: DownloadTask, parent=None) -> None:
        super().__init__(parent)
        self.task = task

    def run(self) -> None:
        report = scan_downloaded_file(self.task.target_path)
        self.scan_finished.emit(self.task, report)


class MainWindow(QMainWindow):
    """IDM-inspired main window with category tree, download table, and segment bar."""

    COL_NAME = 0
    COL_SIZE = 1
    COL_STATUS = 2
    COL_PROGRESS = 3
    COL_SPEED = 4
    COL_ETA = 5
    COL_CONNS = 6
    COL_CATEGORY = 7

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("XiphLoad")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(1120, 690)

        self.bridge = _EngineBridge()
        self.bridge.task_updated.connect(self._on_task_updated)
        self.bridge.task_completed.connect(self._on_task_completed)
        self.bridge.task_error.connect(self._on_task_error)
        self.bridge.extension_download.connect(self._on_extension_download)
        self.bridge.show_window.connect(self._restore_from_tray)

        self.engine = DownloadEngine(
            on_task_updated=self.bridge.task_updated.emit,
            on_task_completed=self.bridge.task_completed.emit,
            on_task_error=self.bridge.task_error.emit,
        )
        self.extension_bridge = ExtensionBridgeServer(
            on_download_request=self.bridge.extension_download.emit,
            on_show_request=self.bridge.show_window.emit,
        )
        self._pending_links = deque()
        self._bridge_online = self.extension_bridge.start()

        self._force_quit = False
        self._tray_notified = False
        self._active_add_dialog: AddDownloadDialog | None = None
        self._focused_task_id: str | None = None
        self._active_filter: tuple[str, str] = ("all", "All Downloads")
        self._completions = deque()
        self._completion_dialog = None

        self._build_toolbar()
        self._build_central_ui()
        self._build_status_bar()
        self._populate_table()
        self._setup_selection_animation()
        self._setup_tray_icon()
        self._apply_theme(self.engine.settings.theme)

    def _setup_tray_icon(self) -> None:
        icon = QApplication.windowIcon()
        if icon.isNull():
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown)
        self.tray_icon = QSystemTrayIcon(icon, self)
        self.tray_icon.setToolTip("XiphLoad (Running in Background)")

        tray_menu = QMenu(self)
        act_open = tray_menu.addAction("Open XiphLoad")
        act_open.triggered.connect(self._restore_from_tray)
        act_restart = tray_menu.addAction("Restart")
        act_restart.triggered.connect(self._restart_app)
        tray_menu.addSeparator()
        act_close = tray_menu.addAction("Close")
        act_close.triggered.connect(self._quit_completely)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self._on_tray_activated)
        self.tray_icon.show()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._restore_from_tray()

    def _bring_to_front(self, widget=None) -> None:
        target = widget or self
        if target.isMinimized():
            target.showNormal()
        else:
            target.show()
        target.raise_()
        target.activateWindow()
        if sys.platform == "win32":
            try:
                hwnd = int(target.winId())
                HWND_TOPMOST = -1
                HWND_NOTOPMOST = -2
                SWP_NOMOVE = 0x0002
                SWP_NOSIZE = 0x0001
                SWP_SHOWWINDOW = 0x0040
                u32 = ctypes.windll.user32
                u32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
                u32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
            except Exception:
                pass

    def _restore_from_tray(self) -> None:
        self._bring_to_front(self)
        self._populate_table()
        if self._focused_task_id:
            task = self.engine.tasks.get(self._focused_task_id)
            if task:
                self.active_download_view.refresh(task)

    def _restart_app(self) -> None:
        self._force_quit = True
        self.extension_bridge.stop()
        self.engine.shutdown()
        self.tray_icon.hide()
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        QProcess.startDetached(sys.executable, args)
        QApplication.quit()

    def _quit_completely(self) -> None:
        self._force_quit = True
        self.close()
        QApplication.quit()

    def _setup_selection_animation(self) -> None:
        self._sel_anim = QVariantAnimation(self)
        self._sel_anim.setDuration(280)
        self._sel_anim.setStartValue(140)
        self._sel_anim.setEndValue(52)
        self._sel_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._sel_anim.valueChanged.connect(self._apply_selection_flash)

    def _apply_selection_flash(self, alpha: int) -> None:
        if self.engine.settings.theme == "light_glass":
            self.tree.setStyleSheet(
                f"QTreeWidget::item:selected {{ "
                f"background-color: rgba(2, 132, 199, {min(90, alpha)}); "
                f"border-left: 3px solid #ea580c; color: #075985; font-weight: 700; }}"
            )
        else:
            self.tree.setStyleSheet(
                f"QTreeWidget::item:selected {{ "
                f"background-color: rgba(0, 240, 255, {alpha}); "
                f"border-left: 3px solid #fcee0a; color: #fcee0a; font-weight: 700; }}"
            )

    def _build_toolbar(self) -> None:
        self._toolbar = QWidget()
        self._toolbar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._grid = tb_layout = QGridLayout(self._toolbar)
        tb_layout.setContentsMargins(6, 2, 6, 2)
        tb_layout.setSpacing(8)

        self._toolbar_btns = []

        def _add_btn(label: str, slot, variant: str = "cyan") -> CyberButton:
            btn = CyberButton(label, self, variant=variant)
            btn.setMinimumWidth(96)
            btn.clicked.connect(slot)
            self._toolbar_btns.append(btn)
            return btn

        self.btn_add = _add_btn("+ ADD URL", lambda: self.open_add_dialog(), variant="primary")
        self.btn_resume = _add_btn("RESUME", self._resume_selected)
        self.btn_pause = _add_btn("PAUSE", self._pause_selected)
        self.btn_pause_all = _add_btn("PAUSE ALL", self.engine.pause_all)
        self.btn_delete = _add_btn("DELETE", self._delete_selected, variant="danger")
        self.btn_clear = _add_btn("CLEAR DONE", self._clear_completed)
        self.btn_clean_cache = _add_btn("CLEAN CACHE", self._clean_temp_cache)
        self.btn_settings = _add_btn("CONFIG", self._open_settings)
        self._columns = 0
        self._wrap_toolbar()

    def _wrap_toolbar(self):
        width = max(b.sizeHint().width() for b in self._toolbar_btns) + 8
        columns = next(n for n in (8, 4, 2, 1) if n == 1 or n * width <= self.width() - 64)
        if self._columns != columns:
            self._columns = columns
            for i, button in enumerate(self._toolbar_btns):
                self._grid.removeWidget(button)
                self._grid.addWidget(button, i // columns, i % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "_columns"):
            self._wrap_toolbar()

    def _build_central_ui(self) -> None:
        central = QWidget()
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(10, 10, 10, 6)
        root_layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left category tree
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(0)
        self.tree.setItemsExpandable(False)
        self.tree.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tree.setMinimumWidth(145)
        self.tree.setMaximumWidth(260)

        header_font = QFont()
        header_font.setBold(True)
        header_font.setPointSize(9)

        bold_font = QFont()
        bold_font.setBold(True)

        self.all_item = QTreeWidgetItem(["◈  ALL DOWNLOADS"])
        self.all_item.setFont(0, bold_font)
        self.all_item.setData(0, Qt.ItemDataRole.UserRole, ("all", "All Downloads"))
        self.tree.addTopLevelItem(self.all_item)

        self.status_root = QTreeWidgetItem(["// STATUS"])
        self.status_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.status_root.setFont(0, header_font)
        self._status_children: list[tuple[DownloadStatus, QTreeWidgetItem]] = []
        for st in (
            DownloadStatus.DOWNLOADING,
            DownloadStatus.COMPLETED,
            DownloadStatus.PAUSED,
            DownloadStatus.QUEUED,
            DownloadStatus.ERROR,
        ):
            icons = {
                DownloadStatus.DOWNLOADING: "●",
                DownloadStatus.COMPLETED: "✓",
                DownloadStatus.PAUSED: "❚❚",
                DownloadStatus.QUEUED: "◷",
                DownloadStatus.ERROR: "✕",
            }
            child = QTreeWidgetItem([f"   {icons[st]}  {st.value.upper()}"])
            child.setData(0, Qt.ItemDataRole.UserRole, ("status", st.value))
            self.status_root.addChild(child)
            self._status_children.append((st, child))
        self.tree.addTopLevelItem(self.status_root)

        self.cat_root = QTreeWidgetItem(["// CATEGORIES"])
        self.cat_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.cat_root.setFont(0, header_font)
        cat_icons = {
            DownloadCategory.PROGRAMS: "⚙",
            DownloadCategory.COMPRESSED: "▤",
            DownloadCategory.VIDEOS: "▶",
            DownloadCategory.MUSIC: "♪",
            DownloadCategory.IMAGES: "◈",
            DownloadCategory.DOCUMENTS: "☰",
            DownloadCategory.OTHER: "◫",
        }
        self._cat_children: list[QTreeWidgetItem] = []
        for cat in DownloadCategory:
            icon = cat_icons.get(cat, "•")
            child = QTreeWidgetItem([f"   {icon}  {cat.value.upper()}"])
            child.setData(0, Qt.ItemDataRole.UserRole, ("category", cat.value))
            self.cat_root.addChild(child)
            self._cat_children.append(child)
        self.tree.addTopLevelItem(self.cat_root)

        self.tree.expandAll()
        self.tree.setCurrentItem(self.all_item)
        self.tree.currentItemChanged.connect(self._on_filter_changed)

        self.left_panel = CyberHudCard(self, accent_left="#00f0ff", accent_right="#38ef7d")
        left_layout = QVBoxLayout(self.left_panel)
        left_layout.setContentsMargins(14, 14, 14, 16)
        left_layout.setSpacing(6)
        left_layout.addWidget(self.tree, 1)
        self.barcode_widget = CyberBarcodeWidget()
        left_layout.addWidget(self.barcode_widget)
        splitter.addWidget(self.left_panel)

        # Right table + inspector
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(8)

        self.table_card = CyberHudCard(self, accent_left="#00f0ff", accent_right="#ffb800")
        table_card_layout = QVBoxLayout(self.table_card)
        table_card_layout.setContentsMargins(16, 14, 16, 16)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search downloads by name or URL")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._populate_table)
        search_row = QHBoxLayout()
        search_row.addWidget(self.search, 1)
        self.btn_start_queue = CyberButton("START QUEUE", self, variant="primary")
        self.btn_start_queue.clicked.connect(self.engine.start_queue)
        search_row.addWidget(self.btn_start_queue)
        table_card_layout.addLayout(search_row)
        self.empty_hint = QLabel()
        self.empty_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        table_card_layout.addWidget(self.empty_hint)
        self.table = QTableWidget(0, 8)
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setHorizontalHeaderLabels([
            "FILE NAME",
            "SIZE",
            "STATUS",
            "PROGRESS",
            "SPEED",
            "ETA",
            "PARTS",
            "CATEGORY",
        ])
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.doubleClicked.connect(self._on_row_double_clicked)
        self.table.itemSelectionChanged.connect(self._update_inspector)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(self.COL_NAME, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(self.COL_PROGRESS, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(self.COL_PROGRESS, 150)
        self.table.setColumnWidth(self.COL_SIZE, 95)
        self.table.setColumnWidth(self.COL_STATUS, 125)
        self.table.setColumnWidth(self.COL_SPEED, 105)
        self.table.setColumnWidth(self.COL_ETA, 80)
        self.table.setColumnWidth(self.COL_CONNS, 85)
        self.table.setColumnWidth(self.COL_CATEGORY, 120)

        table_card_layout.addWidget(self.table, 1)
        right_layout.addWidget(self.table_card, 1)

        # Bottom segment inspector inside a notched Cyberpunk HUD / Pure Glass card
        self.inspector_card = CyberHudCard(self, accent_left="#00f0ff", accent_right="#e5ff44")
        inspector_row = QHBoxLayout(self.inspector_card)
        inspector_row.setContentsMargins(16, 12, 16, 14)
        self.inspector_label = QLabel("SELECT A NODE TO INSPECT SEGMENTS")
        self.inspector_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.inspector_label.setTextFormat(Qt.TextFormat.PlainText)
        self.inspector_label.setStyleSheet("color: #00f0ff; font-weight: 600;")
        self.inspector_seg_bar = SegmentBarWidget()
        self.inspector_seg_bar.setMinimumWidth(130)
        inspector_row.addWidget(self.inspector_label, 1)
        inspector_row.addWidget(self.inspector_seg_bar, 1)
        right_layout.addWidget(self.inspector_card)

        splitter.addWidget(right_panel)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        root_layout.addWidget(splitter, 1)

        self.stack = QStackedWidget()
        self.stack.addWidget(central)

        self.active_download_view = ActiveDownloadView(self.engine, parent=self)
        self.active_download_view.back_requested.connect(self._show_all_downloads_screen)
        self.stack.addWidget(self.active_download_view)

        # Outer chamfered Cyberpunk HUD / Pure Glass bezel
        self.bezel = CyberBezelFrame(self, cut=24)
        bezel_layout = QVBoxLayout(self.bezel)
        bezel_layout.setContentsMargins(12, 8, 12, 12)
        bezel_layout.setSpacing(2)

        self.title_bar = CyberTitleBar(self, title="XIPHLOAD // HUD")
        self.title_bar.theme_toggled.connect(self._toggle_theme)
        bezel_layout.addWidget(self.title_bar)

        self.toolbar_card = CyberHudCard(self, accent_left="#00f0ff", accent_right="#e5ff44")
        tb_card_layout = QHBoxLayout(self.toolbar_card)
        tb_card_layout.setContentsMargins(16, 10, 16, 12)
        tb_card_layout.addWidget(self._toolbar)
        bezel_layout.addWidget(self.toolbar_card)

        bezel_layout.addWidget(self.stack, 1)

        self.status_bar = QStatusBar()
        self.status_bar.setSizeGripEnabled(True)
        bezel_layout.addWidget(self.status_bar)

        self.setCentralWidget(self.bezel)

    def _toggle_theme(self) -> None:
        new_theme = "light_glass" if self.engine.settings.theme != "light_glass" else "cyberpunk"
        self.engine.settings.theme = new_theme
        self.engine.storage.save_settings(self.engine.settings)
        self._apply_theme(new_theme)

    def _apply_theme(self, theme: str) -> None:
        is_glass = theme == "light_glass"
        app = QApplication.instance()
        if app:
            app.setStyleSheet(get_stylesheet(theme))

        self.bezel.set_theme_mode(theme)
        self.title_bar.set_theme_mode(theme)
        self.toolbar_card.set_theme_mode(theme)
        self.left_panel.set_theme_mode(theme)
        self.table_card.set_theme_mode(theme)
        self.inspector_card.set_theme_mode(theme)
        self.barcode_widget.set_theme_mode(theme)
        self.inspector_seg_bar.set_theme_mode(theme)
        self.active_download_view.set_theme_mode(theme)
        for btn in [*self._toolbar_btns, self.btn_start_queue]:
            btn.set_theme_mode(theme)

        if is_glass:
            self.all_item.setForeground(0, QColor("#0284c7"))
            self.status_root.setForeground(0, QColor("#475569"))
            self.status_root.setBackground(0, QColor(226, 232, 240, 140))
            self.cat_root.setForeground(0, QColor("#475569"))
            self.cat_root.setBackground(0, QColor(226, 232, 240, 140))
            st_colors = {
                DownloadStatus.DOWNLOADING: "#0284c7",
                DownloadStatus.COMPLETED: "#0284c7",
                DownloadStatus.PAUSED: "#d97706",
                DownloadStatus.QUEUED: "#64748b",
                DownloadStatus.ERROR: "#dc2626",
            }
            for st, item in self._status_children:
                item.setForeground(0, QColor(st_colors[st]))
            for item in self._cat_children:
                item.setForeground(0, QColor("#1e293b"))
            self.inspector_label.setStyleSheet("color: #334155; font-weight: 600;")
        else:
            self.all_item.setForeground(0, QColor("#fcee0a"))
            self.status_root.setForeground(0, QColor("#fcee0a"))
            self.status_root.setBackground(0, QColor("#111829"))
            self.cat_root.setForeground(0, QColor("#00f0ff"))
            self.cat_root.setBackground(0, QColor("#111829"))
            st_colors = {
                DownloadStatus.DOWNLOADING: "#ff4e42",
                DownloadStatus.COMPLETED: "#00f0ff",
                DownloadStatus.PAUSED: "#fcee0a",
                DownloadStatus.QUEUED: "#94a3b8",
                DownloadStatus.ERROR: "#ff003c",
            }
            for st, item in self._status_children:
                item.setForeground(0, QColor(st_colors[st]))
            for item in self._cat_children:
                item.setForeground(0, QColor("#d6e8ff"))
            self.inspector_label.setStyleSheet("color: #00f0ff; font-weight: 600;")

        self._apply_selection_flash(35 if is_glass else 55)
        self._populate_table()

    def _build_status_bar(self) -> None:
        self._update_status_bar()

    def _on_extension_download(self, url: str, filename: str) -> None:
        if self._active_add_dialog is not None:
            self._pending_links.append((url, filename))
            return
        self.open_add_dialog(initial_url=url, initial_filename=filename, from_external=True)

    def _next_link(self) -> None:
        if self._pending_links and not self._force_quit and self._active_add_dialog is None:
            self._on_extension_download(*self._pending_links.popleft())

    def open_add_dialog(
        self,
        initial_url: str = "",
        initial_filename: str = "",
        from_external: bool = False,
    ) -> None:
        if self._active_add_dialog is not None and self._active_add_dialog.isVisible():
            self._bring_to_front(self._active_add_dialog)
            return

        dlg = AddDownloadDialog(
            self.engine,
            initial_url=initial_url,
            parent=self if self.isVisible() else None,
            always_on_top=from_external,
        )
        if initial_filename:
            dlg.filename_edit.setText(initial_filename)
        self._active_add_dialog = dlg
        self._bring_to_front(dlg)
        try:
            accepted = dlg.exec()
        finally:
            self._active_add_dialog = None
            QTimer.singleShot(0, self._next_link)
            dlg.deleteLater()

        if accepted:
            vals = dlg.get_values()
            task = self.engine.add_download(
                url=vals["url"],
                filename=vals["filename"],
                save_dir=vals["save_dir"],
                category=vals["category"],
                num_connections=vals["num_connections"],
                total_size=vals["total_size"],
                supports_range=vals["supports_range"],
                etag=vals["etag"],
                last_modified=vals["last_modified"],
                quality_format=vals["quality_format"],
                start_immediately=vals["start_immediately"],
            )
            self._populate_table()
            if vals["start_immediately"]:
                self._bring_to_front(self)
                self._show_single_download_screen(task)

    def _show_single_download_screen(self, task: DownloadTask) -> None:
        latest = self.engine.tasks.get(task.id, task)
        self._focused_task_id = latest.id
        self.active_download_view.set_task(latest)
        self.stack.setCurrentWidget(self.active_download_view)
        self._update_inspector()

    def _open_active_or_selected_view(self) -> None:
        tid = self._selected_task_id()
        task = self.engine.tasks.get(tid) if tid else None
        if task is None:
            # Fall back to the first active/paused download if nothing is selected
            for t in self.engine.tasks.values():
                if t.status in (
                    DownloadStatus.DOWNLOADING,
                    DownloadStatus.CONNECTING,
                    DownloadStatus.PAUSED,
                    DownloadStatus.QUEUED,
                ):
                    task = t
                    break
        if task is not None:
            self._show_single_download_screen(task)

    def _show_all_downloads_screen(self) -> None:
        self._focused_task_id = None
        self.stack.setCurrentIndex(0)
        self._populate_table()

    def _on_filter_changed(self, current: QTreeWidgetItem | None, _prev) -> None:
        if not current:
            return
        data = current.data(0, Qt.ItemDataRole.UserRole)
        if data:
            self._active_filter = data
            self._sel_anim.stop()
            self._sel_anim.start()
            self._populate_table()

    def _matches_filter(self, task: DownloadTask) -> bool:
        query = self.search.text().strip().casefold()
        if query and query not in task.filename.casefold() and query not in task.url.casefold():
            return False
        kind, value = self._active_filter
        if kind == "all":
            return True
        if kind == "status":
            return task.status.value == value
        if kind == "category":
            return task.category.value == value
        return True

    def _populate_table(self) -> None:
        selected_id = self._selected_task_id()
        tasks = sorted(
            (t for t in self.engine.tasks.values() if self._matches_filter(t)),
            key=lambda t: t.created_at,
            reverse=True,
        )
        is_downloading_filter = self._active_filter == ("status", DownloadStatus.DOWNLOADING.value)
        self.table.setColumnHidden(self.COL_SPEED, not is_downloading_filter)
        self.table.setColumnHidden(self.COL_ETA, not is_downloading_filter)
        self.table.setColumnHidden(self.COL_CONNS, not is_downloading_filter)

        self.empty_hint.setText("No matching downloads" if self.engine.tasks else "Use + ADD URL to start your first download")
        self.empty_hint.setVisible(not tasks)
        self.table.setCurrentCell(-1, -1)
        self.table.setRowCount(len(tasks))
        for row, task in enumerate(tasks):
            self._set_row(row, task)
            if task.id == selected_id:
                self.table.selectRow(row)
        self._update_status_bar()
        self._update_inspector()

    def _set_row(self, row: int, task: DownloadTask) -> None:
        name_item = self.table.item(row, self.COL_NAME)
        if name_item is None:
            name_item = QTableWidgetItem(task.filename)
            self.table.setItem(row, self.COL_NAME, name_item)
        else:
            name_item.setText(task.filename)
        name_item.setToolTip(task.filename)
        name_item.setData(Qt.ItemDataRole.UserRole, task.id)

        bold_font = QFont()
        bold_font.setBold(True)
        is_glass = self.engine.settings.theme == "light_glass"
        name_item.setFont(bold_font)
        name_item.setForeground(QColor("#0f172a" if is_glass else "#ffffff"))

        size_str = format_bytes(task.total_size) if task.total_size > 0 else "Unknown"
        status_str = (
            f"Error: {task.error_message[:40]}"
            if task.status == DownloadStatus.ERROR and task.error_message
            else task.status.value.upper()
        )
        conn_count = len(task.segments) if task.segments else task.num_connections

        is_downloading = task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING)
        speed_str = format_speed(task.speed_bps) if is_downloading else ""
        eta_str = format_eta(task.eta_seconds) if is_downloading else ""

        if is_glass:
            status_colors = {
                DownloadStatus.DOWNLOADING: "#0284c7",
                DownloadStatus.CONNECTING: "#0284c7",
                DownloadStatus.COMPLETED: "#0284c7",
                DownloadStatus.PAUSED: "#d97706",
                DownloadStatus.QUEUED: "#64748b",
                DownloadStatus.ERROR: "#dc2626",
                DownloadStatus.CANCELLED: "#dc2626",
            }
            text_cols = (
                (self.COL_SIZE, size_str, "#475569"),
                (self.COL_STATUS, status_str, status_colors.get(task.status, "#0284c7")),
                (self.COL_SPEED, speed_str, "#ea580c"),
                (self.COL_ETA, eta_str, "#0284c7"),
                (self.COL_CONNS, str(conn_count), "#475569"),
                (self.COL_CATEGORY, task.category.value.upper(), "#475569"),
            )
        else:
            status_colors = {
                DownloadStatus.DOWNLOADING: "#ff4e42",
                DownloadStatus.CONNECTING: "#ff4e42",
                DownloadStatus.COMPLETED: "#00f0ff",
                DownloadStatus.PAUSED: "#fcee0a",
                DownloadStatus.QUEUED: "#94a3b8",
                DownloadStatus.ERROR: "#ff003c",
                DownloadStatus.CANCELLED: "#ff003c",
            }
            text_cols = (
                (self.COL_SIZE, size_str, "#94a3b8"),
                (self.COL_STATUS, status_str, status_colors.get(task.status, "#00f0ff")),
                (self.COL_SPEED, speed_str, "#fcee0a"),
                (self.COL_ETA, eta_str, "#00f0ff"),
                (self.COL_CONNS, str(conn_count), "#cbd5e1"),
                (self.COL_CATEGORY, task.category.value.upper(), "#94a3b8"),
            )
        for col, text, color_hex in text_cols:
            item = self.table.item(row, col)
            if item is None:
                item = QTableWidgetItem(text)
                self.table.setItem(row, col, item)
            else:
                item.setText(text)
            item.setForeground(QColor(color_hex))
            if col in (self.COL_STATUS, self.COL_SPEED):
                item.setFont(bold_font)
            item.setToolTip(task.error_message if col == self.COL_STATUS and task.error_message else text)

        pbar = self.table.cellWidget(row, self.COL_PROGRESS)
        if not isinstance(pbar, CyberStripeBar):
            pbar = CyberStripeBar(theme_mode=self.engine.settings.theme)
            self.table.setCellWidget(row, self.COL_PROGRESS, pbar)
        pbar.set_state(task.progress_percent, task.status.value, theme_mode=self.engine.settings.theme)

    def _find_row_by_task_id(self, task_id: str) -> int:
        for row in range(self.table.rowCount()):
            item = self.table.item(row, self.COL_NAME)
            if item and item.data(Qt.ItemDataRole.UserRole) == task_id:
                return row
        return -1

    def _selected_task_id(self) -> str | None:
        if self._focused_task_id:
            return self._focused_task_id
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, self.COL_NAME)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_task_updated(self, task: DownloadTask) -> None:
        if task.id not in self.engine.tasks:
            return
        # Skip expensive UI repaints when hidden in the system tray
        if not self.isVisible():
            return

        if self._focused_task_id == task.id and self.stack.currentWidget() is self.active_download_view:
            self.active_download_view.refresh(task)
            self._update_inspector()
            self._update_status_bar()
            return

        row = self._find_row_by_task_id(task.id)
        if row >= 0:
            if not self._matches_filter(task):
                self._populate_table()
            else:
                self._set_row(row, task)
        elif self._matches_filter(task):
            self._populate_table()

        if self._selected_task_id() == task.id:
            self._update_inspector()
        self._update_status_bar()

    def _on_task_completed(self, task: DownloadTask) -> None:
        if self._focused_task_id == task.id:
            self._show_all_downloads_screen()
        else:
            self._on_task_updated(task)
        self.status_bar.showMessage(f"Scanning completed file: {task.filename}...", 5000)

        worker = _ScanWorker(task, parent=self)
        worker.scan_finished.connect(self._show_completion_with_scan)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _show_completion_with_scan(self, task: DownloadTask, report: SecurityReport) -> None:
        self.status_bar.showMessage(f"Completed: {task.filename} [{report.level}]", 6000)

        self._completions.append((task, report))
        self._next_completion()

    def _next_completion(self):
        if self._completion_dialog is not None or not self._completions:
            return
        task, report = self._completions.popleft()
        if task.id not in self.engine.tasks:
            QTimer.singleShot(0, self._next_completion)
            return
        dlg = DownloadFinishedDialog(
            task=task,
            report=report,
            theme_mode=self.engine.settings.theme,
            parent=self if self.isVisible() else None,
        )
        self._completion_dialog = dlg
        dlg.finished.connect(lambda _: self._finish_completion(task, dlg))
        dlg.show()

    def _finish_completion(self, task, dlg):
        self._completion_dialog = None
        dlg.deleteLater()
        QTimer.singleShot(0, self._next_completion)

        if dlg.action_taken == "open_file" and task.target_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(task.target_path)))
        elif dlg.action_taken == "open_folder":
            QDesktopServices.openUrl(QUrl.fromLocalFile(task.save_dir))
        elif dlg.action_taken == "delete":
            self.engine.remove_task(task.id, delete_file=True)
            self._populate_table()

    def _on_task_error(self, task: DownloadTask, error: str) -> None:
        self._on_task_updated(task)
        self.status_bar.showMessage(f"Error ({task.filename}): {error}", 6000)

    def _update_inspector(self) -> None:
        tid = self._selected_task_id()
        task = self.engine.tasks.get(tid) if tid else None
        running = (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING, DownloadStatus.QUEUED)
        waiting = bool(task and task.status == DownloadStatus.QUEUED)
        self.btn_resume.setText("START" if waiting else "RESUME")
        self.btn_resume.setEnabled(waiting or bool(task and task.status not in (*running, DownloadStatus.COMPLETED)))
        self.btn_pause.setEnabled(bool(task and task.status in running))
        self.btn_delete.setEnabled(task is not None)
        if not task:
            self.inspector_label.setText("Select a download to inspect segments")
            self.inspector_seg_bar.set_segments([])
            return
        self.inspector_label.setText(
            f"{task.filename}  —  {len(task.segments)} segment(s)  |  {task.save_dir}"
        )
        self.inspector_seg_bar.set_segments(task.segments)

    def _update_status_bar(self) -> None:
        tasks = list(self.engine.tasks.values())
        active = [t for t in tasks if t.status == DownloadStatus.DOWNLOADING]
        self.btn_clear.setEnabled(any(t.status == DownloadStatus.COMPLETED for t in tasks))
        self.btn_start_queue.setEnabled(any(t.status == DownloadStatus.QUEUED for t in tasks))
        self.btn_pause_all.setEnabled(any(t.status in (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING, DownloadStatus.QUEUED) for t in tasks))
        bridge = "Browser bridge ready" if self._bridge_online else "Browser bridge unavailable"
        total_speed = sum(t.speed_bps for t in active)
        self.status_bar.showMessage(
            f"Total: {len(tasks)}  |  Active: {len(active)}  |  Speed: {format_speed(total_speed)}  |  {bridge}"
        )

    def _resume_selected(self) -> None:
        tid = self._selected_task_id()
        if tid:
            self.engine.start_download(tid)

    def _pause_selected(self) -> None:
        tid = self._selected_task_id()
        if tid:
            self.engine.pause_download(tid)

    def _delete_selected(self, delete_file: bool = False) -> None:
        tid = self._selected_task_id()
        if not tid:
            return
        task = self.engine.tasks.get(tid)
        if not task:
            return
        self.engine.remove_task(tid, delete_file=delete_file)
        if self._focused_task_id == tid:
            self._show_all_downloads_screen()
        else:
            self._populate_table()

    def _clear_completed(self) -> None:
        self.engine.clear_completed()
        self._populate_table()

    def _clean_temp_cache(self) -> None:
        has_paused = any(t.status == DownloadStatus.PAUSED for t in self.engine.tasks.values())
        include_paused = False
        if has_paused:
            ans = QMessageBox.question(
                self,
                "Clean Temp Cache",
                "Also remove partial files for PAUSED downloads?\n\n"
                "Yes = Clean all temp files (including paused half-downloads)\n"
                "No = Keep paused downloads, clean only cancelled/leftover temp files",
                QMessageBox.StandardButton.Yes
                | QMessageBox.StandardButton.No
                | QMessageBox.StandardButton.Cancel,
            )
            if ans == QMessageBox.StandardButton.Cancel:
                return
            include_paused = ans == QMessageBox.StandardButton.Yes

        count, freed = self.engine.cleanup_temp_files(include_paused=include_paused)
        self._populate_table()
        if count > 0:
            self.status_bar.showMessage(
                f"Cleaned {count} temp file(s) — freed {format_bytes(freed)}", 6000
            )
        else:
            self.status_bar.showMessage("No leftover temp/cache files found.", 4000)

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.engine.settings, parent=self)
        if dlg.exec():
            self.engine.update_settings(dlg.get_settings())

    def _on_row_double_clicked(self) -> None:
        tid = self._selected_task_id()
        task = self.engine.tasks.get(tid) if tid else None
        if task:
            if task.status == DownloadStatus.COMPLETED and task.target_path.exists():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(task.target_path)))
            else:
                self._show_single_download_screen(task)

    def _show_context_menu(self, pos) -> None:
        tid = self._selected_task_id()
        task = self.engine.tasks.get(tid) if tid else None
        if not task:
            return

        menu = QMenu(self)
        act_prog = menu.addAction("Show Progress Window")
        act_resume = menu.addAction("Resume / Start")
        act_pause = menu.addAction("Pause")
        menu.addSeparator()
        act_open_file = menu.addAction("Open File")
        act_open_folder = menu.addAction("Open Containing Folder")
        act_scan = menu.addAction("Scan File (Defender + Hash)")
        act_copy_url = menu.addAction("Copy URL")
        menu.addSeparator()
        act_delete = menu.addAction("Remove from List")
        act_delete_disk = menu.addAction("Delete Task + File")

        is_done_file = task.status == DownloadStatus.COMPLETED and task.target_path.exists()
        act_open_file.setEnabled(is_done_file)
        act_scan.setEnabled(is_done_file)
        act_resume.setEnabled(task.status != DownloadStatus.COMPLETED)
        act_pause.setEnabled(
            task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING, DownloadStatus.QUEUED)
        )

        chosen = menu.exec(self.table.viewport().mapToGlobal(pos))
        if chosen == act_prog:
            self._show_single_download_screen(task)
        elif chosen == act_resume:
            self.engine.start_download(task.id)
        elif chosen == act_pause:
            self.engine.pause_download(task.id)
        elif chosen == act_open_file:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(task.target_path)))
        elif chosen == act_open_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(task.save_dir))
        elif chosen == act_scan:
            self.status_bar.showMessage(f"Scanning {task.filename}...", 4000)
            worker = _ScanWorker(task, parent=self)
            worker.scan_finished.connect(self._show_completion_with_scan)
            worker.finished.connect(worker.deleteLater)
            worker.start()
        elif chosen == act_copy_url:
            QApplication.clipboard().setText(task.url)
        elif chosen == act_delete:
            self._delete_selected(delete_file=False)
        elif chosen == act_delete_disk:
            self._delete_selected(delete_file=True)

    def closeEvent(self, event) -> None:
        if not self._force_quit and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            return

        self.extension_bridge.stop()
        self.engine.shutdown()
        if hasattr(self, "tray_icon"):
            self.tray_icon.hide()
        super().closeEvent(event)
