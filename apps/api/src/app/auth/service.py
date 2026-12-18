import uuid
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.sessions import create_session, revoke_all_sessions
from app.core import clock, mailer, ratelimit
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.redis import get_redis
from app.core.security import (
    hash_password,
    hash_token,
    new_token,
    normalize_email,
    validate_password,
    verify_password,
)
from app.invites.service import InviteService
from app.users.models import EmailToken, User
from app.users.repo import UserRepo

# Checked when the email is unknown, so that case takes as long as a wrong password.
_DUMMY_HASH = hash_password("not-a-real-password")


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


async def login(
    session: AsyncSession, email: str, password: str, ip: str | None, user_agent: str | None
) -> tuple[User, str]:
    """Check the password and start a session; returns the user and the raw session token."""
    redis = get_redis()
    if not await ratelimit.hit(redis, f"login_ip:{ip}", 10, 60):
        raise AppError("rate_limited", "Too many attempts. Wait a minute and try again.", 429)
    email = normalize_email(email)
    lock_key, fails_key = f"login_lock:{email}", f"login_fail:{email}"
    if await redis.exists(lock_key):
        raise AppError("account_locked", "Too many attempts. Try again in 15 minutes.", 429)
    user = await UserRepo(session).by_email(email)
    password_ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    if not (user and password_ok):
        # The 5th wrong attempt within 15 minutes locks the email, known or not.
        if not await ratelimit.hit(redis, fails_key, 4, 15 * 60):
            await redis.set(lock_key, 1, ex=15 * 60)
            await redis.delete(fails_key)
            raise AppError("account_locked", "Too many attempts. Try again in 15 minutes.", 429)
        raise AppError("invalid_credentials", "The email or password is wrong.", 401)
    if user.status != "active":
        raise AppError("account_suspended", "This account is suspended.", 403)
    await redis.delete(fails_key)
    return user, await create_session(session, user.id, user_agent, ip)


async def request_password_reset(session: AsyncSession, email: str, ip: str | None) -> None:
    """Email a reset link if the account exists; never reveals whether it does."""
    if not await ratelimit.hit(get_redis(), f"reset_ip:{ip}", 5, 60 * 60):
        raise AppError("rate_limited", "Too many requests. Try again later.", 429)
    user = await UserRepo(session).by_email(normalize_email(email))
    if user is None:
        return
    token = await create_email_token(session, user.id, "reset", timedelta(minutes=30))
    await session.commit()
    link = f"{get_settings().public_base_url}/reset-password?token={token}"
    try:
        await mailer.send_email(
            user.email,
            "Reset your password",
            f"Hi {user.name},\n\nChoose a new password by opening this link:\n{link}\n\n"
            "The link works once and expires in 30 minutes. "
            "If you didn't ask for this, ignore this email.",
        )
    except AppError:
        pass  # the mailer logged it; the response must look the same either way


async def confirm_password_reset(session: AsyncSession, raw_token: str, password: str) -> uuid.UUID:
    validate_password(password)
    user_id = await use_email_token(session, raw_token, "reset")
    user = await UserRepo(session).by_id(user_id)
    user.password_hash = hash_password(password)
    await revoke_all_sessions(session, user_id)  # commits
    await get_redis().delete(f"login_fail:{user.email}", f"login_lock:{user.email}")
    return user_id
