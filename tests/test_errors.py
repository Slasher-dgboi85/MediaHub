"""Tests for the central error types and the exception hook."""

from __future__ import annotations

import logging
import sys
from typing import Any

import pytest

from app.core import errors
from app.core.errors import (
    BackgroundError,
    ConfigurationError,
    DatabaseError,
    MediaError,
    MediaHubError,
    SourceError,
    TTSError,
    ThemeError,
    install_excepthook,
)


class _ListHandler(logging.Handler):
    """Collect log records in a list for test assertions."""

    def __init__(self) -> None:
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(record.getMessage())


@pytest.mark.parametrize(
    "error_type",
    [ConfigurationError, ThemeError, DatabaseError, SourceError, MediaError, TTSError, BackgroundError],
)
def test_every_error_type_derives_from_mediahub_error(error_type: type[MediaHubError]) -> None:
    error = error_type("something failed")

    assert isinstance(error, MediaHubError)
    assert str(error) == "something failed"


def test_error_str_includes_details() -> None:
    error = ConfigurationError("Bad file", details="line 2")

    assert error.message == "Bad file"
    assert error.details == "line 2"
    assert str(error) == "Bad file (line 2)"


def test_source_error_keeps_source_id() -> None:
    error = SourceError("Site is down", source_id="example", details="HTTP 503")

    assert error.source_id == "example"
    assert str(error) == "Site is down (HTTP 503)"


def test_install_excepthook_logs_and_calls_previous_hook() -> None:
    log = logging.getLogger("tests.excepthook")
    handler = _ListHandler()
    log.addHandler(handler)
    log.propagate = False
    calls: list[tuple[Any, ...]] = []
    original_hook = sys.excepthook
    try:
        sys.excepthook = lambda *args: calls.append(args)
        install_excepthook(log)

        try:
            raise ValueError("boom")
        except ValueError:
            exc_type, exc_value, exc_tb = sys.exc_info()
            sys.excepthook(exc_type, exc_value, exc_tb)  # type: ignore[arg-type]

        assert len(calls) == 1
        assert len(handler.messages) == 1
        assert "Uncaught exception" in handler.messages[0]
        assert "ValueError: boom" in handler.messages[0]
    finally:
        sys.excepthook = original_hook
        log.removeHandler(handler)


def test_install_excepthook_ignores_keyboard_interrupt() -> None:
    log = logging.getLogger("tests.excepthook")
    handler = _ListHandler()
    log.addHandler(handler)
    original_hook = sys.excepthook
    try:
        sys.excepthook = lambda *args: None
        install_excepthook(log)

        sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)

        assert handler.messages == []
    finally:
        sys.excepthook = original_hook
        log.removeHandler(handler)


def test_core_package_exports_error_types() -> None:
    for name in ("MediaHubError", "ConfigurationError", "SourceError", "install_excepthook"):
        assert getattr(errors, name) is not None
