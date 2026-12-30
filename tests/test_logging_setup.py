"""Tests for logging initialization (``app.core.logging_setup``)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterator

import pytest

from app.core.logging_setup import (
    _HANDLER_MARK,
    configure_logging,
    get_logger,
    resolve_log_level,
)


@pytest.fixture(autouse=True)
def _restore_logging(restore_root_logging: None) -> Iterator[None]:
    yield


def _marked_handlers() -> list[logging.Handler]:
    return [handler for handler in logging.getLogger().handlers if getattr(handler, _HANDLER_MARK, False)]


def _flush_root() -> None:
    for handler in logging.getLogger().handlers:
        handler.flush()


def test_configure_logging_creates_folder_and_file(tmp_path: Path) -> None:
    log_file = tmp_path / "not-yet" / "logs" / "mediahub.log"

    result = configure_logging(log_file, console=False)

    assert result == log_file.resolve()
    assert log_file.is_file()


def test_configure_logging_writes_records_to_file(tmp_path: Path) -> None:
    log_file = tmp_path / "mediahub.log"
    configure_logging(log_file, level="DEBUG", console=False)

    get_logger("tests.logging").info("foundation test message %d", 7)
    _flush_root()

    text = log_file.read_text(encoding="utf-8")
    assert "foundation test message 7" in text
    assert "tests.logging" in text
    assert "INFO" in text


def test_configure_logging_respects_level(tmp_path: Path) -> None:
    log_file = tmp_path / "mediahub.log"
    configure_logging(log_file, level="WARNING", console=False)

    logger = get_logger("tests.logging")
    logger.info("hidden info line")
    logger.warning("visible warning line")
    _flush_root()

    text = log_file.read_text(encoding="utf-8")
    assert "hidden info line" not in text
    assert "visible warning line" in text


def test_calling_configure_logging_twice_does_not_duplicate_lines(tmp_path: Path) -> None:
    log_file = tmp_path / "mediahub.log"
    configure_logging(log_file, console=False)
    configure_logging(log_file, console=False)

    assert len(_marked_handlers()) == 1

    get_logger("tests.logging").info("one single line")
    _flush_root()

    assert log_file.read_text(encoding="utf-8").count("one single line") == 1


def test_console_handler_is_added_when_requested(tmp_path: Path) -> None:
    configure_logging(tmp_path / "mediahub.log", console=True)

    assert len(_marked_handlers()) == 2


def test_other_handlers_are_not_removed(tmp_path: Path) -> None:
    root = logging.getLogger()
    foreign = logging.NullHandler()
    root.addHandler(foreign)
    try:
        configure_logging(tmp_path / "mediahub.log", console=False)

        assert foreign in root.handlers
    finally:
        root.removeHandler(foreign)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("DEBUG", logging.DEBUG),
        ("info", logging.INFO),
        (" Warning ", logging.WARNING),
        ("ERROR", logging.ERROR),
        ("critical", logging.CRITICAL),
    ],
)
def test_resolve_log_level_accepts_known_names(name: str, expected: int) -> None:
    assert resolve_log_level(name) == expected


def test_resolve_log_level_falls_back_to_info(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING):
        assert resolve_log_level("LOUD") == logging.INFO

    assert any("Unknown log level" in record.getMessage() for record in caplog.records)


def test_unknown_level_does_not_stop_logging(tmp_path: Path) -> None:
    log_file = tmp_path / "mediahub.log"
    configure_logging(log_file, level="LOUD", console=False)

    get_logger("tests.logging").info("still logged")
    _flush_root()

    assert "still logged" in log_file.read_text(encoding="utf-8")
