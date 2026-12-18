import uuid
from datetime import datetime, time

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, IdMixin, TimestampMixin


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]
    name: Mapped[str]
    role: Mapped[str] = mapped_column(default="user")  # "user" | "admin"
    status: Mapped[str] = mapped_column(default="active")  # "active" | "suspended"
    email_verified_at: Mapped[datetime | None]
    consent_accepted_at: Mapped[datetime | None]
    timezone: Mapped[str] = mapped_column(default="Asia/Kolkata")
    work_start: Mapped[time] = mapped_column(default=time(9, 30))
    work_end: Mapped[time] = mapped_column(default=time(19, 0))
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]


class EmailToken(IdMixin, TimestampMixin, Base):
    """Single-use emailed link token: purpose "verify" (email verification) or "reset"."""

    __tablename__ = "email_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    purpose: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
