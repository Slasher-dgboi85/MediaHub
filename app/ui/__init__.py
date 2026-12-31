"""User interface package (PySide6 desktop shell, Version 1.0-E).

Structure:

* :mod:`app.ui.main_window` - main window with sidebar, header and pages.
* :mod:`app.ui.navigation` - the seven primary navigation items and sidebar.
* :mod:`app.ui.theme_application` - turns semantic theme tokens into the Qt
  style sheet and applies it to the application.
* :mod:`app.ui.pages` - the seven primary pages.
* :mod:`app.ui.settings` - the Settings window with eleven section pages.
* :mod:`app.ui.customizer` - the Theme Customizer window (Version 1.0-F).
* :mod:`app.ui.tray` - system tray icon, menu and notifications (Version 1.0-G).

Every colour in the interface comes from :class:`~app.themes.manager.ThemeManager`
through the semantic colour tokens.  Page modules never contain colour values.
"""

from __future__ import annotations

from app.ui.main_window import PAGE_TITLES, MainWindow, find_window_icon
from app.ui.navigation import (
    NAVIGATION_LABELS,
    NAVIGATION_PAGE_IDS,
    PRIMARY_NAV_ITEMS,
    NavigationItem,
    NavigationSidebar,
    Sidebar,
)
from app.ui.pages import (
    AnimePage,
    BasePage,
    DiscoverPage,
    HomePage,
    MangaPage,
    MoviePage,
    NovelsPage,
    TvSeriesPage,
)
from app.ui.customizer import ThemeCustomizerWindow
from app.ui.settings import SETTINGS_SECTIONS, SettingsWindow
from app.ui.theme_application import ThemeApplication, build_stylesheet, build_tray_icon
from app.ui.tray import TrayController

__all__ = [
    "AnimePage",
    "BasePage",
    "DiscoverPage",
    "HomePage",
    "MainWindow",
    "MangaPage",
    "MoviePage",
    "NAVIGATION_LABELS",
    "NAVIGATION_PAGE_IDS",
    "NavigationItem",
    "NavigationSidebar",
    "NovelsPage",
    "PAGE_TITLES",
    "PRIMARY_NAV_ITEMS",
    "SETTINGS_SECTIONS",
    "SettingsWindow",
    "Sidebar",
    "ThemeApplication",
    "ThemeCustomizerWindow",
    "TrayController",
    "TvSeriesPage",
    "build_stylesheet",
    "build_tray_icon",
    "find_window_icon",
]
