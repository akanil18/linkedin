import uuid
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock, mailer
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import hash_password, hash_token, new_token, validate_password
from app.invites.service import InviteService
from app.users.models import EmailToken, User
from app.users.repo import UserRepo


async def create_email_token(
    session: AsyncSession, user_id: uuid.UUID, purpose: str, ttl: timedelta
) -> str:
    token = new_token()
    session.add(
        EmailToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=hash_token(token),
            expires_at=clock.now() + ttl,
        )
    )
    await session.flush()
    return token


async def use_email_token(session: AsyncSession, raw_token: str, purpose: str) -> uuid.UUID:
    """Mark the token used (once only) and return its user id."""
    now = clock.now()
    stmt = (
        update(EmailToken)
        .where(
            EmailToken.token_hash == hash_token(raw_token),
            EmailToken.purpose == purpose,
            EmailToken.used_at.is_(None),
            EmailToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(EmailToken.user_id)
    )
    user_id = await session.scalar(stmt)
    if user_id is None:
        raise AppError("token_invalid", "This link is invalid, used or expired.")
    return user_id


async def signup(
    session: AsyncSession, invite_token: str, email: str, password: str, name: str
) -> User:
    validate_password(password)
    await InviteService(session).check(invite_token, email)
    try:
        user = await UserRepo(session).create(email, hash_password(password), name)
        await InviteService(session).consume(invite_token, user.email, user.id)
        token = await create_email_token(session, user.id, "verify", timedelta(hours=24))
        link = f"{get_settings().public_base_url}/verify-email?token={token}"
        await mailer.send_email(
            user.email,
            "Verify your email",
            f"Hi {user.name},\n\nConfirm your email address by opening this link:\n{link}\n\n"
            "The link works once and expires in 24 hours.",
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return user


async def verify_email(session: AsyncSession, raw_token: str) -> None:
    user_id = await use_email_token(session, raw_token, "verify")
    user = await UserRepo(session).by_id(user_id)
    user.email_verified_at = clock.now()
    await session.commit()
