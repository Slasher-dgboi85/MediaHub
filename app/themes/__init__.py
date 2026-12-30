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
* :mod:`app.themes.storage` - reading and writing user theme files.
* :mod:`app.themes.manager` - :class:`ThemeManager`: loading, selection and
  colour lookup.
* :mod:`app.themes.palette_generator` - monochromatic palette generation.
* :mod:`app.themes.customizer` - :class:`ThemeCustomizer`: editing sessions,
  preview data, contrast reports, saving, renaming, duplicating, deleting,
  importing and exporting custom themes.

Version 1.0-C added the engine and the built-in themes.  Version 1.0-D adds
the palette generator and the theme customizer backend.  This package does
not depend on PySide6 or on a graphical display.
"""

from __future__ import annotations

from app.themes.colors import (
    RGB,
    ColorError,
    ColorInput,
    hex_to_rgb,
    is_valid_hex,
    normalize_color,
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
from app.themes.customizer import (
    DEFAULT_BASE_COLOR,
    DEFAULT_NEW_THEME_ID,
    DEFAULT_NEW_THEME_NAME,
    METADATA_CREATED_AT,
    METADATA_MODIFIED_AT,
    METADATA_TEMPLATE_ID,
    ThemeCustomizer,
    ThemeCustomizerError,
    ThemePreview,
    suggest_semantic_colors,
)
from app.themes.defaults import (
    BUILTIN_THEME_IDS,
    DARK_THEME,
    DEFAULT_THEME_ID,
    LEGACY_THEME_ALIASES,
    LIGHT_THEME,
    PURE_BLACK_THEME,
    builtin_themes,
    is_reserved_theme_id,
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
from app.themes.palette_generator import (
    DEFAULT_BRIGHTNESS,
    DEFAULT_MAX_LIGHTNESS,
    DEFAULT_MIN_LIGHTNESS,
    DEFAULT_SATURATION,
    DEFAULT_SHADE_COUNT,
    MAX_SATURATION_FACTOR,
    MAX_SHADE_COUNT,
    MIN_SATURATION_FACTOR,
    MIN_SHADE_COUNT,
    Palette,
    PaletteError,
    adjust_brightness,
    adjust_saturation,
    color_to_hsl,
    generate_palette,
    generate_shades,
    get_palette_preview_data,
    hsl_to_hex,
)
from app.themes.storage import (
    ProtectedThemeError,
    ThemeExistsError,
    ThemeLoadResult,
    ThemeNotFoundError,
    ThemeStorageError,
    ThemeStore,
)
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
    "DEFAULT_BASE_COLOR",
    "DEFAULT_BRIGHTNESS",
    "DEFAULT_MAX_LIGHTNESS",
    "DEFAULT_MIN_LIGHTNESS",
    "DEFAULT_NEW_THEME_ID",
    "DEFAULT_NEW_THEME_NAME",
    "DEFAULT_SATURATION",
    "DEFAULT_SHADE_COUNT",
    "DEFAULT_THEME_ID",
    "LEGACY_THEME_ALIASES",
    "LIGHT_THEME",
    "MAX_SATURATION_FACTOR",
    "MAX_SHADE_COUNT",
    "METADATA_CREATED_AT",
    "METADATA_MODIFIED_AT",
    "METADATA_TEMPLATE_ID",
    "MIN_SATURATION_FACTOR",
    "MIN_SHADE_COUNT",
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
    "Palette",
    "PaletteError",
    "ProtectedThemeError",
    "SemanticToken",
    "Theme",
    "ThemeCategory",
    "ThemeCustomizer",
    "ThemeCustomizerError",
    "ThemeExistsError",
    "ThemeLoadResult",
    "ThemeManager",
    "ThemeNotFoundError",
    "ThemePreview",
    "ThemeStorageError",
    "ThemeStore",
    "ThemeValidationError",
    "UnknownThemeError",
    "UnknownTokenError",
    "adjust_brightness",
    "adjust_saturation",
    "builtin_themes",
    "check_theme_contrast",
    "coerce_token",
    "color_to_hsl",
    "contrast_ratio",
    "generate_palette",
    "generate_shades",
    "get_palette_preview_data",
    "hex_to_rgb",
    "hsl_to_hex",
    "is_reserved_theme_id",
    "is_valid_hex",
    "normalize_color",
    "normalize_hex",
    "normalize_theme_id",
    "parse_color",
    "relative_luminance",
    "rgb_to_hex",
    "suggest_semantic_colors",
    "theme_contrast_warnings",
    "validate_theme",
]
