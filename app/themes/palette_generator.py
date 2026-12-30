"""Monochromatic palette generator for MediaHub themes.

The generator takes one base colour and builds a coordinated set of shades in
the HSL colour space.  HSL separates hue, saturation and lightness, so a
monochromatic palette keeps the hue of the base colour and changes only its
lightness and saturation.  Only the Python standard library is used.

How a palette is built
----------------------
1. The base colour (HEX text or three RGB values) is converted to HSL.
2. The saturation of the base is multiplied by the ``saturation`` setting
   (0.0 gives grey, 1.0 keeps the base saturation, up to 2.0 gives more
   saturation, clamped at full saturation).
3. ``shade_count`` lightness steps are placed evenly between ``min_lightness``
   and ``max_lightness``.  The shades are ordered from dark to light.
4. The ``brightness`` setting moves every shade toward black (negative values
   down to -1.0) or toward white (positive values up to +1.0).
5. Each shade is converted back to ``#RRGGBB`` in upper case.

The result is predictable: the same settings always give the same colours.
Invalid colours raise :class:`~app.themes.colors.ColorError`; invalid palette
settings raise :class:`PaletteError` with a clear message.
"""

from __future__ import annotations

import colorsys
import math
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from app.core.errors import ThemeError
from app.themes.colors import ColorInput, RGB, normalize_color, parse_color, rgb_to_hex

DEFAULT_SHADE_COUNT = 9
"""Default number of shades in a generated palette (darkest to lightest)."""

MIN_SHADE_COUNT = 2
"""Smallest allowed number of shades."""

MAX_SHADE_COUNT = 32
"""Largest allowed number of shades."""

DEFAULT_MIN_LIGHTNESS = 0.06
"""Default lightness of the darkest shade (0.0 is black, 1.0 is white)."""

DEFAULT_MAX_LIGHTNESS = 0.96
"""Default lightness of the lightest shade (0.0 is black, 1.0 is white)."""

DEFAULT_SATURATION = 1.0
"""Default saturation factor: 1.0 keeps the saturation of the base colour."""

DEFAULT_BRIGHTNESS = 0.0
"""Default brightness shift: 0.0 keeps the generated lightness values."""

MIN_SATURATION_FACTOR = 0.0
"""Smallest saturation factor (0.0 removes all colour)."""

MAX_SATURATION_FACTOR = 2.0
"""Largest saturation factor (values above 1.0 add saturation, up to full)."""


class PaletteError(ThemeError, ValueError):
    """A palette setting is not valid.

    The error is both a :class:`ThemeError` and a ``ValueError``.
    """


def _clamp(value: float, minimum: float, maximum: float) -> float:
    """Return ``value`` limited to the range ``minimum`` to ``maximum``."""
    return max(minimum, min(maximum, value))


def _channel(value: float) -> int:
    """Convert a 0.0 to 1.0 colour channel to a whole number from 0 to 255."""
    return int(_clamp(value * 255.0 + 0.5, 0, 255))


def color_to_hsl(color: ColorInput) -> tuple[float, float, float]:
    """Return ``(hue, saturation, lightness)`` for a colour.

    ``hue`` is in degrees from 0.0 to 360.0, ``saturation`` and ``lightness``
    are from 0.0 to 1.0.

    Raises
    ------
    ColorError
        When ``color`` is not a valid colour.
    """
    red, green, blue = parse_color(color)
    hue, lightness, saturation = colorsys.rgb_to_hls(red / 255.0, green / 255.0, blue / 255.0)
    degrees = hue * 360.0
    if degrees >= 360.0 or math.isclose(degrees, 360.0, abs_tol=1e-9):
        degrees = 0.0
    return degrees, saturation, lightness


def hsl_to_hex(hue: float, saturation: float, lightness: float) -> str:
    """Convert HSL values to ``#RRGGBB`` in upper case.

    ``hue`` is in degrees and wraps around; ``saturation`` and ``lightness``
    are limited to the range 0.0 to 1.0.

    Raises
    ------
    PaletteError
        When a value is not a number.
    """
    hue_value = _validate_number(hue, "hue", minimum=None, maximum=None)
    saturation_value = _validate_number(saturation, "saturation", minimum=0.0, maximum=1.0)
    lightness_value = _validate_number(lightness, "lightness", minimum=0.0, maximum=1.0)
    red, green, blue = colorsys.hls_to_rgb(
        (hue_value % 360.0) / 360.0,
        lightness_value,
        saturation_value,
    )
    return rgb_to_hex(_channel(red), _channel(green), _channel(blue))


def _validate_number(
    value: object,
    name: str,
    *,
    minimum: float | None,
    maximum: float | None,
) -> float:
    """Check that ``value`` is a number within the allowed range."""
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        if minimum is not None and maximum is not None:
            raise PaletteError(
                f"The {name} must be a number from {minimum:g} to {maximum:g}.",
                details=f"got {value!r}",
            )
        raise PaletteError(f"The {name} must be a number.", details=f"got {value!r}")
    number = float(value)
    if minimum is not None and number < minimum:
        raise PaletteError(
            f"The {name} must be from {minimum:g} to {maximum:g}.",
            details=f"got {value!r}",
        )
    if maximum is not None and number > maximum:
        raise PaletteError(
            f"The {name} must be from {minimum:g} to {maximum:g}.",
            details=f"got {value!r}",
        )
    return number


def _validate_shade_count(value: object) -> int:
    """Check the number of shades and return it as a whole number."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise PaletteError(
            f"The shade count must be a whole number from {MIN_SHADE_COUNT} to {MAX_SHADE_COUNT}.",
            details=f"got {value!r}",
        )
    if not MIN_SHADE_COUNT <= value <= MAX_SHADE_COUNT:
        raise PaletteError(
            f"The shade count must be from {MIN_SHADE_COUNT} to {MAX_SHADE_COUNT}.",
            details=f"got {value}",
        )
    return value


def _shift_lightness(lightness: float, brightness: float) -> float:
    """Move a lightness value toward black (negative) or white (positive)."""
    if brightness >= 0.0:
        result = lightness + brightness * (1.0 - lightness)
    else:
        result = lightness * (1.0 + brightness)
    return _clamp(result, 0.0, 1.0)


def adjust_saturation(color: ColorInput, amount: float) -> str:
    """Return ``color`` with its saturation multiplied by ``amount``.

    ``amount`` is from 0.0 to 2.0.  0.0 removes all colour and gives a grey of
    the same lightness.  1.0 keeps the colour unchanged.  Values above 1.0
    add saturation, limited to full saturation.  Hue and lightness stay the
    same.

    Raises
    ------
    ColorError
        When ``color`` is not a valid colour.
    PaletteError
        When ``amount`` is not a number from 0.0 to 2.0.
    """
    hue, saturation, lightness = color_to_hsl(color)
    factor = _validate_number(
        amount,
        "saturation amount",
        minimum=MIN_SATURATION_FACTOR,
        maximum=MAX_SATURATION_FACTOR,
    )
    return hsl_to_hex(hue, _clamp(saturation * factor, 0.0, 1.0), lightness)


def adjust_brightness(color: ColorInput, amount: float) -> str:
    """Return ``color`` moved toward black or white by ``amount``.

    ``amount`` is from -1.0 to +1.0.  0.0 keeps the colour unchanged.  -1.0
    gives black and +1.0 gives white.  Hue and saturation stay the same.
    Positive values add the given part of the remaining distance to white;
    negative values remove the given part of the lightness.

    Raises
    ------
    ColorError
        When ``color`` is not a valid colour.
    PaletteError
        When ``amount`` is not a number from -1.0 to 1.0.
    """
    hue, saturation, lightness = color_to_hsl(color)
    shift = _validate_number(amount, "brightness amount", minimum=-1.0, maximum=1.0)
    return hsl_to_hex(hue, saturation, _shift_lightness(lightness, shift))


@dataclass(frozen=True)
class Palette:
    """One generated monochromatic palette.

    ``shades`` holds the colours as ``#RRGGBB`` text from the darkest shade
    to the lightest shade.  A palette is read-only and can be iterated over
    and indexed like a tuple.
    """

    base_color: str
    shades: tuple[str, ...]
    min_lightness: float = DEFAULT_MIN_LIGHTNESS
    max_lightness: float = DEFAULT_MAX_LIGHTNESS
    saturation: float = DEFAULT_SATURATION
    brightness: float = DEFAULT_BRIGHTNESS

    @property
    def shade_count(self) -> int:
        """The number of shades in this palette."""
        return len(self.shades)

    @property
    def darkest(self) -> str:
        """The darkest shade."""
        return self.shades[0]

    @property
    def lightest(self) -> str:
        """The lightest shade."""
        return self.shades[-1]

    @property
    def middle(self) -> str:
        """The shade in the middle (the upper middle when the count is even)."""
        return self.shades[len(self.shades) // 2]

    def __len__(self) -> int:
        return len(self.shades)

    def __iter__(self) -> Iterator[str]:
        return iter(self.shades)

    def __getitem__(self, index: int) -> str:
        return self.shades[index]

    def to_dict(self) -> dict[str, Any]:
        """Return the palette as plain data for logs, previews or JSON."""
        return {
            "base_color": self.base_color,
            "shade_count": self.shade_count,
            "min_lightness": self.min_lightness,
            "max_lightness": self.max_lightness,
            "saturation": self.saturation,
            "brightness": self.brightness,
            "shades": list(self.shades),
        }


def generate_palette(
    base_color: ColorInput,
    *,
    shade_count: int = DEFAULT_SHADE_COUNT,
    min_lightness: float = DEFAULT_MIN_LIGHTNESS,
    max_lightness: float = DEFAULT_MAX_LIGHTNESS,
    saturation: float = DEFAULT_SATURATION,
    brightness: float = DEFAULT_BRIGHTNESS,
) -> Palette:
    """Generate a monochromatic palette from one base colour.

    Parameters
    ----------
    base_color:
        HEX text (``"#2563EB"``, ``"#abc"``) or three RGB values from 0 to
        255.  Its hue is used for every shade and its saturation is the
        starting point for the saturation setting.
    shade_count:
        Number of shades, a whole number from 2 to 32.  Default 9.
    min_lightness:
        Lightness of the darkest shade, 0.0 to 1.0.  Default 0.06.
    max_lightness:
        Lightness of the lightest shade, 0.0 to 1.0.  Must be greater than
        ``min_lightness``.  Default 0.96.
    saturation:
        Saturation factor from 0.0 to 2.0.  Default 1.0.
    brightness:
        Brightness shift from -1.0 (black) to +1.0 (white), applied to every
        shade after the lightness steps.  Default 0.0.

    Returns
    -------
    Palette
        The shades ordered from dark to light.

    Raises
    ------
    ColorError
        When ``base_color`` is not a valid colour.
    PaletteError
        When a setting is not valid.
    """
    normalized_base = normalize_color(base_color)
    hue, base_saturation, _ = color_to_hsl(normalized_base)

    count = _validate_shade_count(shade_count)
    lowest = _validate_number(min_lightness, "minimum lightness", minimum=0.0, maximum=1.0)
    highest = _validate_number(max_lightness, "maximum lightness", minimum=0.0, maximum=1.0)
    if lowest >= highest:
        raise PaletteError(
            "The minimum lightness must be lower than the maximum lightness.",
            details=f"got minimum lightness {min_lightness!r} and maximum lightness {max_lightness!r}",
        )
    saturation_factor = _validate_number(
        saturation,
        "saturation",
        minimum=MIN_SATURATION_FACTOR,
        maximum=MAX_SATURATION_FACTOR,
    )
    brightness_shift = _validate_number(
        brightness,
        "brightness",
        minimum=-1.0,
        maximum=1.0,
    )

    shade_saturation = _clamp(base_saturation * saturation_factor, 0.0, 1.0)
    shades: list[str] = []
    for index in range(count):
        fraction = index / (count - 1)
        lightness = lowest + fraction * (highest - lowest)
        lightness = _shift_lightness(lightness, brightness_shift)
        shades.append(hsl_to_hex(hue, shade_saturation, lightness))

    return Palette(
        base_color=normalized_base,
        shades=tuple(shades),
        min_lightness=lowest,
        max_lightness=highest,
        saturation=saturation_factor,
        brightness=brightness_shift,
    )


def generate_shades(
    base_color: ColorInput,
    *,
    shade_count: int = DEFAULT_SHADE_COUNT,
    min_lightness: float = DEFAULT_MIN_LIGHTNESS,
    max_lightness: float = DEFAULT_MAX_LIGHTNESS,
    saturation: float = DEFAULT_SATURATION,
    brightness: float = DEFAULT_BRIGHTNESS,
) -> tuple[str, ...]:
    """Return only the shade colours of :func:`generate_palette`.

    The shades are ordered from dark to light.  See :func:`generate_palette`
    for the parameters and errors.
    """
    return generate_palette(
        base_color,
        shade_count=shade_count,
        min_lightness=min_lightness,
        max_lightness=max_lightness,
        saturation=saturation,
        brightness=brightness,
    ).shades


def get_palette_preview_data(
    palette_or_color: Palette | ColorInput,
    /,
    **settings: Any,
) -> list[dict[str, Any]]:
    """Return ready-to-display data for every shade of a palette.

    Pass a :class:`Palette` or a base colour.  When a base colour is given,
    the keyword settings of :func:`generate_palette` (for example
    ``shade_count=5``) are accepted.

    Each entry is a dictionary with:

    ``index``
        Position in the palette, 0 for the darkest shade.
    ``hex``
        The shade as ``#RRGGBB``.
    ``rgb``
        ``(red, green, blue)`` values from 0 to 255.
    ``hue``, ``saturation``, ``lightness``
        HSL values (hue in degrees, the others from 0.0 to 1.0).
    ``is_light`` / ``is_dark``
        ``True`` when the lightness is at least 0.5 / below 0.5.

    Raises
    ------
    ColorError
        When a base colour is not valid.
    PaletteError
        When the palette or the settings are not valid, or when settings are
        passed together with an existing :class:`Palette`.
    """
    if isinstance(palette_or_color, Palette):
        if settings:
            raise PaletteError(
                "Pass palette settings only with a base colour, not with a Palette.",
                details="settings: " + ", ".join(sorted(settings)),
            )
        palette = palette_or_color
    else:
        palette = generate_palette(palette_or_color, **settings)

    result: list[dict[str, Any]] = []
    for index, shade in enumerate(palette.shades):
        hue, saturation, lightness = color_to_hsl(shade)
        red, green, blue = parse_color(shade)
        rgb: RGB = (red, green, blue)
        result.append(
            {
                "index": index,
                "hex": shade,
                "rgb": rgb,
                "hue": hue,
                "saturation": saturation,
                "lightness": lightness,
                "is_light": lightness >= 0.5,
                "is_dark": lightness < 0.5,
            }
        )
    return result
