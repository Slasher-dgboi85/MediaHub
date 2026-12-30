"""Storage of user theme files for MediaHub.

User themes live as one JSON file per theme in the user configuration folder,
in a ``themes`` subfolder (``%APPDATA%\\MediaHub\\themes`` on Windows and
``~/.config/MediaHub/themes`` on Linux).  This folder is separate from the
application settings file, so theme definitions never mix with settings.

Version 1.0-C read theme files.  Version 1.0-D adds safe writing: saving,
updating, loading and deleting custom themes.  The store itself does not know
about the active theme or about editing sessions; the
:class:`~app.themes.customizer.ThemeCustomizer` builds on it.

Safety rules:

* Built-in theme identifiers and their legacy aliases are reserved.  A
  built-in theme can never be written as a user theme and a built-in theme
  file can never be deleted through this store.
* A new theme file never replaces an existing file unless ``overwrite=True``
  is passed.
* Files are written atomically: the content goes to ``<name>.json.tmp`` and
  then replaces the target in one step.  If the write fails, the old file is
  kept and the temporary file is removed.
* A bad theme file is skipped with a warning when all themes are loaded; it
  never stops MediaHub or hides the built-in themes.
* Theme files that Version 1.0-C wrote (without the newer metadata fields and
  with any file name) keep working.  The file that holds a theme is found by
  the theme identifier in the file when its name differs from ``<id>.json``.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.errors import ThemeError
from app.themes.defaults import is_reserved_theme_id
from app.themes.definition import Theme, ThemeValidationError, normalize_theme_id, validate_theme

logger = logging.getLogger(__name__)


class ThemeStorageError(ThemeError):
    """A theme file cannot be read, written or deleted."""


class ThemeNotFoundError(ThemeStorageError):
    """No user theme with the requested identifier exists."""


class ThemeExistsError(ThemeStorageError):
    """A user theme with this identifier already exists."""


class ProtectedThemeError(ThemeError):
    """An operation tried to change, rename, delete or overwrite a built-in theme."""


@dataclass(frozen=True)
class ThemeLoadResult:
    """The themes that were read and the problems that were found."""

    themes: tuple[Theme, ...] = ()
    warnings: tuple[str, ...] = ()


class ThemeStore:
    """Read and write user theme files in one folder.

    ``load_themes`` returns the valid themes in file-name order and a warning
    for every file that cannot be used.  A missing folder is normal and gives
    an empty result.
    """

    def __init__(self, themes_dir: Path) -> None:
        self._themes_dir = Path(themes_dir)

    @property
    def themes_dir(self) -> Path:
        """The folder that holds user theme files."""
        return self._themes_dir

    # -- Paths and lookup -------------------------------------------------

    def theme_file(self, theme_id: str) -> Path:
        """Return the standard file path ``<themes_dir>/<theme_id>.json``.

        Raises
        ------
        ThemeValidationError
            When ``theme_id`` is not a valid theme identifier.
        """
        normalized = normalize_theme_id(theme_id)
        return self._themes_dir / f"{normalized}.json"

    def exists(self, theme_id: str) -> bool:
        """Return ``True`` when a valid user theme with ``theme_id`` exists."""
        try:
            return self._find_theme(theme_id) is not None
        except ThemeError:
            return False

    def load_themes(self) -> ThemeLoadResult:
        """Read every ``*.json`` file in the theme folder.

        A file is skipped with a warning when it cannot be read, is not valid
        JSON, is not valid theme data or is marked as built-in.
        """
        if not self._themes_dir.exists():
            return ThemeLoadResult()
        if not self._themes_dir.is_dir():
            return ThemeLoadResult(
                warnings=(f"The user theme folder {self._themes_dir} is not a folder.",)
            )

        try:
            files = sorted(
                (path for path in self._themes_dir.glob("*.json") if path.is_file()),
                key=lambda path: path.name.lower(),
            )
        except OSError as exc:
            return ThemeLoadResult(
                warnings=(f"The user theme folder {self._themes_dir} cannot be read: {exc}.",)
            )

        themes: list[Theme] = []
        warnings: list[str] = []
        for path in files:
            try:
                text = path.read_text(encoding="utf-8")
            except OSError as exc:
                warnings.append(f"Theme file {path.name} cannot be read: {exc}.")
                continue
            try:
                data = json.loads(text)
            except json.JSONDecodeError as exc:
                warnings.append(
                    f"Theme file {path.name} is not valid JSON: {exc.msg} "
                    f"(line {exc.lineno}, column {exc.colno})."
                )
                continue
            try:
                theme = Theme.from_dict(data)
            except ThemeValidationError as exc:
                warnings.append(f"Theme file {path.name} is invalid: {exc}")
                continue
            if theme.built_in:
                warnings.append(
                    f"Theme file {path.name} is marked as built-in and was skipped."
                )
                continue
            themes.append(theme)

        return ThemeLoadResult(themes=tuple(themes), warnings=tuple(warnings))

    def load_theme(self, theme_id: str) -> Theme:
        """Return one user theme from the theme folder.

        Legacy Version 1.0-C files whose file name is not ``<id>.json`` are
        found by the identifier inside the file.

        Raises
        ------
        ThemeNotFoundError
            When no user theme with ``theme_id`` exists.
        ThemeStorageError
            When the theme file cannot be read or is not valid JSON.
        ThemeValidationError
            When the theme data in the file is not valid.
        """
        found = self._find_theme(theme_id)
        if found is None:
            normalized = normalize_theme_id(theme_id)
            raise ThemeNotFoundError(
                f"Theme '{normalized}' was not found in the user theme folder.",
                details=str(self._themes_dir),
            )
        return found[1]

    # -- Writing and deleting ---------------------------------------------

    def save_theme(self, theme: Theme | Mapping[str, Any], *, overwrite: bool = False) -> Path:
        """Validate ``theme`` and write it as ``<theme_id>.json``.

        The write is atomic.  When an older Version 1.0-C file with a
        different file name holds the same theme identifier and the save
        succeeds, that old file is removed so the theme is not loaded twice.

        Raises
        ------
        ProtectedThemeError
            When the theme is marked as built-in or uses a reserved identifier.
        ThemeValidationError
            When the theme data is not valid.
        ThemeExistsError
            When a theme with this identifier already exists and ``overwrite``
            is false.
        ThemeStorageError
            When the folder or file cannot be written.  The old file, when it
            exists, is kept unchanged.
        """
        validated = validate_theme(theme)
        if validated.built_in:
            raise ProtectedThemeError(
                "A built-in theme cannot be saved as a user theme.",
                details=f"theme '{validated.id}'",
            )
        if is_reserved_theme_id(validated.id):
            raise ProtectedThemeError(
                f"Theme id '{validated.id}' is reserved for a built-in theme.",
                details="choose a different id for a custom theme",
            )

        destination = self.theme_file(validated.id)
        existing: Path | None = None
        try:
            located = self._find_theme(validated.id)
        except ThemeError:
            located = None
        if located is not None:
            existing = located[0]
        elif destination.exists():
            # A broken or mismatched file already uses this file name.
            existing = destination
        if existing is not None and not overwrite:
            raise ThemeExistsError(
                f"Theme '{validated.id}' already exists.",
                details=f"file: {existing.name}; pass overwrite=True to replace it",
            )

        other_files = self._other_files_for_id(validated.id, keep=destination)

        try:
            self._themes_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ThemeStorageError(
                "Cannot create the user theme folder.",
                details=f"{self._themes_dir}: {exc}",
            ) from exc

        payload = json.dumps(validated.to_dict(), indent=2, ensure_ascii=False) + "\n"
        temp_file = destination.with_name(destination.name + ".tmp")
        try:
            temp_file.write_text(payload, encoding="utf-8")
            os.replace(temp_file, destination)
        except OSError as exc:
            try:
                temp_file.unlink(missing_ok=True)
            except OSError:
                pass
            raise ThemeStorageError(
                "Cannot write the theme file.",
                details=f"{destination}: {exc}",
            ) from exc

        for old_file in other_files:
            try:
                old_file.unlink()
            except OSError as exc:
                logger.warning(
                    "Old theme file %s could not be removed after saving '%s': %s",
                    old_file,
                    validated.id,
                    exc,
                )
        logger.info("Saved user theme %s (%s) at %s", validated.name, validated.id, destination)
        return destination

    def delete_theme(self, theme_id: str) -> None:
        """Delete the file of the user theme ``theme_id``.

        Raises
        ------
        ProtectedThemeError
            When ``theme_id`` is a reserved built-in identifier.
        ThemeNotFoundError
            When no user theme with this identifier exists.
        ThemeStorageError
            When the file cannot be deleted.
        """
        normalized = normalize_theme_id(theme_id)
        if is_reserved_theme_id(normalized):
            raise ProtectedThemeError(
                f"Theme '{normalized}' is a built-in theme and cannot be deleted."
            )
        found = self._find_theme(normalized)
        if found is None:
            raise ThemeNotFoundError(
                f"Theme '{normalized}' was not found in the user theme folder.",
                details=str(self._themes_dir),
            )
        path, theme = found
        if theme.built_in:
            raise ProtectedThemeError(
                f"Theme '{normalized}' is marked as built-in and cannot be deleted.",
                details=path.name,
            )
        try:
            path.unlink()
        except FileNotFoundError as exc:
            raise ThemeNotFoundError(
                f"Theme '{normalized}' was not found in the user theme folder.",
                details=str(self._themes_dir),
            ) from exc
        except OSError as exc:
            raise ThemeStorageError(
                f"Theme file {path.name} cannot be deleted.",
                details=f"{path}: {exc}",
            ) from exc
        logger.info("Deleted user theme %s at %s", normalized, path)

    # -- Internal helpers -------------------------------------------------

    def _read_theme_file(self, path: Path) -> Theme:
        """Read and validate one theme file.

        Raises ``ThemeStorageError`` for read and JSON problems and
        ``ThemeValidationError`` for invalid theme data.
        """
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ThemeStorageError(
                f"Theme file {path.name} cannot be read.",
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

    def _find_theme(self, theme_id: str) -> tuple[Path, Theme] | None:
        """Find the file and theme for a user theme identifier."""
        normalized = normalize_theme_id(theme_id)
        expected = self.theme_file(normalized)
        if expected.is_file():
            theme = self._read_theme_file(expected)
            if theme.id != normalized:
                raise ThemeValidationError(
                    f"Theme file {expected.name} holds theme '{theme.id}', not '{normalized}'.",
                )
            if theme.built_in:
                raise ProtectedThemeError(
                    f"Theme file {expected.name} is marked as built-in and cannot be used as a user theme.",
                )
            return expected, theme
        if not self._themes_dir.is_dir():
            return None
        try:
            files = sorted(
                (path for path in self._themes_dir.glob("*.json") if path.is_file()),
                key=lambda path: path.name.lower(),
            )
        except OSError as exc:
            raise ThemeStorageError(
                f"The user theme folder {self._themes_dir} cannot be read.",
                details=str(exc),
            ) from exc
        for path in files:
            if path == expected:
                continue
            try:
                theme = self._read_theme_file(path)
            except ThemeError:
                continue
            if theme.id == normalized and not theme.built_in:
                return path, theme
        return None

    def _other_files_for_id(self, theme_id: str, *, keep: Path) -> list[Path]:
        """Return other theme files that hold the same theme identifier."""
        if not self._themes_dir.is_dir():
            return []
        try:
            files = sorted(
                (path for path in self._themes_dir.glob("*.json") if path.is_file()),
                key=lambda path: path.name.lower(),
            )
        except OSError:
            return []
        result: list[Path] = []
        for path in files:
            if path == keep:
                continue
            try:
                theme = self._read_theme_file(path)
            except ThemeError:
                continue
            if theme.id == theme_id and not theme.built_in:
                result.append(path)
        return result
