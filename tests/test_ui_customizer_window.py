"""Tests of the Theme Customizer window and its application integration (1.0-F).

These tests cover opening the customizer from Appearance Settings, theme
creation from templates, saving, applying, renaming, duplication, deletion,
reset, import and export, built-in theme protection, Pure Black integrity,
persistence after restart, dialog cancellation and storage failures.
"""

from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from PySide6.QtTest import QSignalSpy

from app.core.config import ConfigManager
from app.core.errors import ConfigurationError
from app.themes import (
    BUILTIN_THEME_IDS,
    DARK_THEME,
    DEFAULT_BASE_COLOR,
    LIGHT_THEME,
    PURE_BLACK_THEME,
    REQUIRED_TOKENS,
    TOKEN_NAMES,
    ThemeCustomizer,
    ThemeManager,
    ThemeStorageError,
    suggest_semantic_colors,
)
from app.ui import MainWindow
from app.ui.customizer import ThemeCustomizerWindow
from app.ui.settings import SettingsWindow
from app.ui.settings.pages import AppearancePage
from app.ui.theme_application import build_preview_stylesheet, build_stylesheet


@pytest.fixture
def customizer_env(ui_runtime: SimpleNamespace, dispose_window: Any) -> Iterator[SimpleNamespace]:
    main_window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    main_window.show()
    settings = main_window.open_settings()
    appearance = settings.select_section("appearance")
    assert isinstance(appearance, AppearancePage)
    appearance.customize_button.click()
    ui_runtime.qapp.processEvents()
    window = settings.customizer_window
    assert isinstance(window, ThemeCustomizerWindow)
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    ui_runtime.qapp.processEvents()
    env = SimpleNamespace(
        qapp=ui_runtime.qapp,
        paths=ui_runtime.paths,
        manager=ui_runtime.manager,
        themes=ui_runtime.themes,
        theme_application=ui_runtime.theme_application,
        main_window=main_window,
        settings=settings,
        appearance=appearance,
        window=window,
    )
    yield env
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    if window.customizer.is_editing:
        window.customizer.cancel_editing()
    dispose_window(main_window)


def _colours(theme: Any) -> dict[str, str]:
    return {token.value: colour for token, colour in theme.colors.items()}


def _save_custom(
    env: SimpleNamespace,
    theme_id: str = "ocean",
    name: str = "Ocean",
    base_color: str = "#1D4ED8",
) -> Any:
    """Save a custom theme through the backend and open it in the window."""
    customizer = env.window.customizer
    customizer.start_new_theme(theme_id=theme_id, name=name, base_color=base_color)
    theme = customizer.save_theme()
    env.window.open_theme(theme.id)
    env.qapp.processEvents()
    return theme


def _reload_runtime(paths: Any, changed: Any) -> tuple[ConfigManager, ThemeManager]:
    """Load configuration and themes again from the same user folders."""
    reloaded_manager = ConfigManager(paths)
    reloaded_manager.load()
    reloaded_themes = ThemeManager(reloaded_manager)
    reloaded_themes.load_themes()
    return reloaded_manager, reloaded_themes


# -- Application integration -------------------------------------------------


def test_customize_button_opens_the_customizer_window(customizer_env: SimpleNamespace) -> None:
    settings: SettingsWindow = customizer_env.settings
    window: ThemeCustomizerWindow = customizer_env.window
    page: AppearancePage = customizer_env.appearance

    assert page.customize_button.text() == "Customize Theme..."
    assert page.customize_button.isEnabled() is True
    assert "1.0-F" in page.custom_note.text()
    assert settings.customizer_window is window
    assert isinstance(window, ThemeCustomizerWindow)
    assert window.isVisible() is True
    assert window.isModal() is False
    assert window.windowTitle() == "MediaHub - Theme Customizer"
    assert window.parent() is settings
    assert window.minimumWidth() >= 1000


def test_open_customizer_on_builtin_theme_opens_custom_copy(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    assert themes.active_theme_id == "dark"
    assert window.customizer.theme_id == "dark-custom"
    assert window.customizer.name == "Dark Custom"
    assert window.name_edit.text() == "Dark Custom"
    assert "read-only" in window.message_label.text()
    assert themes.get_theme("dark").colors == DARK_THEME.colors
    assert themes.theme_store.exists("dark") is False


def test_appearance_page_lists_custom_themes_and_switches_themes(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    page: AppearancePage = customizer_env.appearance
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")

    page.refresh()
    assert "ocean" in page.custom_radios
    assert page.custom_radios["ocean"].text() == "Ocean"
    assert page.custom_empty_label.isVisible() is False

    page.custom_radios["ocean"].click()
    qapp.processEvents()
    assert themes.active_theme_id == "ocean"
    assert page.active_theme_label.text() == "Active theme: Ocean (ocean)"
    assert page.custom_radios["ocean"].isChecked() is True
    assert all(radio.isChecked() is False for radio in page.theme_radios.values())
    custom_colours = themes.get_colors()
    assert qapp.styleSheet() == build_stylesheet(custom_colours)
    assert "Theme switched to Ocean." in page.message_label.text()

    # Built-in switching still works while the customizer is open.
    page.theme_radios["pure-black"].click()
    qapp.processEvents()
    assert themes.active_theme_id == "pure-black"
    assert page.theme_radios["pure-black"].isChecked() is True
    assert page.custom_radios["ocean"].isChecked() is False
    assert "#000000" in qapp.styleSheet()
    page.theme_radios["light"].click()
    qapp.processEvents()
    assert themes.active_theme_id == "light"
    assert "#F5F5F7" in qapp.styleSheet()
    page.theme_radios["dark"].click()
    qapp.processEvents()
    assert themes.active_theme_id == "dark"


def test_open_customizer_on_custom_theme_edits_in_place(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    window.customizer.cancel_editing()
    themes.set_active_theme("ocean")
    window.start_from_active_theme()

    assert window.customizer.theme_id == "ocean"
    assert window.customizer.name == "Ocean"
    assert window.customizer.has_unsaved_changes is False
    assert window.name_edit.text() == "Ocean"
    assert window.state_label.text() == "Saved"
    assert "Editing custom theme" in window.message_label.text()
    assert window.delete_button.isEnabled() is True


# -- Creating themes ---------------------------------------------------------


def test_new_theme_from_default_palette(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    assert window.template_combo.currentData() is None
    window.new_button.click()
    customizer_env.qapp.processEvents()

    customizer = window.customizer
    assert customizer.is_editing is True
    assert customizer.theme_id.startswith("custom-theme")
    assert customizer.name == "New Theme"
    assert customizer.base_color == DEFAULT_BASE_COLOR
    assert customizer.palette is not None
    assert len(window.palette_panel.swatches) == len(customizer.palette)
    expected = suggest_semantic_colors(customizer.palette, appearance="auto")
    assert dict(window.preview_panel.colors) == expected
    assert window.wheel.color == DEFAULT_BASE_COLOR
    assert window.color_inputs.color == DEFAULT_BASE_COLOR
    assert window.name_edit.text() == "New Theme"
    assert window.state_label.text() == "Unsaved changes"
    assert themes.theme_store.exists(customizer.theme_id) is False
    assert "New theme" in window.message_label.text()
    assert window.message_label.property("success") == "true"


@pytest.mark.parametrize("theme_id", BUILTIN_THEME_IDS)
def test_new_theme_from_builtin_template_keeps_builtin_unchanged(
    customizer_env: SimpleNamespace, theme_id: str
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    builtin = themes.get_theme(theme_id)
    builtin_colours = _colours(builtin)
    index = window.template_combo.findData(theme_id)
    assert index >= 0
    window.template_combo.setCurrentIndex(index)
    window.new_button.click()
    customizer_env.qapp.processEvents()

    customizer = window.customizer
    assert customizer.theme_id == f"{theme_id}-custom"
    assert customizer.name == f"{builtin.name} Custom"
    assert customizer.template_id == theme_id
    assert dict(window.preview_panel.colors) == builtin_colours
    assert window.palette_panel.swatches == []
    assert customizer.has_unsaved_changes is True
    # The built-in theme is unchanged and no file for it was written.
    assert _colours(themes.get_theme(theme_id)) == builtin_colours
    assert themes.get_theme(theme_id).built_in is True
    assert themes.theme_store.exists(theme_id) is False
    assert "from" in window.message_label.text()

    if theme_id == "pure-black":
        colours = _colours(themes.get_theme("pure-black"))
        assert colours["background"] == "#000000"
        assert colours["sidebar"] == "#000000"
        assert colours["surface"] == "#000000"
        assert colours["text_primary"] == "#FFFFFF"
        assert colours["button_text"] == "#000000"
        assert colours["border"] == "#333333"
        assert colours == _colours(PURE_BLACK_THEME)


def test_pure_black_copy_can_be_edited_saved_and_applied_without_touching_builtin(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    app = customizer_env.theme_application
    expected_pure_black = _colours(PURE_BLACK_THEME)

    app.set_theme("pure-black")
    window.customizer.cancel_editing()
    window.start_from_active_theme()
    assert window.customizer.theme_id == "pure-black-custom"
    assert window.token_editor.row_for("background").hex_edit.text() == "#000000"

    row = window.token_editor.row_for("background")
    row.hex_edit.setText("#010101")
    row.hex_edit.editingFinished.emit()
    assert window.customizer.get_token("background") == "#010101"

    window.name_edit.setText("Night Mode")
    saved = window.save_current_theme()
    assert saved is not None
    assert saved.id == "pure-black-custom"
    applied = window.apply_current_theme()
    assert applied is not None
    assert themes.active_theme_id == "pure-black-custom"

    # The built-in Pure Black Mode keeps its exact colours.
    assert _colours(themes.get_theme("pure-black")) == expected_pure_black
    assert themes.get_theme("pure-black").built_in is True
    assert themes.theme_store.exists("pure-black") is False
    assert themes.theme_store.exists("pure-black-custom") is True
    assert themes.get_colors()["background"] == "#010101"
    assert themes.get_colors()["text_primary"] == "#FFFFFF"


# -- Saving, applying and persistence ----------------------------------------


def test_save_and_apply_updates_application_and_persists_after_restart(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    main_window: MainWindow = customizer_env.main_window
    page: AppearancePage = customizer_env.appearance
    spy = QSignalSpy(window.theme_applied)

    window.template_combo.setCurrentIndex(0)
    window.new_button.click()
    row = window.token_editor.row_for("primary")
    row.hex_edit.setText("#AA3366")
    row.hex_edit.editingFinished.emit()
    window.name_edit.setText("Ocean")
    window.apply_button.click()
    qapp.processEvents()

    theme_id = window.customizer.theme_id
    assert theme_id.startswith("custom-theme")
    assert themes.active_theme_id == theme_id
    theme = themes.get_theme(theme_id)
    assert theme.name == "Ocean"
    assert theme.built_in is False
    assert _colours(theme)["primary"] == "#AA3366"
    assert spy.count() == 1
    assert spy.at(0)[0] == theme_id
    assert themes.theme_store.exists(theme_id) is True

    # The running application is restyled at once.
    expected_colours = themes.get_colors()
    assert qapp.styleSheet() == build_stylesheet(expected_colours)
    assert "#AA3366" in qapp.styleSheet()
    assert main_window.property("activeTheme") == theme_id
    assert window.preview_panel.stylesheet == build_preview_stylesheet(expected_colours)
    assert "Theme applied" in window.message_label.text()

    # The selection is saved in the existing settings file.
    saved = json.loads(customizer_env.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["appearance"]["theme"] == theme_id

    # The custom theme appears in the existing Appearance selection interface.
    page.refresh()
    assert theme_id in page.custom_radios
    assert page.custom_radios[theme_id].isChecked() is True
    assert page.custom_radios[theme_id].text() == "Ocean"
    assert f"Active theme: Ocean ({theme_id})" in page.active_theme_label.text()

    # Existing navigation still works after applying the custom theme.
    main_window.navigate("anime", focus=False)
    assert main_window.current_page_id == "anime"

    # After a restart the custom theme and its colours are still active.
    restarted_manager, restarted_themes = _reload_runtime(
        customizer_env.paths, customizer_env
    )
    assert restarted_themes.active_theme_id == theme_id
    assert restarted_themes.get_theme(theme_id).name == "Ocean"
    assert restarted_themes.get_colors() == expected_colours
    second_settings = SettingsWindow(
        restarted_manager,
        restarted_themes,
        customizer_env.theme_application,
        customizer_env.paths,
    )
    try:
        second_page = second_settings.select_section("appearance")
        assert theme_id in second_page.custom_radios
        assert second_page.custom_radios[theme_id].isChecked() is True
        assert second_page.active_theme_label.text() == f"Active theme: Ocean ({theme_id})"
    finally:
        second_page = None
        second_settings.close()
        second_settings.deleteLater()
        qapp.processEvents()


def test_saving_edits_to_the_active_custom_theme_restyles_the_app(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    assert window.apply_current_theme() is not None
    assert themes.active_theme_id == "ocean"

    row = window.token_editor.row_for("background")
    row.hex_edit.setText("#101820")
    row.hex_edit.editingFinished.emit()
    assert window.customizer.has_unsaved_changes is True
    theme = window.save_current_theme()
    assert theme is not None
    qapp.processEvents()

    assert themes.active_theme_id == "ocean"
    assert themes.get_color("background") == "#101820"
    assert "#101820" in qapp.styleSheet()
    assert "#101820" in themes.theme_store.load_theme("ocean").colors.values()


# -- Rename, duplicate, delete and reset -------------------------------------


def test_rename_saved_and_unsaved_themes(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    page: AppearancePage = customizer_env.appearance
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    row = window.token_editor.row_for("background")
    row.hex_edit.setText("#101010")
    row.hex_edit.editingFinished.emit()
    window.name_edit.setText("Ocean Blue")
    assert window.rename_current_theme() is True

    renamed = themes.get_theme("ocean")
    assert renamed.name == "Ocean Blue"
    assert _colours(renamed)["background"] == "#101010"
    stored = json.loads(
        (themes.theme_store.themes_dir / "ocean.json").read_text(encoding="utf-8")
    )
    assert stored["name"] == "Ocean Blue"
    assert stored["colors"]["background"] == "#101010"
    assert "Themes renamed" not in window.message_label.text()
    assert "Ocean Blue" in window.message_label.text()
    page.refresh()
    assert page.custom_radios["ocean"].text() == "Ocean Blue"

    # Rename a new, unsaved theme: only the session name changes.
    window.new_button.click()
    new_id = window.customizer.theme_id
    window.name_edit.setText("Draft Theme")
    assert window.rename_current_theme() is True
    assert window.customizer.name == "Draft Theme"
    assert themes.theme_store.exists(new_id) is False
    assert "Save the theme to keep it" in window.message_label.text()

    # An empty name is rejected with a readable message.
    window.name_edit.setText("   ")
    assert window.rename_current_theme() is False
    assert window.message_label.property("error") == "true"
    assert "Could not rename the theme" in window.message_label.text()
    assert window.customizer.name == "Draft Theme"


def test_duplicate_custom_and_builtin_themes(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    source_colours = _colours(themes.get_theme("ocean"))
    assert window.theme_combo.currentData() == "ocean"

    window.duplicate_button.click()
    customizer_env.qapp.processEvents()
    assert window.customizer.theme_id == "ocean-copy"
    assert window.customizer.name == "Ocean Copy"
    copied = themes.get_theme("ocean-copy")
    assert copied.name == "Ocean Copy"
    assert _colours(copied) == source_colours
    assert _colours(themes.get_theme("ocean")) == source_colours
    assert themes.theme_store.exists("ocean-copy") is True
    assert "Duplicated theme" in window.message_label.text()

    # Duplicate a built-in theme: the built-in theme stays unchanged.
    light_colours = _colours(LIGHT_THEME)
    window.theme_combo.setCurrentIndex(window.theme_combo.findData("light"))
    window.duplicate_current_theme()
    customizer_env.qapp.processEvents()
    assert window.customizer.theme_id == "light-copy"
    assert _colours(themes.get_theme("light-copy")) == light_colours
    assert _colours(themes.get_theme("light")) == light_colours
    assert themes.get_theme("light").built_in is True
    assert themes.theme_store.exists("light") is False


def test_delete_protects_builtin_and_asks_for_confirmation(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")

    for builtin_id in ("light", "dark", "pure-black"):
        window.theme_combo.setCurrentIndex(window.theme_combo.findData(builtin_id))
        assert window.delete_button.isEnabled() is False
        assert window.delete_selected_theme() is False
        assert "built-in theme" in window.message_label.text()
        assert window.message_label.property("error") == "true"
        assert themes.theme_store.exists(builtin_id) is False
    assert "light" in themes.theme_ids() and "pure-black" in themes.theme_ids()

    window.theme_combo.setCurrentIndex(window.theme_combo.findData("ocean"))
    assert window.delete_button.isEnabled() is True
    window._confirm = lambda title, text: False  # type: ignore[method-assign]
    assert window.delete_selected_theme() is False
    assert themes.theme_store.exists("ocean") is True
    assert "ocean" in themes.theme_ids()

    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.delete_selected_theme() is True
    assert themes.theme_store.exists("ocean") is False
    assert "ocean" not in themes.theme_ids()
    assert window.theme_combo.findData("ocean") == -1
    assert "Theme deleted: Ocean" in window.message_label.text()


def test_deleting_the_active_custom_theme_falls_back_and_persists(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    assert window.apply_current_theme() is not None
    assert themes.active_theme_id == "ocean"

    window.theme_combo.setCurrentIndex(window.theme_combo.findData("ocean"))
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.delete_selected_theme() is True
    qapp.processEvents()

    assert "ocean" not in themes.theme_ids()
    assert themes.active_theme_id != "ocean"
    assert themes.active_theme_id == themes.active_theme.id
    assert qapp.styleSheet() == build_stylesheet(themes.get_colors())
    saved = json.loads(customizer_env.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["appearance"]["theme"] == themes.active_theme_id
    assert "Theme deleted" in window.message_label.text()


def test_reset_token_and_reset_theme(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    window.template_combo.setCurrentIndex(window.template_combo.findData("light"))
    window.new_button.click()
    customizer = window.customizer
    light_background = _colours(LIGHT_THEME)["background"]
    assert customizer.theme_id == "light-custom"
    assert customizer.get_token("background") == light_background

    row = window.token_editor.row_for("background")
    row.hex_edit.setText("#101010")
    row.hex_edit.editingFinished.emit()
    assert customizer.get_token("background") == "#101010"
    row.reset_button.click()
    assert customizer.get_token("background") == light_background
    assert row.hex_edit.text() == light_background
    assert "background reset" in window.message_label.text()

    # Reset the whole theme: a declined confirmation keeps the changes.
    row.hex_edit.setText("#101010")
    row.hex_edit.editingFinished.emit()
    window.name_edit.setText("Changed")
    window.apply_name_edit()
    window._confirm = lambda title, text: False  # type: ignore[method-assign]
    assert window.reset_current_theme() is False
    assert customizer.get_token("background") == "#101010"
    assert customizer.name == "Changed"
    assert window.preview_panel.colors["background"] == "#101010"

    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.reset_current_theme() is True
    assert customizer.get_token("background") == light_background
    assert customizer.name == "Light Custom"
    assert window.name_edit.text() == "Light Custom"
    assert window.preview_panel.colors["background"] == light_background
    assert window.token_editor.row_for("background").hex_edit.text() == light_background
    assert "Theme reset" in window.message_label.text()
    assert customizer.has_unsaved_changes is True  # the copy is still new


# -- Import and export -------------------------------------------------------


def test_export_import_round_trip_and_builtin_export(
    customizer_env: SimpleNamespace, tmp_path: Any
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    original_colours = _colours(themes.get_theme("ocean"))
    assert window.theme_combo.currentData() == "ocean"

    exported = tmp_path / "ocean.json"
    written = window.export_theme_file(exported)
    assert written == exported
    data = json.loads(exported.read_text(encoding="utf-8"))
    assert data["id"] == "ocean"
    assert data["name"] == "Ocean"
    assert data["built_in"] is False
    assert data["colors"] == original_colours
    assert tuple(data["colors"]) == TOKEN_NAMES
    assert "Theme exported" in window.message_label.text()

    # Delete the custom theme and import it back from the exported file.
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.delete_selected_theme() is True
    assert themes.theme_store.exists("ocean") is False
    opened = window.import_theme_file(exported)
    assert opened is not None
    assert themes.theme_store.exists("ocean") is True
    assert _colours(themes.get_theme("ocean")) == original_colours
    assert window.customizer.theme_id == "ocean"
    assert window.customizer.name == "Ocean"
    assert "Theme imported" in window.message_label.text()

    # Export a built-in theme for backup: the file keeps built_in true.
    window.theme_combo.setCurrentIndex(window.theme_combo.findData("light"))
    light_file = window.export_theme_file(tmp_path / "light.json")
    assert light_file is not None
    light_data = json.loads(light_file.read_text(encoding="utf-8"))
    assert light_data["id"] == "light"
    assert light_data["built_in"] is True
    assert light_data["colors"] == _colours(LIGHT_THEME)
    assert themes.get_theme("light").built_in is True


def test_import_and_export_handle_confirmations_and_bad_files(
    customizer_env: SimpleNamespace, tmp_path: Any
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    exported = tmp_path / "ocean.json"
    assert window.export_theme_file(exported) == exported

    # Import an existing custom theme: the user decides about replacing it.
    window.theme_combo.setCurrentIndex(window.theme_combo.findData("ocean"))
    window._confirm = lambda title, text: False  # type: ignore[method-assign]
    assert window.import_theme_file(exported) is None
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.import_theme_file(exported) is not None
    assert "Theme imported" in window.message_label.text()

    # Export to an existing file: declined, the file stays.
    before = exported.read_text(encoding="utf-8")
    window.theme_combo.setCurrentIndex(window.theme_combo.findData("ocean"))
    window._confirm = lambda title, text: False  # type: ignore[method-assign]
    assert window.export_theme_file(exported) is None
    assert exported.read_text(encoding="utf-8") == before
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.export_theme_file(exported) == exported

    # Invalid JSON, a missing file and a built-in marked file fail gracefully.
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    window._confirm = lambda title, text: False  # type: ignore[method-assign]
    assert window.import_theme_file(bad_file) is None
    assert "Could not import the theme" in window.message_label.text()
    assert window.message_label.property("error") == "true"
    assert window.customizer.is_editing is True

    missing = tmp_path / "missing.json"
    assert window.import_theme_file(missing) is None
    assert "Could not import the theme" in window.message_label.text()

    builtin_file = tmp_path / "builtin.json"
    builtin_file.write_text(json.dumps(LIGHT_THEME.to_dict()), encoding="utf-8")
    assert window.import_theme_file(builtin_file) is None
    assert "built-in" in window.message_label.text()
    assert window.message_label.property("error") == "true"
    assert themes.theme_store.exists("light") is False


def test_export_refuses_unsaved_changes(
    customizer_env: SimpleNamespace, tmp_path: Any
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    row = window.token_editor.row_for("background")
    row.hex_edit.setText("#222222")
    row.hex_edit.editingFinished.emit()
    assert window.customizer.has_unsaved_changes is True

    target = tmp_path / "blocked.json"
    assert window.export_theme_file(target) is None
    assert target.exists() is False
    assert "Save the theme before you export it." in window.message_label.text()
    assert window.message_label.property("error") == "true"


# -- Cancellation and closing ------------------------------------------------


def test_cancel_editing_asks_before_discarding_changes(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    stored_colours = _colours(themes.get_theme("ocean"))
    row = window.token_editor.row_for("background")
    row.hex_edit.setText("#111111")
    row.hex_edit.editingFinished.emit()
    assert window.customizer.has_unsaved_changes is True

    # Declined confirmation: the window stays open and the session is intact.
    window._confirm = lambda title, text: False  # type: ignore[method-assign]
    window.cancel_button.click()
    qapp.processEvents()
    assert window.isVisible() is True
    assert window.customizer.is_editing is True
    assert window.customizer.get_token("background") == "#111111"

    # Accepted confirmation: changes are discarded and the window closes.
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    window.cancel_button.click()
    qapp.processEvents()
    assert window.customizer.is_editing is False
    assert window.isVisible() is False
    assert _colours(themes.get_theme("ocean")) == stored_colours

    # A new, unsaved theme writes no file when editing is cancelled.
    window.start_from_active_theme()
    assert window.customizer.theme_id == "dark-custom"
    new_id = window.customizer.theme_id
    assert window.customizer.has_unsaved_changes is True
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.cancel_editing() is True
    assert window.customizer.is_editing is False
    assert themes.theme_store.exists(new_id) is False


def test_cancel_without_changes_closes_without_a_question(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    assert window.customizer.has_unsaved_changes is False

    def _unexpected(title: str, text: str) -> bool:
        raise AssertionError("No confirmation is expected without unsaved changes.")

    window._confirm = _unexpected  # type: ignore[method-assign]
    window.cancel_button.click()
    customizer_env.qapp.processEvents()
    assert window.customizer.is_editing is False
    assert window.isVisible() is False


def test_closing_the_window_with_unsaved_changes_asks_and_can_be_ignored(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    assert window.customizer.has_unsaved_changes is True
    window._confirm = lambda title, text: False  # type: ignore[method-assign]
    assert window.close() is False
    assert window.isVisible() is True
    assert window.customizer.is_editing is True

    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.close() is True
    assert window.customizer.is_editing is False


# -- Storage and configuration failure handling ------------------------------


def test_save_failure_is_reported_and_keeps_the_session(
    customizer_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    window.template_combo.setCurrentIndex(0)
    window.new_button.click()
    window.name_edit.setText("Broken Save")
    new_id = window.customizer.theme_id
    old_sheet = qapp.styleSheet()

    def _fail_save() -> Any:
        raise ThemeStorageError("Cannot write the theme file.", details="disk full")

    monkeypatch.setattr(window.customizer, "save_theme", _fail_save)
    assert window.save_current_theme() is None
    assert "Could not save the theme" in window.message_label.text()
    assert "disk full" in window.message_label.text()
    assert window.message_label.property("error") == "true"
    assert window.customizer.is_editing is True
    assert window.customizer.has_unsaved_changes is True
    assert themes.theme_store.exists(new_id) is False
    assert new_id not in themes.theme_ids()

    assert window.apply_current_theme() is None
    assert "Could not save the theme" in window.message_label.text()
    assert themes.active_theme_id == "dark"
    assert qapp.styleSheet() == old_sheet


def test_delete_and_import_storage_failures_are_reported(
    customizer_env: SimpleNamespace, tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    window.theme_combo.setCurrentIndex(window.theme_combo.findData("ocean"))

    def _fail_delete(theme_id: str) -> None:
        raise ThemeStorageError("Cannot delete the theme file.", details="read only folder")

    monkeypatch.setattr(window.customizer, "delete_theme", _fail_delete)
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    assert window.delete_selected_theme() is False
    assert "Could not delete the theme" in window.message_label.text()
    assert "read only folder" in window.message_label.text()
    assert window.message_label.property("error") == "true"
    assert themes.theme_store.exists("ocean") is True
    assert "ocean" in themes.theme_ids()

    def _fail_import(source: Any, **kwargs: Any) -> Any:
        raise ThemeStorageError("Cannot write the theme file.", details="no space left")

    source_file = tmp_path / "incoming.json"
    source_file.write_text(json.dumps(themes.get_theme("ocean").to_dict()), encoding="utf-8")
    monkeypatch.setattr(window.customizer, "import_theme", _fail_import)
    assert window.import_theme_file(source_file) is None
    assert "Could not import the theme" in window.message_label.text()
    assert "no space left" in window.message_label.text()
    assert window.message_label.property("error") == "true"


def test_apply_failure_keeps_the_previous_active_theme(
    customizer_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    window.template_combo.setCurrentIndex(0)
    window.new_button.click()
    window.name_edit.setText("Apply Fail")
    new_id = window.customizer.theme_id
    old_sheet = qapp.styleSheet()

    def _fail_active(theme_id: str, *, persist: bool = True) -> Any:
        raise ConfigurationError("Cannot write the settings file.", details="permission denied")

    monkeypatch.setattr(themes, "set_active_theme", _fail_active)
    assert window.apply_current_theme() is None
    assert "Could not apply the theme" in window.message_label.text()
    assert "permission denied" in window.message_label.text()
    assert window.message_label.property("error") == "true"
    assert themes.active_theme_id == "dark"
    assert qapp.styleSheet() == old_sheet
    # The theme itself was saved before applying was attempted.
    assert themes.theme_store.exists(new_id) is True
    assert window.customizer.is_editing is True


def test_theme_applied_signal_and_template_choices(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    spy = QSignalSpy(window.theme_applied)
    _save_custom(customizer_env, "ocean", "Ocean", "#2E86AB")
    applied = window.apply_current_theme()
    assert applied is not None
    assert spy.count() == 1
    assert spy.at(0)[0] == "ocean"
    assert [window.template_combo.itemData(i) for i in range(window.template_combo.count())] == [
        None,
        "light",
        "dark",
        "pure-black",
    ]
    assert "Pure Black" in window.template_combo.itemText(3)
    assert window.preview_panel.colors == {
        token.value: window.customizer.get_token(token) for token in REQUIRED_TOKENS
    }
