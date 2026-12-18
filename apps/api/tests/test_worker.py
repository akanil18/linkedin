import uuid
from datetime import timedelta

import pytest
from sqlalchemy import delete, func, select

from app import worker
from app.activity.models import ActionLog
from app.auth.sessions import Session
from app.core import clock
from app.core.db import SessionLocal
from app.notifications.models import Notification
from app.users.models import EmailToken, User


@pytest.fixture
async def committed_user():
    """A committed user (the worker uses its own sessions); deleted afterwards."""
    ids = []

    async def make(**fields):
        async with SessionLocal() as s:
            user = User(email=f"{uuid.uuid4()}@example.com", password_hash="x", name="W", **fields)
            s.add(user)
            await s.commit()
        ids.append(user.id)
        return user

    yield make
    async with SessionLocal() as s:
        await s.execute(delete(User).where(User.id.in_(ids)))
        await s.commit()


async def count_notifications(user_id):
    async with SessionLocal() as s:
        return await s.scalar(select(func.count()).where(Notification.user_id == user_id))


async def test_user_job_runs_for_active_user(committed_user):
    user = await committed_user()
    await worker.send_test_notification({}, str(user.id))
    assert await count_notifications(user.id) == 1


async def test_user_job_skips_deleted_user_quietly():
    missing = uuid.uuid4()
    assert await worker.send_test_notification({}, str(missing)) is None
    assert await count_notifications(missing) == 0


async def test_user_job_skips_suspended_user(committed_user):
    user = await committed_user(status="suspended")
    assert await worker.send_test_notification({}, str(user.id)) is None
    assert await count_notifications(user.id) == 0


@worker.user_job
async def failing_job(ctx, db, user):
    raise ValueError("boom")


@worker.user_job
async def deletes_user_then_fails(ctx, db, user):
    async with SessionLocal() as s:
        await s.execute(delete(User).where(User.id == user.id))
        await s.commit()
    raise ValueError("boom")


async def test_failed_job_logs_failed_action(committed_user):
    user = await committed_user()
    with pytest.raises(ValueError):
        await failing_job({}, str(user.id))
    async with SessionLocal() as s:
        row = await s.scalar(select(ActionLog).where(ActionLog.user_id == user.id))
    assert row.kind == "job" and row.result == "failed" and row.detail == {"job": "failing_job"}


async def test_failed_job_for_user_deleted_mid_job_keeps_original_error(committed_user):
    user = await committed_user()
    with pytest.raises(ValueError):
        await deletes_user_then_fails({}, str(user.id))


async def test_purge_expired_tokens_removes_only_expired(committed_user):
    user = await committed_user()
    now = clock.now()
    past, future = now - timedelta(minutes=1), now + timedelta(days=1)
    async with SessionLocal() as s:
        for name, expires in (("old", past), ("new", future)):
            s.add(
                Session(
                    user_id=user.id,
                    token_hash=f"{user.id}-{name}",
                    last_seen_at=now,
                    expires_at=expires,
                )
            )
            s.add(
                EmailToken(
                    user_id=user.id,
                    purpose="verify",
                    token_hash=f"{user.id}-{name}",
                    expires_at=expires,
                )
            )
        await s.commit()

    await worker.purge_expired_tokens({})

    async with SessionLocal() as s:
        sessions = await s.scalars(select(Session.token_hash).where(Session.user_id == user.id))
        tokens = await s.scalars(select(EmailToken.token_hash).where(EmailToken.user_id == user.id))
        assert list(sessions) == [f"{user.id}-new"]
        assert list(tokens) == [f"{user.id}-new"]
