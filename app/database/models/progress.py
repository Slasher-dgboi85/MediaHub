"""Progress models: video watching progress and reading progress."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, utcnow

if TYPE_CHECKING:
    from app.database.models.source import Source
    from app.database.models.title import Title


class WatchProgress(Base):
    """Saved playback position for one episode of a title.

    ``episode_id`` is the identifier that the source or the adapter uses for
    the episode (for example a number or a URL part).  Positions are in
    seconds.
    """

    __tablename__ = "watch_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title_id: Mapped[int] = mapped_column(ForeignKey("titles.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    episode_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    position_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0")
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    last_watched_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utcnow,
        onupdate=utcnow,
    )

    title: Mapped["Title"] = relationship(back_populates="watch_progress")
    source: Mapped["Source | None"] = relationship()

    __table_args__ = (
        UniqueConstraint("title_id", "source_id", "episode_id", name="uq_watch_progress_title_source_episode"),
        CheckConstraint("position_seconds >= 0", name="position_non_negative"),
        CheckConstraint("duration_seconds IS NULL OR duration_seconds >= 0", name="duration_non_negative"),
    )

    def __repr__(self) -> str:
        return (
            f"WatchProgress(id={self.id!r}, title_id={self.title_id!r}, "
            f"episode_id={self.episode_id!r}, position_seconds={self.position_seconds!r})"
        )


class ReadingProgress(Base):
    """Saved reading position for one chapter of a manga, manhwa or novel.

    * ``page_number`` is the current page of a manga or manhwa chapter.
    * ``reading_position`` is an optional position value, for example the
      scroll position or the character offset in a novel chapter.
    """

    __tablename__ = "reading_progress"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title_id: Mapped[int] = mapped_column(ForeignKey("titles.id", ondelete="CASCADE"), nullable=False, index=True)
    source_id: Mapped[int | None] = mapped_column(
        ForeignKey("sources.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    chapter_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reading_position: Mapped[float | None] = mapped_column(Float, nullable=True)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    last_read_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    title: Mapped["Title"] = relationship(back_populates="reading_progress")
    source: Mapped["Source | None"] = relationship()

    __table_args__ = (
        UniqueConstraint("title_id", "source_id", "chapter_id", name="uq_reading_progress_title_source_chapter"),
        CheckConstraint("page_number IS NULL OR page_number >= 0", name="page_number_non_negative"),
        CheckConstraint(
            "reading_position IS NULL OR reading_position >= 0",
            name="reading_position_non_negative",
        ),
    )

    def __repr__(self) -> str:
        return (
            f"ReadingProgress(id={self.id!r}, title_id={self.title_id!r}, "
            f"chapter_id={self.chapter_id!r}, page_number={self.page_number!r})"
        )
