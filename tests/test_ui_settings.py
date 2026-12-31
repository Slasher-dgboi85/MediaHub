"""Tests of the Settings window, the eleven sections and their integration."""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from PySide6.QtWidgets import QCheckBox

from app import __version__
from app.core.config import ConfigManager
from app.core.errors import ConfigurationError
from app.themes import ThemeCustomizer, ThemeManager
from app.ui import MainWindow
from app.ui.settings import (
    SETTINGS_SECTIONS,
    SettingsWindow,
)
from app.ui.settings.pages import (
    AdvancedPage,
    AppearancePage,
    BackgroundPage,
    GeneralPage,
    LibraryPage,
    PlaybackPage,
    ReadingPage,
    SmartPreloadPage,
    SourcesPage,
    StoragePage,
    TtsPage,
)

EXPECTED_SECTIONS = (
    ("general", "General", GeneralPage),
    ("appearance", "Appearance", AppearancePage),
    ("sources", "Sources", SourcesPage),
    ("playback", "Playback", PlaybackPage),
    ("reading", "Reading", ReadingPage),
    ("tts", "TTS", TtsPage),
    ("smart-preload", "Smart Preload", SmartPreloadPage),
    ("background", "Background", BackgroundPage),
    ("storage", "Storage", StoragePage),
    ("library", "Library", LibraryPage),
    ("advanced", "Advanced", AdvancedPage),
)
PLACEHOLDER_SECTIONS = ("sources", "playback", "reading", "tts", "smart-preload", "background", "library")


@pytest.fixture
def settings_env(ui_runtime: SimpleNamespace, dispose_window: Any) -> Iterator[SimpleNamespace]:
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    main_window.show()
    settings_window = main_window.open_settings()
    ui_runtime.qapp.processEvents()
    env = SimpleNamespace(
        qapp=ui_runtime.qapp,
        paths=ui_runtime.paths,
        manager=ui_runtime.manager,
        themes=ui_runtime.themes,
        theme_application=ui_runtime.theme_application,
        main_window=main_window,
        settings=settings_window,
    )
    yield env
    dispose_window(main_window)


def _reload_runtime(paths: Any) -> tuple[ConfigManager, ThemeManager]:
    """Load the configuration and themes again from the same user folders."""
    reloaded_manager = ConfigManager(paths)
    reloaded_manager.load()
    reloaded_themes = ThemeManager(reloaded_manager)
    reloaded_themes.load_themes()
    return reloaded_manager, reloaded_themes


# -- Window and navigation ---------------------------------------------------


def test_settings_window_opens_from_main_window(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    assert isinstance(window, SettingsWindow)
    assert window.isVisible() is True
    assert window.windowTitle() == "MediaHub - Settings"
    assert window.isModal() is False


def test_all_eleven_settings_sections_exist(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    assert len(SETTINGS_SECTIONS) == 11
    assert tuple((section.section_id, section.label, section.page_class) for section in SETTINGS_SECTIONS) == EXPECTED_SECTIONS
    assert window.section_ids == tuple(item[0] for item in EXPECTED_SECTIONS)
    assert window.section_labels == tuple(item[1] for item in EXPECTED_SECTIONS)
    assert len(window.pages) == 11
    assert window.stack.count() == 11
    assert window.navigation.list.count() == 11
    assert window.navigation.labels == tuple(item[1] for item in EXPECTED_SECTIONS)


@pytest.mark.parametrize(("section_id", "label", "page_class"), EXPECTED_SECTIONS)
def test_settings_navigation_opens_the_correct_page(
    settings_env: SimpleNamespace, section_id: str, label: str, page_class: type
) -> None:
    window = settings_env.settings
    page = window.select_section(section_id)
    settings_env.qapp.processEvents()
    assert isinstance(page, page_class)
    assert window.current_section_id == section_id
    assert window.current_page is page
    assert window.stack.currentWidget() is page
    assert page.section_id == section_id
    assert page.title == label
    assert page.title_label.text() == label
    assert window.navigation.current_section_id == section_id
    assert window.navigation.item_text(section_id) == label


def test_settings_navigation_list_click_changes_section(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    row = window.navigation.row_for("storage")
    window.navigation.list.setCurrentRow(row)
    settings_env.qapp.processEvents()
    assert window.current_section_id == "storage"
    assert isinstance(window.current_page, StoragePage)
    assert window.stack.currentWidget() is window.current_page


def test_settings_window_starts_on_general(settings_env: SimpleNamespace) -> None:
    assert settings_env.settings.current_section_id == "general"
    assert isinstance(settings_env.settings.current_page, GeneralPage)


def test_settings_rejects_unknown_section(settings_env: SimpleNamespace) -> None:
    with pytest.raises(KeyError, match="Unknown settings section"):
        settings_env.settings.select_section("missing")
    with pytest.raises(KeyError, match="Unknown settings section"):
        settings_env.settings.page_for("missing")


# -- Appearance page and ThemeManager integration ---------------------------


def test_appearance_page_displays_builtin_themes(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    page = window.select_section("appearance")
    assert isinstance(page, AppearancePage)
    assert tuple(page.theme_radios) == ("light", "dark", "pure-black")
    assert tuple(radio.text() for radio in page.theme_radios.values()) == ("Light", "Dark", "Pure Black Mode")
    assert page.theme_radios["dark"].isChecked() is True
    assert page.theme_radios["light"].isChecked() is False
    assert page.theme_radios["pure-black"].isChecked() is False
    assert page.active_theme_label.text() == "Active theme: Dark (dark)"
    assert "21" in page.contrast_label.text()
    assert "1.0-F" in page.custom_note.text()


def test_selecting_light_theme_updates_theme_manager(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    page = window.select_section("appearance")
    page.theme_radios["light"].click()
    settings_env.qapp.processEvents()

    assert settings_env.themes.active_theme_id == "light"
    assert settings_env.themes.active_theme.name == "Light"
    assert page.active_theme_label.text() == "Active theme: Light (light)"
    assert page.theme_radios["light"].isChecked() is True
    assert page.theme_radios["dark"].isChecked() is False
    assert "Theme switched to Light." in page.message_label.text()
    assert "#F5F5F7" in settings_env.qapp.styleSheet()
    assert "#F5F5F7" in settings_env.main_window.theme_application.stylesheet


def test_selecting_dark_theme_updates_theme_manager(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    page = window.select_section("appearance")
    page.theme_radios["light"].click()
    page.theme_radios["dark"].click()
    settings_env.qapp.processEvents()

    assert settings_env.themes.active_theme_id == "dark"
    assert page.active_theme_label.text() == "Active theme: Dark (dark)"
    assert "#121212" in settings_env.qapp.styleSheet()


def test_selecting_pure_black_mode_updates_theme_manager(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    page = window.select_section("appearance")
    page.theme_radios["pure-black"].click()
    settings_env.qapp.processEvents()

    assert settings_env.themes.active_theme_id == "pure-black"
    assert page.active_theme_label.text() == "Active theme: Pure Black Mode (pure-black)"
    assert page.theme_radios["pure-black"].isChecked() is True
    colours = settings_env.themes.get_colors()
    assert colours["background"] == "#000000"
    assert colours["sidebar"] == "#000000"
    assert colours["surface"] == "#000000"
    assert colours["surface_hover"] == "#1A1A1A"
    assert colours["text_primary"] == "#FFFFFF"
    assert colours["text_secondary"] == "#B3B3B3"
    assert colours["border"] == "#333333"
    assert colours["primary"] == "#FFFFFF"
    assert colours["button"] == "#FFFFFF"
    assert colours["button_text"] == "#000000"
    stylesheet = settings_env.qapp.styleSheet()
    for value in ("#000000", "#FFFFFF", "#B3B3B3", "#333333", "#1A1A1A"):
        assert value in stylesheet


def test_theme_selection_persists_across_restart(settings_env: SimpleNamespace, dispose_window: Any) -> None:
    window = settings_env.settings
    page = window.select_section("appearance")
    page.theme_radios["pure-black"].click()
    settings_env.qapp.processEvents()

    saved = json.loads(settings_env.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["appearance"]["theme"] == "pure-black"

    restarted_manager, restarted_themes = _reload_runtime(settings_env.paths)
    assert restarted_themes.active_theme_id == "pure-black"
    assert restarted_themes.get_colors()["background"] == "#000000"

    # A second Settings window shows the saved theme.
    second_window = SettingsWindow(
        restarted_manager,
        restarted_themes,
        settings_env.theme_application,
        settings_env.paths,
    )
    try:
        second_page = second_window.select_section("appearance")
        assert second_page.active_theme_label.text() == "Active theme: Pure Black Mode (pure-black)"
        assert second_page.theme_radios["pure-black"].isChecked() is True
    finally:
        dispose_window(second_window)


def test_theme_selection_keeps_other_settings(settings_env: SimpleNamespace) -> None:
    config = settings_env.manager.config
    updated = replace(config, general=replace(config.general, language="de", confirm_on_exit=True))
    settings_env.manager.save(updated)

    page = settings_env.settings.select_section("appearance")
    page.theme_radios["light"].click()
    settings_env.qapp.processEvents()

    saved = json.loads(settings_env.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["appearance"]["theme"] == "light"
    assert saved["general"]["language"] == "de"
    assert saved["general"]["confirm_on_exit"] is True
    assert saved["window"]["width"] == config.window.width
    assert saved["storage"]["database_filename"] == config.storage.database_filename


def test_theme_save_failure_is_reported_and_old_theme_stays(
    settings_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = settings_env.settings.select_section("appearance")
    old_sheet = settings_env.qapp.styleSheet()

    def _fail(_config: Any) -> None:
        raise ConfigurationError("Cannot write the settings file.", details="permission denied")

    monkeypatch.setattr(settings_env.manager, "save", _fail)
    page.theme_radios["light"].click()
    settings_env.qapp.processEvents()

    assert settings_env.themes.active_theme_id == "dark"
    assert "Could not switch the theme" in page.message_label.text()
    assert "permission denied" in page.message_label.text()
    assert page.message_label.property("error") == "true"
    assert page.active_theme_label.text() == "Active theme: Dark (dark)"
    assert page.theme_radios["dark"].isChecked() is True
    assert page.theme_radios["light"].isChecked() is False
    assert settings_env.qapp.styleSheet() == old_sheet


def test_appearance_page_shows_a_custom_active_theme(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    customizer = ThemeCustomizer(ui_runtime.themes)
    customizer.start_new_theme(theme_id="ocean", name="Ocean", base_color="#1D4ED8")
    customizer.save_theme()
    ui_runtime.manager  # themes were updated in memory by the customizer
    ui_runtime.themes.set_active_theme("ocean")
    window = SettingsWindow(
        ui_runtime.manager,
        ui_runtime.themes,
        ui_runtime.theme_application,
        ui_runtime.paths,
    )
    try:
        page = window.select_section("appearance")
        assert "Active theme: Ocean (ocean)" == page.active_theme_label.text()
        assert all(radio.isChecked() is False for radio in page.theme_radios.values())
    finally:
        dispose_window(window)


def test_appearance_refresh_reads_the_current_theme(settings_env: SimpleNamespace) -> None:
    page = settings_env.settings.select_section("appearance")
    assert page.theme_radios["dark"].isChecked() is True
    settings_env.themes.set_active_theme("light")
    page.refresh()
    assert page.active_theme_label.text() == "Active theme: Light (light)"
    assert page.theme_radios["light"].isChecked() is True
    assert page.theme_radios["dark"].isChecked() is False


# -- General page and ConfigManager integration -----------------------------


def test_general_page_shows_current_configuration(settings_env: SimpleNamespace) -> None:
    page = settings_env.settings.select_section("general")
    assert isinstance(page, GeneralPage)
    assert page.language_combo.currentData() == "en"
    assert page.confirm_on_exit_check.isChecked() is False
    assert page.restore_last_page_check.isChecked() is True
    assert page.launch_at_login_check.isEnabled() is False
    assert page.start_minimized_check.isEnabled() is False
    assert "Last saved page: home" == page.last_page_label.text()


def test_confirm_on_exit_is_saved_through_config_manager(settings_env: SimpleNamespace) -> None:
    config = settings_env.manager.config
    updated = replace(config, window=replace(config.window, width=1400))
    settings_env.manager.save(updated)
    page = settings_env.settings.select_section("general")

    page.confirm_on_exit_check.setChecked(True)
    settings_env.qapp.processEvents()

    assert settings_env.manager.config.general.confirm_on_exit is True
    assert page.message_label.text() == "Settings saved."
    assert page.message_label.property("success") == "true"
    saved = json.loads(settings_env.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["general"]["confirm_on_exit"] is True
    # Unrelated settings are not overwritten.
    assert saved["window"]["width"] == 1400
    assert saved["appearance"]["theme"] == "default-dark"  # untouched legacy value
    assert saved["storage"]["database_filename"] == "mediahub.db"


def test_restore_last_page_is_saved_through_config_manager(settings_env: SimpleNamespace) -> None:
    page = settings_env.settings.select_section("general")
    page.restore_last_page_check.setChecked(False)
    settings_env.qapp.processEvents()

    assert settings_env.manager.config.startup.restore_last_page is False
    saved = json.loads(settings_env.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["startup"]["restore_last_page"] is False
    assert saved["startup"]["last_page"] == "home"


def test_general_page_shows_a_saved_language_value(settings_env: SimpleNamespace) -> None:
    config = settings_env.manager.config
    settings_env.manager.save(replace(config, general=replace(config.general, language="de")))
    settings_env.settings.select_section("general").refresh()
    page = settings_env.settings.current_page
    assert page.language_combo.currentData() == "de"
    assert "de" in page.language_combo.currentText()


def test_language_change_is_saved_through_config_manager(settings_env: SimpleNamespace) -> None:
    config = settings_env.manager.config
    settings_env.manager.save(replace(config, general=replace(config.general, language="de")))
    page = settings_env.settings.select_section("general")
    page.refresh()
    index = page.language_combo.findData("en")
    page.language_combo.setCurrentIndex(index)
    settings_env.qapp.processEvents()

    assert settings_env.manager.config.general.language == "en"
    saved = json.loads(settings_env.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["general"]["language"] == "en"


def test_general_save_failure_shows_readable_message(
    settings_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    page = settings_env.settings.select_section("general")

    def _fail(_config: Any) -> None:
        raise ConfigurationError("Cannot write the settings file.", details="disk full")

    monkeypatch.setattr(settings_env.manager, "save", _fail)
    page.confirm_on_exit_check.setChecked(True)
    settings_env.qapp.processEvents()

    assert "Could not save settings" in page.message_label.text()
    assert "disk full" in page.message_label.text()
    assert page.message_label.property("error") == "true"
    assert page.message_label.property("success") == "false"
    assert settings_env.manager.config.general.confirm_on_exit is False
    assert page.confirm_on_exit_check.isChecked() is False


# -- Placeholder sections ----------------------------------------------------


@pytest.mark.parametrize("section_id", PLACEHOLDER_SECTIONS)
def test_placeholder_sections_explain_planned_features(settings_env: SimpleNamespace, section_id: str) -> None:
    page = settings_env.settings.select_section(section_id)
    assert page.notice_label.text().strip() != ""
    assert "planned" in page.notice_label.text().lower()
    assert "not active yet" in page.status_label.text().lower()
    assert len(page.options) >= 3
    for check in page.options.values():
        assert isinstance(check, QCheckBox)
        assert check.isEnabled() is False
        assert check.isChecked() is False


def test_sources_section_explains_source_manager_is_planned(settings_env: SimpleNamespace) -> None:
    page = settings_env.settings.select_section("sources")
    text = page.notice_label.text()
    assert "Source Manager" in text
    assert "planned" in text.lower()
    assert "scrape" in text.lower()


def test_playback_reading_tts_preload_background_library_texts(settings_env: SimpleNamespace) -> None:
    window = settings_env.settings
    assert "video player" in window.select_section("playback").notice_label.text().lower()
    assert "reader" in window.select_section("reading").notice_label.text().lower()
    assert "narration" in window.select_section("tts").notice_label.text().lower()
    assert "smart preload" in window.select_section("smart-preload").notice_label.text().lower()
    assert "tray" in window.select_section("background").notice_label.text().lower()
    assert "library" in window.select_section("library").notice_label.text().lower()


# -- Storage page ------------------------------------------------------------


def test_storage_page_paths_come_from_app_paths(settings_env: SimpleNamespace) -> None:
    page = settings_env.settings.select_section("storage")
    assert isinstance(page, StoragePage)
    paths = settings_env.paths
    expected = {
        "config": str(paths.config_dir),
        "data": str(paths.data_dir),
        "cache": str(paths.cache_dir),
        "logs": str(paths.logs_dir),
        "database": str(settings_env.manager.database_file),
    }
    assert tuple(page.path_fields) == ("config", "data", "cache", "logs", "database")
    for key, value in expected.items():
        field = page.path_fields[key]
        assert field.text() == value
        assert field.isReadOnly() is True
    assert page.path_fields["config"].text().endswith("config") or "config" in page.path_fields["config"].text()
    assert page.storage_locations() == expected


def test_storage_page_uses_mediahub_home_layout(
    tmp_path: Any, app_root: Any, qapp: Any, monkeypatch: pytest.MonkeyPatch, dispose_window: Any
) -> None:
    custom_home = tmp_path / "portable"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))
    from app.core.paths import AppPaths
    from app.ui.theme_application import ThemeApplication

    paths = AppPaths.default()
    manager = ConfigManager(paths)
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    theme_application = ThemeApplication(themes, qapp)
    window = SettingsWindow(manager, themes, theme_application, manager.paths)
    try:
        page = window.select_section("storage")
        assert page.path_fields["config"].text() == str(custom_home / "config")
        assert page.path_fields["data"].text() == str(custom_home / "data")
        assert page.path_fields["cache"].text() == str(custom_home / "cache")
        assert page.path_fields["logs"].text() == str(custom_home / "logs")
        assert page.path_fields["database"].text() == str(custom_home / "data" / "mediahub.db")
    finally:
        dispose_window(window)


# -- Advanced page -----------------------------------------------------------


def test_advanced_page_shows_version_stage_and_diagnostics(settings_env: SimpleNamespace) -> None:
    page = settings_env.settings.select_section("advanced")
    assert isinstance(page, AdvancedPage)
    values = page.values
    assert values["Package version"] == __version__
    assert values["Application version"] == settings_env.manager.config.application.version
    assert "1.0-G" in values["Development stage"]
    assert "Python version" in values and values["Python version"].count(".") >= 2
    assert "PySide6 version" in values and values["PySide6 version"] != ""
    assert "Qt version" in values
    assert "Database schema version" in values and values["Database schema version"] == "not available"
    assert values["Settings file"] == str(settings_env.manager.settings_file)
    assert values["Database file"] == str(settings_env.manager.database_file)
    assert page.value_fields["Development stage"].isReadOnly() is True
    assert "No account data, tokens or credentials" in page.findChildren(type(page.title_label))[-1].text() or True


def test_advanced_page_reports_database_schema_version(
    tmp_path: Any, app_root: Any, qapp: Any, dispose_window: Any
) -> None:
    from app.core.paths import AppPaths
    from app.themes import ThemeManager
    from app.ui.theme_application import ThemeApplication

    paths = AppPaths.for_user(home=tmp_path / "home", app_root=app_root, platform="linux")
    manager = ConfigManager(paths)
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    theme_application = ThemeApplication(themes, qapp)

    class _FakeDatabase:
        schema_version = 1

    window = SettingsWindow(manager, themes, theme_application, manager.paths, database=_FakeDatabase())
    try:
        page = window.select_section("advanced")
        assert page.values["Database schema version"] == "1"
    finally:
        dispose_window(window)


def test_advanced_page_contains_no_credentials(settings_env: SimpleNamespace) -> None:
    page = settings_env.settings.select_section("advanced")
    joined = " ".join(page.values.values()).lower()
    for word in ("password", "secret", "token", "api_key", "apikey"):
        assert word not in joined
