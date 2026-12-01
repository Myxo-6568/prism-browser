"""Accent-derived dark theme tokens and shared browser-chrome styling."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor

DEFAULT_ACCENT = "#7A2E1F"


@dataclass(frozen=True)
class ThemePalette:
    """Colors derived from a user-selected accent."""

    accent: str
    sidebar: str
    sidebar_top: str
    surface: str
    hover: str
    active: str
    primary_text: str = "rgba(255,255,255,235)"
    secondary_text: str = "rgba(255,255,255,140)"
    border: str = "rgba(255,255,255,20)"
    card_border: str = "rgba(255,255,255,36)"

    @classmethod
    def from_color(cls, value: str) -> "ThemePalette":
        """Create a contrast-safe dark palette from any valid QColor string."""
        source = QColor(value)
        if not source.isValid():
            source = QColor(DEFAULT_ACCENT)
        hue, saturation, _lightness, _alpha = source.getHslF()
        if hue < 0:
            hue = 0.0
        saturation = max(0.38, min(0.82, saturation))
        sidebar_color = QColor.fromHslF(hue, saturation, 0.135)
        top_color = QColor.fromHslF(hue, saturation, 0.16)
        surface_color = QColor.fromHslF(hue, min(1.0, saturation + 0.06), 0.205)
        accent_color = QColor.fromHslF(hue, max(0.68, saturation), 0.56)
        accent_color.setAlpha(255)
        return cls(
            accent=accent_color.name(),
            sidebar=sidebar_color.name(),
            sidebar_top=top_color.name(),
            surface=surface_color.name(),
            hover="rgba(255,255,255,15)",
            active="rgba(255,255,255,30)",
            card_border=f"rgba({accent_color.red()},{accent_color.green()},"
            f"{accent_color.blue()},64)",
        )

    def stylesheet(self) -> str:
        """Build the single global stylesheet for the browser chrome."""
        return f"""
            QMainWindow, QWidget#browserRoot, QWidget#contentArea {{
                background: {self.sidebar};
                color: {self.primary_text};
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
            }}
            QWidget#sidebar {{
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 {self.sidebar_top}, stop:1 {self.sidebar});
                color: {self.primary_text};
            }}
            QSplitter::handle {{ background: transparent; width: 5px; }}
            QSplitter::handle:hover {{ background: {self.accent}; }}
            QLineEdit#addressInput {{
                color: {self.primary_text}; background: transparent;
                border: 0; border-radius: 0;
                padding: 0; min-height: 36px; selection-background-color: {self.accent};
            }}
            QWidget#addressBar {{
                background: {self.surface}; border: 1px solid transparent;
                border-radius: 10px; min-height: 36px;
            }}
            QWidget#addressBar[focused="true"] {{ border-color: {self.accent}; }}
            QToolButton, QPushButton {{
                color: {self.primary_text}; background: transparent;
                border: 0; border-radius: 9px;
            }}
            QToolButton:hover, QPushButton:hover {{ background: {self.hover}; }}
            QToolButton:disabled {{ color: rgba(255,255,255,100); }}
            QFrame#contentCard {{
                background: #0b0b0c; border: 1px solid {self.card_border};
                border-radius: 12px;
            }}
            QStackedWidget#pages {{ background: transparent; border: 0; }}
            QScrollArea, QWidget#tabsSurface {{
                background: transparent; border: 0;
            }}
            QScrollBar:vertical {{
                width: 6px; background: transparent; margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: transparent; border-radius: 3px; min-height: 20px;
            }}
            QScrollArea:hover QScrollBar::handle:vertical {{
                background: rgba(255,255,255,75);
            }}
            QScrollArea:hover QScrollBar::handle:vertical:hover {{
                background: rgba(255,255,255,130);
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                height: 0; background: transparent;
            }}
            QMenu {{
                color: {self.primary_text}; background: {self.surface};
                border: 1px solid {self.border}; border-radius: 10px; padding: 5px;
            }}
            QMenu::item {{ border-radius: 6px; padding: 7px 22px; }}
            QMenu::item:selected {{ background: {self.hover}; }}
            QMenuBar {{ color: {self.primary_text}; background: {self.sidebar}; }}
            QMenuBar::item {{ border-radius: 6px; padding: 5px 8px; }}
            QMenuBar::item:selected {{ background: {self.hover}; }}
        """


def theme_stylesheet(color: str) -> str:
    """Return the global stylesheet for a selected accent color."""
    return ThemePalette.from_color(color).stylesheet()
