"""Tests for custom theme persistence, import and export (Version 1.0-D)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

import app.themes.storage as theme_storage
from app.core.config import ConfigManager
from app.core.errors import ThemeError
from app.core.paths import AppPaths
from app.themes import (
    DARK_THEME,
    METADATA_CREATED_AT,
    METADATA_MODIFIED_AT,
    METADATA_TEMPLATE_ID,
    PURE_BLACK_THEME,
    REQUIRED_TOKENS,
    ProtectedThemeError,
    SemanticToken,
    Theme,
    ThemeCategory,
    ThemeCustomizer,
    ThemeCustomizerError,
    ThemeExistsError,
    ThemeManager,
    ThemeNotFoundError,
    ThemeStorageError,
    ThemeStore,
    ThemeValidationError,
    UnknownThemeError,
    validate_theme,
)

FIRST_STAMP = "2026-01-02T03:04:05+00:00"


class _Clock:
    """Controllable clock for metadata tests."""

    def __init__(self, moment: datetime | None = None) -> None:
        self.moment = moment or datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.moment

    def advance(self, **values: float) -> datetime:
        self.moment = self.moment + timedelta(**values)
        return self.moment


def _theme_data(
    theme_id: str = "ocean",
    name: str = "Ocean",
    **changes: Any,
) -> dict[str, Any]:
    """Return valid custom theme data based on Pure Black Mode."""
    data: dict[str, Any] = {
        "id": theme_id,
        "name": name,
        "description": "A custom theme for tests.",
        "category": "custom",
        "colors": {
            token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS
        },
    }
    data.update(changes)
    return data


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _themes_dir(user_paths: AppPaths) -> Path:
    return user_paths.config_dir / "themes"


def _write_theme_file(user_paths: AppPaths, name: str, data: Any) -> Path:
    path = _themes_dir(user_paths) / name
    _write_json(path, data)
    return path


def _make_themes(user_paths: AppPaths) -> ThemeManager:
    config = ConfigManager(user_paths)
    config.load()
    themes = ThemeManager(config)
    themes.load_themes()
    return themes


def _folder_names(paths_or_root: AppPaths | Path) -> list[str]:
    if isinstance(paths_or_root, AppPaths):
        folder = _themes_dir(paths_or_root)
    else:
        folder = Path(paths_or_root) / "themes"
    if not folder.exists():
        return []
    return sorted(item.name for item in folder.iterdir())


# -- ThemeStore file operations -----------------------------------------------


def test_store_save_load_update_delete_roundtrip(tmp_path: Path) -> None:
    store = ThemeStore(tmp_path / "themes")
    theme = validate_theme(_theme_data("store-theme", "Store Theme"))
    path = store.theme_file("store-theme")

    assert path == tmp_path / "themes" / "store-theme.json"
    assert store.exists("store-theme") is False
    with pytest.raises(ThemeNotFoundError):
        store.load_theme("store-theme")

    written = store.save_theme(theme)

    assert written == path
    assert store.exists("store-theme") is True
    assert sorted(item.name for item in store.themes_dir.iterdir()) == ["store-theme.json"]
    assert path.read_text(encoding="utf-8").endswith("\n")
    assert _read_json(path)["id"] == "store-theme"
    assert store.load_theme("store-theme") == theme
    result = store.load_themes()
    assert result.themes == (theme,)
    assert result.warnings == ()

    with pytest.raises(ThemeExistsError):
        store.save_theme(theme)
    original_bytes = path.read_bytes()
    assert path.read_bytes() == original_bytes

    updated = theme.with_colors({"primary": "#123456"})
    store.save_theme(updated, overwrite=True)
    assert store.load_theme("store-theme") == updated
    assert store.load_theme("store-theme").colors[SemanticToken.PRIMARY] == "#123456"

    store.delete_theme("store-theme")
    assert store.exists("store-theme") is False
    assert path.exists() is False
    with pytest.raises(ThemeNotFoundError):
        store.delete_theme("store-theme")
    with pytest.raises(ThemeNotFoundError):
        store.load_theme("store-theme")


def test_store_save_accepts_mapping_and_normalizes(tmp_path: Path) -> None:
    store = ThemeStore(tmp_path / "themes")
    data = _theme_data("mapped", "Mapped")
    data["colors"]["background"] = "#abc"

    store.save_theme(data)

    loaded = store.load_theme("mapped")
    assert loaded.colors[SemanticToken.BACKGROUND] == "#AABBCC"
    assert store.load_theme("mapped") == Theme.from_dict(data)


def test_store_never_writes_or_deletes_builtin_themes(tmp_path: Path) -> None:
    store = ThemeStore(tmp_path / "themes")

    with pytest.raises(ProtectedThemeError):
        store.save_theme(PURE_BLACK_THEME)
    with pytest.raises(ProtectedThemeError):
        store.save_theme(DARK_THEME)
    with pytest.raises(ProtectedThemeError):
        store.save_theme(_theme_data("dark", "Fake Dark"))
    with pytest.raises(ProtectedThemeError):
        store.save_theme(_theme_data("light", "Fake Light"))
    with pytest.raises(ProtectedThemeError):
        store.save_theme(_theme_data("pure-black", "Fake Black"))
    with pytest.raises(ProtectedThemeError):
        store.save_theme(_theme_data("default-dark", "Fake Alias"))
    with pytest.raises(ProtectedThemeError):
        store.save_theme(_theme_data("claims", "Claims", built_in=True))
    with pytest.raises(ProtectedThemeError):
        store.delete_theme("pure-black")
    with pytest.raises(ProtectedThemeError):
        store.delete_theme("default-light")
    assert _folder_names(tmp_path) == []


def test_store_rejects_invalid_ids_and_theme_data(tmp_path: Path) -> None:
    store = ThemeStore(tmp_path / "themes")

    with pytest.raises(ThemeValidationError):
        store.theme_file("../evil")
    with pytest.raises(ThemeValidationError):
        store.save_theme("not a theme")  # type: ignore[arg-type]
    bad = _theme_data("bad-theme", "Bad")
    del bad["colors"]["error"]
    with pytest.raises(ThemeValidationError):
        store.save_theme(bad)
    assert _folder_names(tmp_path) == []


def test_store_save_is_atomic_and_cleans_the_temporary_file(tmp_path: Path) -> None:
    store = ThemeStore(tmp_path / "themes")
    store.save_theme(_theme_data("first", "First"))
    store.save_theme(_theme_data("first", "First Updated"), overwrite=True)

    names = _folder_names(tmp_path)
    assert names == ["first.json"]
    assert not any(name.endswith(".tmp") for name in names)


def test_store_failed_write_keeps_original_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThemeStore(tmp_path / "themes")
    store.save_theme(_theme_data("first", "First"))
    path = store.theme_file("first")
    original_bytes = path.read_bytes()

    def _deny_replace(source: object, destination: object) -> None:
        raise PermissionError("access denied")

    monkeypatch.setattr(theme_storage.os, "replace", _deny_replace)
    with pytest.raises(ThemeStorageError) as caught:
        store.save_theme(_theme_data("first", "First Changed"), overwrite=True)

    assert "Cannot write the theme file" in str(caught.value)
    assert path.read_bytes() == original_bytes
    assert sorted(item.name for item in store.themes_dir.iterdir()) == ["first.json"]


def test_store_failed_write_text_keeps_original_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThemeStore(tmp_path / "themes")
    store.save_theme(_theme_data("first", "First"))
    path = store.theme_file("first")
    original_bytes = path.read_bytes()

    def _deny_write(self: Path, *args: Any, **kwargs: Any) -> int:
        raise OSError("disk full")

    monkeypatch.setattr(theme_storage.Path, "write_text", _deny_write)
    with pytest.raises(ThemeStorageError) as caught:
        store.save_theme(_theme_data("first", "First Changed"), overwrite=True)

    assert "Cannot write the theme file" in str(caught.value)
    assert path.read_bytes() == original_bytes
    assert sorted(item.name for item in store.themes_dir.iterdir()) == ["first.json"]


def test_store_reports_unusable_theme_folder(tmp_path: Path) -> None:
    blocked = tmp_path / "themes"
    blocked.write_text("not a folder", encoding="utf-8")
    store = ThemeStore(blocked)

    result = store.load_themes()
    assert result.themes == ()
    assert any("not a folder" in warning for warning in result.warnings)
    with pytest.raises(ThemeStorageError) as caught:
        store.save_theme(_theme_data("first", "First"))
    assert "Cannot create the user theme folder" in str(caught.value)
    assert blocked.read_text(encoding="utf-8") == "not a folder"


def test_store_read_and_delete_permission_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ThemeStore(tmp_path / "themes")
    store.save_theme(_theme_data("secure", "Secure"))
    path = store.theme_file("secure")

    def _deny_read(self: Path, *args: Any, **kwargs: Any) -> str:
        raise PermissionError("access denied")

    monkeypatch.setattr(theme_storage.Path, "read_text", _deny_read)
    with pytest.raises(ThemeStorageError) as caught:
        store.load_theme("secure")
    assert "cannot be read" in str(caught.value)
    result = store.load_themes()
    assert result.themes == ()
    assert any("cannot be read" in warning for warning in result.warnings)
    monkeypatch.undo()

    def _deny_unlink(self: Path, *args: Any, **kwargs: Any) -> None:
        raise PermissionError("access denied")

    monkeypatch.setattr(theme_storage.Path, "unlink", _deny_unlink)
    with pytest.raises(ThemeStorageError) as caught:
        store.delete_theme("secure")
    assert "cannot be deleted" in str(caught.value)
    assert path.exists() is True


def test_store_load_theme_reports_bad_files(tmp_path: Path) -> None:
    folder = tmp_path / "themes"
    store = ThemeStore(folder)
    folder.mkdir()
    broken = folder / "broken.json"
    broken.write_text("{ not valid json", encoding="utf-8")
    with pytest.raises(ThemeStorageError) as caught:
        store.load_theme("broken")
    assert "not valid JSON" in str(caught.value)

    invalid = _theme_data("invalid", "Invalid")
    del invalid["colors"]["border"]
    (folder / "invalid.json").write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(ThemeValidationError):
        store.load_theme("invalid")

    claims_builtin = _theme_data("claims", "Claims", built_in=True)
    (folder / "claims.json").write_text(json.dumps(claims_builtin), encoding="utf-8")
    with pytest.raises(ProtectedThemeError):
        store.load_theme("claims")

    mismatched = _theme_data("other-id", "Other")
    (folder / "mismatch.json").write_text(json.dumps(mismatched), encoding="utf-8")
    with pytest.raises(ThemeValidationError):
        store.load_theme("mismatch")

    with pytest.raises(ThemeValidationError):
        store.load_theme("../evil")
    with pytest.raises(ThemeNotFoundError):
        store.load_theme("missing")


def test_store_finds_and_migrates_legacy_v1_0_c_files(tmp_path: Path) -> None:
    folder = tmp_path / "themes"
    store = ThemeStore(folder)
    legacy = _theme_data("legacy-theme", "Legacy Theme", author="Old Author")
    _write_json(folder / "old-file-name.json", legacy)

    assert store.exists("legacy-theme") is True
    loaded = store.load_theme("legacy-theme")
    assert loaded.id == "legacy-theme"
    assert loaded.metadata["author"] == "Old Author"
    result = store.load_themes()
    assert [theme.id for theme in result.themes] == ["legacy-theme"]

    updated = loaded.with_colors({"primary": "#112233"})
    store.save_theme(updated, overwrite=True)

    assert sorted(item.name for item in folder.iterdir()) == ["legacy-theme.json"]
    assert store.load_theme("legacy-theme").colors[SemanticToken.PRIMARY] == "#112233"
    assert store.load_theme("legacy-theme").metadata["author"] == "Old Author"
    assert [theme.id for theme in store.load_themes().themes] == ["legacy-theme"]


# -- Manager integration ------------------------------------------------------


def test_manager_unregister_theme() -> None:
    manager = ThemeManager()
    manager.register_theme(_theme_data("memory-theme", "Memory"))
    manager.set_active_theme("memory-theme")

    manager.unregister_theme("memory-theme")

    assert "memory-theme" not in manager.theme_ids()
    assert manager.active_theme_id == "dark"
    with pytest.raises(UnknownThemeError):
        manager.get_theme("memory-theme")
    with pytest.raises(UnknownThemeError):
        manager.unregister_theme("memory-theme")
    for builtin_id in ("light", "dark", "pure-black", "default-dark"):
        with pytest.raises(ProtectedThemeError):
            manager.unregister_theme(builtin_id)
    assert manager.theme_ids() == ["light", "dark", "pure-black"]


# -- Customizer save and update -----------------------------------------------


def test_save_new_theme_writes_json_and_survives_restart(user_paths: AppPaths) -> None:
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())
    customizer.start_new_theme(
        theme_id="ocean",
        name="Ocean",
        description="Deep blue theme",
        base_color="#1D4ED8",
    )
    customizer.set_token("primary", "#55AAFF")

    saved = customizer.save_theme()

    assert customizer.is_editing is True
    assert customizer.has_unsaved_changes is False
    assert customizer.get_preview_data().is_new is False
    path = _themes_dir(user_paths) / "ocean.json"
    assert _folder_names(user_paths) == ["ocean.json"]
    data = _read_json(path)
    assert data["format_version"] == 1
    assert data["id"] == "ocean"
    assert data["name"] == "Ocean"
    assert data["description"] == "Deep blue theme"
    assert data["category"] == "custom"
    assert data["built_in"] is False
    assert set(data["colors"]) == {token.value for token in REQUIRED_TOKENS}
    assert data["colors"]["primary"] == "#55AAFF"
    assert data[METADATA_CREATED_AT] == FIRST_STAMP
    assert data[METADATA_MODIFIED_AT] == FIRST_STAMP
    assert METADATA_TEMPLATE_ID not in data
    assert saved.id == "ocean"
    assert saved.built_in is False
    assert validate_theme(saved) == saved
    assert themes.get_theme("ocean") == saved
    assert "ocean" in themes.theme_ids()

    restarted = _make_themes(user_paths)
    assert restarted.warnings == []
    assert restarted.get_theme("ocean") == saved
    assert restarted.get_theme("ocean").colors[SemanticToken.PRIMARY] == "#55AAFF"
    restarted.set_active_theme("ocean")

    third = _make_themes(user_paths)
    assert third.active_theme_id == "ocean"
    assert third.get_active_theme() == saved
    assert third.get_color("primary") == "#55AAFF"
    assert _read_json(user_paths.settings_file)["appearance"]["theme"] == "ocean"


def test_update_existing_theme_keeps_created_at_and_unknown_metadata(
    user_paths: AppPaths,
) -> None:
    clock = _Clock()
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=clock)
    customizer.import_theme(
        _theme_data("ocean", "Ocean", author="Tester", created_at="2025-05-06T07:08:09+00:00")
    )
    clock.advance(hours=2)
    editor = ThemeCustomizer(themes, clock=clock)
    editor.load_for_editing("ocean")
    editor.set_token("primary", "#123456")
    editor.set_name("Ocean Updated")

    saved = editor.save_theme()

    path = _themes_dir(user_paths) / "ocean.json"
    data = _read_json(path)
    assert data["name"] == "Ocean Updated"
    assert data["colors"]["primary"] == "#123456"
    assert data["author"] == "Tester"
    assert data[METADATA_CREATED_AT] == "2025-05-06T07:08:09+00:00"
    assert data[METADATA_MODIFIED_AT] == "2026-01-02T05:04:05+00:00"
    assert saved.metadata["author"] == "Tester"
    assert saved.metadata[METADATA_CREATED_AT] == "2025-05-06T07:08:09+00:00"
    assert saved.metadata[METADATA_MODIFIED_AT] == "2026-01-02T05:04:05+00:00"
    assert _folder_names(user_paths) == ["ocean.json"]
    assert editor.has_unsaved_changes is False
    assert themes.get_theme("ocean") == saved
    assert _make_themes(user_paths).get_theme("ocean") == saved


def test_save_new_theme_refuses_an_id_that_appeared_meanwhile(
    user_paths: AppPaths,
) -> None:
    themes = _make_themes(user_paths)
    clock = _Clock()
    customizer = ThemeCustomizer(themes, clock=clock)
    customizer.start_new_theme(theme_id="race", name="Race Candidate")
    customizer.set_token("primary", "#101010")

    other = ThemeCustomizer(themes, clock=clock)
    other.import_theme(_theme_data("race", "Race Winner"))
    path = _themes_dir(user_paths) / "race.json"
    winner_bytes = path.read_bytes()

    with pytest.raises(ThemeExistsError) as caught:
        customizer.save_theme()

    assert "already exists" in str(caught.value)
    assert path.read_bytes() == winner_bytes
    assert customizer.is_editing is True
    assert customizer.has_unsaved_changes is True
    assert customizer.get_preview_data().is_new is True
    assert customizer.get_token("primary") == "#101010"
    assert themes.get_theme("race").name == "Race Winner"
    assert _folder_names(user_paths) == ["race.json"]


def test_save_failure_keeps_session_and_original_file(
    user_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    themes = _make_themes(user_paths)
    clock = _Clock()
    seed = ThemeCustomizer(themes, clock=clock)
    seed.import_theme(_theme_data("ocean", "Ocean"))
    path = _themes_dir(user_paths) / "ocean.json"
    original_bytes = path.read_bytes()
    editor = ThemeCustomizer(themes, clock=clock)
    editor.load_for_editing("ocean")
    editor.set_token("primary", "#FF0000")
    assert editor.theme_store is not None

    def _fail_save(theme: object, *, overwrite: bool = False) -> Path:
        raise ThemeStorageError("Cannot write the theme file.", details="test failure")

    monkeypatch.setattr(editor.theme_store, "save_theme", _fail_save)
    with pytest.raises(ThemeStorageError):
        editor.save_theme()

    assert path.read_bytes() == original_bytes
    assert editor.is_editing is True
    assert editor.has_unsaved_changes is True
    assert editor.get_token("primary") == "#FF0000"
    assert editor.get_preview_data().is_new is False
    assert themes.get_theme("ocean").name == "Ocean"
    monkeypatch.undo()

    saved = editor.save_theme()
    assert saved.colors[SemanticToken.PRIMARY] == "#FF0000"
    assert editor.has_unsaved_changes is False
    assert _read_json(path)["colors"]["primary"] == "#FF0000"


def test_save_failure_for_new_theme_keeps_it_new(
    user_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())
    customizer.start_new_theme(theme_id="fresh", name="Fresh")
    customizer.set_token("primary", "#123456")
    assert customizer.theme_store is not None

    def _fail_save(theme: object, *, overwrite: bool = False) -> Path:
        raise ThemeStorageError("Cannot write the theme file.", details="test failure")

    monkeypatch.setattr(customizer.theme_store, "save_theme", _fail_save)
    with pytest.raises(ThemeStorageError):
        customizer.save_theme()

    assert customizer.has_unsaved_changes is True
    assert customizer.get_preview_data().is_new is True
    assert _folder_names(user_paths) == []
    assert "fresh" not in themes.theme_ids()
    monkeypatch.undo()

    saved = customizer.save_theme()
    assert saved.id == "fresh"
    assert customizer.get_preview_data().is_new is False
    assert _folder_names(user_paths) == ["fresh.json"]
    assert themes.get_theme("fresh") == saved


def test_duplicate_display_names_are_allowed(user_paths: AppPaths) -> None:
    themes = _make_themes(user_paths)
    clock = _Clock()
    first = ThemeCustomizer(themes, clock=clock)
    first.start_new_theme(theme_id="alpha", name="Same Name")
    first.save_theme()
    clock.advance(minutes=1)
    second = ThemeCustomizer(themes, clock=clock)
    second.start_new_theme(theme_id="beta", name="Same Name")
    second.save_theme()

    assert _folder_names(user_paths) == ["alpha.json", "beta.json"]
    customizer = ThemeCustomizer(themes)
    listed = customizer.list_custom_themes()
    assert [theme.id for theme in listed] == ["alpha", "beta"]
    assert [theme.name for theme in listed] == ["Same Name", "Same Name"]
    assert themes.get_theme("alpha").name == themes.get_theme("beta").name == "Same Name"


# -- Duplicate, rename and delete ---------------------------------------------


def test_duplicate_theme_from_builtin_and_custom(user_paths: AppPaths) -> None:
    themes = _make_themes(user_paths)
    clock = _Clock()
    customizer = ThemeCustomizer(themes, clock=clock)

    copy = customizer.duplicate_theme("pure-black")

    assert copy.id == "pure-black-copy"
    assert copy.name == "Pure Black Mode Copy"
    assert copy.built_in is False
    assert copy.category is ThemeCategory.CUSTOM
    assert copy.colors == PURE_BLACK_THEME.colors
    assert copy.metadata[METADATA_TEMPLATE_ID] == "pure-black"
    assert copy.metadata[METADATA_CREATED_AT] == FIRST_STAMP
    assert copy.metadata[METADATA_MODIFIED_AT] == FIRST_STAMP
    assert _folder_names(user_paths) == ["pure-black-copy.json"]
    assert themes.get_theme("pure-black") is PURE_BLACK_THEME
    assert themes.get_theme("pure-black-copy") == copy

    second = customizer.duplicate_theme("pure-black")
    assert second.id == "pure-black-copy-2"
    assert second.name == "Pure Black Mode Copy"
    assert _read_json(_themes_dir(user_paths) / "pure-black-copy-2.json")["template_id"] == "pure-black"

    seed = ThemeCustomizer(themes, clock=clock)
    original = seed.import_theme(_theme_data("ocean", "Ocean", author="Tester"))
    original_bytes = (_themes_dir(user_paths) / "ocean.json").read_bytes()
    clock.advance(minutes=5)

    named = customizer.duplicate_theme("ocean", new_id="Sea", new_name="Sea Theme")

    assert named.id == "sea"
    assert named.name == "Sea Theme"
    assert named.description == original.description
    assert named.colors == original.colors
    assert named.metadata[METADATA_TEMPLATE_ID] == "ocean"
    assert named.metadata["author"] == "Tester"
    assert named.metadata[METADATA_CREATED_AT] == "2026-01-02T03:09:05+00:00"
    assert (_themes_dir(user_paths) / "ocean.json").read_bytes() == original_bytes
    assert themes.get_theme("ocean") == original
    assert themes.get_theme("sea") == named

    with pytest.raises(ProtectedThemeError):
        customizer.duplicate_theme("ocean", new_id="dark")
    with pytest.raises(ProtectedThemeError):
        customizer.duplicate_theme("ocean", new_id="default-light")
    with pytest.raises(ThemeExistsError):
        customizer.duplicate_theme("ocean", new_id="sea")
    with pytest.raises(ThemeValidationError):
        customizer.duplicate_theme("ocean", new_id="Bad Id")
    with pytest.raises(ThemeValidationError):
        customizer.duplicate_theme("ocean", new_name="")
    with pytest.raises(UnknownThemeError):
        customizer.duplicate_theme("ghost")
    assert _folder_names(user_paths) == [
        "ocean.json",
        "pure-black-copy-2.json",
        "pure-black-copy.json",
        "sea.json",
    ]


def test_rename_theme_name_and_identifier(user_paths: AppPaths) -> None:
    clock = _Clock()
    themes = _make_themes(user_paths)
    seed = ThemeCustomizer(themes, clock=clock)
    seed.import_theme(
        _theme_data("ocean", "Ocean", author="Tester", created_at="2025-01-01T00:00:00+00:00")
    )
    customizer = ThemeCustomizer(themes, clock=clock)
    clock.advance(hours=1)

    renamed = customizer.rename_theme("ocean", "  Ocean Blue  ")

    path = _themes_dir(user_paths) / "ocean.json"
    data = _read_json(path)
    assert renamed.id == "ocean"
    assert renamed.name == "Ocean Blue"
    assert data["name"] == "Ocean Blue"
    assert data["author"] == "Tester"
    assert data[METADATA_CREATED_AT] == "2025-01-01T00:00:00+00:00"
    assert data[METADATA_MODIFIED_AT] == "2026-01-02T04:04:05+00:00"
    assert themes.get_theme("ocean").name == "Ocean Blue"
    assert _folder_names(user_paths) == ["ocean.json"]

    clock.advance(hours=1)
    moved = customizer.rename_theme("ocean", "Ocean Renamed", new_id="Ocean_V2")

    new_path = _themes_dir(user_paths) / "ocean_v2.json"
    assert moved.id == "ocean_v2"
    assert moved.name == "Ocean Renamed"
    assert new_path.exists() is True
    assert path.exists() is False
    data = _read_json(new_path)
    assert data["id"] == "ocean_v2"
    assert data["name"] == "Ocean Renamed"
    assert data["author"] == "Tester"
    assert data[METADATA_CREATED_AT] == "2025-01-01T00:00:00+00:00"
    assert data[METADATA_MODIFIED_AT] == "2026-01-02T05:04:05+00:00"
    assert themes.get_theme("ocean_v2") == moved
    with pytest.raises(UnknownThemeError):
        themes.get_theme("ocean")
    assert _make_themes(user_paths).get_theme("ocean_v2") == moved

    # A custom theme may share a display name with another theme.
    shared = customizer.rename_theme("ocean_v2", "Pure Black Mode Copy")
    assert shared.name == "Pure Black Mode Copy"

    for builtin_id in ("light", "dark", "pure-black", "default-dark"):
        with pytest.raises(ProtectedThemeError):
            customizer.rename_theme(builtin_id, "Renamed")
    with pytest.raises(ThemeNotFoundError):
        customizer.rename_theme("ghost", "Ghost")
    with pytest.raises(ThemeValidationError):
        customizer.rename_theme("ocean_v2", "")
    with pytest.raises(ThemeValidationError):
        customizer.rename_theme("ocean_v2", "x" * 81)
    with pytest.raises(ThemeValidationError):
        customizer.rename_theme("ocean_v2", "Valid", new_id="Bad Id")
    with pytest.raises(ProtectedThemeError):
        customizer.rename_theme("ocean_v2", "Valid", new_id="pure-black")
    with pytest.raises(ProtectedThemeError):
        customizer.rename_theme("ocean_v2", "Valid", new_id="default-dark")
    assert themes.get_theme("pure-black") is PURE_BLACK_THEME
    assert _folder_names(user_paths) == ["ocean_v2.json"]


def test_rename_theme_refuses_an_existing_identifier(user_paths: AppPaths) -> None:
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())
    customizer.import_theme(_theme_data("first", "First"))
    customizer.import_theme(_theme_data("second", "Second"))
    first_bytes = (_themes_dir(user_paths) / "first.json").read_bytes()
    second_bytes = (_themes_dir(user_paths) / "second.json").read_bytes()

    with pytest.raises(ThemeExistsError):
        customizer.rename_theme("first", "Moved", new_id="second")

    assert (_themes_dir(user_paths) / "first.json").read_bytes() == first_bytes
    assert (_themes_dir(user_paths) / "second.json").read_bytes() == second_bytes
    assert set(_folder_names(user_paths)) == {"first.json", "second.json"}
    assert themes.get_theme("first").name == "First"
    assert themes.get_theme("second").name == "Second"


def test_rename_theme_session_follows_or_refuses_unsaved_changes(
    user_paths: AppPaths,
) -> None:
    themes = _make_themes(user_paths)
    clock = _Clock()
    seed = ThemeCustomizer(themes, clock=clock)
    seed.import_theme(_theme_data("ocean", "Ocean"))
    editor = ThemeCustomizer(themes, clock=clock)
    editor.load_for_editing("ocean")
    editor.set_token("primary", "#123456")

    with pytest.raises(ThemeCustomizerError):
        editor.rename_theme("ocean", "Ocean Two")
    assert themes.get_theme("ocean").name == "Ocean"
    editor.cancel_editing()

    editor.load_for_editing("ocean")
    clock.advance(minutes=1)
    renamed = editor.rename_theme("ocean", "Ocean Two", new_id="ocean-v2")

    assert editor.theme_id == renamed.id == "ocean-v2"
    assert editor.name == renamed.name == "Ocean Two"
    assert editor.has_unsaved_changes is False
    assert editor.get_current_theme() == renamed
    assert editor.reset_theme() == renamed


def test_rename_theme_rolls_back_when_the_old_file_cannot_be_removed(
    user_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())
    customizer.import_theme(_theme_data("ocean", "Ocean"))
    old_path = _themes_dir(user_paths) / "ocean.json"
    original_bytes = old_path.read_bytes()
    store = customizer.theme_store
    assert store is not None
    original_delete = store.delete_theme

    def _flaky_delete(theme_id: str) -> None:
        if theme_id == "ocean":
            raise ThemeStorageError("Theme file ocean.json cannot be deleted.", details="locked")
        original_delete(theme_id)

    monkeypatch.setattr(store, "delete_theme", _flaky_delete)
    with pytest.raises(ThemeStorageError):
        customizer.rename_theme("ocean", "Ocean Moved", new_id="ocean-moved")

    assert old_path.read_bytes() == original_bytes
    assert _folder_names(user_paths) == ["ocean.json"]
    assert themes.get_theme("ocean").name == "Ocean"
    with pytest.raises(UnknownThemeError):
        themes.get_theme("ocean-moved")


def test_delete_theme_and_protection(user_paths: AppPaths) -> None:
    themes = _make_themes(user_paths)
    clock = _Clock()
    customizer = ThemeCustomizer(themes, clock=clock)
    customizer.import_theme(_theme_data("ocean", "Ocean"))
    customizer.import_theme(_theme_data("forest", "Forest"))
    path = _themes_dir(user_paths) / "ocean.json"

    customizer.delete_theme("ocean")

    assert path.exists() is False
    assert _folder_names(user_paths) == ["forest.json"]
    with pytest.raises(UnknownThemeError):
        themes.get_theme("ocean")
    assert [theme.id for theme in customizer.list_custom_themes()] == ["forest"]
    with pytest.raises(ThemeNotFoundError):
        customizer.delete_theme("ocean")

    forest_bytes = (_themes_dir(user_paths) / "forest.json").read_bytes()
    for builtin_id in ("light", "dark", "pure-black", "default-light", "default-dark"):
        with pytest.raises(ProtectedThemeError):
            customizer.delete_theme(builtin_id)
    assert themes.get_theme("pure-black") is PURE_BLACK_THEME
    assert themes.get_theme("light") is not None
    assert themes.get_theme("dark").id == "dark"
    assert (_themes_dir(user_paths) / "forest.json").read_bytes() == forest_bytes
    assert _folder_names(user_paths) == ["forest.json"]


def test_delete_theme_when_editing_turns_session_into_a_new_theme(
    user_paths: AppPaths,
) -> None:
    themes = _make_themes(user_paths)
    clock = _Clock()
    seed = ThemeCustomizer(themes, clock=clock)
    seed.import_theme(_theme_data("ocean", "Ocean"))
    editor = ThemeCustomizer(themes, clock=clock)
    editor.load_for_editing("ocean")
    colours = dict(editor.get_preview_data().colors)

    editor.delete_theme("ocean")

    assert editor.is_editing is True
    assert editor.has_unsaved_changes is True
    assert editor.get_preview_data().is_new is True
    assert dict(editor.get_preview_data().colors) == colours
    assert _folder_names(user_paths) == []
    saved = editor.save_theme()
    assert saved.id == "ocean"
    assert _folder_names(user_paths) == ["ocean.json"]


def test_delete_theme_permission_error_keeps_the_file(
    user_paths: AppPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())
    customizer.import_theme(_theme_data("ocean", "Ocean"))
    path = _themes_dir(user_paths) / "ocean.json"
    assert customizer.theme_store is not None

    def _deny_unlink(self: Path, *args: Any, **kwargs: Any) -> None:
        raise PermissionError("access denied")

    monkeypatch.setattr(theme_storage.Path, "unlink", _deny_unlink)
    with pytest.raises(ThemeStorageError) as caught:
        customizer.delete_theme("ocean")

    assert "cannot be deleted" in str(caught.value)
    assert path.exists() is True
    assert themes.get_theme("ocean").name == "Ocean"


# -- Import and export --------------------------------------------------------


def test_export_and_import_roundtrip(user_paths: AppPaths, tmp_path: Path) -> None:
    clock = _Clock()
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=clock)
    first = customizer.import_theme(
        _theme_data(
            "ocean",
            "Ocean",
            description="Deep blue theme",
            author="Tester",
            created_at="2025-05-06T07:08:09+00:00",
        )
    )
    assert first.metadata[METADATA_CREATED_AT] == "2025-05-06T07:08:09+00:00"
    assert first.metadata[METADATA_MODIFIED_AT] == FIRST_STAMP
    assert first.metadata["author"] == "Tester"

    export_path = tmp_path / "exports" / "nested" / "ocean-theme.json"
    written = customizer.export_theme("ocean", export_path)

    assert written == export_path
    assert export_path.exists() is True
    exported = _read_json(export_path)
    assert exported["format_version"] == 1
    assert exported["id"] == "ocean"
    assert exported["name"] == "Ocean"
    assert exported["description"] == "Deep blue theme"
    assert exported["category"] == "custom"
    assert exported["built_in"] is False
    assert exported["colors"] == {
        token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS
    }
    assert exported["author"] == "Tester"
    assert exported[METADATA_CREATED_AT] == "2025-05-06T07:08:09+00:00"
    assert exported[METADATA_MODIFIED_AT] == FIRST_STAMP
    assert not any(path.name.endswith(".tmp") for path in export_path.parent.iterdir())

    original_bytes = export_path.read_bytes()
    with pytest.raises(ThemeExistsError):
        customizer.export_theme("ocean", export_path)
    assert export_path.read_bytes() == original_bytes
    customizer.export_theme("ocean", export_path, overwrite=True)
    data = _read_json(export_path)
    data["colors"]["primary"] = "#123456"
    _write_json(export_path, data)
    customizer.export_theme("ocean", export_path, overwrite=True)
    assert _read_json(export_path)["colors"]["primary"] == "#FFFFFF"

    export_dir = tmp_path / "exports-dir"
    export_dir.mkdir()
    in_dir = customizer.export_theme("ocean", export_dir)
    assert in_dir == export_dir / "ocean.json"
    assert _read_json(in_dir)["id"] == "ocean"

    with pytest.raises(UnknownThemeError):
        customizer.export_theme("ghost", tmp_path / "ghost.json")
    in_root = customizer.export_theme("ocean", tmp_path)
    assert in_root == tmp_path / "ocean.json"
    assert _read_json(in_root)["id"] == "ocean"
    with pytest.raises(ThemeExistsError):
        customizer.export_theme("ocean", tmp_path)
    clean_dir = tmp_path / "clean-dir"
    clean_dir.mkdir()
    with pytest.raises(UnknownThemeError):
        customizer.export_theme("missing", clean_dir)

    # Import the exported file again under a new identifier and name.
    clock.advance(days=1)
    imported = customizer.import_theme(export_path, new_id="ocean-imported", new_name="Ocean Imported")
    assert imported.id == "ocean-imported"
    assert imported.name == "Ocean Imported"
    assert imported.description == "Deep blue theme"
    assert imported.colors == first.colors
    assert imported.metadata["author"] == "Tester"
    assert imported.metadata[METADATA_CREATED_AT] == "2025-05-06T07:08:09+00:00"
    assert imported.metadata[METADATA_MODIFIED_AT] == "2026-01-03T03:04:05+00:00"
    assert _read_json(_themes_dir(user_paths) / "ocean-imported.json")["id"] == "ocean-imported"
    assert themes.get_theme("ocean-imported") == imported

    # Importing the same file again is refused and keeps the existing file.
    existing_bytes = (_themes_dir(user_paths) / "ocean.json").read_bytes()
    with pytest.raises(ThemeExistsError):
        customizer.import_theme(export_path)
    assert (_themes_dir(user_paths) / "ocean.json").read_bytes() == existing_bytes

    # overwrite=True updates the existing custom theme.
    override = customizer.import_theme(export_path, overwrite=True, new_name="Ocean Replaced")
    assert override.id == "ocean"
    assert override.name == "Ocean Replaced"
    assert themes.get_theme("ocean").name == "Ocean Replaced"
    assert _read_json(_themes_dir(user_paths) / "ocean.json")["name"] == "Ocean Replaced"

    # Duplicate display names are allowed for imported themes.
    same_name = customizer.import_theme(export_path, new_id="ocean-third", new_name="Ocean Replaced")
    assert same_name.name == "Ocean Replaced"
    assert _folder_names(user_paths) == [
        "ocean-imported.json",
        "ocean-third.json",
        "ocean.json",
    ]

    # Deleting the original and importing it again restores it.
    customizer.delete_theme("ocean")
    restored = customizer.import_theme(export_path)
    assert restored.id == "ocean"
    assert restored.name == "Ocean"
    assert restored.colors == first.colors
    assert restored.metadata["author"] == "Tester"
    assert _make_themes(user_paths).get_theme("ocean").colors == first.colors


def test_export_builtin_theme_is_protected_on_import(user_paths: AppPaths, tmp_path: Path) -> None:
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())

    path = customizer.export_theme("pure-black", tmp_path / "pure-black.json")

    data = _read_json(path)
    assert data["id"] == "pure-black"
    assert data["built_in"] is True
    assert data["colors"] == {
        token.value: PURE_BLACK_THEME.colors[token] for token in REQUIRED_TOKENS
    }
    with pytest.raises(ProtectedThemeError):
        customizer.import_theme(path)
    with pytest.raises(ProtectedThemeError):
        customizer.import_theme(path, new_id="my-pure-black", overwrite=True)
    assert _folder_names(user_paths) == []
    assert themes.get_theme("pure-black") is PURE_BLACK_THEME


def test_import_from_mapping_validation_and_errors(
    user_paths: AppPaths, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = _Clock()
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=clock)

    imported = customizer.import_theme(_theme_data("mapped", "Mapped", author="Direct"))

    assert imported.id == "mapped"
    assert imported.built_in is False
    assert imported.category is ThemeCategory.CUSTOM
    assert imported.metadata["author"] == "Direct"
    assert imported.metadata[METADATA_CREATED_AT] == FIRST_STAMP
    assert imported.metadata[METADATA_MODIFIED_AT] == FIRST_STAMP
    assert _read_json(_themes_dir(user_paths) / "mapped.json")["author"] == "Direct"

    # Reserved identifier without a new identifier is refused.
    with pytest.raises(ProtectedThemeError):
        customizer.import_theme(_theme_data("dark", "Fake Dark"))
    with pytest.raises(ProtectedThemeError):
        customizer.import_theme(_theme_data("default-dark", "Fake Alias"))
    with pytest.raises(ProtectedThemeError):
        customizer.import_theme(_theme_data("pure-black", "Fake Black"), overwrite=True)
    # With a new custom identifier a theme based on a built-in works.
    remapped = customizer.import_theme(_theme_data("dark", "Made From Dark"), new_id="from-dark")
    assert remapped.id == "from-dark"
    assert remapped.name == "Made From Dark"
    assert themes.get_theme("dark") is DARK_THEME

    with pytest.raises(ProtectedThemeError):
        customizer.import_theme(_theme_data("claims", "Claims", built_in=True))
    with pytest.raises(ProtectedThemeError):
        customizer.import_theme(_theme_data("claims", "Claims", built_in=True), new_id="claims-2")
    with pytest.raises(ThemeValidationError):
        customizer.import_theme(_theme_data("bad", "Bad"), new_id="Bad Id")
    with pytest.raises(ThemeValidationError):
        customizer.import_theme(_theme_data("bad", "Bad"), new_name="")
    with pytest.raises(ThemeValidationError):
        customizer.import_theme(123)  # type: ignore[arg-type]

    invalid_theme = _theme_data("invalid", "Invalid")
    del invalid_theme["colors"]["warning"]
    with pytest.raises(ThemeValidationError):
        customizer.import_theme(invalid_theme)
    invalid_colour = _theme_data("invalid-colour", "Invalid Colour")
    invalid_colour["colors"]["background"] = "blue"
    with pytest.raises(ThemeValidationError):
        customizer.import_theme(invalid_colour)

    with pytest.raises(ThemeStorageError):
        customizer.import_theme(tmp_path / "does-not-exist.json")
    broken_json = tmp_path / "broken.json"
    broken_json.write_text("{ not valid json", encoding="utf-8")
    with pytest.raises(ThemeStorageError) as caught:
        customizer.import_theme(broken_json)
    assert "not valid JSON" in str(caught.value)
    not_object = tmp_path / "array.json"
    not_object.write_text(json.dumps(["not", "an", "object"]), encoding="utf-8")
    with pytest.raises(ThemeValidationError):
        customizer.import_theme(not_object)
    folder_without_permission = tmp_path / "blocked.json"
    folder_without_permission.mkdir()
    with pytest.raises(ThemeStorageError):
        customizer.import_theme(folder_without_permission)

    # A file that cannot be read reports a storage error.
    unreadable = tmp_path / "unreadable.json"
    unreadable.write_text(json.dumps(_theme_data("unreadable", "Unreadable")), encoding="utf-8")

    def _deny_read(self: Path, *args: Any, **kwargs: Any) -> str:
        raise PermissionError("access denied")

    monkeypatch.setattr(Path, "read_text", _deny_read)
    with pytest.raises(ThemeStorageError) as caught:
        customizer.import_theme(unreadable)
    assert "cannot be read" in str(caught.value)
    monkeypatch.undo()
    assert unreadable.exists()

    names = _folder_names(user_paths)
    assert "mapped.json" in names
    assert "from-dark.json" in names
    assert not any(name in {"bad.json", "invalid.json", "invalid-colour.json", "claims.json"} for name in names)
    assert themes.get_theme("dark") is DARK_THEME
    assert customizer.list_custom_themes() == sorted(
        customizer.list_custom_themes(), key=lambda theme: (theme.name.lower(), theme.id)
    )


def test_imported_theme_without_timestamps_gets_both(user_paths: AppPaths) -> None:
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())

    imported = customizer.import_theme(_theme_data("plain", "Plain"))

    assert imported.metadata[METADATA_CREATED_AT] == FIRST_STAMP
    assert imported.metadata[METADATA_MODIFIED_AT] == FIRST_STAMP
    assert METADATA_TEMPLATE_ID not in imported.metadata
    assert themes.get_theme("plain") == imported


# -- Compatibility with Version 1.0-C theme files -----------------------------


def test_version_1_0_c_theme_file_loads_and_can_be_edited_and_saved(
    user_paths: AppPaths,
) -> None:
    legacy_data = _theme_data("legacy-theme", "Legacy Theme", author="Version One")
    legacy_data["category"] = "dark"
    legacy_data["colors"]["primary"] = "#112233"
    legacy_file = _write_theme_file(user_paths, "legacy-file.json", legacy_data)

    themes = _make_themes(user_paths)
    assert themes.warnings == []
    loaded = themes.get_theme("legacy-theme")
    assert loaded.name == "Legacy Theme"
    assert loaded.category is ThemeCategory.DARK
    assert loaded.metadata["author"] == "Version One"
    assert loaded.colors[SemanticToken.PRIMARY] == "#112233"
    assert _folder_names(user_paths) == ["legacy-file.json"]

    clock = _Clock()
    customizer = ThemeCustomizer(themes, clock=clock)
    editing = customizer.load_for_editing("legacy-theme")
    assert editing.id == "legacy-theme"
    assert customizer.has_unsaved_changes is False
    current = customizer.get_current_theme()
    assert current.metadata["author"] == "Version One"
    assert current.metadata[METADATA_CREATED_AT] == FIRST_STAMP
    assert current.metadata[METADATA_MODIFIED_AT] == FIRST_STAMP

    customizer.set_token("primary", "#445566")
    customizer.set_description("Edited legacy theme")
    clock.advance(minutes=30)
    saved = customizer.save_theme()

    assert _folder_names(user_paths) == ["legacy-theme.json"]
    assert legacy_file.exists() is False
    path = _themes_dir(user_paths) / "legacy-theme.json"
    data = _read_json(path)
    assert data["id"] == "legacy-theme"
    assert data["description"] == "Edited legacy theme"
    assert data["category"] == "dark"
    assert data["colors"]["primary"] == "#445566"
    assert data["author"] == "Version One"
    assert data[METADATA_CREATED_AT] == FIRST_STAMP
    assert data[METADATA_MODIFIED_AT] == "2026-01-02T03:34:05+00:00"
    assert themes.get_theme("legacy-theme") == saved

    restarted = _make_themes(user_paths)
    assert restarted.warnings == []
    assert restarted.get_theme("legacy-theme") == saved
    assert restarted.get_theme("legacy-theme").metadata["author"] == "Version One"
    assert restarted.theme_ids() == ["light", "dark", "pure-black", "legacy-theme"]


def test_version_1_0_c_file_with_standard_name_is_migrated_on_save(
    user_paths: AppPaths,
) -> None:
    legacy_data = _theme_data("plain-legacy", "Plain Legacy")
    del legacy_data["category"]
    _write_theme_file(user_paths, "plain-legacy.json", legacy_data)
    themes = _make_themes(user_paths)
    customizer = ThemeCustomizer(themes, clock=_Clock())

    customizer.load_for_editing("plain-legacy")
    saved = customizer.save_theme()

    data = _read_json(_themes_dir(user_paths) / "plain-legacy.json")
    assert data["category"] == "custom"
    assert data[METADATA_CREATED_AT] == FIRST_STAMP
    assert data[METADATA_MODIFIED_AT] == FIRST_STAMP
    assert saved.id == "plain-legacy"
    assert _make_themes(user_paths).get_theme("plain-legacy") == saved


def test_store_and_customizer_errors_are_theme_errors() -> None:
    for error in (
        ThemeStorageError,
        ThemeNotFoundError,
        ThemeExistsError,
        ProtectedThemeError,
        ThemeCustomizerError,
    ):
        assert issubclass(error, ThemeError)
