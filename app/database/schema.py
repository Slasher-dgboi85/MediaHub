"""Database schema creation, version detection and migrations.

Schema versioning
-----------------
The table ``schema_version`` holds exactly one row with the schema version of
the database file.  ``CURRENT_SCHEMA_VERSION`` is the version that this
version of MediaHub expects.

``initialize_database(engine)`` handles four cases:

1. **Empty database** - all tables are created from the models and the schema
   version is set to ``CURRENT_SCHEMA_VERSION``.
2. **Database at the current version** - nothing changes.  The function only
   checks that all expected tables exist.
3. **Older, supported database** - the pending migrations from ``MIGRATIONS``
   run in order, all inside one transaction.  When one step fails, the whole
   upgrade is rolled back and the database stays unchanged.
4. **Unknown or newer database** - a ``DatabaseError`` with a clear message is
   raised.  MediaHub never changes or deletes data that it does not understand.

Downgrades are never applied automatically.  When a future version adds a
schema change, it registers a :class:`Migration` with the new version number.
There is no migration between Version 1.0-B and itself yet, so ``MIGRATIONS``
is empty.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Sequence

from sqlalchemy import Connection, DateTime, Engine, Integer, inspect, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Mapped, mapped_column

from app.core.errors import DatabaseError
from app.database import models as _models  # noqa: F401  (registers all tables on Base.metadata)
from app.database.base import Base, utcnow
from app.database.engine import translate_database_error

logger = logging.getLogger(__name__)

CURRENT_SCHEMA_VERSION = 1
"""Schema version that this version of MediaHub creates and expects."""

SCHEMA_VERSION_TABLE = "schema_version"
"""Name of the table that stores the schema version."""


class SchemaVersion(Base):
    """Single-row table with the schema version of the database file."""

    __tablename__ = "schema_version"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


@dataclass(frozen=True)
class Migration:
    """One schema upgrade step.

    ``version`` is the schema version of the database *after* ``upgrade`` ran.
    ``upgrade`` receives a connection inside an open transaction.  It must not
    call ``commit`` itself: :func:`apply_migrations` commits after all steps.
    """

    version: int
    description: str
    upgrade: Callable[[Connection], None]


MIGRATIONS: tuple[Migration, ...] = ()
"""All upgrade steps above schema version 1, in ascending version order.

Version 1.0-B has no earlier schema, so no step is needed yet.  A later
version adds an entry here, for example ``Migration(2, "Add ...", _upgrade_2)``.
"""


# ---------------------------------------------------------------------------
# Reading and writing the schema version
# ---------------------------------------------------------------------------


def detect_schema_version(connection: Connection) -> int | None:
    """Return the schema version of the database.

    Returns ``None`` for an empty database without any table.  Raises
    :class:`DatabaseError` when the database contains tables that MediaHub does
    not know, or when the ``schema_version`` table has no valid row.
    """
    tables = set(inspect(connection).get_table_names())
    if not tables:
        return None
    if SCHEMA_VERSION_TABLE not in tables:
        unknown = ", ".join(sorted(tables)[:10])
        raise DatabaseError(
            "This file is not a MediaHub database. It already contains other tables.",
            details=f"tables found: {unknown}",
        )
    version = connection.execute(select(SchemaVersion.version).where(SchemaVersion.id == 1)).scalar_one_or_none()
    if version is None:
        raise DatabaseError(
            "The database schema version is missing.",
            details=f"table {SCHEMA_VERSION_TABLE} has no version row",
        )
    if not isinstance(version, int) or version < 1:
        raise DatabaseError("The database schema version is not valid.", details=f"version: {version!r}")
    return version


def set_schema_version(connection: Connection, version: int) -> None:
    """Store ``version`` in the schema version table (insert or update)."""
    now = utcnow()
    statement = (
        sqlite_insert(SchemaVersion)
        .values(id=1, version=version, updated_at=now)
        .on_conflict_do_update(index_elements=[SchemaVersion.id], set_={"version": version, "updated_at": now})
    )
    connection.execute(statement)


def verify_schema(connection: Connection) -> None:
    """Check that every table of the current schema exists.

    Raises
    ------
    DatabaseError
        When tables are missing, for example after manual changes to the file.
    """
    existing = set(inspect(connection).get_table_names())
    expected = set(Base.metadata.tables)
    missing = sorted(expected - existing)
    if missing:
        raise DatabaseError(
            "The database schema is incomplete.",
            details="missing tables: " + ", ".join(missing),
        )


# ---------------------------------------------------------------------------
# Migrations
# ---------------------------------------------------------------------------


def apply_migrations(
    connection: Connection,
    current_version: int,
    *,
    target_version: int = CURRENT_SCHEMA_VERSION,
    migrations: Sequence[Migration] = MIGRATIONS,
) -> int:
    """Apply every migration between ``current_version`` and ``target_version``.

    All steps run in one transaction.  When a step fails, the transaction is
    rolled back, the schema version and all data stay as they were, and a
    :class:`DatabaseError` is raised.

    Parameters
    ----------
    connection:
        A connection that is not inside a transaction yet.  This function opens
        and closes the transaction itself.
    current_version:
        Schema version of the database before the upgrade.
    target_version:
        Version to reach.  Defaults to ``CURRENT_SCHEMA_VERSION``.
    migrations:
        Available upgrade steps.  Tests pass their own list to check this
        function without real schema changes.

    Returns
    -------
    int
        The schema version after the upgrade (``target_version``).
    """
    if target_version < current_version:
        raise DatabaseError(
            "The database schema cannot be downgraded automatically.",
            details=f"database version {current_version}, requested version {target_version}",
        )
    if target_version == current_version:
        return current_version

    pending = sorted(
        (migration for migration in migrations if current_version < migration.version <= target_version),
        key=lambda migration: migration.version,
    )
    expected_versions = list(range(current_version + 1, target_version + 1))
    if [migration.version for migration in pending] != expected_versions:
        raise DatabaseError(
            "No safe migration path exists for this database.",
            details=f"database version {current_version}, needed versions {expected_versions}, "
            f"available versions {[migration.version for migration in pending]}",
        )

    try:
        with connection.begin():
            for migration in pending:
                logger.info(
                    "Applying database migration to schema version %d: %s",
                    migration.version,
                    migration.description,
                )
                migration.upgrade(connection)
                set_schema_version(connection, migration.version)
    except DatabaseError:
        raise
    except SQLAlchemyError as exc:
        error = translate_database_error(exc)
        raise DatabaseError(
            f"Database migration from schema version {current_version} to {target_version} failed. "
            "The database was not changed.",
            details=error.details or error.message,
        ) from exc
    except Exception as exc:  # A migration function itself failed.
        raise DatabaseError(
            f"Database migration from schema version {current_version} to {target_version} failed. "
            "The database was not changed.",
            details=str(exc),
        ) from exc

    logger.info("Database schema version is now %d.", target_version)
    return target_version


# ---------------------------------------------------------------------------
# Initialization
# ---------------------------------------------------------------------------


def initialize_database(engine: Engine) -> int:
    """Create or upgrade the MediaHub schema on ``engine``.

    Returns the schema version of the database after initialization.

    Raises
    ------
    DatabaseError
        When the file is not a MediaHub database, comes from a newer MediaHub
        version, is incomplete, or when an upgrade fails.
    """
    try:
        with engine.connect() as connection:
            current_version = detect_schema_version(connection)

        if current_version is None:
            logger.info("Creating a new database schema (version %d).", CURRENT_SCHEMA_VERSION)
            with engine.begin() as connection:
                Base.metadata.create_all(connection)
                set_schema_version(connection, CURRENT_SCHEMA_VERSION)
            return CURRENT_SCHEMA_VERSION

        if current_version == CURRENT_SCHEMA_VERSION:
            with engine.connect() as connection:
                verify_schema(connection)
            return current_version

        if current_version < CURRENT_SCHEMA_VERSION:
            logger.info(
                "Upgrading database schema from version %d to version %d.",
                current_version,
                CURRENT_SCHEMA_VERSION,
            )
            with engine.connect() as connection:
                apply_migrations(connection, current_version)
            with engine.connect() as connection:
                verify_schema(connection)
            return CURRENT_SCHEMA_VERSION

        raise DatabaseError(
            "This database was created by a newer version of MediaHub. "
            "Update MediaHub to open it.",
            details=f"database schema version {current_version}, supported version {CURRENT_SCHEMA_VERSION}",
        )
    except DatabaseError:
        raise
    except SQLAlchemyError as exc:
        raise translate_database_error(exc) from exc
