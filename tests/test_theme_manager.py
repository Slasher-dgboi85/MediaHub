"""Tests for the theme manager, theme storage and configuration integration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.core.config import AppConfig, ConfigManager
from app.core.errors import ConfigurationError, ThemeError
from app.core.paths import AppPaths
from app.themes import (
    BUILTIN_THEME_IDS,
    DARK_THEME,
    DEFAULT_THEME_ID,
    LIGHT_THEME,
    PURE_BLACK_THEME,
    REQUIRED_TOKENS,
    SemanticToken,
    Theme,
    ThemeLoadResult,
    ThemeManager,
    ThemeStore,
    ThemeValidationError,
    UnknownThemeError,
    UnknownTokenError,
)
from app.themes.tokens import TOKEN_NAMES


# -- Helpers ------------------------------------------------------------------


def _theme_data(theme_id: str = "custom-dark", name: str = "Custom Dark", **changes: Any) -> dict[str, Any]:
    """Return valid user theme data for tests."""
    data: dict[str, Any] = {
        "id": theme_id,
        "name": name,
        "description": "User theme for tests.",
        "category": "dark",
        "colors": {token.value: DARK_THEME.colors[token] for token in REQUIRED_TOKENS},
    }
    data.update(changes)
    return data


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _write_settings(user_paths: AppPaths, data: Any) -> None:
    _write_json(user_paths.settings_file, data)


def _read_settings(user_paths: AppPaths) -> dict[str, Any]:
    return json.loads(user_paths.settings_file.read_text(encoding="utf-8"))


def _backups(user_paths: AppPaths) -> list[Path]:
    return sorted(user_paths.config_dir.glob("settings.invalid-*.json"))


def _theme_file(user_paths: AppPaths, name: str, data: Any) -> Path:
    path = user_paths.config_dir / "themes" / name
    _write_json(path, data)
    return path


def _loaded_manager(user_paths: AppPaths) -> ConfigManager:
    config = ConfigManager(user_paths)
    config.load()
    return config


# -- Initialization, listing and lookup ---------------------------------------


def test_manager_registers_builtin_themes_without_config() -> None:
    themes = ThemeManager()

    assert themes.theme_ids() == list(BUILTIN_THEME_IDS)
    assert themes.active_theme_id == DEFAULT_THEME_ID == "dark"
    assert themes.active_theme == DARK_THEME
    assert themes.get_active_theme() == DARK_THEME
    assert themes.builtin_theme_ids == BUILTIN_THEME_IDS
    assert themes.theme_store is None
    assert themes.warnings == []


def test_list_themes_returns_builtin_themes_in_display_order() -> None:
    themes = ThemeManager()

    listed = themes.list_themes()

    assert [theme.id for theme in listed] == ["light", "dark", "pure-black"]
    assert [theme.name for theme in listed] == ["Light", "Dark", "Pure Black Mode"]
    assert all(theme.built_in for theme in listed)
    assert listed == [LIGHT_THEME, DARK_THEME, PURE_BLACK_THEME]


def test_get_theme_returns_builtin_themes_and_aliases() -> None:
    themes = ThemeManager()

    assert themes.get_theme("light") is LIGHT_THEME
    assert themes.get_theme("dark") is DARK_THEME
    assert themes.get_theme("pure-black") is PURE_BLACK_THEME
    assert themes.get_theme("default-light") is LIGHT_THEME
    assert themes.get_theme("default-dark") is DARK_THEME
    assert themes.get_theme("  PURE-BLACK  ") is PURE_BLACK_THEME


@pytest.mark.parametrize("theme_id", ["missing", "", "   ", "../evil", None, 5])
def test_get_theme_with_unknown_or_invalid_id_raises(theme_id: object) -> None:
    themes = ThemeManager()

    with pytest.raises(UnknownThemeError) as caught:
        themes.get_theme(theme_id)  # type: ignore[arg-type]

    assert isinstance(caught.value, ThemeError)
    assert themes.active_theme_id == "dark"


def test_is_builtin_reports_builtin_themes_and_aliases() -> None:
    themes = ThemeManager()

    assert themes.is_builtin("light") is True
    assert themes.is_builtin("dark") is True
    assert themes.is_builtin("pure-black") is True
    assert themes.is_builtin("default-dark") is True
    assert themes.is_builtin("default-light") is True
    assert themes.is_builtin("custom") is False
    assert themes.is_builtin("") is False
    assert themes.is_builtin(5) is False  # type: ignore[arg-type]


# -- Selection and colours ----------------------------------------------------


def test_set_active_theme_selects_theme_and_exposes_colours() -> None:
    themes = ThemeManager()

    selected = themes.set_active_theme("light")

    assert selected is LIGHT_THEME
    assert themes.active_theme_id == "light"
    assert themes.active_theme is LIGHT_THEME
    assert themes.get_color("background") == "#F5F5F7"
    assert themes.get_color("text_primary") == "#1C1C1E"
    assert themes.get_color(SemanticToken.BUTTON) == "#2563EB"


def test_get_colors_returns_all_tokens_of_the_active_theme() -> None:
    themes = ThemeManager()
    themes.set_active_theme("pure-black")

    colours = themes.get_colors()

    assert list(colours) == list(TOKEN_NAMES)
    assert set(colours) == {token.value for token in REQUIRED_TOKENS}
    assert colours["background"] == "#000000"
    assert colours["text_primary"] == "#FFFFFF"
    assert colours["text_secondary"] == "#B3B3B3"
    assert colours["border"] == "#333333"
    colours["background"] = "#FFFFFF"
    assert themes.get_colors()["background"] == "#000000"


def test_get_color_rejects_unknown_tokens() -> None:
    themes = ThemeManager()

    with pytest.raises(UnknownTokenError) as caught:
        themes.get_color("danger")

    assert isinstance(caught.value, ThemeError)


def test_switching_themes_changes_the_exposed_colours() -> None:
    themes = ThemeManager()
    seen: dict[str, str] = {}

    for theme_id in ("light", "dark", "pure-black", "light"):
        themes.set_active_theme(theme_id)
        seen[theme_id] = themes.get_color("background")

    assert seen == {
        "light": "#F5F5F7",
        "dark": "#121212",
        "pure-black": "#000000",
    }
    themes.set_active_theme("pure-black")
    assert themes.get_color("surface") == "#000000"
    assert themes.get_color("text_primary") == "#FFFFFF"


@pytest.mark.parametrize("theme_id", ["not-a-theme", "", "   ", "../evil", None, 5])
def test_invalid_theme_selection_keeps_the_active_theme(theme_id: object) -> None:
    themes = ThemeManager()
    themes.set_active_theme("light")
    before = themes.get_colors()

    with pytest.raises(UnknownThemeError):
        themes.set_active_theme(theme_id)  # type: ignore[arg-type]

    assert themes.active_theme_id == "light"
    assert themes.get_active_theme() is LIGHT_THEME
    assert themes.get_colors() == before


def test_load_themes_without_config_selects_default() -> None:
    themes = ThemeManager()

    active = themes.load_themes()

    assert active is DARK_THEME
    assert themes.active_theme_id == "dark"
    assert themes.warnings == []
    # A second load keeps the active theme and the built-in themes.
    themes.set_active_theme("pure-black")
    assert themes.load_themes() is PURE_BLACK_THEME
    assert themes.theme_ids() == list(BUILTIN_THEME_IDS)


# -- Configuration integration and persistence --------------------------------


def test_load_themes_uses_the_default_configuration(user_paths: AppPaths, manager: ConfigManager) -> None:
    config = manager.load()
    themes = ThemeManager(manager)

    active = themes.load_themes()

    assert config.appearance.theme == "default-dark"
    assert active is DARK_THEME
    assert themes.active_theme_id == "dark"
    assert themes.warnings == []
    assert themes.theme_store is not None
    assert themes.theme_store.themes_dir == user_paths.config_dir / "themes"


def test_saved_theme_is_selected_on_load(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_settings(user_paths, {"appearance": {"theme": "pure-black"}})
    manager.load()
    themes = ThemeManager(manager)

    active = themes.load_themes()

    assert active is PURE_BLACK_THEME
    assert themes.active_theme_id == "pure-black"
    assert themes.get_color("background") == "#000000"
    assert themes.warnings == []


def test_saved_legacy_alias_is_selected_on_load(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_settings(user_paths, {"appearance": {"theme": "default-light"}})
    manager.load()
    themes = ThemeManager(manager)

    active = themes.load_themes()

    assert active is LIGHT_THEME
    assert themes.active_theme_id == "light"
    assert themes.warnings == []


def test_set_active_theme_persists_in_existing_settings(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    before = _read_settings(user_paths)

    themes.set_active_theme("light")

    after = _read_settings(user_paths)
    assert after["appearance"]["theme"] == "light"
    assert after["window"] == before["window"]
    assert after["general"] == before["general"]
    assert after["storage"] == before["storage"]
    assert after["logging"] == before["logging"]
    assert after["schema_version"] == before["schema_version"]
    assert manager.config.appearance.theme == "light"
    assert manager.config.window == AppConfig.defaults().window
    assert themes.active_theme_id == "light"
    assert _backups(user_paths) == []
    assert list(user_paths.config_dir.glob("*.tmp")) == []


def test_set_active_theme_without_persist_does_not_write_settings(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    before = user_paths.settings_file.read_text(encoding="utf-8")

    active = themes.set_active_theme("light", persist=False)

    assert active is LIGHT_THEME
    assert themes.active_theme_id == "light"
    assert user_paths.settings_file.read_text(encoding="utf-8") == before
    assert manager.config.appearance.theme == "default-dark"


def test_theme_selection_persists_after_restart(user_paths: AppPaths, manager: ConfigManager) -> None:
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()

    themes.set_active_theme("pure-black")

    restarted_config = ConfigManager(user_paths)
    restarted_config.load()
    restarted_themes = ThemeManager(restarted_config)

    active = restarted_themes.load_themes()

    assert active is PURE_BLACK_THEME
    assert restarted_themes.active_theme_id == "pure-black"
    assert restarted_themes.get_colors() == {
        "background": "#000000",
        "sidebar": "#000000",
        "surface": "#000000",
        "surface_hover": "#1A1A1A",
        "primary": "#FFFFFF",
        "secondary": "#B3B3B3",
        "button": "#FFFFFF",
        "button_text": "#000000",
        "border": "#333333",
        "text_primary": "#FFFFFF",
        "text_secondary": "#B3B3B3",
        "success": "#4ADE80",
        "warning": "#FBBF24",
        "error": "#F87171",
    }
    assert restarted_themes.warnings == []

    restarted_themes.set_active_theme("dark")
    third_config = ConfigManager(user_paths)
    third_config.load()
    third_themes = ThemeManager(third_config)
    assert third_themes.load_themes() is DARK_THEME
    assert third_themes.active_theme_id == "dark"
    # Pure Black Mode is still available after switching away from it.
    assert third_themes.get_theme("pure-black") is PURE_BLACK_THEME
    assert third_themes.get_theme("pure-black").colors[SemanticToken.BACKGROUND] == "#000000"


def test_switching_away_from_pure_black_keeps_saved_themes_unchanged(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    theme_file = _theme_file(user_paths, "my-theme.json", _theme_data("my-theme", "My Theme", author="Tester"))
    original_bytes = theme_file.read_bytes()
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    assert themes.get_theme("my-theme").name == "My Theme"

    themes.set_active_theme("pure-black")
    themes.set_active_theme("light")
    themes.set_active_theme("dark")

    assert theme_file.read_bytes() == original_bytes
    assert sorted(path.name for path in theme_file.parent.iterdir()) == ["my-theme.json"]
    assert themes.get_theme("my-theme").name == "My Theme"
    assert themes.get_theme("my-theme").metadata["author"] == "Tester"
    assert themes.get_theme("pure-black") is PURE_BLACK_THEME
    assert themes.get_theme("pure-black").colors[SemanticToken.TEXT_PRIMARY] == "#FFFFFF"
    assert _read_settings(user_paths)["appearance"]["theme"] == "dark"


def test_missing_saved_theme_falls_back_without_rewriting_settings(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    _write_settings(user_paths, {"appearance": {"theme": "ghost-theme"}})
    manager.load()
    themes = ThemeManager(manager)

    active = themes.load_themes()

    assert active is DARK_THEME
    assert themes.active_theme_id == "dark"
    assert len(themes.warnings) == 1
    assert "ghost-theme" in themes.warnings[0]
    assert "not available" in themes.warnings[0]
    assert "dark" in themes.warnings[0]
    assert _read_settings(user_paths)["appearance"]["theme"] == "ghost-theme"
    assert _backups(user_paths) == []
    assert themes.get_color("background") == "#121212"


def test_saved_theme_with_wrong_type_is_repaired_by_configuration(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    _write_settings(user_paths, {"appearance": {"theme": 123}})

    config = manager.load()
    themes = ThemeManager(manager)
    active = themes.load_themes()

    assert config.appearance.theme == "default-dark"
    assert len(_backups(user_paths)) == 1
    assert any("appearance.theme" in warning for warning in manager.warnings)
    assert active is DARK_THEME
    assert themes.active_theme_id == "dark"
    assert themes.warnings == []


def test_save_failure_keeps_the_active_theme(
    user_paths: AppPaths, manager: ConfigManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    before = user_paths.settings_file.read_text(encoding="utf-8")

    def _fail_save(config: AppConfig) -> None:
        raise ConfigurationError("Cannot write the settings file.", details="test")

    monkeypatch.setattr(manager, "save", _fail_save)

    with pytest.raises(ConfigurationError):
        themes.set_active_theme("light")

    assert themes.active_theme_id == "dark"
    assert themes.active_theme is DARK_THEME
    assert user_paths.settings_file.read_text(encoding="utf-8") == before


def test_load_themes_before_config_load_raises_configuration_error(user_paths: AppPaths) -> None:
    config = ConfigManager(user_paths)
    themes = ThemeManager(config)

    with pytest.raises(ConfigurationError):
        themes.load_themes()


# -- User theme files ---------------------------------------------------------


def test_malformed_user_theme_files_are_skipped_with_warnings(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    themes_dir = user_paths.config_dir / "themes"
    _theme_file(user_paths, "01-good.json", _theme_data("user-theme", "User Theme", author="Test Author"))
    broken = themes_dir / "02-broken.json"
    broken.write_text("{ not valid json", encoding="utf-8")
    missing_colours = _theme_data("missing-token", "Missing Token")
    del missing_colours["colors"]["error"]
    _theme_file(user_paths, "03-missing-token.json", missing_colours)
    bad_colour = _theme_data("bad-colour", "Bad Colour")
    bad_colour["colors"]["background"] = "blue"
    _theme_file(user_paths, "04-bad-colour.json", bad_colour)
    _theme_file(
        user_paths,
        "05-claims-builtin.json",
        _theme_data("claims-builtin", "Claims Built-in", built_in=True),
    )
    _theme_file(user_paths, "06-builtin-id.json", _theme_data("dark", "Fake Dark"))
    _theme_file(user_paths, "07-alias-id.json", _theme_data("default-dark", "Alias Dark"))
    # Files without the .json suffix are ignored.
    (themes_dir / "notes.txt").write_text(
        json.dumps(_theme_data("from-text", "From Text")), encoding="utf-8"
    )
    manager.load()
    themes = ThemeManager(manager)

    active = themes.load_themes()

    assert active is DARK_THEME
    assert themes.active_theme_id == "dark"
    assert themes.theme_ids() == ["light", "dark", "pure-black", "user-theme"]
    user_theme = themes.get_theme("user-theme")
    assert user_theme.name == "User Theme"
    assert user_theme.built_in is False
    assert user_theme.metadata["author"] == "Test Author"
    assert themes.get_theme("dark") is DARK_THEME
    assert themes.get_theme("light") is LIGHT_THEME
    assert themes.get_theme("pure-black") is PURE_BLACK_THEME
    for skipped in ("missing-token", "bad-colour", "claims-builtin", "from-text"):
        with pytest.raises(UnknownThemeError):
            themes.get_theme(skipped)
    warnings = themes.warnings
    assert len(warnings) == 6
    assert any("02-broken.json" in warning and "not valid JSON" in warning for warning in warnings)
    assert any("03-missing-token.json" in warning and "missing required colour tokens" in warning for warning in warnings)
    assert any("04-bad-colour.json" in warning and "invalid colour" in warning for warning in warnings)
    assert any("05-claims-builtin.json" in warning and "marked as built-in" in warning for warning in warnings)
    assert any("'dark'" in warning and "Fake Dark" in warning and "reserved theme id" in warning for warning in warnings)
    assert any("'default-dark'" in warning and "Alias Dark" in warning and "reserved theme id" in warning for warning in warnings)


def test_duplicate_user_theme_ids_use_the_first_file(user_paths: AppPaths, manager: ConfigManager) -> None:
    _theme_file(user_paths, "a-first.json", _theme_data("same-theme", "First Theme"))
    _theme_file(user_paths, "b-second.json", _theme_data("same-theme", "Second Theme"))
    manager.load()
    themes = ThemeManager(manager)

    themes.load_themes()

    assert themes.get_theme("same-theme").name == "First Theme"
    assert any("same-theme" in warning and "more than once" in warning for warning in themes.warnings)
    assert themes.theme_ids().count("same-theme") == 1


def test_user_theme_can_be_selected_and_persists_after_restart(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    custom_colours = {token.value: DARK_THEME.colors[token] for token in REQUIRED_TOKENS}
    custom_colours["background"] = "#101820"
    _theme_file(user_paths, "user-dark.json", _theme_data("user-dark", "User Dark", colors=custom_colours))
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()

    selected = themes.set_active_theme("user-dark")

    assert selected.id == "user-dark"
    assert themes.get_color("background") == "#101820"
    assert themes.active_theme is selected
    assert themes.is_builtin("user-dark") is False
    assert _read_settings(user_paths)["appearance"]["theme"] == "user-dark"

    restarted_config = ConfigManager(user_paths)
    restarted_config.load()
    restarted_themes = ThemeManager(restarted_config)
    restarted_themes.load_themes()

    assert restarted_themes.active_theme_id == "user-dark"
    assert restarted_themes.get_color("background") == "#101820"
    assert restarted_themes.warnings == []


def test_reload_picks_up_changed_user_theme_files(user_paths: AppPaths, manager: ConfigManager) -> None:
    theme_file = _theme_file(user_paths, "user-dark.json", _theme_data("user-dark", "User Dark"))
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    assert themes.get_theme("user-dark").name == "User Dark"

    _write_json(theme_file, _theme_data("user-dark", "User Dark v2"))
    themes.load_themes()
    assert themes.get_theme("user-dark").name == "User Dark v2"

    theme_file.unlink()
    themes.load_themes()
    with pytest.raises(UnknownThemeError):
        themes.get_theme("user-dark")


def test_theme_store_handles_missing_folder_and_non_folder(tmp_path: Path) -> None:
    assert ThemeStore(tmp_path / "missing").load_themes() == ThemeLoadResult()

    blocked = tmp_path / "themes"
    blocked.write_text("this is a file", encoding="utf-8")
    result = ThemeStore(blocked).load_themes()
    assert result.themes == ()
    assert len(result.warnings) == 1
    assert "not a folder" in result.warnings[0]


def test_theme_store_reads_valid_files_and_keeps_themes_dir(tmp_path: Path) -> None:
    store = ThemeStore(tmp_path / "themes")

    assert store.themes_dir == tmp_path / "themes"
    (tmp_path / "themes").mkdir()
    _write_json(tmp_path / "themes" / "one.json", _theme_data("one", "One"))

    result = store.load_themes()

    assert [theme.id for theme in result.themes] == ["one"]
    assert result.warnings == ()


# -- Registering themes in memory ---------------------------------------------


def test_register_theme_makes_theme_available_and_selectable() -> None:
    themes = ThemeManager()

    registered = themes.register_theme(_theme_data("my-theme", "My Theme"))

    assert registered.id == "my-theme"
    assert registered.built_in is False
    assert themes.get_theme("my-theme") == registered
    assert themes.is_builtin("my-theme") is False
    assert themes.theme_ids() == ["light", "dark", "pure-black", "my-theme"]
    selected = themes.set_active_theme("my-theme")
    assert selected == registered
    assert themes.active_theme_id == "my-theme"
    assert themes.get_color("background") == DARK_THEME.colors[SemanticToken.BACKGROUND]


def test_register_theme_rejects_duplicates_reserved_ids_and_builtin_flag() -> None:
    themes = ThemeManager()
    themes.register_theme(_theme_data("my-theme", "My Theme"))

    with pytest.raises(ThemeValidationError):
        themes.register_theme(_theme_data("my-theme", "Other Theme"))
    with pytest.raises(ThemeValidationError):
        themes.register_theme(_theme_data("dark", "Fake Dark"))
    with pytest.raises(ThemeValidationError):
        themes.register_theme(_theme_data("dark", "Fake Dark"), replace_existing=True)
    with pytest.raises(ThemeValidationError):
        themes.register_theme(_theme_data("default-dark", "Alias Dark"))
    with pytest.raises(ThemeValidationError):
        themes.register_theme(_theme_data("claims-builtin", "Claims Built-in", built_in=True))

    assert themes.get_theme("dark") is DARK_THEME
    assert themes.get_theme("my-theme").name == "My Theme"
    assert themes.theme_ids() == ["light", "dark", "pure-black", "my-theme"]

    replaced = themes.register_theme(_theme_data("my-theme", "My Theme v2"), replace_existing=True)
    assert themes.get_theme("my-theme").name == "My Theme v2"
    assert replaced == themes.get_theme("my-theme")
    assert themes.theme_ids().count("my-theme") == 1


def test_register_theme_validates_before_adding() -> None:
    themes = ThemeManager()
    invalid = _theme_data("broken-theme", "Broken")
    del invalid["colors"]["border"]

    with pytest.raises(ThemeValidationError):
        themes.register_theme(invalid)
    with pytest.raises(ThemeValidationError):
        themes.register_theme("not a mapping")  # type: ignore[arg-type]

    assert "broken-theme" not in themes.theme_ids()
    assert themes.theme_ids() == ["light", "dark", "pure-black"]


def test_registered_theme_stays_available_after_load_themes(
    user_paths: AppPaths, manager: ConfigManager
) -> None:
    manager.load()
    themes = ThemeManager(manager)
    themes.register_theme(_theme_data("runtime-theme", "Runtime Theme"))

    themes.load_themes()

    assert themes.get_theme("runtime-theme").name == "Runtime Theme"
    assert themes.theme_ids() == ["light", "dark", "pure-black", "runtime-theme"]


# -- Contrast warnings through the manager ------------------------------------


def test_low_contrast_theme_gives_warnings_but_can_be_selected() -> None:
    colours = {token.value: DARK_THEME.colors[token] for token in REQUIRED_TOKENS}
    colours["text_secondary"] = "#222222"
    themes = ThemeManager()
    themes.register_theme(_theme_data("low-contrast", "Low Contrast", colors=colours))

    selected = themes.set_active_theme("low-contrast")

    assert selected.id == "low-contrast"
    assert themes.active_theme_id == "low-contrast"
    report = themes.get_contrast_report()
    assert report.has_warnings is True
    assert report.passed is False
    assert report.ratio("text_secondary", "background") < 4.5
    warnings = themes.contrast_warnings
    assert any("text_secondary" in warning and "background" in warning for warning in warnings)
    assert themes.get_contrast_report("pure-black").passed is True
    assert themes.get_contrast_report("light").warnings == ()

    themes.set_active_theme("pure-black")
    assert themes.contrast_warnings == []


def test_get_contrast_report_uses_active_theme_by_default() -> None:
    themes = ThemeManager()
    themes.set_active_theme("pure-black")

    report = themes.get_contrast_report()

    assert report.theme_id == "pure-black"
    assert report.passed is True
    with pytest.raises(UnknownThemeError):
        themes.get_contrast_report("missing-theme")
