"""Reusable squircle rows for browser tabs, bookmarks, and new-tab action."""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QMimeData,
    QPropertyAnimation,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QDrag, QFontMetrics, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QToolButton,
)

from prism.browser.tab_model import TabState
from .icons import browser_icon
from .shapes import squircle_path

TAB_MIME = "application/x-prism-tab"


class _ElidedLabel(QLabel):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._full_text = text
        self.setText(text)
        self.setMinimumWidth(0)
        self.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.setToolTip(text)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.setText(
            QFontMetrics(self.font()).elidedText(
                self._full_text, Qt.TextElideMode.ElideRight, max(0, self.width())
            )
        )


class TabRow(QFrame):
    """Clickable tab-like row with close, middle-click, context, and drag support."""

    activated = Signal(object)
    closeRequested = Signal(object)
    contextRequested = Signal(object, QPoint)

    def __init__(
        self,
        item: TabState | dict[str, str] | None = None,
        title: str = "",
        icon=None,
        active: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.item = item
        self.tab = item if isinstance(item, TabState) else None
        self._active = active
        self._loading = bool(self.tab and self.tab.loading)
        self._progress = self.tab.progress if self.tab is not None else 100
        self._accent = QColor("#b95c43")
        self._hover_color = QColor(0, 0, 0, 0)
        self._press_position: QPoint | None = None
        self.setFixedHeight(34)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("tabRow")

        if self.tab is not None:
            title = self.tab.title
            icon = self.tab.icon
        elif isinstance(item, dict):
            title = item.get("title", title)
            icon = icon or item.get("icon")
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(130)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._set_hover_color)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 0, 6, 0)
        layout.setSpacing(8)
        self.favicon = QLabel(self)
        self.favicon.setFixedSize(16, 16)
        if icon is not None and not getattr(icon, "isNull", lambda: True)():
            self.favicon.setPixmap(icon.pixmap(16, 16))
        else:
            self.favicon.setText("◎")
            self.favicon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.favicon.setStyleSheet("color: rgba(255,255,255,150); font-size: 15px;")
        self.title_label = _ElidedLabel(title or "New tab", self)
        self.title_label.setStyleSheet("color: rgba(255,255,255,235); font-size: 13px;")
        self.close_button = QToolButton(self)
        self.close_button.setText("×")
        self.close_button.setFixedSize(20, 20)
        self.close_button.setToolTip("Close tab")
        self.close_button.setStyleSheet(
            "QToolButton { font-size: 16px; color: rgba(255,255,255,190); }"
            "QToolButton:hover { background: rgba(255,255,255,25); }"
        )
        self._close_opacity = QGraphicsOpacityEffect(self.close_button)
        self._close_opacity.setOpacity(1.0 if active else 0.0)
        self.close_button.setGraphicsEffect(self._close_opacity)
        self._close_fade = QPropertyAnimation(self._close_opacity, b"opacity", self)
        self._close_fade.setDuration(120)
        self._close_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._close_fade.finished.connect(
            lambda: self.close_button.hide()
            if self._close_opacity.opacity() == 0.0
            else None
        )
        self.close_button.setVisible(self.tab is not None and active)
        self.close_button.clicked.connect(lambda: self.closeRequested.emit(self.tab))
        layout.addWidget(self.favicon)
        layout.addWidget(self.title_label, 1)
        layout.addWidget(self.close_button)
        self._sync_loading_icon()
        self.set_active(active)

    def set_active(self, active: bool, accent: str = "#b95c43") -> None:
        """Set selected appearance and its subtle accent-colored glow."""
        self._active = active
        self._accent = QColor(accent)
        if active:
            effect = self.graphicsEffect()
            if not isinstance(effect, QGraphicsDropShadowEffect):
                effect = QGraphicsDropShadowEffect(self)
                self.setGraphicsEffect(effect)
            color = QColor(self._accent)
            color.setAlpha(88)
            effect.setColor(color)
            effect.setBlurRadius(18)
            effect.setOffset(0, 0)
        elif isinstance(self.graphicsEffect(), QGraphicsDropShadowEffect):
            self.setGraphicsEffect(None)
        self._sync_loading_icon()
        self.update()

    def set_loading(self, loading: bool, progress: int) -> None:
        """Update the favicon replacement and thin progress indicator."""
        self._loading = loading
        self._progress = max(0, min(100, progress))
        self._sync_loading_icon()
        self.update()

    def _sync_loading_icon(self) -> None:
        if self.tab is None:
            return
        if self._loading:
            self.favicon.clear()
            self.favicon.setText("◌")
            self.favicon.setStyleSheet(
                f"color: {self._accent.name()}; font-size: 15px;"
            )
        elif not self.tab.icon.isNull():
            self.favicon.clear()
            self.favicon.setPixmap(self.tab.icon.pixmap(16, 16))
            self.favicon.setStyleSheet("")
        else:
            self.favicon.clear()
            self.favicon.setText("◎")
            self.favicon.setStyleSheet(
                "color: rgba(255,255,255,150); font-size: 15px;"
            )

    def _set_hover_color(self, value) -> None:
        self._hover_color = value
        self.update()

    def enterEvent(self, event) -> None:
        start = self._hover_color
        self._animation.stop()
        self._animation.setStartValue(start)
        self._animation.setEndValue(QColor(255, 255, 255, 15))
        self._animation.start()
        self._fade_close_button(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._hover_color)
        self._animation.setEndValue(QColor(255, 255, 255, 0))
        self._animation.start()
        self._fade_close_button(self._active)
        super().leaveEvent(event)

    def _fade_close_button(self, visible: bool) -> None:
        if self.tab is None:
            return
        self._close_fade.stop()
        if visible:
            self.close_button.setVisible(True)
        self._close_fade.setStartValue(self._close_opacity.opacity())
        self._close_fade.setEndValue(1.0 if visible else 0.0)
        self._close_fade.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = QColor(255, 255, 255, 30) if self._active else QColor(0, 0, 0, 0)
        color = QColor(
            max(base.red(), self._hover_color.red()),
            max(base.green(), self._hover_color.green()),
            max(base.blue(), self._hover_color.blue()),
            max(base.alpha(), self._hover_color.alpha()),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPath(squircle_path(self.rect().adjusted(1, 1, -1, -1), 10))
        if self._loading:
            track = self.rect().adjusted(8, self.height() - 3, -8, -1)
            painter.setBrush(QColor(255, 255, 255, 24))
            painter.drawRoundedRect(track, 1, 1)
            accent = QColor(self._accent)
            accent.setAlpha(190)
            progress_width = track.width() * self._progress // 100
            if progress_width > 0:
                painter.setBrush(accent)
                painter.drawRoundedRect(
                    track.left(), track.top(), progress_width, track.height(), 1, 1
                )
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            if self.item is not None:
                self.contextRequested.emit(self.item, event.globalPosition().toPoint())
            return
        if event.button() == Qt.MouseButton.MiddleButton:
            if self.tab is not None:
                self.closeRequested.emit(self.tab)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            self._press_position = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self.tab is not None
            and self._press_position is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and (event.position().toPoint() - self._press_position).manhattanLength()
            > QApplication.startDragDistance()
        ):
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(TAB_MIME, self.tab.id.encode("ascii"))
            drag.setMimeData(mime)
            drag.exec(Qt.DropAction.MoveAction)
            self._press_position = None
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._press_position is not None
            and self.rect().contains(event.position().toPoint())
        ):
            self.activated.emit(self.item)
        self._press_position = None
        super().mouseReleaseEvent(event)


class NewTabRow(TabRow):
    """The final, muted row that creates a blank browser tab."""

    def __init__(self, parent=None):
        super().__init__(None, title="+ New tab", parent=parent)
        self.favicon.setPixmap(
            browser_icon("new-tab", "rgba(255,255,255,140)").pixmap(16, 16)
        )
        self.favicon.setStyleSheet("")
        self.title_label.setStyleSheet("color: rgba(255,255,255,140); font-size: 13px;")
        self.close_button.hide()
