"""Settings window: a separate window with eleven category pages.

Settings is opened from the sidebar or the header of the main window.  It is
not an eighth primary navigation tab.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME
from app.core.config import ConfigManager
from app.core.paths import AppPaths
from app.themes import ThemeManager
from app.ui.settings.pages import (
    AdvancedPage,
    AppearancePage,
    BackgroundPage,
    GeneralPage,
    LibraryPage,
    PlaybackPage,
    ReadingPage,
    SettingsPage,
    SmartPreloadPage,
    SourcesPage,
    StoragePage,
    TtsPage,
)
from app.ui.settings.settings_navigation import SettingsNavigation
from app.ui.theme_application import ThemeApplication


@dataclass(frozen=True)
class SettingsSection:
    """One Settings category: identifier, label and page class."""

    section_id: str
    label: str
    page_class: type[SettingsPage]


SETTINGS_SECTIONS: tuple[SettingsSection, ...] = (
    SettingsSection("general", "General", GeneralPage),
    SettingsSection("appearance", "Appearance", AppearancePage),
    SettingsSection("sources", "Sources", SourcesPage),
    SettingsSection("playback", "Playback", PlaybackPage),
    SettingsSection("reading", "Reading", ReadingPage),
    SettingsSection("tts", "TTS", TtsPage),
    SettingsSection("smart-preload", "Smart Preload", SmartPreloadPage),
    SettingsSection("background", "Background", BackgroundPage),
    SettingsSection("storage", "Storage", StoragePage),
    SettingsSection("library", "Library", LibraryPage),
    SettingsSection("advanced", "Advanced", AdvancedPage),
)
"""The eleven Settings sections in display order."""

SETTINGS_SECTION_IDS: tuple[str, ...] = tuple(section.section_id for section in SETTINGS_SECTIONS)
"""Identifiers of the eleven Settings sections in display order."""

SETTINGS_SECTION_LABELS: tuple[str, ...] = tuple(section.label for section in SETTINGS_SECTIONS)
"""Labels of the eleven Settings sections in display order."""

SETTINGS_DEFAULT_SECTION = "general"


class SettingsWindow(QDialog):
    """The MediaHub Settings window.

    The window has a category navigation on the left and one page per section
    on the right.  Pages save their changes through the existing
    :class:`~app.core.config.ConfigManager` and switch themes through the
    existing :class:`~app.themes.manager.ThemeManager`.
    """

    def __init__(
        self,
        config_manager: ConfigManager,
        themes: ThemeManager,
        theme_application: ThemeApplication,
        paths: AppPaths | None = None,
        *,
        database: object | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("settingsWindow")
        self.setWindowTitle(f"{APP_NAME} - Settings")
        self.setModal(False)
        self.setMinimumSize(820, 560)
        self.resize(940, 640)
        self.config_manager = config_manager
        self.themes = themes
        self.theme_application = theme_application
        self.paths = paths if paths is not None else config_manager.paths
        self.database = database
        self._current_section_id = ""

        root = QHBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(18)

        self.navigation = SettingsNavigation(parent=self)
        self.navigation.setFixedWidth(210)
        self.navigation.section_changed.connect(self.select_section)
        root.addWidget(self.navigation)

        self.stack = QStackedWidget(self)
        self.stack.setObjectName("settingsStack")
        self.pages: dict[str, SettingsPage] = {}
        for section in SETTINGS_SECTIONS:
            page = section.page_class(
                config_manager=config_manager,
                themes=themes,
                theme_application=theme_application,
                paths=self.paths,
                database=database,
                parent=self.stack,
            )
            self.pages[section.section_id] = page
            self.stack.addWidget(page)
        root.addWidget(self.stack, 1)

        self.section_ids: tuple[str, ...] = SETTINGS_SECTION_IDS
        self.section_labels: tuple[str, ...] = SETTINGS_SECTION_LABELS
        self.select_section(SETTINGS_DEFAULT_SECTION)

    # -- Properties -------------------------------------------------------

    @property
    def current_section_id(self) -> str:
        """Identifier of the section that is shown now."""
        return self._current_section_id

    @property
    def current_page(self) -> SettingsPage:
        """The page widget that is shown now."""
        return self.pages[self._current_section_id]

    def page_for(self, section_id: str) -> SettingsPage:
        """Return the page of one section.

        Raises
        ------
        KeyError
            When the section identifier is not known.
        """
        try:
            return self.pages[section_id]
        except KeyError as exc:
            raise KeyError(
                f"Unknown settings section '{section_id}'. Valid sections: "
                + ", ".join(self.section_ids)
            ) from exc

    # -- Operations -------------------------------------------------------

    def select_section(self, section_id: str) -> SettingsPage:
        """Show the page of ``section_id`` and select its category.

        Raises
        ------
        KeyError
            When the section identifier is not known.
        """
        page = self.page_for(section_id)
        self._current_section_id = section_id
        self.stack.setCurrentWidget(page)
        self.navigation.set_current(section_id)
        page.refresh()
        return page

    def showEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().showEvent(event)
        if self._current_section_id:
            self.current_page.refresh()


__all__ = [
    "SETTINGS_DEFAULT_SECTION",
    "SETTINGS_SECTION_IDS",
    "SETTINGS_SECTION_LABELS",
    "SETTINGS_SECTIONS",
    "SettingsSection",
    "SettingsWindow",
]
