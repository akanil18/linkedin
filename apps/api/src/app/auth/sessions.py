import uuid
from datetime import datetime, timedelta

from sqlalchemy import ForeignKey, delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column

from app.core import clock
from app.core.db import Base, IdMixin, TimestampMixin
from app.core.security import hash_token, new_token
from app.users.models import User

LIFETIME = timedelta(days=30)


class Session(IdMixin, TimestampMixin, Base):
    __tablename__ = "sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(unique=True)
    last_seen_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    user_agent: Mapped[str | None]
    ip: Mapped[str | None]


async def create_session(
    db: AsyncSession, user_id: uuid.UUID, user_agent: str | None, ip: str | None
) -> str:
    raw = new_token()
    now = clock.now()
    db.add(
        Session(
            user_id=user_id,
            token_hash=hash_token(raw),
            last_seen_at=now,
            expires_at=now + LIFETIME,
            user_agent=user_agent,
            ip=ip,
        )
    )
    await db.commit()
    return raw


async def resolve_session(db: AsyncSession, raw: str | None) -> User | None:
    """The session's user, or None if the session is missing or expired or the user can't sign in."""
    if not raw:
        return None
    now = clock.now()
    session = await db.scalar(
        select(Session).where(Session.token_hash == hash_token(raw), Session.expires_at > now)
    )
    if session is None:
        return None
    user = await db.get(User, session.user_id)
    if user is None or user.status != "active":
        return None
    if now - session.last_seen_at > timedelta(hours=1):
        session.last_seen_at = now
        session.expires_at = now + LIFETIME
        await db.commit()
    return user


async def revoke_session(db: AsyncSession, raw: str) -> None:
    await db.execute(delete(Session).where(Session.token_hash == hash_token(raw)))
    await db.commit()


async def revoke_all_sessions(
    db: AsyncSession, user_id: uuid.UUID, except_raw: str | None = None
) -> None:
    stmt = delete(Session).where(Session.user_id == user_id)
    if except_raw:
        stmt = stmt.where(Session.token_hash != hash_token(except_raw))
    await db.execute(stmt)
    await db.commit()
