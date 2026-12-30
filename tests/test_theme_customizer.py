"""Tests for the theme customizer backend (Version 1.0-D)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from app.core.config import ConfigManager
from app.core.errors import ThemeError
from app.core.paths import AppPaths
from app.themes import (
    BUILTIN_THEME_IDS,
    DARK_THEME,
    DEFAULT_BASE_COLOR,
    DEFAULT_NEW_THEME_ID,
    DEFAULT_NEW_THEME_NAME,
    LIGHT_THEME,
    METADATA_CREATED_AT,
    METADATA_MODIFIED_AT,
    METADATA_TEMPLATE_ID,
    PURE_BLACK_THEME,
    REQUIRED_TOKENS,
    ColorError,
    ContrastReport,
    Palette,
    PaletteError,
    ProtectedThemeError,
    SemanticToken,
    Theme,
    ThemeCategory,
    ThemeCustomizer,
    ThemeCustomizerError,
    ThemeExistsError,
    ThemeManager,
    ThemeValidationError,
    UnknownThemeError,
    UnknownTokenError,
    check_theme_contrast,
    contrast_ratio,
    generate_palette,
    suggest_semantic_colors,
)
from app.themes.tokens import TOKEN_NAMES

PURE_BLACK_COLOURS = {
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


class _Clock:
    """Controllable clock for metadata tests."""

    def __init__(self, moment: datetime | None = None) -> None:
        self.moment = moment or datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.moment

    def advance(self, **values: float) -> datetime:
        self.moment = self.moment + timedelta(**values)
        return self.moment


@pytest.fixture
def loaded_config(user_paths: AppPaths) -> ConfigManager:
    config = ConfigManager(user_paths)
    config.load()
    return config


@pytest.fixture
def themes(loaded_config: ConfigManager) -> ThemeManager:
    manager = ThemeManager(loaded_config)
    manager.load_themes()
    return manager


@pytest.fixture
def clock() -> _Clock:
    return _Clock()


@pytest.fixture
def customizer(themes: ThemeManager, clock: _Clock) -> ThemeCustomizer:
    return ThemeCustomizer(themes, clock=clock)


def _custom_theme(theme_id: str = "ocean", name: str = "Ocean", **changes: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": theme_id,
        "name": name,
        "description": "A custom theme for tests.",
        "category": "custom",
        "colors": {token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS},
    }
    data.update(changes)
    return data


# -- Starting new themes ------------------------------------------------------


def test_start_new_theme_creates_valid_unsaved_custom_theme(customizer: ThemeCustomizer) -> None:
    theme = customizer.start_new_theme()

    assert customizer.is_editing is True
    assert customizer.has_unsaved_changes is True
    assert theme.id == DEFAULT_NEW_THEME_ID
    assert theme.name == DEFAULT_NEW_THEME_NAME
    assert theme.description == ""
    assert theme.built_in is False
    assert theme.category is ThemeCategory.CUSTOM
    assert set(theme.colors) == set(REQUIRED_TOKENS)
    assert customizer.base_color == DEFAULT_BASE_COLOR
    expected_palette = generate_palette(DEFAULT_BASE_COLOR)
    assert customizer.palette == expected_palette
    expected = suggest_semantic_colors(expected_palette, appearance="auto")
    assert {token.value: theme.colors[token] for token in REQUIRED_TOKENS} == expected
    metadata = dict(theme.metadata)
    assert metadata[METADATA_CREATED_AT] == "2026-01-02T03:04:05+00:00"
    assert metadata[METADATA_MODIFIED_AT] == "2026-01-02T03:04:05+00:00"
    assert METADATA_TEMPLATE_ID not in metadata
    assert customizer.template_id is None
    preview = customizer.get_preview_data()
    assert preview.is_new is True
    assert preview.has_unsaved_changes is True
    assert preview.base_color == DEFAULT_BASE_COLOR
    assert preview.palette == expected_palette
    assert preview.template_id is None
    assert customizer.theme_store is not None
    assert not customizer.theme_store.themes_dir.exists()


def test_start_new_theme_with_name_description_and_base_colour(customizer: ThemeCustomizer) -> None:
    theme = customizer.start_new_theme(
        theme_id="Ocean_Theme",
        name="  My Ocean  ",
        description="  Deep blue theme  ",
        base_color="#abc",
    )

    assert theme.id == "ocean_theme"
    assert theme.name == "My Ocean"
    assert theme.description == "Deep blue theme"
    assert customizer.theme_id == "ocean_theme"
    assert customizer.base_color == "#AABBCC"
    planned = suggest_semantic_colors(generate_palette("#AABBCC"), appearance="auto")
    assert {token.value: theme.colors[token] for token in REQUIRED_TOKENS} == planned
    assert customizer.get_preview_data().name == "My Ocean"


def test_start_new_theme_accepts_rgb_base_colour(customizer: ThemeCustomizer) -> None:
    theme = customizer.start_new_theme(base_color=(29, 78, 216))

    assert customizer.base_color == "#1D4ED8"
    assert theme.colors[SemanticToken.BACKGROUND] == suggest_semantic_colors(
        generate_palette("#1D4ED8"), appearance="auto"
    )["background"]


def test_start_new_theme_from_builtin_template_is_a_copy(customizer: ThemeCustomizer) -> None:
    before = {token: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS}

    theme = customizer.start_new_theme(template="pure-black")

    assert theme.id == "pure-black-custom"
    assert theme.name == "Pure Black Mode Custom"
    assert theme.description == PURE_BLACK_THEME.description
    assert theme.built_in is False
    assert theme.category is ThemeCategory.CUSTOM
    assert {token.value: theme.colors[token] for token in REQUIRED_TOKENS} == PURE_BLACK_COLOURS
    assert customizer.template_id == "pure-black"
    assert theme.metadata[METADATA_TEMPLATE_ID] == "pure-black"
    assert customizer.has_unsaved_changes is True
    # The original built-in object and its colours never change.
    assert customizer.manager is not None
    assert customizer.manager.get_theme("pure-black") is PURE_BLACK_THEME
    assert {token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS} == PURE_BLACK_COLOURS
    assert {token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS} == before
    assert not list(customizer.theme_store.themes_dir.glob("*.json"))  # type: ignore[union-attr]


def test_start_new_theme_accepts_a_theme_object_and_an_alias_as_template(
    customizer: ThemeCustomizer,
) -> None:
    from_theme = customizer.start_new_theme(template=LIGHT_THEME)
    assert from_theme.id == "light-custom"
    assert from_theme.name == "Light Custom"
    assert from_theme.colors == LIGHT_THEME.colors
    assert from_theme.metadata[METADATA_TEMPLATE_ID] == "light"

    from_alias = customizer.start_new_theme(template="default-dark")
    assert from_alias.id == "dark-custom"
    assert from_alias.colors == DARK_THEME.colors
    assert from_alias.metadata[METADATA_TEMPLATE_ID] == "dark"


def test_start_new_theme_from_custom_theme_template(customizer: ThemeCustomizer) -> None:
    saved = customizer.import_theme(_custom_theme("ocean", "Ocean", colors={
        token.value: (DARK_THEME.colors[token] if token is not SemanticToken.ERROR else "#AA0000")
        for token in REQUIRED_TOKENS
    }))
    new_customizer = ThemeCustomizer(customizer.manager, clock=_Clock())

    theme = new_customizer.start_new_theme(template="ocean", name="Ocean Two")

    assert theme.id == "ocean-custom"
    assert theme.name == "Ocean Two"
    assert theme.description == saved.description
    assert theme.colors == saved.colors
    assert theme.metadata[METADATA_TEMPLATE_ID] == "ocean"
    assert theme.built_in is False
    assert new_customizer.has_unsaved_changes is True
    assert customizer.list_custom_themes() == [saved]


def test_start_new_theme_rejects_reserved_existing_and_invalid_values(
    customizer: ThemeCustomizer,
) -> None:
    with pytest.raises(ProtectedThemeError):
        customizer.start_new_theme(theme_id="dark")
    with pytest.raises(ProtectedThemeError):
        customizer.start_new_theme(theme_id="pure-black")
    with pytest.raises(ProtectedThemeError):
        customizer.start_new_theme(theme_id="default-dark")
    with pytest.raises(ThemeValidationError):
        customizer.start_new_theme(theme_id="Bad Id")
    with pytest.raises(ThemeValidationError):
        customizer.start_new_theme(name="")
    with pytest.raises(ThemeValidationError):
        customizer.start_new_theme(name="x" * 81)
    with pytest.raises(UnknownThemeError):
        customizer.start_new_theme(template="ghost")
    with pytest.raises(ColorError):
        customizer.start_new_theme(base_color="not-a-colour")
    with pytest.raises(ThemeValidationError):
        customizer.start_new_theme(template=123)  # type: ignore[arg-type]

    assert customizer.is_editing is False
    assert customizer.has_unsaved_changes is False
    assert not customizer.theme_store.themes_dir.exists()  # type: ignore[union-attr]

    customizer.start_new_theme(theme_id="ocean", name="Ocean")
    customizer.save_theme()
    with pytest.raises(ThemeExistsError):
        ThemeCustomizer(customizer.manager).start_new_theme(theme_id="ocean")


def test_start_new_theme_chooses_unused_ids(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(theme_id="custom-theme", name="First")
    customizer.save_theme()
    second = ThemeCustomizer(customizer.manager, clock=_Clock())

    assert second.start_new_theme().id == "custom-theme-2"
    second.save_theme()
    assert second.start_new_theme(theme_id="custom-theme-3").id == "custom-theme-3"
    second.save_theme()
    third = ThemeCustomizer(customizer.manager, clock=_Clock())
    assert third.start_new_theme().id == "custom-theme-4"


def test_start_new_theme_replaces_the_session(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(theme_id="first", name="First")
    customizer.set_token("primary", "#123456")

    second = customizer.start_new_theme(theme_id="second", name="Second")

    assert second.id == "second"
    assert customizer.theme_id == "second"
    assert customizer.name == "Second"
    assert customizer.get_token("primary") != "#123456"


# -- Loading themes for editing -----------------------------------------------


def test_load_for_editing_builtin_makes_a_protected_copy(customizer: ThemeCustomizer) -> None:
    for builtin_id, builtin_theme in (
        ("light", LIGHT_THEME),
        ("dark", DARK_THEME),
        ("pure-black", PURE_BLACK_THEME),
    ):
        copy = customizer.load_for_editing(builtin_id)

        assert copy.id == f"{builtin_id}-custom"
        assert copy.id != builtin_id
        assert copy.name == f"{builtin_theme.name} Custom"
        assert copy.built_in is False
        assert copy.category is ThemeCategory.CUSTOM
        assert copy.colors == builtin_theme.colors
        assert copy.metadata[METADATA_TEMPLATE_ID] == builtin_id
        assert customizer.template_id == builtin_id
        assert customizer.has_unsaved_changes is True
        assert customizer.is_editing is True
        assert customizer.manager is not None
        assert customizer.manager.get_theme(builtin_id) is builtin_theme
        assert builtin_theme.colors == {
            token: builtin_theme.colors[token] for token in REQUIRED_TOKENS
        }
    assert {token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS} == PURE_BLACK_COLOURS
    assert not list(customizer.theme_store.themes_dir.glob("*.json"))  # type: ignore[union-attr]


def test_load_for_editing_legacy_alias_copies_the_canonical_theme(
    customizer: ThemeCustomizer,
) -> None:
    copy = customizer.load_for_editing("default-dark")

    assert copy.id == "dark-custom"
    assert copy.colors == DARK_THEME.colors
    assert customizer.template_id == "dark"


def test_load_for_editing_custom_theme_edits_in_place(customizer: ThemeCustomizer) -> None:
    created = customizer.start_new_theme(theme_id="ocean", name="Ocean", base_color="#1D4ED8")
    customizer.set_token("primary", "#55AAFF")
    saved = customizer.save_theme()
    editor = ThemeCustomizer(customizer.manager, clock=_Clock(datetime(2026, 2, 3, tzinfo=timezone.utc)))

    loaded = editor.load_for_editing("ocean")

    assert loaded.id == "ocean"
    assert loaded.name == "Ocean"
    assert loaded.built_in is False
    assert loaded.colors == saved.colors
    assert loaded.description == ""
    assert editor.is_editing is True
    assert editor.has_unsaved_changes is False
    assert editor.template_id is None
    assert editor.get_preview_data().is_new is False
    assert editor.get_preview_data().has_unsaved_changes is False
    assert dict(loaded.metadata) == dict(saved.metadata)
    # The unsaved edit is not visible in the manager or in the file.
    editor.set_token("primary", "#FF0000")
    assert editor.has_unsaved_changes is True
    assert editor.manager is not None
    assert editor.manager.get_theme("ocean").colors[SemanticToken.PRIMARY] == "#55AAFF"
    assert editor.get_current_theme().colors[SemanticToken.PRIMARY] == "#FF0000"
    assert created.id == "ocean"


def test_load_for_editing_missing_theme_raises(customizer: ThemeCustomizer) -> None:
    with pytest.raises(UnknownThemeError):
        customizer.load_for_editing("ghost-theme")
    with pytest.raises(UnknownThemeError):
        customizer.load_for_editing("")


def test_load_for_editing_replaces_the_previous_session(customizer: ThemeCustomizer) -> None:
    customizer.load_for_editing("pure-black")
    customizer.set_token("background", "#123456")

    copy = customizer.load_for_editing("dark")

    assert copy.id == "dark-custom"
    assert customizer.get_token("background") == DARK_THEME.colors[SemanticToken.BACKGROUND]


# -- Editing single tokens and RGB channels -----------------------------------


def test_set_token_normalizes_and_updates_preview_immediately(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    before = customizer.get_contrast_report().ratio("primary", "background")

    result = customizer.set_token("primary", "#abc")

    assert result == "#AABBCC"
    preview = customizer.get_preview_data()
    assert preview.colors["primary"] == "#AABBCC"
    assert preview.rgb["primary"] == (170, 187, 204)
    assert customizer.get_current_theme().colors[SemanticToken.PRIMARY] == "#AABBCC"
    assert preview.has_unsaved_changes is True
    assert customizer.get_contrast_report().ratio("primary", "background") != before
    assert not list(customizer.theme_store.themes_dir.glob("*.json"))  # type: ignore[union-attr]

    assert customizer.set_token(SemanticToken.BACKGROUND, (255, 255, 255)) == "#FFFFFF"
    assert customizer.get_preview_data().colors["background"] == "#FFFFFF"
    assert customizer.set_token("border", [51, 51, 51]) == "#333333"


def test_set_token_rejects_unknown_tokens_and_bad_colours(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    before = dict(customizer.get_preview_data().colors)

    with pytest.raises(UnknownTokenError):
        customizer.set_token("danger", "#FF0000")
    for bad_colour in ("#12", "FF0000", "red", "", None, 123, (256, 0, 0), (1, 2), [1, 2, 3, 4]):
        with pytest.raises(ColorError):
            customizer.set_token("primary", bad_colour)  # type: ignore[arg-type]

    assert dict(customizer.get_preview_data().colors) == before
    with pytest.raises(ThemeCustomizerError):
        ThemeCustomizer().set_token("primary", "#FFFFFF")


def test_set_tokens_edits_multiple_colours_atomically(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    before = dict(customizer.get_preview_data().colors)

    with pytest.raises(ColorError):
        customizer.set_tokens({"primary": "#123456", "border": "not-a-colour"})
    assert dict(customizer.get_preview_data().colors) == before

    with pytest.raises(UnknownTokenError):
        customizer.set_tokens({"primary": "#123456", "danger": "#FF0000"})
    assert dict(customizer.get_preview_data().colors) == before

    with pytest.raises(ThemeValidationError):
        customizer.set_tokens([("primary", "#123456")])  # type: ignore[arg-type]
    assert dict(customizer.get_preview_data().colors) == before

    result = customizer.set_tokens(
        {SemanticToken.PRIMARY: "#abc", "text_secondary": (200, 200, 200)}
    )
    assert list(result) == list(TOKEN_NAMES)
    assert result["primary"] == "#AABBCC"
    assert result["text_secondary"] == "#C8C8C8"
    assert result["background"] == "#000000"
    preview = customizer.get_preview_data()
    assert preview.colors["primary"] == "#AABBCC"
    assert preview.colors["text_secondary"] == "#C8C8C8"


def test_set_token_channel_edits_one_rgb_channel(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    customizer.set_token("primary", "#808080")

    assert customizer.set_token_channel("primary", "red", 255) == "#FF8080"
    assert customizer.set_token_channel(SemanticToken.PRIMARY, 1, 0) == "#FF0080"
    assert customizer.get_token_rgb("primary") == (255, 0, 128)
    assert customizer.set_token_channel("primary", "blue", 255) == "#FF00FF"
    assert customizer.get_token("primary") == "#FF00FF"
    assert customizer.get_preview_data().rgb["primary"] == (255, 0, 255)
    assert customizer.get_token_rgb("primary") == (255, 0, 255)

    before = customizer.get_token("primary")
    with pytest.raises(ColorError):
        customizer.set_token_channel("primary", "alpha", 10)
    with pytest.raises(ColorError):
        customizer.set_token_channel("primary", 3, 10)
    with pytest.raises(ColorError):
        customizer.set_token_channel("primary", True, 10)
    for bad_value in (256, -1, 1.5, True, "10", None):
        with pytest.raises(ColorError):
            customizer.set_token_channel("primary", "red", bad_value)  # type: ignore[arg-type]
    with pytest.raises(UnknownTokenError):
        customizer.set_token_channel("danger", "red", 10)
    assert customizer.get_token("primary") == before


def test_get_token_rejects_unknown_token(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    with pytest.raises(UnknownTokenError):
        customizer.get_token("danger")
    with pytest.raises(UnknownTokenError):
        customizer.get_token_rgb("danger")


# -- Name and description -----------------------------------------------------


def test_set_name_and_description_are_validated(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")

    assert customizer.set_name("  My Theme  ") == "My Theme"
    assert customizer.set_description("  A theme for tests  ") == "A theme for tests"
    preview = customizer.get_preview_data()
    assert preview.name == "My Theme"
    assert preview.description == "A theme for tests"
    assert customizer.get_current_theme().name == "My Theme"

    for bad_name in ("", "   ", "x" * 81, None, 5):
        with pytest.raises(ThemeValidationError):
            customizer.set_name(bad_name)  # type: ignore[arg-type]
    for bad_description in ("x" * 501, None, 5):
        with pytest.raises(ThemeValidationError):
            customizer.set_description(bad_description)  # type: ignore[arg-type]

    assert customizer.name == "My Theme"
    assert customizer.description == "A theme for tests"


def test_set_theme_id_only_works_for_new_themes(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")

    assert customizer.set_theme_id("My-New-ID") == "my-new-id"
    assert customizer.theme_id == "my-new-id"
    assert customizer.get_current_theme().id == "my-new-id"
    with pytest.raises(ProtectedThemeError):
        customizer.set_theme_id("dark")
    with pytest.raises(ProtectedThemeError):
        customizer.set_theme_id("default-light")
    with pytest.raises(ThemeValidationError):
        customizer.set_theme_id("Bad Id")

    customizer.set_theme_id("saved-one")
    customizer.save_theme()
    saved_editor = ThemeCustomizer(customizer.manager)
    saved_editor.load_for_editing("saved-one")
    with pytest.raises(ThemeCustomizerError):
        saved_editor.set_theme_id("renamed-one")
    with pytest.raises(ThemeCustomizerError):
        saved_editor.set_theme_id("dark")


# -- Resetting and canceling --------------------------------------------------


def test_reset_token_restores_only_one_colour(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    customizer.set_token("primary", "#123456")
    customizer.set_token("border", "#654321")

    restored = customizer.reset_token("primary")

    assert restored == "#FFFFFF"
    preview = customizer.get_preview_data()
    assert preview.colors["primary"] == "#FFFFFF"
    assert preview.colors["border"] == "#654321"
    assert customizer.reset_token(SemanticToken.BORDER) == "#333333"
    with pytest.raises(UnknownTokenError):
        customizer.reset_token("danger")


def test_reset_theme_restores_template_state(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    customizer.set_name("Changed")
    customizer.set_description("Changed description")
    customizer.set_token("background", "#123456")
    customizer.set_base_color("#FF0000")
    customizer.generate_palette()
    assert customizer.has_unsaved_changes is True

    theme = customizer.reset_theme()

    assert theme.name == "Pure Black Mode Custom"
    assert theme.description == PURE_BLACK_THEME.description
    assert {token.value: theme.colors[token] for token in REQUIRED_TOKENS} == PURE_BLACK_COLOURS
    assert customizer.base_color is None
    assert customizer.palette is None
    assert customizer.get_preview_data().name == "Pure Black Mode Custom"
    assert customizer.is_editing is True


def test_reset_theme_on_existing_custom_theme_clears_unsaved_changes(
    customizer: ThemeCustomizer,
) -> None:
    customizer.start_new_theme(theme_id="ocean", name="Ocean", base_color="#1D4ED8")
    customizer.save_theme()
    editor = ThemeCustomizer(customizer.manager, clock=_Clock())
    editor.load_for_editing("ocean")
    original = dict(editor.get_preview_data().colors)
    editor.set_token("primary", "#FF0000")
    editor.set_name("Renamed")
    editor.set_description("Changed")
    editor.set_base_color("#FF0000")
    editor.generate_palette()
    assert editor.has_unsaved_changes is True

    restored = editor.reset_theme()

    assert editor.has_unsaved_changes is False
    assert restored.name == "Ocean"
    assert restored.description == ""
    assert dict(editor.get_preview_data().colors) == original
    assert editor.base_color is None
    assert editor.palette is None


def test_reset_theme_on_new_base_palette_theme_restores_generated_state(
    customizer: ThemeCustomizer,
) -> None:
    customizer.start_new_theme(theme_id="ocean", name="Ocean", base_color="#1D4ED8")
    initial = dict(customizer.get_preview_data().colors)
    customizer.set_base_color("#FF0000")
    palette = customizer.generate_palette(shade_count=5)
    customizer.apply_palette(palette, appearance="light")
    customizer.set_token("primary", "#123456")

    restored = customizer.reset_theme()

    assert restored.name == "Ocean"
    assert dict(customizer.get_preview_data().colors) == initial
    assert customizer.base_color == "#1D4ED8"
    assert customizer.palette == generate_palette("#1D4ED8")
    assert customizer.has_unsaved_changes is True  # still a new, unsaved theme


def test_cancel_editing_discards_changes_and_blocks_operations(
    customizer: ThemeCustomizer,
) -> None:
    customizer.start_new_theme(theme_id="ocean", name="Ocean", base_color="#1D4ED8")
    customizer.set_token("primary", "#123456")
    customizer.save_theme()
    file_path = customizer.theme_store.themes_dir / "ocean.json"  # type: ignore[union-attr]
    original_bytes = file_path.read_bytes()

    editor = ThemeCustomizer(customizer.manager)
    editor.load_for_editing("ocean")
    editor.set_token("primary", "#FF0000")
    editor.set_name("Changed")
    editor.cancel_editing()

    assert editor.is_editing is False
    assert editor.has_unsaved_changes is False
    assert file_path.read_bytes() == original_bytes
    assert customizer.manager is not None
    assert customizer.manager.get_theme("ocean").name == "Ocean"
    assert customizer.manager.get_theme("ocean").colors[SemanticToken.PRIMARY] == "#123456"
    for method in (
        editor.get_current_theme,
        editor.get_preview_data,
        editor.get_contrast_report,
        editor.save_theme,
        editor.reset_theme,
    ):
        with pytest.raises(ThemeCustomizerError):
            method()
    with pytest.raises(ThemeCustomizerError):
        editor.set_token("primary", "#FFFFFF")
    with pytest.raises(ThemeCustomizerError):
        editor.set_base_color("#FFFFFF")
    with pytest.raises(ThemeCustomizerError):
        editor.generate_palette()
    with pytest.raises(ThemeCustomizerError):
        editor.set_name("Name")
    with pytest.raises(ThemeCustomizerError):
        _ = editor.theme_id
    # The customizer can be used again after canceling.
    restarted = editor.start_new_theme(theme_id="new-one", name="New One")
    assert restarted.id == "new-one"
    assert editor.is_editing is True


def test_editing_operations_require_an_open_session(clock: _Clock) -> None:
    fresh = ThemeCustomizer(clock=clock)

    assert fresh.is_editing is False
    assert fresh.has_unsaved_changes is False
    with pytest.raises(ThemeCustomizerError):
        fresh.get_current_theme()
    with pytest.raises(ThemeCustomizerError):
        fresh.get_preview_data()
    with pytest.raises(ThemeCustomizerError):
        fresh.get_contrast_report()
    with pytest.raises(ThemeCustomizerError):
        fresh.set_token("primary", "#FFFFFF")
    with pytest.raises(ThemeCustomizerError):
        fresh.set_tokens({"primary": "#FFFFFF"})
    with pytest.raises(ThemeCustomizerError):
        fresh.set_token_channel("primary", "red", 1)
    with pytest.raises(ThemeCustomizerError):
        fresh.set_base_color("#FFFFFF")
    with pytest.raises(ThemeCustomizerError):
        fresh.generate_palette()
    with pytest.raises(ThemeCustomizerError):
        fresh.apply_palette()
    with pytest.raises(ThemeCustomizerError):
        fresh.reset_theme()
    with pytest.raises(ThemeCustomizerError):
        fresh.reset_token("primary")
    with pytest.raises(ThemeCustomizerError):
        fresh.save_theme()
    fresh.cancel_editing()
    assert fresh.is_editing is False


# -- Palette workflow inside the customizer -----------------------------------


def test_base_colour_palette_and_apply_workflow(customizer: ThemeCustomizer) -> None:
    customizer.load_for_editing("pure-black")
    original = dict(customizer.get_preview_data().colors)

    with pytest.raises(ThemeCustomizerError):
        customizer.generate_palette()
    with pytest.raises(ThemeCustomizerError):
        customizer.apply_palette()

    assert customizer.set_base_color("#ABC") == "#AABBCC"
    palette = customizer.generate_palette(
        shade_count=5,
        min_lightness=0.1,
        max_lightness=0.9,
        saturation=0.8,
        brightness=0.1,
    )

    assert isinstance(palette, Palette)
    assert palette.shade_count == 5
    assert palette.base_color == "#AABBCC"
    assert palette.saturation == pytest.approx(0.8)
    assert palette.brightness == pytest.approx(0.1)
    assert customizer.base_color == "#AABBCC"
    assert customizer.palette == palette
    # Generating a palette alone does not change the theme colours.
    assert dict(customizer.get_preview_data().colors) == original

    with pytest.raises(PaletteError):
        customizer.generate_palette(shade_count=1)
    with pytest.raises(ColorError):
        customizer.set_base_color("#12")

    partial = customizer.apply_palette(
        mapping={"background": "#101010", "text_primary": (255, 255, 255)}
    )
    assert list(partial) == list(TOKEN_NAMES)
    assert partial["background"] == "#101010"
    assert partial["text_primary"] == "#FFFFFF"
    assert partial["border"] == "#333333"

    applied = customizer.apply_palette(appearance="dark")
    assert applied == suggest_semantic_colors(palette, appearance="dark")
    assert dict(customizer.get_preview_data().colors) == applied
    light = customizer.apply_palette(appearance="light")
    assert light == suggest_semantic_colors(palette, appearance="light")

    with pytest.raises(PaletteError):
        customizer.apply_palette(appearance="sepia")
    with pytest.raises(ThemeValidationError):
        customizer.apply_palette("not a palette")  # type: ignore[arg-type]
    with pytest.raises(ThemeValidationError):
        customizer.apply_palette(palette=None, mapping=[("primary", "#FFFFFF")])  # type: ignore[arg-type]
    assert dict(customizer.get_preview_data().colors) == light


# -- Preview data and contrast ------------------------------------------------


def test_preview_data_contains_all_tokens_regions_and_json_data(
    customizer: ThemeCustomizer,
) -> None:
    customizer.start_new_theme(template="pure-black")
    preview = customizer.get_preview_data()

    assert isinstance(preview.contrast, ContrastReport)
    assert list(preview.colors) == list(TOKEN_NAMES)
    assert list(preview.rgb) == list(TOKEN_NAMES)
    assert {token: preview.colors[token] for token in TOKEN_NAMES} == PURE_BLACK_COLOURS
    assert preview.colors["background"] == "#000000"
    for token in TOKEN_NAMES:
        assert preview.rgb[token] == customizer.get_token_rgb(token)
    expected_regions = {
        "background",
        "sidebar",
        "surface",
        "surface_hover",
        "card",
        "panel",
        "button",
        "button_background",
        "button_text",
        "text_primary",
        "text_secondary",
        "border",
        "primary",
        "secondary",
        "success",
        "warning",
        "error",
    }
    assert set(preview.regions) == expected_regions
    assert preview.regions["background"] == "#000000"
    assert preview.regions["sidebar"] == "#000000"
    assert preview.regions["card"] == preview.regions["panel"] == preview.regions["surface"] == "#000000"
    assert preview.regions["button"] == preview.regions["button_background"] == "#FFFFFF"
    assert preview.regions["button_text"] == "#000000"
    assert preview.regions["text_primary"] == "#FFFFFF"
    assert preview.regions["text_secondary"] == "#B3B3B3"
    assert preview.regions["border"] == "#333333"
    assert preview.regions["success"] == "#4ADE80"
    assert preview.regions["warning"] == "#FBBF24"
    assert preview.regions["error"] == "#F87171"
    with pytest.raises(TypeError):
        preview.colors["background"] = "#FFFFFF"  # type: ignore[index]

    data = preview.to_dict()
    assert data["theme_id"] == "pure-black-custom"
    assert data["name"] == "Pure Black Mode Custom"
    assert data["colors"] == PURE_BLACK_COLOURS
    assert data["regions"]["surface"] == "#000000"
    assert data["rgb"]["background"] == [0, 0, 0]
    assert data["contrast"]["passed"] is True
    assert data["contrast"]["warnings"] == []
    assert len(data["contrast"]["checks"]) == 21
    assert data["has_unsaved_changes"] is True
    assert data["is_new"] is True
    assert data["template_id"] == "pure-black"
    assert data["palette"] is None
    assert json.loads(json.dumps(data)) == data


def test_preview_updates_whenever_a_property_changes(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    first = customizer.get_preview_data()

    customizer.set_token("border", "#123456")
    second = customizer.get_preview_data()
    assert second.colors["border"] == "#123456"
    assert second.rgb["border"] == (18, 52, 86)
    assert second.regions["border"] == "#123456"
    assert first.colors["border"] == "#333333"

    customizer.set_tokens({"primary": "#112233", "secondary": "#445566"})
    assert customizer.get_preview_data().colors["primary"] == "#112233"
    assert customizer.get_preview_data().colors["secondary"] == "#445566"

    customizer.set_token_channel("primary", "red", 255)
    assert customizer.get_preview_data().colors["primary"] == "#FF2233"

    customizer.set_name("Preview Name")
    customizer.set_description("Preview description")
    third = customizer.get_preview_data()
    assert third.name == "Preview Name"
    assert third.description == "Preview description"

    customizer.reset_token("border")
    assert customizer.get_preview_data().colors["border"] == "#333333"

    customizer.set_base_color("#FF0000")
    customizer.generate_palette(shade_count=5)
    assert customizer.get_preview_data().palette is not None
    customizer.apply_palette(appearance="dark")
    assert customizer.get_preview_data().palette is not None
    assert customizer.get_preview_data().colors["background"] != "#000000"


def test_low_contrast_is_allowed_and_warnings_update(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")

    report = customizer.get_contrast_report()
    assert report.passed is True
    assert report.warnings == ()
    assert customizer.contrast_warnings == ()
    assert report.ratio("text_primary", "background") == pytest.approx(21.0)
    assert report.ratio("text_secondary", "background") == pytest.approx(
        contrast_ratio("#B3B3B3", "#000000")
    )

    customizer.set_token("background", "#FFFFFF")
    preview = customizer.get_preview_data()
    report = customizer.get_contrast_report()

    assert preview.colors["background"] == "#FFFFFF"  # never changed silently
    assert customizer.get_current_theme().colors[SemanticToken.BACKGROUND] == "#FFFFFF"
    assert report.passed is False
    assert report.has_warnings is True
    assert preview.contrast.passed is False
    assert report.ratio("text_primary", "background") == pytest.approx(1.0)
    assert any(
        "text_primary" in warning and "background" in warning
        for warning in report.warnings
    )
    assert any(
        "text_secondary" in warning and "background" in warning
        for warning in report.warnings
    )
    assert preview.warnings == report.warnings
    assert customizer.contrast_warnings == report.warnings
    failed_pairs = {
        (check.foreground.value, check.background.value) for check in report.failures
    }
    assert ("text_primary", "background") in failed_pairs
    assert ("text_secondary", "background") in failed_pairs
    assert all(not check.passes and check.ratio < 4.5 for check in report.failures)
    assert all(check.warning for check in report.failures)
    # The theme stays editable.
    customizer.set_token("text_primary", "#000000")
    customizer.set_token("text_secondary", "#222222")
    updated = customizer.get_contrast_report()
    assert updated.ratio("text_primary", "background") == pytest.approx(21.0)
    # The fixed pairs no longer warn; other low-contrast pairs still do.
    assert not any(
        "text_primary" in warning and "background" in warning
        for warning in updated.warnings
    )
    assert not any(
        "text_secondary" in warning and "background" in warning
        for warning in updated.warnings
    )
    assert updated.passed is False
    assert any("primary" in warning and "background" in warning for warning in updated.warnings)
    # Restoring the template colours removes every warning again.
    customizer.reset_theme()
    assert customizer.get_contrast_report().passed is True
    assert customizer.get_preview_data().warnings == ()


def test_correct_contrast_does_not_produce_warnings(customizer: ThemeCustomizer) -> None:
    for theme_id in ("light", "dark", "pure-black"):
        copy = customizer.load_for_editing(theme_id)
        report = customizer.get_contrast_report()
        preview = customizer.get_preview_data()

        assert copy.colors == customizer.get_current_theme().colors
        assert report.passed is True
        assert report.failures == ()
        assert report.warnings == ()
        assert preview.warnings == ()
        assert preview.contrast.ratio("text_primary", "background") == pytest.approx(
            contrast_ratio(
                copy.colors[SemanticToken.TEXT_PRIMARY],
                copy.colors[SemanticToken.BACKGROUND],
            )
        )
    assert customizer.manager is not None
    assert check_theme_contrast(customizer.manager.get_theme("pure-black")).passed is True


def test_correct_contrast_change_does_not_warn(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")
    # Black text on a white background is correct; the untouched hover surface
    # still needs dark text, so set every text pair that changed.
    customizer.set_tokens(
        {
            "background": "#FFFFFF",
            "sidebar": "#FFFFFF",
            "surface": "#FFFFFF",
            "surface_hover": "#FFFFFF",
            "text_primary": "#000000",
            "text_secondary": "#333333",
            "button": "#000000",
            "button_text": "#FFFFFF",
            "primary": "#000000",
            "secondary": "#333333",
            "border": "#CCCCCC",
            "success": "#116611",
            "warning": "#775500",
            "error": "#991111",
        }
    )

    report = customizer.get_contrast_report()

    assert report.passed is True
    assert report.warnings == ()
    assert customizer.get_preview_data().warnings == ()
    assert report.ratio("text_primary", "background") == pytest.approx(21.0)


def test_contrast_threshold_can_be_changed(customizer: ThemeCustomizer) -> None:
    customizer.start_new_theme(template="pure-black")

    strict = customizer.get_contrast_report(threshold=7.0)
    assert strict.threshold == pytest.approx(7.0)
    assert strict.passed is True
    assert strict.warnings == ()

    very_strict = customizer.get_contrast_report(threshold=21.0)
    assert very_strict.passed is False
    assert any(
        "text_secondary" in warning and "background" in warning
        for warning in very_strict.warnings
    )
    with pytest.raises(ValueError):
        customizer.get_contrast_report(threshold=0)
    with pytest.raises(ValueError):
        customizer.get_contrast_report(threshold=True)  # type: ignore[arg-type]


# -- Built-in theme protection and independent sessions -----------------------


def test_builtin_themes_stay_unchanged_through_customizer_operations(
    customizer: ThemeCustomizer,
) -> None:
    originals = {theme.id: theme for theme in (LIGHT_THEME, DARK_THEME, PURE_BLACK_THEME)}
    original_colours = {
        theme.id: {token.value: theme.colors[token] for token in REQUIRED_TOKENS}
        for theme in originals.values()
    }

    customizer.load_for_editing("pure-black")
    customizer.set_token("background", "#FFFFFF")
    customizer.set_name("Not Pure Black")
    copy = customizer.save_theme()
    assert copy.id != "pure-black"
    assert copy.built_in is False

    customizer.load_for_editing("light")
    customizer.set_token("text_primary", "#FFFFFF")
    customizer.save_theme()
    customizer.load_for_editing("dark")
    customizer.set_token("background", "#FFFFFF")
    customizer.cancel_editing()

    customizer.duplicate_theme("pure-black")
    customizer.export_theme("dark", customizer.theme_store.themes_dir / ".." / "dark-export.json")  # type: ignore[union-attr]

    assert customizer.manager is not None
    for builtin_id, theme in originals.items():
        current = customizer.manager.get_theme(builtin_id)
        assert current is theme
        assert current.built_in is True
        assert {token.value: current.colors[token] for token in REQUIRED_TOKENS} == original_colours[builtin_id]
    assert {token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS} == PURE_BLACK_COLOURS
    for forbidden in (
        lambda: customizer.load_custom_theme("dark"),
        lambda: customizer.rename_theme("pure-black", "Renamed"),
        lambda: customizer.delete_theme("pure-black"),
        lambda: customizer.delete_theme("light"),
        lambda: customizer.delete_theme("default-dark"),
        lambda: customizer.duplicate_theme("dark", new_id="pure-black"),
        lambda: customizer.duplicate_theme("dark", new_id="default-light"),
        lambda: customizer.start_new_theme(theme_id="light"),
        lambda: customizer.import_theme(
            {**_custom_theme("fake", "Fake"), "id": "dark"}, overwrite=True
        ),
        lambda: customizer.import_theme(
            {**_custom_theme("fake", "Fake"), "built_in": True}
        ),
    ):
        with pytest.raises(ProtectedThemeError):
            forbidden()
    assert sorted(path.name for path in customizer.theme_store.themes_dir.glob("*.json")) == [  # type: ignore[union-attr]
        "light-custom.json",
        "pure-black-copy.json",
        "pure-black-custom.json",
    ]
    for builtin_id, theme in originals.items():
        assert customizer.manager.get_theme(builtin_id) is theme
        assert {token.value: theme.colors[token] for token in REQUIRED_TOKENS} == original_colours[builtin_id]


def test_multiple_editing_sessions_are_independent(themes: ThemeManager, clock: _Clock) -> None:
    first = ThemeCustomizer(themes, clock=clock)
    second = ThemeCustomizer(themes, clock=clock)

    first.start_new_theme(theme_id="red-theme", name="Red", base_color="#DC2626")
    second.start_new_theme(theme_id="green-theme", name="Green", base_color="#16A34A")
    first.set_token("primary", "#FF0000")
    first.set_name("Red One")

    assert first.theme_id == "red-theme"
    assert second.theme_id == "green-theme"
    assert second.name == "Green"
    assert second.get_token("primary") == second.get_current_theme().colors[SemanticToken.PRIMARY]
    assert second.get_token("primary") != "#FF0000"

    saved = first.save_theme()
    assert second.is_editing is True
    assert second.has_unsaved_changes is True
    assert themes.get_theme("red-theme") == saved
    with pytest.raises(UnknownThemeError):
        themes.get_theme("green-theme")
    second.save_theme()
    assert set(themes.theme_ids()) == {"light", "dark", "pure-black", "red-theme", "green-theme"}


def test_customizer_without_store_can_edit_but_not_save() -> None:
    manager = ThemeManager()
    customizer = ThemeCustomizer(manager)

    assert customizer.theme_store is None
    customizer.start_new_theme(theme_id="memory-theme", name="Memory")
    customizer.set_token("primary", "#123456")
    assert customizer.get_preview_data().colors["primary"] == "#123456"
    with pytest.raises(ThemeCustomizerError):
        customizer.save_theme()
    with pytest.raises(ThemeCustomizerError):
        customizer.duplicate_theme("dark")
    with pytest.raises(ProtectedThemeError):
        customizer.delete_theme("dark")
    with pytest.raises(ProtectedThemeError):
        customizer.delete_theme("pure-black")
    with pytest.raises(ProtectedThemeError):
        customizer.rename_theme("dark", "Renamed")
    with pytest.raises(ThemeCustomizerError):
        customizer.rename_theme("some-user-theme", "Renamed")
    with pytest.raises(ThemeCustomizerError):
        customizer.import_theme(_custom_theme())
    with pytest.raises(ThemeCustomizerError):
        customizer.load_custom_theme("ocean")
    assert customizer.list_custom_themes() == []
    assert customizer.is_editing is True
    assert customizer.has_unsaved_changes is True
    assert customizer.get_token("primary") == "#123456"


def test_customizer_errors_are_theme_errors() -> None:
    assert issubclass(ThemeCustomizerError, ThemeError)
    assert issubclass(ProtectedThemeError, ThemeError)
    assert issubclass(ThemeExistsError, ThemeError)
