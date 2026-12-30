"""Tests for colour utilities, theme definitions and the built-in themes."""

from __future__ import annotations

import re

import pytest

from app.core.errors import ThemeError
from app.themes.colors import (
    ColorError,
    hex_to_rgb,
    is_valid_hex,
    normalize_hex,
    parse_color,
    rgb_to_hex,
)
from app.themes.contrast import relative_luminance
from app.themes.defaults import (
    BUILTIN_THEME_IDS,
    DARK_THEME,
    DEFAULT_THEME_ID,
    LEGACY_THEME_ALIASES,
    LIGHT_THEME,
    PURE_BLACK_THEME,
    builtin_themes,
)
from app.themes.definition import (
    THEME_FORMAT_VERSION,
    Theme,
    ThemeCategory,
    ThemeValidationError,
    normalize_theme_id,
    validate_theme,
)
from app.themes.tokens import (
    REQUIRED_TOKENS,
    TOKEN_DESCRIPTIONS,
    TOKEN_NAMES,
    SemanticToken,
    UnknownTokenError,
    coerce_token,
)

EXPECTED_TOKENS = {
    "background",
    "sidebar",
    "surface",
    "surface_hover",
    "primary",
    "secondary",
    "button",
    "button_text",
    "border",
    "text_primary",
    "text_secondary",
    "success",
    "warning",
    "error",
}
HEX_SIX_DIGITS = re.compile(r"^#[0-9A-F]{6}$")


def _theme_data(theme_id: str = "custom-theme", **changes: object) -> dict[str, object]:
    """Return valid theme data for tests, with optional field changes."""
    data: dict[str, object] = {
        "id": theme_id,
        "name": "Custom Theme",
        "description": "A theme for tests.",
        "category": "dark",
        "colors": {token.value: "#123456" for token in REQUIRED_TOKENS},
    }
    data.update(changes)
    return data


# -- Semantic tokens ----------------------------------------------------------


def test_semantic_tokens_match_the_required_set() -> None:
    assert {token.value for token in SemanticToken} == EXPECTED_TOKENS
    assert len(REQUIRED_TOKENS) == 14
    assert {token.value for token in REQUIRED_TOKENS} == EXPECTED_TOKENS
    assert set(TOKEN_NAMES) == EXPECTED_TOKENS
    assert len(TOKEN_NAMES) == len(set(TOKEN_NAMES))


def test_every_token_has_a_description() -> None:
    assert set(TOKEN_DESCRIPTIONS) == set(REQUIRED_TOKENS)
    assert all(description for description in TOKEN_DESCRIPTIONS.values())


def test_coerce_token_accepts_names_and_members() -> None:
    assert coerce_token("background") is SemanticToken.BACKGROUND
    assert coerce_token(SemanticToken.ERROR) is SemanticToken.ERROR


@pytest.mark.parametrize("value", ["", "BACKGROUND", "danger", "text-primary", None, 3])
def test_coerce_token_rejects_unknown_tokens(value: object) -> None:
    with pytest.raises(UnknownTokenError) as caught:
        coerce_token(value)  # type: ignore[arg-type]

    assert isinstance(caught.value, ThemeError)
    assert "Unknown colour token" in str(caught.value)


# -- HEX and RGB utilities ----------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("#2563EB", "#2563EB"),
        ("#2563eb", "#2563EB"),
        ("#abc", "#AABBCC"),
        ("#000", "#000000"),
        ("#fff", "#FFFFFF"),
        (" #123456 ", "#123456"),
        ("#AbC", "#AABBCC"),
    ],
)
def test_normalize_hex(value: str, expected: str) -> None:
    assert normalize_hex(value) == expected
    assert normalize_hex(normalize_hex(value)) == expected


@pytest.mark.parametrize(
    "value",
    [
        "",
        "#",
        "#1",
        "#12",
        "#1234",
        "#12345",
        "#1234567",
        "#GGGGGG",
        "#12345G",
        "123456",
        "#12 345",
        "blue",
        None,
        123,
        ("#FFFFFF",),
    ],
)
def test_normalize_hex_rejects_invalid_values(value: object) -> None:
    with pytest.raises(ColorError):
        normalize_hex(value)  # type: ignore[arg-type]
    assert is_valid_hex(value) is False


def test_is_valid_hex_accepts_valid_values() -> None:
    assert is_valid_hex("#000000") is True
    assert is_valid_hex("#abc") is True
    assert is_valid_hex("#2563eb") is True


def test_color_error_is_a_theme_error_and_a_value_error() -> None:
    assert issubclass(ColorError, ThemeError)
    assert issubclass(ColorError, ValueError)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("#000000", (0, 0, 0)),
        ("#FFFFFF", (255, 255, 255)),
        ("#2563EB", (37, 99, 235)),
        ("#abc", (170, 187, 204)),
        ("#B3B3B3", (179, 179, 179)),
    ],
)
def test_hex_to_rgb(value: str, expected: tuple[int, int, int]) -> None:
    assert hex_to_rgb(value) == expected


def test_hex_to_rgb_rejects_invalid_hex() -> None:
    with pytest.raises(ColorError):
        hex_to_rgb("#12")


@pytest.mark.parametrize(
    ("red", "green", "blue", "expected"),
    [
        (0, 0, 0, "#000000"),
        (255, 255, 255, "#FFFFFF"),
        (37, 99, 235, "#2563EB"),
        (170, 187, 204, "#AABBCC"),
    ],
)
def test_rgb_to_hex(red: int, green: int, blue: int, expected: str) -> None:
    assert rgb_to_hex(red, green, blue) == expected


@pytest.mark.parametrize(
    "value",
    ["#000000", "#FFFFFF", "#2563EB", "#B3B3B3", "#abc", "#383838"],
)
def test_hex_rgb_roundtrip(value: str) -> None:
    red, green, blue = hex_to_rgb(value)
    assert rgb_to_hex(red, green, blue) == normalize_hex(value)


@pytest.mark.parametrize(
    ("red", "green", "blue"),
    [
        (-1, 0, 0),
        (0, -1, 0),
        (0, 0, -1),
        (256, 0, 0),
        (0, 256, 0),
        (0, 0, 256),
        (1.5, 0, 0),
        ("1", 0, 0),
        (True, 0, 0),
        (None, 0, 0),
    ],
)
def test_rgb_to_hex_rejects_invalid_channels(red: object, green: object, blue: object) -> None:
    with pytest.raises(ColorError):
        rgb_to_hex(red, green, blue)  # type: ignore[arg-type]


def test_parse_color_accepts_hex_and_rgb_sequences() -> None:
    assert parse_color("#FFFFFF") == (255, 255, 255)
    assert parse_color((1, 2, 3)) == (1, 2, 3)
    assert parse_color([1, 2, 3]) == (1, 2, 3)


@pytest.mark.parametrize(
    "value",
    ["#xyz", (1, 2), (1, 2, 3, 4), (-1, 0, 0), (0, 0, 300), (1.0, 2, 3), 5, None],
)
def test_parse_color_rejects_invalid_values(value: object) -> None:
    with pytest.raises(ColorError):
        parse_color(value)  # type: ignore[arg-type]


# -- Built-in themes ----------------------------------------------------------


def test_builtin_theme_ids_and_default() -> None:
    assert BUILTIN_THEME_IDS == ("light", "dark", "pure-black")
    assert DEFAULT_THEME_ID == "dark"
    assert set(builtin_themes()) == set(BUILTIN_THEME_IDS)
    assert [theme.id for theme in builtin_themes().values()] == list(BUILTIN_THEME_IDS)
    assert LEGACY_THEME_ALIASES == {"default-light": "light", "default-dark": "dark"}


def test_builtin_themes_function_returns_a_new_mapping() -> None:
    first = builtin_themes()
    first.clear()

    second = builtin_themes()

    assert set(second) == set(BUILTIN_THEME_IDS)


@pytest.mark.parametrize(
    "theme",
    [LIGHT_THEME, DARK_THEME, PURE_BLACK_THEME],
    ids=["light", "dark", "pure-black"],
)
def test_every_builtin_theme_is_complete_and_valid(theme: Theme) -> None:
    assert theme.built_in is True
    assert theme.format_version == THEME_FORMAT_VERSION
    assert theme.name
    assert theme.description
    assert set(theme.colors) == set(REQUIRED_TOKENS)
    assert all(HEX_SIX_DIGITS.fullmatch(colour) for colour in theme.colors.values())
    assert Theme.from_dict(theme.to_dict()) == theme


def test_light_theme_definition() -> None:
    assert LIGHT_THEME.id == "light"
    assert LIGHT_THEME.name == "Light"
    assert LIGHT_THEME.category is ThemeCategory.LIGHT
    assert LIGHT_THEME.built_in is True
    assert LIGHT_THEME.colors[SemanticToken.BACKGROUND] == "#F5F5F7"
    assert LIGHT_THEME.colors[SemanticToken.SIDEBAR] == "#FFFFFF"
    assert LIGHT_THEME.colors[SemanticToken.SURFACE] == "#FFFFFF"
    assert LIGHT_THEME.colors[SemanticToken.TEXT_PRIMARY] == "#1C1C1E"
    assert LIGHT_THEME.colors[SemanticToken.TEXT_SECONDARY] == "#59595E"
    assert LIGHT_THEME.colors[SemanticToken.BUTTON] != LIGHT_THEME.colors[SemanticToken.BUTTON_TEXT]
    # Light background with dark text, clear surface and border.
    assert relative_luminance(LIGHT_THEME.colors[SemanticToken.BACKGROUND]) > 0.8
    assert relative_luminance(LIGHT_THEME.colors[SemanticToken.TEXT_PRIMARY]) < 0.05
    assert LIGHT_THEME.colors[SemanticToken.BACKGROUND] != LIGHT_THEME.colors[SemanticToken.SURFACE]
    assert LIGHT_THEME.colors[SemanticToken.BORDER] not in {
        LIGHT_THEME.colors[SemanticToken.BACKGROUND],
        LIGHT_THEME.colors[SemanticToken.SURFACE],
    }
    assert LIGHT_THEME.colors[SemanticToken.SURFACE_HOVER] != LIGHT_THEME.colors[SemanticToken.SURFACE]
    assert LIGHT_THEME.colors[SemanticToken.PRIMARY] != LIGHT_THEME.colors[SemanticToken.SECONDARY]


def test_dark_theme_definition() -> None:
    assert DARK_THEME.id == "dark"
    assert DARK_THEME.name == "Dark"
    assert DARK_THEME.category is ThemeCategory.DARK
    assert DARK_THEME.built_in is True
    assert DARK_THEME.colors[SemanticToken.BACKGROUND] == "#121212"
    assert DARK_THEME.colors[SemanticToken.SIDEBAR] == "#1A1A1A"
    assert DARK_THEME.colors[SemanticToken.SURFACE] == "#1E1E1E"
    assert DARK_THEME.colors[SemanticToken.TEXT_PRIMARY] == "#F5F5F5"
    assert DARK_THEME.colors[SemanticToken.TEXT_SECONDARY] == "#B3B3B3"
    # Dark background with light text and distinguishable surfaces.
    assert relative_luminance(DARK_THEME.colors[SemanticToken.BACKGROUND]) < 0.05
    assert relative_luminance(DARK_THEME.colors[SemanticToken.TEXT_PRIMARY]) > 0.8
    assert len(
        {
            DARK_THEME.colors[SemanticToken.BACKGROUND],
            DARK_THEME.colors[SemanticToken.SIDEBAR],
            DARK_THEME.colors[SemanticToken.SURFACE],
            DARK_THEME.colors[SemanticToken.SURFACE_HOVER],
        }
    ) == 4
    assert DARK_THEME.colors[SemanticToken.BORDER] not in {
        DARK_THEME.colors[SemanticToken.BACKGROUND],
        DARK_THEME.colors[SemanticToken.SURFACE],
    }
    assert DARK_THEME.colors[SemanticToken.PRIMARY] != DARK_THEME.colors[SemanticToken.SECONDARY]


def test_pure_black_mode_is_a_separate_built_in_theme() -> None:
    assert PURE_BLACK_THEME.id == "pure-black"
    assert PURE_BLACK_THEME.name == "Pure Black Mode"
    assert PURE_BLACK_THEME.category is ThemeCategory.PURE_BLACK
    assert PURE_BLACK_THEME.built_in is True
    assert PURE_BLACK_THEME != DARK_THEME
    assert PURE_BLACK_THEME != LIGHT_THEME
    assert "gradient" in PURE_BLACK_THEME.description.lower()


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("background", "#000000"),
        ("sidebar", "#000000"),
        ("surface", "#000000"),
        ("text_primary", "#FFFFFF"),
        ("text_secondary", "#B3B3B3"),
        ("border", "#333333"),
    ],
)
def test_pure_black_mode_has_the_exact_required_colours(token: str, expected: str) -> None:
    assert PURE_BLACK_THEME.colors[SemanticToken(token)] == expected


def test_pure_black_mode_keeps_all_required_and_usable_tokens() -> None:
    assert set(PURE_BLACK_THEME.colors) == set(REQUIRED_TOKENS)
    # Dialogs and panels use the same black surface as cards.
    for token in (
        SemanticToken.BACKGROUND,
        SemanticToken.SIDEBAR,
        SemanticToken.SURFACE,
        SemanticToken.TEXT_PRIMARY,
        SemanticToken.TEXT_SECONDARY,
        SemanticToken.BORDER,
    ):
        assert HEX_SIX_DIGITS.fullmatch(PURE_BLACK_THEME.colors[token])
    # Hover and buttons stay distinguishable from the black surfaces.
    assert PURE_BLACK_THEME.colors[SemanticToken.SURFACE_HOVER] != PURE_BLACK_THEME.colors[SemanticToken.SURFACE]
    assert PURE_BLACK_THEME.colors[SemanticToken.BUTTON] != PURE_BLACK_THEME.colors[SemanticToken.BUTTON_TEXT]
    assert PURE_BLACK_THEME.colors[SemanticToken.BORDER] != PURE_BLACK_THEME.colors[SemanticToken.BACKGROUND]
    # No grey background surfaces other than the hover state.
    assert PURE_BLACK_THEME.colors[SemanticToken.SURFACE_HOVER] == "#1A1A1A"


def test_builtin_themes_use_the_same_definition_system() -> None:
    for theme in builtin_themes().values():
        assert isinstance(theme, Theme)
        assert validate_theme(theme) is theme
        assert validate_theme(theme.to_dict()) == theme


# -- Theme definition and validation ------------------------------------------


def test_normalize_theme_id() -> None:
    assert normalize_theme_id("pure-black") == "pure-black"
    assert normalize_theme_id(" My-Theme ") == "my-theme"
    assert normalize_theme_id("theme_2") == "theme_2"


@pytest.mark.parametrize(
    "value",
    ["", "   ", "-dark", "_dark", "my theme", "my/theme", "my.theme", "a" * 65, "../evil", None, 7],
)
def test_normalize_theme_id_rejects_invalid_values(value: object) -> None:
    with pytest.raises(ThemeValidationError):
        normalize_theme_id(value)


def test_theme_from_dict_creates_a_normalized_theme() -> None:
    data = _theme_data(colors={token.value: "#abc" for token in REQUIRED_TOKENS})

    theme = Theme.from_dict(data)

    assert theme.id == "custom-theme"
    assert theme.name == "Custom Theme"
    assert theme.description == "A theme for tests."
    assert theme.category is ThemeCategory.DARK
    assert theme.built_in is False
    assert theme.format_version == THEME_FORMAT_VERSION
    assert theme.colors[SemanticToken.BACKGROUND] == "#AABBCC"
    assert list(theme.colors) == list(REQUIRED_TOKENS)
    assert dict(theme.metadata) == {}


def test_theme_category_may_be_omitted_or_given_as_text() -> None:
    without_category = _theme_data()
    without_category.pop("category")

    assert Theme.from_dict(without_category).category is ThemeCategory.CUSTOM
    for text, expected in (
        ("light", ThemeCategory.LIGHT),
        ("dark", ThemeCategory.DARK),
        ("pure_black", ThemeCategory.PURE_BLACK),
        ("custom", ThemeCategory.CUSTOM),
        ("DARK", ThemeCategory.DARK),
    ):
        assert Theme.from_dict(_theme_data(category=text)).category is expected


def test_theme_dict_roundtrip_keeps_unknown_metadata() -> None:
    data = _theme_data(author="Test Author", palette={"base": "#123456", "steps": [1, 2, 3]})

    theme = Theme.from_dict(data)
    written = theme.to_dict()
    restored = Theme.from_dict(written)

    assert restored == theme
    assert restored.metadata["author"] == "Test Author"
    assert restored.metadata["palette"] == {"base": "#123456", "steps": [1, 2, 3]}
    assert written["author"] == "Test Author"
    assert written["palette"] == {"base": "#123456", "steps": [1, 2, 3]}
    assert written["format_version"] == THEME_FORMAT_VERSION
    assert written["category"] == "dark"
    assert written["built_in"] is False
    assert written["colors"] == {token.value: "#123456" for token in REQUIRED_TOKENS}


def test_theme_copies_input_data_and_is_read_only() -> None:
    data = _theme_data(extra={"tags": ["one"]})
    theme = Theme.from_dict(data)

    data["colors"]["background"] = "#FFFFFF"  # type: ignore[index]
    data["extra"]["tags"].append("two")  # type: ignore[index]
    data["id"] = "changed"

    assert theme.id == "custom-theme"
    assert theme.colors[SemanticToken.BACKGROUND] == "#123456"
    assert theme.metadata["extra"] == {"tags": ["one"]}
    with pytest.raises(TypeError):
        theme.colors[SemanticToken.BACKGROUND] = "#FFFFFF"  # type: ignore[index]
    with pytest.raises(TypeError):
        theme.metadata["new"] = "value"  # type: ignore[index]


def test_theme_with_colors_returns_a_new_valid_theme() -> None:
    theme = Theme.from_dict(_theme_data())

    changed = theme.with_colors(
        {SemanticToken.BACKGROUND: "#000", "text_primary": "#fff"}
    )

    assert changed is not theme
    assert changed.colors[SemanticToken.BACKGROUND] == "#000000"
    assert changed.colors[SemanticToken.TEXT_PRIMARY] == "#FFFFFF"
    assert theme.colors[SemanticToken.BACKGROUND] == "#123456"
    assert changed.id == theme.id and changed.name == theme.name
    with pytest.raises(ThemeValidationError):
        theme.with_colors({"background": "not-a-colour"})
    with pytest.raises(ThemeValidationError):
        theme.with_colors({"unknown": "#000000"})
    with pytest.raises(ThemeValidationError):
        theme.with_colors(["background", "#000000"])  # type: ignore[arg-type]


@pytest.mark.parametrize("missing_field", ["id", "name", "colors"])
def test_theme_data_without_a_required_field_is_rejected(missing_field: str) -> None:
    data = _theme_data()
    del data[missing_field]

    with pytest.raises(ThemeValidationError, match=missing_field):
        Theme.from_dict(data)


@pytest.mark.parametrize("data", [[], "theme", 5, None])
def test_theme_data_that_is_not_a_mapping_is_rejected(data: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(data)  # type: ignore[arg-type]


def test_theme_with_missing_token_is_rejected_with_a_clear_message() -> None:
    colors = {token.value: "#123456" for token in REQUIRED_TOKENS}
    del colors["border"]
    del colors["error"]

    with pytest.raises(ThemeValidationError) as caught:
        Theme.from_dict(_theme_data(colors=colors))

    message = str(caught.value)
    assert "missing required colour tokens" in message
    assert "border" in message
    assert "error" in message
    assert caught.value.details is None


def test_theme_with_unknown_token_is_rejected() -> None:
    colors = {token.value: "#123456" for token in REQUIRED_TOKENS}
    colors["danger"] = "#FF0000"

    with pytest.raises(ThemeValidationError) as caught:
        Theme.from_dict(_theme_data(colors=colors))

    assert "unknown colour token" in str(caught.value)
    assert "danger" in str(caught.value)


@pytest.mark.parametrize(
    "bad_colour",
    ["#12G456", "123456", "#12345", "blue", "", 123, None, "#FFFFFFFF"],
)
def test_theme_with_invalid_colour_is_rejected(bad_colour: object) -> None:
    colors = {token.value: "#123456" for token in REQUIRED_TOKENS}
    colors["background"] = bad_colour  # type: ignore[assignment]

    with pytest.raises(ThemeValidationError) as caught:
        Theme.from_dict(_theme_data(colors=colors))

    message = str(caught.value)
    assert "invalid colour for 'background'" in message
    assert "HEX" in message
    assert isinstance(caught.value, ThemeError)


@pytest.mark.parametrize("colors", [["#123456"], "colours", None, 5])
def test_theme_with_non_mapping_colours_is_rejected(colors: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(_theme_data(colors=colors))


@pytest.mark.parametrize("bad_name", ["", "   ", None, 5, "x" * 81])
def test_theme_with_invalid_name_is_rejected(bad_name: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(_theme_data(name=bad_name))


@pytest.mark.parametrize("bad_description", [None, 5, "x" * 501])
def test_theme_with_invalid_description_is_rejected(bad_description: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(_theme_data(description=bad_description))


@pytest.mark.parametrize("bad_id", ["", "../evil", "has space", "UPPER CASE", 5, "a" * 65])
def test_theme_with_invalid_id_is_rejected(bad_id: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(_theme_data(id=bad_id))


def test_theme_id_is_normalized_to_lower_case() -> None:
    assert Theme.from_dict(_theme_data(id="My-Theme")).id == "my-theme"


@pytest.mark.parametrize("bad_category", ["neon", "", 5, None])
def test_theme_with_invalid_category_is_rejected(bad_category: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(_theme_data(category=bad_category))


@pytest.mark.parametrize("bad_flag", ["yes", 1, None])
def test_theme_with_invalid_built_in_flag_is_rejected(bad_flag: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(_theme_data(built_in=bad_flag))


@pytest.mark.parametrize("bad_version", [0, -1, THEME_FORMAT_VERSION + 1, "1", True, None])
def test_theme_with_invalid_format_version_is_rejected(bad_version: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme.from_dict(_theme_data(format_version=bad_version))


@pytest.mark.parametrize("bad_metadata", [["not", "a", "mapping"], "text", 5, {1: "value"}])
def test_theme_with_invalid_metadata_is_rejected(bad_metadata: object) -> None:
    with pytest.raises(ThemeValidationError):
        Theme(
            id="meta-theme",
            name="Meta",
            colors={token.value: "#123456" for token in REQUIRED_TOKENS},
            metadata=bad_metadata,  # type: ignore[arg-type]
        )


def test_validate_theme_accepts_a_theme_or_a_mapping() -> None:
    theme = Theme.from_dict(_theme_data())

    assert validate_theme(theme) is theme
    assert validate_theme(_theme_data()) == theme


@pytest.mark.parametrize("data", [None, 5, "theme", ["id"]])
def test_validate_theme_rejects_other_values(data: object) -> None:
    with pytest.raises(ThemeValidationError):
        validate_theme(data)  # type: ignore[arg-type]
