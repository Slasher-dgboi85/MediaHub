"""Shared pytest fixtures for the MediaHub test suite."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterator

import pytest

from app.core.config import ConfigManager
from app.core.paths import AppPaths

PROJECT_ROOT = Path(__file__).resolve().parents[1]
"""Folder that holds ``main.py`` and the ``app`` package."""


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
