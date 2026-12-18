import uuid

import pytest
from sqlalchemy import func, select

from app.admin.cli import create_admin
from app.auth.sessions import Session, create_session, resolve_session
from app.core.errors import AppError
from app.core.security import verify_password

SOME_ID = uuid.uuid4()
ADMIN_ROUTES = [
    ("GET", "/api/admin/users"),
    ("POST", f"/api/admin/users/{SOME_ID}/suspend"),
    ("POST", f"/api/admin/users/{SOME_ID}/reactivate"),
    ("DELETE", f"/api/admin/users/{SOME_ID}"),
    ("GET", "/api/admin/invites"),
    ("POST", "/api/admin/invites"),
    ("POST", f"/api/admin/invites/{SOME_ID}/revoke"),
    ("GET", "/api/admin/settings"),
    ("PATCH", "/api/admin/settings"),
]


@pytest.mark.parametrize(("method", "path"), ADMIN_ROUTES)
async def test_non_admin_gets_403_on_admin_routes(client, login, method, path):
    await login()
    body = {} if method in ("POST", "PATCH") else None
    r = await client.request(method, path, json=body)
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"


async def test_create_invite_returns_link_once_and_list_hides_token(client, login):
    await login(role="admin")
    r = await client.post("/api/admin/invites", json={"email": " Asha@X.in ", "note": "friend"})
    assert r.status_code == 201
    link = r.json()["link"]
    assert link.startswith("http://localhost:3000/signup?invite=")
    token = link.split("invite=")[1]
    assert r.json()["invite"]["email"] == "asha@x.in"

    listed = (await client.get("/api/admin/invites")).json()["invites"]
    assert len(listed) == 1 and listed[0]["note"] == "friend"
    assert "token" not in listed[0] and "token_hash" not in listed[0]
    assert token not in str(listed)

    invite_id = listed[0]["id"]
    r = await client.post(f"/api/admin/invites/{invite_id}/revoke")
    assert r.status_code == 200
    listed = (await client.get("/api/admin/invites")).json()["invites"]
    assert listed[0]["revoked_at"] is not None


async def test_users_list_filters_by_query_and_status(client, login, make_user):
    await login(role="admin", email="admin@x.in")
    await make_user(email="asha@x.in", name="Asha")
    await make_user(email="ravi@x.in", name="Ravi", status="suspended")
    r = await client.get("/api/admin/users", params={"query": "ASHA"})
    assert [u["email"] for u in r.json()["users"]] == ["asha@x.in"]
    r = await client.get("/api/admin/users", params={"status": "suspended"})
    assert [u["email"] for u in r.json()["users"]] == ["ravi@x.in"]


async def test_suspend_revokes_sessions_immediately(client, login, make_user, db):
    await login(role="admin")
    target = await make_user()
    raw = await create_session(db, target.id, None, None)
    r = await client.post(f"/api/admin/users/{target.id}/suspend")
    assert r.status_code == 200 and r.json()["user"]["status"] == "suspended"
    assert await resolve_session(db, raw) is None
    count = await db.scalar(select(func.count()).where(Session.user_id == target.id))
    assert count == 0
    r = await client.post(f"/api/admin/users/{target.id}/reactivate")
    assert r.json()["user"]["status"] == "active"


async def test_admin_cannot_suspend_self(client, login):
    admin = await login(role="admin")
    for method, path in [
        ("POST", f"/api/admin/users/{admin.id}/suspend"),
        ("DELETE", f"/api/admin/users/{admin.id}"),
    ]:
        r = await client.request(method, path)
        assert r.status_code == 400 and r.json()["error"]["code"] == "cannot_modify_self"


async def test_delete_user_and_unknown_id(client, login, make_user, db):
    await login(role="admin")
    target = await make_user()
    r = await client.delete(f"/api/admin/users/{target.id}")
    assert r.status_code == 200
    r = await client.delete(f"/api/admin/users/{target.id}")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


async def test_settings_get_and_patch(client, login):
    await login(role="admin")
    r = await client.get("/api/admin/settings")
    assert r.json()["settings"]["browser_concurrency"] == 3
    assert r.json()["settings"]["hard_max"]["likes"] == 80
    r = await client.patch(
        "/api/admin/settings",
        json={"require_proxy_for_linkedin": True, "hard_max": {"likes": 40}},
    )
    s = r.json()["settings"]
    assert r.status_code == 200 and s["require_proxy_for_linkedin"] is True
    assert s["hard_max"]["likes"] == 40 and s["hard_max"]["posts"] == 2
    assert s["enabled_job_boards"] == ["linkedin", "naukri", "indeed", "google"]


@pytest.mark.parametrize(
    "body",
    [
        {"hard_max": {"tweets": 5}},
        {"hard_max": {"likes": 0}},
        {"enabled_job_boards": ["monster"]},
        {"browser_concurrency": 0},
    ],
)
async def test_settings_patch_rejects_unknown_hard_max_keys(client, login, body):
    await login(role="admin")
    r = await client.patch("/api/admin/settings", json=body)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


async def test_cli_create_admin_creates_verified_admin(db):
    user = await create_admin(db, " Boss@X.in ", "Boss", "longenough1")
    assert (user.email, user.role) == ("boss@x.in", "admin")
    assert user.email_verified_at is not None
    assert verify_password("longenough1", user.password_hash)
    with pytest.raises(AppError) as e:
        await create_admin(db, "boss@x.in", "Again", "longenough1")
    assert e.value.code == "email_taken"
    with pytest.raises(AppError) as e:
        await create_admin(db, "new@x.in", "New", "short")
    assert e.value.code == "weak_password"
