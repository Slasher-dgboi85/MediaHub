"""Colour input widgets for the Theme Customizer.

* :class:`ColorInputs` holds a HEX text field, three RGB spin boxes and a
  preview swatch.  It validates every entered value before a colour is
  emitted.
* :class:`ColorSwatchButton` is a clickable colour swatch used for the
  palette shades.

The modules contain no colour values.  Painting is done by helpers in
:mod:`app.ui.theme_application`.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.themes.colors import ColorError, hex_to_rgb, normalize_hex, rgb_to_hex
from app.ui.theme_application import paint_swatch, swatch_pixmap


class ColorInputs(QWidget):
    """HEX field, RGB spin boxes and a colour preview.

    Signals
    -------
    color_submitted(str)
        Emitted with a validated ``#RRGGBB`` colour after the user entered a
        HEX value, changed an RGB channel or called :meth:`submit_rgb`.
    validation_failed(str)
        Emitted with a readable message when an entered value is not valid.
    """

    color_submitted = Signal(str)
    validation_failed = Signal(str)

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        preview_width: int = 46,
        preview_height: int = 32,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("colorInputs")
        self._color = ""
        self._updating = False
        self._preview_size = (preview_width, preview_height)
        self._border_hex: str | None = None
        self._highlight_hex: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self.preview_label = QLabel(self)
        self.preview_label.setObjectName("colorPreview")
        self.preview_label.setFixedSize(preview_width, preview_height)
        self.preview_label.setAccessibleName("Selected colour preview")
        top_row.addWidget(self.preview_label)

        hex_label = QLabel("HEX", self)
        hex_label.setObjectName("filterLabel")
        top_row.addWidget(hex_label)

        self.hex_edit = QLineEdit(self)
        self.hex_edit.setObjectName("hexEdit")
        self.hex_edit.setMaxLength(7)
        self.hex_edit.setPlaceholderText("#RRGGBB")
        self.hex_edit.setAccessibleName("HEX colour")
        self.hex_edit.setToolTip("Enter a HEX colour like #RRGGBB and press Enter.")
        self.hex_edit.editingFinished.connect(self._submit_hex)
        top_row.addWidget(self.hex_edit, 1)
        layout.addLayout(top_row)

        rgb_row = QHBoxLayout()
        rgb_row.setSpacing(4)
        self.red_spin = self._make_channel_spin("Red channel", rgb_row, "R")
        self.green_spin = self._make_channel_spin("Green channel", rgb_row, "G")
        self.blue_spin = self._make_channel_spin("Blue channel", rgb_row, "B")
        layout.addLayout(rgb_row)

        self.error_label = QLabel("", self)
        self.error_label.setObjectName("statusError")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

    # -- Construction helpers ---------------------------------------------

    def _make_channel_spin(self, accessible_name: str, row: QHBoxLayout, label_text: str) -> QSpinBox:
        """Create one RGB channel spin box and add it to ``row``."""
        label = QLabel(label_text, self)
        label.setObjectName("filterLabel")
        row.addWidget(label)
        spin = QSpinBox(self)
        spin.setObjectName(f"{label_text.lower()}Spin")
        spin.setRange(0, 255)
        spin.setKeyboardTracking(False)
        spin.setAccessibleName(accessible_name)
        spin.setToolTip(f"{accessible_name} from 0 to 255.")
        spin.valueChanged.connect(self._on_spin_changed)
        row.addWidget(spin, 1)
        return spin

    # -- Properties -------------------------------------------------------

    @property
    def color(self) -> str:
        """The current colour as ``#RRGGBB``, or an empty text before the first set."""
        return self._color

    @property
    def error(self) -> str:
        """The current validation message, or an empty text."""
        return self.error_label.text()

    # -- Setting values ---------------------------------------------------

    def set_color(self, value: str) -> bool:
        """Show ``value`` in all fields without emitting :attr:`color_submitted`.

        Returns ``False`` and shows an error when ``value`` is not valid HEX.
        """
        try:
            normalized = normalize_hex(value)
        except ColorError:
            self.set_error("Use a HEX colour like #RRGGBB.")
            return False
        self._color = normalized
        self._updating = True
        try:
            self.hex_edit.setText(normalized)
            red, green, blue = hex_to_rgb(normalized)
            self.red_spin.setValue(red)
            self.green_spin.setValue(green)
            self.blue_spin.setValue(blue)
        finally:
            self._updating = False
        self.set_error("")
        self._update_preview()
        return True

    def set_swatch_colors(self, *, border_hex: str | None, highlight_hex: str | None) -> None:
        """Use theme colours for the preview swatch border."""
        self._border_hex = border_hex
        self._highlight_hex = highlight_hex
        if self._color:
            self._update_preview()

    def set_error(self, text: str) -> None:
        """Show ``text`` as the validation message; an empty text clears it."""
        self.error_label.setText(text)

    def _update_preview(self) -> None:
        """Redraw the colour preview swatch."""
        width, height = self._preview_size
        self.preview_label.setPixmap(
            swatch_pixmap(
                self._color,
                width,
                height,
                border_hex=self._border_hex,
                highlight_hex=self._highlight_hex,
            )
        )
        self.preview_label.setToolTip(self._color)

    # -- Validation and submission ---------------------------------------

    def _submit_hex(self) -> bool:
        """Validate the HEX field and emit the colour when it is valid."""
        if self._updating:
            return False
        text = self.hex_edit.text()
        try:
            normalized = normalize_hex(text)
        except ColorError:
            message = "Invalid HEX colour. Use #RRGGBB, in upper or lower case."
            self.set_error(message)
            self.validation_failed.emit(message)
            return False
        self.set_error("")
        self._updating = True
        try:
            self.hex_edit.setText(normalized)
        finally:
            self._updating = False
        self._set_from_validated(normalized, emit=True)
        return True

    def submit_rgb(self, red: int, green: int, blue: int) -> bool:
        """Validate three RGB channel values and emit the colour when valid.

        Returns ``False`` and shows an error for a value outside 0 to 255 or
        for a value that is not a whole number.
        """
        try:
            normalized = rgb_to_hex(red, green, blue)
        except ColorError:
            message = "RGB values must be whole numbers from 0 to 255."
            self.set_error(message)
            self.validation_failed.emit(message)
            return False
        self.set_error("")
        self._set_from_validated(normalized, emit=True)
        return True

    def _set_from_validated(self, normalized: str, *, emit: bool) -> None:
        """Update all fields from a validated colour and optionally emit it."""
        self._color = normalized
        self._updating = True
        try:
            self.hex_edit.setText(normalized)
            red, green, blue = hex_to_rgb(normalized)
            self.red_spin.setValue(red)
            self.green_spin.setValue(green)
            self.blue_spin.setValue(blue)
        finally:
            self._updating = False
        self._update_preview()
        if emit:
            self.color_submitted.emit(normalized)

    def _on_spin_changed(self, _value: int) -> None:
        """Apply the RGB spin box values when the user changes them."""
        if self._updating:
            return
        normalized = rgb_to_hex(
            self.red_spin.value(),
            self.green_spin.value(),
            self.blue_spin.value(),
        )
        self.set_error("")
        self._set_from_validated(normalized, emit=True)


class ColorSwatchButton(QAbstractButton):
    """A clickable colour swatch used for generated palette shades."""

    def __init__(
        self,
        color: str,
        parent: QWidget | None = None,
        *,
        width: int = 30,
        height: int = 24,
    ) -> None:
        super().__init__(parent)
        self._color = normalize_hex(color)
        self._border_hex: str | None = None
        self._highlight_hex: str | None = None
        self.setCheckable(True)
        self.setFixedSize(width, height)
        self.setToolTip(self._color)
        self.setAccessibleName(f"Shade {self._color}")

    @property
    def color(self) -> str:
        """The shade colour as ``#RRGGBB``."""
        return self._color

    def set_swatch_colors(self, *, border_hex: str | None, highlight_hex: str | None) -> None:
        """Use theme colours for the swatch border and the selected outline."""
        self._border_hex = border_hex
        self._highlight_hex = highlight_hex
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt method name
        """Preferred size of the swatch button."""
        return self.size()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt method name
        """Draw the colour swatch."""
        painter = QPainter(self)
        try:
            paint_swatch(
                painter,
                QRectF(self.rect()),
                self._color,
                border_hex=self._border_hex,
                highlight_hex=self._highlight_hex,
                selected=self.isChecked() or self.hasFocus(),
            )
        finally:
            painter.end()


__all__ = ["ColorInputs", "ColorSwatchButton"]
