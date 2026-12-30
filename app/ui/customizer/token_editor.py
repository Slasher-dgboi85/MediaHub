"""Semantic colour token editor of the Theme Customizer.

Every one of the 14 semantic colour tokens gets a row with a human-readable
label, the token name, a colour swatch, the RGB values, a HEX field, a colour
selection button (which loads the token into the colour wheel) and a reset
button.
"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app.themes import REQUIRED_TOKENS, TOKEN_DESCRIPTIONS, SemanticToken, hex_to_rgb
from app.ui.theme_application import swatch_pixmap

TOKEN_LABELS: dict[SemanticToken, str] = {
    SemanticToken.BACKGROUND: "Background",
    SemanticToken.SIDEBAR: "Sidebar",
    SemanticToken.SURFACE: "Surface",
    SemanticToken.SURFACE_HOVER: "Hover surface",
    SemanticToken.PRIMARY: "Primary accent",
    SemanticToken.SECONDARY: "Secondary accent",
    SemanticToken.BUTTON: "Button",
    SemanticToken.BUTTON_TEXT: "Button text",
    SemanticToken.BORDER: "Border",
    SemanticToken.TEXT_PRIMARY: "Primary text",
    SemanticToken.TEXT_SECONDARY: "Secondary text",
    SemanticToken.SUCCESS: "Success",
    SemanticToken.WARNING: "Warning",
    SemanticToken.ERROR: "Error",
}
"""Human-readable label for every semantic colour token."""


class TokenRow(QWidget):
    """One editable row of the semantic colour editor.

    Signals
    -------
    hex_committed(str, str)
        Emitted with the token name and the HEX text when the HEX field is
        finished.
    pick_requested(str)
        Emitted with the token name when the colour selection button is
        pressed.
    reset_requested(str)
        Emitted with the token name when the reset button is pressed.
    """

    hex_committed = Signal(str, str)
    pick_requested = Signal(str)
    reset_requested = Signal(str)

    def __init__(self, token: SemanticToken, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.token = token
        self._updating = False
        self.setObjectName(f"tokenRow_{token.value}")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(8)

        self.swatch_label = QLabel(self)
        self.swatch_label.setObjectName("tokenSwatch")
        self.swatch_label.setFixedSize(26, 22)
        self.swatch_label.setAccessibleName(f"{token.value} colour swatch")
        layout.addWidget(self.swatch_label)

        text_column = QVBoxLayout()
        text_column.setContentsMargins(0, 0, 0, 0)
        text_column.setSpacing(0)
        self.name_label = QLabel(TOKEN_LABELS[token], self)
        self.name_label.setObjectName("tokenName")
        self.token_label = QLabel(token.value, self)
        self.token_label.setObjectName("tokenLabel")
        self.token_label.setToolTip(TOKEN_DESCRIPTIONS[token])
        text_column.addWidget(self.name_label)
        text_column.addWidget(self.token_label)
        layout.addLayout(text_column, 1)

        self.rgb_label = QLabel("RGB 0, 0, 0", self)
        self.rgb_label.setObjectName("tokenRgb")
        self.rgb_label.setToolTip("Red, green and blue values of this colour.")
        layout.addWidget(self.rgb_label)

        self.hex_edit = QLineEdit(self)
        self.hex_edit.setObjectName("tokenHexEdit")
        self.hex_edit.setMaxLength(7)
        self.hex_edit.setFixedWidth(82)
        self.hex_edit.setAccessibleName(f"{token.value} HEX colour")
        self.hex_edit.setToolTip(f"HEX colour for {token.value}. Press Enter to apply.")
        self.hex_edit.editingFinished.connect(self._commit_hex)
        layout.addWidget(self.hex_edit)

        self.pick_button = QPushButton("Pick", self)
        self.pick_button.setObjectName("tokenPickButton")
        self.pick_button.setToolTip(f"Edit {token.value} with the colour wheel.")
        self.pick_button.setAccessibleName(f"Pick {token.value} colour")
        self.pick_button.clicked.connect(self._request_pick)
        layout.addWidget(self.pick_button)

        self.reset_button = QPushButton("Reset", self)
        self.reset_button.setObjectName("tokenResetButton")
        self.reset_button.setToolTip(f"Reset {token.value} to the template colour.")
        self.reset_button.setAccessibleName(f"Reset {token.value}")
        self.reset_button.clicked.connect(self._request_reset)
        layout.addWidget(self.reset_button)

    # -- Properties -------------------------------------------------------

    @property
    def color(self) -> str:
        """The HEX text shown in the field."""
        return self.hex_edit.text().strip()

    # -- Setting the colour ----------------------------------------------

    def set_color(
        self,
        color: str,
        *,
        border_hex: str | None = None,
        highlight_hex: str | None = None,
    ) -> None:
        """Show ``color`` in the swatch, RGB label and HEX field without signals."""
        self._updating = True
        try:
            self.hex_edit.setText(color)
        finally:
            self._updating = False
        red, green, blue = hex_to_rgb(color)
        self.rgb_label.setText(f"RGB {red}, {green}, {blue}")
        self.rgb_label.setToolTip(f"Red {red}, green {green}, blue {blue}")
        self.swatch_label.setPixmap(
            swatch_pixmap(
                color,
                24,
                20,
                border_hex=border_hex,
                highlight_hex=highlight_hex,
            )
        )
        self.swatch_label.setToolTip(color)
        self.hex_edit.setToolTip(f"HEX colour for {self.token.value}: {color}")

    # -- Signals ----------------------------------------------------------

    def _commit_hex(self) -> None:
        if self._updating:
            return
        self.hex_committed.emit(self.token.value, self.hex_edit.text())

    def _request_pick(self) -> None:
        self.pick_requested.emit(self.token.value)

    def _request_reset(self) -> None:
        self.reset_requested.emit(self.token.value)


class TokenEditor(QWidget):
    """Editor for all 14 semantic colour tokens."""

    hex_committed = Signal(str, str)
    pick_requested = Signal(str)
    reset_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("tokenEditor")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.rows: dict[str, TokenRow] = {}
        for token in REQUIRED_TOKENS:
            row = TokenRow(token, self)
            row.hex_committed.connect(self.hex_committed.emit)
            row.pick_requested.connect(self.pick_requested.emit)
            row.reset_requested.connect(self.reset_requested.emit)
            self.rows[token.value] = row
            layout.addWidget(row)

    def row_for(self, token: SemanticToken | str) -> TokenRow:
        """Return the row widget of one token.

        Raises
        ------
        KeyError
            When the token name is not known.
        """
        name = token.value if isinstance(token, SemanticToken) else str(token)
        try:
            return self.rows[name]
        except KeyError as exc:
            raise KeyError(f"Unknown colour token '{name}'.") from exc

    def set_colors(
        self,
        colors: Mapping[str, str],
        *,
        border_hex: str | None = None,
        highlight_hex: str | None = None,
    ) -> None:
        """Show ``colors`` in every token row."""
        for token in REQUIRED_TOKENS:
            self.rows[token.value].set_color(
                colors[token.value],
                border_hex=border_hex,
                highlight_hex=highlight_hex,
            )


__all__ = ["TOKEN_LABELS", "TokenEditor", "TokenRow"]
