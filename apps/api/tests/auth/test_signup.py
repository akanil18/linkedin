import asyncio
from datetime import timedelta

import aiosmtplib
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core import clock, mailer
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.core.mailer import send_email as real_send_email  # imported before the fixture patches it
from app.core.security import normalize_email
from app.invites.service import InviteService
from app.main import create_app
from app.users.models import User
from app.users.repo import UserRepo


def signup_body(token, email="ravi@x.in"):
    return {"invite_token": token, "email": email, "password": "longenough1", "name": "Ravi"}


def token_from(mail_text):
    return mail_text.split("/verify-email?token=")[1].split()[0]


async def test_signup_with_valid_invite_creates_user_and_sends_verification(
    client, admin_invite, mailer
):
    r = await client.post("/api/auth/signup", json=signup_body(admin_invite, "Ravi@x.in"))
    assert r.status_code == 201
    user = r.json()["user"]
    assert user["email"] == "ravi@x.in" and user["email_verified"] is False
    assert "password_hash" not in user
    to, _, text = mailer.sent[-1]
    assert to == "ravi@x.in" and "/verify-email?token=" in text


async def test_signup_without_invite_rejected(client, db):
    r = await client.post("/api/auth/signup", json=signup_body("nope"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invite_invalid"
    assert await UserRepo(db).by_email("ravi@x.in") is None


async def test_invite_bound_to_email_rejects_other_email(client, db, make_invite):
    token = await make_invite(email=" Asha@X.in ")
    r = await client.post("/api/auth/signup", json=signup_body(token, "ravi@x.in"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invite_invalid"
    assert await UserRepo(db).by_email("ravi@x.in") is None
    r = await client.post("/api/auth/signup", json=signup_body(token, "asha@x.in"))
    assert r.status_code == 201


async def test_expired_or_revoked_invite_rejected(client, db, make_user, make_invite, freeze_time):
    expiring = await make_invite(expires_at=clock.now() + timedelta(hours=1))
    freeze_time.shift(timedelta(hours=2))
    r = await client.post("/api/auth/signup", json=signup_body(expiring))
    assert r.json()["error"]["code"] == "invite_invalid"

    admin = await make_user(role="admin")
    invite, revoked = await InviteService(db).create(admin.id)
    await InviteService(db).revoke(invite.id)
    r = await client.post("/api/auth/signup", json=signup_body(revoked))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invite_invalid"


async def test_weak_password_rejected_and_invite_kept(client, admin_invite):
    r = await client.post(
        "/api/auth/signup", json=signup_body(admin_invite) | {"password": "short"}
    )
    assert r.json()["error"]["code"] == "weak_password"
    r = await client.post("/api/auth/signup", json=signup_body(admin_invite))
    assert r.status_code == 201


async def test_mail_failure_rolls_back_signup(client, db, admin_invite, monkeypatch):
    async def broken(to, subject, text):
        raise AppError("email_failed", "We could not send the email. Try again later.", 503)

    monkeypatch.setattr(mailer, "send_email", broken)
    r = await client.post("/api/auth/signup", json=signup_body(admin_invite))
    assert r.status_code == 503 and r.json()["error"]["code"] == "email_failed"
    assert await UserRepo(db).by_email("ravi@x.in") is None


async def test_send_email_turns_smtp_errors_into_app_error(monkeypatch):
    async def refuse(*args, **kwargs):
        raise ConnectionRefusedError

    monkeypatch.setattr(aiosmtplib, "send", refuse)
    with pytest.raises(AppError) as e:
        await real_send_email("a@b.com", "Hi", "text")
    assert e.value.code == "email_failed" and e.value.status == 503


async def test_same_invite_used_concurrently_only_one_succeeds():
    # Real separate sessions (no shared rolled-back transaction), so the two sign-ups truly race.
    emails = ["race0@x.in", "race1@x.in", "race-admin@x.in"]
    async with SessionLocal() as s:
        admin = await UserRepo(s).create(emails[2], "x", "Admin", role="admin")
        await s.flush()
        _, token = await InviteService(s).create(admin.id)
        await s.commit()
    try:
        app = create_app()
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            rs = await asyncio.gather(
                *[c.post("/api/auth/signup", json=signup_body(token, e)) for e in emails[:2]]
            )
        assert sorted(r.status_code for r in rs) == [201, 400]
        assert next(r for r in rs if r.status_code == 400).json()["error"]["code"] == (
            "invite_invalid"
        )
    finally:
        async with SessionLocal() as s:
            await s.execute(delete(User).where(User.email.in_(map(normalize_email, emails))))
            await s.commit()


async def test_verify_email_sets_verified_and_token_single_use(client, db, signed_up_user, mailer):
    token = token_from(mailer.sent[-1][2])
    r = await client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 200
    user = await UserRepo(db).by_email("ravi@x.in")
    await db.refresh(user)
    assert user.email_verified_at is not None
    r = await client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 400 and r.json()["error"]["code"] == "token_invalid"


async def test_verification_token_expires_after_24h(freeze_time, client, signed_up_user, mailer):
    token = token_from(mailer.sent[-1][2])
    freeze_time.shift(timedelta(hours=24, seconds=1))
    r = await client.post("/api/auth/verify-email", json={"token": token})
    assert r.status_code == 400 and r.json()["error"]["code"] == "token_invalid"


async def test_bad_invite_with_existing_email_does_not_reveal_account(client, make_user):
    await make_user(email="taken@x.in")
    r = await client.post("/api/auth/signup", json=signup_body("nope", "taken@x.in"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invite_invalid"
