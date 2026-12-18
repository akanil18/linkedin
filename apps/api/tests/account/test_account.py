import json
from datetime import timedelta

from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.account.router import require_consent
from app.activity.models import ActionLog
from app.activity.service import log_action
from app.auth.sessions import Session
from app.core import clock
from app.core.db import get_session
from app.core.redis import get_redis
from app.core.security import hash_token
from app.invites.models import Invite
from app.invites.service import InviteService
from app.main import create_app
from app.notifications.models import Notification
from app.notifications.service import notify
from app.users.models import EmailToken, User
from app.vault import service as vault
from app.vault.models import Credential

SECRET = "sk-live-SuperSecretValue-9876"


async def seed(db, user):
    """One row in every user-owned table, plus a credential with a known secret."""
    await vault.add_credential(db, user.id, "openai", "Main", SECRET, {"model": "gpt-4o-mini"})
    await notify(db, user.id, "test.hello", "Hello", "Body")
    await log_action(db, user.id, "test.action", detail={"n": 1})
    db.add(
        EmailToken(
            user_id=user.id,
            purpose="verify",
            token_hash=hash_token("raw-email-token"),
            expires_at=clock.now() + timedelta(days=1),
        )
    )
    invite, _ = await InviteService(db).create(user.id, email="friend@x.in")
    await db.commit()
    return invite


async def test_consent_recorded(client, db, login):
    user = await login()
    assert (await client.get("/api/auth/me")).json()["user"]["consent_accepted"] is False
    r = await client.post("/api/account/consent")
    assert r.status_code == 200 and r.json()["user"]["consent_accepted"] is True
    await db.refresh(user)
    assert user.consent_accepted_at is not None
    entry = await db.scalar(
        select(ActionLog).where(ActionLog.user_id == user.id, ActionLog.kind == "account.consent")
    )
    assert entry.detail == {"version": "2026-12-18"}


async def test_require_consent_blocks_until_accepted(db, make_user):
    user = await make_user()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db

    @app.get("/api/test-consent", dependencies=[Depends(require_consent)])
    async def guarded():
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        await c.post("/api/auth/login", json={"email": user.email, "password": "password123"})
        r = await c.get("/api/test-consent")
        assert r.status_code == 403
        assert r.json()["error"] == {
            "code": "consent_required",
            "message": "Accept the risk notice to continue.",
        }
        await c.post("/api/account/consent")
        assert (await c.get("/api/test-consent")).json() == {"ok": True}


async def test_profile_rejects_invalid_timezone_and_inverted_hours(client, login):
    await login()
    for tz in ("Mars/Base", "America", "../etc"):
        r = await client.patch("/api/account/profile", json={"timezone": tz})
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_timezone"
    r = await client.patch("/api/account/profile", json={"work_end": "18:00+05:30"})
    assert r.status_code == 422
    # Inverted against the stored work_end (19:00), so the merged values are checked.
    r = await client.patch("/api/account/profile", json={"work_start": "20:00"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_hours"
    r = await client.patch(
        "/api/account/profile",
        json={
            "name": "Asha",
            "timezone": "Europe/London",
            "work_start": "08:00",
            "work_end": "17:30",
        },
    )
    assert r.status_code == 200
    user = r.json()["user"]
    assert user["name"] == "Asha" and user["timezone"] == "Europe/London"
    assert user["work_start"] == "08:00" and user["work_end"] == "17:30"


async def test_export_contains_own_data_and_no_secrets(client, db, login, make_user):
    user = await login()
    await seed(db, user)
    other = await make_user()
    await notify(db, other.id, "k", "Not mine", "b")
    cred = await db.scalar(select(Credential).where(Credential.user_id == user.id))
    hashes = [user.password_hash, cred.secret_enc, hash_token("raw-email-token")]
    hashes += list(await db.scalars(select(Session.token_hash).where(Session.user_id == user.id)))
    hashes += list(await db.scalars(select(Invite.token_hash).where(Invite.created_by == user.id)))

    r = await client.get("/api/account/export")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    for secret in [SECRET, "SuperSecret", *hashes]:
        assert secret not in r.text
    for key in ("password_hash", "secret_enc", "token_hash"):
        assert key not in r.text

    data = r.json()
    assert data["profile"]["email"] == user.email
    [c] = data["credentials"]
    assert (
        c["provider"] == "openai"
        and c["label"] == "Main"
        and c["config"] == {"model": "gpt-4o-mini"}
    )
    assert [n["title"] for n in data["notifications"]] == ["Hello"]
    assert {a["kind"] for a in data["activity"]} >= {"auth.login", "test.action"}
    assert [i["email"] for i in data["invites"]] == ["friend@x.in"]
    assert len(data["sessions"]) == 1 and "user_agent" in data["sessions"][0]


async def test_delete_removes_all_owned_rows(client, db, login):
    user = await login()
    await seed(db, user)
    pubsub = get_redis().pubsub()
    await pubsub.subscribe(f"events:{user.id}")
    await pubsub.get_message(timeout=1)
    try:
        r = await client.request("DELETE", "/api/account", json={"password": "password123"})
        msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1)
    finally:
        await pubsub.aclose()
    assert r.status_code == 204
    assert 'sid=""' in r.headers["set-cookie"]
    assert json.loads(msg["data"]) == {"type": "account.deleted", "data": {}}

    for model, col in [
        (User, User.id),
        (Session, Session.user_id),
        (Credential, Credential.user_id),
        (ActionLog, ActionLog.user_id),
        (Notification, Notification.user_id),
        (EmailToken, EmailToken.user_id),
        (Invite, Invite.created_by),
    ]:
        count = await db.scalar(select(func.count()).select_from(model).where(col == user.id))
        assert count == 0, model.__tablename__
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_delete_requires_correct_password(client, db, login):
    user = await login()
    r = await client.request("DELETE", "/api/account", json={"password": "wrong-password"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"
    assert await db.get(User, user.id) is not None
    assert (await client.get("/api/auth/me")).status_code == 200
