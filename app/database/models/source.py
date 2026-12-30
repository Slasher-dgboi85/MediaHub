"""Source models: registered websites and their links to titles."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.database.base import Base, TimestampMixin
from app.database.models.title import MediaType

if TYPE_CHECKING:
    from app.database.models.title import Title


class Source(TimestampMixin, Base):
    """A registered content website or provider.

    This model only stores the registration.  Website adapters and automatic
    source detection are added in a later version.
    """

    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    supported_media: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0", index=True)

    title_links: Mapped[list["TitleSource"]] = relationship(
        back_populates="source",
        cascade="all, delete-orphan",
    )

    @validates("name", "base_url")
    def _clean_required_text(self, key: str, value: str | None) -> str | None:
        if value is None:
            return None  # the database NOT NULL rule reports the missing value
        cleaned = value.strip() if isinstance(value, str) else value
        if not isinstance(cleaned, str) or not cleaned:
            label = "Source name" if key == "name" else "Base URL"
            raise ValueError(f"{label} must not be empty.")
        return cleaned

    @validates("supported_media")
    def _clean_supported_media(self, _key: str, value: list[str] | None) -> list[str]:
        """Accept only known media category names and store them as a list."""
        allowed = {member.value for member in MediaType}
        items = list(value or [])
        for item in items:
            if item not in allowed:
                raise ValueError(f"Unsupported media category: {item!r}")
        return items

    def __repr__(self) -> str:
        return f"Source(id={self.id!r}, name={self.name!r}, enabled={self.enabled!r})"


class TitleSource(Base):
    """Link between a normalized :class:`Title` and an entry on a :class:`Source`.

    One title can be available on several websites, and one website entry maps
    to exactly one title.  Duplicate links are refused by the database:

    * the same external URL on the same source (``uq_title_sources_source_url``);
    * the same external ID on the same source (``uq_title_sources_source_external``).
    """

    __tablename__ = "title_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title_id: Mapped[int] = mapped_column(
        ForeignKey("titles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_id: Mapped[int] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    external_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    external_title: Mapped[str] = mapped_column(String(300), nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    title: Mapped["Title"] = relationship(back_populates="source_links")
    source: Mapped[Source] = relationship(back_populates="title_links")

    __table_args__ = (
        UniqueConstraint("source_id", "external_url", name="uq_title_sources_source_url"),
        UniqueConstraint("source_id", "external_id", name="uq_title_sources_source_external"),
    )

    @validates("external_url", "external_title")
    def _clean_required_text(self, key: str, value: str | None) -> str | None:
        if value is None:
            return None  # the database NOT NULL rule reports the missing value
        cleaned = value.strip() if isinstance(value, str) else value
        if not isinstance(cleaned, str) or not cleaned:
            label = "External URL" if key == "external_url" else "External title"
            raise ValueError(f"{label} must not be empty.")
        return cleaned

    def __repr__(self) -> str:
        return f"TitleSource(id={self.id!r}, title_id={self.title_id!r}, source_id={self.source_id!r})"
