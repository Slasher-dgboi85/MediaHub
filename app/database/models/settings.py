"""UserSetting model: database-backed application data.

The application configuration (window size, theme name, tray options, ...)
stays in ``settings.json`` and is managed by ``ConfigManager``.  This model is
only for larger or feature-specific values that belong with the user's data,
for example reader settings per novel.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, validates

from app.database.base import Base, utcnow


class UserSetting(Base):
    """One persistent key/value setting stored in the database."""

    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    @validates("key")
    def _clean_key(self, _key: str, value: str | None) -> str | None:
        if value is None:
            return None  # the database NOT NULL rule reports the missing value
        cleaned = value.strip() if isinstance(value, str) else value
        if not isinstance(cleaned, str) or not cleaned:
            raise ValueError("Setting key must not be empty.")
        return cleaned

    def __repr__(self) -> str:
        return f"UserSetting(id={self.id!r}, key={self.key!r})"
