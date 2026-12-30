"""WCAG contrast calculations and warnings for MediaHub themes.

The functions follow the WCAG 2.x definition of relative luminance and
contrast ratio:

* Each sRGB channel is converted to linear light.
* Luminance = 0.2126 R + 0.7152 G + 0.0722 B.
* Contrast ratio = (lighter luminance + 0.05) / (darker luminance + 0.05).

A ratio from 1:1 (same colour) to 21:1 (black and white) is possible.  WCAG
level AA asks for 4.5:1 for normal text.  A low ratio gives a warning; it
never stops the user from choosing a theme.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.themes.colors import ColorInput, parse_color
from app.themes.definition import Theme
from app.themes.tokens import SemanticToken, coerce_token

WCAG_AA_NORMAL_TEXT = 4.5
"""Minimum contrast ratio for normal text at WCAG level AA."""

WCAG_AA_LARGE_TEXT = 3.0
"""Minimum contrast ratio for large text at WCAG level AA."""

WCAG_AAA_NORMAL_TEXT = 7.0
"""Minimum contrast ratio for normal text at WCAG level AAA."""


def relative_luminance(color: ColorInput) -> float:
    """Return the relative luminance of ``color`` from 0.0 to 1.0.

    ``color`` is HEX text or three RGB channel values.  Black is 0.0 and
    white is 1.0.

    Raises
    ------
    ColorError
        When ``color`` is not a valid colour.
    """
    red, green, blue = parse_color(color)

    def _linear(channel: int) -> float:
        value = channel / 255.0
        if value <= 0.04045:
            return value / 12.92
        return ((value + 0.055) / 1.055) ** 2.4

    return 0.2126 * _linear(red) + 0.7152 * _linear(green) + 0.0722 * _linear(blue)


def contrast_ratio(foreground: ColorInput, background: ColorInput) -> float:
    """Return the WCAG contrast ratio between two colours.

    The result is between 1.0 and 21.0.  The order of the two colours does
    not change the result.

    Raises
    ------
    ColorError
        When a colour is not a valid colour.
    """
    first = relative_luminance(foreground)
    second = relative_luminance(background)
    lighter = max(first, second)
    darker = min(first, second)
    return (lighter + 0.05) / (darker + 0.05)


@dataclass(frozen=True)
class ContrastCheck:
    """One foreground/background pair that was checked."""

    foreground: SemanticToken
    background: SemanticToken
    ratio: float
    threshold: float = WCAG_AA_NORMAL_TEXT

    @property
    def passes(self) -> bool:
        """``True`` when the ratio reaches the threshold."""
        return self.ratio >= self.threshold

    @property
    def warning(self) -> str | None:
        """A readable warning for a failing check, or ``None`` when it passes."""
        if self.passes:
            return None
        return (
            f"{self.foreground.value} on {self.background.value} has contrast "
            f"{self.ratio:.2f}:1, below {self.threshold:g}:1 (WCAG AA normal text)."
        )


@dataclass(frozen=True)
class ContrastReport:
    """The contrast result of all checked pairs of one theme."""

    theme_id: str
    theme_name: str
    checks: tuple[ContrastCheck, ...]
    threshold: float = WCAG_AA_NORMAL_TEXT

    @property
    def failures(self) -> tuple[ContrastCheck, ...]:
        """The checks that are below the threshold."""
        return tuple(check for check in self.checks if not check.passes)

    @property
    def passed(self) -> bool:
        """``True`` when every checked pair reaches the threshold."""
        return not self.failures

    @property
    def has_warnings(self) -> bool:
        """``True`` when at least one checked pair is below the threshold."""
        return bool(self.failures)

    @property
    def warnings(self) -> tuple[str, ...]:
        """Readable warnings for all failing checks."""
        return tuple(
            f"Theme '{self.theme_id}': {check.warning}"
            for check in self.failures
            if check.warning is not None
        )

    def ratio(self, foreground: SemanticToken | str, background: SemanticToken | str) -> float:
        """Return the ratio of one checked pair.

        Raises
        ------
        KeyError
            When the pair is not part of this report.
        UnknownTokenError
            When a token name is not known.
        """
        foreground_token = coerce_token(foreground)
        background_token = coerce_token(background)
        for check in self.checks:
            if check.foreground is foreground_token and check.background is background_token:
                return check.ratio
        raise KeyError(f"The pair {foreground_token.value}/{background_token.value} was not checked.")


TEXT_CONTRAST_PAIRS: tuple[tuple[SemanticToken, SemanticToken], ...] = (
    (SemanticToken.TEXT_PRIMARY, SemanticToken.BACKGROUND),
    (SemanticToken.TEXT_PRIMARY, SemanticToken.SURFACE),
    (SemanticToken.TEXT_PRIMARY, SemanticToken.SIDEBAR),
    (SemanticToken.TEXT_PRIMARY, SemanticToken.SURFACE_HOVER),
    (SemanticToken.TEXT_SECONDARY, SemanticToken.BACKGROUND),
    (SemanticToken.TEXT_SECONDARY, SemanticToken.SURFACE),
    (SemanticToken.TEXT_SECONDARY, SemanticToken.SIDEBAR),
    (SemanticToken.TEXT_SECONDARY, SemanticToken.SURFACE_HOVER),
    (SemanticToken.BUTTON_TEXT, SemanticToken.BUTTON),
    (SemanticToken.PRIMARY, SemanticToken.BACKGROUND),
    (SemanticToken.PRIMARY, SemanticToken.SURFACE),
    (SemanticToken.PRIMARY, SemanticToken.SIDEBAR),
    (SemanticToken.SUCCESS, SemanticToken.BACKGROUND),
    (SemanticToken.SUCCESS, SemanticToken.SURFACE),
    (SemanticToken.SUCCESS, SemanticToken.SIDEBAR),
    (SemanticToken.WARNING, SemanticToken.BACKGROUND),
    (SemanticToken.WARNING, SemanticToken.SURFACE),
    (SemanticToken.WARNING, SemanticToken.SIDEBAR),
    (SemanticToken.ERROR, SemanticToken.BACKGROUND),
    (SemanticToken.ERROR, SemanticToken.SURFACE),
    (SemanticToken.ERROR, SemanticToken.SIDEBAR),
)
"""The foreground/background pairs that :func:`check_theme_contrast` checks.

These pairs cover normal text, secondary text, button text, the main accent
colour used as text, and the three status colours, each on the background,
surface and sidebar.  Surface hover is checked for both text colours.
"""


def check_theme_contrast(theme: Theme, *, threshold: float = WCAG_AA_NORMAL_TEXT) -> ContrastReport:
    """Check the text and accent colour pairs of ``theme``.

    The check never changes the theme and never raises for a low ratio.  The
    result lists every pair, the ratio and a warning for each failure.

    Raises
    ------
    ValueError
        When ``threshold`` is not a positive number.
    """
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or threshold <= 0:
        raise ValueError("The contrast threshold must be a positive number.")
    checks = tuple(
        ContrastCheck(
            foreground=foreground,
            background=background,
            ratio=contrast_ratio(theme.colors[foreground], theme.colors[background]),
            threshold=threshold,
        )
        for foreground, background in TEXT_CONTRAST_PAIRS
    )
    return ContrastReport(
        theme_id=theme.id,
        theme_name=theme.name,
        checks=checks,
        threshold=threshold,
    )


def theme_contrast_warnings(theme: Theme, *, threshold: float = WCAG_AA_NORMAL_TEXT) -> list[str]:
    """Return the contrast warning messages of ``theme`` as a list."""
    return list(check_theme_contrast(theme, threshold=threshold).warnings)
