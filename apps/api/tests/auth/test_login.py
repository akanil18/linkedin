from datetime import timedelta

from httpx import ASGITransport, AsyncClient

from app.auth import service
from app.core.db import get_session
from app.core.redis import get_redis
from app.main import create_app


def creds(email, password="password123"):
    return {"email": email, "password": password}


async def test_login_sets_httponly_samesite_lax_cookie(client, make_user):
    user = await make_user(email="asha@x.in")
    r = await client.post("/api/auth/login", json=creds(" Asha@X.in "))
    assert r.status_code == 200 and r.json()["user"]["email"] == "asha@x.in"
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("sid=") and "httponly" in cookie and "samesite=lax" in cookie
    assert "max-age=2592000" in cookie
    me = await client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["id"] == str(user.id) and me.json()["user"]["email_verified"] is False


async def test_me_without_session_is_401(client):
    r = await client.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated"


async def test_wrong_email_and_wrong_password_look_identical(client, make_user, monkeypatch):
    await make_user(email="asha@x.in")
    checks = []
    real_verify = service.verify_password
    monkeypatch.setattr(
        service, "verify_password", lambda p, h: checks.append(h) or real_verify(p, h)
    )
    wrong_password = await client.post("/api/auth/login", json=creds("asha@x.in", "wrongwrong1"))
    wrong_email = await client.post("/api/auth/login", json=creds("nobody@x.in"))
    assert wrong_password.status_code == wrong_email.status_code == 401
    assert wrong_password.json() == wrong_email.json()
    assert wrong_email.json()["error"]["code"] == "invalid_credentials"
    assert len(checks) == 2  # a password hash is checked even for an unknown email


async def test_five_failures_lock_account_for_15_minutes(client, make_user):
    await make_user(email="asha@x.in")
    for _ in range(4):
        r = await client.post("/api/auth/login", json=creds("asha@x.in", "wrongwrong1"))
        assert r.status_code == 401
    r = await client.post("/api/auth/login", json=creds("asha@x.in", "wrongwrong1"))
    assert r.status_code == 429 and r.json()["error"]["code"] == "account_locked"
    r = await client.post("/api/auth/login", json=creds(" Asha@X.in "))
    assert r.status_code == 429 and r.json()["error"]["code"] == "account_locked"
    assert 890 < await get_redis().ttl("login_lock:asha@x.in") <= 900
    await get_redis().delete("login_lock:asha@x.in")  # as if the 15 minutes had passed
    r = await client.post("/api/auth/login", json=creds("asha@x.in"))
    assert r.status_code == 200


async def test_unknown_email_also_locks_after_five_attempts(client):
    codes = []
    for _ in range(6):
        r = await client.post("/api/auth/login", json=creds("nobody@x.in"))
        codes.append(r.json()["error"]["code"])
    assert codes == ["invalid_credentials"] * 4 + ["account_locked"] * 2


async def test_ip_rate_limit_after_10_attempts(client):
    for i in range(10):
        r = await client.post("/api/auth/login", json=creds(f"nobody{i}@x.in"))
        assert r.status_code == 401
    r = await client.post("/api/auth/login", json=creds("nobody10@x.in"))
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


async def test_logout_ends_session(client, login):
    await login()
    assert (await client.post("/api/auth/logout")).status_code == 200
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_logout_all_revokes_other_sessions(client, db, login):
    user = await login()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        r = await other.post("/api/auth/login", json=creds(user.email))
        assert r.status_code == 200
        assert (await client.post("/api/auth/logout-all")).status_code == 200
        assert (await other.get("/api/auth/me")).status_code == 401
    assert (await client.get("/api/auth/me")).status_code == 200


async def test_suspended_user_session_rejected_on_next_request(client, db, login):
    user = await login()
    user.status = "suspended"
    await db.commit()
    r = await client.get("/api/auth/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "not_authenticated"


async def test_session_expires_after_30_days_unless_used(freeze_time, client, login):
    await login()
    freeze_time.shift(timedelta(days=20))
    assert (await client.get("/api/auth/me")).status_code == 200  # slides the expiry
    freeze_time.shift(timedelta(days=20))
    assert (await client.get("/api/auth/me")).status_code == 200
    freeze_time.shift(timedelta(days=31))
    assert (await client.get("/api/auth/me")).status_code == 401
