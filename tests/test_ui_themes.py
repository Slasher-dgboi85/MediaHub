"""Tests of the theme integration of the desktop interface."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from PySide6.QtTest import QSignalSpy

from app.themes import (
    DARK_THEME,
    LIGHT_THEME,
    PURE_BLACK_THEME,
    REQUIRED_TOKENS,
    ThemeManager,
    UnknownThemeError,
)
from app.ui import MainWindow, ThemeApplication, build_stylesheet
from app.ui.theme_application import TOKEN_PLACEHOLDERS, _STYLESHEET_TEMPLATE

PROJECT_ROOT = Path(__file__).resolve().parents[1]
HEX_COLOUR_PATTERN = re.compile(r"#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?(?:[0-9A-Fa-f]{2})?\b")


def _colours(theme: Any) -> dict[str, str]:
    return {token.value: colour for token, colour in theme.colors.items()}


# -- Style sheet generation --------------------------------------------------


def test_stylesheet_uses_all_semantic_tokens_of_each_builtin_theme() -> None:
    for theme in (LIGHT_THEME, DARK_THEME, PURE_BLACK_THEME):
        colours = _colours(theme)
        stylesheet = build_stylesheet(colours)
        assert len(colours) == 14
        for token in REQUIRED_TOKENS:
            assert colours[token.value] in stylesheet, f"{theme.id}: colour of {token.value} missing"
        assert "gradient" not in stylesheet.lower()


def test_stylesheet_template_references_every_token_once() -> None:
    template_text = _STYLESHEET_TEMPLATE.template
    assert len(TOKEN_PLACEHOLDERS) == 14
    for token, placeholder in TOKEN_PLACEHOLDERS.items():
        assert placeholder in template_text, f"token {token.value} is not styled"


def test_build_stylesheet_rejects_missing_token() -> None:
    colours = _colours(DARK_THEME)
    del colours["background"]
    with pytest.raises(KeyError, match="background"):
        build_stylesheet(colours)
    colours = _colours(DARK_THEME)
    del colours["text_primary"]
    with pytest.raises(KeyError, match="text_primary"):
        build_stylesheet(colours)


# -- Applying themes ---------------------------------------------------------


@pytest.mark.parametrize(
    ("theme_id", "expected_colours"),
    [
        (
            "light",
            {"background": "#F5F5F7", "sidebar": "#FFFFFF", "text_primary": "#1C1C1E", "primary": "#2563EB"},
        ),
        (
            "dark",
            {"background": "#121212", "sidebar": "#1A1A1A", "text_primary": "#F5F5F5", "primary": "#60A5FA"},
        ),
        (
            "pure-black",
            {"background": "#000000", "sidebar": "#000000", "surface": "#000000", "text_primary": "#FFFFFF"},
        ),
    ],
)
def test_builtin_theme_applies_to_the_interface(
    ui_runtime: SimpleNamespace, dispose_window: Any, theme_id: str, expected_colours: dict[str, str]
) -> None:
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    window.show()
    try:
        theme = ui_runtime.theme_application.set_theme(theme_id)
        ui_runtime.qapp.processEvents()

        assert theme.id == theme_id
        assert ui_runtime.themes.active_theme_id == theme_id
        assert ui_runtime.qapp.styleSheet() == build_stylesheet(ui_runtime.themes.get_colors())
        assert ui_runtime.theme_application.stylesheet == ui_runtime.qapp.styleSheet()
        for token, value in expected_colours.items():
            assert ui_runtime.themes.get_color(token) == value
            assert value in ui_runtime.qapp.styleSheet()
        assert window.property("activeTheme") == theme_id
    finally:
        dispose_window(window)


def test_switching_themes_updates_the_interface(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    window.show()
    try:
        ui_runtime.theme_application.set_theme("dark")
        dark_sheet = ui_runtime.qapp.styleSheet()
        ui_runtime.theme_application.set_theme("light")
        light_sheet = ui_runtime.qapp.styleSheet()
        ui_runtime.theme_application.set_theme("pure-black")
        black_sheet = ui_runtime.qapp.styleSheet()

        assert dark_sheet != light_sheet
        assert light_sheet != black_sheet
        assert dark_sheet != black_sheet
        assert "#121212" in dark_sheet and "#121212" not in light_sheet
        assert "#F5F5F7" in light_sheet and "#F5F5F7" not in black_sheet
        assert "#000000" in black_sheet
        assert "#1E1E1E" in dark_sheet and "#1E1E1E" not in black_sheet
        assert "#000000" not in dark_sheet
    finally:
        dispose_window(window)


def test_pure_black_mode_is_not_modified(ui_runtime: SimpleNamespace) -> None:
    ui_runtime.theme_application.set_theme("pure-black")
    colours = ui_runtime.themes.get_colors()
    assert colours == {
        "background": "#000000",
        "sidebar": "#000000",
        "surface": "#000000",
        "surface_hover": "#1A1A1A",
        "primary": "#FFFFFF",
        "secondary": "#B3B3B3",
        "button": "#FFFFFF",
        "button_text": "#000000",
        "border": "#333333",
        "text_primary": "#FFFFFF",
        "text_secondary": "#B3B3B3",
        "success": "#4ADE80",
        "warning": "#FBBF24",
        "error": "#F87171",
    }
    assert ui_runtime.themes.get_theme("pure-black").built_in is True
    assert PURE_BLACK_THEME.colors == ui_runtime.themes.get_theme("pure-black").colors


def test_theme_changed_signal_is_emitted_with_the_theme_id(ui_runtime: SimpleNamespace) -> None:
    spy = QSignalSpy(ui_runtime.theme_application.theme_changed)
    ui_runtime.theme_application.set_theme("light")
    ui_runtime.theme_application.set_theme("pure-black")
    assert spy.count() == 2
    assert spy.at(0)[0] == "light"
    assert spy.at(1)[0] == "pure-black"


def test_set_theme_persists_through_config_manager(ui_runtime: SimpleNamespace) -> None:
    ui_runtime.theme_application.set_theme("light")
    saved = json.loads(ui_runtime.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["appearance"]["theme"] == "light"

    from app.core.config import ConfigManager

    restarted_manager = ConfigManager(ui_runtime.paths)
    restarted_manager.load()
    restarted_themes = ThemeManager(restarted_manager)
    restarted_themes.load_themes()
    assert restarted_themes.active_theme_id == "light"


def test_set_theme_with_unknown_id_keeps_the_old_theme(ui_runtime: SimpleNamespace) -> None:
    ui_runtime.theme_application.set_theme("dark")
    old_sheet = ui_runtime.qapp.styleSheet()
    with pytest.raises(UnknownThemeError):
        ui_runtime.theme_application.set_theme("missing-theme")
    assert ui_runtime.themes.active_theme_id == "dark"
    assert ui_runtime.qapp.styleSheet() == old_sheet
    saved = json.loads(ui_runtime.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["appearance"]["theme"] == "dark"


def test_attach_applies_the_active_theme(ui_runtime: SimpleNamespace) -> None:
    themes = ui_runtime.themes
    ui_runtime.qapp.setStyleSheet("")
    application = ThemeApplication(themes)
    assert application.stylesheet == build_stylesheet(themes.get_colors())
    application.attach(ui_runtime.qapp)
    assert ui_runtime.qapp.styleSheet() == application.stylesheet


def test_refresh_reapplies_and_emits(ui_runtime: SimpleNamespace) -> None:
    spy = QSignalSpy(ui_runtime.theme_application.theme_changed)
    ui_runtime.theme_application.refresh()
    assert spy.count() == 1
    assert spy.at(0)[0] == ui_runtime.themes.active_theme_id


def test_window_restyles_while_settings_window_is_open(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
    )
    window.show()
    settings_window = window.open_settings()
    ui_runtime.qapp.processEvents()
    try:
        page = settings_window.select_section("appearance")
        page.theme_radios["pure-black"].click()
        ui_runtime.qapp.processEvents()
        assert "#000000" in ui_runtime.qapp.styleSheet()
        assert ui_runtime.themes.active_theme_id == "pure-black"
        assert "Pure Black Mode" in page.active_theme_label.text()
        # The main window keeps working after the theme switch.
        window.navigate("anime", focus=False)
        assert window.current_page_id == "anime"
        assert window.windowTitle() == "MediaHub - Anime"
    finally:
        dispose_window(window)


# -- No hard-coded theme colours outside the style sheet helper --------------


def test_no_hardcoded_theme_colours_in_interface_modules() -> None:
    ui_dir = PROJECT_ROOT / "app" / "ui"
    allowed = {ui_dir / "theme_application.py"}
    checked: list[Path] = []
    for path in sorted(ui_dir.rglob("*.py")):
        if path in allowed or path.name == "__init__.py":
            continue
        checked.append(path)
        text = path.read_text(encoding="utf-8")
        matches = HEX_COLOUR_PATTERN.findall(text)
        assert not matches, f"{path.relative_to(PROJECT_ROOT)} contains colour values: {matches}"
        assert "QColor(" not in text
        assert "setStyleSheet(" not in text
    assert len(checked) >= 20


def test_theme_application_is_the_only_stylesheet_module() -> None:
    ui_dir = PROJECT_ROOT / "app" / "ui"
    holders = [
        path.relative_to(PROJECT_ROOT).as_posix()
        for path in sorted(ui_dir.rglob("*.py"))
        if "setStyleSheet(" in path.read_text(encoding="utf-8")
    ]
    assert holders == ["app/ui/theme_application.py"]
