"""Theme customizer backend for MediaHub.

The :class:`ThemeCustomizer` holds one editing session.  It lets a future
PySide6 Theme Customizer page create a custom theme, load a copy of a theme,
set a base colour, generate a monochromatic palette, edit single colours or
RGB channels, preview the unsaved result, check WCAG contrast, and save the
theme as a JSON file in the user theme folder.

Design rules
------------
* One ``ThemeCustomizer`` object is one editing session.  Create several
  objects to edit several themes side by side; they share only the
  :class:`~app.themes.manager.ThemeManager` and the
  :class:`~app.themes.storage.ThemeStore`.
* Unsaved edits live only in the customizer.  ``ThemeManager`` and the theme
  folder do not change until :meth:`ThemeCustomizer.save_theme` is called.
* Built-in themes (Light, Dark and Pure Black Mode) are read-only.  Loading a
  built-in theme for editing starts a custom copy with a new identifier.  The
  original object, its identifier and its colours never change.
* A theme can be reset to the state in which the editing session started
  (its template).  A single colour can be reset on its own.
* Low contrast never blocks editing.  Contrast is reported on every read of
  the preview or of :meth:`ThemeCustomizer.get_contrast_report` and warnings
  name the affected tokens; colours are never changed without the user.
* Started themes, duplicates, imports and exports use the store, which writes
  atomically and protects existing files.

Example::

    customizer = ThemeCustomizer(themes)          # themes = loaded ThemeManager
    customizer.start_new_theme(theme_id="ocean", name="Ocean")
    customizer.set_base_color("#1D4ED8")
    palette = customizer.generate_palette()
    customizer.apply_palette(palette, appearance="dark")
    preview = customizer.get_preview_data()       # all 14 tokens, no saving
    warnings = customizer.get_contrast_report().warnings
    saved = customizer.save_theme()               # written to themes/ocean.json
"""

from __future__ import annotations

import copy
import json
import logging
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Any

from app.core.errors import ThemeError
from app.themes.colors import (
    ColorError,
    ColorInput,
    RGB,
    hex_to_rgb,
    normalize_color,
    normalize_hex,
    rgb_to_hex,
)
from app.themes.contrast import (
    WCAG_AA_NORMAL_TEXT,
    ContrastReport,
    check_theme_contrast,
)
from app.themes.defaults import (
    LEGACY_THEME_ALIASES,
    builtin_themes,
    is_reserved_theme_id,
)
from app.themes.definition import (
    Theme,
    ThemeCategory,
    ThemeValidationError,
    normalize_theme_id,
)
from app.themes.manager import ThemeManager, UnknownThemeError
from app.themes.palette_generator import (
    DEFAULT_BRIGHTNESS,
    DEFAULT_MAX_LIGHTNESS,
    DEFAULT_MIN_LIGHTNESS,
    DEFAULT_SATURATION,
    DEFAULT_SHADE_COUNT,
    Palette,
    PaletteError,
    color_to_hsl,
)
from app.themes.palette_generator import generate_palette as _generate_palette
from app.themes.storage import (
    ProtectedThemeError,
    ThemeExistsError,
    ThemeNotFoundError,
    ThemeStorageError,
    ThemeStore,
)
from app.themes.tokens import REQUIRED_TOKENS, SemanticToken, coerce_token

logger = logging.getLogger(__name__)

DEFAULT_BASE_COLOR = "#1D4ED8"
"""Base colour used by :meth:`ThemeCustomizer.start_new_theme` when none is given."""

DEFAULT_NEW_THEME_ID = "custom-theme"
"""Identifier prefix for a new custom theme."""

DEFAULT_NEW_THEME_NAME = "New Theme"
"""Default display name of a new custom theme."""

METADATA_CREATED_AT = "created_at"
"""Metadata key with the ISO 8601 UTC creation time of a custom theme."""

METADATA_MODIFIED_AT = "modified_at"
"""Metadata key with the ISO 8601 UTC time of the last save."""

METADATA_TEMPLATE_ID = "template_id"
"""Metadata key with the identifier of the theme a custom theme is based on."""

_MANAGED_METADATA_KEYS: frozenset[str] = frozenset(
    {METADATA_CREATED_AT, METADATA_MODIFIED_AT, METADATA_TEMPLATE_ID}
)
_MAX_NAME_LENGTH = 80
_SHADE_FRACTIONS_DARK: dict[SemanticToken, float] = {
    SemanticToken.BACKGROUND: 0.0,
    SemanticToken.SIDEBAR: 0.125,
    SemanticToken.SURFACE: 0.25,
    SemanticToken.SURFACE_HOVER: 0.375,
    SemanticToken.BORDER: 0.5,
    SemanticToken.PRIMARY: 0.75,
    SemanticToken.SECONDARY: 0.875,
    SemanticToken.BUTTON: 0.75,
    SemanticToken.BUTTON_TEXT: 0.0,
    SemanticToken.TEXT_PRIMARY: 1.0,
    SemanticToken.TEXT_SECONDARY: 0.875,
    SemanticToken.SUCCESS: 0.875,
    SemanticToken.WARNING: 0.875,
    SemanticToken.ERROR: 0.75,
}
_SHADE_FRACTIONS_LIGHT: dict[SemanticToken, float] = {
    SemanticToken.BACKGROUND: 0.875,
    SemanticToken.SIDEBAR: 0.9375,
    SemanticToken.SURFACE: 1.0,
    SemanticToken.SURFACE_HOVER: 0.75,
    SemanticToken.BORDER: 0.5,
    SemanticToken.PRIMARY: 0.25,
    SemanticToken.SECONDARY: 0.375,
    SemanticToken.BUTTON: 0.25,
    SemanticToken.BUTTON_TEXT: 1.0,
    SemanticToken.TEXT_PRIMARY: 0.0,
    SemanticToken.TEXT_SECONDARY: 0.125,
    SemanticToken.SUCCESS: 0.25,
    SemanticToken.WARNING: 0.375,
    SemanticToken.ERROR: 0.25,
}


_UNSET: Any = object()


class ThemeCustomizerError(ThemeError):
    """The customizer cannot do this operation in the current state."""


def _utc_now() -> datetime:
    """Return the current time in UTC."""
    return datetime.now(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    """Return a datetime as ISO 8601 UTC text without fractional seconds."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def _extra_metadata(metadata: Mapping[str, Any]) -> dict[str, Any]:
    """Return a deep copy of metadata without the keys that the customizer manages."""
    return {
        key: copy.deepcopy(value)
        for key, value in metadata.items()
        if key not in _MANAGED_METADATA_KEYS
    }


def _metadata_text(metadata: Mapping[str, Any], key: str) -> str | None:
    """Return a text metadata value when it is a non-empty string, else ``None``."""
    value = metadata.get(key)
    if isinstance(value, str) and value.strip():
        return value
    return None


def _derived_name(source_name: str, suffix: str) -> str:
    """Build a derived theme name like ``"Dark Copy"`` without exceeding the limit."""
    full = f"{source_name}{suffix}"
    if len(full) <= _MAX_NAME_LENGTH:
        return full
    keep = max(1, _MAX_NAME_LENGTH - len(suffix))
    return source_name[:keep].rstrip() + suffix


def _shade_at_fraction(shades: tuple[str, ...], fraction: float) -> str:
    """Return the shade nearest to a fraction from 0.0 (darkest) to 1.0 (lightest)."""
    if len(shades) == 1:
        return shades[0]
    index = int(fraction * (len(shades) - 1) + 0.5)
    return shades[index]


def suggest_semantic_colors(palette: Palette, *, appearance: str = "auto") -> dict[str, str]:
    """Map the shades of a monochromatic palette to the 14 semantic tokens.

    ``appearance`` is ``"dark"``, ``"light"`` or ``"auto"``.  With ``"auto"``
    the appearance is dark when the base colour has a lightness below 0.5 and
    light otherwise.  The mapping uses fixed shade positions, so any shade
    count works and the result is predictable.

    Returns a new dictionary with token names as keys in the stable token
    order and ``#RRGGBB`` colours as values.

    Raises
    ------
    ThemeValidationError
        When ``palette`` is not a :class:`Palette`.
    PaletteError
        When ``appearance`` is not one of the three values.
    """
    if not isinstance(palette, Palette):
        raise ThemeValidationError(
            "A palette must be a Palette object from the palette generator.",
            details=f"got {type(palette).__name__}",
        )
    if not isinstance(appearance, str) or appearance not in {"auto", "dark", "light"}:
        raise PaletteError(
            "The appearance must be 'auto', 'dark' or 'light'.",
            details=f"got {appearance!r}",
        )
    if appearance == "auto":
        _, _, base_lightness = color_to_hsl(palette.base_color)
        appearance = "dark" if base_lightness < 0.5 else "light"
    fractions = _SHADE_FRACTIONS_DARK if appearance == "dark" else _SHADE_FRACTIONS_LIGHT
    shades = palette.shades
    return {
        token.value: _shade_at_fraction(shades, fractions[token]) for token in REQUIRED_TOKENS
    }


def _coerce_channel(channel: str | int) -> int:
    """Return the position 0, 1 or 2 of an RGB channel."""
    if isinstance(channel, str):
        names = {"red": 0, "green": 1, "blue": 2}
        key = channel.strip().lower()
        if key in names:
            return names[key]
    elif isinstance(channel, int) and not isinstance(channel, bool) and channel in (0, 1, 2):
        return channel
    raise ColorError(
        "An RGB channel must be 'red', 'green', 'blue' or 0, 1, 2.",
        details=f"got {channel!r}",
    )


@dataclass(frozen=True)
class ThemePreview:
    """Read-only preview data for the theme that is being edited.

    A new preview is built on every call, so it always shows the current
    unsaved state.  The colour mappings are read-only; :meth:`to_dict`
    returns plain data for tests, logs or a graphical component.
    """

    theme_id: str
    name: str
    description: str
    colors: Mapping[str, str]
    rgb: Mapping[str, RGB]
    regions: Mapping[str, str]
    contrast: ContrastReport
    warnings: tuple[str, ...]
    has_unsaved_changes: bool
    is_new: bool
    base_color: str | None = None
    palette: Palette | None = None
    template_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the preview as plain JSON-compatible data."""
        return {
            "theme_id": self.theme_id,
            "name": self.name,
            "description": self.description,
            "colors": dict(self.colors),
            "rgb": {token: list(value) for token, value in self.rgb.items()},
            "regions": dict(self.regions),
            "contrast": {
                "passed": self.contrast.passed,
                "has_warnings": self.contrast.has_warnings,
                "threshold": self.contrast.threshold,
                "checks": [
                    {
                        "foreground": check.foreground.value,
                        "background": check.background.value,
                        "ratio": check.ratio,
                        "passes": check.passes,
                        "warning": check.warning,
                    }
                    for check in self.contrast.checks
                ],
                "warnings": list(self.warnings),
            },
            "has_unsaved_changes": self.has_unsaved_changes,
            "is_new": self.is_new,
            "base_color": self.base_color,
            "template_id": self.template_id,
            "palette": list(self.palette.shades) if self.palette is not None else None,
        }


class ThemeCustomizer:
    """One editing session for custom themes.

    Parameters
    ----------
    manager:
        Optional :class:`~app.themes.manager.ThemeManager`.  When it is given,
        themes are looked up through the manager and the manager is updated
        after a save, rename, duplicate, import or delete.
    theme_store:
        Optional :class:`~app.themes.storage.ThemeStore` for theme files.
        When it is not given, the manager's store is used.  Without a manager
        and without a store, themes can be edited in memory but cannot be
        saved.
    clock:
        Optional function that returns the current :class:`datetime` for the
        ``created_at`` and ``modified_at`` metadata.  Tests inject a fixed
        clock here; the default is the current UTC time.
    """

    def __init__(
        self,
        manager: ThemeManager | None = None,
        *,
        theme_store: ThemeStore | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._manager = manager
        if theme_store is None and manager is not None:
            theme_store = manager.theme_store
        self._store = theme_store
        self._clock = clock if clock is not None else _utc_now
        self._clear_session()

    # -- Properties -------------------------------------------------------

    @property
    def manager(self) -> ThemeManager | None:
        """The theme manager in use, when one was given."""
        return self._manager

    @property
    def theme_store(self) -> ThemeStore | None:
        """The store for user theme files, when one is in use."""
        return self._store

    @property
    def is_editing(self) -> bool:
        """``True`` while an editing session is open."""
        return self._editing

    @property
    def theme_id(self) -> str:
        """Identifier of the theme in the current session."""
        self._require_editing()
        return self._theme_id

    @property
    def name(self) -> str:
        """Display name of the theme in the current session."""
        self._require_editing()
        return self._name

    @property
    def description(self) -> str:
        """Description of the theme in the current session."""
        self._require_editing()
        return self._description

    @property
    def template_id(self) -> str | None:
        """Identifier of the template theme, when the theme is based on one."""
        self._require_editing()
        return self._template_id

    @property
    def base_color(self) -> str | None:
        """The selected base colour as ``#RRGGBB``, or ``None``."""
        self._require_editing()
        return self._base_color

    @property
    def palette(self) -> Palette | None:
        """The most recently generated palette, or ``None``."""
        self._require_editing()
        return self._palette

    @property
    def has_unsaved_changes(self) -> bool:
        """``True`` when the session differs from the saved theme (or is new)."""
        if not self._editing:
            return False
        if self._original is None:
            return True
        return self._build_theme() != self._original

    @property
    def contrast_warnings(self) -> tuple[str, ...]:
        """Contrast warnings for the current unsaved colours."""
        return self.get_contrast_report().warnings

    # -- Starting and loading sessions ------------------------------------

    def start_new_theme(
        self,
        *,
        theme_id: str | None = None,
        name: str | None = None,
        description: str | None = None,
        template: Theme | str | None = None,
        base_color: ColorInput | None = None,
    ) -> Theme:
        """Start editing a new, unsaved custom theme.

        With ``template`` the colours, description and default name come from
        that theme (a :class:`Theme`, a built-in identifier, a legacy alias or
        a custom theme identifier).  Without a template, a monochromatic
        palette is generated from ``base_color`` (or
        :data:`DEFAULT_BASE_COLOR`) and mapped to the 14 tokens.

        ``theme_id`` is checked before the session starts: built-in
        identifiers are refused and an existing identifier is refused.  When
        it is not given, an unused identifier such as ``custom-theme`` or
        ``dark-custom`` is chosen.  The editing session is replaced; unsaved
        work in the previous session is discarded.

        Raises
        ------
        ProtectedThemeError
            When the identifier is reserved for a built-in theme.
        ThemeExistsError
            When the identifier already exists.
        UnknownThemeError
            When a template theme is not available.
        ColorError
            When ``base_color`` is not a valid colour.
        ThemeValidationError
            When the identifier, name, description or template is not valid.
        PaletteError
            When the default palette cannot be generated.
        """
        now = self._timestamp()
        template_theme: Theme | None = None
        template_id: str | None = None
        if template is not None:
            if isinstance(template, Theme):
                template_theme = template
            elif isinstance(template, str):
                template_theme = self._resolve_theme(template)
            else:
                raise ThemeValidationError(
                    "A theme template must be a Theme or a theme id.",
                    details=f"got {type(template).__name__}",
                )
            template_id = template_theme.id

        if theme_id is not None:
            normalized_id = normalize_theme_id(theme_id)
            if is_reserved_theme_id(normalized_id):
                raise ProtectedThemeError(
                    f"Theme id '{normalized_id}' is reserved for a built-in theme.",
                    details="choose a different id for a custom theme",
                )
            if self._is_id_taken(normalized_id):
                raise ThemeExistsError(
                    f"Theme '{normalized_id}' already exists.",
                    details="choose a different id or edit the existing theme",
                )
        else:
            base_id = f"{template_theme.id}-custom" if template_theme is not None else DEFAULT_NEW_THEME_ID
            normalized_id = self._unique_theme_id(base_id)

        palette: Palette | None = None
        normalized_base: str | None = None
        if template_theme is not None:
            colours = {token: template_theme.colors[token] for token in REQUIRED_TOKENS}
            theme_name = (
                _derived_name(template_theme.name, " Custom") if name is None else name
            )
            theme_description = template_theme.description if description is None else description
        else:
            selected_base: ColorInput = DEFAULT_BASE_COLOR if base_color is None else base_color
            normalized_base = normalize_color(selected_base)
            palette = _generate_palette(normalized_base)
            suggested = suggest_semantic_colors(palette, appearance="auto")
            colours = {SemanticToken(token): colour for token, colour in suggested.items()}
            theme_name = DEFAULT_NEW_THEME_NAME if name is None else name
            theme_description = "" if description is None else description

        candidate = Theme(
            id=normalized_id,
            name=theme_name,
            description=theme_description,
            category=ThemeCategory.CUSTOM,
            colors=colours,
            built_in=False,
        )

        self._editing = True
        self._theme_id = candidate.id
        self._name = candidate.name
        self._description = candidate.description
        self._colors = {token: candidate.colors[token] for token in REQUIRED_TOKENS}
        self._category = ThemeCategory.CUSTOM
        self._metadata = {}
        self._created_at = now
        self._modified_at = now
        self._template_id = template_id
        self._template_base_color = normalized_base
        self._template_palette = palette
        self._base_color = normalized_base
        self._palette = palette
        self._is_new = True
        self._original = None
        snapshot = self._build_theme()
        self._template = snapshot
        logger.info("Started new custom theme %s (%s)", snapshot.name, snapshot.id)
        return snapshot

    def load_for_editing(self, theme_id: str) -> Theme:
        """Load a theme into the editing session.

        A built-in theme is never edited in place.  The session starts a new
        custom copy with an unused identifier such as ``pure-black-custom``,
        ``built_in=False``, the metadata ``template_id`` of the original and
        the colours of the original.  The original built-in theme stays
        unchanged.

        A custom theme is edited in place: the session keeps its identifier,
        its metadata (including unknown fields) and its timestamps.  Nothing
        is written until :meth:`save_theme` is called.

        The editing session is replaced; unsaved work in the previous session
        is discarded.

        Raises
        ------
        UnknownThemeError
            When no theme with that identifier is available.
        ThemeValidationError
            When the identifier is not valid.
        """
        source = self._resolve_theme(theme_id)
        now = self._timestamp()

        if source.built_in or is_reserved_theme_id(source.id):
            copy_id = self._unique_theme_id(f"{source.id}-custom")
            candidate = Theme(
                id=copy_id,
                name=_derived_name(source.name, " Custom"),
                description=source.description,
                category=ThemeCategory.CUSTOM,
                colors={token: source.colors[token] for token in REQUIRED_TOKENS},
                built_in=False,
                metadata={
                    METADATA_CREATED_AT: now,
                    METADATA_MODIFIED_AT: now,
                    METADATA_TEMPLATE_ID: source.id,
                },
            )
            metadata: dict[str, Any] = {}
            created_at = now
            modified_at = now
            template_id: str | None = source.id
            is_new = True
            original: Theme | None = None
        else:
            metadata = _extra_metadata(source.metadata)
            created_at = _metadata_text(source.metadata, METADATA_CREATED_AT) or now
            modified_at = (
                _metadata_text(source.metadata, METADATA_MODIFIED_AT) or created_at
            )
            template_id = _metadata_text(source.metadata, METADATA_TEMPLATE_ID)
            full_metadata = dict(metadata)
            full_metadata[METADATA_CREATED_AT] = created_at
            full_metadata[METADATA_MODIFIED_AT] = modified_at
            if template_id is not None:
                full_metadata[METADATA_TEMPLATE_ID] = template_id
            candidate = Theme(
                id=source.id,
                name=source.name,
                description=source.description,
                category=source.category,
                colors={token: source.colors[token] for token in REQUIRED_TOKENS},
                built_in=False,
                metadata=full_metadata,
            )
            is_new = False
            original = candidate

        self._editing = True
        self._theme_id = candidate.id
        self._name = candidate.name
        self._description = candidate.description
        self._colors = {token: candidate.colors[token] for token in REQUIRED_TOKENS}
        self._category = candidate.category
        self._metadata = metadata
        self._created_at = created_at
        self._modified_at = modified_at
        self._template_id = template_id
        self._template_base_color = None
        self._template_palette = None
        self._base_color = None
        self._palette = None
        self._is_new = is_new
        self._original = original
        self._template = candidate
        logger.info("Editing theme %s (%s)", candidate.name, candidate.id)
        return candidate

    # -- Base colour and palette ------------------------------------------

    def set_base_color(self, color: ColorInput) -> str:
        """Set the base colour for palette generation and return it as ``#RRGGBB``.

        HEX text and RGB values are accepted.  The colours of the theme do not
        change until :meth:`generate_palette` and :meth:`apply_palette` (or
        :meth:`set_token` / :meth:`set_tokens`) are used.

        Raises
        ------
        ColorError
            When ``color`` is not a valid colour.
        """
        self._require_editing()
        normalized = normalize_color(color)
        self._base_color = normalized
        return normalized

    def generate_palette(
        self,
        *,
        shade_count: int = DEFAULT_SHADE_COUNT,
        min_lightness: float = DEFAULT_MIN_LIGHTNESS,
        max_lightness: float = DEFAULT_MAX_LIGHTNESS,
        saturation: float = DEFAULT_SATURATION,
        brightness: float = DEFAULT_BRIGHTNESS,
    ) -> Palette:
        """Generate a monochromatic palette from the base colour.

        The palette is stored on the session and returned.  Theme colours do
        not change until :meth:`apply_palette` or :meth:`set_tokens` is used.

        Raises
        ------
        ThemeCustomizerError
            When no editing session is open or no base colour is set.
        PaletteError
            When a palette setting is not valid.
        """
        self._require_editing()
        if self._base_color is None:
            raise ThemeCustomizerError(
                "No base colour is set. Call set_base_color() first."
            )
        palette = _generate_palette(
            self._base_color,
            shade_count=shade_count,
            min_lightness=min_lightness,
            max_lightness=max_lightness,
            saturation=saturation,
            brightness=brightness,
        )
        self._palette = palette
        return palette

    def apply_palette(
        self,
        palette: Palette | None = None,
        *,
        mapping: Mapping[SemanticToken | str, ColorInput] | None = None,
        appearance: str = "auto",
    ) -> dict[str, str]:
        """Assign palette colours to the semantic tokens of the session.

        ``palette`` defaults to the palette last returned by
        :meth:`generate_palette`.  With ``mapping`` every token in the mapping
        gets the given colour.  Without ``mapping`` the shades are assigned
        with :func:`suggest_semantic_colors` using ``appearance``.

        Returns all 14 current colours as a token-name mapping.  Contrast is
        not changed and low contrast is not blocked.

        Raises
        ------
        ThemeCustomizerError
            When no editing session is open or no palette is available.
        PaletteError
            When ``appearance`` is not valid.
        ThemeValidationError
            When ``palette`` is not a :class:`Palette` or ``mapping`` is not valid.
        UnknownTokenError, ColorError
            When the mapping holds an unknown token or a bad colour.
        """
        self._require_editing()
        selected = self._palette if palette is None else palette
        if selected is None:
            raise ThemeCustomizerError(
                "No palette is available. Call generate_palette() first."
            )
        if not isinstance(selected, Palette):
            raise ThemeValidationError(
                "A palette must be a Palette object from the palette generator.",
                details=f"got {type(selected).__name__}",
            )
        if mapping is not None:
            applied = self.set_tokens(mapping)
        else:
            applied = self.set_tokens(suggest_semantic_colors(selected, appearance=appearance))
        self._palette = selected
        return applied

    # -- Editing colours, name and description ----------------------------

    def set_token(self, token: SemanticToken | str, color: ColorInput) -> str:
        """Set one semantic colour and return it as ``#RRGGBB``.

        HEX text or three RGB values are accepted.  The preview updates at
        once.  A colour with low contrast is kept exactly as given; contrast
        warnings are available from :meth:`get_contrast_report`.

        Raises
        ------
        UnknownTokenError
            When ``token`` is not a semantic colour token.
        ColorError
            When ``color`` is not a valid colour.
        """
        self._require_editing()
        semantic = coerce_token(token)
        normalized = normalize_color(color)
        self._colors[semantic] = normalized
        return normalized

    def set_tokens(
        self,
        mapping: Mapping[SemanticToken | str, ColorInput],
    ) -> dict[str, str]:
        """Set several semantic colours at once and return all current colours.

        All entries are validated before any colour changes, so an invalid
        token or colour leaves the theme unchanged.

        Raises
        ------
        ThemeValidationError
            When ``mapping`` is not a mapping.
        UnknownTokenError
            When a key is not a semantic colour token.
        ColorError
            When a value is not a valid colour.
        """
        self._require_editing()
        if not isinstance(mapping, Mapping):
            raise ThemeValidationError(
                "Theme colour changes must be a mapping.",
                details=f"got {type(mapping).__name__}",
            )
        normalized: dict[SemanticToken, str] = {}
        for key, value in mapping.items():
            semantic = coerce_token(key)
            normalized[semantic] = normalize_color(value)
        self._colors.update(normalized)
        return {token.value: self._colors[token] for token in REQUIRED_TOKENS}

    def set_token_channel(
        self,
        token: SemanticToken | str,
        channel: str | int,
        value: int,
    ) -> str:
        """Change one RGB channel of a semantic colour and return the new HEX value.

        ``channel`` is ``"red"``, ``"green"``, ``"blue"`` or the number 0, 1
        or 2.  ``value`` is a whole number from 0 to 255.  The other channels
        stay the same.

        Raises
        ------
        UnknownTokenError
            When ``token`` is not a semantic colour token.
        ColorError
            When the channel name, the channel number or the value is not valid.
        """
        self._require_editing()
        semantic = coerce_token(token)
        channel_index = _coerce_channel(channel)
        current = list(hex_to_rgb(self._colors[semantic]))
        current[channel_index] = value  # type: ignore[assignment]
        new_color = rgb_to_hex(current[0], current[1], current[2])
        self._colors[semantic] = new_color
        return new_color

    def get_token(self, token: SemanticToken | str) -> str:
        """Return the current colour of one token as ``#RRGGBB``."""
        self._require_editing()
        return self._colors[coerce_token(token)]

    def get_token_rgb(self, token: SemanticToken | str) -> RGB:
        """Return the current colour of one token as ``(red, green, blue)``."""
        return hex_to_rgb(self.get_token(token))

    def set_name(self, name: str) -> str:
        """Change the display name and return it without outer spaces.

        Raises
        ------
        ThemeValidationError
            When ``name`` is not text, is empty or is longer than 80 characters.
        """
        self._require_editing()
        candidate = self._candidate(name=name)
        self._name = candidate.name
        return self._name

    def set_description(self, description: str) -> str:
        """Change the description and return it without outer spaces.

        Raises
        ------
        ThemeValidationError
            When ``description`` is not text or is longer than 500 characters.
        """
        self._require_editing()
        candidate = self._candidate(description=description)
        self._description = candidate.description
        return self._description

    def set_theme_id(self, theme_id: str) -> str:
        """Change the identifier of a new, unsaved theme and return it.

        A saved theme keeps its identifier while it is edited.  Use
        :meth:`rename_theme` to give a saved theme a new identifier.

        Raises
        ------
        ThemeCustomizerError
            When the theme was already saved (or no session is open).
        ProtectedThemeError
            When the identifier is reserved for a built-in theme.
        ThemeExistsError
            When the identifier already exists.
        ThemeValidationError
            When the identifier is not valid.
        """
        self._require_editing()
        if not self._is_new:
            raise ThemeCustomizerError(
                "A saved theme keeps its id while it is edited. Use rename_theme() to change the id."
            )
        normalized = normalize_theme_id(theme_id)
        if is_reserved_theme_id(normalized):
            raise ProtectedThemeError(
                f"Theme id '{normalized}' is reserved for a built-in theme.",
                details="choose a different id for a custom theme",
            )
        if self._is_id_taken(normalized):
            raise ThemeExistsError(
                f"Theme '{normalized}' already exists.",
                details="choose a different id or edit the existing theme",
            )
        self._theme_id = normalized
        return normalized

    # -- Resetting and canceling ------------------------------------------

    def reset_token(self, token: SemanticToken | str) -> str:
        """Reset one semantic colour to the colour in the template and return it.

        Raises
        ------
        UnknownTokenError
            When ``token`` is not a semantic colour token.
        """
        self._require_editing()
        semantic = coerce_token(token)
        if self._template is None:
            raise ThemeCustomizerError("No template is available.")
        value = self._template.colors[semantic]
        self._colors[semantic] = value
        return value

    def reset_theme(self) -> Theme:
        """Reset the colours, name and description to the template state.

        The template is the state in which this editing session started: the
        loaded theme, the built-in copy or the initial generated palette.  The
        active editing session stays open and unsaved.

        Raises
        ------
        ThemeCustomizerError
            When no editing session is open.
        """
        self._require_editing()
        if self._template is None:
            raise ThemeCustomizerError("No template is available.")
        self._name = self._template.name
        self._description = self._template.description
        self._colors = {token: self._template.colors[token] for token in REQUIRED_TOKENS}
        self._base_color = self._template_base_color
        self._palette = self._template_palette
        return self._build_theme()

    def cancel_editing(self) -> None:
        """Close the editing session and discard all unsaved changes.

        Saved themes and the active theme do not change.  Start a new session
        with :meth:`start_new_theme` or :meth:`load_for_editing` afterwards.
        """
        self._clear_session()

    # -- Preview and contrast ---------------------------------------------

    def get_current_theme(self) -> Theme:
        """Return the current, validated theme of the session, saved or not.

        The returned object is a new immutable :class:`Theme`.  It includes
        the metadata ``created_at``, ``modified_at`` and, when the theme is
        based on a template, ``template_id``.  Unknown metadata of a loaded
        custom theme is kept.

        Raises
        ------
        ThemeCustomizerError
            When no editing session is open.
        """
        self._require_editing()
        return self._build_theme()

    def get_preview_data(self) -> ThemePreview:
        """Return preview data for the current unsaved state.

        The preview contains all 14 semantic tokens, their RGB values, a
        ``regions`` mapping for common interface parts (background, sidebar,
        surface, card, panel, button, button_background, button_text, text,
        border, accents and status colours), the WCAG contrast report and its
        readable warnings.  It never needs a save first and never changes any
        colour.

        Raises
        ------
        ThemeCustomizerError
            When no editing session is open.
        """
        self._require_editing()
        theme = self._build_theme()
        report = check_theme_contrast(theme)
        colours = {token.value: theme.colors[token] for token in REQUIRED_TOKENS}
        rgb = {token.value: hex_to_rgb(theme.colors[token]) for token in REQUIRED_TOKENS}
        regions = {
            "background": colours["background"],
            "sidebar": colours["sidebar"],
            "surface": colours["surface"],
            "surface_hover": colours["surface_hover"],
            "card": colours["surface"],
            "panel": colours["surface"],
            "button": colours["button"],
            "button_background": colours["button"],
            "button_text": colours["button_text"],
            "text_primary": colours["text_primary"],
            "text_secondary": colours["text_secondary"],
            "border": colours["border"],
            "primary": colours["primary"],
            "secondary": colours["secondary"],
            "success": colours["success"],
            "warning": colours["warning"],
            "error": colours["error"],
        }
        return ThemePreview(
            theme_id=theme.id,
            name=theme.name,
            description=theme.description,
            colors=MappingProxyType(colours),
            rgb=MappingProxyType(rgb),
            regions=MappingProxyType(regions),
            contrast=report,
            warnings=report.warnings,
            has_unsaved_changes=self.has_unsaved_changes,
            is_new=self._is_new,
            base_color=self._base_color,
            palette=self._palette,
            template_id=self._template_id,
        )

    def get_contrast_report(
        self,
        *,
        threshold: float = WCAG_AA_NORMAL_TEXT,
    ) -> ContrastReport:
        """Return the WCAG contrast report for the current unsaved colours.

        The default threshold is 4.5:1 for normal text.  Every failing pair is
        listed with the foreground and background token names and a readable
        warning.  Low contrast never blocks editing.

        Raises
        ------
        ThemeCustomizerError
            When no editing session is open.
        ValueError
            When ``threshold`` is not a positive number.
        """
        self._require_editing()
        return check_theme_contrast(self._build_theme(), threshold=threshold)

    # -- Saving and persistence -------------------------------------------

    def save_theme(self) -> Theme:
        """Save the current editing session to the user theme folder.

        A new theme is written as ``<theme_id>.json``; an existing custom
        theme is updated in place.  Writes are atomic.  On a failed save the
        editing session and the old file stay unchanged.  The
        ``modified_at`` metadata is updated; ``created_at`` and unknown
        metadata are kept.  The manager is updated after a successful save.

        Raises
        ------
        ThemeCustomizerError
            When no editing session is open, no theme folder is configured or
            the theme cannot be saved in its current state.
        ThemeExistsError
            When a new theme uses an identifier that already exists.
        ProtectedThemeError
            When a built-in identifier is used.
        ThemeValidationError
            When the theme data is not valid.
        ThemeStorageError
            When the file cannot be written.
        """
        self._require_editing()
        store = self._require_store()
        stamp = self._timestamp()
        created_at = self._created_at or stamp

        if self._is_new:
            if is_reserved_theme_id(self._theme_id):
                raise ProtectedThemeError(
                    f"Theme id '{self._theme_id}' is reserved for a built-in theme.",
                    details="choose a different id for a custom theme",
                )
            if self._is_id_taken(self._theme_id):
                raise ThemeExistsError(
                    f"Theme '{self._theme_id}' already exists.",
                    details="choose a different id or delete the existing theme first",
                )
            theme = self._build_theme(modified_at=stamp, created_at=created_at)
            store.save_theme(theme, overwrite=False)
        else:
            theme = self._build_theme(modified_at=stamp, created_at=created_at)
            store.save_theme(theme, overwrite=True)

        self._created_at = created_at
        self._modified_at = stamp
        self._metadata = _extra_metadata(theme.metadata)
        self._original = theme
        self._is_new = False
        self._sync_manager_saved(theme)
        logger.info("Saved custom theme %s (%s)", theme.name, theme.id)
        return theme

    def rename_theme(
        self,
        theme_id: str,
        new_name: str,
        *,
        new_id: str | None = None,
    ) -> Theme:
        """Rename a saved custom theme and optionally change its identifier.

        The display name and the identifier are validated first.  Built-in
        themes cannot be renamed.  When the identifier changes, the theme is
        written under the new file name and the old file is removed; if
        removing the old file fails, the new file is removed again.  Duplicate
        display names are allowed; duplicate identifiers are refused.

        When the current session edits this saved theme without unsaved
        changes, the session follows the rename.

        Raises
        ------
        ThemeCustomizerError
            When no theme folder is configured or the theme is being edited
            with unsaved changes.
        ProtectedThemeError
            When the theme is a built-in theme or the new identifier is reserved.
        ThemeNotFoundError
            When the saved custom theme does not exist.
        ThemeExistsError
            When the new identifier already exists.
        ThemeValidationError
            When the new name or identifier is not valid.
        ThemeStorageError
            When a theme file cannot be written or deleted.
        """
        self._reject_builtin(theme_id, "renamed")
        store = self._require_store()
        found = store.exists(theme_id)
        if not found:
            raise ThemeNotFoundError(
                f"Theme '{theme_id}' was not found in the user theme folder.",
                details=str(store.themes_dir),
            )
        source = store.load_theme(theme_id)
        old_id = source.id
        if self._editing and not self._is_new and self._original is not None:
            if self._original.id == old_id and self.has_unsaved_changes:
                raise ThemeCustomizerError(
                    "Finish or cancel editing before renaming the saved theme."
                )

        if new_id is None:
            target_id = old_id
        else:
            target_id = normalize_theme_id(new_id)
            if target_id != old_id:
                if is_reserved_theme_id(target_id):
                    raise ProtectedThemeError(
                        f"Theme id '{target_id}' is reserved for a built-in theme.",
                        details="choose a different id for a custom theme",
                    )
                if self._is_id_taken(target_id):
                    raise ThemeExistsError(
                        f"Theme '{target_id}' already exists.",
                        details="choose a different id",
                    )

        stamp = self._timestamp()
        metadata = _extra_metadata(source.metadata)
        created_at = _metadata_text(source.metadata, METADATA_CREATED_AT) or stamp
        metadata[METADATA_CREATED_AT] = created_at
        metadata[METADATA_MODIFIED_AT] = stamp
        template_id = _metadata_text(source.metadata, METADATA_TEMPLATE_ID)
        if template_id is not None:
            metadata[METADATA_TEMPLATE_ID] = template_id
        renamed = Theme(
            id=target_id,
            name=new_name,
            description=source.description,
            category=source.category,
            colors={token: source.colors[token] for token in REQUIRED_TOKENS},
            built_in=False,
            metadata=metadata,
        )

        if target_id != old_id:
            store.save_theme(renamed, overwrite=False)
            try:
                store.delete_theme(old_id)
            except ThemeError:
                try:
                    store.delete_theme(target_id)
                except ThemeError:
                    pass
                raise
            self._sync_manager_renamed(old_id, renamed)
        else:
            store.save_theme(renamed, overwrite=True)
            self._sync_manager_saved(renamed)

        if (
            self._editing
            and not self._is_new
            and self._original is not None
            and self._original.id == old_id
        ):
            self._theme_id = renamed.id
            self._name = renamed.name
            self._description = renamed.description
            self._colors = {token: renamed.colors[token] for token in REQUIRED_TOKENS}
            self._category = renamed.category
            self._metadata = _extra_metadata(renamed.metadata)
            self._created_at = created_at
            self._modified_at = stamp
            self._template_id = template_id
            self._original = renamed
            self._template = renamed
        logger.info("Renamed theme %s to %s (%s)", old_id, renamed.name, renamed.id)
        return renamed

    def duplicate_theme(
        self,
        theme_id: str,
        *,
        new_id: str | None = None,
        new_name: str | None = None,
    ) -> Theme:
        """Create a saved custom copy of any theme and return the copy.

        Any theme can be the source: a built-in theme, another saved custom
        theme or a theme registered in memory.  The source is never changed.
        The copy gets a new unused identifier (``<id>-copy``, ``<id>-copy-2``,
        ...), the name ``"<Name> Copy"`` when ``new_name`` is not given, the
        category ``custom`` and the metadata ``template_id`` of the source.
        The copy is saved immediately.

        Raises
        ------
        ThemeCustomizerError
            When no theme folder is configured.
        UnknownThemeError
            When the source theme is not available.
        ProtectedThemeError
            When ``new_id`` is reserved for a built-in theme.
        ThemeExistsError
            When ``new_id`` already exists.
        ThemeValidationError
            When the new name or identifier is not valid.
        ThemeStorageError
            When the file cannot be written.
        """
        store = self._require_store()
        source = self._resolve_theme(theme_id)
        if new_id is None:
            target_id = self._unique_theme_id(f"{source.id}-copy")
        else:
            target_id = normalize_theme_id(new_id)
            if is_reserved_theme_id(target_id):
                raise ProtectedThemeError(
                    f"Theme id '{target_id}' is reserved for a built-in theme.",
                    details="choose a different id for a custom theme",
                )
            if self._is_id_taken(target_id):
                raise ThemeExistsError(
                    f"Theme '{target_id}' already exists.",
                    details="choose a different id",
                )
        target_name = _derived_name(source.name, " Copy") if new_name is None else new_name
        stamp = self._timestamp()
        metadata = _extra_metadata(source.metadata)
        metadata[METADATA_CREATED_AT] = stamp
        metadata[METADATA_MODIFIED_AT] = stamp
        metadata[METADATA_TEMPLATE_ID] = source.id
        duplicate = Theme(
            id=target_id,
            name=target_name,
            description=source.description,
            category=ThemeCategory.CUSTOM,
            colors={token: source.colors[token] for token in REQUIRED_TOKENS},
            built_in=False,
            metadata=metadata,
        )
        store.save_theme(duplicate, overwrite=False)
        self._sync_manager_saved(duplicate)
        logger.info("Duplicated theme %s as %s", source.id, duplicate.id)
        return duplicate

    def delete_theme(self, theme_id: str) -> None:
        """Delete a saved custom theme file.

        Built-in themes are protected and can never be deleted.  When the
        current session edits the deleted theme, the session becomes a new
        unsaved theme with the same colours, so work is not lost silently.

        Raises
        ------
        ThemeCustomizerError
            When no theme folder is configured.
        ProtectedThemeError
            When the theme is a built-in theme.
        ThemeNotFoundError
            When the saved custom theme does not exist.
        ThemeStorageError
            When the file cannot be deleted.
        """
        self._reject_builtin(theme_id, "deleted")
        store = self._require_store()
        if not store.exists(theme_id):
            raise ThemeNotFoundError(
                f"Theme '{theme_id}' was not found in the user theme folder.",
                details=str(store.themes_dir),
            )
        theme = store.load_theme(theme_id)
        store.delete_theme(theme.id)
        if (
            self._editing
            and not self._is_new
            and self._original is not None
            and self._original.id == theme.id
        ):
            self._is_new = True
            self._original = None
        self._sync_manager_removed(theme.id)
        logger.info("Deleted custom theme %s", theme.id)

    def list_custom_themes(self) -> list[Theme]:
        """Return the saved custom themes sorted by name and identifier."""
        if self._store is not None:
            result = self._store.load_themes()
            themes = [
                theme
                for theme in result.themes
                if not theme.built_in and not is_reserved_theme_id(theme.id)
            ]
            return sorted(themes, key=lambda theme: (theme.name.lower(), theme.id))
        if self._manager is not None:
            themes = [
                theme
                for theme in self._manager.list_themes()
                if not is_reserved_theme_id(theme.id) and not theme.built_in
            ]
            return sorted(themes, key=lambda theme: (theme.name.lower(), theme.id))
        return []

    def load_custom_theme(self, theme_id: str) -> Theme:
        """Return one saved custom theme.

        Raises
        ------
        ThemeCustomizerError
            When no theme folder is configured.
        ProtectedThemeError
            When the identifier is reserved for a built-in theme.
        ThemeNotFoundError
            When the saved custom theme does not exist.
        ThemeValidationError, ThemeStorageError
            When the identifier or theme file is not valid.
        """
        store = self._require_store()
        normalized = normalize_theme_id(theme_id)
        if is_reserved_theme_id(normalized):
            raise ProtectedThemeError(
                f"Theme '{normalized}' is a built-in theme, not a custom theme."
            )
        return store.load_theme(normalized)

    def import_theme(
        self,
        source: Path | str | Mapping[str, Any],
        *,
        new_id: str | None = None,
        new_name: str | None = None,
        overwrite: bool = False,
    ) -> Theme:
        """Import a theme from a JSON file or a mapping and save it as a custom theme.

        The data is validated with the same rules as every other theme and
        written atomically to the theme folder.  Unknown metadata fields are
        kept.  Missing ``created_at`` and ``modified_at`` values are added;
        existing timestamps are kept, and ``modified_at`` is set to now.

        A theme that is marked as built-in in the file, or that uses a
        reserved built-in identifier without ``new_id``, is refused.  An
        existing custom theme is never replaced unless ``overwrite=True`` is
        passed.  Duplicate display names are allowed.

        Raises
        ------
        ThemeCustomizerError
            When no theme folder is configured.
        ThemeStorageError
            When the file is missing, unreadable or not valid JSON.
        ThemeValidationError
            When the imported theme data or the new name/id is not valid.
        ProtectedThemeError
            When the theme is marked as built-in or uses a reserved identifier.
        ThemeExistsError
            When the identifier already exists and ``overwrite`` is false.
        """
        store = self._require_store()
        if isinstance(source, Mapping):
            imported = Theme.from_dict(copy.deepcopy(dict(source)))
        elif isinstance(source, (str, Path)):
            imported = self._read_import_file(Path(source))
        else:
            raise ThemeValidationError(
                "An imported theme must be a theme mapping or a JSON file path.",
                details=f"got {type(source).__name__}",
            )

        if imported.built_in:
            raise ProtectedThemeError(
                "An imported theme cannot be marked as built-in.",
                details=f"theme '{imported.id}'",
            )
        target_id = normalize_theme_id(imported.id if new_id is None else new_id)
        if is_reserved_theme_id(target_id):
            raise ProtectedThemeError(
                f"Theme id '{target_id}' is reserved for a built-in theme.",
                details="use new_id to give the imported theme a custom id",
            )
        target_name = imported.name if new_name is None else new_name

        file_exists = store.exists(target_id)
        registered = False
        if self._manager is not None:
            try:
                self._manager.get_theme(target_id)
                registered = not self._manager.is_builtin(target_id)
            except ThemeError:
                registered = False
        if (file_exists or registered) and not overwrite:
            raise ThemeExistsError(
                f"Theme '{target_id}' already exists.",
                details="pass overwrite=True to replace the existing custom theme",
            )

        stamp = self._timestamp()
        metadata = _extra_metadata(imported.metadata)
        created_at = _metadata_text(imported.metadata, METADATA_CREATED_AT) or stamp
        template_id = _metadata_text(imported.metadata, METADATA_TEMPLATE_ID)
        metadata[METADATA_CREATED_AT] = created_at
        metadata[METADATA_MODIFIED_AT] = stamp
        if template_id is not None:
            metadata[METADATA_TEMPLATE_ID] = template_id
        theme = Theme(
            id=target_id,
            name=target_name,
            description=imported.description,
            category=imported.category,
            colors={token: imported.colors[token] for token in REQUIRED_TOKENS},
            built_in=False,
            metadata=metadata,
        )
        store.save_theme(theme, overwrite=file_exists if overwrite else False)
        self._sync_manager_saved(theme)
        logger.info("Imported custom theme %s (%s)", theme.name, theme.id)
        return theme

    def export_theme(
        self,
        theme_id: str,
        destination: Path | str,
        *,
        overwrite: bool = False,
    ) -> Path:
        """Export any theme as a JSON file and return the written path.

        The file contains the same fields as a theme file in the user theme
        folder: ``format_version``, ``id``, ``name``, ``description``,
        ``category``, ``built_in``, all 14 ``colors`` and the metadata fields
        (``created_at``, ``modified_at``, ``template_id`` and unknown fields).
        Built-in themes can be exported for backup or reference; the file
        keeps ``"built_in": true`` and :meth:`import_theme` refuses it.  Use
        :meth:`duplicate_theme` to start a custom theme from a built-in one.

        ``destination`` is a file path.  When it is an existing folder, the
        file ``<theme_id>.json`` is written inside it.  An existing file is
        not replaced unless ``overwrite=True`` is passed.

        Raises
        ------
        UnknownThemeError
            When the theme is not available.
        ThemeExistsError
            When the destination file already exists and ``overwrite`` is false.
        ThemeStorageError
            When the destination cannot be written.
        """
        theme = self._resolve_theme(theme_id)
        destination_path = Path(destination)
        if destination_path.exists() and destination_path.is_dir():
            target = destination_path / f"{theme.id}.json"
        else:
            target = destination_path
        if target.exists() and not overwrite:
            raise ThemeExistsError(
                f"The export file {target.name} already exists.",
                details=f"{target}; pass overwrite=True to replace it",
            )
        payload = json.dumps(theme.to_dict(), indent=2, ensure_ascii=False) + "\n"
        temp_file = target.with_name(target.name + ".tmp")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp_file.write_text(payload, encoding="utf-8")
            os.replace(temp_file, target)
        except OSError as exc:
            try:
                temp_file.unlink(missing_ok=True)
            except OSError:
                pass
            raise ThemeStorageError(
                "Cannot write the exported theme file.",
                details=f"{target}: {exc}",
            ) from exc
        logger.info("Exported theme %s to %s", theme.id, target)
        return target

    # -- Internal helpers -------------------------------------------------

    def _clear_session(self) -> None:
        """Reset all state of the editing session."""
        self._editing = False
        self._theme_id = ""
        self._name = ""
        self._description = ""
        self._colors: dict[SemanticToken, str] = {}
        self._category = ThemeCategory.CUSTOM
        self._metadata: dict[str, Any] = {}
        self._created_at = ""
        self._modified_at = ""
        self._template: Theme | None = None
        self._template_base_color: str | None = None
        self._template_palette: Palette | None = None
        self._template_id: str | None = None
        self._original: Theme | None = None
        self._is_new = False
        self._base_color: str | None = None
        self._palette: Palette | None = None

    def _require_editing(self) -> None:
        """Raise when no editing session is open."""
        if not self._editing:
            raise ThemeCustomizerError(
                "No theme is being edited. Call start_new_theme() or load_for_editing() first."
            )

    def _require_store(self) -> ThemeStore:
        """Return the theme store or raise when none is configured."""
        if self._store is None:
            raise ThemeCustomizerError(
                "No theme folder is configured. Create the customizer with a ThemeManager or ThemeStore."
            )
        return self._store

    def _timestamp(self) -> str:
        """Return the current clock time as ISO 8601 UTC text."""
        value = self._clock()
        if not isinstance(value, datetime):
            raise ThemeCustomizerError(
                "The customizer clock must return a datetime.",
                details=f"got {type(value).__name__}",
            )
        return _format_timestamp(value)

    def _candidate(
        self,
        *,
        name: object = _UNSET,
        description: object = _UNSET,
    ) -> Theme:
        """Validate a name or description change without touching the session."""
        return Theme(
            id=self._theme_id,
            name=self._name if name is _UNSET else name,  # type: ignore[arg-type]
            description=(
                self._description if description is _UNSET else description  # type: ignore[arg-type]
            ),
            category=self._category,
            colors=dict(self._colors),
            built_in=False,
        )

    def _build_theme(
        self,
        *,
        modified_at: str | None = None,
        created_at: str | None = None,
    ) -> Theme:
        """Build the immutable theme for the current session state."""
        metadata = copy.deepcopy(self._metadata)
        metadata[METADATA_CREATED_AT] = self._created_at if created_at is None else created_at
        metadata[METADATA_MODIFIED_AT] = self._modified_at if modified_at is None else modified_at
        if self._template_id is not None:
            metadata[METADATA_TEMPLATE_ID] = self._template_id
        return Theme(
            id=self._theme_id,
            name=self._name,
            description=self._description,
            category=self._category,
            colors=dict(self._colors),
            built_in=False,
            metadata=metadata,
        )

    def _resolve_theme(self, theme_id: str) -> Theme:
        """Return a theme from the manager, the built-ins or the store."""
        if self._manager is not None:
            return self._manager.get_theme(theme_id)
        if isinstance(theme_id, str):
            candidate = theme_id.strip().lower()
            canonical = LEGACY_THEME_ALIASES.get(candidate, candidate)
            builtins = builtin_themes()
            if canonical in builtins:
                return builtins[canonical]
            if self._store is not None:
                try:
                    return self._store.load_theme(candidate)
                except ThemeNotFoundError as exc:
                    raise UnknownThemeError(
                        f"Theme '{theme_id}' is not available.",
                        details="available themes: " + ", ".join(self._available_ids()),
                    ) from exc
        raise UnknownThemeError(
            f"Theme '{theme_id}' is not available.",
            details="available themes: " + ", ".join(self._available_ids()),
        )

    def _available_ids(self) -> list[str]:
        """Return identifiers of the themes that this customizer can see."""
        ids: list[str] = []
        if self._manager is not None:
            ids.extend(self._manager.theme_ids())
        else:
            ids.extend(builtin_themes())
            if self._store is not None:
                ids.extend(theme.id for theme in self._store.load_themes().themes)
        return ids

    def _is_id_taken(self, theme_id: str) -> bool:
        """Return ``True`` when an identifier is reserved or already in use."""
        if is_reserved_theme_id(theme_id):
            return True
        if self._store is not None and self._store.exists(theme_id):
            return True
        if self._manager is not None:
            try:
                self._manager.get_theme(theme_id)
            except ThemeError:
                return False
            return True
        return False

    def _unique_theme_id(self, base_id: str) -> str:
        """Return the first unused identifier based on ``base_id``."""
        base = normalize_theme_id(base_id)
        if not self._is_id_taken(base):
            return base
        prefix = base[:60].rstrip("-_") or "custom-theme"
        for counter in range(2, 10_000):
            candidate = f"{prefix}-{counter}"
            if not self._is_id_taken(candidate):
                return candidate
        raise ThemeCustomizerError(
            "Cannot find an unused theme id.", details=f"base id: {base_id}"
        )

    def _reject_builtin(self, theme_id: object, action: str) -> None:
        """Raise when the identifier belongs to a built-in theme."""
        if isinstance(theme_id, str) and is_reserved_theme_id(theme_id):
            raise ProtectedThemeError(
                f"Theme '{theme_id.strip().lower()}' is a built-in theme and cannot be {action}."
            )

    def _read_import_file(self, path: Path) -> Theme:
        """Read and validate one theme JSON file for import."""
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise ThemeStorageError(
                "The theme file to import does not exist.",
                details=str(path),
            ) from exc
        except OSError as exc:
            raise ThemeStorageError(
                "The theme file to import cannot be read.",
                details=f"{path}: {exc}",
            ) from exc
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ThemeStorageError(
                f"Theme file {path.name} is not valid JSON.",
                details=f"{exc.msg} (line {exc.lineno}, column {exc.colno})",
            ) from exc
        return Theme.from_dict(data)

    def _same_store_as_manager(self) -> bool:
        """Return ``True`` when the customizer and the manager share one theme folder."""
        if self._manager is None or self._manager.theme_store is None or self._store is None:
            return False
        try:
            return (
                Path(self._manager.theme_store.themes_dir).expanduser().resolve()
                == Path(self._store.themes_dir).expanduser().resolve()
            )
        except OSError:
            return False

    def _sync_manager_saved(self, theme: Theme) -> None:
        """Show a saved theme in the manager."""
        if self._manager is None:
            return
        if self._same_store_as_manager():
            self._manager.load_themes()
        else:
            self._manager.register_theme(theme, replace_existing=True)

    def _sync_manager_renamed(self, old_id: str, theme: Theme) -> None:
        """Show a renamed theme in the manager under its new identifier."""
        if self._manager is None:
            return
        if self._same_store_as_manager():
            self._manager.load_themes()
        else:
            try:
                self._manager.unregister_theme(old_id)
            except ThemeError:
                pass
            self._manager.register_theme(theme, replace_existing=True)

    def _sync_manager_removed(self, theme_id: str) -> None:
        """Remove a deleted theme from the manager."""
        if self._manager is None:
            return
        if self._same_store_as_manager():
            self._manager.load_themes()
        else:
            try:
                self._manager.unregister_theme(theme_id)
            except ThemeError:
                pass
