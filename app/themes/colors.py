"""Colour utilities for MediaHub themes.

Every theme colour is stored as a six-digit HEX colour in upper case, for
example ``"#2563EB"``.  This module is the only place that converts between
HEX and RGB values.  Invalid input raises :class:`ColorError`; colours are
never changed silently.

Supported input:

* Six-digit HEX: ``"#2563EB"``.
* Three-digit shorthand: ``"#ABC"`` becomes ``"#AABBCC"``.
* RGB: three whole numbers from 0 to 255.
"""

from __future__ import annotations

import re

from app.core.errors import ThemeError

RGB = tuple[int, int, int]
"""Red, green and blue channel values, each from 0 to 255."""

ColorInput = str | tuple[int, int, int] | list[int]
"""Any colour value that the colour utilities accept."""

_HEX_PATTERN = re.compile(r"^#([0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})$")
_MIN_CHANNEL = 0
_MAX_CHANNEL = 255


class ColorError(ThemeError, ValueError):
    """A HEX or RGB colour value is not valid.

    The error is both a :class:`ThemeError` and a ``ValueError``, so callers
    can catch it with either type.
    """


def normalize_hex(value: str) -> str:
    """Return ``value`` as ``#RRGGBB`` in upper case.

    A leading ``#`` is required.  Three-digit shorthand is expanded, so
    ``"#abc"`` becomes ``"#AABBCC"``.  Spaces around the text are ignored.

    Raises
    ------
    ColorError
        When ``value`` is not text or is not a valid HEX colour.
    """
    if not isinstance(value, str):
        raise ColorError("A HEX colour must be text.", details=f"got {type(value).__name__}")
    text = value.strip()
    match = _HEX_PATTERN.fullmatch(text)
    if match is None:
        raise ColorError(
            "A HEX colour must be '#RGB' or '#RRGGBB' and use only 0-9 and A-F.",
            details=f"got {value!r}",
        )
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)
    return f"#{digits.upper()}"


def is_valid_hex(value: object) -> bool:
    """Return ``True`` when ``value`` is a HEX colour that can be normalized."""
    try:
        normalize_hex(value)  # type: ignore[arg-type]
    except ColorError:
        return False
    return True


def hex_to_rgb(value: str) -> RGB:
    """Convert a HEX colour to ``(red, green, blue)`` values from 0 to 255.

    Raises
    ------
    ColorError
        When ``value`` is not a valid HEX colour.
    """
    normalized = normalize_hex(value)
    return (
        int(normalized[1:3], 16),
        int(normalized[3:5], 16),
        int(normalized[5:7], 16),
    )


def _validate_channel(value: object, name: str) -> int:
    """Check one RGB channel value and return it as a whole number."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ColorError(
            f"The {name} channel must be a whole number from {_MIN_CHANNEL} to {_MAX_CHANNEL}.",
            details=f"got {value!r}",
        )
    if not _MIN_CHANNEL <= value <= _MAX_CHANNEL:
        raise ColorError(
            f"The {name} channel must be from {_MIN_CHANNEL} to {_MAX_CHANNEL}.",
            details=f"got {value}",
        )
    return value


def rgb_to_hex(red: int, green: int, blue: int) -> str:
    """Convert three RGB channel values to ``#RRGGBB`` in upper case.

    Raises
    ------
    ColorError
        When a channel is not a whole number from 0 to 255.
    """
    channels = (
        _validate_channel(red, "red"),
        _validate_channel(green, "green"),
        _validate_channel(blue, "blue"),
    )
    return "#" + "".join(f"{channel:02X}" for channel in channels)


def normalize_color(value: ColorInput) -> str:
    """Return any supported colour input as ``#RRGGBB`` in upper case.

    Accepts HEX text (``"#2563EB"`` or ``"#abc"``) or a tuple or list of
    three RGB channel values from 0 to 255.  This keeps colour
    representations consistent across the theme customizer and the palette
    generator.

    Raises
    ------
    ColorError
        When ``value`` is not a valid colour.
    """
    if isinstance(value, str):
        return normalize_hex(value)
    if isinstance(value, (tuple, list)):
        return rgb_to_hex(*parse_color(value))
    raise ColorError(
        "A colour must be HEX text or three RGB channel values.",
        details=f"got {type(value).__name__}",
    )


def parse_color(value: ColorInput) -> RGB:
    """Return ``value`` as RGB channel values.

    ``value`` can be HEX text or a tuple or list of three RGB channel values.

    Raises
    ------
    ColorError
        When ``value`` is not a valid colour.
    """
    if isinstance(value, str):
        return hex_to_rgb(value)
    if isinstance(value, (tuple, list)):
        if len(value) != 3:
            raise ColorError(
                "An RGB colour must have exactly three channel values.",
                details=f"got {value!r}",
            )
        red, green, blue = value
        return (
            _validate_channel(red, "red"),
            _validate_channel(green, "green"),
            _validate_channel(blue, "blue"),
        )
    raise ColorError(
        "A colour must be HEX text or three RGB channel values.",
        details=f"got {type(value).__name__}",
    )
