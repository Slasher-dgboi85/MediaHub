"""Database object: engine, session factory and safe session handling.

Typical use::

    database = Database(paths.database_file)
    database.initialize()

    with database.session_scope() as session:
        session.add(Title(title="...", media_type=MediaType.ANIME))

    database.close()

``session_scope()`` commits when the block ends without an error, rolls back
on every error and always closes the session.  SQLAlchemy errors are converted
to :class:`~app.core.errors.DatabaseError` (or its subclass
:class:`~app.core.errors.DuplicateRecordError`).
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import DatabaseError
from app.database.engine import MEMORY_DATABASE, create_database_engine, translate_database_error
from app.database.schema import initialize_database

logger = logging.getLogger(__name__)


class Database:
    """Owns the SQLite engine and session factory for one database file."""

    def __init__(self, database_file: Path | str, *, echo: bool = False) -> None:
        self._database_file = database_file
        self._engine = create_database_engine(database_file, echo=echo)
        self._session_factory: sessionmaker[Session] = sessionmaker(
            bind=self._engine,
            autoflush=False,
            expire_on_commit=False,
        )
        self._schema_version: int | None = None

    # -- Properties -------------------------------------------------------

    @property
    def database_file(self) -> Path | str:
        """The database file, or ``":memory:"`` for an in-memory database."""
        return self._database_file

    @property
    def engine(self) -> Engine:
        """The SQLAlchemy engine (used by :mod:`app.database.schema` and tests)."""
        return self._engine

    @property
    def session_factory(self) -> sessionmaker[Session]:
        """Factory for new :class:`~sqlalchemy.orm.Session` objects."""
        return self._session_factory

    @property
    def is_initialized(self) -> bool:
        """True after :meth:`initialize` succeeded."""
        return self._schema_version is not None

    @property
    def schema_version(self) -> int:
        """Schema version of the database.  Raises if :meth:`initialize` was not called."""
        if self._schema_version is None:
            raise DatabaseError("The database is not initialized. Call initialize() first.")
        return self._schema_version

    # -- Lifecycle --------------------------------------------------------

    def initialize(self) -> int:
        """Create the database file and schema, or upgrade an older schema.

        Returns the schema version.  Calling this again does nothing.

        Raises
        ------
        DatabaseError
            When the folder or file cannot be used, or when the database schema
            is not supported or cannot be upgraded safely.
        """
        if self._schema_version is not None:
            return self._schema_version
        self._prepare_database_file()
        self._schema_version = initialize_database(self._engine)
        logger.debug("Database ready at %s (schema version %d).", self._database_file, self._schema_version)
        return self._schema_version

    def close(self) -> None:
        """Release all pooled connections to the database file.

        The object stays usable: the next operation opens new connections.
        """
        self._engine.dispose()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, _exc_type: object, _exc_value: object, _traceback: object) -> None:
        self.close()

    # -- Sessions ---------------------------------------------------------

    @contextmanager
    def session_scope(self) -> Iterator[Session]:
        """Open a session, commit on success and roll back on any error.

        The session is always closed at the end of the block, also when an
        error occurs.  SQLAlchemy errors become :class:`DatabaseError`;
        duplicate entries become :class:`DuplicateRecordError`.
        """
        if self._schema_version is None:
            raise DatabaseError("The database is not initialized. Call initialize() first.")
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except SQLAlchemyError as exc:
            session.rollback()
            raise translate_database_error(exc) from exc
        except BaseException:
            # Includes DatabaseError from inner code and KeyboardInterrupt.
            session.rollback()
            raise
        finally:
            session.close()

    # -- Internal helpers -------------------------------------------------

    def _prepare_database_file(self) -> None:
        """Create the folder of the database file and check the path itself."""
        if not isinstance(self._database_file, Path):
            return  # ":memory:" or another special name; SQLite handles it.
        path = self._database_file.expanduser()
        if path.exists() and path.is_dir():
            raise DatabaseError("The database path is a folder, not a file.", details=str(path))
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise DatabaseError(
                "Cannot create the folder for the database file.",
                details=f"{path.parent}: {exc}",
            ) from exc
        if path.exists() and not path.is_file():
            raise DatabaseError("The database path is not a regular file.", details=str(path))


__all__ = ["Database", "MEMORY_DATABASE"]
