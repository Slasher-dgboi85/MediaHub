"""SQLite engine creation and low-level error translation.

One engine is created for each database file.  The engine applies safe SQLite
settings on every new connection:

* ``PRAGMA foreign_keys = ON`` - the database enforces foreign keys.
* ``PRAGMA journal_mode = WAL`` - readers do not block a writer.
* ``PRAGMA synchronous = NORMAL`` - a good speed and safety balance with WAL.
* ``PRAGMA busy_timeout = 5000`` - wait up to five seconds for a lock.

SQLAlchemy controls transactions itself (``isolation_level = None`` and an
explicit ``BEGIN``).  This makes schema changes transactional too, so a failed
migration can be rolled back without data loss.
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.pool import StaticPool

from app.core.errors import DatabaseError, DuplicateRecordError

logger = logging.getLogger(__name__)

MEMORY_DATABASE = ":memory:"
"""Special database name for a temporary in-memory database."""

_BUSY_TIMEOUT_MS = 5000
_SQLITE_CONNECT_TIMEOUT_SECONDS = 10.0


def create_database_engine(
    database_file: Path | str,
    *,
    echo: bool = False,
    timeout_seconds: float = _SQLITE_CONNECT_TIMEOUT_SECONDS,
) -> Engine:
    """Create a SQLAlchemy engine for a SQLite database file.

    Parameters
    ----------
    database_file:
        Path of the SQLite file, or ``":memory:"`` for a temporary in-memory
        database (used by tests).  The file is not created here; SQLite creates
        it on the first connection.
    echo:
        Log every SQL statement.  Useful for debugging only.
    timeout_seconds:
        How long SQLite waits when the database file is locked.
    """
    if isinstance(database_file, Path):
        database_value = str(database_file.expanduser())
    else:
        database_value = database_file

    url = URL.create("sqlite+pysqlite", database=database_value)
    options: dict[str, object] = {
        "echo": echo,
        "connect_args": {"check_same_thread": False, "timeout": timeout_seconds},
    }
    if database_value == MEMORY_DATABASE:
        # Each connection to ":memory:" would otherwise get its own empty database.
        options["poolclass"] = StaticPool

    engine = create_engine(url, **options)  # type: ignore[arg-type]
    _configure_sqlite(engine)
    return engine


def _configure_sqlite(engine: Engine) -> None:
    """Register the connection and transaction listeners for a SQLite engine."""

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: object, _connection_record: object) -> None:
        # Let SQLAlchemy send BEGIN itself.  This keeps DDL (schema changes)
        # inside transactions, so a failed migration rolls back completely.
        dbapi_connection.isolation_level = None  # type: ignore[attr-defined]
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        try:
            cursor.execute("PRAGMA foreign_keys = ON")
            cursor.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MS}")
            cursor.execute("PRAGMA journal_mode = WAL")
            cursor.execute("PRAGMA synchronous = NORMAL")
        finally:
            cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(connection: object) -> None:
        connection.exec_driver_sql("BEGIN")  # type: ignore[attr-defined]


def verify_connection(engine: Engine) -> None:
    """Check that the database can be reached with a simple query.

    Raises
    ------
    DatabaseError
        When the connection fails (missing folder, no permission, bad file).
    """
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
    except SQLAlchemyError as exc:
        raise translate_database_error(exc) from exc


def translate_database_error(exc: SQLAlchemyError) -> DatabaseError:
    """Convert a SQLAlchemy error into an informative MediaHub error.

    The returned error never contains SQL statements or bound values, only the
    short message from the SQLite driver.
    """
    original = getattr(exc, "orig", None)
    detail = str(original) if original is not None else str(exc)
    lowered = detail.lower()

    if "unique constraint failed" in lowered or "primary key" in lowered:
        return DuplicateRecordError("A duplicate database entry is not allowed.", details=detail)
    if "foreign key constraint failed" in lowered:
        return DatabaseError("The operation refers to a record that does not exist.", details=detail)
    if "check constraint failed" in lowered:
        return DatabaseError("A value was rejected by a database rule.", details=detail)
    if "not null constraint failed" in lowered:
        return DatabaseError("A required value is missing.", details=detail)
    if "file is not a database" in lowered or "malformed" in lowered or "encrypted" in lowered:
        return DatabaseError("The database file is damaged or is not a SQLite database.", details=detail)
    if "unable to open database file" in lowered:
        return DatabaseError("The database file cannot be opened.", details=detail)
    if "database is locked" in lowered or "database is busy" in lowered:
        return DatabaseError("The database is busy. Try again in a moment.", details=detail)
    if "readonly" in lowered:
        return DatabaseError("The database file is read-only.", details=detail)
    if "no such table" in lowered:
        return DatabaseError("The database schema is incomplete.", details=detail)
    if isinstance(exc, OperationalError):
        return DatabaseError("The database cannot be reached.", details=detail)
    return DatabaseError("A database error occurred.", details=detail)
