"""Shared pytest fixtures for the MediaHub test suite."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

import pytest
from sqlalchemy.orm import Session

from app.core.config import ConfigManager
from app.core.paths import AppPaths
from app.database import Database

PROJECT_ROOT = Path(__file__).resolve().parents[1]
"""Folder that holds ``main.py`` and the ``app`` package."""

# GUI tests use the Qt offscreen platform when the developer did not choose a
# platform.  This must be set before Qt is imported and never needs a display.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests independent of the developer's environment."""
    monkeypatch.delenv("MEDIAHUB_HOME", raising=False)


@pytest.fixture
def app_root() -> Path:
    """The real project root, used to find the bundled ``config/defaults.json``."""
    return PROJECT_ROOT


@pytest.fixture
def user_paths(tmp_path: Path, app_root: Path) -> AppPaths:
    """User and application paths inside a temporary folder."""
    return AppPaths.for_user(home=tmp_path / "home", app_root=app_root, platform="linux")


@pytest.fixture
def manager(user_paths: AppPaths) -> ConfigManager:
    """A configuration manager that uses temporary folders."""
    return ConfigManager(user_paths)


@pytest.fixture
def database_file(tmp_path: Path) -> Path:
    """Path of a temporary database file.  The folder does not exist yet."""
    return tmp_path / "data" / "mediahub.db"


@pytest.fixture
def database(database_file: Path) -> Iterator[Database]:
    """An initialized temporary database.  It is closed after the test."""
    db = Database(database_file)
    db.initialize()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def session(database: Database) -> Iterator[Session]:
    """A session inside ``session_scope()``.  Changes are committed at the end."""
    with database.session_scope() as scope:
        yield scope


@pytest.fixture
def restore_root_logging() -> Iterator[None]:
    """Undo changes that logging tests make to the root logger."""
    root = logging.getLogger()
    old_level = root.level
    old_handlers = list(root.handlers)
    yield
    for handler in list(root.handlers):
        if getattr(handler, "_mediahub_handler", False) or handler not in old_handlers:
            root.removeHandler(handler)
            handler.close()
    for handler in old_handlers:
        if handler not in root.handlers:
            root.addHandler(handler)
    root.setLevel(old_level)


@pytest.fixture(scope="session")
def qapp() -> Iterator[Any]:
    """One offscreen :class:`QApplication` for all GUI tests."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app
    app.processEvents()


@pytest.fixture
def ui_runtime(tmp_path: Path, app_root: Path, qapp: Any) -> Iterator[SimpleNamespace]:
    """Temporary configuration, theme manager and ThemeApplication for GUI tests."""
    from app.themes import ThemeManager
    from app.ui.theme_application import ThemeApplication

    paths = AppPaths.for_user(home=tmp_path / "home", app_root=app_root, platform="linux")
    manager = ConfigManager(paths)
    manager.load()
    themes = ThemeManager(manager)
    themes.load_themes()
    theme_application = ThemeApplication(themes, qapp)
    theme_application.apply()
    runtime = SimpleNamespace(
        qapp=qapp,
        paths=manager.paths,
        manager=manager,
        themes=themes,
        theme_application=theme_application,
    )
    yield runtime
    qapp.setStyleSheet("")


@pytest.fixture
def dispose_window(qapp: Any) -> Iterator[Any]:
    """Return a helper that closes and deletes a test window immediately.

    Qt keeps closed windows alive until they are deleted.  Deleting each test
    window keeps the offscreen platform fast and stable across many GUI tests.
    """
    from PySide6.QtCore import QCoreApplication, QEvent

    def _dispose(window: Any) -> None:
        if hasattr(window, "_skip_exit_confirmation"):
            window._skip_exit_confirmation = True
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
        qapp.processEvents()

    return _dispose
