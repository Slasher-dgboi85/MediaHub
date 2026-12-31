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
from typing import Any, Callable

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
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
from app.background import BackgroundTaskService
from app.core.config import ConfigManager
from app.core.errors import ConfigurationError
from app.core.paths import AppPaths
from app.themes import ThemeManager
from app.ui.navigation import PRIMARY_NAV_ITEMS, SIDEBAR_WIDTH, Sidebar
from app.ui.pages import BasePage
from app.ui.theme_application import ThemeApplication
from app.ui.tray import TrayController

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
    task_service:
        Optional :class:`~app.background.BackgroundTaskService`.  When it is
        not given, the window creates its own empty service (idle).
    tray_factory:
        Optional callable that creates the tray icon object.  Tests pass a
        fake object so no operating system tray is needed.
    tray_available:
        Optional override for the system tray check.  ``None`` asks Qt.
    """

    def __init__(
        self,
        themes: ThemeManager,
        config_manager: ConfigManager,
        *,
        theme_application: ThemeApplication | None = None,
        paths: AppPaths | None = None,
        database: object | None = None,
        task_service: BackgroundTaskService | None = None,
        tray_factory: Callable[[Any], Any] | None = None,
        tray_available: bool | None = None,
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

        # Version 1.0-G: background tasks and the system tray.
        self.task_service = task_service if task_service is not None else BackgroundTaskService(self)
        self._tray_factory = tray_factory
        if tray_available is not None:
            self._tray_available = bool(tray_available)
        elif tray_factory is not None:
            self._tray_available = True
        else:
            self._tray_available = TrayController.is_tray_available()
        self.tray: TrayController | None = None
        self._hidden_to_tray = False
        self._exiting = False

        self._build_ui()
        self._build_shortcuts()

        self.theme_application.theme_changed.connect(self._on_theme_changed)

        start_page = "home"
        if config.startup.restore_last_page and config.startup.last_page in self.pages:
            start_page = config.startup.last_page
        self.navigate(start_page, focus=False)
        self._setup_tray()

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
                tray_available=self.tray_available,
            )
            window.settings_changed.connect(self._on_settings_changed)
            self._settings_window = window
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def _on_settings_changed(self) -> None:
        """Apply tray settings that changed in the Settings window."""
        self.refresh_tray()

    # -- System tray and background tasks (Version 1.0-G) -----------------

    @property
    def tray_available(self) -> bool:
        """``True`` when this system has a usable system tray."""
        return self._tray_available

    @property
    def hidden_to_tray(self) -> bool:
        """``True`` while the window is hidden in the system tray."""
        return self._hidden_to_tray

    @property
    def exiting(self) -> bool:
        """``True`` after an explicit exit started (prevents close loops)."""
        return self._exiting

    def _setup_tray(self) -> None:
        """Create and show the tray icon when it is enabled and available."""
        if self.tray is not None or not self._tray_available:
            return
        if not self.config_manager.config.tray.enabled:
            return
        self._create_tray()

    def _create_tray(self) -> TrayController:
        tray = TrayController(
            self,
            self.config_manager,
            self.task_service,
            paths=self.paths,
            factory=self._tray_factory,
            available=self._tray_available,
        )
        self.tray = tray
        if tray.available:
            tray.show()
        logger.info("System tray icon created (available=%s).", tray.available)
        return tray

    def refresh_tray(self) -> None:
        """Apply the saved tray preference at runtime."""
        config = self.config_manager.config
        if config.tray.enabled and self._tray_available:
            if self.tray is None:
                self._create_tray()
            elif self.tray.available:
                self.tray.show()
                self.tray.refresh_state()
            return
        if self.tray is not None:
            self.tray.dispose()
            self.tray = None
            logger.info("System tray icon removed.")
        if self._hidden_to_tray:
            self._hidden_to_tray = False
            self.show()
            self.raise_()
            self.activateWindow()

    def show_on_startup(self) -> bool:
        """Show the main window, or start hidden in the tray when configured.

        Returns ``True`` when the window is shown.  When starting minimized
        to the tray is requested but the system tray is not available, the
        window is shown normally and a warning is logged.
        """
        config = self.config_manager.config
        if config.startup.start_minimized_to_tray:
            if self.tray is not None and self.tray.available:
                self._hidden_to_tray = True
                logger.info("MediaHub started minimized to the system tray.")
                return False
            logger.warning(
                "Start minimized to the system tray was requested, but the system tray is not available. "
                "The main window is shown instead."
            )
        self.show()
        return True

    def open_main_window(self) -> None:
        """Restore the main window and bring it to the front."""
        self._hidden_to_tray = False
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def resume_previous_session(self) -> str:
        """Restore the saved navigation page and show the window.

        Only state that MediaHub actually saved is restored (the last page).
        No playback or reading progress is invented.  Returns the page id.
        """
        saved_page = self.config_manager.config.startup.last_page
        page_id = saved_page if saved_page in self.pages else "home"
        self.navigate(page_id, focus=False)
        self.open_main_window()
        logger.info("Previous session restored (page: %s).", page_id)
        return page_id

    def pause_background_tasks(self) -> int:
        """Pause all pausable tasks through the tray (when one exists)."""
        if self.tray is not None:
            return self.tray.pause_background_tasks()
        return self.task_service.pause_all()

    def resume_background_tasks(self) -> int:
        """Resume all paused tasks through the tray (when one exists)."""
        if self.tray is not None:
            return self.tray.resume_background_tasks()
        return self.task_service.resume_all()

    def exit_application(self) -> bool:
        """Shut MediaHub down completely, even when background work is active.

        When active tasks exist and the setting asks for confirmation, the
        user is asked first.  Returns ``True`` when the application exits.
        Safe to call more than once.
        """
        if self._exiting:
            return True
        config = self.config_manager.config
        if (
            self.task_service.has_active_work
            and config.tray.confirm_exit_with_active_tasks
            and not self._skip_exit_confirmation
        ):
            answer = QMessageBox.question(
                self,
                APP_NAME,
                "Background tasks are still active. Exit MediaHub and stop them?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        self._exiting = True
        self._hidden_to_tray = False
        self._save_last_page()
        self._shutdown_services()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()
        logger.info("MediaHub exit requested.")
        return True

    def _shutdown_services(self) -> None:
        """Save state, close child windows, stop tasks and remove the tray.

        Safe to call more than once.
        """
        self._save_last_page()
        if self._settings_window is not None and self._settings_window.isVisible():
            self._settings_window.close()
        self.task_service.shutdown()
        if self.tray is not None:
            self.tray.dispose()

    def _hide_to_tray(self, message: str) -> None:
        """Hide the window in the tray, save the state and notify the user."""
        self._save_last_page()
        self.hide()
        self._hidden_to_tray = True
        if self.tray is not None:
            self.tray.notify(APP_NAME, message)
        logger.info("Main window hidden in the system tray.")

    def _handle_minimized(self) -> None:
        """Hide in the tray on minimize when background work is active."""
        if self._hidden_to_tray or self._exiting or self._skip_exit_confirmation:
            return
        if self.tray is None or not self.tray.available:
            return
        if not self.config_manager.config.tray.minimize_to_tray:
            return
        if not self.task_service.has_active_work:
            return
        self._hide_to_tray(
            "MediaHub is still running in the system tray because background tasks are active."
        )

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

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and self.isMinimized():
            # Hide after the minimize operation finishes, so the window really
            # leaves the taskbar when it moves to the system tray.
            QTimer.singleShot(0, self._handle_minimized)


    def closeEvent(self, event) -> None:  # noqa: N802 - Qt method name
        # Explicit exit, tests and the explicit shutdown flag close normally.
        # This branch also prevents a close-event loop.
        if self._exiting or self._skip_exit_confirmation:
            self._shutdown_services()
            super().closeEvent(event)
            return

        config = self.config_manager.config
        active = self.task_service.has_active_work
        tray_usable = self.tray is not None and self.tray.available
        closing_to_tray = (
            active and tray_usable and config.tray.close_to_tray_when_active
        )

        # Choose the appropriate single confirmation for this close action.
        if active and not closing_to_tray and config.tray.confirm_exit_with_active_tasks:
            message = "Background tasks are still active. Exit MediaHub and stop them?"
        elif config.general.confirm_on_exit:
            message = "Do you want to close MediaHub?"
        else:
            message = None

        if message is not None:
            answer = QMessageBox.question(
                self,
                APP_NAME,
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        if closing_to_tray:
            event.ignore()
            self._hide_to_tray(
                "MediaHub is still running in the system tray because background tasks are active."
            )
            return

        self._shutdown_services()
        super().closeEvent(event)


__all__ = ["MainWindow", "PAGE_TITLES", "find_window_icon"]
