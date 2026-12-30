"""The built-in themes of MediaHub.

There are three built-in themes:

* ``light`` - light background, dark text, blue accent.
* ``dark`` - dark grey background, light text, blue accent.
* ``pure-black`` - Pure Black Mode with exact black backgrounds, white main
  text, grey secondary text and grey borders.

Built-in themes use the same :class:`~app.themes.definition.Theme` object as
user themes.  The legacy names ``default-light`` and ``default-dark`` from
earlier settings files are accepted as aliases.
"""

from __future__ import annotations

from collections.abc import Mapping
from types import MappingProxyType

from app.themes.definition import Theme, ThemeCategory
from app.themes.tokens import SemanticToken

DEFAULT_THEME_ID = "dark"
"""Theme that is used when no valid theme is selected."""

BUILTIN_THEME_IDS: tuple[str, ...] = ("light", "dark", "pure-black")
"""Identifiers of the built-in themes, in display order."""

LEGACY_THEME_ALIASES: Mapping[str, str] = MappingProxyType(
    {
        "default-light": "light",
        "default-dark": "dark",
    }
)
"""Old theme names that are still accepted when a theme is selected."""


LIGHT_THEME = Theme(
    id="light",
    name="Light",
    description="Light background with dark text, clear borders and blue accents.",
    category=ThemeCategory.LIGHT,
    built_in=True,
    colors={
        SemanticToken.BACKGROUND: "#F5F5F7",
        SemanticToken.SIDEBAR: "#FFFFFF",
        SemanticToken.SURFACE: "#FFFFFF",
        SemanticToken.SURFACE_HOVER: "#E8E8ED",
        SemanticToken.PRIMARY: "#2563EB",
        SemanticToken.SECONDARY: "#7C3AED",
        SemanticToken.BUTTON: "#2563EB",
        SemanticToken.BUTTON_TEXT: "#FFFFFF",
        SemanticToken.BORDER: "#D1D1D6",
        SemanticToken.TEXT_PRIMARY: "#1C1C1E",
        SemanticToken.TEXT_SECONDARY: "#59595E",
        SemanticToken.SUCCESS: "#1A7F37",
        SemanticToken.WARNING: "#8A5A00",
        SemanticToken.ERROR: "#CF222E",
    },
)
"""Light built-in theme."""


DARK_THEME = Theme(
    id="dark",
    name="Dark",
    description="Dark grey background with light text, visible surfaces and blue accents.",
    category=ThemeCategory.DARK,
    built_in=True,
    colors={
        SemanticToken.BACKGROUND: "#121212",
        SemanticToken.SIDEBAR: "#1A1A1A",
        SemanticToken.SURFACE: "#1E1E1E",
        SemanticToken.SURFACE_HOVER: "#2A2A2A",
        SemanticToken.PRIMARY: "#60A5FA",
        SemanticToken.SECONDARY: "#A78BFA",
        SemanticToken.BUTTON: "#2563EB",
        SemanticToken.BUTTON_TEXT: "#FFFFFF",
        SemanticToken.BORDER: "#3A3A3A",
        SemanticToken.TEXT_PRIMARY: "#F5F5F5",
        SemanticToken.TEXT_SECONDARY: "#B3B3B3",
        SemanticToken.SUCCESS: "#4ADE80",
        SemanticToken.WARNING: "#FBBF24",
        SemanticToken.ERROR: "#F87171",
    },
)
"""Dark built-in theme."""


PURE_BLACK_THEME = Theme(
    id="pure-black",
    name="Pure Black Mode",
    description=(
        "Minimal black theme: black backgrounds and surfaces, white main text, "
        "grey secondary text and grey borders. No gradients or colour decoration."
    ),
    category=ThemeCategory.PURE_BLACK,
    built_in=True,
    colors={
        # Exact required Pure Black Mode colours.
        SemanticToken.BACKGROUND: "#000000",
        SemanticToken.SIDEBAR: "#000000",
        SemanticToken.SURFACE: "#000000",
        SemanticToken.TEXT_PRIMARY: "#FFFFFF",
        SemanticToken.TEXT_SECONDARY: "#B3B3B3",
        SemanticToken.BORDER: "#333333",
        # Controls stay visible and usable with a small monochrome hover state
        # and black text on white buttons.
        SemanticToken.SURFACE_HOVER: "#1A1A1A",
        SemanticToken.PRIMARY: "#FFFFFF",
        SemanticToken.SECONDARY: "#B3B3B3",
        SemanticToken.BUTTON: "#FFFFFF",
        SemanticToken.BUTTON_TEXT: "#000000",
        # Functional status colours, used only for state messages.
        SemanticToken.SUCCESS: "#4ADE80",
        SemanticToken.WARNING: "#FBBF24",
        SemanticToken.ERROR: "#F87171",
    },
)
"""Pure Black Mode built-in theme."""


_BUILTIN_THEMES: tuple[Theme, ...] = (LIGHT_THEME, DARK_THEME, PURE_BLACK_THEME)


def builtin_themes() -> dict[str, Theme]:
    """Return a new mapping of built-in theme identifiers to themes."""
    return {theme.id: theme for theme in _BUILTIN_THEMES}


def is_reserved_theme_id(theme_id: object) -> bool:
    """Return ``True`` when ``theme_id`` is a built-in identifier or a legacy alias.

    Reserved identifiers belong to the bundled themes.  They cannot be used
    for custom themes and can never be overwritten, renamed or deleted.
    The check is case-insensitive and ignores spaces around the text.
    """
    if not isinstance(theme_id, str):
        return False
    candidate = theme_id.strip().lower()
    return candidate in BUILTIN_THEME_IDS or candidate in LEGACY_THEME_ALIASES
