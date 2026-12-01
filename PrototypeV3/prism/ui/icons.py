"""Small, consistent vector icons for Prism's browser controls."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


def browser_icon(name: str, color: str = "#e8e8eb") -> QIcon:
    """Create a crisp, scalable browser-chrome icon."""
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    path = QPainterPath()
    if name in {"back", "forward"}:
        direction = -1 if name == "back" else 1
        path.moveTo(16 + direction * 7, 9)
        path.lineTo(16 - direction * 1, 16)
        path.lineTo(16 + direction * 7, 23)
        path.moveTo(16 - direction, 16)
        path.lineTo(25 if name == "back" else 7, 16)
    elif name == "reload":
        path.arcMoveTo(7, 7, 18, 18, 45)
        path.arcTo(7, 7, 18, 18, 45, 290)
        path.moveTo(23, 7)
        path.lineTo(25, 13)
        path.lineTo(19, 12)
    elif name == "new-tab":
        path.moveTo(16, 8)
        path.lineTo(16, 24)
        path.moveTo(8, 16)
        path.lineTo(24, 16)
    elif name == "sidebar":
        path.addRoundedRect(5, 6, 22, 20, 3, 3)
        path.moveTo(12, 6)
        path.lineTo(12, 26)
    elif name == "settings":
        points = []
        for index in range(24):
            angle = -math.pi / 2 + index * math.pi / 12
            radius = 10 if index % 2 == 0 else 8
            points.append(QPointF(16 + math.cos(angle) * radius, 16 + math.sin(angle) * radius))
        gear = QPainterPath()
        gear.addPolygon(QPolygonF(points))
        gear.setFillRule(Qt.FillRule.OddEvenFill)
        gear.addEllipse(QPointF(16, 16), 3.2, 3.2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawPath(gear)
        painter.end()
        return QIcon(pixmap)

    painter.drawPath(path)
    painter.end()
    return QIcon(pixmap)
