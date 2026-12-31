"""Apply the active MediaHub theme to the Qt interface.

This module is the one place that turns semantic theme tokens into a Qt style
sheet.  Page and settings modules never contain colour values; they only set
object names and dynamic properties that the style sheet in this module
styles.

``ThemeApplication`` wraps the existing :class:`~app.themes.manager.ThemeManager`
and adds Qt signals.  A theme switch still goes through
``ThemeManager.set_active_theme()`` so the selection is validated and saved in
the existing settings file.
"""

from __future__ import annotations

import colorsys
import math
from collections.abc import Mapping
from string import Template

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget

from app.themes import REQUIRED_TOKENS, SemanticToken, Theme, ThemeManager
from app.themes.colors import hex_to_rgb, rgb_to_hex

TOKEN_PLACEHOLDERS: dict[SemanticToken, str] = {token: f"${token.value}" for token in REQUIRED_TOKENS}
"""Style sheet placeholder for each semantic token, for example ``$background``."""


_STYLESHEET_TEMPLATE = Template(
    """
/* Base */
QMainWindow, QDialog, QWidget#page, QWidget#pageContent, QWidget#settingsPage,
QScrollArea#pageScroll, QScrollArea#pageScroll > QWidget > QWidget {
    background-color: $background;
}
QWidget {
    color: $text_primary;
    font-size: 14px;
}
QStackedWidget {
    background-color: transparent;
}
QLabel {
    background-color: transparent;
}
QLabel#pageTitle {
    font-size: 26px;
    font-weight: 700;
    color: $text_primary;
}
QLabel#pageSubtitle {
    font-size: 14px;
    color: $text_secondary;
}
QLabel#sectionTitle {
    font-size: 16px;
    font-weight: 600;
    color: $text_primary;
}
QLabel#emptyState {
    color: $text_secondary;
    font-size: 13px;
}
QLabel#filterLabel {
    color: $text_secondary;
    font-size: 13px;
    font-weight: 600;
}
QLabel#noticeBanner {
    background-color: $surface;
    color: $text_secondary;
    border: 1px solid $border;
    border-left: 4px solid $secondary;
    border-radius: 6px;
    padding: 10px 12px;
}
QLabel#statusSuccess {
    color: $success;
}
QLabel#statusWarning {
    color: $warning;
}
QLabel#statusError {
    color: $error;
}
QLabel#settingsMessage {
    color: $text_secondary;
    font-size: 13px;
}
QLabel#settingsMessage[error="true"] {
    color: $error;
}
QLabel#settingsMessage[success="true"] {
    color: $success;
}
QLabel#customizerStatus {
    color: $text_secondary;
    font-size: 13px;
}
QLabel#customizerStatus[unsaved="true"] {
    color: $warning;
}
QLabel#contrastBadge {
    font-weight: 600;
}
QLabel#contrastBadge[pass="true"] {
    color: $success;
}
QLabel#contrastBadge[pass="false"] {
    color: $error;
}
QLabel#tokenName {
    color: $text_primary;
    font-weight: 600;
}
QLabel#tokenLabel {
    color: $text_secondary;
    font-size: 12px;
}
QLabel#tokenRgb {
    color: $text_secondary;
    font-size: 12px;
}

/* Sidebar and navigation */
QWidget#sidebar {
    background-color: $sidebar;
    border-right: 1px solid $border;
}
QLabel#brandTitle {
    font-size: 22px;
    font-weight: 700;
    color: $text_primary;
}
QLabel#brandSubtitle {
    font-size: 12px;
    color: $text_secondary;
}
QPushButton#navButton {
    background-color: transparent;
    color: $text_secondary;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 6px;
    text-align: left;
    padding: 10px 12px;
    font-weight: 400;
}
QPushButton#navButton:hover {
    background-color: $surface_hover;
    color: $text_primary;
}
QPushButton#navButton:checked {
    background-color: $surface_hover;
    color: $primary;
    border-left: 3px solid $primary;
    font-weight: 700;
}
QPushButton#navButton:focus {
    border: 1px solid $primary;
    border-left: 3px solid $primary;
}

/* Header */
QWidget#header {
    background-color: $background;
    border-bottom: 1px solid $border;
}
QLabel#headerTitle {
    font-size: 18px;
    font-weight: 600;
    color: $text_primary;
}
QLineEdit#headerSearch {
    background-color: $surface;
    color: $text_primary;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 6px 10px;
}

/* Inputs */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: $surface;
    color: $text_primary;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 6px 8px;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background-color: $surface;
    color: $text_secondary;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 2px solid $primary;
}
QComboBox QAbstractItemView {
    background-color: $surface;
    color: $text_primary;
    border: 1px solid $border;
    selection-background-color: $surface_hover;
    selection-color: $text_primary;
}
QCheckBox, QRadioButton {
    background-color: transparent;
    color: $text_primary;
    spacing: 8px;
}
QCheckBox:disabled, QRadioButton:disabled {
    color: $text_secondary;
}

/* Buttons and chips */
QPushButton {
    background-color: $button;
    color: $button_text;
    border: 1px solid $button;
    border-radius: 6px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    border: 2px solid $primary;
}
QPushButton:pressed {
    background-color: $surface_hover;
    color: $text_primary;
}
QPushButton:disabled {
    background-color: $surface;
    color: $text_secondary;
    border: 1px solid $border;
}
QPushButton#chipButton {
    background-color: $surface;
    color: $text_secondary;
    border: 1px solid $border;
    border-radius: 14px;
    padding: 6px 14px;
    font-weight: 400;
}
QPushButton#chipButton:hover {
    background-color: $surface_hover;
    color: $text_primary;
    border: 1px solid $primary;
}
QPushButton#chipButton:checked {
    background-color: $surface_hover;
    color: $primary;
    border: 1px solid $primary;
    font-weight: 600;
}

/* Cards and results */
QFrame#sectionCard, QFrame#resultsArea, QFrame#settingsGroup {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 8px;
}
QFrame#sectionCard QLabel#sectionTitle, QFrame#resultsArea QLabel#sectionTitle {
    background-color: transparent;
}
QFrame#sectionCard QLabel#emptyState, QFrame#resultsArea QLabel#emptyState {
    background-color: transparent;
}

/* Settings navigation */
QListWidget#settingsNavigation {
    background-color: $sidebar;
    color: $text_primary;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 6px;
    outline: 0;
}
QListWidget#settingsNavigation::item {
    color: $text_secondary;
    padding: 9px 10px;
    border-radius: 6px;
}
QListWidget#settingsNavigation::item:hover {
    background-color: $surface_hover;
    color: $text_primary;
}
QListWidget#settingsNavigation::item:selected {
    background-color: $surface_hover;
    color: $primary;
    font-weight: 600;
}

/* Scroll areas and scroll bars */
QScrollArea {
    border: none;
    background-color: transparent;
}
QScrollArea#customizerColumn > QWidget > QWidget {
    background-color: transparent;
}
QScrollBar:vertical {
    background: $background;
    width: 10px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: $border;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar:horizontal {
    background: $background;
    height: 10px;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background: $border;
    border-radius: 4px;
    min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

/* Tool tips */
QToolTip {
    background-color: $surface;
    color: $text_primary;
    border: 1px solid $border;
}
"""
)
"""Style sheet template.  Every ``$token`` is a semantic colour token."""


_PREVIEW_TEMPLATE = Template(
    """
QFrame#themePreview {
    background-color: $background;
    border: 1px solid $border;
    border-radius: 8px;
}
QFrame#themePreview QFrame#previewSidebar {
    background-color: $sidebar;
    border: none;
    border-right: 1px solid $border;
}
QFrame#themePreview QLabel#previewBrand {
    color: $text_primary;
    background-color: transparent;
    font-size: 16px;
    font-weight: 700;
}
QFrame#themePreview QPushButton#previewNav {
    background-color: transparent;
    color: $text_secondary;
    border: none;
    border-left: 3px solid transparent;
    border-radius: 4px;
    text-align: left;
    padding: 6px 8px;
    font-weight: 400;
}
QFrame#themePreview QPushButton#previewNavActive {
    background-color: $surface_hover;
    color: $primary;
    border: none;
    border-left: 3px solid $primary;
    border-radius: 4px;
    text-align: left;
    padding: 6px 8px;
    font-weight: 700;
}
QFrame#themePreview QFrame#previewHeader {
    background-color: $background;
    border: none;
    border-bottom: 1px solid $border;
}
QFrame#themePreview QLabel#previewTitle {
    color: $text_primary;
    background-color: transparent;
    font-size: 15px;
    font-weight: 600;
}
QFrame#themePreview QFrame#previewCard {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 6px;
}
QFrame#themePreview QLabel#previewCardTitle {
    color: $text_primary;
    background-color: transparent;
    font-weight: 600;
}
QFrame#themePreview QLabel#previewSecondary {
    color: $text_secondary;
    background-color: transparent;
    font-size: 12px;
}
QFrame#themePreview QLabel#previewText {
    color: $text_primary;
    background-color: transparent;
}
QFrame#themePreview QPushButton#previewPrimaryButton {
    background-color: $button;
    color: $button_text;
    border: 1px solid $button;
    border-radius: 5px;
    padding: 5px 12px;
    font-weight: 600;
}
QFrame#themePreview QPushButton#previewButton {
    background-color: $surface_hover;
    color: $text_primary;
    border: 1px solid $border;
    border-radius: 5px;
    padding: 5px 12px;
}
QFrame#themePreview QLineEdit#previewInput {
    background-color: $surface;
    color: $text_primary;
    border: 1px solid $border;
    border-radius: 5px;
    padding: 5px 8px;
}
QFrame#themePreview QLabel#previewAccent {
    color: $secondary;
    background-color: transparent;
    font-weight: 600;
}
QFrame#themePreview QLabel#previewSuccess {
    color: $success;
    background-color: transparent;
}
QFrame#themePreview QLabel#previewWarning {
    color: $warning;
    background-color: transparent;
}
QFrame#themePreview QLabel#previewError {
    color: $error;
    background-color: transparent;
}
"""
)
"""Style sheet template of the live preview panel.  It uses the same tokens."""


def _substitute_template(template: Template, colors: Mapping[str, str]) -> str:
    """Fill every semantic token placeholder of ``template`` from ``colors``."""
    values: dict[str, str] = {}
    for token in REQUIRED_TOKENS:
        try:
            values[token.value] = colors[token.value]
        except KeyError as exc:
            raise KeyError(f"Missing theme colour token '{token.value}'.") from exc
    return template.substitute(values)


def build_stylesheet(colors: Mapping[str, str]) -> str:
    """Return the Qt style sheet for ``colors`` (a token-name mapping).

    All 14 semantic tokens are required.  A missing token raises
    :class:`KeyError` with the token name so that a broken theme is noticed
    at once.

    Raises
    ------
    KeyError
        When a required semantic token is not in ``colors``.
    """
    return _substitute_template(_STYLESHEET_TEMPLATE, colors)


def build_preview_stylesheet(colors: Mapping[str, str]) -> str:
    """Return the Qt style sheet of the live preview for ``colors``.

    The preview style sheet uses the same 14 semantic tokens as the main
    style sheet.  It is applied only to the preview frame of the Theme
    Customizer, so an unsaved theme can be shown without changing the active
    application theme.

    Raises
    ------
    KeyError
        When a required semantic token is not in ``colors``.
    """
    return _substitute_template(_PREVIEW_TEMPLATE, colors)


def apply_widget_stylesheet(widget: QWidget, sheet: str) -> None:
    """Apply a style sheet text to one widget (for example a preview frame).

    This function is the only place that calls ``setStyleSheet`` besides
    :meth:`ThemeApplication.apply`.  Page and customizer modules keep no
    colour values of their own.
    """
    widget.setStyleSheet(sheet)


# -- Colour conversion and painting helpers for the Theme Customizer -------
#
# The Theme Customizer shows colour values while the user edits them.  The
# painting helpers below live in this module so that the customizer modules
# contain no colour values and no QColor calls.


def qcolor_from_hex(value: str) -> QColor:
    """Return a :class:`QColor` for a HEX colour such as ``#1D4ED8``."""
    red, green, blue = hex_to_rgb(value)
    return QColor(red, green, blue)


def hsv_hex(hue: float, saturation: float, value: float = 1.0) -> str:
    """Return ``#RRGGBB`` for a hue in degrees and saturation/value from 0 to 1."""
    hue_ratio = (float(hue) % 360.0) / 360.0
    sat = max(0.0, min(1.0, float(saturation)))
    val = max(0.0, min(1.0, float(value)))
    red, green, blue = colorsys.hsv_to_rgb(hue_ratio, sat, val)
    return rgb_to_hex(
        int(red * 255.0 + 0.5),
        int(green * 255.0 + 0.5),
        int(blue * 255.0 + 0.5),
    )


def hue_saturation(value: str) -> tuple[float, float]:
    """Return ``(hue in degrees, saturation 0..1)`` for a HEX colour."""
    red, green, blue = hex_to_rgb(value)
    hue, saturation, _ = colorsys.rgb_to_hsv(red / 255.0, green / 255.0, blue / 255.0)
    degrees = hue * 360.0
    if degrees >= 360.0 - 1e-9:
        degrees = 0.0
    return degrees, saturation


def paint_color_wheel(painter: QPainter, rect: QRectF, marker_hex: str | None = None) -> None:
    """Paint a circular hue/saturation wheel into ``rect``.

    Hue runs counterclockwise around the wheel; the centre is white
    (saturation 0) and the edge has full saturation.  When ``marker_hex`` is
    given, a marker shows the position of that colour.
    """
    side = min(rect.width(), rect.height())
    if side <= 6.0:
        return
    area = QRectF(
        rect.center().x() - side / 2.0 + 2.0,
        rect.center().y() - side / 2.0 + 2.0,
        side - 4.0,
        side - 4.0,
    )
    center = area.center()
    radius = area.width() / 2.0
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)

    hue_gradient = QConicalGradient(center, 0.0)
    for step in range(0, 361, 5):
        hue_gradient.setColorAt(min(step / 360.0, 1.0), QColor.fromHsv(step % 360, 255, 255))
    painter.setBrush(hue_gradient)
    painter.drawEllipse(area)

    shade = QRadialGradient(center, radius)
    shade.setColorAt(0.0, QColor(255, 255, 255, 255))
    shade.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.setBrush(shade)
    painter.drawEllipse(area)

    ring = QPen(QColor(128, 128, 128, 140))
    ring.setWidthF(1.0)
    painter.setPen(ring)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(area)

    if marker_hex:
        hue, saturation = hue_saturation(marker_hex)
        angle = math.radians(hue)
        marker_radius = radius * saturation
        marker_x = center.x() + marker_radius * math.cos(angle)
        marker_y = center.y() - marker_radius * math.sin(angle)
        marker = QPointF(marker_x, marker_y)
        painter.setPen(QPen(QColor(255, 255, 255), 2.0))
        painter.setBrush(qcolor_from_hex(marker_hex))
        painter.drawEllipse(marker, 6.0, 6.0)
        painter.setPen(QPen(QColor(0, 0, 0, 120), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(marker, 7.5, 7.5)
    painter.restore()


def paint_swatch(
    painter: QPainter,
    rect: QRectF,
    color_hex: str,
    *,
    border_hex: str | None = None,
    highlight_hex: str | None = None,
    selected: bool = False,
) -> None:
    """Paint one colour swatch with a border into ``rect``."""
    inner = rect.adjusted(1.5, 1.5, -1.5, -1.5)
    if inner.width() <= 0.0 or inner.height() <= 0.0:
        return
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setBrush(qcolor_from_hex(color_hex))
    if selected:
        pen_color = qcolor_from_hex(highlight_hex) if highlight_hex else QColor(255, 255, 255)
        pen = QPen(pen_color, 2.5)
    elif border_hex:
        pen = QPen(qcolor_from_hex(border_hex), 1.25)
    else:
        pen = QPen(QColor(128, 128, 128, 170), 1.0)
    painter.setPen(pen)
    painter.drawRoundedRect(inner, 4.0, 4.0)
    painter.restore()


def swatch_pixmap(
    color_hex: str,
    width: int,
    height: int,
    *,
    border_hex: str | None = None,
    highlight_hex: str | None = None,
    selected: bool = False,
) -> QPixmap:
    """Return a pixmap with one colour swatch for a label or button icon."""
    pixmap = QPixmap(max(1, width), max(1, height))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        paint_swatch(
            painter,
            QRectF(0.0, 0.0, float(pixmap.width()), float(pixmap.height())),
            color_hex,
            border_hex=border_hex,
            highlight_hex=highlight_hex,
            selected=selected,
        )
    finally:
        painter.end()
    return pixmap


def swatch_icon(
    color_hex: str,
    size: int = 18,
    *,
    border_hex: str | None = None,
) -> QIcon:
    """Return an icon with one colour swatch."""
    return QIcon(swatch_pixmap(color_hex, size, size, border_hex=border_hex))


# -- MediaHub application and tray icon (Version 1.0-G) ---------------------
#
# The tray icon is drawn here so that no other interface module holds colour
# values.  When an icon file exists in ``assets/icons`` it is used instead.

_ICON_FILENAMES: tuple[str, ...] = ("mediahub.png", "mediahub.ico", "mediahub.svg")


def build_app_icon_pixmap(size: int = 64, *, active: bool = False) -> QPixmap:
    """Draw the MediaHub icon: a rounded blue tile with a white play mark.

    When ``active`` is ``True`` a small green badge shows that background work
    is active.
    """
    from PySide6.QtGui import QPolygonF

    side = max(16, int(size))
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        margin = side * 0.05
        body = QRectF(margin, margin, side - 2.0 * margin, side - 2.0 * margin)
        radius = side * 0.22
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(37, 99, 235))
        painter.drawRoundedRect(body, radius, radius)

        centre = side / 2.0
        reach = side * 0.25
        triangle = QPolygonF(
            [
                QPointF(centre - reach * 0.55, centre - reach),
                QPointF(centre - reach * 0.55, centre + reach),
                QPointF(centre + reach * 0.95, centre),
            ]
        )
        painter.setBrush(QColor(255, 255, 255))
        painter.drawPolygon(triangle)

        if active:
            badge_radius = side * 0.17
            badge_centre = QPointF(
                side - margin - badge_radius * 0.85,
                side - margin - badge_radius * 0.85,
            )
            painter.setBrush(QColor(34, 197, 94))
            painter.drawEllipse(badge_centre, badge_radius, badge_radius)
            painter.setPen(QPen(QColor(255, 255, 255), max(1.0, side * 0.035)))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(badge_centre, badge_radius, badge_radius)
    finally:
        painter.end()
    return pixmap


def build_tray_icon(*, active: bool = False, paths: object | None = None) -> QIcon:
    """Return the MediaHub icon for the window and the system tray.

    When ``paths`` is given and an icon file exists in its ``assets/icons``
    folder, that file is used.  Otherwise a clean icon is drawn in memory, so
    MediaHub never depends on a missing external file.
    """
    if paths is not None:
        assets = getattr(paths, "assets_dir", None)
        if assets is not None:
            icon_dir = assets / "icons"
            for name in _ICON_FILENAMES:
                candidate = icon_dir / name
                if candidate.is_file():
                    icon = QIcon(str(candidate))
                    if not icon.isNull():
                        return icon
    icon = QIcon()
    for size in (16, 24, 32, 48, 64):
        icon.addPixmap(build_app_icon_pixmap(size, active=active))
    return icon


class ThemeApplication(QObject):
    """Connect the :class:`ThemeManager` to a :class:`QApplication`.

    Parameters
    ----------
    themes:
        A loaded :class:`ThemeManager`.  Colours are read from it through
        semantic tokens only.
    app:
        Optional Qt application.  When it is given, :meth:`apply` also sets
        the style sheet on it.

    Signals
    -------
    theme_changed(str)
        Emitted with the new theme identifier after :meth:`set_theme` or
        :meth:`refresh`.
    """

    theme_changed = Signal(str)

    def __init__(self, themes: ThemeManager, app: QApplication | None = None) -> None:
        super().__init__()
        self._themes = themes
        self._app = app
        self._stylesheet: str | None = None

    # -- Properties -------------------------------------------------------

    @property
    def themes(self) -> ThemeManager:
        """The theme manager that supplies the colours."""
        return self._themes

    @property
    def app(self) -> QApplication | None:
        """The Qt application the style sheet is applied to, when one is set."""
        return self._app

    @property
    def colors(self) -> dict[str, str]:
        """All active theme colours as a token-name mapping."""
        return self._themes.get_colors()

    @property
    def stylesheet(self) -> str:
        """The style sheet for the active theme (built on demand)."""
        if self._stylesheet is None:
            return build_stylesheet(self.colors)
        return self._stylesheet

    # -- Operations -------------------------------------------------------

    def attach(self, app: QApplication) -> None:
        """Use ``app`` for style sheet updates and apply the active theme."""
        self._app = app
        self.apply()

    def apply(self) -> str:
        """Build the style sheet from the active theme and apply it.

        Returns the applied style sheet text.
        """
        sheet = build_stylesheet(self.colors)
        self._stylesheet = sheet
        if self._app is not None:
            self._app.setStyleSheet(sheet)
        return sheet

    def set_theme(self, theme_id: str) -> Theme:
        """Switch the active theme through :class:`ThemeManager` and restyle.

        The selection is validated and saved by ``ThemeManager`` in the
        existing settings file.  When the switch or the save fails, the
        error is raised and the old theme stays active.

        Returns the newly active :class:`~app.themes.Theme`.
        """
        theme = self._themes.set_active_theme(theme_id)
        self.apply()
        self.theme_changed.emit(theme.id)
        return theme

    def refresh(self) -> str:
        """Re-apply the style sheet and emit :attr:`theme_changed`."""
        sheet = self.apply()
        self.theme_changed.emit(self._themes.active_theme_id)
        return sheet
