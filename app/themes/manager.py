"""Central theme manager for MediaHub.

The :class:`ThemeManager` is the one place that knows the available themes
and the active theme.  Future user interface code reads colours from it and
never uses its own HEX values.

The manager does not depend on PySide6 or on a graphical display.  It can be
used with a :class:`~app.core.config.ConfigManager` to load and save the
selected theme in the existing settings file, or without one for tests and
tools.

Typical use::

    themes = ThemeManager(config_manager)
    themes.load_themes()                      # built-ins, user themes, saved selection
    themes.set_active_theme("pure-black")     # saved in settings.json
    background = themes.get_color("background")
    report = themes.get_contrast_report()     # warnings for the active theme
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from app.core.config import ConfigManager
from app.core.errors import ThemeError
from app.themes.contrast import (
    WCAG_AA_NORMAL_TEXT,
    ContrastReport,
    check_theme_contrast,
)
from app.themes.defaults import (
    BUILTIN_THEME_IDS,
    DEFAULT_THEME_ID,
    LEGACY_THEME_ALIASES,
    builtin_themes,
)
from app.themes.definition import (
    Theme,
    ThemeValidationError,
    validate_theme,
)
from app.themes.storage import ProtectedThemeError, ThemeStore
from app.themes.tokens import REQUIRED_TOKENS, SemanticToken, coerce_token

logger = logging.getLogger(__name__)


class UnknownThemeError(ThemeError):
    """The requested theme identifier is not available."""


class ThemeManager:
    """Hold the available themes and the active theme.

    Parameters
    ----------
    config:
        Optional loaded configuration manager.  When it is given, the saved
        theme selection is read by :meth:`load_themes` and a theme switch is
        written to the user's ``settings.json``.  The configuration manager
        must be loaded before :meth:`load_themes` is called.
    theme_store:
        Optional store for user theme files.  When it is not given and
        ``config`` is set, the folder ``<config folder>/themes`` is used.
    """

    def __init__(self, config: ConfigManager | None = None, *, theme_store: ThemeStore | None = None) -> None:
        self._config = config
        if theme_store is None and config is not None:
            theme_store = ThemeStore(config.paths.config_dir / "themes")
        self._theme_store = theme_store
        self._themes: dict[str, Theme] = {}
        self._builtin_ids: set[str] = set()
        self._store_ids: set[str] = set()
        self._active_id: str = DEFAULT_THEME_ID
        self._warnings: list[str] = []
        self._register_builtin_themes()

    # -- Properties -------------------------------------------------------

    @property
    def active_theme_id(self) -> str:
        """The identifier of the active theme."""
        return self._active_id

    @property
    def active_theme(self) -> Theme:
        """The active theme object."""
        return self.get_active_theme()

    @property
    def builtin_theme_ids(self) -> tuple[str, ...]:
        """Identifiers of the built-in themes, in display order."""
        return BUILTIN_THEME_IDS

    @property
    def theme_store(self) -> ThemeStore | None:
        """The store for user theme files, when one is in use."""
        return self._theme_store

    @property
    def warnings(self) -> list[str]:
        """Problems found during the last :meth:`load_themes` call."""
        return list(self._warnings)

    @property
    def contrast_warnings(self) -> list[str]:
        """Contrast warnings for the active theme."""
        return list(self.get_contrast_report().warnings)

    # -- Loading and registration ----------------------------------------

    def _register_builtin_themes(self) -> None:
        """Register the bundled built-in themes."""
        for theme in builtin_themes().values():
            self._themes[theme.id] = theme
            self._builtin_ids.add(theme.id)

    def load_themes(self) -> Theme:
        """Load user themes and select the saved active theme.

        Built-in themes are always present.  User theme files are read from
        the theme store.  A bad theme file or a saved theme that is not
        available gives a warning and a safe fallback; it never stops
        MediaHub.  The saved settings are not changed by this method.

        Returns the active theme.

        Raises
        ------
        ConfigurationError
            When a configuration manager was given but ``load()`` was not
            called on it.
        """
        warnings: list[str] = []

        # User themes that were read from files earlier are read again.  Themes
        # that were registered in memory with register_theme() stay available.
        for theme_id in self._store_ids:
            self._themes.pop(theme_id, None)
        self._store_ids.clear()

        if self._theme_store is not None:
            result = self._theme_store.load_themes()
            warnings.extend(result.warnings)
            for theme in result.themes:
                if self._is_reserved_id(theme.id):
                    warnings.append(
                        f"User theme '{theme.id}' ({theme.name}) uses a reserved theme id and was skipped."
                    )
                    continue
                if theme.id in self._themes:
                    if theme.id in self._store_ids:
                        warnings.append(
                            f"User theme '{theme.id}' is defined more than once. The first one is used."
                        )
                    else:
                        warnings.append(
                            f"User theme '{theme.id}' ({theme.name}) uses the id of an already registered theme and was skipped."
                        )
                    continue
                self._themes[theme.id] = theme
                self._store_ids.add(theme.id)

        if self._config is not None:
            saved = self._config.config.appearance.theme
            resolved = self._resolve_available(saved)
            if resolved is None:
                warnings.append(
                    f"Saved theme '{saved}' is not available. The default theme '{DEFAULT_THEME_ID}' is used."
                )
                selected = DEFAULT_THEME_ID
            else:
                selected = resolved
        elif self._active_id in self._themes:
            selected = self._active_id
        else:
            selected = DEFAULT_THEME_ID

        self._active_id = selected
        self._warnings = warnings
        for warning in warnings:
            logger.warning("%s", warning)
        logger.info("Loaded %d themes. Active theme: %s (%s)", len(self._themes), self._themes[selected].name, selected)
        return self._themes[selected]

    def register_theme(self, theme: Theme | Mapping[str, Any], *, replace_existing: bool = False) -> Theme:
        """Validate and register one theme, for example a theme from Version 1.0-D.

        Built-in theme identifiers and their legacy aliases are reserved and
        cannot be registered.  A user theme cannot be marked as built-in.

        Raises
        ------
        ThemeValidationError
            When the theme data is not valid, uses a reserved identifier, is
            marked as built-in or already exists (without ``replace_existing``).
        """
        validated = validate_theme(theme)
        if validated.built_in:
            raise ThemeValidationError(
                "Only the bundled themes can be marked as built-in.",
                details=f"theme '{validated.id}'",
            )
        if self._is_reserved_id(validated.id):
            raise ThemeValidationError(
                f"Theme id '{validated.id}' is reserved for a built-in theme or an alias.",
            )
        if validated.id in self._themes and not replace_existing:
            raise ThemeValidationError(
                f"Theme '{validated.id}' is already registered.",
                details="use replace_existing=True to replace a user theme",
            )
        self._themes[validated.id] = validated
        return validated

    def unregister_theme(self, theme_id: str) -> None:
        """Remove a user theme from the in-memory list.

        Built-in themes and their aliases cannot be removed.  The method does
        not touch any theme file; use :class:`~app.themes.customizer.ThemeCustomizer`
        to delete a saved custom theme.  When the removed theme was active,
        the default theme becomes active.

        Raises
        ------
        ProtectedThemeError
            When ``theme_id`` is a built-in theme or alias.
        UnknownThemeError
            When no theme with that identifier is registered.
        """
        canonical = self._resolve_known_id(theme_id)
        if canonical in self._builtin_ids:
            raise ProtectedThemeError(
                f"Built-in theme '{canonical}' cannot be removed."
            )
        if canonical not in self._themes:
            raise UnknownThemeError(
                f"Theme '{theme_id}' is not available.",
                details="available themes: " + ", ".join(self.theme_ids()),
            )
        del self._themes[canonical]
        self._store_ids.discard(canonical)
        if self._active_id == canonical:
            self._active_id = DEFAULT_THEME_ID
        logger.info("Removed user theme %s from memory.", canonical)

    # -- Listing and lookup ----------------------------------------------

    def list_themes(self) -> list[Theme]:
        """Return all available themes: built-ins in display order, then user themes."""
        ordered = [self._themes[theme_id] for theme_id in BUILTIN_THEME_IDS if theme_id in self._themes]
        user_themes = [
            theme for theme_id, theme in self._themes.items() if theme_id not in self._builtin_ids
        ]
        ordered.extend(sorted(user_themes, key=lambda theme: (theme.name.lower(), theme.id)))
        return ordered

    def theme_ids(self) -> list[str]:
        """Return the identifiers of all available themes in display order."""
        return [theme.id for theme in self.list_themes()]

    def get_theme(self, theme_id: str) -> Theme:
        """Return the theme with ``theme_id``.

        Legacy aliases such as ``default-dark`` are accepted.  The lookup is
        not case sensitive.

        Raises
        ------
        UnknownThemeError
            When no theme with that identifier is available.
        """
        canonical = self._resolve_known_id(theme_id)
        try:
            return self._themes[canonical]
        except KeyError as exc:
            raise UnknownThemeError(
                f"Theme '{theme_id}' is not available.",
                details="available themes: " + ", ".join(self.theme_ids()),
            ) from exc

    def get_active_theme(self) -> Theme:
        """Return the active theme object."""
        return self._themes[self._active_id]

    def is_builtin(self, theme_id: str) -> bool:
        """Return ``True`` when ``theme_id`` is a built-in theme or its alias."""
        try:
            canonical = self._resolve_known_id(theme_id)
        except ThemeError:
            return False
        return canonical in self._builtin_ids

    # -- Colours ----------------------------------------------------------

    def get_color(self, token: SemanticToken | str) -> str:
        """Return the normalized HEX colour of the active theme for ``token``.

        Raises
        ------
        UnknownTokenError
            When ``token`` is not a semantic colour token.
        """
        semantic = coerce_token(token)
        return self.get_active_theme().colors[semantic]

    def get_colors(self) -> dict[str, str]:
        """Return all colours of the active theme as a new token-name mapping."""
        colours = self.get_active_theme().colors
        return {token.value: colours[token] for token in REQUIRED_TOKENS}

    # -- Selection --------------------------------------------------------

    def set_active_theme(self, theme_id: str, *, persist: bool = True) -> Theme:
        """Switch to another theme and return it.

        The theme is checked before it becomes active.  When a configuration
        manager is in use and ``persist`` is true, the theme identifier is
        saved in the existing ``settings.json``.  Other settings are kept.  If
        the save fails, the active theme does not change.

        Raises
        ------
        UnknownThemeError
            When ``theme_id`` is not available.  The active theme does not
            change.
        ConfigurationError
            When the selected theme cannot be saved.  The active theme does
            not change.
        """
        theme = self.get_theme(theme_id)
        if persist and self._config is not None:
            current = self._config.config
            updated = replace(
                current,
                appearance=replace(current.appearance, theme=theme.id),
            )
            self._config.save(updated)
        self._active_id = theme.id
        logger.info("Active theme set to %s (%s)", theme.name, theme.id)
        return theme

    # -- Contrast ---------------------------------------------------------

    def get_contrast_report(
        self,
        theme_id: str | None = None,
        *,
        threshold: float = WCAG_AA_NORMAL_TEXT,
    ) -> ContrastReport:
        """Return the contrast report for one theme or for the active theme."""
        theme = self.get_active_theme() if theme_id is None else self.get_theme(theme_id)
        return check_theme_contrast(theme, threshold=threshold)

    # -- Internal helpers -------------------------------------------------

    def _is_reserved_id(self, theme_id: str) -> bool:
        """Return ``True`` for built-in identifiers and legacy aliases."""
        return theme_id in self._builtin_ids or theme_id in LEGACY_THEME_ALIASES

    @staticmethod
    def _resolve_known_id(theme_id: object) -> str:
        """Normalize a theme identifier and apply legacy aliases."""
        if not isinstance(theme_id, str):
            raise UnknownThemeError("A theme id must be text.", details=f"got {type(theme_id).__name__}")
        candidate = theme_id.strip().lower()
        if not candidate:
            raise UnknownThemeError("A theme id must not be empty.")
        return LEGACY_THEME_ALIASES.get(candidate, candidate)

    def _resolve_available(self, theme_id: object) -> str | None:
        """Return the canonical identifier when the theme is registered."""
        try:
            canonical = self._resolve_known_id(theme_id)
        except UnknownThemeError:
            return None
        return canonical if canonical in self._themes else None
