"""Import checks for every package and the main entry point."""

from __future__ import annotations

import importlib

import pytest

import app
import main
from app import APP_NAME, __version__

PACKAGES = [
    "app",
    "app.core",
    "app.database",
    "app.themes",
    "app.ui",
    "app.source_manager",
    "app.source_manager.adapters",
    "app.media",
    "app.tts",
    "app.background",
]

MODULES = [
    "app.core.config",
    "app.core.errors",
    "app.core.logging_setup",
    "app.core.paths",
    "app.background.tasks",
    "app.database",
    "app.database.base",
    "app.database.engine",
    "app.database.schema",
    "app.database.session",
    "app.database.models",
    "app.database.models.bookmark",
    "app.database.models.library",
    "app.database.models.progress",
    "app.database.models.settings",
    "app.database.models.source",
    "app.database.models.title",
    "app.themes",
    "app.themes.colors",
    "app.themes.contrast",
    "app.themes.customizer",
    "app.themes.defaults",
    "app.themes.definition",
    "app.themes.manager",
    "app.themes.palette_generator",
    "app.themes.storage",
    "app.themes.tokens",
    "app.ui",
    "app.ui.customizer",
    "app.ui.customizer.color_inputs",
    "app.ui.customizer.color_wheel",
    "app.ui.customizer.contrast_panel",
    "app.ui.customizer.customizer_window",
    "app.ui.customizer.palette_panel",
    "app.ui.customizer.preview",
    "app.ui.customizer.token_editor",
    "app.ui.main_window",
    "app.ui.navigation",
    "app.ui.theme_application",
    "app.ui.tray",
    "app.ui.tray.tray_icon",
    "app.ui.pages",
    "app.ui.pages.anime_page",
    "app.ui.pages.base",
    "app.ui.pages.discover_page",
    "app.ui.pages.home_page",
    "app.ui.pages.manga_page",
    "app.ui.pages.movie_page",
    "app.ui.pages.novels_page",
    "app.ui.pages.tv_series_page",
    "app.ui.settings",
    "app.ui.settings.settings_navigation",
    "app.ui.settings.settings_window",
    "app.ui.settings.pages",
    "app.ui.settings.pages.advanced_page",
    "app.ui.settings.pages.appearance_page",
    "app.ui.settings.pages.background_page",
    "app.ui.settings.pages.base",
    "app.ui.settings.pages.general_page",
    "app.ui.settings.pages.library_page",
    "app.ui.settings.pages.playback_page",
    "app.ui.settings.pages.reading_page",
    "app.ui.settings.pages.smart_preload_page",
    "app.ui.settings.pages.sources_page",
    "app.ui.settings.pages.storage_page",
    "app.ui.settings.pages.tts_page",
    "main",
]


@pytest.mark.parametrize("name", PACKAGES + MODULES)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name) is not None


def test_application_identity() -> None:
    assert APP_NAME == "MediaHub"
    assert __version__
    assert app.APP_NAME == "MediaHub"


def test_main_exposes_entry_points() -> None:
    assert callable(main.main)
    assert callable(main.build_runtime)
