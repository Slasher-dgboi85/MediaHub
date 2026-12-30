"""Database package: SQLite storage through SQLAlchemy 2.x.

Public entry points:

* :class:`Database` - engine, session factory and ``session_scope()``.
* :func:`initialize_database` - creates or upgrades the schema.
* ``models`` - the ORM models.
"""

from __future__ import annotations

from app.database.base import Base, utcnow
from app.database.engine import create_database_engine, translate_database_error, verify_connection
from app.database.models import (
    Bookmark,
    LibraryItem,
    LibraryStatus,
    MediaType,
    ReadingProgress,
    Source,
    Title,
    TitleSource,
    TitleStatus,
    UserSetting,
    WatchProgress,
)
from app.database.schema import (
    CURRENT_SCHEMA_VERSION,
    MIGRATIONS,
    Migration,
    apply_migrations,
    detect_schema_version,
    initialize_database,
)
from app.database.session import Database

__all__ = [
    "Base",
    "Bookmark",
    "CURRENT_SCHEMA_VERSION",
    "Database",
    "LibraryItem",
    "LibraryStatus",
    "MIGRATIONS",
    "MediaType",
    "Migration",
    "ReadingProgress",
    "Source",
    "Title",
    "TitleSource",
    "TitleStatus",
    "UserSetting",
    "WatchProgress",
    "apply_migrations",
    "create_database_engine",
    "detect_schema_version",
    "initialize_database",
    "translate_database_error",
    "utcnow",
    "verify_connection",
]
