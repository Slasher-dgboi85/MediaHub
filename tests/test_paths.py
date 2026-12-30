"""Tests for application path management (``app.core.paths``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.paths import AppPaths
from tests.conftest import PROJECT_ROOT


def test_derived_locations(user_paths: AppPaths, app_root: Path) -> None:
    assert user_paths.bundled_config_dir == app_root / "config"
    assert user_paths.defaults_file == app_root / "config" / "defaults.json"
    assert user_paths.settings_file == user_paths.config_dir / "settings.json"
    assert user_paths.database_file == user_paths.data_dir / "mediahub.db"
    assert user_paths.log_file == user_paths.logs_dir / "mediahub.log"
    assert user_paths.assets_dir == app_root / "assets"


def test_bundled_defaults_file_exists() -> None:
    assert (PROJECT_ROOT / "config" / "defaults.json").is_file()


@pytest.mark.parametrize(
    ("platform", "expected"),
    [
        ("linux", {"config_dir": ".config/MediaHub", "data_dir": ".local/share/MediaHub", "cache_dir": ".cache/MediaHub", "logs_dir": ".local/share/MediaHub/logs"}),
        ("win32", {"config_dir": "AppData/Roaming/MediaHub", "data_dir": "AppData/Local/MediaHub", "cache_dir": "AppData/Local/MediaHub/cache", "logs_dir": "AppData/Local/MediaHub/logs"}),
        ("darwin", {"config_dir": "Library/Application Support/MediaHub", "data_dir": "Library/Application Support/MediaHub", "cache_dir": "Library/Caches/MediaHub", "logs_dir": "Library/Application Support/MediaHub/logs"}),
    ],
)
def test_for_user_uses_operating_system_layout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    expected: dict[str, str],
) -> None:
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    home = tmp_path / "home"

    paths = AppPaths.for_user(home=home, app_root=PROJECT_ROOT, platform=platform)

    for attribute, relative in expected.items():
        assert getattr(paths, attribute) == home / relative


def test_windows_layout_uses_appdata_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, app_root: Path) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))

    paths = AppPaths.for_user(home=home, app_root=app_root, platform="win32")

    assert paths.config_dir == tmp_path / "roaming" / "MediaHub"
    assert paths.data_dir == tmp_path / "local" / "MediaHub"
    assert paths.logs_dir == paths.data_dir / "logs"
    assert not paths.settings_file.is_relative_to(home)


def test_default_keeps_user_data_outside_the_project(app_root: Path) -> None:
    paths = AppPaths.default(app_root=app_root)

    assert paths.app_root == app_root.resolve()
    for user_folder in (paths.config_dir, paths.data_dir, paths.cache_dir, paths.logs_dir):
        assert user_folder.is_absolute()
        assert not user_folder.is_relative_to(paths.app_root)


def test_mediahub_home_environment_overrides_all_user_folders(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, app_root: Path) -> None:
    custom_home = tmp_path / "portable"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))

    paths = AppPaths.default(app_root=app_root)

    assert paths.config_dir == custom_home.resolve() / "config"
    assert paths.data_dir == custom_home.resolve() / "data"
    assert paths.cache_dir == custom_home.resolve() / "cache"
    assert paths.logs_dir == custom_home.resolve() / "logs"
    assert paths.app_root == app_root.resolve()


def test_empty_mediahub_home_is_ignored(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, app_root: Path) -> None:
    monkeypatch.setenv("MEDIAHUB_HOME", "   ")

    paths = AppPaths.default(app_root=app_root)

    assert paths.data_dir != Path("   ").resolve() / "data"


def test_ensure_user_directories_creates_folders(user_paths: AppPaths) -> None:
    assert not user_paths.config_dir.exists()

    user_paths.ensure_user_directories()
    user_paths.ensure_user_directories()  # a second call must not fail

    for folder in (user_paths.config_dir, user_paths.data_dir, user_paths.cache_dir, user_paths.logs_dir):
        assert folder.is_dir()


def test_with_overrides_replaces_only_given_folders(tmp_path: Path, user_paths: AppPaths) -> None:
    new_data = tmp_path / "custom-data"

    changed = user_paths.with_overrides(data_dir=new_data)

    assert changed.data_dir == new_data
    assert changed.cache_dir == user_paths.cache_dir
    assert changed.logs_dir == user_paths.logs_dir
    assert changed.app_root == user_paths.app_root
    assert changed.config_dir == user_paths.config_dir
    assert user_paths.data_dir != new_data  # the original object is unchanged
