"""Bookmark model: saved places in manga, manhwa and novels."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, utcnow

if TYPE_CHECKING:
    from app.database.models.title import Title


class Bookmark(Base):
    """A named place inside a manga, manhwa or novel.

    ``chapter_id``, ``page_number``, ``reading_position`` and ``name`` are all
    optional, so a bookmark can point to a chapter, a page, a text position or
    any combination of them.
    """

    __tablename__ = "bookmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title_id: Mapped[int] = mapped_column(ForeignKey("titles.id", ondelete="CASCADE"), nullable=False, index=True)
    chapter_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reading_position: Mapped[float | None] = mapped_column(Float, nullable=True)
    name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)

    title: Mapped["Title"] = relationship(back_populates="bookmarks")

    __table_args__ = (
        CheckConstraint("page_number IS NULL OR page_number >= 0", name="page_number_non_negative"),
        CheckConstraint(
            "reading_position IS NULL OR reading_position >= 0",
            name="reading_position_non_negative",
        ),
    )

    def __repr__(self) -> str:
        return f"Bookmark(id={self.id!r}, title_id={self.title_id!r}, chapter_id={self.chapter_id!r})"
