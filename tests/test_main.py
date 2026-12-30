"""End-to-end tests of the command line entry point (``main.py``)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterator

import pytest

import main


@pytest.fixture(autouse=True)
def _restore_logging(restore_root_logging: None) -> Iterator[None]:
    """main() configures the root logger; undo that after each test."""
    yield


def test_version_option_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main.main(["--version"]) == main.EXIT_OK

    output = capsys.readouterr().out
    assert "MediaHub" in output


def test_check_creates_user_files_in_mediahub_home(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    custom_home = tmp_path / "mediahub-home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))

    exit_code = main.main(["--check"])

    assert exit_code == main.EXIT_OK
    settings_file = custom_home / "config" / "settings.json"
    log_file = custom_home / "logs" / "mediahub.log"
    assert settings_file.is_file()
    assert log_file.is_file()
    saved = json.loads(settings_file.read_text(encoding="utf-8"))
    assert saved["application"]["name"] == "MediaHub"
    assert "foundation is ready" in capsys.readouterr().out
    for handler in logging.getLogger().handlers:
        handler.flush()
    log_text = log_file.read_text(encoding="utf-8")
    assert "development stage 1.0-A" in log_text
    assert "Startup check finished successfully" in log_text


def test_startup_error_is_reported_when_user_folder_cannot_be_created(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    blocked = tmp_path / "blocked"
    blocked.write_text("this is a file, not a folder", encoding="utf-8")
    monkeypatch.setenv("MEDIAHUB_HOME", str(blocked))

    exit_code = main.main(["--check"])

    assert exit_code == main.EXIT_STARTUP_ERROR
    captured = capsys.readouterr()
    assert "could not start" in captured.err
