"""Settings window, category navigation and the eleven Settings pages."""

from __future__ import annotations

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
from app.ui.settings.settings_navigation import (
    SETTINGS_SECTION_IDS,
    SETTINGS_SECTION_LABELS,
    SETTINGS_SECTION_TITLES,
    SettingsNavigation,
)
from app.ui.settings.settings_window import (
    SETTINGS_DEFAULT_SECTION,
    SETTINGS_SECTIONS,
    SettingsSection,
    SettingsWindow,
)

__all__ = [
    "SETTINGS_DEFAULT_SECTION",
    "SETTINGS_SECTIONS",
    "SETTINGS_SECTION_IDS",
    "SETTINGS_SECTION_LABELS",
    "SETTINGS_SECTION_TITLES",
    "AdvancedPage",
    "AppearancePage",
    "BackgroundPage",
    "GeneralPage",
    "LibraryPage",
    "PlaybackPage",
    "ReadingPage",
    "SettingsNavigation",
    "SettingsPage",
    "SettingsSection",
    "SettingsWindow",
    "SmartPreloadPage",
    "SourcesPage",
    "StoragePage",
    "TtsPage",
]
