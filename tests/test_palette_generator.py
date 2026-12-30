"""Tests for the monochromatic palette generator (Version 1.0-D)."""

from __future__ import annotations

import json
import re

import pytest

from app.core.errors import ThemeError
from app.themes import (
    ColorError,
    Palette,
    PaletteError,
    adjust_brightness,
    adjust_saturation,
    check_theme_contrast,
    color_to_hsl,
    generate_palette,
    generate_shades,
    get_palette_preview_data,
    hsl_to_hex,
    normalize_color,
    relative_luminance,
    suggest_semantic_colors,
)
from app.themes.palette_generator import MAX_SHADE_COUNT, MIN_SHADE_COUNT
from app.themes.definition import Theme

HEX_SIX_DIGITS = re.compile(r"^#[0-9A-F]{6}$")
BASE = "#1D4ED8"


def _hue_distance(first: float, second: float) -> float:
    """Smallest distance between two hue angles in degrees."""
    difference = abs(first - second) % 360.0
    return min(difference, 360.0 - difference)


def _lightness(color: str) -> float:
    return color_to_hsl(color)[2]


# -- HSL conversion -----------------------------------------------------------


@pytest.mark.parametrize(
    ("color", "expected"),
    [
        ("#FF0000", (0.0, 1.0, 0.5)),
        ("#00FF00", (120.0, 1.0, 0.5)),
        ("#0000FF", (240.0, 1.0, 0.5)),
        ("#000000", (0.0, 0.0, 0.0)),
        ("#FFFFFF", (0.0, 0.0, 1.0)),
        ("#808080", (0.0, 0.0, 128 / 255)),
    ],
)
def test_color_to_hsl_known_values(color: str, expected: tuple[float, float, float]) -> None:
    hue, saturation, lightness = color_to_hsl(color)

    assert hue == pytest.approx(expected[0], abs=1e-9)
    assert saturation == pytest.approx(expected[1], abs=1e-9)
    assert lightness == pytest.approx(expected[2], abs=1e-9)


@pytest.mark.parametrize(
    "color",
    [
        "#000000",
        "#FFFFFF",
        "#FF0000",
        "#00FF00",
        "#0000FF",
        "#2563EB",
        "#1D4ED8",
        "#123456",
        "#ABCDEF",
        "#808080",
        "#F87171",
        "#4ADE80",
    ],
)
def test_hsl_roundtrip_keeps_the_colour(color: str) -> None:
    assert hsl_to_hex(*color_to_hsl(color)) == normalize_color(color)


def test_color_to_hsl_accepts_rgb_values() -> None:
    assert color_to_hsl((255, 0, 0)) == color_to_hsl("#FF0000")
    assert color_to_hsl([29, 78, 216]) == color_to_hsl("#1D4ED8")


@pytest.mark.parametrize("value", ["#12", "red", None, 5, (256, 0, 0), (1, 2)])
def test_color_to_hsl_rejects_invalid_colours(value: object) -> None:
    with pytest.raises(ColorError):
        color_to_hsl(value)  # type: ignore[arg-type]


def test_hsl_to_hex_wraps_hue_and_rejects_bad_values() -> None:
    assert hsl_to_hex(-120, 1.0, 0.5) == "#0000FF"
    assert hsl_to_hex(480, 1.0, 0.5) == "#00FF00"
    with pytest.raises(PaletteError):
        hsl_to_hex("red", 1.0, 0.5)  # type: ignore[arg-type]
    with pytest.raises(PaletteError):
        hsl_to_hex(0, 1.5, 0.5)
    with pytest.raises(PaletteError):
        hsl_to_hex(0, 0.5, -0.1)


# -- Saturation and brightness adjustment -------------------------------------


def test_adjust_saturation_keeps_the_colour_at_one() -> None:
    for color in ("#1D4ED8", "#FF0000", "#808080", "#FFFFFF", "#000000"):
        assert adjust_saturation(color, 1.0) == normalize_color(color)


def test_adjust_saturation_removes_colour_at_zero() -> None:
    grey = adjust_saturation("#FF0000", 0.0)

    assert grey == "#808080"
    neutral = adjust_saturation("#1D4ED8", 0.0)
    assert neutral == "#7B7B7B"
    channels = [int(neutral[index : index + 2], 16) for index in (1, 3, 5)]
    assert channels[0] == channels[1] == channels[2]
    neutral_hue, neutral_saturation, neutral_lightness = color_to_hsl(neutral)
    assert neutral_saturation == pytest.approx(0.0)
    assert neutral_hue == pytest.approx(0.0)
    assert neutral_lightness == pytest.approx(color_to_hsl("#1D4ED8")[2], abs=0.004)


def test_adjust_saturation_halves_and_doubles_saturation() -> None:
    assert adjust_saturation("#FF0000", 0.5) == "#BF4040"
    assert adjust_saturation("#BF4040", 2.0) == "#FF0000"
    # Saturation is limited to full saturation.
    assert adjust_saturation("#FF0000", 2.0) == "#FF0000"
    # Hue and lightness stay the same.
    base_hue, _, base_lightness = color_to_hsl("#1D4ED8")
    muted = adjust_saturation("#1D4ED8", 0.4)
    hue, saturation, lightness = color_to_hsl(muted)
    assert hue == pytest.approx(base_hue, abs=1.0)
    assert lightness == pytest.approx(base_lightness, abs=0.01)
    assert saturation == pytest.approx(color_to_hsl("#1D4ED8")[1] * 0.4, abs=0.01)


@pytest.mark.parametrize("amount", [-0.01, 2.01, True, "0.5", None, float("nan")])
def test_adjust_saturation_rejects_invalid_amounts(amount: object) -> None:
    with pytest.raises(PaletteError) as caught:
        adjust_saturation("#FF0000", amount)  # type: ignore[arg-type]

    assert isinstance(caught.value, ThemeError)
    assert isinstance(caught.value, ValueError)


def test_adjust_saturation_rejects_invalid_colour() -> None:
    with pytest.raises(ColorError):
        adjust_saturation("#XYZ", 0.5)


def test_adjust_brightness_moves_toward_black_and_white() -> None:
    assert adjust_brightness("#808080", 0.0) == "#808080"
    assert adjust_brightness("#808080", 0.5) == "#C0C0C0"
    assert adjust_brightness("#808080", -0.5) == "#404040"
    assert adjust_brightness("#1D4ED8", 1.0) == "#FFFFFF"
    assert adjust_brightness("#1D4ED8", -1.0) == "#000000"


def test_adjust_brightness_keeps_hue_and_saturation() -> None:
    base_hue, base_saturation, _ = color_to_hsl("#1D4ED8")
    brighter = adjust_brightness("#1D4ED8", 0.25)
    darker = adjust_brightness("#1D4ED8", -0.25)

    for color in (brighter, darker):
        hue, saturation, _ = color_to_hsl(color)
        assert _hue_distance(hue, base_hue) < 2.0
        assert saturation == pytest.approx(base_saturation, abs=0.03)
    assert relative_luminance(brighter) > relative_luminance("#1D4ED8")
    assert relative_luminance(darker) < relative_luminance("#1D4ED8")


@pytest.mark.parametrize("amount", [-1.01, 1.01, True, "0.5", None, float("nan")])
def test_adjust_brightness_rejects_invalid_amounts(amount: object) -> None:
    with pytest.raises(PaletteError):
        adjust_brightness("#FF0000", amount)  # type: ignore[arg-type]


def test_adjust_brightness_rejects_invalid_colour() -> None:
    with pytest.raises(ColorError):
        adjust_brightness((0, 0, 300), 0.5)  # type: ignore[arg-type]


# -- Shade generation ---------------------------------------------------------


def test_generate_palette_default_shape_and_constants() -> None:
    palette = generate_palette(BASE)

    assert MIN_SHADE_COUNT == 2
    assert MAX_SHADE_COUNT == 32
    assert isinstance(palette, Palette)
    assert palette.base_color == BASE
    assert palette.shade_count == len(palette.shades) == 9
    assert len(palette) == 9
    assert list(palette) == list(palette.shades)
    assert palette[0] == palette.darkest == palette.shades[0]
    assert palette[-1] == palette.lightest == palette.shades[-1]
    assert palette.middle == palette.shades[4]
    assert all(HEX_SIX_DIGITS.fullmatch(shade) for shade in palette.shades)
    assert palette.min_lightness == pytest.approx(0.06)
    assert palette.max_lightness == pytest.approx(0.96)
    assert palette.saturation == pytest.approx(1.0)
    assert palette.brightness == pytest.approx(0.0)


def test_generate_shades_accepts_hex_and_rgb_base() -> None:
    assert generate_shades(BASE) == generate_shades("#1d4ed8")
    assert generate_shades((29, 78, 216)) == generate_shades(BASE)
    assert generate_shades([29, 78, 216]) == generate_shades(BASE)
    assert generate_palette((29, 78, 216)).base_color == BASE
    assert generate_shades("#abc") == generate_shades("#AABBCC")


def test_shades_are_ordered_from_dark_to_light() -> None:
    shades = generate_shades(BASE)
    lightness = [_lightness(shade) for shade in shades]

    assert lightness == sorted(lightness)
    assert all(later > earlier for earlier, later in zip(lightness, lightness[1:]))
    assert relative_luminance(shades[0]) < relative_luminance(shades[-1])
    assert _lightness(shades[0]) == pytest.approx(0.06, abs=0.004)
    assert _lightness(shades[-1]) == pytest.approx(0.96, abs=0.004)


def test_all_shades_keep_the_base_hue() -> None:
    base_hue = color_to_hsl(BASE)[0]

    for shade in generate_shades(BASE):
        hue, saturation, _ = color_to_hsl(shade)
        assert _hue_distance(hue, base_hue) < 3.0
        assert saturation > 0.5


@pytest.mark.parametrize("count", [2, 3, 5, 9, 16, 32])
def test_different_shade_counts(count: int) -> None:
    palette = generate_palette(BASE, shade_count=count)

    assert palette.shade_count == count
    assert len(palette.shades) == count
    assert _lightness(palette.darkest) == pytest.approx(0.06, abs=0.004)
    assert _lightness(palette.lightest) == pytest.approx(0.96, abs=0.004)
    lightness = [_lightness(shade) for shade in palette.shades]
    assert lightness == sorted(lightness)


def test_min_and_max_lightness_are_used() -> None:
    palette = generate_palette(
        BASE,
        shade_count=5,
        min_lightness=0.2,
        max_lightness=0.8,
    )

    ambiguities = [_lightness(shade) for shade in palette.shades]
    assert ambiguities[0] == pytest.approx(0.2, abs=0.004)
    assert ambiguities[-1] == pytest.approx(0.8, abs=0.004)
    assert ambiguities[2] == pytest.approx(0.5, abs=0.004)
    assert palette.min_lightness == pytest.approx(0.2)
    assert palette.max_lightness == pytest.approx(0.8)


def test_saturation_zero_gives_neutral_greys() -> None:
    shades = generate_shades("#DC2626", saturation=0.0, shade_count=5)

    for shade in shades:
        channels = [int(shade[index : index + 2], 16) for index in (1, 3, 5)]
        assert channels[0] == channels[1] == channels[2]


def test_saturation_factor_changes_colour_strength() -> None:
    neutral = generate_shades(BASE, saturation=0.0)
    muted = generate_shades(BASE, saturation=0.5)
    full = generate_shades(BASE, saturation=1.0)

    def saturation(color: str) -> float:
        return color_to_hsl(color)[1]

    assert saturation(neutral[4]) == pytest.approx(0.0, abs=0.01)
    assert saturation(neutral[4]) < saturation(muted[4]) < saturation(full[4])
    # Hue is not changed by the saturation setting.
    base_hue = color_to_hsl(BASE)[0]
    assert _hue_distance(color_to_hsl(muted[4])[0], base_hue) < 3.0


def test_brightness_moves_the_whole_palette() -> None:
    normal = generate_shades(BASE, shade_count=5)
    brighter = generate_shades(BASE, shade_count=5, brightness=0.4)
    darker = generate_shades(BASE, shade_count=5, brightness=-0.4)

    for index in range(5):
        assert _lightness(brighter[index]) > _lightness(normal[index])
        assert _lightness(darker[index]) < _lightness(normal[index])
    assert list(brighter) == sorted(brighter, key=_lightness)
    assert list(darker) == sorted(darker, key=_lightness)


def test_extreme_brightness_gives_white_and_black() -> None:
    assert generate_shades(BASE, shade_count=4, brightness=1.0) == ("#FFFFFF",) * 4
    assert generate_shades(BASE, shade_count=4, brightness=-1.0) == ("#000000",) * 4


def test_palette_generation_is_reproducible() -> None:
    settings = {
        "shade_count": 7,
        "min_lightness": 0.1,
        "max_lightness": 0.9,
        "saturation": 0.75,
        "brightness": 0.1,
    }
    first = generate_palette(BASE, **settings)
    second = generate_palette(BASE, **settings)

    assert first == second
    assert first.to_dict() == second.to_dict()
    assert first is not second


def test_palette_to_dict_is_plain_json_data() -> None:
    data = generate_palette(BASE, shade_count=3).to_dict()

    assert data["base_color"] == BASE
    assert data["shade_count"] == 3
    assert data["shades"] == list(generate_shades(BASE, shade_count=3))
    assert json.loads(json.dumps(data)) == data


@pytest.mark.parametrize("count", [1, 0, -1, 33, True, 2.5, "9", None])
def test_generate_palette_rejects_invalid_shade_count(count: object) -> None:
    with pytest.raises(PaletteError) as caught:
        generate_palette(BASE, shade_count=count)  # type: ignore[arg-type]

    assert "shade count" in str(caught.value)
    assert isinstance(caught.value, ThemeError)


@pytest.mark.parametrize("minimum", [-0.01, 1.01, True, "0.2", None, float("inf")])
def test_generate_palette_rejects_invalid_min_lightness(minimum: object) -> None:
    with pytest.raises(PaletteError):
        generate_palette(BASE, min_lightness=minimum)  # type: ignore[arg-type]


@pytest.mark.parametrize("maximum", [-0.01, 1.01, True, "0.9", None, float("nan")])
def test_generate_palette_rejects_invalid_max_lightness(maximum: object) -> None:
    with pytest.raises(PaletteError):
        generate_palette(BASE, max_lightness=maximum)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("minimum", "maximum"),
    [(0.5, 0.5), (0.8, 0.2), (0.0, 0.0), (1.0, 1.0)],
)
def test_generate_palette_rejects_bad_lightness_range(minimum: float, maximum: float) -> None:
    with pytest.raises(PaletteError) as caught:
        generate_palette(BASE, min_lightness=minimum, max_lightness=maximum)

    assert "minimum lightness must be lower" in str(caught.value)


@pytest.mark.parametrize("saturation", [-0.01, 2.01, True, "1", None, float("nan")])
def test_generate_palette_rejects_invalid_saturation(saturation: object) -> None:
    with pytest.raises(PaletteError):
        generate_palette(BASE, saturation=saturation)  # type: ignore[arg-type]


@pytest.mark.parametrize("brightness", [-1.01, 1.01, True, "0", None, float("nan")])
def test_generate_palette_rejects_invalid_brightness(brightness: object) -> None:
    with pytest.raises(PaletteError):
        generate_palette(BASE, brightness=brightness)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "base",
    ["", "#12", "#GGGGGG", "red", "1D4ED8", None, 123, (256, 0, 0), (1, 2), (-1, 0, 0)],
)
def test_generate_palette_rejects_invalid_base_colours(base: object) -> None:
    with pytest.raises(ColorError):
        generate_palette(base)  # type: ignore[arg-type]


def test_palette_error_is_a_theme_error_and_a_value_error() -> None:
    assert issubclass(PaletteError, ThemeError)
    assert issubclass(PaletteError, ValueError)
    assert issubclass(ColorError, ThemeError)


# -- Preview data -------------------------------------------------------------


def test_palette_preview_data_from_base_colour() -> None:
    data = get_palette_preview_data(BASE, shade_count=4)

    assert isinstance(data, list)
    assert len(data) == 4
    assert [entry["index"] for entry in data] == [0, 1, 2, 3]
    assert [entry["hex"] for entry in data] == list(generate_shades(BASE, shade_count=4))
    assert [entry["lightness"] for entry in data] == sorted(entry["lightness"] for entry in data)
    for entry in data:
        assert set(entry) == {
            "index",
            "hex",
            "rgb",
            "hue",
            "saturation",
            "lightness",
            "is_light",
            "is_dark",
        }
        assert HEX_SIX_DIGITS.fullmatch(entry["hex"])
        assert entry["rgb"] == tuple(
            int(entry["hex"][index : index + 2], 16) for index in (1, 3, 5)
        )
        assert entry["is_light"] is (entry["lightness"] >= 0.5)
        assert entry["is_dark"] is (entry["lightness"] < 0.5)
        assert json.loads(json.dumps({k: v for k, v in entry.items() if k != "rgb"}))["hex"] == entry["hex"]
    assert data[0]["is_dark"] is True
    assert data[-1]["is_light"] is True


def test_palette_preview_data_accepts_a_palette() -> None:
    palette = generate_palette(BASE, shade_count=5, brightness=0.1)

    data = get_palette_preview_data(palette)

    assert [entry["hex"] for entry in data] == list(palette.shades)
    with pytest.raises(PaletteError):
        get_palette_preview_data(palette, shade_count=3)
    with pytest.raises(ColorError):
        get_palette_preview_data("#12")
    with pytest.raises(PaletteError):
        get_palette_preview_data(BASE, shade_count=1)


# -- Semantic mapping ---------------------------------------------------------


def test_suggest_semantic_colors_uses_all_tokens_and_palette_colours() -> None:
    palette = generate_palette(BASE)

    for appearance in ("dark", "light", "auto"):
        mapping = suggest_semantic_colors(palette, appearance=appearance)
        assert len(mapping) == 14
        assert list(mapping) == [
            "background",
            "sidebar",
            "surface",
            "surface_hover",
            "primary",
            "secondary",
            "button",
            "button_text",
            "border",
            "text_primary",
            "text_secondary",
            "success",
            "warning",
            "error",
        ]
        assert all(colour in palette.shades for colour in mapping.values())


def test_suggest_semantic_colors_auto_and_valid_dark_theme() -> None:
    palette = generate_palette(BASE)
    auto = suggest_semantic_colors(palette, appearance="auto")
    dark = suggest_semantic_colors(palette, appearance="dark")
    light = suggest_semantic_colors(palette, appearance="light")

    assert auto == dark
    # A dark theme uses dark backgrounds and light text.
    assert relative_luminance(dark["background"]) < relative_luminance(dark["text_primary"])
    # A light theme uses light backgrounds and dark text.
    assert relative_luminance(light["background"]) > relative_luminance(light["text_primary"])
    # The default blue base with the dark mapping has no contrast warnings.
    report = check_theme_contrast(
        Theme(id="generated", name="Generated", colors=dark)
    )
    assert report.passed is True
    assert report.warnings == ()


def test_suggest_semantic_colors_auto_uses_base_lightness() -> None:
    dark_base = generate_palette("#1D4ED8")
    light_base = generate_palette("#FDE68A")

    assert suggest_semantic_colors(dark_base, appearance="auto") == suggest_semantic_colors(
        dark_base, appearance="dark"
    )
    assert suggest_semantic_colors(light_base, appearance="auto") == suggest_semantic_colors(
        light_base, appearance="light"
    )


def test_suggest_semantic_colors_rejects_bad_input() -> None:
    palette = generate_palette(BASE)

    with pytest.raises(PaletteError):
        suggest_semantic_colors(palette, appearance="sepia")
    with pytest.raises(PaletteError):
        suggest_semantic_colors(palette, appearance=1)  # type: ignore[arg-type]
    with pytest.raises(ThemeError):
        suggest_semantic_colors("not a palette")  # type: ignore[arg-type]
