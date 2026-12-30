"""Tests for the database engine, initialization, sessions and schema versions."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import Connection, inspect, select
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.config import ConfigManager
from app.core.errors import DatabaseError, DuplicateRecordError
from app.core.paths import AppPaths
from app.database import (
    CURRENT_SCHEMA_VERSION,
    MIGRATIONS,
    Base,
    Database,
    LibraryItem,
    LibraryStatus,
    MediaType,
    Migration,
    Source,
    Title,
    apply_migrations,
    create_database_engine,
    detect_schema_version,
    initialize_database,
    translate_database_error,
    verify_connection,
)
from tests.conftest import PROJECT_ROOT

EXPECTED_TABLES = {
    "bookmarks",
    "library_items",
    "reading_progress",
    "schema_version",
    "sources",
    "title_sources",
    "titles",
    "user_settings",
    "watch_progress",
}


def _raw_query(database_file: Path, sql: str, parameters: tuple[object, ...] = ()) -> list[tuple[object, ...]]:
    """Run a raw SQL statement with the standard sqlite3 module (test helper)."""
    connection = sqlite3.connect(database_file)
    try:
        rows = connection.execute(sql, parameters).fetchall()
        connection.commit()
        return rows
    finally:
        connection.close()


# -- Engine and connection settings ---------------------------------------------


def test_engine_applies_sqlite_settings_on_every_connection(database_file: Path) -> None:
    database_file.parent.mkdir(parents=True, exist_ok=True)
    engine = create_database_engine(database_file)
    try:
        for _ in range(2):  # a pooled connection and a fresh one
            with engine.connect() as connection:
                assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
                assert connection.exec_driver_sql("PRAGMA journal_mode").scalar().lower() == "wal"
    finally:
        engine.dispose()


def test_verify_connection_succeeds_on_memory_database() -> None:
    engine = create_database_engine(":memory:")
    try:
        verify_connection(engine)
    finally:
        engine.dispose()


def test_verify_connection_reports_unopenable_file(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    engine = create_database_engine(blocker / "mediahub.db")
    try:
        with pytest.raises(DatabaseError) as caught:
            verify_connection(engine)
        assert "cannot be opened" in str(caught.value)
    finally:
        engine.dispose()


# -- Creating and opening databases -----------------------------------------------


def test_initialize_creates_database_file_and_schema(database_file: Path) -> None:
    database = Database(database_file)
    try:
        assert not database.is_initialized
        assert not database_file.exists()
        with pytest.raises(DatabaseError):
            _ = database.schema_version

        version = database.initialize()

        assert version == CURRENT_SCHEMA_VERSION
        assert database.schema_version == CURRENT_SCHEMA_VERSION
        assert database.is_initialized
        assert database_file.is_file()
    finally:
        database.close()


def test_initialize_creates_missing_parent_folders(tmp_path: Path) -> None:
    database_file = tmp_path / "deep" / "nested" / "folder" / "mediahub.db"
    database = Database(database_file)
    try:
        database.initialize()
        assert database_file.is_file()
    finally:
        database.close()


def test_initialize_creates_all_expected_tables(database: Database) -> None:
    with database.engine.connect() as connection:
        tables = set(inspect(connection).get_table_names())

    assert EXPECTED_TABLES <= tables
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_initialize_stores_single_schema_version_row(database: Database, database_file: Path) -> None:
    rows = _raw_query(database_file, "SELECT id, version FROM schema_version")

    assert rows == [(1, CURRENT_SCHEMA_VERSION)]


def test_initialize_is_idempotent(database: Database) -> None:
    assert database.initialize() == CURRENT_SCHEMA_VERSION

    with database.session_scope() as session:
        assert session.scalars(select(Title)).all() == []


def test_initialize_does_not_recreate_or_clear_existing_database(database_file: Path) -> None:
    first = Database(database_file)
    try:
        first.initialize()
        with first.session_scope() as session:
            session.add(Title(title="Keep me", media_type=MediaType.ANIME))
    finally:
        first.close()

    second = Database(database_file)
    try:
        assert second.initialize() == CURRENT_SCHEMA_VERSION
        with second.session_scope() as session:
            titles = session.scalars(select(Title)).all()
        assert [title.title for title in titles] == ["Keep me"]
    finally:
        second.close()


def test_in_memory_database_works() -> None:
    database = Database(":memory:")
    try:
        assert database.initialize() == CURRENT_SCHEMA_VERSION
        with database.session_scope() as session:
            session.add(Source(name="Memory source", base_url="https://memory.example/"))
        with database.session_scope() as session:
            assert session.scalars(select(Source.name)).all() == ["Memory source"]
    finally:
        database.close()


def test_reopened_database_enforces_foreign_keys_again(database_file: Path) -> None:
    first = Database(database_file)
    first.initialize()
    first.close()

    second = Database(database_file)
    try:
        second.initialize()
        with second.engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    finally:
        second.close()


# -- Bad paths and files -----------------------------------------------------------


def test_database_path_that_is_a_folder_is_refused(tmp_path: Path) -> None:
    database = Database(tmp_path)
    try:
        with pytest.raises(DatabaseError) as caught:
            database.initialize()
        assert "folder" in str(caught.value)
    finally:
        database.close()


def test_unwritable_database_folder_is_reported(tmp_path: Path) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder", encoding="utf-8")
    database = Database(blocker / "mediahub.db")
    try:
        with pytest.raises(DatabaseError) as caught:
            database.initialize()
        assert "Cannot create the folder" in str(caught.value)
    finally:
        database.close()


def test_corrupt_database_file_is_reported(database_file: Path) -> None:
    database_file.parent.mkdir(parents=True, exist_ok=True)
    database_file.write_bytes(b"this is not a sqlite database " * 20)
    database = Database(database_file)
    try:
        with pytest.raises(DatabaseError) as caught:
            database.initialize()
        assert "damaged" in str(caught.value) or "not a SQLite database" in str(caught.value)
    finally:
        database.close()


def test_foreign_database_is_refused_and_kept_unchanged(tmp_path: Path) -> None:
    database_file = tmp_path / "other-app.sqlite"
    _raw_query(database_file, "CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)")
    _raw_query(database_file, "INSERT INTO notes (body) VALUES ('important note')")

    database = Database(database_file)
    try:
        with pytest.raises(DatabaseError) as caught:
            database.initialize()
        assert "not a MediaHub database" in str(caught.value)
    finally:
        database.close()

    assert _raw_query(database_file, "SELECT body FROM notes") == [("important note",)]
    assert _raw_query(database_file, "SELECT name FROM sqlite_master WHERE type='table'") == [("notes",)]


# -- Sessions -----------------------------------------------------------------------


def test_session_scope_requires_initialization(database_file: Path) -> None:
    database = Database(database_file)
    try:
        with pytest.raises(DatabaseError) as caught:
            with database.session_scope():
                pass
        assert "not initialized" in str(caught.value)
    finally:
        database.close()


def test_session_scope_commits_on_success(database: Database) -> None:
    with database.session_scope() as session:
        session.add(Title(title="Committed title", media_type=MediaType.MOVIE))

    with database.session_scope() as session:
        assert session.scalars(select(Title.title)).all() == ["Committed title"]


def test_session_scope_rolls_back_on_error_and_closes_session(database: Database) -> None:
    captured: dict[str, object] = {}

    with pytest.raises(RuntimeError):
        with database.session_scope() as session:
            captured["session"] = session
            session.add(Title(title="Should vanish", media_type=MediaType.MOVIE))
            session.flush()
            raise RuntimeError("stop here")

    stale_session = captured["session"]
    assert stale_session.in_transaction() is False  # type: ignore[union-attr]
    assert len(stale_session.identity_map) == 0  # type: ignore[union-attr]
    with database.session_scope() as session:
        assert session.scalars(select(Title.title)).all() == []


def test_session_scope_translates_duplicate_error_and_rolls_back(database: Database) -> None:
    with pytest.raises(DuplicateRecordError) as caught:
        with database.session_scope() as session:
            session.add(Source(name="Same name", base_url="https://first.example/"))
            session.add(Source(name="Same name", base_url="https://second.example/"))

    assert "duplicate" in str(caught.value).lower()
    with database.session_scope() as session:
        assert session.scalars(select(Source)).all() == []


def test_session_scope_translates_foreign_key_error(database: Database) -> None:
    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(LibraryItem(title_id=987_654, library_status=LibraryStatus.WATCHLIST))

    assert not isinstance(caught.value, DuplicateRecordError)
    assert "does not exist" in str(caught.value)


def test_session_scope_translates_check_constraint_error(database: Database) -> None:
    with pytest.raises(DatabaseError) as caught:
        with database.session_scope() as session:
            session.add(Title(title="Too good", media_type=MediaType.ANIME, rating=12.0))

    assert "database rule" in str(caught.value)


def test_session_scope_keeps_mediahub_errors_and_rolls_back(database: Database) -> None:
    with pytest.raises(DatabaseError):
        with database.session_scope() as session:
            session.add(Title(title="Must not stay", media_type=MediaType.MOVIE))
            session.flush()
            raise DatabaseError("Inner failure")

    with database.session_scope() as session:
        assert session.scalars(select(Title.title)).all() == []


# -- Error translation ---------------------------------------------------------------


def test_translate_duplicate_key_error() -> None:
    error = IntegrityError("INSERT ...", {}, sqlite3.IntegrityError("UNIQUE constraint failed: sources.name"))

    translated = translate_database_error(error)

    assert isinstance(translated, DuplicateRecordError)
    assert "sources.name" in (translated.details or "")


def test_translate_foreign_key_error() -> None:
    error = IntegrityError("INSERT ...", {}, sqlite3.IntegrityError("FOREIGN KEY constraint failed"))

    translated = translate_database_error(error)

    assert type(translated) is DatabaseError
    assert "does not exist" in str(translated)


def test_translate_not_null_error() -> None:
    error = IntegrityError("INSERT ...", {}, sqlite3.IntegrityError("NOT NULL constraint failed: titles.title"))

    translated = translate_database_error(error)

    assert "required value is missing" in str(translated)


def test_translate_locked_database_error() -> None:
    error = OperationalError("SELECT 1", {}, sqlite3.OperationalError("database is locked"))

    translated = translate_database_error(error)

    assert "busy" in str(translated)


def test_translate_does_not_include_sql_statement() -> None:
    error = OperationalError("SELECT secret_column FROM hidden", {"password": "hunter2"}, sqlite3.OperationalError("no such table: hidden"))

    translated = translate_database_error(error)

    assert "SELECT" not in str(translated)
    assert "hunter2" not in str(translated)
    assert "incomplete" in str(translated)


# -- Schema version detection ---------------------------------------------------


def test_empty_database_has_no_schema_version(tmp_path: Path) -> None:
    engine = create_database_engine(tmp_path / "empty.db")
    try:
        with engine.connect() as connection:
            assert detect_schema_version(connection) is None
    finally:
        engine.dispose()


def test_initialize_database_function_returns_version(database_file: Path) -> None:
    database_file.parent.mkdir(parents=True, exist_ok=True)
    engine = create_database_engine(database_file)
    try:
        assert initialize_database(engine) == CURRENT_SCHEMA_VERSION
        assert initialize_database(engine) == CURRENT_SCHEMA_VERSION
        with engine.connect() as connection:
            assert detect_schema_version(connection) == CURRENT_SCHEMA_VERSION
    finally:
        engine.dispose()


def test_newer_schema_version_is_refused_and_data_is_kept(database_file: Path) -> None:
    first = Database(database_file)
    first.initialize()
    with first.session_scope() as session:
        session.add(Title(title="Future title", media_type=MediaType.NOVEL))
    first.close()
    _raw_query(database_file, "UPDATE schema_version SET version = ? WHERE id = 1", (CURRENT_SCHEMA_VERSION + 5,))

    second = Database(database_file)
    try:
        with pytest.raises(DatabaseError) as caught:
            second.initialize()
        assert "newer version" in str(caught.value)
        assert not second.is_initialized
    finally:
        second.close()

    assert _raw_query(database_file, "SELECT version FROM schema_version") == [(CURRENT_SCHEMA_VERSION + 5,)]
    assert _raw_query(database_file, "SELECT title FROM titles") == [("Future title",)]


def test_missing_version_row_is_refused(database_file: Path) -> None:
    first = Database(database_file)
    first.initialize()
    first.close()
    _raw_query(database_file, "DELETE FROM schema_version")

    second = Database(database_file)
    try:
        with pytest.raises(DatabaseError) as caught:
            second.initialize()
        assert "schema version is missing" in str(caught.value)
    finally:
        second.close()


def test_invalid_version_value_is_refused(database_file: Path) -> None:
    first = Database(database_file)
    first.initialize()
    first.close()
    _raw_query(database_file, "UPDATE schema_version SET version = 0 WHERE id = 1")

    second = Database(database_file)
    try:
        with pytest.raises(DatabaseError) as caught:
            second.initialize()
        assert "not valid" in str(caught.value)
    finally:
        second.close()


def test_incomplete_schema_is_refused(database_file: Path) -> None:
    first = Database(database_file)
    first.initialize()
    first.close()
    _raw_query(database_file, "DROP TABLE bookmarks")

    second = Database(database_file)
    try:
        with pytest.raises(DatabaseError) as caught:
            second.initialize()
        assert "incomplete" in str(caught.value)
        assert "bookmarks" in (caught.value.details or "")
    finally:
        second.close()


# -- Migrations -----------------------------------------------------------------


def _create_step_two(connection: Connection) -> None:
    connection.exec_driver_sql("CREATE TABLE migration_step_two (id INTEGER PRIMARY KEY)")


def _create_step_three(connection: Connection) -> None:
    connection.exec_driver_sql("CREATE TABLE migration_step_three (id INTEGER PRIMARY KEY)")


def _failing_step(connection: Connection) -> None:
    raise RuntimeError("simulated migration problem")


def _invalid_sql_step(connection: Connection) -> None:
    connection.exec_driver_sql("CREATE TABLE")


def test_apply_migrations_runs_pending_steps_in_version_order(database: Database, database_file: Path) -> None:
    migrations = [
        Migration(3, "Step three", _create_step_three),
        Migration(2, "Step two", _create_step_two),
    ]

    with database.engine.connect() as connection:
        result = apply_migrations(connection, 1, target_version=3, migrations=migrations)

    assert result == 3
    assert _raw_query(database_file, "SELECT version FROM schema_version") == [(3,)]
    tables = {row[0] for row in _raw_query(database_file, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"migration_step_two", "migration_step_three"} <= tables


def test_apply_migrations_without_pending_steps_returns_same_version(database: Database) -> None:
    with database.engine.connect() as connection:
        assert apply_migrations(connection, 1, target_version=1, migrations=()) == 1
        assert apply_migrations(connection, 1, migrations=()) == 1


def test_apply_migrations_refuses_downgrade(database: Database) -> None:
    with database.engine.connect() as connection:
        with pytest.raises(DatabaseError) as caught:
            apply_migrations(connection, 2, target_version=1, migrations=())

    assert "downgraded" in str(caught.value)


def test_apply_migrations_refuses_a_gap(database: Database, database_file: Path) -> None:
    migrations = [Migration(3, "Step three", _create_step_three)]

    with database.engine.connect() as connection:
        with pytest.raises(DatabaseError) as caught:
            apply_migrations(connection, 1, target_version=3, migrations=migrations)

    assert "No safe migration path" in str(caught.value)
    assert _raw_query(database_file, "SELECT version FROM schema_version") == [(1,)]
    tables = {row[0] for row in _raw_query(database_file, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert "migration_step_three" not in tables


def test_apply_migrations_rolls_back_everything_on_failure(database: Database, database_file: Path) -> None:
    migrations = [
        Migration(2, "Step two", _create_step_two),
        Migration(3, "Failing step", _failing_step),
    ]

    with database.engine.connect() as connection:
        with pytest.raises(DatabaseError) as caught:
            apply_migrations(connection, 1, target_version=3, migrations=migrations)

    assert "migration" in str(caught.value).lower()
    assert "not changed" in str(caught.value)
    assert "simulated migration problem" in (caught.value.details or "")
    # The first step was rolled back too: same version, no new table.
    assert _raw_query(database_file, "SELECT version FROM schema_version") == [(1,)]
    tables = {row[0] for row in _raw_query(database_file, "SELECT name FROM sqlite_master WHERE type='table'")}
    assert "migration_step_two" not in tables


def test_apply_migrations_rolls_back_on_sql_error(database: Database, database_file: Path) -> None:
    migrations = [Migration(2, "Broken SQL", _invalid_sql_step)]

    with database.engine.connect() as connection:
        with pytest.raises(DatabaseError) as caught:
            apply_migrations(connection, 1, target_version=2, migrations=migrations)

    assert "not changed" in str(caught.value)
    assert _raw_query(database_file, "SELECT version FROM schema_version") == [(1,)]


def test_no_built_in_migrations_exist_for_the_current_version() -> None:
    # Version 1.0-B has no earlier schema.  A future version adds its step here.
    for migration in MIGRATIONS:
        assert migration.version > CURRENT_SCHEMA_VERSION


# -- Database location and configuration integration ------------------------------


def test_database_file_follows_mediahub_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom_home = tmp_path / "portable"
    monkeypatch.setenv("MEDIAHUB_HOME", str(custom_home))
    paths = AppPaths.default(app_root=PROJECT_ROOT)
    manager = ConfigManager(paths)
    manager.load()

    assert manager.database_file == custom_home.resolve() / "data" / "mediahub.db"
    assert not manager.database_file.is_relative_to(PROJECT_ROOT)

    database = Database(manager.database_file)
    try:
        database.initialize()
        assert manager.database_file.is_file()
        assert manager.database_file == custom_home.resolve() / "data" / "mediahub.db"
    finally:
        database.close()


def test_database_file_follows_storage_override(user_paths: AppPaths, tmp_path: Path) -> None:
    custom_data = tmp_path / "custom-data"
    user_paths.settings_file.parent.mkdir(parents=True, exist_ok=True)
    user_paths.settings_file.write_text(
        json.dumps({"storage": {"data_dir": str(custom_data), "database_filename": "library.db"}}),
        encoding="utf-8",
    )
    manager = ConfigManager(user_paths)
    manager.load()

    assert manager.database_file == custom_data / "library.db"

    database = Database(manager.database_file)
    try:
        database.initialize()
        assert (custom_data / "library.db").is_file()
        assert not user_paths.database_file.exists()
    finally:
        database.close()


def test_default_database_is_outside_project_in_user_data_folder() -> None:
    paths = AppPaths.default(app_root=PROJECT_ROOT)

    assert paths.database_file.name == "mediahub.db"
    assert paths.database_file.is_absolute()
    assert not paths.database_file.is_relative_to(PROJECT_ROOT)
