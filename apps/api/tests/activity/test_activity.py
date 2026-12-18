from datetime import timedelta

from sqlalchemy import select

from app.activity.models import ActionLog
from app.activity.service import log_action


async def test_login_writes_activity_entry(client, login):
    user = await login()
    r = await client.get("/api/activity")
    assert r.status_code == 200
    [entry] = r.json()["activity"]
    assert entry["kind"] == "auth.login" and entry["result"] == "ok"
    assert entry["user_id"] == str(user.id)


async def test_signup_and_password_reset_write_activity(client, db, signed_up_user, mailer):
    await client.post("/api/auth/password-reset/request", json={"email": "ravi@x.in"})
    token = mailer.sent[-1][2].split("token=")[1].split()[0]
    r = await client.post(
        "/api/auth/password-reset/confirm", json={"token": token, "password": "newpassword1"}
    )
    assert r.status_code == 200
    kinds = await db.scalars(
        select(ActionLog.kind).where(ActionLog.user_id == signed_up_user["id"])
    )
    assert sorted(kinds) == ["auth.password_reset", "auth.signup"]


async def test_activity_is_user_scoped_and_paginated(client, db, login, make_user, freeze_time):
    me = await login()
    other = await make_user()
    for i in range(3):
        freeze_time.shift(timedelta(minutes=1))
        await log_action(db, me.id, "test.thing", target=f"t{i}", detail={"n": i})
    await log_action(db, other.id, "test.thing", target="theirs")
    await db.commit()

    r = await client.get("/api/activity", params={"kind": "test.thing", "limit": 2})
    page1 = r.json()["activity"]
    assert [e["target"] for e in page1] == ["t2", "t1"]
    assert page1[0]["detail"] == {"n": 2}

    before = page1[-1]["created_at"]
    r = await client.get("/api/activity", params={"kind": "test.thing", "before": before})
    assert [e["target"] for e in r.json()["activity"]] == ["t0"]

    r = await client.get("/api/activity", params={"limit": 101})
    assert r.status_code == 422


async def test_admin_activity_lists_all_users_and_non_admin_gets_403(client, db, login, make_user):
    a, b = await make_user(), await make_user()
    await log_action(db, a.id, "test.thing")
    await log_action(db, b.id, "test.thing", result="failed")
    await db.commit()

    await login()
    r = await client.get("/api/admin/activity")
    assert r.status_code == 403

    await login(role="admin")
    r = await client.get("/api/admin/activity", params={"kind": "test.thing"})
    assert {e["user_id"] for e in r.json()["activity"]} == {str(a.id), str(b.id)}
    r = await client.get("/api/admin/activity", params={"user_id": str(b.id)})
    [entry] = r.json()["activity"]
    assert entry["result"] == "failed"
