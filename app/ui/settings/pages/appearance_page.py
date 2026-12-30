"""Appearance settings page: theme selection and Theme Customizer access.

The page shows the active theme, the built-in theme choices, the saved custom
themes and a clearly visible Customize Theme button.  The Theme Customizer
window itself belongs to Version 1.0-F and opens from that button.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from app.core.errors import ConfigurationError, ThemeError
from app.themes import BUILTIN_THEME_IDS
from app.ui.settings.pages.base import SettingsPage


class AppearancePage(SettingsPage):
    """Theme selection page with access to the Theme Customizer."""

    section_id = "appearance"
    title = "Appearance"

    customize_requested = Signal()
    """Emitted when the Customize Theme button is pressed."""

    def build_content(self) -> None:
        self.theme_group = QButtonGroup(self)
        self.theme_group.setExclusive(True)

        self.active_theme_label = QLabel("", self)
        self.active_theme_label.setObjectName("activeThemeLabel")
        self.active_theme_label.setWordWrap(True)
        self.page_layout.addWidget(self.active_theme_label)

        self.customize_button = QPushButton("Customize Theme...", self)
        self.customize_button.setObjectName("customizeThemeButton")
        self.customize_button.setAccessibleName("Customize Theme")
        self.customize_button.setToolTip(
            "Open the Theme Customizer to create, edit, preview and save your own theme."
        )
        self.customize_button.clicked.connect(lambda checked=False: self.customize_requested.emit())
        self.page_layout.addWidget(self.customize_button)

        themes_label = QLabel("Built-in themes", self)
        themes_label.setObjectName("filterLabel")
        self.page_layout.addWidget(themes_label)

        self.theme_radios: dict[str, QRadioButton] = {}
        for theme_id in BUILTIN_THEME_IDS:
            theme = self.themes.get_theme(theme_id)
            radio = self._make_theme_radio(theme_id, theme.name)
            self.theme_radios[theme_id] = radio

        custom_label = QLabel("Custom themes", self)
        custom_label.setObjectName("filterLabel")
        self.page_layout.addWidget(custom_label)

        self.custom_themes_container = QWidget(self)
        self.custom_themes_container.setObjectName("customThemesContainer")
        self.custom_themes_layout = QVBoxLayout(self.custom_themes_container)
        self.custom_themes_layout.setContentsMargins(0, 0, 0, 0)
        self.custom_themes_layout.setSpacing(6)
        self.page_layout.addWidget(self.custom_themes_container)

        self.custom_radios: dict[str, QRadioButton] = {}
        self.custom_empty_label = QLabel(
            "No custom themes yet. Select Customize Theme... to create one.", self
        )
        self.custom_empty_label.setObjectName("emptyState")
        self.custom_empty_label.setWordWrap(True)
        self.page_layout.addWidget(self.custom_empty_label)

        self.contrast_label = QLabel("", self)
        self.contrast_label.setObjectName("emptyState")
        self.contrast_label.setWordWrap(True)
        self.page_layout.addWidget(self.contrast_label)

        self.custom_note = QLabel(
            "Custom themes appear above after you save them in the Theme Customizer "
            "(Version 1.0-F and later). The selected theme is saved in the existing settings file.",
            self,
        )
        self.custom_note.setObjectName("emptyState")
        self.custom_note.setWordWrap(True)
        self.page_layout.addWidget(self.custom_note)

        self.theme_application.theme_changed.connect(self._on_external_theme_change)
        self.refresh()

    def _make_theme_radio(self, theme_id: str, name: str) -> QRadioButton:
        """Create one theme radio button and add it to the exclusive group."""
        radio = QRadioButton(name, self)
        radio.setObjectName("themeRadio")
        radio.setAccessibleName(name)
        radio.setToolTip(f"Theme id: {theme_id}")
        radio.toggled.connect(partial(self._on_theme_toggled, theme_id))
        self.theme_group.addButton(radio)
        self.page_layout.addWidget(radio)
        return radio

    # -- Reading and writing ----------------------------------------------

    def refresh(self) -> None:
        """Show the active theme, the theme choices and the contrast status."""
        active = self.themes.active_theme
        self.active_theme_label.setText(f"Active theme: {active.name} ({active.id})")
        self._rebuild_custom_theme_radios()
        self._loading = True
        try:
            for theme_id, radio in self.theme_radios.items():
                radio.setChecked(theme_id == active.id)
            for theme_id, radio in self.custom_radios.items():
                radio.setChecked(theme_id == active.id)
        finally:
            self._loading = False
        report = self.themes.get_contrast_report()
        if report.passed:
            self.contrast_label.setText(
                "Contrast check: all 21 checked colour pairs pass WCAG AA (4.5:1)."
            )
        else:
            self.contrast_label.setText(
                f"Contrast check: {len(report.failures)} of 21 checked colour pairs are below WCAG AA (4.5:1)."
            )

    def _rebuild_custom_theme_radios(self) -> None:
        """Create one radio button for every saved custom theme."""
        for radio in self.custom_radios.values():
            self.theme_group.removeButton(radio)
            radio.setParent(None)
            radio.deleteLater()
        self.custom_radios = {}
        for theme in self.themes.list_themes():
            if theme.built_in or theme.id in BUILTIN_THEME_IDS:
                continue
            radio = QRadioButton(theme.name, self.custom_themes_container)
            radio.setObjectName("themeRadio")
            radio.setAccessibleName(theme.name)
            radio.setToolTip(f"Custom theme id: {theme.id}")
            radio.toggled.connect(partial(self._on_theme_toggled, theme.id))
            self.theme_group.addButton(radio)
            self.custom_themes_layout.addWidget(radio)
            self.custom_radios[theme.id] = radio
        self.custom_empty_label.setVisible(not self.custom_radios)

    def _on_external_theme_change(self, _theme_id: str) -> None:
        """Follow a theme switch that was made in the Theme Customizer."""
        self.refresh()

    def _on_theme_toggled(self, theme_id: str, checked: bool) -> None:
        if self._loading or not checked:
            return
        if theme_id == self.themes.active_theme_id:
            return
        try:
            theme = self.theme_application.set_theme(theme_id)
        except (ThemeError, ConfigurationError) as exc:
            self.show_message(f"Could not switch the theme: {exc}", error=True)
            self.refresh()
            return
        self.show_message(f"Theme switched to {theme.name}.", success=True)
        self.refresh()
