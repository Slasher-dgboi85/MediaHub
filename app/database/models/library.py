"""Library model: the user's personal state for a title."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, enum_type, utcnow

if TYPE_CHECKING:
    from app.database.models.title import Title


class LibraryStatus(StrEnum):
    """Where the title sits in the user's personal library."""

    WATCHLIST = "watchlist"
    READING_LIST = "reading_list"
    CURRENTLY_WATCHING = "currently_watching"
    CURRENTLY_READING = "currently_reading"
    COMPLETED = "completed"
    DROPPED = "dropped"
    PAUSED = "paused"


class LibraryItem(Base):
    """The user's library entry for one title.

    There is at most one entry per title: the ``title_id`` column is unique.
    Lists such as "Favourites" are views of this table (``is_favourite``).
    """

    __tablename__ = "library_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title_id: Mapped[int] = mapped_column(
        ForeignKey("titles.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    library_status: Mapped[LibraryStatus] = mapped_column(
        enum_type(LibraryStatus, "library_status"),
        nullable=False,
        default=LibraryStatus.WATCHLIST,
        index=True,
    )
    is_favourite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false(), index=True)
    user_rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    date_added: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    title: Mapped["Title"] = relationship(back_populates="library_item")

    __table_args__ = (
        CheckConstraint(
            "user_rating IS NULL OR (user_rating >= 0 AND user_rating <= 10)",
            name="user_rating_range",
        ),
    )

    def __repr__(self) -> str:
        return f"LibraryItem(id={self.id!r}, title_id={self.title_id!r}, status={self.library_status!r})"
