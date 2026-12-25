"""Cyberpunk Game HUD QSS theme with neon cyan, cyber yellow, and sharp bezels."""

APP_STYLESHEET = """
* {
    font-family: "Bahnschrift", "Agency FB", "Segoe UI", sans-serif;
}

QMainWindow, QDialog {
    background-color: #07090f;
    color: #e2f1ff;
    font-size: 13px;
}

QLabel {
    color: #e2f1ff;
    background: transparent;
    font-family: "Bahnschrift", "Agency FB", "Segoe UI", sans-serif;
}

QFrame#glassCard {
    background-color: rgba(13, 18, 30, 0.88);
    border: 1px solid rgba(0, 240, 255, 0.35);
    border-top: 2px solid #00f0ff;
    border-radius: 0px;
}

QToolBar {
    background-color: transparent;
    border: none;
    spacing: 8px;
    padding: 4px 8px;
}

QToolButton {
    background-color: rgba(12, 18, 30, 0.90);
    color: #00f0ff;
    border: 1px solid rgba(0, 240, 255, 0.40);
    border-left: 3px solid #00f0ff;
    border-right: 2px solid #ffb800;
    border-radius: 0px;
    padding: 6px 13px;
    font-weight: 700;
}

QToolButton:hover {
    background-color: rgba(229, 255, 68, 0.16);
    border-color: #e5ff44;
    border-left: 3px solid #e5ff44;
    border-right: 2px solid #00f0ff;
    color: #e5ff44;
}

QToolButton:pressed {
    background-color: #e5ff44;
    color: #07090f;
}

QToolButton:disabled {
    color: #3b475e;
    background-color: rgba(12, 16, 26, 0.45);
    border-color: rgba(0, 240, 255, 0.14);
    border-left: 3px solid rgba(0, 240, 255, 0.18);
    border-right: 2px solid rgba(255, 184, 0, 0.14);
}

QTreeWidget {
    background-color: transparent;
    border: none;
    padding: 6px;
    outline: none;
    show-decoration-selected: 0;
}

QTreeWidget::branch {
    width: 0px;
    background: transparent;
    border: none;
    image: none;
}

QTreeWidget::branch:selected {
    background: transparent;
}

QTreeWidget::item {
    padding: 8px 10px;
    border-radius: 0px;
    margin: 2px 0;
    color: #9bb4cc;
}

QTreeWidget::item:selected {
    background-color: rgba(0, 240, 255, 0.18);
    border-left: 3px solid #fcee0a;
    color: #fcee0a;
    font-weight: 700;
}

QTreeWidget::item:hover:!selected {
    background-color: rgba(0, 240, 255, 0.08);
    color: #00f0ff;
}

QTableWidget {
    background-color: transparent;
    alternate-background-color: rgba(0, 240, 255, 0.03);
    border: none;
    gridline-color: transparent;
    selection-background-color: rgba(0, 240, 255, 0.14);
    selection-color: #e5ff44;
    outline: none;
}

QTableWidget::item {
    padding: 8px 10px;
    color: #d6e8ff;
    border-bottom: 1px solid rgba(0, 240, 255, 0.10);
}

QTableWidget::item:selected {
    background-color: rgba(0, 240, 255, 0.16);
    color: #e5ff44;
}

QHeaderView {
    background-color: transparent;
}

QHeaderView::section {
    background-color: rgba(0, 240, 255, 0.06);
    color: #00f0ff;
    padding: 8px 10px;
    border: none;
    border-right: 1px solid rgba(0, 240, 255, 0.15);
    border-bottom: 2px solid #e5ff44;
    font-weight: 700;
    font-size: 12px;
}

QLineEdit, QSpinBox, QComboBox {
    background-color: rgba(7, 10, 18, 0.90);
    color: #00f0ff;
    border: 1px solid rgba(0, 240, 255, 0.42);
    border-left: 3px solid #00f0ff;
    border-radius: 0px;
    padding: 7px 10px;
    selection-background-color: #e5ff44;
    selection-color: #07090f;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #e5ff44;
    border-left: 3px solid #e5ff44;
    background-color: rgba(12, 18, 32, 0.95);
    color: #ffffff;
}

QComboBox QAbstractItemView {
    background-color: #0b0f1a;
    color: #00f0ff;
    border: 1px solid #fcee0a;
    selection-background-color: rgba(252, 238, 10, 0.22);
    selection-color: #fcee0a;
}

QPushButton {
    background-color: rgba(12, 18, 30, 0.92);
    color: #00f0ff;
    border: 1px solid rgba(0, 240, 255, 0.45);
    border-left: 3px solid #00f0ff;
    border-right: 2px solid #ffb800;
    border-radius: 0px;
    padding: 7px 15px;
    font-weight: 700;
}

QPushButton:hover {
    background-color: rgba(0, 240, 255, 0.18);
    border-color: #e5ff44;
    border-left: 3px solid #e5ff44;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #00f0ff;
    color: #07090f;
}

QPushButton#hudBtn {
    background-color: rgba(14, 20, 34, 0.90);
    color: #00f0ff;
    border: 1px solid rgba(0, 240, 255, 0.40);
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QPushButton#hudBtn:checked {
    background-color: #fcee0a;
    border-color: #fcee0a;
    color: #07090f;
}

QPushButton#hudCloseBtn {
    background-color: rgba(255, 0, 60, 0.22);
    color: #ff4d79;
    border: 1px solid #ff003c;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QPushButton#hudCloseBtn:hover {
    background-color: #ff003c;
    color: #ffffff;
}

QPushButton#primaryBtn {
    background-color: #fcee0a;
    border: 1px solid #fcee0a;
    color: #07090f;
    font-weight: 800;
}

QPushButton#primaryBtn:hover {
    background-color: #fff54d;
    color: #07090f;
}

QPushButton#dangerBtn {
    background-color: rgba(255, 0, 60, 0.20);
    border: 1px solid #ff003c;
    color: #ff668a;
}

QPushButton#dangerBtn:hover {
    background-color: #ff003c;
    color: #ffffff;
}

QProgressBar {
    background-color: #080b12;
    border: 1px solid rgba(0, 240, 255, 0.45);
    border-radius: 0px;
    text-align: center;
    color: #ffffff;
    font-weight: 800;
    min-height: 20px;
}

QProgressBar::chunk {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #00f0ff,
        stop: 0.75 #00b8ff,
        stop: 1 #fcee0a
    );
    border-radius: 0px;
}

QGroupBox {
    background-color: rgba(11, 15, 26, 0.88);
    border: 1px solid rgba(0, 240, 255, 0.30);
    border-top: 2px solid #fcee0a;
    border-radius: 0px;
    margin-top: 12px;
    padding: 14px 12px 12px 12px;
    font-weight: 700;
    color: #00f0ff;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #fcee0a;
}

QMenu {
    background-color: #0a0e18;
    color: #00f0ff;
    border: 1px solid #00f0ff;
    border-radius: 0px;
    padding: 4px;
}

QMenu::item {
    padding: 7px 22px 7px 14px;
}

QMenu::item:selected {
    background-color: rgba(252, 238, 10, 0.20);
    color: #fcee0a;
}

QStatusBar {
    background-color: transparent;
    color: #00f0ff;
    border-top: 1px solid rgba(0, 240, 255, 0.28);
    padding: 4px 36px 4px 18px;
}

QCheckBox {
    color: #e2f1ff;
    spacing: 8px;
}

QScrollBar:vertical {
    background: #07090f;
    width: 10px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: rgba(0, 240, 255, 0.38);
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #fcee0a;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""

LIGHT_GLASS_STYLESHEET = """
* {
    font-family: "Bahnschrift", "Agency FB", "Segoe UI", sans-serif;
}

QMainWindow, QDialog {
    background-color: rgba(244, 248, 255, 0.90);
    color: #0f172a;
    font-size: 13px;
}

QLabel {
    color: #0f172a;
    background: transparent;
}

QFrame#glassCard {
    background-color: rgba(255, 255, 255, 0.72);
    border: 1px solid rgba(2, 132, 199, 0.35);
    border-top: 2px solid #0284c7;
    border-radius: 0px;
}

QToolBar {
    background-color: transparent;
    border: none;
    spacing: 8px;
    padding: 4px 8px;
}

QTreeWidget {
    background-color: transparent;
    border: none;
    padding: 6px;
    outline: none;
    show-decoration-selected: 0;
}

QTreeWidget::branch {
    width: 0px;
    background: transparent;
    border: none;
    image: none;
}

QTreeWidget::branch:selected {
    background: transparent;
}

QTreeWidget::item {
    padding: 8px 10px;
    border-radius: 0px;
    margin: 2px 0;
    color: #1e293b;
}

QTreeWidget::item:selected {
    background-color: rgba(2, 132, 199, 0.16);
    border-left: 3px solid #ea580c;
    color: #0284c7;
    font-weight: 700;
}

QTreeWidget::item:hover:!selected {
    background-color: rgba(255, 255, 255, 0.55);
    color: #0284c7;
}

QTableWidget {
    background-color: transparent;
    alternate-background-color: rgba(2, 132, 199, 0.03);
    border: none;
    gridline-color: transparent;
    selection-background-color: rgba(2, 132, 199, 0.14);
    selection-color: #0f172a;
    outline: none;
}

QTableWidget::item {
    padding: 8px 10px;
    color: #0f172a;
    border-bottom: 1px solid rgba(2, 132, 199, 0.12);
}

QTableWidget::item:selected {
    background-color: rgba(2, 132, 199, 0.15);
    color: #0284c7;
}

QHeaderView {
    background-color: transparent;
}

QHeaderView::section {
    background-color: rgba(2, 132, 199, 0.07);
    color: #0284c7;
    padding: 8px 10px;
    border: none;
    border-right: 1px solid rgba(2, 132, 199, 0.15);
    border-bottom: 2px solid #ea580c;
    font-weight: 700;
    font-size: 12px;
}

QLineEdit, QSpinBox, QComboBox {
    background-color: rgba(255, 255, 255, 0.85);
    color: #0f172a;
    border: 1px solid rgba(2, 132, 199, 0.40);
    border-left: 3px solid #0284c7;
    border-radius: 0px;
    padding: 7px 10px;
    selection-background-color: #0284c7;
    selection-color: #ffffff;
}

QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border-color: #ea580c;
    border-left: 3px solid #ea580c;
    background-color: rgba(255, 255, 255, 0.98);
}

QComboBox QAbstractItemView {
    background-color: rgba(255, 255, 255, 0.96);
    color: #0f172a;
    border: 1px solid rgba(148, 163, 184, 0.5);
    selection-background-color: rgba(2, 132, 199, 0.18);
    selection-color: #0f172a;
}

QPushButton {
    background-color: rgba(255, 255, 255, 0.72);
    color: #0f172a;
    border: 1px solid rgba(148, 163, 184, 0.45);
    border-radius: 8px;
    padding: 7px 15px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: rgba(255, 255, 255, 0.95);
    border-color: #0284c7;
    color: #0284c7;
}

QPushButton#hudBtn {
    background-color: rgba(255, 255, 255, 0.68);
    color: #0f172a;
    border: 1px solid rgba(148, 163, 184, 0.45);
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QPushButton#hudBtn:checked {
    background-color: #0284c7;
    border-color: #0284c7;
    color: #ffffff;
}

QPushButton#hudCloseBtn {
    background-color: rgba(239, 68, 68, 0.14);
    color: #dc2626;
    border: 1px solid rgba(239, 68, 68, 0.40);
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QPushButton#hudCloseBtn:hover {
    background-color: #ef4444;
    color: #ffffff;
}

QPushButton#primaryBtn {
    background-color: #0284c7;
    border: 1px solid #0284c7;
    color: #ffffff;
    font-weight: 700;
}

QPushButton#primaryBtn:hover {
    background-color: #0369a1;
}

QPushButton#dangerBtn {
    background-color: rgba(239, 68, 68, 0.14);
    border: 1px solid rgba(239, 68, 68, 0.45);
    color: #dc2626;
}

QPushButton#dangerBtn:hover {
    background-color: #ef4444;
    color: #ffffff;
}

QProgressBar {
    background-color: rgba(226, 232, 240, 0.78);
    border: 1px solid rgba(2, 132, 199, 0.45);
    border-radius: 0px;
    text-align: center;
    color: #0f172a;
    font-weight: 800;
    min-height: 20px;
}

QProgressBar::chunk {
    background-color: qlineargradient(
        x1: 0, y1: 0, x2: 1, y2: 0,
        stop: 0 #0284c7,
        stop: 0.75 #0ea5e9,
        stop: 1 #f97316
    );
    border-radius: 0px;
}

QMenu {
    background-color: rgba(255, 255, 255, 0.95);
    color: #0f172a;
    border: 1px solid rgba(148, 163, 184, 0.45);
    border-radius: 10px;
    padding: 6px;
}

QMenu::item {
    padding: 7px 22px 7px 14px;
    border-radius: 6px;
}

QMenu::item:selected {
    background-color: rgba(2, 132, 199, 0.15);
    color: #0284c7;
}

QStatusBar {
    background-color: transparent;
    color: #334155;
    border-top: 1px solid rgba(2, 132, 199, 0.25);
    padding: 4px 36px 4px 18px;
}

QCheckBox {
    color: #0f172a;
    spacing: 8px;
}

QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: rgba(148, 163, 184, 0.45);
    border-radius: 5px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #0284c7;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""


def get_stylesheet(theme: str = "cyberpunk") -> str:
    return LIGHT_GLASS_STYLESHEET if theme == "light_glass" else APP_STYLESHEET
