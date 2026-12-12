from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import DateTime, Integer, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base SQLAlchemy declarative class for ClaimGuard models."""


class SystemHeartbeat(Base):
    """Minimal table to verify SQLite schema creation and read/write readiness."""

    __tablename__ = "system_heartbeats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_name: Mapped[str] = mapped_column(String(100), nullable=False, default="claimguard")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="initialized")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
