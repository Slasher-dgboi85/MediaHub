"""Database models of MediaHub.

Importing this package registers every model on ``Base.metadata``.  That is
needed before ``Base.metadata.create_all`` creates a new database schema.
"""

from __future__ import annotations

from app.database.models.bookmark import Bookmark
from app.database.models.library import LibraryItem, LibraryStatus
from app.database.models.progress import ReadingProgress, WatchProgress
from app.database.models.settings import UserSetting
from app.database.models.source import Source, TitleSource
from app.database.models.title import MediaType, Title, TitleStatus

__all__ = [
    "Bookmark",
    "LibraryItem",
    "LibraryStatus",
    "MediaType",
    "ReadingProgress",
    "Source",
    "Title",
    "TitleSource",
    "TitleStatus",
    "UserSetting",
    "WatchProgress",
]
