"""Appearance settings page: built-in theme selection through ThemeManager.

The full Theme Customizer interface belongs to Version 1.0-F.  This page shows
the active theme and lets the user select Light, Dark or Pure Black Mode.
"""

from __future__ import annotations

from functools import partial

from PySide6.QtWidgets import QLabel, QRadioButton, QWidget

from app.core.errors import ConfigurationError, ThemeError
from app.themes import BUILTIN_THEME_IDS
from app.ui.settings.pages.base import SettingsPage


class AppearancePage(SettingsPage):
    """Theme selection page."""

    section_id = "appearance"
    title = "Appearance"

    def build_content(self) -> None:
        self.active_theme_label = QLabel("", self)
        self.active_theme_label.setObjectName("activeThemeLabel")
        self.active_theme_label.setWordWrap(True)
        self.page_layout.addWidget(self.active_theme_label)

        themes_label = QLabel("Built-in themes", self)
        themes_label.setObjectName("filterLabel")
        self.page_layout.addWidget(themes_label)

        self.theme_radios: dict[str, QRadioButton] = {}
        for theme_id in BUILTIN_THEME_IDS:
            theme = self.themes.get_theme(theme_id)
            radio = QRadioButton(theme.name, self)
            radio.setObjectName("themeRadio")
            radio.setAccessibleName(theme.name)
            radio.setToolTip(f"Theme id: {theme_id}")
            radio.toggled.connect(partial(self._on_theme_toggled, theme_id))
            self.theme_radios[theme_id] = radio
            self.page_layout.addWidget(radio)

        self.contrast_label = QLabel("", self)
        self.contrast_label.setObjectName("emptyState")
        self.contrast_label.setWordWrap(True)
        self.page_layout.addWidget(self.contrast_label)

        self.custom_note = QLabel(
            "Custom themes and the Theme Customizer interface arrive in Version 1.0-F. "
            "The selected theme is saved in the existing settings file.",
            self,
        )
        self.custom_note.setObjectName("emptyState")
        self.custom_note.setWordWrap(True)
        self.page_layout.addWidget(self.custom_note)

        self.refresh()

    # -- Reading and writing ----------------------------------------------

    def refresh(self) -> None:
        """Show the active theme, the built-in choices and the contrast status."""
        active = self.themes.active_theme
        self.active_theme_label.setText(f"Active theme: {active.name} ({active.id})")
        self._loading = True
        try:
            for theme_id, radio in self.theme_radios.items():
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
