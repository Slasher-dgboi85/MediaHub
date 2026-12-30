"""Main MediaHub desktop window.

The window has three areas:

* a sidebar with the MediaHub brand, exactly seven primary navigation items
  and Settings access near the bottom,
* a header with the current page title, a search placeholder, a Settings
  button and an empty slot for future profile/status controls,
* a stacked content area with the seven pages.

Colours come only from the style sheet built by
:class:`app.ui.theme_application.ThemeApplication`.  This module sets object
names and properties, never colour values.
"""

from __future__ import annotations

import logging
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME
from app.core.config import ConfigManager
from app.core.errors import ConfigurationError
from app.core.paths import AppPaths
from app.themes import ThemeManager
from app.ui.navigation import PRIMARY_NAV_ITEMS, SIDEBAR_WIDTH, Sidebar
from app.ui.pages import BasePage
from app.ui.theme_application import ThemeApplication

logger = logging.getLogger(__name__)

PAGE_TITLES: dict[str, str] = {item.page_id: item.label for item in PRIMARY_NAV_ITEMS}
"""Page identifier to page label mapping, in navigation order."""

_ICON_NAMES: tuple[str, ...] = ("mediahub.png", "mediahub.ico", "mediahub.svg")


def find_window_icon(paths: AppPaths) -> QIcon | None:
    """Return the application icon when an icon file exists, else ``None``.

    Icon files are looked up in the ``assets/icons`` folder of the
    application.  No icon is created when the folder has no MediaHub icon.
    """
    icon_dir = paths.assets_dir / "icons"
    for name in _ICON_NAMES:
        candidate = icon_dir / name
        if candidate.is_file():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    return None


class MainWindow(QMainWindow):
    """The MediaHub desktop shell.

    Parameters
    ----------
    themes:
        A loaded :class:`ThemeManager`.
    config_manager:
        A loaded :class:`ConfigManager`.  Window size, the start page and
        confirm-on-exit come from the current configuration.
    theme_application:
        Optional :class:`ThemeApplication`.  When it is not given, a new one is
        created for ``themes`` (the style sheet is then not applied to an
        application until :meth:`ThemeApplication.attach` is called).
    paths:
        User and application paths.  Defaults to ``config_manager.paths``.
    database:
        Optional initialized :class:`~app.database.Database`.  It is passed to
        the Settings window for diagnostics; the window never closes it.
    """

    def __init__(
        self,
        themes: ThemeManager,
        config_manager: ConfigManager,
        *,
        theme_application: ThemeApplication | None = None,
        paths: AppPaths | None = None,
        database: object | None = None,
    ) -> None:
        super().__init__()
        self.themes = themes
        self.config_manager = config_manager
        self.paths = paths if paths is not None else config_manager.paths
        self.database = database
        self.theme_application = theme_application or ThemeApplication(themes)
        self._settings_window = None
        self._maximized_on_show = bool(config_manager.config.window.start_maximized)
        self._skip_exit_confirmation = False

        config = config_manager.config
        self.setWindowTitle(f"{APP_NAME} - {self.title_for('home')}")
        self.resize(config.window.width, config.window.height)
        self.setMinimumSize(config.window.min_width, config.window.min_height)
        self.setObjectName("mainWindow")

        icon = find_window_icon(self.paths)
        if icon is not None:
            self.setWindowIcon(icon)

        self._build_ui()
        self._build_shortcuts()

        self.theme_application.theme_changed.connect(self._on_theme_changed)

        start_page = "home"
        if config.startup.restore_last_page and config.startup.last_page in self.pages:
            start_page = config.startup.last_page
        self.navigate(start_page, focus=False)

    # -- UI construction --------------------------------------------------

    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("central")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = Sidebar(parent=central)
        self.sidebar.setFixedWidth(SIDEBAR_WIDTH)
        self.sidebar.navigation_changed.connect(self._on_navigation_changed)
        self.sidebar.settings_requested.connect(self.open_settings)
        root.addWidget(self.sidebar)

        right = QWidget(central)
        right.setObjectName("mainArea")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # Header: page title, search placeholder, Settings button and a slot
        # for future profile/status controls.
        self.header = QWidget(right)
        self.header.setObjectName("header")
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(24, 14, 24, 14)
        header_layout.setSpacing(12)

        self.header_title = QLabel(self.title_for("home"), self.header)
        self.header_title.setObjectName("headerTitle")
        header_layout.addWidget(self.header_title)
        header_layout.addStretch(1)

        self.header_search = QLineEdit(self.header)
        self.header_search.setObjectName("headerSearch")
        self.header_search.setPlaceholderText("Search (not available yet)")
        self.header_search.setAccessibleName("Quick search")
        self.header_search.setEnabled(False)
        self.header_search.setMaximumWidth(240)
        self.header_search.setToolTip("Search is available in a later version.")
        header_layout.addWidget(self.header_search)

        self.header_actions = QWidget(self.header)
        self.header_actions.setObjectName("headerActions")
        actions_layout = QHBoxLayout(self.header_actions)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(8)

        self.header_settings_button = QPushButton("Settings", self.header_actions)
        self.header_settings_button.setObjectName("headerSettingsButton")
        self.header_settings_button.setToolTip("Open settings (Ctrl+,)")
        self.header_settings_button.setAccessibleName("Settings")
        self.header_settings_button.clicked.connect(self.open_settings)
        actions_layout.addWidget(self.header_settings_button)

        # Empty container kept for future profile and status controls.
        self.status_slot = QWidget(self.header_actions)
        self.status_slot.setObjectName("headerStatusSlot")
        actions_layout.addWidget(self.status_slot)
        header_layout.addWidget(self.header_actions)
        right_layout.addWidget(self.header)

        # Pages.
        self.stack = QStackedWidget(right)
        self.stack.setObjectName("pageStack")
        self.pages: dict[str, BasePage] = {}
        self._nav_buttons = self.sidebar.navigation
        for item in PRIMARY_NAV_ITEMS:
            page = item.page_class(parent=self.stack)
            self.pages[item.page_id] = page
            self.stack.addWidget(page)
        right_layout.addWidget(self.stack, 1)
        root.addWidget(right, 1)
        self.setCentralWidget(central)

    def _build_shortcuts(self) -> None:
        """Add Alt+1..7 for the pages and Ctrl+, for Settings."""
        self.navigation_shortcuts: list[QShortcut] = []
        for index, item in enumerate(PRIMARY_NAV_ITEMS, start=1):
            shortcut = QShortcut(QKeySequence(f"Alt+{index}"), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda page_id=item.page_id: self.navigate(page_id))
            self.navigation_shortcuts.append(shortcut)
        self.settings_shortcut = QShortcut(QKeySequence("Ctrl+,"), self)
        self.settings_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self.settings_shortcut.activated.connect(self.open_settings)

    # -- Page navigation --------------------------------------------------

    @property
    def page_ids(self) -> tuple[str, ...]:
        """Page identifiers in primary navigation order."""
        return tuple(self.pages)

    @property
    def current_page_id(self) -> str:
        """Identifier of the page that is shown now."""
        current = self.stack.currentWidget()
        for page_id, page in self.pages.items():
            if page is current:
                return page_id
        return "home"

    @property
    def current_page(self) -> BasePage:
        """The page widget that is shown now."""
        return self.pages[self.current_page_id]

    @property
    def settings_window(self):
        """The open Settings window, or ``None``."""
        return self._settings_window

    @staticmethod
    def title_for(page_id: str) -> str:
        """Return the page label for ``page_id``.

        Raises
        ------
        ValueError
            When ``page_id`` is not one of the seven primary pages.
        """
        try:
            return PAGE_TITLES[page_id]
        except KeyError as exc:
            raise ValueError(
                f"Unknown page '{page_id}'. Valid pages: " + ", ".join(PAGE_TITLES)
            ) from exc

    def page_for(self, page_id: str) -> BasePage:
        """Return the page widget for ``page_id``."""
        self.title_for(page_id)
        return self.pages[page_id]

    def navigate(self, page_id: str, *, focus: bool = True) -> BasePage:
        """Show the page for ``page_id`` and mark it as the active item.

        Raises
        ------
        ValueError
            When ``page_id`` is not one of the seven primary pages.
        """
        self.title_for(page_id)
        page = self.pages[page_id]
        self.stack.setCurrentWidget(page)
        self._nav_buttons.set_active(page_id)
        label = PAGE_TITLES[page_id]
        self.header_title.setText(label)
        self.setWindowTitle(f"{APP_NAME} - {label}")
        if focus:
            self._nav_buttons.button(page_id).setFocus()
        return page

    def _on_navigation_changed(self, page_id: str) -> None:
        if page_id != self.current_page_id:
            self.navigate(page_id)

    # -- Settings ---------------------------------------------------------

    def open_settings(self):
        """Open (or raise) the Settings window and return it.

        Settings is a separate window, not an eighth navigation tab.
        """
        from app.ui.settings import SettingsWindow

        window = self._settings_window
        if window is None:
            window = SettingsWindow(
                self.config_manager,
                self.themes,
                self.theme_application,
                self.paths,
                database=self.database,
                parent=self,
            )
            self._settings_window = window
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    # -- Theme ------------------------------------------------------------

    def _on_theme_changed(self, theme_id: str) -> None:
        """React to a theme switch made through the ThemeApplication."""
        self.setProperty("activeTheme", theme_id)
        logger.info("Interface restyled for theme %s.", theme_id)

    # -- Window behaviour -------------------------------------------------

    def showEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().showEvent(event)
        if self._maximized_on_show:
            self._maximized_on_show = False
            self.setWindowState(self.windowState() | Qt.WindowState.WindowMaximized)

    def _save_last_page(self) -> None:
        config = self.config_manager.config
        if not config.startup.restore_last_page:
            return
        page_id = self.current_page_id
        if config.startup.last_page == page_id:
            return
        updated = replace(config, startup=replace(config.startup, last_page=page_id))
        try:
            self.config_manager.save(updated)
        except ConfigurationError as exc:
            logger.warning("Could not save the last page: %s", exc)

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        if (
            self.config_manager.config.general.confirm_on_exit
            and not self._skip_exit_confirmation
        ):
            answer = QMessageBox.question(
                self,
                APP_NAME,
                "Do you want to close MediaHub?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self._save_last_page()
        if self._settings_window is not None:
            self._settings_window.close()
        super().closeEvent(event)


__all__ = ["MainWindow", "PAGE_TITLES", "find_window_icon"]
