"""Tests for WCAG luminance, contrast ratios and theme contrast warnings."""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from app.core.errors import ThemeError
from app.themes.colors import ColorError
from app.themes.contrast import (
    TEXT_CONTRAST_PAIRS,
    WCAG_AA_NORMAL_TEXT,
    WCAG_AAA_NORMAL_TEXT,
    check_theme_contrast,
    contrast_ratio,
    relative_luminance,
    theme_contrast_warnings,
)
from app.themes.defaults import DARK_THEME, LIGHT_THEME, PURE_BLACK_THEME
from app.themes.definition import Theme, ThemeCategory
from app.themes.tokens import REQUIRED_TOKENS, SemanticToken, UnknownTokenError

BUILTIN_THEMES = [LIGHT_THEME, DARK_THEME, PURE_BLACK_THEME]


def _low_contrast_theme() -> Theme:
    """A dark theme whose secondary text is almost the same colour as the background."""
    colors: dict[SemanticToken, str] = dict(DARK_THEME.colors)
    colors[SemanticToken.TEXT_SECONDARY] = "#222222"
    return Theme(
        id="low-contrast",
        name="Low Contrast",
        colors=colors,
        category=ThemeCategory.DARK,
    )


# -- Relative luminance -------------------------------------------------------


def test_relative_luminance_of_black_and_white() -> None:
    assert relative_luminance("#000000") == 0.0
    assert relative_luminance("#FFFFFF") == pytest.approx(1.0, abs=1e-9)
    assert relative_luminance((0, 0, 0)) == 0.0
    assert relative_luminance((255, 255, 255)) == pytest.approx(1.0, abs=1e-9)


def test_relative_luminance_known_grey_value() -> None:
    # WCAG reference value for #777777.
    assert relative_luminance("#777777") == pytest.approx(0.184475, abs=1e-5)
    assert relative_luminance("#B3B3B3") == pytest.approx(0.450786, abs=1e-5)


def test_relative_luminance_rises_with_brightness() -> None:
    colours = ["#000000", "#333333", "#777777", "#B3B3B3", "#FFFFFF"]
    values = [relative_luminance(colour) for colour in colours]

    assert values == sorted(values)
    assert values[0] == 0.0
    assert values[-1] == pytest.approx(1.0, abs=1e-9)


def test_relative_luminance_accepts_short_hex() -> None:
    assert relative_luminance("#fff") == pytest.approx(1.0, abs=1e-9)
    assert relative_luminance("#000") == 0.0


@pytest.mark.parametrize("bad_colour", ["#GGGGGG", "FFFFFF", (256, 0, 0), (-1, 0, 0), None, 5])
def test_relative_luminance_rejects_invalid_colours(bad_colour: object) -> None:
    with pytest.raises(ColorError):
        relative_luminance(bad_colour)  # type: ignore[arg-type]


# -- Contrast ratio -----------------------------------------------------------


def test_contrast_ratio_black_and_white_is_21() -> None:
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contrast_ratio("#FFFFFF", "#000000") == pytest.approx(21.0)


def test_contrast_ratio_of_the_same_colour_is_1() -> None:
    assert contrast_ratio("#2563EB", "#2563EB") == pytest.approx(1.0)
    assert contrast_ratio("#000000", "#000000") == pytest.approx(1.0)


def test_contrast_ratio_known_values() -> None:
    # Known WCAG example values.
    assert contrast_ratio("#777777", "#FFFFFF") == pytest.approx(4.4781, abs=1e-3)
    assert contrast_ratio("#B3B3B3", "#000000") == pytest.approx(10.0157, abs=1e-3)
    assert contrast_ratio("#333333", "#000000") == pytest.approx(1.6621, abs=1e-3)


def test_contrast_ratio_is_symmetric_and_in_range() -> None:
    for first, second in [("#121212", "#F5F5F5"), ("#2563EB", "#FFFFFF"), ("#B3B3B3", "#333333")]:
        forward = contrast_ratio(first, second)
        backward = contrast_ratio(second, first)
        assert forward == pytest.approx(backward)
        assert 1.0 <= forward <= 21.0


def test_contrast_ratio_accepts_rgb_values() -> None:
    assert contrast_ratio((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)


def test_contrast_ratio_rejects_invalid_colours() -> None:
    with pytest.raises(ColorError):
        contrast_ratio("#GGGGGG", "#FFFFFF")
    with pytest.raises(ColorError):
        contrast_ratio("#FFFFFF", (0, 0, 300))


# -- Theme contrast reports ---------------------------------------------------


def test_checked_pairs_include_text_and_button_combinations() -> None:
    pairs = set(TEXT_CONTRAST_PAIRS)
    assert (SemanticToken.TEXT_PRIMARY, SemanticToken.BACKGROUND) in pairs
    assert (SemanticToken.TEXT_PRIMARY, SemanticToken.SURFACE) in pairs
    assert (SemanticToken.TEXT_PRIMARY, SemanticToken.SIDEBAR) in pairs
    assert (SemanticToken.TEXT_SECONDARY, SemanticToken.BACKGROUND) in pairs
    assert (SemanticToken.TEXT_SECONDARY, SemanticToken.SURFACE) in pairs
    assert (SemanticToken.TEXT_SECONDARY, SemanticToken.SIDEBAR) in pairs
    assert (SemanticToken.BUTTON_TEXT, SemanticToken.BUTTON) in pairs
    assert len(pairs) == len(TEXT_CONTRAST_PAIRS)


@pytest.mark.parametrize("theme", BUILTIN_THEMES, ids=["light", "dark", "pure-black"])
def test_every_builtin_theme_passes_aa_contrast_for_all_checked_pairs(theme: Theme) -> None:
    report = check_theme_contrast(theme)

    assert report.theme_id == theme.id
    assert report.theme_name == theme.name
    assert report.threshold == WCAG_AA_NORMAL_TEXT
    assert len(report.checks) == len(TEXT_CONTRAST_PAIRS)
    assert report.failures == ()
    assert report.passed is True
    assert report.has_warnings is False
    assert report.warnings == ()
    for check in report.checks:
        assert check.ratio >= WCAG_AA_NORMAL_TEXT
        assert check.passes is True
        assert check.warning is None


def test_pure_black_mode_contrast_values() -> None:
    report = check_theme_contrast(PURE_BLACK_THEME)

    assert report.ratio(SemanticToken.TEXT_PRIMARY, SemanticToken.BACKGROUND) == pytest.approx(21.0)
    assert report.ratio(SemanticToken.TEXT_PRIMARY, SemanticToken.SURFACE) == pytest.approx(21.0)
    assert report.ratio(SemanticToken.TEXT_PRIMARY, SemanticToken.SIDEBAR) == pytest.approx(21.0)
    assert report.ratio(SemanticToken.TEXT_SECONDARY, SemanticToken.BACKGROUND) == pytest.approx(
        10.0157, abs=1e-3
    )
    assert report.ratio(SemanticToken.BUTTON_TEXT, SemanticToken.BUTTON) == pytest.approx(21.0)
    assert report.passed is True
    assert report.warnings == ()


def test_light_theme_main_text_contrast_values() -> None:
    report = check_theme_contrast(LIGHT_THEME)

    assert report.ratio("text_primary", "background") == pytest.approx(15.63, abs=0.02)
    assert report.ratio("text_secondary", "background") == pytest.approx(6.4, abs=0.05)


def test_low_contrast_theme_gives_a_warning() -> None:
    theme = _low_contrast_theme()

    report = check_theme_contrast(theme)

    assert report.passed is False
    assert report.has_warnings is True
    assert report.ratio(SemanticToken.TEXT_SECONDARY, SemanticToken.BACKGROUND) < WCAG_AA_NORMAL_TEXT
    failing = {(check.foreground, check.background) for check in report.failures}
    assert (SemanticToken.TEXT_SECONDARY, SemanticToken.BACKGROUND) in failing
    assert (SemanticToken.TEXT_SECONDARY, SemanticToken.SURFACE) in failing
    assert (SemanticToken.TEXT_SECONDARY, SemanticToken.SIDEBAR) in failing
    assert len(report.warnings) == len(report.failures)
    assert any(
        "Theme 'low-contrast': text_secondary on background" in warning
        and "below 4.5:1" in warning
        and "WCAG AA" in warning
        for warning in report.warnings
    )


def test_failing_check_warning_text_contains_both_tokens_and_ratio() -> None:
    report = check_theme_contrast(_low_contrast_theme())

    check = next(
        check
        for check in report.failures
        if check.foreground is SemanticToken.TEXT_SECONDARY and check.background is SemanticToken.BACKGROUND
    )

    assert check.passes is False
    assert check.warning is not None
    assert "text_secondary on background" in check.warning
    assert "4.5:1" in check.warning
    assert f"{check.ratio:.2f}:1" in check.warning


def test_contrast_warnings_helper_returns_a_list() -> None:
    assert theme_contrast_warnings(PURE_BLACK_THEME) == []
    warnings = theme_contrast_warnings(_low_contrast_theme())
    assert isinstance(warnings, list)
    assert warnings
    assert all(warning.startswith("Theme 'low-contrast':") for warning in warnings)


def test_contrast_threshold_can_be_changed() -> None:
    strict = check_theme_contrast(PURE_BLACK_THEME, threshold=21.0)

    assert strict.threshold == 21.0
    assert strict.passed is False
    assert strict.failures
    assert any("21:1" in warning for warning in strict.warnings)
    # Pure Black Mode also reaches the WCAG AAA normal text target.
    aaa = check_theme_contrast(PURE_BLACK_THEME, threshold=WCAG_AAA_NORMAL_TEXT)
    assert aaa.passed is True


@pytest.mark.parametrize("threshold", [0, -1, "4.5", None, True])
def test_invalid_contrast_threshold_is_rejected(threshold: object) -> None:
    with pytest.raises(ValueError):
        check_theme_contrast(PURE_BLACK_THEME, threshold=threshold)  # type: ignore[arg-type]


def test_report_ratio_lookup_for_unknown_pairs() -> None:
    report = check_theme_contrast(PURE_BLACK_THEME)

    assert report.ratio("text_primary", "background") == pytest.approx(21.0)
    with pytest.raises(KeyError):
        report.ratio("border", "background")
    with pytest.raises(UnknownTokenError) as caught:
        report.ratio("not_a_token", "background")
    assert isinstance(caught.value, ThemeError)


def test_contrast_report_uses_theme_colours_directly() -> None:
    # A theme with an unusual but valid token set still gives all checks.
    colors: Mapping[SemanticToken, str] = {token: "#000000" for token in REQUIRED_TOKENS}
    theme = Theme(id="all-black", name="All Black", colors=colors)

    report = check_theme_contrast(theme)

    assert report.passed is False
    assert len(report.failures) == len(TEXT_CONTRAST_PAIRS)
    assert all(check.ratio == pytest.approx(1.0) for check in report.checks)
