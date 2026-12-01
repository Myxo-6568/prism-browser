"""Sidebar address input with focused/full and unfocused/compact URL display."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QWidget


class _AddressInput(QLineEdit):
    def __init__(self, parent: "AddressBar"):
        super().__init__(parent)
        self._owner = parent

    def focusInEvent(self, event) -> None:
        self._owner._show_full_url()
        self._owner._set_focused(True)
        super().focusInEvent(event)
        self.selectAll()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self._owner._set_focused(False)
        self._owner._show_compact_url()


class AddressBar(QWidget):
    """Address field that keeps the current browser URL while editing."""

    returnPressed = Signal()
    textEdited = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._url = QUrl()
        self.setObjectName("addressBar")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 8, 0)
        layout.setSpacing(6)
        self.security_icon = QLabel("⌕", self)
        self.security_icon.setFixedWidth(14)
        self.input = _AddressInput(self)
        self.input.setObjectName("addressInput")
        self.input.setPlaceholderText("Search or enter address")
        self.input.setClearButtonEnabled(False)
        self.input.returnPressed.connect(self.returnPressed)
        self.input.textEdited.connect(self.textEdited)
        layout.addWidget(self.security_icon)
        layout.addWidget(self.input, 1)

    def setFocus(self, reason=Qt.FocusReason.OtherFocusReason) -> None:
        self.input.setFocus(reason)

    def set_current_url(self, url: QUrl | str | None) -> None:
        """Display a browser URL, or clear the field for a local new tab."""
        if isinstance(url, QUrl):
            self._url = QUrl(url)
        elif isinstance(url, str):
            self._url = QUrl(url)
        else:
            self._url = QUrl()
        if self._url.scheme().lower() not in {"http", "https"}:
            self._url = QUrl()
        self._show_full_url() if self.input.hasFocus() else self._show_compact_url()

    def text(self) -> str:
        """Return the user's currently visible address text."""
        return self.input.text()

    def setText(self, text: str) -> None:
        """Set the editor contents without changing its stored browser URL."""
        self.input.setText(text)

    def selectAll(self) -> None:
        self.input.selectAll()

    def _show_full_url(self) -> None:
        if not self._url.isEmpty():
            self.input.setText(self._url.toString())
        self.security_icon.setText("🔒" if self._url.scheme() == "https" else "⌕")

    def _show_compact_url(self) -> None:
        if self._url.isEmpty():
            self.input.clear()
            self.security_icon.setText("⌕")
            return
        host = self._url.host()
        if host.startswith("www."):
            host = host[4:]
        path = self._url.path().rstrip("/")
        compact = host + (path if path and path != "/" else "")
        self.input.setText(compact)
        self.security_icon.setText("🔒" if self._url.scheme() == "https" else "⌕")

    def _set_focused(self, focused: bool) -> None:
        self.setProperty("focused", focused)
        self.style().unpolish(self)
        self.style().polish(self)
