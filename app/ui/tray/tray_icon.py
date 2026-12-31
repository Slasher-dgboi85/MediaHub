"""System tray icon, context menu and notifications (Version 1.0-G).

:class:`TrayController` wraps one :class:`QSystemTrayIcon` and one
:class:`QMenu`.  It listens to the :class:`BackgroundTaskService` signals and
keeps the menu labels, the enabled states, the icon and the tooltip in sync
with the real task state.

The controller never shows the icon when the system tray is not available.
The main window checks :attr:`TrayController.available` and falls back to a
normal desktop window in that case.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from app import APP_NAME
from app.background import BackgroundTaskService
from app.core.config import ConfigManager
from app.core.paths import AppPaths
from app.ui.theme_application import build_tray_icon

logger = logging.getLogger(__name__)

_NOTIFICATION_TIMEOUT_MS = 5000


def tray_icon_factory(parent: QObject | None = None) -> QSystemTrayIcon:
    """Create the real Qt system tray icon object."""
    return QSystemTrayIcon(parent)


class TrayController(QObject):
    """Own the system tray icon, its menu and its notifications.

    Parameters
    ----------
    window:
        The :class:`~app.ui.main_window.MainWindow`.  The tray asks it to open
        the window, resume the session, open Settings and exit.
    config_manager:
        Loaded configuration manager (tray preferences come from here).
    task_service:
        The background task service whose state the tray shows.
    paths:
        Application paths, used to look for an icon file in ``assets/icons``.
    factory:
        Optional callable ``(parent) -> icon object``.  Tests pass a fake
        icon object to avoid a real operating system tray.
    available:
        ``True`` when the system tray can be used.  Defaults to
        ``QSystemTrayIcon.isSystemTrayAvailable()`` for the real icon.
    """

    def __init__(
        self,
        window: Any,
        config_manager: ConfigManager,
        task_service: BackgroundTaskService,
        *,
        paths: AppPaths | None = None,
        factory: Callable[[QObject | None], Any] | None = None,
        available: bool | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent if parent is not None else window)
        self._window = window
        self._config_manager = config_manager
        self._task_service = task_service
        self._paths = paths if paths is not None else config_manager.paths
        self._factory = factory
        self._available = (
            bool(available) if available is not None else (factory is not None or self.is_tray_available())
        )
        self._shown = False
        self._disposed = False
        self._active_icon_state: bool | None = None
        self._last_notification: tuple[str, str] | None = None

        self._menu = QMenu(window)
        self._menu.setObjectName("trayMenu")
        self._build_menu()

        if self._available:
            self._icon = (factory or tray_icon_factory)(self)
            self._icon.setContextMenu(self._menu)
            activated = getattr(self._icon, "activated", None)
            if activated is not None and hasattr(activated, "connect"):
                activated.connect(self._on_activated)
        else:
            self._icon = None

        self._connect_service()
        self.refresh_state()

    # -- Availability -----------------------------------------------------

    @staticmethod
    def is_tray_available() -> bool:
        """Return ``True`` when this system has a usable system tray."""
        try:
            return bool(QSystemTrayIcon.isSystemTrayAvailable())
        except Exception:  # noqa: BLE001 - an unavailable tray must never crash the app
            return False

    @property
    def available(self) -> bool:
        """``True`` when the tray icon exists and can be shown."""
        return self._available and self._icon is not None

    @property
    def is_showing(self) -> bool:
        """``True`` when the tray icon is currently visible."""
        return self.available and self._shown

    @property
    def disposed(self) -> bool:
        """``True`` after :meth:`dispose` was called."""
        return self._disposed

    @property
    def menu(self) -> QMenu:
        """The context menu."""
        return self._menu

    @property
    def tray_icon(self):
        """The underlying tray icon object, or ``None`` when unavailable."""
        return self._icon

    # -- Menu construction ------------------------------------------------

    def _build_menu(self) -> None:
        menu = self._menu
        self.open_action = menu.addAction("Open MediaHub")
        self.open_action.setObjectName("trayOpenAction")
        self.open_action.triggered.connect(self.open_main_window)

        self.resume_session_action = menu.addAction("Resume Previous Session")
        self.resume_session_action.setObjectName("trayResumeSessionAction")
        self.resume_session_action.triggered.connect(self.resume_previous_session)

        menu.addSeparator()

        self.status_action = menu.addAction("Background Task Status")
        self.status_action.setObjectName("trayStatusAction")
        self.status_action.setEnabled(False)

        self.pause_action = menu.addAction("Pause Background Tasks")
        self.pause_action.setObjectName("trayPauseTasksAction")
        self.pause_action.triggered.connect(self.pause_background_tasks)

        self.resume_tasks_action = menu.addAction("Resume Background Tasks")
        self.resume_tasks_action.setObjectName("trayResumeTasksAction")
        self.resume_tasks_action.triggered.connect(self.resume_background_tasks)

        menu.addSeparator()

        self.settings_action = menu.addAction("Settings")
        self.settings_action.setObjectName("traySettingsAction")
        self.settings_action.triggered.connect(self.open_settings)

        menu.addSeparator()

        self.exit_action = menu.addAction("Exit MediaHub")
        self.exit_action.setObjectName("trayExitAction")
        self.exit_action.triggered.connect(self.exit_application)

    # -- Service connection -----------------------------------------------

    def _connect_service(self) -> None:
        service = self._task_service
        if service is None:
            return
        for signal_name, slot_name in (
            ("task_completed", "_on_task_completed"),
            ("task_failed", "_on_task_failed"),
            ("tasks_changed", "refresh_state"),
            ("status_changed", "_on_status_changed"),
        ):
            signal = getattr(service, signal_name, None)
            if signal is not None:
                signal.connect(getattr(self, slot_name))

    def _disconnect_service(self) -> None:
        service = self._task_service
        if service is None:
            return
        for signal_name, slot_name in (
            ("task_completed", "_on_task_completed"),
            ("task_failed", "_on_task_failed"),
            ("tasks_changed", "refresh_state"),
            ("status_changed", "_on_status_changed"),
        ):
            signal = getattr(service, signal_name, None)
            if signal is not None:
                try:
                    signal.disconnect(getattr(self, slot_name))
                except (RuntimeError, TypeError):
                    pass

    # -- Status -----------------------------------------------------------

    def refresh_state(self, *_args: Any) -> None:
        """Update menu labels, enabled states, tooltip and icon from the service."""
        if self._disposed:
            return
        service = self._task_service
        status = service.status_text() if service is not None else "No background tasks running."
        active = bool(service is not None and service.has_active_work)
        can_pause = bool(service is not None and service.can_pause)
        can_resume = bool(service is not None and service.can_resume)

        self.status_action.setText(f"Background Task Status: {status}")
        self.status_action.setToolTip(status)
        self.pause_action.setEnabled(can_pause)
        self.resume_tasks_action.setEnabled(can_resume)

        if not self.available:
            return
        self._icon.setToolTip(f"{APP_NAME} - {status}")
        if self._active_icon_state != active:
            self._active_icon_state = active
            self._icon.setIcon(build_tray_icon(active=active, paths=self._paths))

    def _on_status_changed(self, _status: str) -> None:
        self.refresh_state()

    def _on_task_completed(self, _task_id: str, name: str) -> None:
        self.refresh_state()
        self.notify("Background task completed", f"{name} has finished.")

    def _on_task_failed(self, _task_id: str, message: str) -> None:
        self.refresh_state()
        self.notify("Background task failed", message or "A background task failed.")

    # -- Showing and hiding -----------------------------------------------

    def show(self) -> bool:
        """Show the tray icon.  Returns ``False`` when the tray is unavailable."""
        if not self.available or self._disposed:
            return False
        self.refresh_state()
        self._icon.show()
        self._shown = True
        return True

    def hide(self) -> None:
        """Hide the tray icon without removing the controller."""
        if self._icon is not None:
            self._icon.hide()
        self._shown = False

    # -- Notifications ----------------------------------------------------

    @property
    def last_notification(self) -> tuple[str, str] | None:
        """The last notification that was sent, or ``None``."""
        return self._last_notification

    def notify(self, title: str, message: str) -> bool:
        """Show a tray notification when notifications are enabled.

        Returns ``True`` when a message was sent.  The same title and message
        twice in a row is not repeated, and nothing is sent when the tray or
        system notifications are unavailable.
        """
        if self._disposed or not self.available:
            return False
        if not self._config_manager.config.tray.show_notifications:
            return False
        key = (title, message)
        if key == self._last_notification:
            return False
        supports = getattr(self._icon, "supportsMessages", None)
        if callable(supports):
            try:
                if not supports():
                    return False
            except Exception:  # noqa: BLE001 - notification support must never crash
                return False
        self._last_notification = key
        try:
            self._icon.showMessage(
                title,
                message,
                QSystemTrayIcon.MessageIcon.Information,
                _NOTIFICATION_TIMEOUT_MS,
            )
        except Exception:  # noqa: BLE001 - a failed notification must never crash
            logger.warning("Could not show the tray notification: %s", title, exc_info=True)
            return False
        return True

    # -- Menu actions -----------------------------------------------------

    def open_main_window(self, *_args: Any) -> None:
        """Show, restore and focus the main window."""
        self._window.open_main_window()

    def resume_previous_session(self, *_args: Any) -> None:
        """Restore the saved session in the main window."""
        self._window.resume_previous_session()

    def open_settings(self, *_args: Any) -> None:
        """Open the existing Settings window (never a second copy)."""
        self._window.open_settings()

    def pause_background_tasks(self, *_args: Any) -> int:
        """Pause all pausable tasks and report the result."""
        count = self._task_service.pause_all()
        self.refresh_state()
        if count:
            label = "task" if count == 1 else "tasks"
            self.notify("Background tasks paused", f"Paused {count} background {label}.")
        return count

    def resume_background_tasks(self, *_args: Any) -> int:
        """Resume all paused tasks and report the result."""
        count = self._task_service.resume_all()
        self.refresh_state()
        if count:
            label = "task" if count == 1 else "tasks"
            self.notify("Background tasks resumed", f"Resumed {count} background {label}.")
        return count

    def exit_application(self, *_args: Any) -> None:
        """Ask the main window to shut down the whole application."""
        self._window.exit_application()

    def _on_activated(self, reason: Any) -> None:
        """Open the window on a single or double click of the tray icon."""
        name = getattr(reason, "name", str(reason))
        if "DoubleClick" in name or name.endswith("Trigger") or "Trigger" in name:
            self.open_main_window()

    # -- Shutdown ---------------------------------------------------------

    def dispose(self) -> None:
        """Remove the tray icon and disconnect from the task service.

        Safe to call more than once.
        """
        if self._disposed:
            return
        self._disposed = True
        self._disconnect_service()
        icon = self._icon
        self._shown = False
        if icon is not None:
            try:
                icon.hide()
                icon.setContextMenu(None)
            except Exception:  # noqa: BLE001 - shutdown must continue
                logger.debug("Could not hide the tray icon cleanly.", exc_info=True)
        self._menu.hide()


__all__ = ["TrayController", "tray_icon_factory"]
