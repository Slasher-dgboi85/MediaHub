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

from collections.abc import Mapping
from string import Template

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from app.themes import REQUIRED_TOKENS, SemanticToken, Theme, ThemeManager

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
QLineEdit, QComboBox {
    background-color: $surface;
    color: $text_primary;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 6px 8px;
}
QLineEdit:disabled, QComboBox:disabled {
    background-color: $surface;
    color: $text_secondary;
}
QLineEdit:focus, QComboBox:focus {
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
    values: dict[str, str] = {}
    for token in REQUIRED_TOKENS:
        try:
            values[token.value] = colors[token.value]
        except KeyError as exc:
            raise KeyError(f"Missing theme colour token '{token.value}'.") from exc
    return _STYLESHEET_TEMPLATE.substitute(values)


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
