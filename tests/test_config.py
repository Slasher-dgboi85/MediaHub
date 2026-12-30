"""Tests for configuration loading, validation, repair and saving."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from app.core.config import (
    AppConfig,
    ConfigManager,
    GeneralConfig,
    StorageConfig,
    WindowConfig,
)
from app.core.errors import ConfigurationError
from app.core.paths import AppPaths
from tests.conftest import PROJECT_ROOT


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _read_settings(user_paths: AppPaths) -> dict[str, Any]:
    return json.loads(user_paths.settings_file.read_text(encoding="utf-8"))


def _backups(user_paths: AppPaths) -> list[Path]:
    return sorted(user_paths.config_dir.glob("settings.invalid-*.json"))


# -- Defaults -----------------------------------------------------------------


def test_bundled_defaults_match_builtin_defaults() -> None:
    data = json.loads((PROJECT_ROOT / "config" / "defaults.json").read_text(encoding="utf-8"))

    assert data == AppConfig.defaults().to_dict()


def test_template_settings_file_matches_defaults() -> None:
    data = json.loads((PROJECT_ROOT / "config" / "settings.json").read_text(encoding="utf-8"))

    assert data == AppConfig.defaults().to_dict()


def test_builtin_defaults_are_sensible() -> None:
    config = AppConfig.defaults()

    assert config.application.name == "MediaHub"
    assert config.appearance.theme == "default-dark"
    assert config.window.min_width <= config.window.width
    assert config.window.min_height <= config.window.height
    assert config.storage.data_dir is None
    assert config.tray.enabled is True
    assert config.logging.level == "INFO"


# -- Loading ------------------------------------------------------------------


def test_config_access_before_load_raises(manager: ConfigManager) -> None:
    with pytest.raises(ConfigurationError):
        _ = manager.config


def test_load_creates_settings_file_when_missing(user_paths: AppPaths, manager: ConfigManager) -> None:
    assert not user_paths.settings_file.exists()

    config = manager.load()

    assert user_paths.settings_file.is_file()
    assert _read_settings(user_paths) == config.to_dict()
    assert config == AppConfig.defaults()
    assert manager.warnings == []


def test_load_applies_user_values_on_top_of_defaults(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, {"window": {"width": 1600, "height": 900}, "appearance": {"theme": "pure-black"}})

    config = manager.load()

    assert config.window.width == 1600
    assert config.window.height == 900
    assert config.appearance.theme == "pure-black"
    # Values that the user did not set come from the defaults.
    assert config.window.min_width == WindowConfig().min_width
    assert config.logging.level == "INFO"
    assert manager.warnings == []


def test_unknown_options_are_ignored_with_warnings(user_paths: AppPaths, manager: ConfigManager) -> None:
    data = AppConfig.defaults().to_dict()
    data["future_section"] = {"answer": 42}
    data["window"]["future_option"] = True
    _write_json(user_paths.settings_file, data)

    config = manager.load()

    assert config == AppConfig.defaults()
    assert any("future_section" in warning for warning in manager.warnings)
    assert any("window.future_option" in warning for warning in manager.warnings)
    assert _backups(user_paths) == []


# -- Repairing broken files ----------------------------------------------------


def test_invalid_json_is_backed_up_and_defaults_restored(user_paths: AppPaths, manager: ConfigManager) -> None:
    user_paths.settings_file.parent.mkdir(parents=True, exist_ok=True)
    user_paths.settings_file.write_text("{ not valid json", encoding="utf-8")

    config = manager.load()

    assert config == AppConfig.defaults()
    assert _read_settings(user_paths) == config.to_dict()
    backups = _backups(user_paths)
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == "{ not valid json"
    assert any("not valid JSON" in warning for warning in manager.warnings)


def test_json_that_is_not_an_object_is_repaired(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, [1, 2, 3])

    config = manager.load()

    assert config == AppConfig.defaults()
    assert len(_backups(user_paths)) == 1
    assert _read_settings(user_paths) == config.to_dict()


def test_invalid_value_is_backed_up_and_defaults_restored(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, {"window": {"width": "wide"}, "general": {"language": "de"}})

    config = manager.load()

    assert config == AppConfig.defaults()
    assert len(_backups(user_paths)) == 1
    assert any("window.width" in warning for warning in manager.warnings)


def test_too_small_window_width_is_rejected(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, {"window": {"width": 10}})

    config = manager.load()

    assert config.window == WindowConfig()
    assert len(_backups(user_paths)) == 1


def test_min_width_larger_than_width_is_rejected(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, {"window": {"width": 800, "min_width": 1000}})

    config = manager.load()

    assert config.window == WindowConfig()
    assert any("min_width" in warning for warning in manager.warnings)


def test_wrong_schema_version_is_rejected(user_paths: AppPaths, manager: ConfigManager) -> None:
    data = AppConfig.defaults().to_dict()
    data["schema_version"] = 99
    _write_json(user_paths.settings_file, data)

    config = manager.load()

    assert config.schema_version == 1
    assert any("schema_version" in warning for warning in manager.warnings)


def test_section_that_is_not_an_object_is_rejected(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, {"window": "large"})

    config = manager.load()

    assert config.window == WindowConfig()
    assert any("window" in warning for warning in manager.warnings)


def test_theme_name_with_folder_separator_is_rejected(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, {"appearance": {"theme": "../evil"}})

    config = manager.load()

    assert config.appearance.theme == "default-dark"
    assert len(_backups(user_paths)) == 1


def test_broken_settings_file_is_replaced_only_once(manager: ConfigManager, user_paths: AppPaths) -> None:
    user_paths.settings_file.parent.mkdir(parents=True, exist_ok=True)
    user_paths.settings_file.write_text("broken", encoding="utf-8")

    manager.load()
    second = ConfigManager(user_paths).load()

    assert second == AppConfig.defaults()
    assert len(_backups(user_paths)) == 1


# -- Bundled defaults file problems ---------------------------------------------


def test_missing_defaults_file_raises_configuration_error(user_paths: AppPaths, tmp_path: Path) -> None:
    manager = ConfigManager(user_paths, defaults_file=tmp_path / "missing-defaults.json")

    with pytest.raises(ConfigurationError):
        manager.load()


def test_invalid_defaults_file_raises_configuration_error(user_paths: AppPaths, tmp_path: Path) -> None:
    broken_defaults = tmp_path / "defaults.json"
    _write_json(broken_defaults, {"window": {"width": "wide"}})
    manager = ConfigManager(user_paths, defaults_file=broken_defaults)

    with pytest.raises(ConfigurationError):
        manager.load()


# -- Storage overrides ----------------------------------------------------------


def test_storage_override_changes_effective_folders(user_paths: AppPaths, manager: ConfigManager, tmp_path: Path) -> None:
    custom_data = tmp_path / "my-data"
    custom_cache = tmp_path / "my-cache"
    _write_json(
        user_paths.settings_file,
        {"storage": {"data_dir": str(custom_data), "cache_dir": str(custom_cache), "database_filename": "library.db"}},
    )

    config = manager.load()

    assert config.storage.data_dir == str(custom_data)
    assert manager.paths.data_dir == custom_data
    assert manager.paths.cache_dir == custom_cache
    assert manager.paths.logs_dir == user_paths.logs_dir  # not overridden
    assert custom_data.is_dir()
    assert custom_cache.is_dir()
    assert manager.database_file == custom_data / "library.db"


def test_relative_storage_override_falls_back_to_default_folders(user_paths: AppPaths, manager: ConfigManager) -> None:
    _write_json(user_paths.settings_file, {"storage": {"data_dir": "relative/data"}})

    config = manager.load()

    assert config.storage == StorageConfig()
    assert manager.paths.data_dir == user_paths.data_dir
    assert any("storage.data_dir" in warning for warning in manager.warnings)


# -- Saving -------------------------------------------------------------------


def test_save_roundtrip(manager: ConfigManager, user_paths: AppPaths) -> None:
    original = manager.load()
    changed = replace(original, window=replace(original.window, width=1440), general=GeneralConfig(language="fr"))

    manager.save(changed)

    reloaded = ConfigManager(user_paths).load()
    assert reloaded == changed
    assert _read_settings(user_paths) == changed.to_dict()
    assert list(user_paths.config_dir.glob("*.tmp")) == []
    assert manager.warnings == []


def test_save_rejects_invalid_configuration(manager: ConfigManager, user_paths: AppPaths) -> None:
    original = manager.load()
    invalid = replace(original, window=WindowConfig(width=100, height=100, min_width=960, min_height=600))

    with pytest.raises(ConfigurationError):
        manager.save(invalid)

    assert _read_settings(user_paths) == original.to_dict()


def test_reset_to_defaults(manager: ConfigManager, user_paths: AppPaths) -> None:
    original = manager.load()
    manager.save(replace(original, appearance=replace(original.appearance, theme="pure-black")))

    result = manager.reset_to_defaults()

    assert result == AppConfig.defaults()
    assert manager.config == AppConfig.defaults()
    assert _read_settings(user_paths) == AppConfig.defaults().to_dict()


def test_load_defaults_does_not_touch_user_file(manager: ConfigManager, user_paths: AppPaths) -> None:
    manager.load_defaults()

    assert not user_paths.settings_file.exists()
