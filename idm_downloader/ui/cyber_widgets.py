"""Custom Cyberpunk HUD widgets inspired by sci-fi game HUDs (chamfered bezels, gradient frames, dot-matrix cards, barcode)."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget


def fit_window(window):
    if window.isMaximized() or window.isMinimized() or not window.screen():
        return
    area = window.screen().availableGeometry()
    rect = window.geometry()
    rect.setSize(rect.size().boundedTo(area.size()))
    rect.moveLeft(max(area.left(), min(rect.left(), area.right() - rect.width() + 1)))
    rect.moveTop(max(area.top(), min(rect.top(), area.bottom() - rect.height() + 1)))
    if rect != window.geometry():
        window.setGeometry(rect)


def scroll_body(layout):
    from PySide6.QtWidgets import QScrollArea
    body = QWidget()
    body.setLayout(layout)
    scroll = QScrollArea()
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setWidget(body)
    scroll.setStyleSheet("QScrollArea { background: transparent; }")
    body.setAutoFillBackground(False)
    return scroll


class CyberBezelFrame(QFrame):
    """Frameless container supporting Cyberpunk HUD bezel and Pure Light Glass bezel."""

    def showEvent(self, event):
        super().showEvent(event)
        window = self.window()
        QTimer.singleShot(0, window, lambda: fit_window(window))

    def __init__(
        self,
        parent=None,
        cut: int = 18,
        is_dialog: bool = False,
        theme_mode: str = "cyberpunk",
    ) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.cut = cut
        self.is_dialog = is_dialog
        self.theme_mode = theme_mode

    def _edges(self, point):
        edges = Qt.Edge(0)
        if not self.window().isMaximized():
            if point.x() < 7:
                edges |= Qt.Edge.LeftEdge
            elif point.x() >= self.width() - 7:
                edges |= Qt.Edge.RightEdge
            if point.y() < 7:
                edges |= Qt.Edge.TopEdge
            elif point.y() >= self.height() - 7:
                edges |= Qt.Edge.BottomEdge
        return edges

    def mouseMoveEvent(self, event):
        edges = self._edges(event.position())
        cursor = Qt.CursorShape
        if edges in (Qt.Edge.LeftEdge, Qt.Edge.RightEdge):
            self.setCursor(cursor.SizeHorCursor)
        elif edges in (Qt.Edge.TopEdge, Qt.Edge.BottomEdge):
            self.setCursor(cursor.SizeVerCursor)
        elif edges:
            self.setCursor(cursor.SizeFDiagCursor if edges in (
                Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge
            ) else cursor.SizeBDiagCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def mousePressEvent(self, event):
        edges = self._edges(event.position())
        if edges and event.button() == Qt.MouseButton.LeftButton:
            if self.window().windowHandle().startSystemResize(edges):
                event.accept()
                return
        super().mousePressEvent(event)

    def set_theme_mode(self, mode: str) -> None:
        self.theme_mode = mode
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        is_light = self.theme_mode == "light_glass"

        c1 = max(30, self.cut)  # Primary diagonal corners (top-left, bottom-right)
        c2 = 14                 # Secondary diagonal corners (top-right, bottom-left)

        # Asymmetric Cyberpunk game-menu silhouette (same in both Dark Cyber & White Cyber modes)
        path = QPainterPath()
        path.moveTo(c1, 2)
        path.lineTo(w - c2, 2)
        path.lineTo(w - 2, c2)
        path.lineTo(w - 2, h - c1)
        path.lineTo(w - c1, h - 2)
        path.lineTo(c2, h - 2)
        path.lineTo(2, h - c2)
        path.lineTo(2, c1)
        path.closeSubpath()

        # Frosted white glass fill in light mode, pitch-black HUD fill in dark mode
        painter.fillPath(
            path,
            QColor(244, 248, 255, 232) if is_light else QColor(5, 7, 12, 248),
        )

        # Gradient outer frame
        c_tl = QColor("#0284c7") if is_light else QColor("#00f0ff")
        c_mid = QColor("#0ea5e9") if is_light else QColor("#38ef7d")
        c_br = QColor("#ea580c") if is_light else QColor("#ffb800")
        c_br_glow = QColor("#f97316") if is_light else QColor("#e5ff44")

        grad = QLinearGradient(0, h, w, 0)
        grad.setColorAt(0.0, c_tl)
        grad.setColorAt(0.5, c_mid)
        grad.setColorAt(1.0, c_br)
        painter.setPen(QPen(grad, 2.0))
        painter.drawPath(path)

        # Bold glowing diagonal game-menu edge highlights along the 45-deg corners
        painter.setPen(QPen(c_tl, 3.5))
        painter.drawLine(2, c1 + 18, 2, c1)
        painter.drawLine(2, c1, c1, 2)
        painter.drawLine(c1, 2, c1 + 26, 2)

        painter.setPen(QPen(c_br_glow, 3.5))
        painter.drawLine(w - 2, h - c1 - 18, w - 2, h - c1)
        painter.drawLine(w - 2, h - c1, w - c1, h - 2)
        painter.drawLine(w - c1, h - 2, w - c1 - 26, h - 2)

        # Secondary diagonal accents on top-right & bottom-left
        painter.setPen(QPen(c_br, 2.5))
        painter.drawLine(w - c2, 2, w - 2, c2)
        painter.setPen(QPen(c_tl, 2.5))
        painter.drawLine(2, h - c2, c2, h - 2)

        # Subtle inner second-trace HUD line parallel to the main chamfered corners
        painter.setPen(QPen(QColor(c_tl.red(), c_tl.green(), c_tl.blue(), 110), 1.0))
        painter.drawLine(8, c1 + 4, c1 + 4, 8)
        painter.setPen(QPen(QColor(c_br_glow.red(), c_br_glow.green(), c_br_glow.blue(), 110), 1.0))
        painter.drawLine(w - 8, h - c1 - 4, w - c1 - 4, h - 8)


class CyberHudCard(QFrame):
    """Notched HUD card (Cyberpunk) or Pure Frosted Glass card (Light Glass)."""

    _dot_tiles: dict[str, QPixmap] = {}

    def __init__(
        self,
        parent=None,
        accent_left: str = "#00f0ff",
        accent_right: str = "#ffb800",
        theme_mode: str = "cyberpunk",
    ) -> None:
        super().__init__(parent)
        self.accent_left = accent_left
        self.accent_right = accent_right
        self.theme_mode = theme_mode

    @classmethod
    def _get_dot_tile(cls, mode: str) -> QPixmap:
        tile = cls._dot_tiles.get(mode)
        if tile is None:
            tile = QPixmap(16, 16)
            tile.fill(Qt.GlobalColor.transparent)
            tp = QPainter(tile)
            tp.setPen(QColor(2, 132, 199, 28) if mode == "light_glass" else QColor(0, 240, 255, 22))
            tp.drawPoint(8, 8)
            tp.end()
            cls._dot_tiles[mode] = tile
        return tile

    def set_theme_mode(self, mode: str) -> None:
        self.theme_mode = mode
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        is_light = self.theme_mode == "light_glass"
        c = 16

        path = QPainterPath()
        path.moveTo(c, 1)
        path.lineTo(w - c, 1)
        path.lineTo(w - 1, c)
        path.lineTo(w - 1, h - c)
        path.lineTo(w - c, h - 1)
        path.lineTo(c, h - 1)
        path.lineTo(1, h - c)
        path.lineTo(1, c)
        path.closeSubpath()

        painter.fillPath(
            path,
            QColor(255, 255, 255, 190) if is_light else QColor(9, 13, 20, 224),
        )

        # Fast cached dot-matrix tile blit
        painter.save()
        painter.setClipPath(path)
        painter.drawTiledPixmap(self.rect(), self._get_dot_tile(self.theme_mode))
        painter.restore()

        left_col = QColor("#0284c7") if is_light else QColor(self.accent_left)
        right_col = QColor("#ea580c") if is_light else QColor(self.accent_right)

        # Gradient border
        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, left_col)
        grad.setColorAt(1.0, right_col)
        painter.setPen(QPen(grad, 1.4))
        painter.drawPath(path)

        # Diagonal corner glow ticks along the chamfered cuts
        painter.setPen(QPen(left_col, 2.4))
        painter.drawLine(1, c, c, 1)
        painter.setPen(QPen(right_col, 2.4))
        painter.drawLine(w - 1, h - c, w - c, h - 1)

        # Three status dots in bottom-left
        for i in range(3):
            if is_light:
                color = QColor("#ea580c") if i == 0 else QColor(2, 132, 199, 140)
            else:
                color = QColor("#e5ff44") if i == 0 else QColor(0, 240, 255, 130)
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QRectF(14 + i * 10, h - 10, 4, 4))


class CyberButton(QPushButton):
    """Tactical angled button (Cyberpunk) or frosted glass pill button (Light Glass)."""

    def __init__(
        self,
        text: str = "",
        parent=None,
        variant: str = "cyan",
        theme_mode: str = "cyberpunk",
        show_dots: bool = True,
    ) -> None:
        super().__init__(text, parent)
        self.variant = variant
        self.theme_mode = theme_mode
        self.show_dots = show_dots
        self._hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(28)

    def set_theme_mode(self, mode: str) -> None:
        self.theme_mode = mode
        self.update()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        is_light = self.theme_mode == "light_glass"

        if not self.isEnabled():
            accent = QColor("#94a3b8") if is_light else QColor("#3b475e")
            fill = QColor(226, 232, 240, 140) if is_light else QColor(12, 16, 26, 120)
            text_color = QColor("#64748b") if is_light else QColor("#475569")
        elif self.variant == "danger":
            if is_light:
                accent = QColor("#dc2626")
                fill = QColor(220, 38, 38, 220 if self._hovered else 28)
                text_color = QColor("#ffffff") if self._hovered else QColor("#dc2626")
            else:
                accent = QColor("#ff3b30") if self._hovered else QColor("#af3931")
                fill = QColor(152, 35, 27, 130 if self._hovered else 65)
                text_color = QColor("#ffffff") if self._hovered else QColor("#ff6b63")
        elif self.variant == "primary":
            if is_light:
                accent = QColor("#ea580c") if self._hovered else QColor("#0284c7")
                fill = QColor(2, 132, 199, 235 if self._hovered else 210)
                text_color = QColor("#ffffff")
            else:
                accent = QColor("#e5ff44")
                fill = QColor(229, 255, 68, 220 if self._hovered else 185)
                text_color = QColor("#07090f")
        else:
            if is_light:
                accent = QColor("#ea580c") if self._hovered else QColor("#0284c7")
                fill = QColor(2, 132, 199, 28) if self._hovered else QColor(255, 255, 255, 200)
                text_color = QColor("#0284c7") if self._hovered else QColor("#0f172a")
            else:
                accent = QColor("#e5ff44") if self._hovered else QColor("#00f0ff")
                fill = QColor(229, 255, 68, 45) if self._hovered else QColor(0, 240, 255, 28)
                text_color = QColor("#e5ff44") if self._hovered else QColor("#00f0ff")

        # Angled 45-degree chamfered button shape
        c = min(10, h // 3)
        path = QPainterPath()
        path.moveTo(c, 1)
        path.lineTo(w - 1, 1)
        path.lineTo(w - 1, h - c)
        path.lineTo(w - c, h - 1)
        path.lineTo(1, h - 1)
        path.lineTo(1, c)
        path.closeSubpath()

        painter.fillPath(path, fill)
        painter.setPen(QPen(accent, 1.5))
        painter.drawPath(path)

        # 3 vertical dots on the right edge
        if self.show_dots and w >= 55:
            dot_x = w - 10
            mid_y = h / 2.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(accent)
            for dy in (-5, 0, 5):
                painter.drawEllipse(QRectF(dot_x - 1.5, mid_y + dy - 1.5, 3.0, 3.0))

        # Button text
        painter.setPen(text_color)
        font = self.font()
        font.setBold(True)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 1.0 if self.show_dots else 0.5)
        painter.setFont(font)
        text_rect = self.rect().adjusted(8, 0, -16, 0) if (self.show_dots and w >= 55) else self.rect()
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self.text())


class CyberBarcodeWidget(QWidget):
    """Decorative HUD barcode + serial telemetry strip."""

    def __init__(self, parent=None, theme_mode: str = "cyberpunk") -> None:
        super().__init__(parent)
        self.theme_mode = theme_mode
        self.setFixedHeight(26)

    def set_theme_mode(self, mode: str) -> None:
        self.theme_mode = mode
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        w = self.width()
        pattern = [3, 1, 2, 1, 4, 2, 1, 3, 1, 2, 2, 1, 3, 2, 1, 1, 4, 1, 2, 3]
        x = 6
        idx = 0
        painter.setPen(Qt.PenStyle.NoPen)
        while x < w - 98:
            bar_w = pattern[idx % len(pattern)]
            if idx % 2 == 0:
                if self.theme_mode == "light_glass":
                    painter.setBrush(QColor("#0284c7") if idx % 6 == 0 else QColor(51, 65, 85, 130))
                else:
                    painter.setBrush(QColor("#e5ff44") if idx % 6 == 0 else QColor(0, 240, 255, 170))
                painter.drawRect(x, 6, bar_w, 14)
            x += bar_w + 1
            idx += 1

        painter.setPen(QColor("#0284c7") if self.theme_mode == "light_glass" else QColor("#e5ff44"))
        painter.drawText(w - 92, 17, "278954008543")


def draw_diagonal_stripes(
    painter: QPainter,
    rect: QRectF,
    color: QColor,
    phase: float = 0.0,
    stripe_w: float = 8.0,
    gap_w: float = 6.0,
) -> None:
    """Fill a clipped rect with slanted diagonal hazard stripes (modeled on downloadbar.png)."""
    if rect.width() <= 0 or rect.height() <= 0:
        return
    painter.save()
    painter.setClipRect(rect)
    period = stripe_w + gap_w
    offset = (phase * period * 2.0) % period
    h = rect.height()
    slant = h * 0.85

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    x = rect.left() - slant - period + offset
    end_x = rect.right() + slant
    while x < end_x:
        stripe = QPainterPath()
        stripe.moveTo(x, rect.top())
        stripe.lineTo(x + stripe_w, rect.top())
        stripe.lineTo(x + stripe_w + slant, rect.bottom())
        stripe.lineTo(x + slant, rect.bottom())
        stripe.closeSubpath()
        painter.drawPath(stripe)
        x += period
    painter.restore()


class CyberStripeBar(QWidget):
    """Compact diagonal-striped progress bar for table rows (animated when downloading)."""

    def __init__(self, parent=None, theme_mode: str = "cyberpunk") -> None:
        super().__init__(parent)
        self.theme_mode = theme_mode
        self._percent = 0.0
        self._status = "Queued"
        self._is_animating = False
        self._phase = 0.0
        self.setMinimumHeight(20)

        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def set_theme_mode(self, mode: str) -> None:
        self.theme_mode = mode
        self.update()

    def set_state(self, percent: float, status: str, theme_mode: str = "cyberpunk") -> None:
        self._percent = max(0.0, min(100.0, float(percent)))
        self._status = status
        self.theme_mode = theme_mode
        should_anim = status in ("Downloading", "Connecting")
        if should_anim != self._is_animating:
            self._is_animating = should_anim
            if should_anim and self.isVisible():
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
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(1, 2, self.width() - 2, self.height() - 4)
        is_light = self.theme_mode == "light_glass"

        track = QColor(226, 232, 240, 200) if is_light else QColor(14, 18, 28, 220)
        border = QColor(2, 132, 199, 130) if is_light else QColor(0, 240, 255, 110)
        painter.fillRect(rect, track)

        if self._status == "Completed":
            col = QColor("#0284c7") if is_light else QColor("#00f0ff")
        elif self._status in ("Downloading", "Connecting"):
            col = QColor("#0284c7") if is_light else QColor("#ff4e42")
        elif self._status == "Paused":
            col = QColor("#d97706") if is_light else QColor("#fcee0a")
        elif self._status in ("Error", "Cancelled"):
            col = QColor("#dc2626") if is_light else QColor("#ff003c")
        else:
            col = QColor("#64748b")

        fill_w = rect.width() * (self._percent / 100.0)
        if fill_w > 0:
            fill_rect = QRectF(rect.left(), rect.top(), fill_w, rect.height())
            draw_diagonal_stripes(
                painter,
                fill_rect,
                col,
                phase=self._phase if self._is_animating else 0.0,
                stripe_w=7.0,
                gap_w=5.0,
            )

        painter.setPen(QPen(border, 1.0))
        painter.drawRect(rect)
        self.setToolTip(f"{self._percent:.1f}%")


class CyberLoadingBar(QWidget):
    """Cyberpunk 2077 HUD loading bar modeled on loading.png (left chamfered badge, top micro-track, red chamfered bar + animated pulse, right readout)."""

    def __init__(self, parent=None, theme_mode: str = "cyberpunk") -> None:
        super().__init__(parent)
        self.theme_mode = theme_mode
        self._percent = 0.0
        self._badge_text = "00"
        self._label_text = "TRANSFER INDICATOR"
        self._is_downloading = False
        self._anim_phase = 0.0
        self.setMinimumHeight(58)
        self.setMaximumHeight(64)

        self._timer = QTimer(self)
        self._timer.setInterval(35)
        self._timer.timeout.connect(self._tick)

    def set_theme_mode(self, mode: str) -> None:
        self.theme_mode = mode
        self.update()

    def set_state(
        self,
        percent: float,
        badge_text: str = "01",
        is_downloading: bool = False,
        label_text: str = "TRANSFER INDICATOR",
    ) -> None:
        self._percent = max(0.0, min(100.0, float(percent)))
        self._badge_text = badge_text
        self._label_text = label_text
        self._is_downloading = is_downloading
        if is_downloading and self.isVisible():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def showEvent(self, event) -> None:
        if self._is_downloading and not self._timer.isActive():
            self._timer.start()
        super().showEvent(event)

    def _tick(self) -> None:
        self._anim_phase = (self._anim_phase + 0.045) % 1.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        is_light = self.theme_mode == "light_glass"

        bar_col = QColor("#0284c7") if is_light else QColor("#ff4e42")
        track_col = QColor(2, 132, 199, 36) if is_light else QColor(65, 16, 16, 130)
        cyan_col = QColor("#ea580c") if is_light else QColor("#67e8f9")
        badge_fill = QColor(234, 88, 12, 32) if is_light else QColor(103, 232, 249, 42)
        text_col = QColor("#0f172a") if is_light else QColor("#67e8f9")
        num_col = QColor("#0284c7") if is_light else QColor("#ff4e42")

        # 1. Left chamfered badge (like "17" in loading.png)
        bx, by, bw, bh, bc = 4, 14, 38, 36, 9
        badge_path = QPainterPath()
        badge_path.moveTo(bx, by)
        badge_path.lineTo(bx + bw, by)
        badge_path.lineTo(bx + bw, by + bh)
        badge_path.lineTo(bx + bc, by + bh)
        badge_path.lineTo(bx, by + bh - bc)
        badge_path.closeSubpath()
        painter.fillPath(badge_path, badge_fill)
        painter.setPen(QPen(cyan_col, 1.8))
        painter.drawPath(badge_path)

        font = painter.font()
        font.setBold(True)
        font.setPixelSize(16)
        painter.setFont(font)
        painter.setPen(text_col)
        painter.drawText(QRectF(bx, by, bw, bh), Qt.AlignmentFlag.AlignCenter, self._badge_text)

        # 2. Right numeric readout ("84  100" like "100 100" in loading.png)
        right_w = 96
        bar_x = bx + bw + 10
        bar_w = max(80, w - bar_x - right_w - 8)

        # Top micro label
        font.setPixelSize(9)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 1.0)
        painter.setFont(font)
        painter.setPen(bar_col)
        painter.drawText(bar_x, 11, self._label_text)

        # Top thin cyan micro-track + tick dots
        micro_y = 16
        micro_w = bar_w * (self._percent / 100.0)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(cyan_col.red(), cyan_col.green(), cyan_col.blue(), 60))
        painter.drawRect(QRectF(bar_x, micro_y, bar_w, 3))
        if micro_w > 0:
            painter.setBrush(cyan_col)
            painter.drawRect(QRectF(bar_x, micro_y, micro_w, 3))

        # Subtle tick marks along the top track
        painter.setPen(QPen(QColor(cyan_col.red(), cyan_col.green(), cyan_col.blue(), 120), 1))
        for i in range(1, 10):
            tx = bar_x + (bar_w * i / 10.0)
            painter.drawLine(int(tx), micro_y - 2, int(tx), micro_y + 1)

        # 3. Main chamfered progress bar
        main_y = 24
        main_h = 22
        cut = 8
        bar_path = QPainterPath()
        bar_path.moveTo(bar_x, main_y)
        bar_path.lineTo(bar_x + bar_w, main_y)
        bar_path.lineTo(bar_x + bar_w, main_y + main_h - cut)
        bar_path.lineTo(bar_x + bar_w - cut, main_y + main_h)
        bar_path.lineTo(bar_x, main_y + main_h)
        bar_path.closeSubpath()

        painter.fillPath(bar_path, track_col)

        fill_w = bar_w * (self._percent / 100.0)
        if fill_w > 0:
            painter.save()
            painter.setClipRect(QRectF(bar_x, main_y, fill_w, main_h))
            painter.setClipPath(bar_path, Qt.ClipOperation.IntersectClip)

            # Diagonal hazard-stripe fill modeled on downloadbar.png
            stripe_w = 10.0
            gap_w = 7.0
            period = stripe_w + gap_w
            offset = (self._anim_phase * period * 2.0) % period if self._is_downloading else 0.0

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bar_col)
            x = bar_x - main_h - period + offset
            end_x = bar_x + fill_w + main_h
            while x < end_x:
                stripe = QPainterPath()
                stripe.moveTo(x, main_y)
                stripe.lineTo(x + stripe_w, main_y)
                stripe.lineTo(x + stripe_w + main_h * 0.85, main_y + main_h)
                stripe.lineTo(x + main_h * 0.85, main_y + main_h)
                stripe.closeSubpath()
                painter.drawPath(stripe)
                x += period

            # Bright vertical leading-edge tick when actively downloading
            if self._is_downloading:
                edge_x = min(bar_x + bar_w - 3, bar_x + fill_w - 2)
                painter.fillRect(QRectF(edge_x, main_y - 1, 3, main_h + 2), QColor("#ffffff"))
            painter.restore()

        # Right percentage readout ("84" + "100")
        font.setPixelSize(24)
        font.setLetterSpacing(font.SpacingType.AbsoluteSpacing, 0.5)
        painter.setFont(font)
        painter.setPen(num_col)
        pct_num = f"{int(self._percent):d}"
        painter.drawText(QRectF(bar_x + bar_w + 10, 18, 52, 32), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct_num)

        font.setPixelSize(13)
        painter.setFont(font)
        painter.drawText(QRectF(bar_x + bar_w + 64, 18, 30, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "100")


class CyberTitleBar(QWidget):
    """Custom draggable HUD title bar with theme toggle, minimize, maximize, and close."""

    theme_toggled = Signal()

    def __init__(
        self,
        window: QWidget,
        title: str = "XIPHLOAD // HUD",
        dialog_mode: bool = False,
        theme_mode: str = "cyberpunk",
    ) -> None:
        super().__init__(window)
        self._window = window
        self._drag_pos: QPoint | None = None
        self.setFixedHeight(40)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 6, 14, 4)
        layout.setSpacing(8)

        self.chev = QLabel(">>>")
        layout.addWidget(self.chev)

        self.title_label = QLabel(title)
        layout.addWidget(self.title_label)
        layout.addStretch()

        self.theme_btn = CyberButton("MODE: CYBER", self, variant="cyan", theme_mode=theme_mode, show_dots=True)
        self.theme_btn.setFixedSize(124, 28)
        self.theme_btn.clicked.connect(self.theme_toggled.emit)
        self.theme_btn.setVisible(not dialog_mode)
        layout.addWidget(self.theme_btn)

        self.min_btn = CyberButton("_", self, variant="cyan", theme_mode=theme_mode, show_dots=False)
        self.min_btn.setFixedSize(34, 28)
        self.min_btn.clicked.connect(self._window.showMinimized)
        self.min_btn.setVisible(not dialog_mode)
        layout.addWidget(self.min_btn)

        self.max_btn = CyberButton("[]", self, variant="cyan", theme_mode=theme_mode, show_dots=False)
        self.max_btn.setFixedSize(36, 28)
        self.max_btn.clicked.connect(self._toggle_maximize)
        self.max_btn.setVisible(not dialog_mode)
        layout.addWidget(self.max_btn)

        self.close_btn = CyberButton("X", self, variant="danger", theme_mode=theme_mode, show_dots=False)
        self.close_btn.setFixedSize(36, 28)
        self.close_btn.clicked.connect(self._window.close)
        layout.addWidget(self.close_btn)

        self.set_theme_mode(theme_mode)

    def set_theme_mode(self, mode: str) -> None:
        for btn in (self.theme_btn, self.min_btn, self.max_btn, self.close_btn):
            btn.set_theme_mode(mode)
        if mode == "light_glass":
            self.chev.setText(">>>")
            self.chev.setStyleSheet("color: #ea580c; font-weight: 800; font-size: 12px;")
            self.title_label.setStyleSheet(
                "color: #0284c7; font-weight: 800; font-size: 13px; letter-spacing: 1px;"
            )
            self.theme_btn.setText("MODE: WHITE")
        else:
            self.chev.setText(">>>")
            self.chev.setStyleSheet("color: #e5ff44; font-weight: 800; font-size: 12px;")
            self.title_label.setStyleSheet(
                "color: #00f0ff; font-weight: 700; font-size: 13px; letter-spacing: 1px;"
            )
            self.theme_btn.setText("MODE: CYBER")

    def _toggle_maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self._window.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if not self._window.isMaximized():
                self._window.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_pos = None
        fit_window(self._window)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()
