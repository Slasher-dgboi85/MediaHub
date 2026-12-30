"""End-to-end tests of the command line entry point (``main.py``)."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Iterator

import pytest

import main
from app.core.errors import DatabaseError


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
    database_file = custom_home / "data" / "mediahub.db"
    assert settings_file.is_file()
    assert log_file.is_file()
    assert database_file.is_file()
    saved = json.loads(settings_file.read_text(encoding="utf-8"))
    assert saved["application"]["name"] == "MediaHub"
    output = capsys.readouterr().out
    assert "theme customizer backend is ready" in output
    assert "schema version 1" in output
    assert "Active theme: Dark (dark)" in output
    for handler in logging.getLogger().handlers:
        handler.flush()
    log_text = log_file.read_text(encoding="utf-8")
    assert "development stage 1.0-D" in log_text
    assert "Creating a new database schema (version 1)" in log_text
    assert "Active theme: Dark (dark)" in log_text
    assert "Startup check finished successfully" in log_text


class _FakeDatabase:
    """Database stand-in that fails on initialize (no real file is touched)."""

    def __init__(self, database_file: object) -> None:
        self.database_file = database_file
        self.closed = False

    def initialize(self) -> int:
        raise DatabaseError("The database file cannot be opened.", details="test")

    def close(self) -> None:
        self.closed = True


def test_startup_error_is_reported_when_database_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    custom_home = tmp_path / "mediahub-home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))
    created: list[_FakeDatabase] = []

    def _make_fake(database_file: object) -> _FakeDatabase:
        fake = _FakeDatabase(database_file)
        created.append(fake)
        return fake

    monkeypatch.setattr(main, "Database", _make_fake)

    exit_code = main.main(["--check"])

    assert exit_code == main.EXIT_STARTUP_ERROR
    error_output = capsys.readouterr().err
    assert "could not start" in error_output
    assert "database file cannot be opened" in error_output
    assert len(created) == 1
    assert created[0].closed is True


def test_startup_error_is_reported_when_database_file_is_corrupt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    custom_home = tmp_path / "mediahub-home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))
    database_file = custom_home / "data" / "mediahub.db"
    database_file.parent.mkdir(parents=True)
    database_file.write_bytes(b"not a sqlite database " * 20)

    exit_code = main.main(["--check"])

    assert exit_code == main.EXIT_STARTUP_ERROR
    assert "could not start" in capsys.readouterr().err
    assert database_file.read_bytes().startswith(b"not a sqlite database")


def test_second_start_keeps_existing_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    custom_home = tmp_path / "mediahub-home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))

    assert main.main(["--check"]) == main.EXIT_OK
    database_file = custom_home / "data" / "mediahub.db"

    assert main.main(["--check"]) == main.EXIT_OK

    connection = sqlite3.connect(database_file)
    try:
        assert connection.execute("SELECT version FROM schema_version").fetchall() == [(1,)]
        assert connection.execute("SELECT COUNT(*) FROM titles").fetchone() == (0,)
    finally:
        connection.close()


def test_saved_theme_selection_persists_across_starts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    custom_home = tmp_path / "mediahub-home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))

    assert main.main(["--check"]) == main.EXIT_OK
    capsys.readouterr()
    settings_file = custom_home / "config" / "settings.json"
    saved = json.loads(settings_file.read_text(encoding="utf-8"))
    saved["appearance"]["theme"] = "pure-black"
    settings_file.write_text(json.dumps(saved, indent=2), encoding="utf-8")

    assert main.main(["--check"]) == main.EXIT_OK

    output = capsys.readouterr().out
    assert "Active theme: Pure Black Mode (pure-black)" in output
    log_file = custom_home / "logs" / "mediahub.log"
    for handler in logging.getLogger().handlers:
        handler.flush()
    log_text = log_file.read_text(encoding="utf-8")
    assert "Active theme: Pure Black Mode (pure-black)" in log_text
    assert "Saved theme" not in log_text


def test_saved_custom_theme_is_selected_across_starts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from app.core.config import ConfigManager
    from app.core.paths import AppPaths
    from app.themes import ThemeCustomizer, ThemeManager

    custom_home = tmp_path / "mediahub-home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))
    assert main.main(["--check"]) == main.EXIT_OK
    capsys.readouterr()

    config = ConfigManager(AppPaths.default())
    config.load()
    themes = ThemeManager(config)
    themes.load_themes()
    customizer = ThemeCustomizer(themes)
    customizer.start_new_theme(theme_id="ocean", name="Ocean", base_color="#1D4ED8")
    customizer.set_token("primary", "#55AAFF")
    saved = customizer.save_theme()
    themes.set_active_theme("ocean")
    assert saved.id == "ocean"

    assert main.main(["--check"]) == main.EXIT_OK

    output = capsys.readouterr().out
    assert "Active theme: Ocean (ocean)" in output
    log_file = custom_home / "logs" / "mediahub.log"
    for handler in logging.getLogger().handlers:
        handler.flush()
    log_text = log_file.read_text(encoding="utf-8")
    assert "Active theme: Ocean (ocean)" in log_text
    assert "Saved theme" not in log_text
    theme_file = custom_home / "config" / "themes" / "ocean.json"
    assert theme_file.is_file()
    theme_data = json.loads(theme_file.read_text(encoding="utf-8"))
    assert theme_data["colors"]["primary"] == "#55AAFF"


def test_missing_saved_theme_falls_back_and_logs_a_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    custom_home = tmp_path / "mediahub-home"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))

    assert main.main(["--check"]) == main.EXIT_OK
    capsys.readouterr()
    settings_file = custom_home / "config" / "settings.json"
    saved = json.loads(settings_file.read_text(encoding="utf-8"))
    saved["appearance"]["theme"] = "missing-theme"
    settings_file.write_text(json.dumps(saved, indent=2), encoding="utf-8")

    exit_code = main.main(["--check"])

    assert exit_code == main.EXIT_OK
    assert "Active theme: Dark (dark)" in capsys.readouterr().out
    for handler in logging.getLogger().handlers:
        handler.flush()
    log_text = (custom_home / "logs" / "mediahub.log").read_text(encoding="utf-8")
    assert "Saved theme 'missing-theme' is not available" in log_text
    assert json.loads(settings_file.read_text(encoding="utf-8"))["appearance"]["theme"] == "missing-theme"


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
