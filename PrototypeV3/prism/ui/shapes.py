"""Reusable smooth-corner geometry for Prism's custom-painted widgets."""

from __future__ import annotations

from PySide6.QtCore import QRectF
from PySide6.QtGui import QPainterPath


def squircle_path(rect: QRectF, radius: float) -> QPainterPath:
    """Build a smooth, continuous rounded path bounded by ``rect``."""
    bounds = QRectF(rect)
    r = max(0.0, min(radius, bounds.width() / 2, bounds.height() / 2))
    control = r * 0.58
    path = QPainterPath()
    path.moveTo(bounds.left() + r, bounds.top())
    path.lineTo(bounds.right() - r, bounds.top())
    path.cubicTo(
        bounds.right() - r + control, bounds.top(),
        bounds.right(), bounds.top() + r - control,
        bounds.right(), bounds.top() + r,
    )
    path.lineTo(bounds.right(), bounds.bottom() - r)
    path.cubicTo(
        bounds.right(), bounds.bottom() - r + control,
        bounds.right() - r + control, bounds.bottom(),
        bounds.right() - r, bounds.bottom(),
    )
    path.lineTo(bounds.left() + r, bounds.bottom())
    path.cubicTo(
        bounds.left() + r - control, bounds.bottom(),
        bounds.left(), bounds.bottom() - r + control,
        bounds.left(), bounds.bottom() - r,
    )
    path.lineTo(bounds.left(), bounds.top() + r)
    path.cubicTo(
        bounds.left(), bounds.top() + r - control,
        bounds.left() + r - control, bounds.top(),
        bounds.left() + r, bounds.top(),
    )
    path.closeSubpath()
    return path
