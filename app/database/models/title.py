"""Title model: normalized metadata for every kind of content."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base, TimestampMixin, enum_type

if TYPE_CHECKING:
    from app.database.models.bookmark import Bookmark
    from app.database.models.library import LibraryItem
    from app.database.models.progress import ReadingProgress, WatchProgress
    from app.database.models.source import TitleSource


class MediaType(StrEnum):
    """The kind of content a title describes."""

    ANIME = "anime"
    MOVIE = "movie"
    TV_SERIES = "tv_series"
    MANGA = "manga"
    MANHWA = "manhwa"
    NOVEL = "novel"


class TitleStatus(StrEnum):
    """Release status of a title, when the source knows it."""

    ONGOING = "ongoing"
    COMPLETED = "completed"
    HIATUS = "hiatus"
    CANCELLED = "cancelled"
    UPCOMING = "upcoming"
    UNKNOWN = "unknown"


class Title(TimestampMixin, Base):
    """One anime, movie, TV series, manga, manhwa or novel.

    Metadata from different websites is normalized into one ``Title`` row.
    Links to the websites that provide the title live in :class:`TitleSource`.
    """

    __tablename__ = "titles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    original_title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_type: Mapped[MediaType] = mapped_column(
        enum_type(MediaType, "media_type"),
        nullable=False,
        index=True,
    )
    release_year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[TitleStatus | None] = mapped_column(enum_type(TitleStatus, "status"), nullable=True)
    language: Mapped[str | None] = mapped_column(String(35), nullable=True)
    cover_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)

    source_links: Mapped[list["TitleSource"]] = relationship(
        back_populates="title",
        cascade="all, delete-orphan",
    )
    library_item: Mapped["LibraryItem | None"] = relationship(
        back_populates="title",
        cascade="all, delete-orphan",
        uselist=False,
    )
    watch_progress: Mapped[list["WatchProgress"]] = relationship(
        back_populates="title",
        cascade="all, delete-orphan",
    )
    reading_progress: Mapped[list["ReadingProgress"]] = relationship(
        back_populates="title",
        cascade="all, delete-orphan",
    )
    bookmarks: Mapped[list["Bookmark"]] = relationship(
        back_populates="title",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        CheckConstraint(
            "release_year IS NULL OR (release_year BETWEEN 1800 AND 2200)",
            name="release_year_range",
        ),
        CheckConstraint("rating IS NULL OR (rating >= 0 AND rating <= 10)", name="rating_range"),
    )

    @validates("title")
    def _clean_title(self, _key: str, value: str | None) -> str | None:
        return _required_text(value, "Title text")

    def __repr__(self) -> str:
        return f"Title(id={self.id!r}, title={self.title!r}, media_type={self.media_type!r})"


def _required_text(value: str | None, label: str) -> str | None:
    """Strip surrounding spaces and refuse an empty text value.

    ``None`` is passed through unchanged, so the database NOT NULL rule reports
    a missing required value.
    """
    if value is None:
        return None
    cleaned = value.strip() if isinstance(value, str) else value
    if not isinstance(cleaned, str) or not cleaned:
        raise ValueError(f"{label} must not be empty.")
    return cleaned
