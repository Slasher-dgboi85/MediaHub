"""Tests of the Theme Customizer widgets (Version 1.0-F).

These tests cover the colour wheel, the HEX/RGB colour inputs, the palette
panel, the semantic token editor, the live preview and the contrast panel.
All tests run with the Qt offscreen platform.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent, QPixmap
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QLabel, QLineEdit, QPushButton

from app.themes import (
    DARK_THEME,
    DEFAULT_SHADE_COUNT,
    LIGHT_THEME,
    PURE_BLACK_THEME,
    REQUIRED_TOKENS,
    generate_palette,
    suggest_semantic_colors,
)
from app.ui.customizer import (
    APPEARANCE_CHOICES,
    TEMPLATE_CHOICES,
    ColorInputs,
    ColorSwatchButton,
    ColorWheel,
    ContrastPanel,
    PalettePanel,
    ThemeCustomizerWindow,
    ThemePreviewPanel,
    TokenEditor,
)
from app.ui.theme_application import (
    build_preview_stylesheet,
    build_stylesheet,
    hsv_hex,
)


@pytest.fixture
def customizer_env(ui_runtime: SimpleNamespace, dispose_window: Any) -> Iterator[SimpleNamespace]:
    window = ThemeCustomizerWindow(
        ui_runtime.manager,
        ui_runtime.themes,
        ui_runtime.theme_application,
        ui_runtime.paths,
    )
    window._confirm = lambda title, text: True  # type: ignore[method-assign]
    window.show()
    ui_runtime.qapp.processEvents()
    env = SimpleNamespace(
        qapp=ui_runtime.qapp,
        paths=ui_runtime.paths,
        manager=ui_runtime.manager,
        themes=ui_runtime.themes,
        theme_application=ui_runtime.theme_application,
        window=window,
    )
    yield env
    if window.customizer.is_editing:
        window.customizer.cancel_editing()
    dispose_window(window)


def _wheel_point(wheel: ColorWheel, *, dx: float, dy: float) -> QPoint:
    """Return a widget point offset from the wheel centre."""
    cx = wheel.width() / 2.0
    cy = wheel.height() / 2.0
    return QPoint(int(round(cx + dx)), int(round(cy + dy)))


# -- Colour wheel ------------------------------------------------------------


def test_color_wheel_renders_and_shows_the_selected_colour(
    qapp: Any, dispose_window: Any
) -> None:
    wheel = ColorWheel()
    wheel.resize(220, 220)
    wheel.show()
    qapp.processEvents()
    try:
        assert isinstance(wheel.grab(), QPixmap)
        assert wheel.sizeHint().width() == 210
        assert wheel.minimumSizeHint().width() == 160
        assert wheel.set_color("#1D4ED8") is True
        assert wheel.color == "#1D4ED8"
        assert not wheel.grab().isNull()
        # An invalid value is ignored safely.
        assert wheel.set_color("not-a-colour") is False
        assert wheel.color == "#1D4ED8"
    finally:
        dispose_window(wheel)


def test_color_wheel_without_colour_paints_safely(qapp: Any, dispose_window: Any) -> None:
    wheel = ColorWheel()
    wheel.resize(160, 160)
    wheel.show()
    qapp.processEvents()
    try:
        assert wheel.color == ""
        assert not wheel.grab().isNull()
        # Clicks outside the circle are ignored safely.
        QTest.mouseClick(wheel, Qt.MouseButton.LeftButton, pos=QPoint(1, 1))
        assert wheel.color == ""
        QTest.mouseClick(wheel, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
        assert wheel.color == ""
    finally:
        dispose_window(wheel)


def test_color_wheel_mouse_click_selects_hue_and_saturation(
    qapp: Any, dispose_window: Any
) -> None:
    wheel = ColorWheel()
    wheel.resize(220, 220)
    wheel.show()
    qapp.processEvents()
    wheel.set_color("#1D4ED8")
    spy = QSignalSpy(wheel.color_changed)
    try:
        # Right edge of the wheel: hue 0 (red), full saturation.
        right = _wheel_point(wheel, dx=108, dy=0)
        expected = wheel.color_at(QPointF(right))
        assert expected is not None
        QTest.mouseClick(wheel, Qt.MouseButton.LeftButton, pos=right)
        assert wheel.color == expected
        assert wheel.color.startswith("#FF")
        assert wheel.color[1:3] == "FF"
        assert spy.count() == 1
        assert spy.at(0)[0] == expected

        # Top of the wheel: hue 90 degrees.
        top = _wheel_point(wheel, dx=0, dy=-108)
        expected_top = wheel.color_at(QPointF(top))
        QTest.mouseClick(wheel, Qt.MouseButton.LeftButton, pos=top)
        assert wheel.color == expected_top
        assert wheel.color == hsv_hex(90.0, 1.0, 1.0)
        assert spy.count() == 2

        # The centre is white (saturation 0).
        center = _wheel_point(wheel, dx=0, dy=0)
        QTest.mouseClick(wheel, Qt.MouseButton.LeftButton, pos=center)
        assert wheel.color == "#FFFFFF"
        assert spy.count() == 3

        # A click outside the wheel does not change the colour.
        QTest.mouseClick(wheel, Qt.MouseButton.LeftButton, pos=QPoint(1, 219))
        assert wheel.color == "#FFFFFF"
        assert spy.count() == 3

        # The right mouse button is ignored.
        QTest.mouseClick(wheel, Qt.MouseButton.RightButton, pos=right)
        assert wheel.color == "#FFFFFF"
        assert spy.count() == 3
    finally:
        dispose_window(wheel)


def test_color_wheel_mouse_drag_updates_the_colour(qapp: Any, dispose_window: Any) -> None:
    wheel = ColorWheel()
    wheel.resize(220, 220)
    wheel.show()
    qapp.processEvents()
    wheel.set_color("#FFFFFF")
    spy = QSignalSpy(wheel.color_changed)
    try:
        press_point = _wheel_point(wheel, dx=108, dy=0)
        QTest.mousePress(wheel, Qt.MouseButton.LeftButton, pos=press_point)
        assert wheel.color.startswith("#FF")

        move_point = _wheel_point(wheel, dx=-108, dy=0)
        move = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(move_point),
            QPointF(move_point),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        qapp.sendEvent(wheel, move)
        assert wheel.color == hsv_hex(180.0, 1.0, 1.0)
        QTest.mouseRelease(wheel, Qt.MouseButton.LeftButton, pos=move_point)

        # A move without the left button held does not change the colour.
        before = wheel.color
        hover_point = _wheel_point(wheel, dx=0, dy=-108)
        hover = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(hover_point),
            QPointF(hover_point),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        qapp.sendEvent(wheel, hover)
        assert wheel.color == before
        assert spy.count() >= 2
    finally:
        dispose_window(wheel)


def test_color_wheel_emit_flag_controls_the_signal(qapp: Any, dispose_window: Any) -> None:
    wheel = ColorWheel()
    wheel.set_color("#112233")
    spy = QSignalSpy(wheel.color_changed)
    try:
        wheel.set_color("#445566")
        assert spy.count() == 0
        wheel.set_color("#778899", emit=True)
        assert spy.count() == 1
        wheel.set_color("#778899", emit=True)
        assert spy.count() == 1
    finally:
        dispose_window(wheel)


# -- HEX and RGB colour inputs -----------------------------------------------


def test_color_inputs_set_color_updates_fields_and_preview(
    qapp: Any, dispose_window: Any
) -> None:
    inputs = ColorInputs()
    inputs.show()
    qapp.processEvents()
    spy = QSignalSpy(inputs.color_submitted)
    try:
        assert inputs.set_color("#1D4ED8") is True
        assert inputs.color == "#1D4ED8"
        assert inputs.hex_edit.text() == "#1D4ED8"
        assert (inputs.red_spin.value(), inputs.green_spin.value(), inputs.blue_spin.value()) == (
            29,
            78,
            216,
        )
        assert spy.count() == 0
        pixmap = inputs.preview_label.pixmap()
        assert pixmap is not None and not pixmap.isNull()
        assert inputs.red_spin.minimum() == 0 and inputs.red_spin.maximum() == 255
        assert inputs.error == ""
    finally:
        dispose_window(inputs)


def test_color_inputs_validates_hex_text(qapp: Any, dispose_window: Any) -> None:
    inputs = ColorInputs()
    inputs.set_color("#1D4ED8")
    spy = QSignalSpy(inputs.color_submitted)
    try:
        inputs.hex_edit.setText("not-a-colour")
        inputs.hex_edit.editingFinished.emit()
        assert inputs.error != ""
        assert "HEX" in inputs.error
        assert inputs.color == "#1D4ED8"
        assert spy.count() == 0

        inputs.hex_edit.setText("#12")
        inputs.hex_edit.editingFinished.emit()
        assert inputs.error != ""
        assert inputs.color == "#1D4ED8"

        inputs.hex_edit.setText("#abc")
        inputs.hex_edit.editingFinished.emit()
        assert inputs.error == ""
        assert inputs.color == "#AABBCC"
        assert inputs.hex_edit.text() == "#AABBCC"
        assert spy.count() == 1
        assert spy.at(0)[0] == "#AABBCC"
    finally:
        dispose_window(inputs)


def test_color_inputs_rgb_channels_and_manual_rgb_validation(
    qapp: Any, dispose_window: Any
) -> None:
    inputs = ColorInputs()
    inputs.set_color("#000000")
    spy = QSignalSpy(inputs.color_submitted)
    try:
        inputs.red_spin.setValue(255)
        assert inputs.color == "#FF0000"
        assert inputs.hex_edit.text() == "#FF0000"
        assert spy.count() == 1
        inputs.blue_spin.setValue(128)
        assert inputs.color == "#FF0080"
        assert spy.count() == 2

        # RGB text entry validation: out-of-range and non-numeric values fail.
        assert inputs.submit_rgb(300, 0, 0) is False
        assert "0 to 255" in inputs.error
        assert inputs.color == "#FF0080"
        assert inputs.submit_rgb(-1, 0, 0) is False
        assert inputs.submit_rgb("red", 0, 0) is False  # type: ignore[arg-type]
        assert inputs.color == "#FF0080"
        assert spy.count() == 2

        assert inputs.submit_rgb(0, 128, 255) is True
        assert inputs.error == ""
        assert inputs.color == "#0080FF"
        assert inputs.hex_edit.text() == "#0080FF"
        assert (inputs.red_spin.value(), inputs.green_spin.value(), inputs.blue_spin.value()) == (
            0,
            128,
            255,
        )
        assert spy.count() == 3
        assert spy.at(2)[0] == "#0080FF"
    finally:
        dispose_window(inputs)


def test_color_swatch_button_paints_and_exposes_its_colour(
    qapp: Any, dispose_window: Any
) -> None:
    button = ColorSwatchButton("#336699")
    button.set_swatch_colors(border_hex="#222222", highlight_hex="#FFFFFF")
    button.show()
    qapp.processEvents()
    try:
        assert button.color == "#336699"
        assert "#336699" in button.toolTip()
        assert not button.grab().isNull()
        button.setChecked(True)
        assert not button.grab().isNull()
    finally:
        dispose_window(button)


# -- Theme Customizer window: structure --------------------------------------


def test_window_has_all_sections_and_controls(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    assert window.windowTitle() == "MediaHub - Theme Customizer"
    assert window.isModal() is False
    assert isinstance(window.wheel, ColorWheel)
    assert isinstance(window.color_inputs, ColorInputs)
    assert isinstance(window.palette_panel, PalettePanel)
    assert isinstance(window.token_editor, TokenEditor)
    assert isinstance(window.preview_panel, ThemePreviewPanel)
    assert isinstance(window.contrast_panel, ContrastPanel)
    assert window.target_combo.count() == 1 + len(REQUIRED_TOKENS)
    assert window.target_combo.itemData(0) == ""
    assert [window.template_combo.itemData(i) for i in range(window.template_combo.count())] == [
        template_id for _label, template_id in TEMPLATE_CHOICES
    ]
    theme_ids = [window.theme_combo.itemData(i) for i in range(window.theme_combo.count())]
    assert theme_ids == ["light", "dark", "pure-black"]
    builtin_texts = [window.theme_combo.itemText(i) for i in range(window.theme_combo.count())]
    assert all("(built-in)" in text for text in builtin_texts)
    assert window.new_button.isEnabled() is True
    assert window.delete_button.isEnabled() is False
    assert window.import_button.isEnabled() is True
    assert window.export_button.isEnabled() is True
    assert window.cancel_button.isEnabled() is True
    assert [window.palette_panel.appearance_combo.itemData(i) for i in range(3)] == [
        value for _label, value in APPEARANCE_CHOICES
    ]


def test_token_editor_lists_all_fourteen_tokens(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    editor = window.token_editor
    assert tuple(editor.rows) == tuple(token.value for token in REQUIRED_TOKENS)
    for token in REQUIRED_TOKENS:
        row = editor.row_for(token)
        assert row.name_label.text() != ""
        assert row.token_label.text() == token.value
        assert row.hex_edit.text() == window.customizer.get_token(token)
        assert row.rgb_label.text().startswith("RGB ")
        assert row.swatch_label.pixmap() is not None
        assert row.pick_button.isEnabled() is True
        assert row.reset_button.isEnabled() is True
    with pytest.raises(KeyError):
        editor.row_for("missing")


def test_opening_customizer_on_builtin_dark_opens_a_custom_copy(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    assert themes.active_theme_id == "dark"
    assert window.customizer.is_editing is True
    assert window.customizer.theme_id == "dark-custom"
    assert window.customizer.name == "Dark Custom"
    assert window.customizer.template_id == "dark"
    assert window.name_edit.text() == "Dark Custom"
    assert "dark-custom" in window.id_label.text()
    assert window.state_label.text() == "Unsaved changes"
    assert window.state_label.property("unsaved") == "true"
    assert "read-only" in window.message_label.text()
    # The built-in theme itself did not change.
    assert themes.get_theme("dark").colors == DARK_THEME.colors
    assert themes.get_theme("dark").built_in is True
    assert themes.theme_store is not None
    assert themes.theme_store.exists("dark") is False
    assert window.preview_panel.colors["background"] == "#121212"


# -- Picker, palette and token editing through the window --------------------


def test_colour_wheel_click_updates_base_colour_immediately(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    qapp = customizer_env.qapp
    wheel = window.wheel
    qapp.processEvents()
    assert window.target_combo.currentData() == ""
    assert window.customizer.base_color is None

    point = _wheel_point(wheel, dx=min(wheel.width(), wheel.height()) / 2.0 - 4.0, dy=0)
    expected = wheel.color_at(QPointF(point))
    assert expected is not None
    QTest.mouseClick(wheel, Qt.MouseButton.LeftButton, pos=point)
    qapp.processEvents()

    assert window.customizer.base_color == expected
    assert wheel.color == expected
    assert window.color_inputs.hex_edit.text() == expected
    assert window.color_inputs.color == expected
    # The theme colours themselves do not change until a palette or token is applied.
    assert window.preview_panel.colors["background"] == "#121212"
    assert "Base colour set" in window.message_label.text()
    assert window.message_label.property("success") == "true"
    # No theme file was written by choosing a base colour.
    assert customizer_env.themes.theme_store.exists("dark-custom") is False


def test_hex_and_rgb_inputs_set_and_validate_base_colour(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    inputs = window.color_inputs

    inputs.hex_edit.setText("nope")
    inputs.hex_edit.editingFinished.emit()
    assert "Invalid HEX colour" in inputs.error
    assert "Invalid HEX colour" in window.message_label.text()
    assert window.message_label.property("error") == "true"
    assert window.customizer.base_color is None

    inputs.hex_edit.setText("#abc")
    inputs.hex_edit.editingFinished.emit()
    assert inputs.error == ""
    assert window.customizer.base_color == "#AABBCC"
    assert window.wheel.color == "#AABBCC"
    assert inputs.hex_edit.text() == "#AABBCC"

    inputs.red_spin.setValue(255)
    inputs.green_spin.setValue(0)
    inputs.blue_spin.setValue(0)
    assert window.customizer.base_color == "#FF0000"
    assert window.wheel.color == "#FF0000"
    assert inputs.hex_edit.text() == "#FF0000"

    assert inputs.submit_rgb(300, 0, 0) is False
    assert "0 to 255" in inputs.error
    assert window.customizer.base_color == "#FF0000"

    assert inputs.submit_rgb(0, 128, 255) is True
    assert window.customizer.base_color == "#0080FF"
    assert window.wheel.color == "#0080FF"
    assert inputs.hex_edit.text() == "#0080FF"


def test_palette_generation_and_application(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    panel = window.palette_panel
    app_sheet = qapp.styleSheet()

    # Without a base colour no palette can be generated.
    panel.generate_button.click()
    assert window.customizer.palette is None
    assert "Could not generate the palette" in window.message_label.text()
    assert window.message_label.property("error") == "true"

    window.color_inputs.hex_edit.setText("#1D4ED8")
    window.color_inputs.hex_edit.editingFinished.emit()
    panel.generate_button.click()
    qapp.processEvents()

    palette = window.customizer.palette
    assert palette is not None
    assert palette.base_color == "#1D4ED8"
    assert len(panel.swatches) == DEFAULT_SHADE_COUNT
    assert [swatch.color for swatch in panel.swatches] == list(palette.shades)
    assert all(isinstance(swatch, ColorSwatchButton) for swatch in panel.swatches)
    assert "Palette generated" in window.message_label.text()
    assert not panel.swatches[0].grab().isNull()

    # Change the number of shades and generate again.
    panel.shade_count_spin.setValue(5)
    panel.generate_button.click()
    assert len(panel.swatches) == 5
    assert len(window.customizer.palette) == 5

    # Invalid lightness settings keep the old shades and show a message.
    panel.min_lightness_spin.setValue(0.9)
    panel.max_lightness_spin.setValue(0.1)
    panel.generate_button.click()
    assert len(panel.swatches) == 5
    assert "Could not generate the palette" in window.message_label.text()
    assert window.message_label.property("error") == "true"
    panel.min_lightness_spin.setValue(0.06)
    panel.max_lightness_spin.setValue(0.96)
    panel.generate_button.click()
    palette = window.customizer.palette
    assert palette is not None

    # Select one shade and apply it to one semantic token.
    panel.swatches[2].click()
    assert panel.selected_shade == palette.shades[2]
    assert palette.shades[2] in panel.selected_label.text()
    target_index = panel.target_combo.findData("primary")
    panel.target_combo.setCurrentIndex(target_index)
    panel.apply_shade_button.click()
    assert window.customizer.get_token("primary") == palette.shades[2]
    assert window.preview_panel.colors["primary"] == palette.shades[2]
    assert window.token_editor.row_for("primary").hex_edit.text() == palette.shades[2]
    assert "Applied" in window.message_label.text()

    # Applying the full palette uses the existing automatic mapping.
    panel.target_combo.setCurrentIndex(0)
    panel.apply_palette_button.click()
    expected = suggest_semantic_colors(palette, appearance="auto")
    for token in REQUIRED_TOKENS:
        assert window.customizer.get_token(token) == expected[token.value]
        assert window.preview_panel.colors[token.value] == expected[token.value]
    assert "Palette applied" in window.message_label.text()

    # Nothing changed the active application theme.
    assert themes.active_theme_id == "dark"
    assert qapp.styleSheet() == app_sheet


def test_semantic_token_editing_updates_preview_but_not_the_application(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    qapp = customizer_env.qapp
    app_sheet = qapp.styleSheet()
    active_colours = themes.get_colors()

    row = window.token_editor.row_for("primary")
    row.hex_edit.setText("#FF8800")
    row.hex_edit.editingFinished.emit()
    qapp.processEvents()

    assert window.customizer.get_token("primary") == "#FF8800"
    assert row.hex_edit.text() == "#FF8800"
    assert row.rgb_label.text() == "RGB 255, 136, 0"
    assert row.swatch_label.pixmap() is not None
    assert window.preview_panel.colors["primary"] == "#FF8800"
    assert "#FF8800" in window.preview_panel.stylesheet
    assert "#FF8800" in window.token_editor.row_for("primary").hex_edit.text()
    assert window.state_label.text() == "Unsaved changes"
    assert "primary set to #FF8800" in window.message_label.text()

    # The running application and the active theme stay unchanged.
    assert themes.active_theme_id == "dark"
    assert themes.get_colors() == active_colours
    assert qapp.styleSheet() == app_sheet
    assert window.contrast_panel.report is not None
    assert window.contrast_panel.report.theme_id == "dark-custom"

    # Invalid HEX text is rejected and the old colour is restored.
    row.hex_edit.setText("xyz")
    row.hex_edit.editingFinished.emit()
    assert window.customizer.get_token("primary") == "#FF8800"
    assert row.hex_edit.text() == "#FF8800"
    assert window.message_label.property("error") == "true"
    assert "Invalid HEX colour" in window.message_label.text()


def test_token_row_pick_button_edits_the_token_with_the_wheel(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    qapp = customizer_env.qapp
    row = window.token_editor.row_for("success")
    original = window.customizer.get_token("success")
    row.pick_button.click()
    qapp.processEvents()
    assert window.target_combo.currentData() == "success"
    assert window.wheel.color == original
    assert window.color_inputs.hex_edit.text() == original
    assert "success" in window.picker_note.text()

    point = _wheel_point(window.wheel, dx=0, dy=-min(window.wheel.width(), window.wheel.height()) / 2.0 + 3.0)
    expected = window.wheel.color_at(QPointF(point))
    assert expected is not None
    QTest.mouseClick(window.wheel, Qt.MouseButton.LeftButton, pos=point)
    qapp.processEvents()
    assert window.customizer.get_token("success") == expected
    assert window.preview_panel.colors["success"] == expected
    assert window.token_editor.row_for("success").hex_edit.text() == expected
    # The base colour is not touched while a token is selected.
    assert window.customizer.base_color is None


def test_token_reset_button_restores_the_template_colour(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    row = window.token_editor.row_for("surface")
    assert row.hex_edit.text() == window.customizer.get_token("surface")
    original = window.customizer.get_token("surface")
    row.hex_edit.setText("#010203")
    row.hex_edit.editingFinished.emit()
    assert window.customizer.get_token("surface") == "#010203"
    row.reset_button.click()
    assert window.customizer.get_token("surface") == original
    assert row.hex_edit.text() == original
    assert "surface reset" in window.message_label.text()


def test_live_preview_contains_representative_elements(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    preview = window.preview_panel
    assert preview.preview_frame.objectName() == "themePreview"
    assert preview.sidebar.objectName() == "previewSidebar"
    assert preview.brand_label.text() == "MediaHub"
    assert len(preview.nav_buttons) == 5
    assert preview.nav_buttons[0].objectName() == "previewNavActive"
    assert preview.nav_buttons[1].objectName() == "previewNav"
    assert preview.header.objectName() == "previewHeader"
    assert preview.card.objectName() == "previewCard"
    assert isinstance(preview.primary_button, QPushButton)
    assert isinstance(preview.secondary_button, QPushButton)
    assert isinstance(preview.search_input, QLineEdit)
    assert isinstance(preview.success_label, QLabel)
    assert isinstance(preview.warning_label, QLabel)
    assert isinstance(preview.error_label, QLabel)
    assert isinstance(preview.text_label, QLabel)
    assert isinstance(preview.accent_label, QLabel)

    colours = customizer_env.themes.get_colors()
    preview.set_theme(colours)
    assert preview.colors == colours
    assert preview.stylesheet == build_preview_stylesheet(colours)
    for token in REQUIRED_TOKENS:
        assert colours[token.value] in preview.stylesheet, token.value
    # The preview style sheet is not the application style sheet.
    assert preview.stylesheet != customizer_env.qapp.styleSheet()
    assert not preview.preview_frame.grab().isNull()


def test_live_preview_follows_every_unsaved_colour_change(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    preview = window.preview_panel
    before = preview.stylesheet
    row = window.token_editor.row_for("background")
    row.hex_edit.setText("#202830")
    row.hex_edit.editingFinished.emit()
    assert preview.colors["background"] == "#202830"
    assert preview.stylesheet != before
    assert "#202830" in preview.stylesheet

    row = window.token_editor.row_for("error")
    row.hex_edit.setText("#AA1122")
    row.hex_edit.editingFinished.emit()
    assert preview.colors["error"] == "#AA1122"
    assert "#AA1122" in preview.stylesheet
    preview_data = window.customizer.get_preview_data()
    assert preview.colors == dict(preview_data.colors)


def test_contrast_panel_shows_ratios_status_and_warnings(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    panel = window.contrast_panel
    assert panel.report is not None
    assert len(panel.report.checks) == 21
    assert panel.aa_passed("text_primary", "background") is True
    assert panel.aaa_passed("text_primary", "background") is True
    assert "All 21 checked colour pairs pass WCAG AA" in panel.summary_label.text()
    assert panel.warning_label.text() == "No contrast warnings."
    ratio_label = panel.ratio_labels[("text_primary", "background")]
    assert ratio_label.text().endswith(":1")
    assert panel.aa_labels[("text_primary", "background")].text() == "AA pass"
    assert panel.aaa_labels[("text_primary", "background")].text() == "AAA pass"

    # Make a low-contrast change: text_primary equals background.
    background = window.customizer.get_token("background")
    row = window.token_editor.row_for("text_primary")
    row.hex_edit.setText(background)
    row.hex_edit.editingFinished.emit()

    assert panel.aa_passed("text_primary", "background") is False
    assert panel.aaa_passed("text_primary", "background") is False
    assert panel.aa_labels[("text_primary", "background")].text() == "AA fail"
    assert panel.aaa_labels[("text_primary", "background")].text() == "AAA fail"
    assert "below WCAG AA" in panel.summary_label.text()
    assert "text_primary on background" in panel.warning_label.text()
    assert "1.00:1" in panel.warning_label.text()
    assert len(panel.warnings) >= 1
    # The colour was not changed silently.
    assert window.customizer.get_token("text_primary") == background

    # Low contrast stays editable and savable.
    another = window.token_editor.row_for("secondary")
    another.hex_edit.setText("#123456")
    another.hex_edit.editingFinished.emit()
    assert window.customizer.get_token("secondary") == "#123456"
    window.name_edit.setText("Low Contrast")
    saved = window.save_current_theme()
    assert saved is not None
    assert saved.name == "Low Contrast"
    assert customizer_env.themes.theme_store.exists(saved.id) is True


def test_hex_and_rgb_change_both_wheel_and_inputs_in_the_window(
    customizer_env: SimpleNamespace,
) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    qapp = customizer_env.qapp
    window.select_token_for_picker("button")
    original = window.customizer.get_token("button")
    assert window.target_combo.currentData() == "button"
    assert window.wheel.color == original
    assert window.color_inputs.color == original

    window.color_inputs.hex_edit.setText("#00AA55")
    window.color_inputs.hex_edit.editingFinished.emit()
    qapp.processEvents()
    assert window.wheel.color == "#00AA55"
    assert window.color_inputs.color == "#00AA55"
    assert window.customizer.get_token("button") == "#00AA55"
    assert window.preview_panel.colors["button"] == "#00AA55"

    window.color_inputs.submit_rgb(10, 20, 30)
    qapp.processEvents()
    assert window.wheel.color == "#0A141E"
    assert window.color_inputs.hex_edit.text() == "#0A141E"
    assert window.customizer.get_token("button") == "#0A141E"

    # Selecting the base target shows the base colour, not the token colour.
    window.target_combo.setCurrentIndex(0)
    qapp.processEvents()
    assert window.target_combo.currentData() == ""
    window.color_inputs.hex_edit.setText("#336699")
    window.color_inputs.hex_edit.editingFinished.emit()
    assert window.customizer.base_color == "#336699"
    window.target_combo.setCurrentIndex(window.target_combo.findData("button"))
    qapp.processEvents()
    assert window.wheel.color == "#0A141E"
    window.target_combo.setCurrentIndex(0)
    qapp.processEvents()
    assert window.wheel.color == "#336699"


def test_custom_theme_active_opens_in_place(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    customizer = window.customizer
    # Save a custom theme through the backend and make it active.
    customizer.start_new_theme(theme_id="ocean", name="Ocean", base_color="#1D4ED8")
    customizer.save_theme()
    customizer.cancel_editing()
    themes.set_active_theme("ocean")
    window.start_from_active_theme()

    assert customizer.theme_id == "ocean"
    assert customizer.name == "Ocean"
    assert customizer.template_id is None
    assert customizer.has_unsaved_changes is False
    assert window.state_label.text() == "Saved"
    assert window.state_label.property("unsaved") == "false"
    assert window.name_edit.text() == "Ocean"
    assert window.theme_combo.currentData() == "ocean"
    assert window.delete_button.isEnabled() is True
    assert window.preview_panel.colors["background"] == themes.get_color("background")
    assert "Editing custom theme" in window.message_label.text()


def test_customizer_uses_light_and_pure_black_colours(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    themes = customizer_env.themes
    app = customizer_env.theme_application

    app.set_theme("pure-black")
    window.customizer.cancel_editing()
    window.start_from_active_theme()
    assert window.customizer.theme_id == "pure-black-custom"
    assert window.token_editor.row_for("background").hex_edit.text() == "#000000"
    assert window.token_editor.row_for("surface").hex_edit.text() == "#000000"
    expected_pure_black = {token.value: value for token, value in PURE_BLACK_THEME.colors.items()}
    assert dict(window.preview_panel.colors) == expected_pure_black

    app.set_theme("light")
    window.customizer.cancel_editing()
    window.start_from_active_theme()
    assert window.customizer.theme_id == "light-custom"
    expected_light = {token.value: value for token, value in LIGHT_THEME.colors.items()}
    assert dict(window.preview_panel.colors) == expected_light
    assert window.token_editor.row_for("background").hex_edit.text() == "#F5F5F7"

    # Theme switching through ThemeApplication still works with the customizer open.
    # The customizer keeps its own editing session until another theme is opened.
    app.set_theme("dark")
    assert themes.active_theme_id == "dark"
    assert "#121212" in customizer_env.qapp.styleSheet()
    assert window.customizer.theme_id == "light-custom"
    assert dict(window.preview_panel.colors) == expected_light
    app.set_theme("pure-black")
    assert themes.active_theme_id == "pure-black"
    assert "#000000" in customizer_env.qapp.styleSheet()
    assert dict(window.preview_panel.colors) == expected_light
    window.customizer.cancel_editing()
    window.start_from_active_theme()
    assert window.customizer.theme_id == "pure-black-custom"
    assert dict(window.preview_panel.colors) == expected_pure_black


def test_palette_panel_direct_api(customizer_env: SimpleNamespace) -> None:
    window: ThemeCustomizerWindow = customizer_env.window
    panel = window.palette_panel
    assert panel.customizer is window.customizer
    window.customizer.set_base_color("#2E86AB")
    assert panel.generate_palette() is not None
    assert len(panel.swatches) == DEFAULT_SHADE_COUNT
    panel.target_combo.setCurrentIndex(panel.target_combo.findData("border"))
    assert panel.apply_selected_shade() is False
    panel.swatches[0].click()
    assert panel.apply_selected_shade() is True
    assert window.customizer.get_token("border") == window.customizer.palette.darkest  # type: ignore[union-attr]
    assert panel.apply_palette() is True
    expected = suggest_semantic_colors(window.customizer.palette, appearance="auto")  # type: ignore[arg-type]
    assert {t.value: window.customizer.get_token(t) for t in REQUIRED_TOKENS} == expected
    assert panel.palette_settings()["shade_count"] == DEFAULT_SHADE_COUNT
    palette = generate_palette("#2E86AB", shade_count=4)
    assert panel.palette_settings()["saturation"] == 1.0
    assert len(palette) == 4
    assert build_stylesheet(window.customizer.get_preview_data().colors) != ""
