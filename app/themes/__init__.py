"""Theme engine for MediaHub.

The theme package is the only place that defines colours.  All application
pages read colours from the :class:`ThemeManager` through semantic tokens
such as ``background`` or ``text_primary``.  No page uses its own HEX values.

Structure:

* :mod:`app.themes.tokens` - the semantic colour tokens.
* :mod:`app.themes.colors` - HEX and RGB validation and conversion.
* :mod:`app.themes.definition` - the immutable :class:`Theme` object.
* :mod:`app.themes.contrast` - WCAG luminance, contrast ratio and warnings.
* :mod:`app.themes.defaults` - the built-in Light, Dark and Pure Black themes.
* :mod:`app.themes.storage` - read-only loading of user theme files.
* :mod:`app.themes.manager` - :class:`ThemeManager`: loading, selection and
  colour lookup.

Version 1.0-C implements the engine and the built-in themes.  The colour
palette generator and the theme customizer logic arrive in Version 1.0-D.
This package does not depend on PySide6 or on a graphical display.
"""

from __future__ import annotations

from app.themes.colors import (
    RGB,
    ColorError,
    ColorInput,
    hex_to_rgb,
    is_valid_hex,
    normalize_hex,
    parse_color,
    rgb_to_hex,
)
from app.themes.contrast import (
    WCAG_AA_LARGE_TEXT,
    WCAG_AA_NORMAL_TEXT,
    WCAG_AAA_NORMAL_TEXT,
    TEXT_CONTRAST_PAIRS,
    ContrastCheck,
    ContrastReport,
    check_theme_contrast,
    contrast_ratio,
    relative_luminance,
    theme_contrast_warnings,
)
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
from app.themes.manager import ThemeManager, UnknownThemeError
from app.themes.storage import ThemeLoadResult, ThemeStore
from app.themes.tokens import (
    REQUIRED_TOKENS,
    TOKEN_DESCRIPTIONS,
    TOKEN_NAMES,
    SemanticToken,
    UnknownTokenError,
    coerce_token,
)

__all__ = [
    "BUILTIN_THEME_IDS",
    "DARK_THEME",
    "DEFAULT_THEME_ID",
    "LEGACY_THEME_ALIASES",
    "LIGHT_THEME",
    "PURE_BLACK_THEME",
    "REQUIRED_TOKENS",
    "RGB",
    "THEME_FORMAT_VERSION",
    "TOKEN_DESCRIPTIONS",
    "TOKEN_NAMES",
    "TEXT_CONTRAST_PAIRS",
    "WCAG_AA_LARGE_TEXT",
    "WCAG_AA_NORMAL_TEXT",
    "WCAG_AAA_NORMAL_TEXT",
    "ColorError",
    "ColorInput",
    "ContrastCheck",
    "ContrastReport",
    "SemanticToken",
    "Theme",
    "ThemeCategory",
    "ThemeLoadResult",
    "ThemeManager",
    "ThemeStore",
    "ThemeValidationError",
    "UnknownThemeError",
    "UnknownTokenError",
    "builtin_themes",
    "check_theme_contrast",
    "coerce_token",
    "contrast_ratio",
    "hex_to_rgb",
    "is_valid_hex",
    "normalize_hex",
    "normalize_theme_id",
    "parse_color",
    "relative_luminance",
    "rgb_to_hex",
    "theme_contrast_warnings",
    "validate_theme",
]
