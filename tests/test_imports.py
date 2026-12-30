"""Import checks for every package and the main entry point."""

from __future__ import annotations

import importlib

import pytest

import app
import main
from app import APP_NAME, __version__

PACKAGES = [
    "app",
    "app.core",
    "app.database",
    "app.themes",
    "app.ui",
    "app.source_manager",
    "app.source_manager.adapters",
    "app.media",
    "app.tts",
    "app.background",
]

MODULES = [
    "app.core.config",
    "app.core.errors",
    "app.core.logging_setup",
    "app.core.paths",
    "main",
]


@pytest.mark.parametrize("name", PACKAGES + MODULES)
def test_module_imports(name: str) -> None:
    assert importlib.import_module(name) is not None


def test_application_identity() -> None:
    assert APP_NAME == "MediaHub"
    assert __version__
    assert app.APP_NAME == "MediaHub"


def test_main_exposes_entry_points() -> None:
    assert callable(main.main)
    assert callable(main.build_runtime)
