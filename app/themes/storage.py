"""Read-only storage of user theme files for MediaHub.

User themes live as one JSON file per theme in the user configuration folder,
in a ``themes`` subfolder (``%APPDATA%\\MediaHub\\themes`` on Windows and
``~/.config/MediaHub/themes`` on Linux).  This folder is separate from the
application settings file, so theme definitions never mix with settings.

Version 1.0-C only reads theme files.  Saving, renaming and deleting user
themes belong to Version 1.0-D.  A bad theme file is skipped with a warning;
it never stops MediaHub or hides the built-in themes.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from app.themes.definition import Theme, ThemeValidationError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ThemeLoadResult:
    """The themes that were read and the problems that were found."""

    themes: tuple[Theme, ...] = ()
    warnings: tuple[str, ...] = ()


class ThemeStore:
    """Read user theme files from one folder.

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
