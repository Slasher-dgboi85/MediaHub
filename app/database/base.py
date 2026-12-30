"""Shared SQLAlchemy base class, naming rules and column helpers.

Every database model derives from :class:`Base`.  The metadata uses a naming
convention, so indexes and constraints get predictable names in every table.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import DateTime, Enum as SAEnum, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_N_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
"""Rules for automatically created index and constraint names."""


class Base(DeclarativeBase):
    """Base class of all MediaHub database models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def utcnow() -> datetime:
    """Return the current time in UTC, without time zone information.

    SQLite does not store time zones.  MediaHub stores every timestamp as UTC,
    so the values are comparable and do not depend on the user's time zone.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def enum_type(enum_class: type[StrEnum], constraint_name: str, *, length: int = 32) -> SAEnum:
    """Return a text column type for an enum, with a CHECK rule in the database.

    The enum **values** (for example ``"anime"``) are stored, not the member
    names.  The database refuses unknown values with a CHECK constraint.
    """
    return SAEnum(
        enum_class,
        name=constraint_name,
        native_enum=False,
        length=length,
        values_callable=lambda enum: [member.value for member in enum],
        create_constraint=True,
        validate_strings=False,
    )


class TimestampMixin:
    """Adds ``created_at`` and ``updated_at`` columns to a model."""

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)
