"""Tests of the MediaHub startup and shutdown behaviour (Version 1.0-E)."""

from __future__ import annotations

import builtins
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMainWindow

import main

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _restore_logging(restore_root_logging: None) -> Iterator[None]:
    """main() configures the root logger; undo that after each test."""
    yield


class _TrackingDatabase:
    """Database stand-in that records close() and reports schema version 1."""

    instances: list["_TrackingDatabase"] = []

    def __init__(self, database_file: object) -> None:
        self.database_file = database_file
        self.schema_version = 1
        self.initialized = False
        self.closed = False
        _TrackingDatabase.instances.append(self)

    def initialize(self) -> int:
        self.initialized = True
        return 1

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def tracking_database(monkeypatch: pytest.MonkeyPatch) -> type[_TrackingDatabase]:
    _TrackingDatabase.instances = []
    monkeypatch.setattr(main, "Database", _TrackingDatabase)
    return _TrackingDatabase


def _delete_top_level_windows(qapp: Any) -> None:
    """Delete windows left by a startup test so later tests start clean."""
    from PySide6.QtCore import QCoreApplication, QEvent

    for widget in qapp.topLevelWidgets():
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    qapp.processEvents()


def _block_pyside6(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def _import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "PySide6" or name.startswith("PySide6.") or name == "shiboken6" or name.startswith("shiboken6."):
            raise ImportError("No module named 'PySide6'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _import)


def test_version_option_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main.main(["--version"]) == main.EXIT_OK
    output = capsys.readouterr().out
    assert "MediaHub" in output
    assert "1.0.0a1" in output


def test_check_works_in_a_process_without_pyside6_or_display(tmp_path: Path) -> None:
    script = (
        "import builtins, sys\n"
        "real_import = builtins.__import__\n"
        "def blocked(name, *args, **kwargs):\n"
        "    if name == 'PySide6' or name.startswith('PySide6.') or name == 'shiboken6' or name.startswith('shiboken6.'):\n"
        "        raise ImportError('No module named PySide6')\n"
        "    return real_import(name, *args, **kwargs)\n"
        "builtins.__import__ = blocked\n"
        "import main\n"
        "code = main.main(['--check'])\n"
        "assert 'PySide6' not in sys.modules, 'PySide6 was imported'\n"
        "assert 'shiboken6' not in sys.modules, 'shiboken6 was imported'\n"
        "sys.exit(code)\n"
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM", "MEDIAHUB_HOME"}
    }
    env["MEDIAHUB_HOME"] = str(tmp_path / "home")
    env["PYTHONPATH"] = str(PROJECT_ROOT)
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "Version 1.0-G system tray foundation is ready." in result.stdout
    assert "Active theme: Dark (dark)" in result.stdout
    assert (tmp_path / "home" / "data" / "mediahub.db").is_file()


def test_check_does_not_need_pyside6_in_this_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("MEDIAHUB_HOME", str(tmp_path / "home"))
    _block_pyside6(monkeypatch)

    exit_code = main.main(["--check"])

    assert exit_code == main.EXIT_OK
    output = capsys.readouterr().out
    assert "system tray foundation is ready" in output
    assert "Active theme: Dark (dark)" in output


def test_normal_startup_creates_the_desktop_window_and_closes_the_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    qapp: Any,
    tracking_database: type[_TrackingDatabase],
) -> None:
    monkeypatch.setenv("MEDIAHUB_HOME", str(tmp_path / "home"))
    seen: dict[str, Any] = {"titles": [], "classes": []}

    def _capture_and_close() -> None:
        windows = [
            widget
            for widget in qapp.topLevelWidgets()
            if isinstance(widget, QMainWindow) and widget.isVisible()
        ]
        seen["titles"] = [widget.windowTitle() for widget in windows]
        seen["classes"] = [type(widget).__name__ for widget in windows]
        for widget in windows:
            widget._skip_exit_confirmation = True
            widget.close()
        qapp.quit()

    QTimer.singleShot(150, _capture_and_close)
    exit_code = main.main([])
    qapp.processEvents()

    assert exit_code == main.EXIT_OK
    assert len(tracking_database.instances) == 1
    assert tracking_database.instances[0].initialized is True
    assert tracking_database.instances[0].closed is True
    assert seen["classes"] == ["MainWindow"]
    assert seen["titles"] == ["MediaHub - Home"]
    _delete_top_level_windows(qapp)


def test_normal_startup_applies_the_saved_theme(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    qapp: Any,
    tracking_database: type[_TrackingDatabase],
) -> None:
    import json

    home = tmp_path / "home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(home))
    assert main.main(["--check"]) == main.EXIT_OK
    settings_file = home / "config" / "settings.json"
    saved = json.loads(settings_file.read_text(encoding="utf-8"))
    saved["appearance"]["theme"] = "light"
    settings_file.write_text(json.dumps(saved, indent=2), encoding="utf-8")
    tracking_database.instances = []

    seen: dict[str, Any] = {"stylesheet": ""}

    def _capture_and_close() -> None:
        seen["stylesheet"] = qapp.styleSheet()
        for widget in qapp.topLevelWidgets():
            if isinstance(widget, QMainWindow):
                widget._skip_exit_confirmation = True
                widget.close()
        qapp.quit()

    QTimer.singleShot(150, _capture_and_close)
    exit_code = main.main([])
    qapp.processEvents()

    assert exit_code == main.EXIT_OK
    assert "#F5F5F7" in seen["stylesheet"]  # Light theme background
    assert tracking_database.instances[-1].closed is True
    _delete_top_level_windows(qapp)


def test_missing_pyside6_gives_a_readable_error_and_closes_the_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tracking_database: type[_TrackingDatabase],
) -> None:
    monkeypatch.setenv("MEDIAHUB_HOME", str(tmp_path / "home"))
    _block_pyside6(monkeypatch)

    exit_code = main.main([])

    captured = capsys.readouterr()
    assert exit_code == main.EXIT_STARTUP_ERROR
    assert "needs PySide6 for the desktop interface" in captured.err
    assert "pip install -r requirements.txt" in captured.err
    assert len(tracking_database.instances) == 1
    assert tracking_database.instances[0].closed is True


def test_database_is_closed_when_the_window_starts_normally(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    qapp: Any,
) -> None:
    monkeypatch.setenv("MEDIAHUB_HOME", str(tmp_path / "home"))
    assert QApplication.instance() is qapp

    def _close_and_quit() -> None:
        for widget in qapp.topLevelWidgets():
            if isinstance(widget, QMainWindow):
                widget._skip_exit_confirmation = True
                widget.close()
        qapp.quit()

    QTimer.singleShot(150, _close_and_quit)
    exit_code = main.main([])

    assert exit_code == main.EXIT_OK
    # The real database file can be opened again after shutdown (no lock left).
    import sqlite3

    connection = sqlite3.connect(tmp_path / "home" / "data" / "mediahub.db")
    try:
        assert connection.execute("SELECT version FROM schema_version").fetchall() == [(1,)]
    finally:
        connection.close()
    _delete_top_level_windows(qapp)
