"""Interactive hue/saturation colour wheel for the Theme Customizer.

The wheel is a real Qt widget.  It draws a circular hue wheel with
:func:`app.ui.theme_application.paint_color_wheel` and turns mouse clicks and
drags into colours.  The hue follows the angle around the wheel and the
saturation follows the distance from the centre.  The selected colour is
always shown as a normalized ``#RRGGBB`` value.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QMouseEvent, QPainter
from PySide6.QtWidgets import QWidget

from app.themes.colors import ColorError, normalize_hex
from app.ui.theme_application import hsv_hex, paint_color_wheel


class ColorWheel(QWidget):
    """Circular hue/saturation colour selection widget.

    Signals
    -------
    color_changed(str)
        Emitted with the new ``#RRGGBB`` colour after a mouse selection that
        changed the colour.  It is not emitted by :meth:`set_color` unless
        ``emit=True`` is passed.
    """

    color_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None, *, diameter: int = 210) -> None:
        super().__init__(parent)
        self._color = ""
        self._diameter = max(120, int(diameter))
        self.setObjectName("colorWheel")
        self.setAccessibleName("Colour wheel")
        self.setToolTip("Click or drag to choose a hue and saturation.")
        self.setMinimumSize(160, 160)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    # -- Properties -------------------------------------------------------

    @property
    def color(self) -> str:
        """The selected colour as ``#RRGGBB``, or an empty text before the first set."""
        return self._color

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        """Preferred size of the wheel."""
        return QSize(self._diameter, self._diameter)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        """Smallest useful size of the wheel."""
        return QSize(160, 160)

    # -- Setting the colour ----------------------------------------------

    def set_color(self, value: str, *, emit: bool = False) -> bool:
        """Set the wheel colour without a mouse event.

        Returns ``True`` when ``value`` is a valid HEX colour.  Invalid text
        leaves the colour unchanged and returns ``False``.  The signal is
        emitted only when ``emit`` is true and the colour changed.
        """
        try:
            normalized = normalize_hex(value)
        except ColorError:
            return False
        changed = normalized != self._color
        self._color = normalized
        self.update()
        if emit and changed:
            self.color_changed.emit(normalized)
        return True

    # -- Colour lookup ----------------------------------------------------

    def _geometry(self) -> tuple[float, float, float]:
        """Return the centre x, centre y and radius of the drawn wheel."""
        side = float(min(self.width(), self.height()))
        radius = max(1.0, side / 2.0 - 2.0)
        return self.width() / 2.0, self.height() / 2.0, radius

    def color_at(self, position: QPointF) -> str | None:
        """Return the colour of the wheel position, or ``None`` outside the wheel."""
        center_x, center_y, radius = self._geometry()
        dx = position.x() - center_x
        dy = position.y() - center_y
        distance = math.hypot(dx, dy)
        if distance > radius + 1.0:
            return None
        hue = math.degrees(math.atan2(-dy, dx)) % 360.0
        saturation = min(1.0, distance / radius)
        return hsv_hex(hue, saturation, 1.0)

    def _pick(self, position: QPointF) -> None:
        """Apply the colour under ``position`` when it lies inside the wheel."""
        color = self.color_at(position)
        if color is None or color == self._color:
            return
        self._color = color
        self.update()
        self.color_changed.emit(color)

    # -- Painting and input ----------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        """Draw the colour wheel and the marker of the selected colour."""
        painter = QPainter(self)
        try:
            paint_color_wheel(painter, QRectF(self.rect()), self._color or None)
        finally:
            painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt method name
        """Select a colour on a left mouse press."""
        if event.button() == Qt.MouseButton.LeftButton:
            self._pick(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt method name
        """Select a colour while dragging with the left mouse button."""
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._pick(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)


__all__ = ["ColorWheel"]
