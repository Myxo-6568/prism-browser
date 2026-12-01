"""Icon-only pinned-tab grid with activation and drag-to-pin support."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QMimeData, QPoint, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QDrag, QPainter
from PySide6.QtWidgets import QApplication, QFrame, QGridLayout, QLabel, QVBoxLayout

from prism.browser.tab_model import TabState
from .shapes import squircle_path
from .tab_row import TAB_MIME


class _PinnedTile(QFrame):
    activated = Signal(object)
    contextRequested = Signal(object, QPoint)

    def __init__(self, tab: TabState, active: bool, parent=None):
        super().__init__(parent)
        self.tab = tab
        self.active = active
        self._hover = QColor(255, 255, 255, 0)
        self._press: QPoint | None = None
        self.setFixedSize(52, 44)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(130)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self._set_hover)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = QLabel(self)
        icon.setFixedSize(20, 20)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if not tab.icon.isNull():
            icon.setPixmap(tab.icon.pixmap(20, 20))
        else:
            icon.setText("◎")
            icon.setStyleSheet("color: rgba(255,255,255,175); font-size: 18px;")
        layout.addWidget(icon)
        self.setToolTip(tab.title or tab.url.host() or "Pinned tab")

    def _set_hover(self, color) -> None:
        self._hover = color
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        base = QColor(255, 255, 255, 27 if self.active else 0)
        fill = QColor(
            max(base.red(), self._hover.red()),
            max(base.green(), self._hover.green()),
            max(base.blue(), self._hover.blue()),
            max(base.alpha(), self._hover.alpha()),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(squircle_path(self.rect().adjusted(1, 1, -1, -1), 10))

    def enterEvent(self, event) -> None:
        self.animation.stop()
        self.animation.setStartValue(self._hover)
        self.animation.setEndValue(QColor(255, 255, 255, 18))
        self.animation.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.animation.stop()
        self.animation.setStartValue(self._hover)
        self.animation.setEndValue(QColor(255, 255, 255, 0))
        self.animation.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.RightButton:
            self.contextRequested.emit(self.tab, event.globalPosition().toPoint())
        elif event.button() == Qt.MouseButton.LeftButton:
            self._press = event.position().toPoint()

    def mouseMoveEvent(self, event) -> None:
        if (
            self._press is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and (event.position().toPoint() - self._press).manhattanLength()
            > QApplication.startDragDistance()
        ):
            drag = QDrag(self)
            mime = QMimeData()
            mime.setData(TAB_MIME, self.tab.id.encode("ascii"))
            drag.setMimeData(mime)
            drag.exec(Qt.DropAction.MoveAction)
            self._press = None

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._press is not None:
            if self.rect().contains(event.position().toPoint()):
                self.activated.emit(self.tab)
        self._press = None


class PinnedGrid(QFrame):
    """Responsive four-column grid containing only pinned browser tabs."""

    activated = Signal(object)
    contextRequested = Signal(object, QPoint)
    pinRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("pinnedGrid")
        self.setAcceptDrops(True)
        self.layout_grid = QGridLayout(self)
        self.layout_grid.setContentsMargins(0, 0, 0, 0)
        self.layout_grid.setHorizontalSpacing(4)
        self.layout_grid.setVerticalSpacing(4)
        self._tiles: list[_PinnedTile] = []

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._resize_tiles()

    def refresh(self, tabs: list[TabState], active: TabState | None) -> None:
        """Rebuild the icon grid from the shared tab state."""
        while self.layout_grid.count():
            item = self.layout_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._tiles = []
        self.setVisible(bool(tabs))
        for index, tab in enumerate(tabs):
            tile = _PinnedTile(tab, tab is active, self)
            self._tiles.append(tile)
            tile.activated.connect(self.activated)
            tile.contextRequested.connect(self.contextRequested)
            self.layout_grid.addWidget(tile, index // 4, index % 4)
        self._resize_tiles()

    def _resize_tiles(self) -> None:
        """Fit four pinned tiles into the current sidebar width."""
        tile_width = max(36, min(52, (self.width() - 12) // 4))
        for tile in self._tiles:
            tile.setFixedSize(tile_width, 44)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(TAB_MIME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        if event.mimeData().hasFormat(TAB_MIME):
            tab_id = bytes(event.mimeData().data(TAB_MIME)).decode("ascii")
            self.pinRequested.emit(tab_id)
            event.acceptProposedAction()
        else:
            event.ignore()
