"""Tests of the system tray, close/minimize behaviour and settings (Version 1.0-G)."""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QMessageBox, QSystemTrayIcon

from app import APP_NAME
from app.background import BackgroundTaskService, TaskStatus
from app.core.config import AppConfig, ConfigManager
from app.ui import MainWindow, TrayController
from app.ui.settings import SettingsWindow
from app.ui.tray.tray_icon import TrayController as TrayControllerClass
from app.ui.theme_application import build_app_icon_pixmap, build_tray_icon


class FakeTrayIcon(QObject):
    """Stand-in for QSystemTrayIcon.  No operating system tray is needed."""

    activated = Signal(object)
    messageClicked = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.icon = None
        self.icon_history: list[Any] = []
        self.tooltip = ""
        self.menu = None
        self.context_menu_history: list[Any] = []
        self.visible = False
        self.messages: list[tuple[str, str]] = []
        self.messages_supported = True
        self.tooltip_history: list[str] = []

    def setIcon(self, icon: Any) -> None:
        self.icon = icon
        self.icon_history.append(icon)

    def setToolTip(self, text: str) -> None:
        self.tooltip = text
        self.tooltip_history.append(text)

    def setContextMenu(self, menu: Any) -> None:
        self.menu = menu
        self.context_menu_history.append(menu)

    def show(self) -> None:
        self.visible = True

    def hide(self) -> None:
        self.visible = False

    def isVisible(self) -> bool:
        return self.visible

    def supportsMessages(self) -> bool:
        return self.messages_supported

    def showMessage(self, title: str, message: str, *_args: Any) -> None:
        self.messages.append((title, message))


@pytest.fixture
def tray_env(ui_runtime: SimpleNamespace, dispose_window: Any) -> Iterator[SimpleNamespace]:
    """Main window with a fake system tray and its own background task service."""
    created: list[FakeTrayIcon] = []

    def factory(parent: QObject | None = None) -> FakeTrayIcon:
        icon = FakeTrayIcon(parent)
        created.append(icon)
        return icon

    service = BackgroundTaskService(ui_runtime.qapp)
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
        task_service=service,
        tray_factory=factory,
    )
    window.show()
    ui_runtime.qapp.processEvents()
    env = SimpleNamespace(
        qapp=ui_runtime.qapp,
        runtime=ui_runtime,
        window=window,
        service=service,
        tray=window.tray,
        icons=created,
        icon=created[0],
    )
    yield env
    service.shutdown()
    dispose_window(window)


def _question(monkeypatch: pytest.MonkeyPatch, answer: Any) -> list[tuple[Any, ...]]:
    calls: list[tuple[Any, ...]] = []

    def _ask(*args: Any, **kwargs: Any) -> Any:
        calls.append(args)
        return answer

    monkeypatch.setattr(QMessageBox, "question", _ask)
    return calls


def _no_dialog(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fail(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No confirmation dialog was expected.")

    monkeypatch.setattr(QMessageBox, "question", _fail)


# -- Icon and availability ------------------------------------------------------


def test_programmatic_icon_is_generated_without_an_asset_file(ui_runtime: SimpleNamespace) -> None:
    pixmap = build_app_icon_pixmap(32)
    assert pixmap.isNull() is False
    assert pixmap.width() == 32 and pixmap.height() == 32
    icon = build_tray_icon(paths=ui_runtime.paths)
    assert icon.isNull() is False
    active_icon = build_tray_icon(active=True, paths=ui_runtime.paths)
    assert active_icon.isNull() is False


def test_tray_unavailable_fallback_keeps_the_desktop_app_usable(
    ui_runtime: SimpleNamespace, dispose_window: Any
) -> None:
    service = BackgroundTaskService(ui_runtime.qapp)
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
        task_service=service,
        tray_available=False,
    )
    window.show()
    try:
        assert window.tray is None
        assert window.tray_available is False
        assert window.isVisible() is True
        assert window.current_page_id == "home"
        window.navigate("anime", focus=False)
        assert window.current_page_id == "anime"
        # Start minimized to tray falls back to a normal visible window.
        config = ui_runtime.manager.config
        ui_runtime.manager.save(replace(config, startup=replace(config.startup, start_minimized_to_tray=True)))
        assert window.show_on_startup() is True
        assert window.isVisible() is True
    finally:
        service.shutdown()
        dispose_window(window)


def test_tray_controller_factory_reports_real_availability() -> None:
    assert TrayController.is_tray_available() == QSystemTrayIcon.isSystemTrayAvailable()
    # Offscreen test platforms have no tray.  If a tray exists, the check is True.
    assert isinstance(TrayController.is_tray_available(), bool)


# -- Tray icon and menu ---------------------------------------------------------


def test_tray_icon_initialization(tray_env: SimpleNamespace) -> None:
    tray = tray_env.tray
    icon = tray_env.icon
    assert isinstance(tray, TrayControllerClass)
    assert tray.available is True
    assert tray.is_showing is True
    assert icon.visible is True
    assert icon.icon is not None and icon.icon.isNull() is False
    assert APP_NAME in icon.tooltip
    assert "No background tasks running." in icon.tooltip
    assert icon.menu is tray.menu
    assert tray.menu.objectName() == "trayMenu"


def test_tray_menu_entries_and_separators(tray_env: SimpleNamespace) -> None:
    actions = tray_env.tray.menu.actions()
    texts = [action.text() for action in actions if not action.isSeparator()]
    assert texts[0] == "Open MediaHub"
    assert texts[1] == "Resume Previous Session"
    assert texts[2] == "Background Task Status: No background tasks running."
    assert texts[3] == "Pause Background Tasks"
    assert texts[4] == "Resume Background Tasks"
    assert texts[5] == "Settings"
    assert texts[6] == "Exit MediaHub"
    separators = [action for action in actions if action.isSeparator()]
    assert len(separators) == 3
    # Separators are placed after Resume Previous Session, Resume Background Tasks and Settings.
    layout = ["sep" if action.isSeparator() else action.text() for action in actions]
    assert layout == [
        "Open MediaHub",
        "Resume Previous Session",
        "sep",
        "Background Task Status: No background tasks running.",
        "Pause Background Tasks",
        "Resume Background Tasks",
        "sep",
        "Settings",
        "sep",
        "Exit MediaHub",
    ]


def test_initial_action_enabled_states(tray_env: SimpleNamespace) -> None:
    tray = tray_env.tray
    assert tray.open_action.isEnabled() is True
    assert tray.resume_session_action.isEnabled() is True
    assert tray.status_action.isEnabled() is False
    assert tray.pause_action.isEnabled() is False
    assert tray.resume_tasks_action.isEnabled() is False
    assert tray.settings_action.isEnabled() is True
    assert tray.exit_action.isEnabled() is True


def test_open_mediahub_action_restores_the_window_and_page(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    window.navigate("manga", focus=False)
    window.hide()
    assert window.isVisible() is False

    tray_env.tray.open_action.trigger()
    tray_env.qapp.processEvents()

    assert window.isVisible() is True
    assert window.current_page_id == "manga"


def test_single_and_double_click_activate_the_window(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    icon = tray_env.icon
    reasons = QSystemTrayIcon.ActivationReason

    window.hide()
    icon.activated.emit(reasons.Trigger)
    tray_env.qapp.processEvents()
    assert window.isVisible() is True

    window.hide()
    icon.activated.emit(reasons.DoubleClick)
    tray_env.qapp.processEvents()
    assert window.isVisible() is True

    window.hide()
    icon.activated.emit(reasons.Context)
    tray_env.qapp.processEvents()
    assert window.isVisible() is False

    window.show()
    tray_env.qapp.processEvents()


def test_resume_previous_session_restores_the_saved_page(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    config = tray_env.runtime.manager.config
    tray_env.runtime.manager.save(
        replace(config, startup=replace(config.startup, last_page="novels", restore_last_page=True))
    )
    window.navigate("home", focus=False)
    window.hide()

    tray_env.tray.resume_session_action.trigger()
    tray_env.qapp.processEvents()

    assert window.isVisible() is True
    assert window.current_page_id == "novels"
    assert window.windowTitle() == "MediaHub - Novels"


def test_resume_previous_session_uses_home_when_no_page_is_saved(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    config = tray_env.runtime.manager.config
    tray_env.runtime.manager.save(
        replace(config, startup=replace(config.startup, last_page="missing", restore_last_page=True))
    )
    window.navigate("anime", focus=False)
    assert window.resume_previous_session() == "home"
    assert window.current_page_id == "home"
    assert window.isVisible() is True


# -- Background status in the tray ----------------------------------------------


def test_tray_status_follows_real_task_state(tray_env: SimpleNamespace) -> None:
    tray = tray_env.tray
    service = tray_env.service
    icon = tray_env.icon

    service.register_task("job", "Download", pausable=True)
    tray_env.qapp.processEvents()
    assert tray.status_action.text() == "Background Task Status: 1 background task running."
    assert tray.pause_action.isEnabled() is True
    assert tray.resume_tasks_action.isEnabled() is False
    assert "1 background task running." in icon.tooltip
    assert len(icon.icon_history) >= 2  # active icon variant

    service.pause_task("job")
    tray_env.qapp.processEvents()
    assert tray.status_action.text() == "Background Task Status: Background tasks paused."
    assert tray.pause_action.isEnabled() is False
    assert tray.resume_tasks_action.isEnabled() is True

    service.resume_task("job")
    service.complete_task("job")
    tray_env.qapp.processEvents()
    assert tray.status_action.text() == "Background Task Status: Last background task completed."
    assert tray.pause_action.isEnabled() is False
    assert tray.resume_tasks_action.isEnabled() is False
    assert "Last background task completed." in icon.tooltip


def test_tray_status_shows_failed_task(tray_env: SimpleNamespace) -> None:
    tray = tray_env.tray
    service = tray_env.service
    service.register_task("job", "Download")
    service.fail_task("job", "Network error")
    tray_env.qapp.processEvents()
    assert tray.status_action.text() == "Background Task Status: Background task failed: Download."
    assert tray.pause_action.isEnabled() is False
    assert tray.resume_tasks_action.isEnabled() is False


def test_pause_and_resume_menu_actions(tray_env: SimpleNamespace) -> None:
    tray = tray_env.tray
    service = tray_env.service
    icon = tray_env.icon
    service.register_task("job", "Download", pausable=True)
    tray_env.qapp.processEvents()

    tray.pause_action.trigger()
    tray_env.qapp.processEvents()
    assert service.get_task("job").status == TaskStatus.PAUSED
    assert tray.pause_action.isEnabled() is False
    assert tray.resume_tasks_action.isEnabled() is True
    assert ("Background tasks paused", "Paused 1 background task.") in icon.messages

    tray.resume_tasks_action.trigger()
    tray_env.qapp.processEvents()
    assert service.get_task("job").status == TaskStatus.RUNNING
    assert tray.pause_action.isEnabled() is True
    assert tray.resume_tasks_action.isEnabled() is False
    assert ("Background tasks resumed", "Resumed 1 background task.") in icon.messages


def test_tray_updates_from_a_worker_thread_signal(tray_env: SimpleNamespace) -> None:
    tray = tray_env.tray
    service = tray_env.service
    errors: list[BaseException] = []

    def _worker() -> None:
        try:
            service.register_task("job", "Worker task")
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    thread = threading.Thread(target=_worker)
    thread.start()
    thread.join(timeout=10)
    assert errors == []
    for _ in range(5):
        tray_env.qapp.processEvents()
    assert tray.status_action.text() == "Background Task Status: 1 background task running."
    assert tray.pause_action.isEnabled() is False  # task is not pausable


# -- Settings action ------------------------------------------------------------


def test_settings_action_opens_the_existing_settings_window(tray_env: SimpleNamespace) -> None:
    tray = tray_env.tray
    window = tray_env.window
    assert window.settings_window is None

    tray.settings_action.trigger()
    tray_env.qapp.processEvents()
    first = window.settings_window
    assert isinstance(first, SettingsWindow)
    assert first.isVisible() is True

    tray.settings_action.trigger()
    tray_env.qapp.processEvents()
    settings_windows = [
        widget for widget in tray_env.qapp.topLevelWidgets() if isinstance(widget, SettingsWindow)
    ]
    assert len(settings_windows) == 1
    assert window.settings_window is first


# -- Notifications ----------------------------------------------------------------


def test_task_completion_and_failure_notifications(tray_env: SimpleNamespace) -> None:
    service = tray_env.service
    icon = tray_env.icon
    service.register_task("job", "Download")
    service.complete_task("job")
    tray_env.qapp.processEvents()
    assert ("Background task completed", "Download has finished.") in icon.messages

    service.register_task("job-2", "Convert")
    service.fail_task("job-2", "Disk full")
    tray_env.qapp.processEvents()
    assert ("Background task failed", "Disk full") in icon.messages


def test_notifications_are_not_repeated_and_can_be_disabled(tray_env: SimpleNamespace) -> None:
    service = tray_env.service
    icon = tray_env.icon
    tray = tray_env.tray

    assert tray.notify("Title", "Same message") is True
    assert tray.notify("Title", "Same message") is False
    assert tray.notify("Title", "Other message") is True
    assert ("Title", "Same message") in icon.messages
    assert len(icon.messages) == 2

    config = tray_env.runtime.manager.config
    tray_env.runtime.manager.save(replace(config, tray=replace(config.tray, show_notifications=False)))
    assert tray.notify("Title", "Disabled message") is False
    assert ("Title", "Disabled message") not in icon.messages


def test_notifications_are_not_sent_when_the_system_does_not_support_them(
    tray_env: SimpleNamespace,
) -> None:
    icon = tray_env.icon
    icon.messages_supported = False
    assert tray_env.tray.notify("Title", "Message") is False
    assert icon.messages == []


def test_notifications_are_not_sent_without_a_tray(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    service = BackgroundTaskService(ui_runtime.qapp)
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
        task_service=service,
        tray_available=False,
    )
    window.show()
    try:
        assert window.tray is None
        # Completing a task without a tray must not crash or pretend to notify.
        service.register_task("job", "Job")
        service.complete_task("job")
        ui_runtime.qapp.processEvents()
        assert window.tray is None
    finally:
        service.shutdown()
        dispose_window(window)


# -- Close behaviour ----------------------------------------------------------------


def test_close_with_no_active_tasks_shuts_down_normally(tray_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    _no_dialog(monkeypatch)
    window = tray_env.window
    icon = tray_env.icon
    window.navigate("movie", focus=False)

    window.close()
    tray_env.qapp.processEvents()

    assert window.isVisible() is False
    assert window.hidden_to_tray is False
    assert icon.visible is False  # tray icon removed
    assert tray_env.tray.disposed is True
    saved = json.loads(tray_env.runtime.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["startup"]["last_page"] == "movie"


def test_close_with_active_tasks_hides_to_tray(tray_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    _no_dialog(monkeypatch)
    window = tray_env.window
    icon = tray_env.icon
    service = tray_env.service
    service.register_task("job", "Download", pausable=True)
    window.navigate("anime", focus=False)

    print("General confirmation:", window.config_manager.config.general.confirm_on_exit)
    print("Active-task confirmation:", window.config_manager.config.tray.confirm_exit_with_active_tasks)

    window.close()
    tray_env.qapp.processEvents()

    assert window.isVisible() is False
    assert window.hidden_to_tray is True
    assert window.exiting is False
    assert service.has_active_work is True
    assert icon.visible is True
    assert icon.messages[-1] == (
        APP_NAME,
        "MediaHub is still running in the system tray because background tasks are active.",
    )
    saved = json.loads(tray_env.runtime.manager.settings_file.read_text(encoding="utf-8"))
    assert saved["startup"]["last_page"] == "anime"

    # The tray icon brings the window back.
    tray_env.tray.open_action.trigger()
    tray_env.qapp.processEvents()
    assert window.isVisible() is True
    assert window.hidden_to_tray is False


def test_close_with_active_tasks_but_close_to_tray_disabled_asks_to_exit(
    tray_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = tray_env.window
    service = tray_env.service
    config = tray_env.runtime.manager.config
    tray_env.runtime.manager.save(
        replace(config, tray=replace(config.tray, close_to_tray_when_active=False))
    )
    service.register_task("job", "Download")

    calls = _question(monkeypatch, QMessageBox.StandardButton.No)
    window.close()
    tray_env.qapp.processEvents()
    assert len(calls) == 1
    assert "Background tasks are still active" in calls[0][2]
    assert window.isVisible() is True
    assert service.has_active_work is True

    calls = _question(monkeypatch, QMessageBox.StandardButton.Yes)
    window.close()
    tray_env.qapp.processEvents()
    assert window.isVisible() is False
    assert service.has_active_work is False
    assert tray_env.tray.disposed is True



def test_active_task_close_uses_only_one_confirmation_when_both_settings_enabled(
    tray_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = tray_env.window
    service = tray_env.service
    config = tray_env.runtime.manager.config

    tray_env.runtime.manager.save(
        replace(
            config,
            general=replace(config.general, confirm_on_exit=True),
            tray=replace(config.tray, close_to_tray_when_active=False),
        )
    )
    service.register_task("job", "Download")

    calls = _question(monkeypatch, QMessageBox.StandardButton.No)
    window.close()
    tray_env.qapp.processEvents()

    assert len(calls) == 1
    assert "Background tasks are still active" in calls[0][2]
    assert window.isVisible() is True
    assert service.has_active_work is True

    calls = _question(monkeypatch, QMessageBox.StandardButton.Yes)
    window.close()
    tray_env.qapp.processEvents()

    assert len(calls) == 1
    assert "Background tasks are still active" in calls[0][2]
    assert window.isVisible() is False
    assert service.has_active_work is False



def test_close_with_active_tasks_without_tray_confirms_exit(
    ui_runtime: SimpleNamespace, dispose_window: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    service = BackgroundTaskService(ui_runtime.qapp)
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
        task_service=service,
        tray_available=False,
    )
    window.show()
    try:
        service.register_task("job", "Download")

        calls = _question(monkeypatch, QMessageBox.StandardButton.No)
        window.close()
        ui_runtime.qapp.processEvents()
        assert len(calls) == 1
        assert window.isVisible() is True
        assert service.has_active_work is True

        _question(monkeypatch, QMessageBox.StandardButton.Yes)
        window.close()
        ui_runtime.qapp.processEvents()
        assert window.isVisible() is False
        assert service.has_active_work is False
    finally:
        service.shutdown()
        dispose_window(window)


def test_close_with_active_tasks_skips_confirmation_when_setting_is_off(
    ui_runtime: SimpleNamespace, dispose_window: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_dialog(monkeypatch)
    config = ui_runtime.manager.config
    ui_runtime.manager.save(
        replace(config, tray=replace(config.tray, confirm_exit_with_active_tasks=False))
    )
    service = BackgroundTaskService(ui_runtime.qapp)
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
        task_service=service,
        tray_available=False,
    )
    window.show()
    service.register_task("job", "Download")
    window.close()
    ui_runtime.qapp.processEvents()
    assert window.isVisible() is False
    assert service.has_active_work is False
    dispose_window(window)


# -- Minimize behaviour -----------------------------------------------------------


def test_minimize_without_active_tasks_stays_a_normal_minimized_window(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    window.showMinimized()
    tray_env.qapp.processEvents()
    assert window.isMinimized() is True
    assert window.hidden_to_tray is False
    assert window.isVisible() is True


def test_minimize_with_active_tasks_hides_to_tray(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    icon = tray_env.icon
    tray_env.service.register_task("job", "Download", pausable=True)

    window.showMinimized()
    tray_env.qapp.processEvents()

    assert window.isMinimized() is True
    assert window.hidden_to_tray is True
    assert window.isVisible() is False
    assert icon.messages[-1] == (
        APP_NAME,
        "MediaHub is still running in the system tray because background tasks are active.",
    )


def test_minimize_with_active_tasks_can_be_disabled(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    config = tray_env.runtime.manager.config
    tray_env.runtime.manager.save(replace(config, tray=replace(config.tray, minimize_to_tray=False)))
    tray_env.service.register_task("job", "Download")

    window.showMinimized()
    tray_env.qapp.processEvents()

    assert window.isMinimized() is True
    assert window.hidden_to_tray is False
    assert window.isVisible() is True


# -- Explicit exit ------------------------------------------------------------------


def test_explicit_exit_shuts_down_even_with_active_tasks(
    tray_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = tray_env.window
    icon = tray_env.icon
    service = tray_env.service
    settings_window = window.open_settings()
    tray_env.qapp.processEvents()
    service.register_task("job", "Download", pausable=True)

    calls = _question(monkeypatch, QMessageBox.StandardButton.Yes)
    tray_env.tray.exit_action.trigger()
    tray_env.qapp.processEvents()

    assert len(calls) == 1
    assert "Background tasks are still active" in calls[0][2]
    assert window.exiting is True
    assert window.isVisible() is False
    assert window.hidden_to_tray is False
    assert service.is_shut_down is True
    assert service.has_active_work is False
    assert tray_env.tray.disposed is True
    assert icon.visible is False
    assert settings_window.isVisible() is False


def test_explicit_exit_can_be_cancelled_with_active_tasks(
    tray_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    window = tray_env.window
    service = tray_env.service
    service.register_task("job", "Download")

    calls = _question(monkeypatch, QMessageBox.StandardButton.No)
    result = window.exit_application()
    tray_env.qapp.processEvents()

    assert result is False
    assert len(calls) == 1
    assert window.exiting is False
    assert window.isVisible() is True
    assert service.has_active_work is True
    assert tray_env.tray.disposed is False


def test_explicit_exit_without_active_tasks_does_not_ask(
    tray_env: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    _no_dialog(monkeypatch)
    window = tray_env.window
    assert window.exit_application() is True
    tray_env.qapp.processEvents()
    assert window.isVisible() is False
    assert tray_env.tray.disposed is True
    assert tray_env.service.is_shut_down is True


def test_shutdown_is_idempotent(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    window._skip_exit_confirmation = True
    assert window.exit_application() is True
    assert window.exit_application() is True
    window.close()
    tray_env.qapp.processEvents()
    assert tray_env.tray.disposed is True
    assert tray_env.service.is_shut_down is True


# -- Tray preference off and start minimized ------------------------------------------


def test_disabled_tray_preference_creates_no_tray(
    ui_runtime: SimpleNamespace, dispose_window: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = ui_runtime.manager.config
    ui_runtime.manager.save(replace(config, tray=replace(config.tray, enabled=False)))
    service = BackgroundTaskService(ui_runtime.qapp)
    window = MainWindow(
        ui_runtime.themes,
        ui_runtime.manager,
        theme_application=ui_runtime.theme_application,
        paths=ui_runtime.paths,
        task_service=service,
        tray_factory=lambda parent=None: FakeTrayIcon(parent),
        tray_available=True,
    )
    window.show()
    try:
        assert window.tray is None
        # Closing with active tasks falls back to confirmation, no tray is used.
        service.register_task("job", "Download")
        calls = _question(monkeypatch, QMessageBox.StandardButton.No)
        window.close()
        ui_runtime.qapp.processEvents()
        assert len(calls) == 1
        assert window.isVisible() is True
    finally:
        service.shutdown()
        dispose_window(window)


def test_start_minimized_to_tray_starts_hidden(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    config = tray_env.runtime.manager.config
    tray_env.runtime.manager.save(
        replace(config, startup=replace(config.startup, start_minimized_to_tray=True))
    )
    service = BackgroundTaskService(tray_env.qapp)
    created: list[FakeTrayIcon] = []

    def factory(parent: QObject | None = None) -> FakeTrayIcon:
        icon = FakeTrayIcon(parent)
        created.append(icon)
        return icon

    hidden_window = MainWindow(
        tray_env.runtime.themes,
        tray_env.runtime.manager,
        theme_application=tray_env.runtime.theme_application,
        paths=tray_env.runtime.paths,
        task_service=service,
        tray_factory=factory,
    )
    try:
        assert hidden_window.show_on_startup() is False
        assert hidden_window.isVisible() is False
        assert hidden_window.hidden_to_tray is True
        assert hidden_window.tray is not None
        assert created[0].visible is True
        hidden_window.open_main_window()
        tray_env.qapp.processEvents()
        assert hidden_window.isVisible() is True
        assert hidden_window.hidden_to_tray is False
    finally:
        service.shutdown()
        hidden_window._skip_exit_confirmation = True
        hidden_window._shutdown_services()
        hidden_window.close()
        hidden_window.deleteLater()
        tray_env.qapp.processEvents()


# -- Settings integration --------------------------------------------------------------


def test_general_page_has_tray_controls_with_tray_available(
    ui_runtime: SimpleNamespace, dispose_window: Any
) -> None:
    window = SettingsWindow(
        ui_runtime.manager,
        ui_runtime.themes,
        ui_runtime.theme_application,
        ui_runtime.paths,
        tray_available=True,
    )
    try:
        page = window.select_section("general")
        assert page.start_minimized_check.isEnabled() is True
        assert page.start_minimized_check.isChecked() is False
        assert page.tray_enabled_check.isChecked() is True
        assert page.tray_minimize_check.isChecked() is True
        assert page.tray_close_check.isChecked() is True
        assert page.confirm_exit_with_tasks_check.isChecked() is True
        assert page.tray_notifications_check.isChecked() is True
        assert "available" in page.tray_status_label.text()
        assert "not available" not in page.tray_status_label.text().lower()
    finally:
        dispose_window(window)


def test_general_page_reports_when_tray_is_unavailable(ui_runtime: SimpleNamespace, dispose_window: Any) -> None:
    window = SettingsWindow(
        ui_runtime.manager,
        ui_runtime.themes,
        ui_runtime.theme_application,
        ui_runtime.paths,
        tray_available=False,
    )
    try:
        page = window.select_section("general")
        assert page.start_minimized_check.isEnabled() is False
        assert "not available" in page.tray_status_label.text().lower()
        assert "normal desktop window" in page.tray_status_label.text().lower()
    finally:
        dispose_window(window)


def test_tray_preferences_persist_through_config_manager(
    ui_runtime: SimpleNamespace, dispose_window: Any
) -> None:
    window = SettingsWindow(
        ui_runtime.manager,
        ui_runtime.themes,
        ui_runtime.theme_application,
        ui_runtime.paths,
        tray_available=True,
    )
    try:
        page = window.select_section("general")
        page.start_minimized_check.setChecked(True)
        page.tray_enabled_check.setChecked(False)
        page.tray_minimize_check.setChecked(False)
        page.tray_close_check.setChecked(False)
        page.confirm_exit_with_tasks_check.setChecked(False)
        page.tray_notifications_check.setChecked(False)
        ui_runtime.qapp.processEvents()

        assert page.message_label.text() == "Settings saved."
        saved = json.loads(ui_runtime.manager.settings_file.read_text(encoding="utf-8"))
        assert saved["startup"]["start_minimized_to_tray"] is True
        assert saved["tray"] == {
            "enabled": False,
            "minimize_to_tray": False,
            "close_to_tray_when_active": False,
            "show_notifications": False,
            "confirm_exit_with_active_tasks": False,
        }
        assert saved["startup"]["launch_at_login"] is False  # never enabled automatically

        restarted_manager = ConfigManager(ui_runtime.paths)
        restarted_manager.load()
        assert restarted_manager.config.startup.start_minimized_to_tray is True
        assert restarted_manager.config.tray.enabled is False
        assert restarted_manager.config.tray.confirm_exit_with_active_tasks is False
    finally:
        dispose_window(window)


def test_old_settings_file_without_new_tray_option_stays_compatible(user_paths: Any, app_root: Any) -> None:
    data = AppConfig.defaults().to_dict()
    del data["tray"]["confirm_exit_with_active_tasks"]
    user_paths.settings_file.parent.mkdir(parents=True, exist_ok=True)
    user_paths.settings_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    manager = ConfigManager(user_paths)
    config = manager.load()
    assert config.tray.confirm_exit_with_active_tasks is True
    assert manager.warnings == []


def test_changing_tray_setting_applies_at_runtime(tray_env: SimpleNamespace) -> None:
    window = tray_env.window
    settings_window = window.open_settings()
    tray_env.qapp.processEvents()
    page = settings_window.select_section("general")

    page.tray_enabled_check.setChecked(False)
    tray_env.qapp.processEvents()
    assert window.tray is None
    assert tray_env.icon.visible is False
    assert tray_env.tray.disposed is True

    page.tray_enabled_check.setChecked(True)
    tray_env.qapp.processEvents()
    assert window.tray is not None
    assert window.tray.available is True
    assert len(tray_env.icons) == 2
    assert tray_env.icons[1].visible is True
    assert tray_env.icons[1].menu is window.tray.menu
