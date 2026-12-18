import functools
import uuid
from typing import ClassVar

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from arq.cron import cron
from sqlalchemy import delete

from app.activity.service import log_action
from app.auth.sessions import Session
from app.core import clock
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.notifications.service import notify
from app.users.models import EmailToken, User

_pool: ArqRedis | None = None


async def enqueue(job_name: str, *args) -> None:
    """Queue a job for the worker (used by the API)."""
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    await _pool.enqueue_job(job_name, *args)


def user_job(fn):
    """Job for one user: called as job(ctx, user_id, ...), runs fn(ctx, db, user, ...).
    Skips quietly if the user is gone or suspended; logs a failed action if fn raises."""

    @functools.wraps(fn)
    async def wrapper(ctx, user_id: str, *args):
        async with SessionLocal() as db:
            user = await db.get(User, uuid.UUID(user_id))
            if user is None or user.status != "active":
                return None
            try:
                return await fn(ctx, db, user, *args)
            except Exception:
                async with SessionLocal() as log_db:
                    if await log_db.get(User, user.id):  # user may be deleted mid-job
                        await log_action(
                            log_db, user.id, "job", result="failed", detail={"job": fn.__name__}
                        )
                        await log_db.commit()
                raise

    return wrapper


@user_job
async def send_test_notification(ctx, db, user):
    await notify(db, user.id, "test", "Test notification", "Background jobs are working.")


async def purge_expired_tokens(ctx) -> dict:
    now = clock.now()
    async with SessionLocal() as db:
        sessions = await db.execute(delete(Session).where(Session.expires_at < now))
        tokens = await db.execute(delete(EmailToken).where(EmailToken.expires_at < now))
        await db.commit()
    return {"sessions": sessions.rowcount, "email_tokens": tokens.rowcount}


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    functions: ClassVar = [send_test_notification]
    cron_jobs: ClassVar = [cron(purge_expired_tokens, minute=0)]
