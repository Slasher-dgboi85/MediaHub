"""Theme definition and validation for MediaHub.

A :class:`Theme` is an immutable object.  It always holds a valid identifier,
a display name, a category and a normalized colour for every required
semantic token.  Use :meth:`Theme.from_dict` to read theme data (for example
from JSON) and :meth:`Theme.to_dict` to write it.

Unknown fields in theme data are kept in :attr:`Theme.metadata` and are
written back by :meth:`Theme.to_dict`, so a theme from a newer version does
not lose information that this version does not understand yet.

Invalid theme data raises :class:`ThemeValidationError` with a clear message.
No value is replaced by a hidden default colour.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from app.core.errors import ThemeError
from app.themes.colors import ColorError, normalize_hex
from app.themes.tokens import REQUIRED_TOKENS, SemanticToken, UnknownTokenError, coerce_token

THEME_FORMAT_VERSION = 1
"""Version of the theme data format that this release reads and writes."""

_MAX_THEME_ID_LENGTH = 64
_MAX_NAME_LENGTH = 80
_MAX_DESCRIPTION_LENGTH = 500

_THEME_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_REQUIRED_FIELDS: tuple[str, ...] = ("id", "name", "colors")
_KNOWN_FIELDS: frozenset[str] = frozenset(
    {"id", "name", "description", "category", "colors", "built_in", "format_version"}
)


class ThemeValidationError(ThemeError):
    """Theme data or a theme value is missing or not valid."""


class ThemeCategory(StrEnum):
    """The general kind of a theme."""

    LIGHT = "light"
    DARK = "dark"
    PURE_BLACK = "pure_black"
    CUSTOM = "custom"


def normalize_theme_id(value: object) -> str:
    """Return a theme identifier in its canonical form.

    Identifiers use lowercase letters, numbers, ``-`` and ``_`` and start with
    a letter or a number.  Spaces around the text are ignored.

    Raises
    ------
    ThemeValidationError
        When ``value`` is not text or does not follow the identifier rules.
    """
    if not isinstance(value, str):
        raise ThemeValidationError("A theme id must be text.", details=f"got {type(value).__name__}")
    candidate = value.strip().lower()
    if not candidate:
        raise ThemeValidationError("A theme id must not be empty.")
    if len(candidate) > _MAX_THEME_ID_LENGTH:
        raise ThemeValidationError(f"A theme id must be at most {_MAX_THEME_ID_LENGTH} characters.")
    if _THEME_ID_PATTERN.fullmatch(candidate) is None:
        raise ThemeValidationError(
            "A theme id must use only letters, numbers, '-' and '_' and start with a letter or number.",
            details=f"got {value!r}",
        )
    return candidate


def _validate_text(value: object, field_name: str, *, max_length: int, allow_empty: bool) -> str:
    """Validate a text field of a theme and return it without outer spaces."""
    if not isinstance(value, str):
        raise ThemeValidationError(
            f"Theme field '{field_name}' must be text.",
            details=f"got {type(value).__name__}",
        )
    text = value.strip()
    if not allow_empty and not text:
        raise ThemeValidationError(f"Theme field '{field_name}' must not be empty.")
    if len(text) > max_length:
        raise ThemeValidationError(f"Theme field '{field_name}' must be at most {max_length} characters.")
    return text


def _coerce_category(value: object) -> ThemeCategory:
    """Return ``value`` as a :class:`ThemeCategory`."""
    if isinstance(value, ThemeCategory):
        return value
    if isinstance(value, str):
        try:
            return ThemeCategory(value.strip().lower())
        except ValueError:
            pass
    choices = ", ".join(member.value for member in ThemeCategory)
    raise ThemeValidationError(
        "Theme field 'category' is not valid.",
        details=f"got {value!r}; expected one of: {choices}",
    )


def _normalize_metadata(value: object) -> Mapping[str, Any]:
    """Return a read-only copy of the theme metadata."""
    if not isinstance(value, Mapping):
        raise ThemeValidationError(
            "Theme metadata must be a mapping.",
            details=f"got {type(value).__name__}",
        )
    cleaned: dict[str, Any] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise ThemeValidationError("Theme metadata keys must be text.", details=f"got {key!r}")
        cleaned[key] = copy.deepcopy(item)
    return MappingProxyType(cleaned)


def _normalize_colors(theme_id: str, colors: object) -> Mapping[SemanticToken, str]:
    """Validate and normalize the colour mapping of a theme."""
    if not isinstance(colors, Mapping):
        raise ThemeValidationError(
            f"Theme '{theme_id}' colours must be a mapping of token names to HEX colours.",
            details=f"got {type(colors).__name__}",
        )
    normalized: dict[SemanticToken, str] = {}
    for key, value in colors.items():
        try:
            token = coerce_token(key)  # type: ignore[arg-type]
        except UnknownTokenError as exc:
            raise ThemeValidationError(
                f"Theme '{theme_id}' uses an unknown colour token.",
                details=str(exc),
            ) from exc
        try:
            normalized[token] = normalize_hex(value)  # type: ignore[arg-type]
        except ColorError as exc:
            raise ThemeValidationError(
                f"Theme '{theme_id}' has an invalid colour for '{token.value}'.",
                details=str(exc),
            ) from exc
    missing = [token.value for token in REQUIRED_TOKENS if token not in normalized]
    if missing:
        raise ThemeValidationError(
            f"Theme '{theme_id}' is missing required colour tokens: " + ", ".join(missing),
        )
    return MappingProxyType({token: normalized[token] for token in REQUIRED_TOKENS})


@dataclass(frozen=True)
class Theme:
    """One complete, validated theme.

    All fields are checked when the object is created.  The colour values and
    the metadata are read-only mappings.
    """

    id: str
    name: str
    colors: Mapping[SemanticToken, str]
    description: str = ""
    category: ThemeCategory = ThemeCategory.CUSTOM
    built_in: bool = False
    format_version: int = THEME_FORMAT_VERSION
    metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "id", normalize_theme_id(self.id))
        object.__setattr__(
            self,
            "name",
            _validate_text(self.name, "name", max_length=_MAX_NAME_LENGTH, allow_empty=False),
        )
        object.__setattr__(
            self,
            "description",
            _validate_text(
                self.description,
                "description",
                max_length=_MAX_DESCRIPTION_LENGTH,
                allow_empty=True,
            ),
        )
        object.__setattr__(self, "category", _coerce_category(self.category))
        if not isinstance(self.built_in, bool):
            raise ThemeValidationError(
                "Theme field 'built_in' must be true or false.",
                details=f"got {self.built_in!r}",
            )
        if (
            isinstance(self.format_version, bool)
            or not isinstance(self.format_version, int)
            or not 1 <= self.format_version <= THEME_FORMAT_VERSION
        ):
            raise ThemeValidationError(
                f"Theme field 'format_version' must be a whole number from 1 to {THEME_FORMAT_VERSION}.",
                details=f"got {self.format_version!r}",
            )
        object.__setattr__(self, "metadata", _normalize_metadata(self.metadata))
        object.__setattr__(self, "colors", _normalize_colors(self.id, self.colors))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Theme":
        """Create a theme from a mapping, for example data read from JSON.

        Fields that this version does not know are kept as metadata.

        Raises
        ------
        ThemeValidationError
            When the data is not a mapping, misses a required field or holds an
            invalid value.
        """
        if not isinstance(data, Mapping):
            raise ThemeValidationError(
                "Theme data must be a mapping (a JSON object).",
                details=f"got {type(data).__name__}",
            )
        missing = [name for name in _REQUIRED_FIELDS if name not in data]
        if missing:
            raise ThemeValidationError(
                "Theme data is missing required fields: " + ", ".join(missing),
            )
        metadata = {key: value for key, value in data.items() if key not in _KNOWN_FIELDS}
        return cls(
            id=data["id"],
            name=data["name"],
            description=data.get("description", ""),
            category=data.get("category", ThemeCategory.CUSTOM),
            colors=data["colors"],
            built_in=data.get("built_in", False),
            format_version=data.get("format_version", THEME_FORMAT_VERSION),
            metadata=metadata,
        )

    def to_dict(self) -> dict[str, Any]:
        """Return the theme as plain data that can be written as JSON."""
        result: dict[str, Any] = {
            "format_version": self.format_version,
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "category": self.category.value,
            "built_in": self.built_in,
            "colors": {token.value: self.colors[token] for token in REQUIRED_TOKENS},
        }
        for key in sorted(self.metadata):
            if key not in result:
                result[key] = copy.deepcopy(self.metadata[key])
        return result

    def with_colors(self, changes: Mapping[SemanticToken | str, str]) -> "Theme":
        """Return a copy of this theme with the given colours replaced.

        Raises
        ------
        ThemeValidationError
            When ``changes`` is not a mapping or holds an invalid token or
            colour.
        """
        if not isinstance(changes, Mapping):
            raise ThemeValidationError(
                "Theme colour changes must be a mapping.",
                details=f"got {type(changes).__name__}",
            )
        merged: dict[SemanticToken | str, str] = {
            token: colour for token, colour in self.colors.items()
        }
        merged.update(changes)
        return Theme(
            id=self.id,
            name=self.name,
            description=self.description,
            category=self.category,
            colors=merged,
            built_in=self.built_in,
            format_version=self.format_version,
            metadata=self.metadata,
        )


def validate_theme(data: Theme | Mapping[str, Any]) -> Theme:
    """Return a valid :class:`Theme` for ``data``.

    A :class:`Theme` is returned unchanged.  A mapping is converted with
    :meth:`Theme.from_dict`.

    Raises
    ------
    ThemeValidationError
        When the data is not valid.
    """
    if isinstance(data, Theme):
        return data
    if isinstance(data, Mapping):
        return Theme.from_dict(data)
    raise ThemeValidationError(
        "Theme data must be a Theme or a mapping.",
        details=f"got {type(data).__name__}",
    )
