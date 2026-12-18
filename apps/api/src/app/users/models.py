from datetime import datetime, time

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
