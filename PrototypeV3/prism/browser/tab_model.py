"""Browser tab metadata kept independent from sidebar presentation widgets."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4

from PySide6.QtCore import QUrl
from PySide6.QtGui import QIcon
from PySide6.QtWebEngineWidgets import QWebEngineView


@dataclass
class TabState:
    """Mutable UI metadata associated with one live WebEngine view."""

    view: QWebEngineView
    id: str = field(default_factory=lambda: uuid4().hex)
    url: QUrl = field(default_factory=QUrl)
    title: str = "New tab"
    icon: QIcon = field(default_factory=QIcon)
    pinned: bool = False
    bookmarked: bool = False
    loading: bool = False
    progress: int = 100
