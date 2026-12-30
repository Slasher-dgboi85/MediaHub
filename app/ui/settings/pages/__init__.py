"""The eleven Settings pages of MediaHub.

Each page is a separate module and a separate widget.  Pages read and save
values through the existing :class:`~app.core.config.ConfigManager`.
"""

from __future__ import annotations

from app.ui.settings.pages.advanced_page import DEVELOPMENT_STAGE, AdvancedPage
from app.ui.settings.pages.appearance_page import AppearancePage
from app.ui.settings.pages.background_page import BackgroundPage
from app.ui.settings.pages.base import PlaceholderSettingsPage, SettingsPage, repolish
from app.ui.settings.pages.general_page import LANGUAGE_CHOICES, GeneralPage
from app.ui.settings.pages.library_page import LibraryPage
from app.ui.settings.pages.playback_page import PlaybackPage
from app.ui.settings.pages.reading_page import ReadingPage
from app.ui.settings.pages.smart_preload_page import SmartPreloadPage
from app.ui.settings.pages.sources_page import SourcesPage
from app.ui.settings.pages.storage_page import STORAGE_PATH_LABELS, StoragePage
from app.ui.settings.pages.tts_page import TtsPage

__all__ = [
    "AdvancedPage",
    "AppearancePage",
    "BackgroundPage",
    "DEVELOPMENT_STAGE",
    "GeneralPage",
    "LANGUAGE_CHOICES",
    "LibraryPage",
    "PlaceholderSettingsPage",
    "PlaybackPage",
    "ReadingPage",
    "STORAGE_PATH_LABELS",
    "SettingsPage",
    "SmartPreloadPage",
    "SourcesPage",
    "StoragePage",
    "TtsPage",
    "repolish",
]
