"""Vertical browser sidebar with navigation, pinned tabs, bookmarks, and tabs."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from prism.browser.tab_model import TabState
from .address_bar import AddressBar
from .icons import browser_icon
from .pinned_grid import PinnedGrid
from .tab_row import NewTabRow, TAB_MIME, TabRow


class _Divider(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet("background: rgba(255,255,255,20); border: 0;")


class _OpenTabsSurface(QWidget):
    orderRequested = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("tabsSurface")
        self.setAcceptDrops(True)
        self.rows: list[TabRow] = []
        self.row_layout = QVBoxLayout(self)
        self.row_layout.setContentsMargins(6, 0, 6, 0)
        self.row_layout.setSpacing(2)
        self.row_layout.addStretch(1)

    def replace_rows(self, rows: list[TabRow]) -> None:
        while self.row_layout.count():
            item = self.row_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.rows = rows
        for row in rows:
            self.row_layout.addWidget(row)
        self.row_layout.addStretch(1)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(TAB_MIME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasFormat(TAB_MIME):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        if not event.mimeData().hasFormat(TAB_MIME):
            event.ignore()
            return
        source_id = bytes(event.mimeData().data(TAB_MIME)).decode("ascii")
        position = event.position().toPoint()
        target_id = ""
        for row in self.rows:
            if row.geometry().contains(position):
                if row.tab is not None:
                    target_id = row.tab.id
                break
        if source_id != target_id:
            self.orderRequested.emit(source_id, target_id)
        event.acceptProposedAction()


class Sidebar(QWidget):
    """Sidebar presentation layer; browser state and navigation remain in MainWindow."""

    backRequested = Signal()
    forwardRequested = Signal()
    reloadRequested = Signal()
    toggleRequested = Signal()
    themeRequested = Signal()
    addressSubmitted = Signal()
    newTabRequested = Signal()
    tabActivated = Signal(object)
    tabCloseRequested = Signal(object)
    rowContextRequested = Signal(object, QPoint)
    bookmarkActivated = Signal(object)
    reorderRequested = Signal(str, str)
    pinRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setMinimumWidth(200)
        self.setMaximumWidth(360)
        self._tabs: list[TabState] = []
        self._active_tab: TabState | None = None
        self._accent = "#b95c43"
        self._bookmark_rows: list[TabRow] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        nav = QHBoxLayout()
        nav.setSpacing(4)
        self.back_button = self._nav_button("back", "Back")
        self.forward_button = self._nav_button("forward", "Forward")
        self.reload_button = self._nav_button("reload", "Reload")
        nav.addWidget(self.back_button)
        nav.addWidget(self.forward_button)
        nav.addWidget(self.reload_button)
        nav.addStretch(1)
        layout.addLayout(nav)

        self.back_button.clicked.connect(self.backRequested)
        self.forward_button.clicked.connect(self.forwardRequested)
        self.reload_button.clicked.connect(self.reloadRequested)

        self.address_bar = AddressBar(self)
        self.address_bar.returnPressed.connect(self.addressSubmitted)
        layout.addWidget(self.address_bar)

        self.pinned_grid = PinnedGrid(self)
        self.pinned_grid.activated.connect(self.tabActivated)
        self.pinned_grid.contextRequested.connect(self.rowContextRequested)
        self.pinned_grid.pinRequested.connect(self._pin_drop_requested)
        layout.addWidget(self.pinned_grid)

        layout.addWidget(_Divider(self))

        self.bookmarks_label = QLabel("Bookmarks", self)
        self.bookmarks_label.setStyleSheet(
            "color: rgba(255,255,255,140); font-size: 11px; font-weight: 600;"
        )
        layout.addWidget(self.bookmarks_label)
        self.bookmarks_surface = QWidget(self)
        self.bookmarks_layout = QVBoxLayout(self.bookmarks_surface)
        self.bookmarks_layout.setContentsMargins(6, 0, 6, 0)
        self.bookmarks_layout.setSpacing(2)
        self.bookmarks_scroll = QScrollArea(self)
        self.bookmarks_scroll.setWidgetResizable(True)
        self.bookmarks_scroll.setMaximumHeight(120)
        self.bookmarks_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.bookmarks_scroll.setWidget(self.bookmarks_surface)
        layout.addWidget(self.bookmarks_scroll)
        self.bookmarks_scroll.hide()
        self.bookmarks_label.hide()

        layout.addWidget(_Divider(self))
        self.tabs_label = QLabel("Open tabs", self)
        self.tabs_label.setStyleSheet(
            "color: rgba(255,255,255,140); font-size: 11px; font-weight: 600;"
        )
        layout.addWidget(self.tabs_label)
        self.open_tabs = _OpenTabsSurface(self)
        self.open_tabs.orderRequested.connect(self.reorderRequested)
        self.open_tabs_scroll = QScrollArea(self)
        self.open_tabs_scroll.setObjectName("openTabsScroll")
        self.open_tabs_scroll.setWidgetResizable(True)
        self.open_tabs_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.open_tabs_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.open_tabs_scroll.setWidget(self.open_tabs)
        layout.addWidget(self.open_tabs_scroll, 1)

        self.settings_button = QToolButton(self)
        self.settings_button.setText("Settings")
        self.settings_button.setIcon(browser_icon("settings"))
        self.settings_button.setIconSize(QSize(16, 16))
        self.settings_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.settings_button.setToolTip("Choose theme colour")
        self.settings_button.setFixedHeight(34)
        self.settings_button.setStyleSheet(
            "QToolButton { text-align: left; padding: 0 10px; font-size: 13px; }"
        )
        self.settings_button.clicked.connect(self.themeRequested)
        layout.addWidget(self.settings_button)

    @staticmethod
    def _nav_button(icon_name: str, tooltip: str) -> QToolButton:
        button = QToolButton()
        button.setIcon(browser_icon(icon_name))
        button.setIconSize(QSize(16, 16))
        button.setToolTip(tooltip)
        button.setFixedSize(28, 28)
        return button

    def _pin_drop_requested(self, tab_id: str) -> None:
        self.pinRequested.emit(tab_id)

    def set_address_url(self, url) -> None:
        """Set the compact address display for the active tab."""
        self.address_bar.set_current_url(url)

    def refresh(
        self,
        tabs: list[TabState],
        bookmarks: list[dict[str, str]],
        active: TabState | None,
        can_go_back: bool,
        can_go_forward: bool,
        accent: str = "#b95c43",
    ) -> None:
        """Render all sidebar sections from the shared browser tab state."""
        self._tabs = tabs
        self._active_tab = active
        self._accent = accent
        self.back_button.setEnabled(can_go_back)
        self.forward_button.setEnabled(can_go_forward)
        pinned = [tab for tab in tabs if tab.pinned]
        unpinned = [tab for tab in tabs if not tab.pinned]
        self.pinned_grid.refresh(pinned, active)

        bookmark_rows: list[TabRow] = []
        for bookmark in bookmarks:
            url = bookmark.get("url", "")
            matching = next((tab for tab in tabs if tab.url.toString() == url), None)
            row_data = {
                "title": bookmark.get("title", url) or url,
                "url": url,
                "icon": matching.icon if matching is not None else None,
            }
            row = TabRow(
                row_data, active=matching is active, parent=self.bookmarks_surface
            )
            row.set_active(matching is active, accent)
            row.activated.connect(self.bookmarkActivated)
            row.contextRequested.connect(self.rowContextRequested)
            bookmark_rows.append(row)
        while self.bookmarks_layout.count():
            item = self.bookmarks_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for row in bookmark_rows:
            self.bookmarks_layout.addWidget(row)
        self._bookmark_rows = bookmark_rows
        has_bookmarks = bool(bookmark_rows)
        self.bookmarks_label.setVisible(has_bookmarks)
        self.bookmarks_scroll.setVisible(has_bookmarks)
        self.bookmarks_scroll.setMaximumHeight(
            min(120, 36 * len(bookmark_rows) + 2 * max(0, len(bookmark_rows) - 1))
        )

        rows: list[TabRow] = []
        for tab in unpinned:
            row = TabRow(tab, active=tab is active, parent=self.open_tabs)
            row.set_active(tab is active, accent)
            row.activated.connect(self.tabActivated)
            row.closeRequested.connect(self.tabCloseRequested)
            row.contextRequested.connect(self.rowContextRequested)
            rows.append(row)
        new_row = NewTabRow(self.open_tabs)
        new_row.activated.connect(lambda _item: self.newTabRequested.emit())
        rows.append(new_row)
        self.open_tabs.replace_rows(rows)

    def update_row_theme(self, accent: str) -> None:
        """Refresh active-row glows after a live theme color change."""
        self._accent = accent
        for row in self.open_tabs.rows:
            if row.tab is not None:
                row.set_active(row.tab is self._active_tab, accent)
        for row in self._bookmark_rows:
            row.set_active(row._active, accent)

    def update_tab_progress(self, tab: TabState) -> None:
        """Update a visible tab's loading treatment without rebuilding the list."""
        for row in self.open_tabs.rows:
            if row.tab is tab:
                row.set_loading(tab.loading, tab.progress)
                return

    def focus_address_bar(self) -> None:
        """Focus and select the editable address input."""
        self.address_bar.setFocus()
