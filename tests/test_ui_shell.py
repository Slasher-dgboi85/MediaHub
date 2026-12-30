"""Tests of the MediaHub desktop shell: main window and primary navigation."""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QMessageBox, QPushButton, QStackedWidget

from app.ui import (
    NAVIGATION_LABELS,
    NAVIGATION_PAGE_IDS,
    PRIMARY_NAV_ITEMS,
    AnimePage,
    DiscoverPage,
    HomePage,
    MainWindow,
    MangaPage,
    MoviePage,
    NovelsPage,
    TvSeriesPage,
    find_window_icon,
)
from app.ui.navigation import Sidebar
from app.ui.settings import SettingsWindow

EXPECTED_LABELS = ("Home", "Discover", "Anime", "Movie", "TV Series", "Manga / Manhwa", "Novels")
EXPECTED_PAGES = (HomePage, DiscoverPage, AnimePage, MoviePage, TvSeriesPage, MangaPage, NovelsPage)


@pytest.fixture
def window(ui_runtime: SimpleNamespace, dispose_window: Any) -> Iterator[MainWindow]:
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    main_window.show()
    ui_runtime.qapp.processEvents()
    yield main_window
    dispose_window(main_window)


# -- Window creation --------------------------------------------------------


def test_main_window_is_created(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    assert isinstance(window, QMainWindow)
    assert window.isVisible() is True
    assert window.windowTitle() == "MediaHub - Home"
    assert isinstance(window.stack, QStackedWidget)
    assert window.windowIcon().isNull() is True  # no icon file exists in assets/icons
    assert find_window_icon(ui_runtime.paths) is None


def test_default_page_is_home(window: MainWindow) -> None:
    assert window.current_page_id == "home"
    assert isinstance(window.current_page, HomePage)
    assert window.header_title.text() == "Home"
    assert window.sidebar.navigation.current_page_id == "home"


def test_window_size_and_minimum_size_come_from_config(
    window: MainWindow, ui_runtime: SimpleNamespace
) -> None:
    config_window = ui_runtime.manager.config.window
    assert window.size() == QSize(config_window.width, config_window.height)
    assert window.minimumSize() == QSize(config_window.min_width, config_window.min_height)
    assert window.minimumWidth() == 960
    assert window.minimumHeight() == 600


def test_window_is_resizable(window: MainWindow) -> None:
    assert window.maximumWidth() > window.minimumWidth()
    assert window.maximumHeight() > window.minimumHeight()


def test_custom_window_size_from_config(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    config = ui_runtime.manager.config
    updated = replace(config, window=replace(config.window, width=1400, height=900, min_width=800, min_height=500))
    ui_runtime.manager.save(updated)
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    try:
        assert main_window.size() == QSize(1400, 900)
        assert main_window.minimumSize() == QSize(800, 500)
    finally:
        dispose_window(main_window)


def test_start_maximized_preference_is_applied(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    config = ui_runtime.manager.config
    updated = replace(config, window=replace(config.window, start_maximized=True))
    ui_runtime.manager.save(updated)
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    try:
        main_window.show()
        ui_runtime.qapp.processEvents()
        assert main_window._maximized_on_show is False
        assert bool(main_window.windowState() & Qt.WindowState.WindowMaximized)
    finally:
        dispose_window(main_window)


def test_last_page_is_restored_when_enabled(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    config = ui_runtime.manager.config
    updated = replace(config, startup=replace(config.startup, restore_last_page=True, last_page="manga"))
    ui_runtime.manager.save(updated)
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    try:
        assert main_window.current_page_id == "manga"
        assert main_window.windowTitle() == "MediaHub - Manga / Manhwa"
    finally:
        dispose_window(main_window)


def test_last_page_is_not_restored_when_disabled(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    config = ui_runtime.manager.config
    updated = replace(config, startup=replace(config.startup, restore_last_page=False, last_page="novels"))
    ui_runtime.manager.save(updated)
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    try:
        assert main_window.current_page_id == "home"
    finally:
        dispose_window(main_window)


def test_unknown_saved_last_page_falls_back_to_home(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    config = ui_runtime.manager.config
    updated = replace(config, startup=replace(config.startup, restore_last_page=True, last_page="missing-page"))
    ui_runtime.manager.save(updated)
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    try:
        assert main_window.current_page_id == "home"
    finally:
        dispose_window(main_window)


# -- Header and sidebar -----------------------------------------------------


def test_header_contains_title_search_placeholder_and_settings(window: MainWindow) -> None:
    assert window.header_title.text() == "Home"
    assert window.header_search.isEnabled() is False
    assert window.header_search.placeholderText() != ""
    assert window.header_settings_button.text() == "Settings"
    assert window.status_slot.objectName() == "headerStatusSlot"


def test_sidebar_has_brand_navigation_and_settings_access(window: MainWindow) -> None:
    sidebar = window.sidebar
    assert isinstance(sidebar, Sidebar)
    brand = sidebar.findChild(QLabel, "brandTitle")
    assert brand is not None and brand.text() == "MediaHub"
    assert sidebar.settings_button.text() == "Settings"
    assert sidebar.settings_button.isEnabled() is True
    assert len(sidebar.navigation.buttons()) == 7


def test_sidebar_settings_button_opens_the_settings_window(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    window.sidebar.settings_button.click()
    ui_runtime.qapp.processEvents()
    settings_window = window.settings_window
    assert isinstance(settings_window, SettingsWindow)
    assert settings_window.isVisible() is True
    assert settings_window.windowTitle() == "MediaHub - Settings"


def test_header_settings_button_opens_the_same_settings_window(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    first = window.open_settings()
    ui_runtime.qapp.processEvents()
    window.header_settings_button.click()
    ui_runtime.qapp.processEvents()
    assert window.settings_window is first
    assert window.open_settings() is first


# -- Seven primary navigation items ----------------------------------------


def test_navigation_has_exactly_seven_primary_items(window: MainWindow) -> None:
    assert NAVIGATION_LABELS == EXPECTED_LABELS
    assert len(NAVIGATION_LABELS) == 7
    assert len(PRIMARY_NAV_ITEMS) == 7
    assert NAVIGATION_PAGE_IDS == ("home", "discover", "anime", "movie", "tv-series", "manga", "novels")
    assert len(window.sidebar.navigation.buttons()) == 7
    assert window.stack.count() == 7
    assert len(window.pages) == 7


def test_navigation_button_labels_and_order(window: MainWindow) -> None:
    labels = tuple(button.text() for button in window.sidebar.navigation.buttons())
    assert labels == EXPECTED_LABELS


def test_settings_is_not_an_eighth_navigation_item(window: MainWindow) -> None:
    labels = tuple(button.text() for button in window.sidebar.navigation.buttons())
    assert "Settings" not in labels
    assert "settings" not in NAVIGATION_PAGE_IDS
    assert "settings" not in window.page_ids
    assert "Source Manager" not in labels
    assert len(labels) == 7


def test_each_navigation_item_has_the_correct_page_class(window: MainWindow) -> None:
    for item, page_class in zip(PRIMARY_NAV_ITEMS, EXPECTED_PAGES):
        page = window.page_for(item.page_id)
        assert isinstance(page, page_class)
        assert page.page_id == item.page_id
        assert page.title == item.label


@pytest.mark.parametrize(
    ("page_id", "label", "page_class"),
    [
        ("home", "Home", HomePage),
        ("discover", "Discover", DiscoverPage),
        ("anime", "Anime", AnimePage),
        ("movie", "Movie", MoviePage),
        ("tv-series", "TV Series", TvSeriesPage),
        ("manga", "Manga / Manhwa", MangaPage),
        ("novels", "Novels", NovelsPage),
    ],
)
def test_navigation_item_opens_the_correct_page(
    window: MainWindow,
    ui_runtime: SimpleNamespace,
    page_id: str,
    label: str,
    page_class: type,
) -> None:
    button = window.sidebar.navigation.button(page_id)
    button.click()
    ui_runtime.qapp.processEvents()

    assert window.current_page_id == page_id
    assert isinstance(window.current_page, page_class)
    assert window.stack.currentWidget() is window.pages[page_id]
    assert window.header_title.text() == label
    assert window.windowTitle() == f"MediaHub - {label}"
    assert window.sidebar.navigation.current_page_id == page_id
    assert button.isChecked() is True


def test_only_one_navigation_item_is_selected(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    window.sidebar.navigation.button("movie").click()
    ui_runtime.qapp.processEvents()
    checked = [button.text() for button in window.sidebar.navigation.buttons() if button.isChecked()]
    assert checked == ["Movie"]


def test_active_navigation_item_has_a_distinct_selected_state(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    buttons = window.sidebar.navigation.buttons()
    window.sidebar.navigation.button("anime").click()
    ui_runtime.qapp.processEvents()
    states = {button.text(): button.isChecked() for button in buttons}
    assert states["Anime"] is True
    assert sum(states.values()) == 1
    assert window.sidebar.navigation.button("anime").property("pageId") == "anime"


def test_navigate_switches_page_and_title(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    page = window.navigate("novels", focus=False)
    ui_runtime.qapp.processEvents()
    assert isinstance(page, NovelsPage)
    assert window.current_page_id == "novels"
    assert window.windowTitle() == "MediaHub - Novels"
    assert window.sidebar.navigation.button("novels").isChecked() is True


def test_navigate_rejects_unknown_page(window: MainWindow) -> None:
    with pytest.raises(ValueError, match="Unknown page"):
        window.navigate("settings")
    with pytest.raises(ValueError, match="Unknown page"):
        window.page_for("settings")
    with pytest.raises(ValueError, match="Unknown page"):
        window.title_for("missing")


def test_navigation_shortcuts_are_registered(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    assert len(window.navigation_shortcuts) == 7
    window.navigation_shortcuts[4].activated.emit()  # Alt+5
    ui_runtime.qapp.processEvents()
    assert window.current_page_id == "tv-series"


def test_settings_shortcut_opens_settings(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    window.settings_shortcut.activated.emit()
    ui_runtime.qapp.processEvents()
    assert isinstance(window.settings_window, SettingsWindow)
    assert window.settings_window.isVisible() is True


# -- Closing behaviour -------------------------------------------------------


def test_closing_the_window_saves_the_last_page(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    window.navigate("manga", focus=False)
    window.close()
    ui_runtime.qapp.processEvents()
    saved = json.loads(ui_runtime.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["startup"]["last_page"] == "manga"


def test_closing_the_window_keeps_the_last_page_when_restore_is_disabled(
    ui_runtime: SimpleNamespace, dispose_window: Any
) -> None:
    config = ui_runtime.manager.config
    updated = replace(config, startup=replace(config.startup, restore_last_page=False, last_page="home"))
    ui_runtime.manager.save(updated)
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    main_window.navigate("anime", focus=False)
    main_window.close()
    ui_runtime.qapp.processEvents()
    saved = json.loads(ui_runtime.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["startup"]["last_page"] == "home"
    dispose_window(main_window)


def test_confirm_on_exit_can_keep_the_window_open(
    ui_runtime: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, dispose_window: Any
) -> None:
    config = ui_runtime.manager.config
    ui_runtime.manager.save(replace(config, general=replace(config.general, confirm_on_exit=True)))
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    main_window.show()
    ui_runtime.qapp.processEvents()
    try:
        monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.No)
        main_window.close()
        ui_runtime.qapp.processEvents()
        assert main_window.isVisible() is True

        monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: QMessageBox.StandardButton.Yes)
        main_window.close()
        ui_runtime.qapp.processEvents()
        assert main_window.isVisible() is False
    finally:
        dispose_window(main_window)


def test_settings_window_is_not_added_to_primary_navigation(window: MainWindow, ui_runtime: SimpleNamespace) -> None:
    window.open_settings()
    ui_runtime.qapp.processEvents()
    assert len(window.sidebar.navigation.buttons()) == 7
    assert window.stack.count() == 7
    assert all(isinstance(button, QPushButton) for button in window.sidebar.navigation.buttons())
    assert NAVIGATION_LABELS == EXPECTED_LABELS
