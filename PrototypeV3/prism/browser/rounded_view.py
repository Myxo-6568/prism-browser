"""QWebEngineView with an antialiased rounded mask updated on resize."""

from __future__ import annotations

from PySide6.QtGui import QRegion
from PySide6.QtWebEngineWidgets import QWebEngineView

from prism.ui.shapes import squircle_path


class RoundedWebView(QWebEngineView):
    """Keep page rendering clipped to the rounded browser content surface."""

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        path = squircle_path(self.rect(), 12)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
