"""
Region selector — a transparent full-screen overlay that lets the user
draw a rectangle to select a capture region.

Uses a frameless, translucent PyQt6 window with rubber-band selection.
Returns a ``CaptureRegion`` or ``None`` if cancelled.
"""

from __future__ import annotations

import sys
from typing import Optional

from PyQt6.QtCore import QPoint, QRect, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QWidget

from recorder.screen_capture import CaptureRegion


class RegionSelector(QWidget):
    """
    Full-screen translucent overlay for rubber-band region selection.

    Usage
    -----
    ::

        region = RegionSelector.select_region()
        if region:
            print(region.x, region.y, region.width, region.height)
    """

    def __init__(self) -> None:
        super().__init__()

        self._origin: Optional[QPoint] = None
        self._current: Optional[QPoint] = None
        self._selected_rect: Optional[QRect] = None

        # Frameless, translucent, stay-on-top
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        # Cover the entire virtual desktop (all monitors)
        screen_geo = QGuiApplication.primaryScreen().virtualGeometry()
        self.setGeometry(screen_geo)

        self.setCursor(Qt.CursorShape.CrossCursor)

    # ------------------------------------------------------------------
    # Class-level convenience
    # ------------------------------------------------------------------

    @classmethod
    def select_region(cls) -> Optional[CaptureRegion]:
        """
        Show the overlay and block until the user selects a region.

        Returns ``None`` if the user cancels (presses Escape).
        """
        selector = cls()
        selector.showFullScreen()

        # Run a local event loop so the caller blocks
        app = QApplication.instance()
        if app is None:
            return None

        # Process events until the selector closes
        while selector.isVisible():
            app.processEvents()

        if selector._selected_rect and selector._selected_rect.isValid():
            r = selector._selected_rect
            return CaptureRegion(
                x=r.x(),
                y=r.y(),
                width=r.width(),
                height=r.height(),
            )
        return None

    # ------------------------------------------------------------------
    # Qt event overrides
    # ------------------------------------------------------------------

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)

        # Semi-transparent dark overlay
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        # Draw the selection rectangle
        if self._origin and self._current:
            rect = QRect(self._origin, self._current).normalized()

            # Clear the selected area (make it transparent)
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_Clear
            )
            painter.fillRect(rect, Qt.GlobalColor.transparent)

            # Draw a coloured border around the selection
            painter.setCompositionMode(
                QPainter.CompositionMode.CompositionMode_SourceOver
            )
            pen = QPen(QColor(0, 174, 255), 2)
            painter.setPen(pen)
            painter.drawRect(rect)

            # Dimension label
            w = rect.width()
            h = rect.height()
            label = f"{w} × {h}"
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(
                rect.x() + 4,
                rect.y() - 6 if rect.y() > 20 else rect.y() + 16,
                label,
            )

        painter.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.globalPosition().toPoint()
            self._current = self._origin
            self.update()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._origin:
            self._current = event.globalPosition().toPoint()
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton and self._origin:
            self._current = event.globalPosition().toPoint()
            self._selected_rect = QRect(
                self._origin, self._current
            ).normalized()

            # Require a minimum size to avoid accidental clicks
            if (
                self._selected_rect.width() < 10
                or self._selected_rect.height() < 10
            ):
                self._selected_rect = None
            self.close()

    def keyPressEvent(self, event) -> None:  # type: ignore[override]
        if event.key() == Qt.Key.Key_Escape:
            self._selected_rect = None
            self.close()
