import re
from datetime import timedelta

from app.core import mailer as mailer_module
from app.core.errors import AppError
from app.core.redis import get_redis


async def request_reset(client, mailer, email):
    r = await client.post("/api/auth/password-reset/request", json={"email": email})
    assert r.status_code == 202
    return re.search(r"/reset-password\?token=(\S+)", mailer.sent[-1][2]).group(1)


async def confirm(client, token, password="newpassword1"):
    return await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "password": password}
    )


async def test_request_returns_202_for_unknown_email_and_sends_nothing(client, mailer, make_user):
    await make_user(email="asha@x.in")
    unknown = await client.post("/api/auth/password-reset/request", json={"email": "nobody@x.in"})
    known = await client.post("/api/auth/password-reset/request", json={"email": " Asha@X.in "})
    assert unknown.status_code == known.status_code == 202
    assert unknown.json() == known.json()
    assert [to for to, _, _ in mailer.sent] == ["asha@x.in"]


async def test_confirm_changes_password_and_revokes_sessions(client, mailer, login):
    user = await login(email="asha@x.in")
    token = await request_reset(client, mailer, "asha@x.in")
    r = await confirm(client, token)
    assert r.status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 401
    old = await client.post(
        "/api/auth/login", json={"email": user.email, "password": "password123"}
    )
    assert old.status_code == 401
    new = await client.post(
        "/api/auth/login", json={"email": user.email, "password": "newpassword1"}
    )
    assert new.status_code == 200


async def test_token_single_use(client, mailer, make_user):
    await make_user(email="asha@x.in")
    token = await request_reset(client, mailer, "asha@x.in")
    assert (await confirm(client, token)).status_code == 200
    r = await confirm(client, token, "otherpassword1")
    assert r.status_code == 400 and r.json()["error"]["code"] == "token_invalid"


async def test_token_expires_after_30_minutes(freeze_time, client, mailer, make_user):
    await make_user(email="asha@x.in")
    token = await request_reset(client, mailer, "asha@x.in")
    freeze_time.shift(timedelta(minutes=31))
    r = await confirm(client, token)
    assert r.status_code == 400 and r.json()["error"]["code"] == "token_invalid"


async def test_weak_new_password_rejected(client, mailer, make_user):
    await make_user(email="asha@x.in")
    token = await request_reset(client, mailer, "asha@x.in")
    r = await confirm(client, token, "short")
    assert r.status_code == 400 and r.json()["error"]["code"] == "weak_password"
    assert (await confirm(client, token)).status_code == 200  # token not spent by the failure


async def test_reset_clears_lockout(client, mailer, make_user):
    await make_user(email="asha@x.in")
    for _ in range(5):
        await client.post("/api/auth/login", json={"email": "asha@x.in", "password": "wrongwrong1"})
    assert await get_redis().exists("login_lock:asha@x.in")
    token = await request_reset(client, mailer, "asha@x.in")
    assert (await confirm(client, token)).status_code == 200
    r = await client.post(
        "/api/auth/login", json={"email": "asha@x.in", "password": "newpassword1"}
    )
    assert r.status_code == 200


async def test_request_returns_202_when_email_fails(client, make_user, monkeypatch):
    await make_user(email="asha@x.in")

    async def failing_send(to, subject, text):
        raise AppError("email_failed", "We could not send the email.", 503)

    monkeypatch.setattr(mailer_module, "send_email", failing_send)
    r = await client.post("/api/auth/password-reset/request", json={"email": "asha@x.in"})
    assert r.status_code == 202
