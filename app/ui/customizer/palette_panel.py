"""Monochromatic palette generator panel of the Theme Customizer.

The panel uses the existing palette generator of Version 1.0-D through
:class:`~app.themes.customizer.ThemeCustomizer`.  It shows controls for the
shade count, minimum and maximum lightness, saturation and brightness, a
Generate Palette button and the generated shades as selectable swatches.
"""

from __future__ import annotations

from collections.abc import Mapping

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.core.errors import ThemeError
from app.themes import (
    DEFAULT_BRIGHTNESS,
    DEFAULT_MAX_LIGHTNESS,
    DEFAULT_MIN_LIGHTNESS,
    DEFAULT_SATURATION,
    DEFAULT_SHADE_COUNT,
    MAX_SATURATION_FACTOR,
    MAX_SHADE_COUNT,
    MIN_SATURATION_FACTOR,
    MIN_SHADE_COUNT,
    REQUIRED_TOKENS,
    Palette,
    ThemeCustomizer,
)
from app.ui.customizer.color_inputs import ColorSwatchButton
from app.ui.customizer.token_editor import TOKEN_LABELS

APPEARANCE_CHOICES: tuple[tuple[str, str], ...] = (
    ("Automatic (from the base colour)", "auto"),
    ("Dark interface mapping", "dark"),
    ("Light interface mapping", "light"),
)
"""Appearance choices for mapping palette shades to the semantic tokens."""

SWATCH_COLUMNS = 8
"""Number of shade swatches per row in the palette grid."""


class PalettePanel(QWidget):
    """Controls for the monochromatic palette generator and its shades.

    Signals
    -------
    status_message(str, bool)
        Emitted with a message and an error flag.
    theme_changed()
        Emitted after the palette was applied to the theme colours.
    """

    status_message = Signal(str, bool)
    theme_changed = Signal()

    def __init__(self, customizer: ThemeCustomizer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("palettePanel")
        self.customizer = customizer
        self._loading = False
        self._border_hex: str | None = None
        self._highlight_hex: str | None = None
        self.selected_shade: str | None = None
        self.swatches: list[ColorSwatchButton] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        controls = QGridLayout()
        controls.setHorizontalSpacing(8)
        controls.setVerticalSpacing(6)

        self.shade_count_spin = QSpinBox(self)
        self.shade_count_spin.setObjectName("shadeCountSpin")
        self.shade_count_spin.setRange(MIN_SHADE_COUNT, MAX_SHADE_COUNT)
        self.shade_count_spin.setValue(DEFAULT_SHADE_COUNT)
        self.shade_count_spin.setAccessibleName("Number of shades")
        self.shade_count_spin.setToolTip(
            f"Number of shades, from {MIN_SHADE_COUNT} to {MAX_SHADE_COUNT}."
        )

        self.min_lightness_spin = self._make_lightness_spin(
            "minLightnessSpin",
            "Minimum lightness",
            DEFAULT_MIN_LIGHTNESS,
        )
        self.max_lightness_spin = self._make_lightness_spin(
            "maxLightnessSpin",
            "Maximum lightness",
            DEFAULT_MAX_LIGHTNESS,
        )

        self.saturation_spin = QDoubleSpinBox(self)
        self.saturation_spin.setObjectName("saturationSpin")
        self.saturation_spin.setDecimals(2)
        self.saturation_spin.setSingleStep(0.05)
        self.saturation_spin.setRange(MIN_SATURATION_FACTOR, MAX_SATURATION_FACTOR)
        self.saturation_spin.setValue(DEFAULT_SATURATION)
        self.saturation_spin.setAccessibleName("Saturation factor")
        self.saturation_spin.setToolTip(
            f"Saturation factor from {MIN_SATURATION_FACTOR:g} (grey) to "
            f"{MAX_SATURATION_FACTOR:g} (more colour)."
        )

        self.brightness_spin = QDoubleSpinBox(self)
        self.brightness_spin.setObjectName("brightnessSpin")
        self.brightness_spin.setDecimals(2)
        self.brightness_spin.setSingleStep(0.05)
        self.brightness_spin.setRange(-1.0, 1.0)
        self.brightness_spin.setValue(DEFAULT_BRIGHTNESS)
        self.brightness_spin.setAccessibleName("Brightness adjustment")
        self.brightness_spin.setToolTip(
            "Brightness shift from -1 (toward black) to +1 (toward white)."
        )

        control_rows: tuple[tuple[str, QWidget], ...] = (
            ("Number of shades", self.shade_count_spin),
            ("Minimum lightness", self.min_lightness_spin),
            ("Maximum lightness", self.max_lightness_spin),
            ("Saturation", self.saturation_spin),
            ("Brightness", self.brightness_spin),
        )
        for row, (label_text, widget) in enumerate(control_rows):
            label = QLabel(label_text, self)
            label.setObjectName("filterLabel")
            controls.addWidget(label, row, 0)
            controls.addWidget(widget, row, 1)
        controls.setColumnStretch(1, 1)
        layout.addLayout(controls)

        self.generate_button = QPushButton("Generate Palette", self)
        self.generate_button.setObjectName("generatePaletteButton")
        self.generate_button.setToolTip("Generate monochromatic shades from the base colour.")
        self.generate_button.clicked.connect(self.generate_palette)
        layout.addWidget(self.generate_button)

        self.palette_label = QLabel(
            "No palette yet. Choose a base colour and select Generate Palette.", self
        )
        self.palette_label.setObjectName("emptyState")
        self.palette_label.setWordWrap(True)
        layout.addWidget(self.palette_label)

        self.swatch_container = QWidget(self)
        self.swatch_container.setObjectName("paletteSwatches")
        self.swatch_grid = QGridLayout(self.swatch_container)
        self.swatch_grid.setContentsMargins(0, 0, 0, 0)
        self.swatch_grid.setHorizontalSpacing(4)
        self.swatch_grid.setVerticalSpacing(4)
        self.swatch_grid.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.swatch_container)

        self.selected_label = QLabel("Selected shade: none", self)
        self.selected_label.setObjectName("emptyState")
        self.selected_label.setWordWrap(True)
        layout.addWidget(self.selected_label)

        target_row = QHBoxLayout()
        target_row.setSpacing(6)
        target_label = QLabel("Apply to", self)
        target_label.setObjectName("filterLabel")
        target_row.addWidget(target_label)
        self.target_combo = QComboBox(self)
        self.target_combo.setObjectName("paletteTargetCombo")
        self.target_combo.setAccessibleName("Token for the selected shade")
        self.target_combo.setToolTip(
            "Choose one semantic token, or all tokens with the automatic mapping."
        )
        self.target_combo.addItem("All tokens (automatic mapping)", "")
        for token in REQUIRED_TOKENS:
            self.target_combo.addItem(f"{TOKEN_LABELS[token]} ({token.value})", token.value)
        target_row.addWidget(self.target_combo, 1)
        layout.addLayout(target_row)

        appearance_row = QHBoxLayout()
        appearance_row.setSpacing(6)
        appearance_label = QLabel("Appearance", self)
        appearance_label.setObjectName("filterLabel")
        appearance_row.addWidget(appearance_label)
        self.appearance_combo = QComboBox(self)
        self.appearance_combo.setObjectName("paletteAppearanceCombo")
        self.appearance_combo.setAccessibleName("Appearance for the automatic mapping")
        for label_text, value in APPEARANCE_CHOICES:
            self.appearance_combo.addItem(label_text, value)
        appearance_row.addWidget(self.appearance_combo, 1)
        layout.addLayout(appearance_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(6)
        self.apply_shade_button = QPushButton("Apply Selected Shade", self)
        self.apply_shade_button.setObjectName("applyShadeButton")
        self.apply_shade_button.setToolTip(
            "Apply the selected shade to the token in 'Apply to', or to all tokens "
            "when 'All tokens' is selected."
        )
        self.apply_shade_button.clicked.connect(self.apply_selected_shade)
        action_row.addWidget(self.apply_shade_button)
        self.apply_palette_button = QPushButton("Apply Full Palette", self)
        self.apply_palette_button.setObjectName("applyPaletteButton")
        self.apply_palette_button.setToolTip(
            "Map every generated shade to the 14 semantic tokens."
        )
        self.apply_palette_button.clicked.connect(self.apply_palette)
        action_row.addWidget(self.apply_palette_button)
        layout.addLayout(action_row)

    # -- Construction helpers ---------------------------------------------

    def _make_lightness_spin(self, name: str, accessible_name: str, value: float) -> QDoubleSpinBox:
        """Create one lightness spin box from 0.00 to 1.00."""
        spin = QDoubleSpinBox(self)
        spin.setObjectName(name)
        spin.setDecimals(2)
        spin.setSingleStep(0.02)
        spin.setRange(0.0, 1.0)
        spin.setValue(value)
        spin.setAccessibleName(accessible_name)
        spin.setToolTip(f"{accessible_name} from 0.00 (black) to 1.00 (white).")
        return spin

    # -- Reading controls -------------------------------------------------

    def palette_settings(self) -> dict[str, float | int]:
        """Return the current palette settings of the controls."""
        return {
            "shade_count": int(self.shade_count_spin.value()),
            "min_lightness": float(self.min_lightness_spin.value()),
            "max_lightness": float(self.max_lightness_spin.value()),
            "saturation": float(self.saturation_spin.value()),
            "brightness": float(self.brightness_spin.value()),
        }

    # -- Swatches ---------------------------------------------------------

    def _clear_swatches(self) -> None:
        """Remove all shade swatch buttons."""
        for button in self.swatches:
            button.setParent(None)
            button.deleteLater()
        self.swatches = []
        self.selected_shade = None
        self.selected_label.setText("Selected shade: none")

    def _add_swatches(self, palette: Palette) -> None:
        """Create one clickable swatch button per shade of ``palette``."""
        self._clear_swatches()
        for index, shade in enumerate(palette.shades):
            button = ColorSwatchButton(shade, self.swatch_container)
            button.setProperty("shadeIndex", index)
            button.set_swatch_colors(
                border_hex=self._border_hex,
                highlight_hex=self._highlight_hex,
            )
            button.clicked.connect(
                lambda checked=False, hex_value=shade, swatch=button: self._on_shade_clicked(
                    hex_value, swatch
                )
            )
            self.swatch_grid.addWidget(button, index // SWATCH_COLUMNS, index % SWATCH_COLUMNS)
            self.swatches.append(button)

    def _on_shade_clicked(self, hex_value: str, swatch: ColorSwatchButton) -> None:
        """Select one shade and show it."""
        self.selected_shade = hex_value
        for button in self.swatches:
            button.setChecked(button is swatch)
        self.selected_label.setText(f"Selected shade: {hex_value}")
        self.selected_label.setToolTip(
            "Select Apply Selected Shade to apply this colour to the chosen token."
        )

    def set_theme_colors(self, colors: Mapping[str, str]) -> None:
        """Use theme colours for the swatch borders and the selection outline."""
        self._border_hex = colors.get("border")
        self._highlight_hex = colors.get("primary")
        for button in self.swatches:
            button.set_swatch_colors(
                border_hex=self._border_hex,
                highlight_hex=self._highlight_hex,
            )

    # -- Operations -------------------------------------------------------

    def generate_palette(self) -> Palette | None:
        """Generate a palette from the base colour and show its shades.

        Returns the palette, or ``None`` when generation failed.  A failure
        shows a readable message and keeps the old shades.
        """
        if not self.customizer.is_editing:
            self.status_message.emit("No theme is open for editing.", True)
            return None
        try:
            palette = self.customizer.generate_palette(**self.palette_settings())
        except ThemeError as exc:
            self.status_message.emit(f"Could not generate the palette: {exc}", True)
            return None
        self._add_swatches(palette)
        self.palette_label.setText(
            f"Palette for {palette.base_color}: {palette.shade_count} shades from dark to light. "
            "Click a shade to select it."
        )
        self.status_message.emit(
            f"Palette generated: {palette.shade_count} shades from {palette.base_color}.", False
        )
        return palette

    def apply_selected_shade(self) -> bool:
        """Apply the selected shade to the token in 'Apply to'.

        With 'All tokens' selected, the complete palette is mapped with the
        existing automatic mapping and the selected appearance.
        """
        if not self.customizer.is_editing:
            self.status_message.emit("No theme is open for editing.", True)
            return False
        if self.customizer.palette is None:
            self.status_message.emit("Generate a palette first.", True)
            return False
        target = self.target_combo.currentData()
        if not target:
            return self.apply_palette()
        if not self.selected_shade:
            self.status_message.emit("Select a shade first.", True)
            return False
        try:
            self.customizer.set_token(str(target), self.selected_shade)
        except ThemeError as exc:
            self.status_message.emit(f"Could not apply the shade: {exc}", True)
            return False
        self.status_message.emit(
            f"Applied {self.selected_shade} to {target}.", False
        )
        self.theme_changed.emit()
        return True

    def apply_palette(self) -> bool:
        """Map all shades of the generated palette to the 14 semantic tokens."""
        if not self.customizer.is_editing:
            self.status_message.emit("No theme is open for editing.", True)
            return False
        if self.customizer.palette is None:
            self.status_message.emit("Generate a palette first.", True)
            return False
        appearance = str(self.appearance_combo.currentData() or "auto")
        try:
            self.customizer.apply_palette(appearance=appearance)
        except ThemeError as exc:
            self.status_message.emit(f"Could not apply the palette: {exc}", True)
            return False
        self.status_message.emit("Palette applied to all 14 semantic colour tokens.", False)
        self.theme_changed.emit()
        return True

    def refresh_from_session(self) -> None:
        """Show the palette of the current editing session, if any."""
        self._loading = True
        try:
            if not self.customizer.is_editing:
                self._clear_swatches()
                self.palette_label.setText(
                    "No palette yet. Choose a base colour and select Generate Palette."
                )
                return
            palette = self.customizer.palette
            if palette is None:
                self._clear_swatches()
                self.shade_count_spin.setValue(DEFAULT_SHADE_COUNT)
                self.min_lightness_spin.setValue(DEFAULT_MIN_LIGHTNESS)
                self.max_lightness_spin.setValue(DEFAULT_MAX_LIGHTNESS)
                self.saturation_spin.setValue(DEFAULT_SATURATION)
                self.brightness_spin.setValue(DEFAULT_BRIGHTNESS)
                self.palette_label.setText(
                    "No palette yet. Choose a base colour and select Generate Palette."
                )
                return
            self.shade_count_spin.setValue(min(MAX_SHADE_COUNT, max(MIN_SHADE_COUNT, palette.shade_count)))
            self.min_lightness_spin.setValue(palette.min_lightness)
            self.max_lightness_spin.setValue(palette.max_lightness)
            self.saturation_spin.setValue(palette.saturation)
            self.brightness_spin.setValue(palette.brightness)
            self._add_swatches(palette)
            self.palette_label.setText(
                f"Palette for {palette.base_color}: {palette.shade_count} shades from dark to light. "
                "Click a shade to select it."
            )
        finally:
            self._loading = False


__all__ = ["APPEARANCE_CHOICES", "PalettePanel", "SWATCH_COLUMNS"]
