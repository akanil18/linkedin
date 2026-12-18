import json

from app.core.redis import get_redis
from app.notifications.service import notify


async def test_notify_creates_row_and_publishes_event(client, db, login):
    user = await login()
    pubsub = get_redis().pubsub()
    await pubsub.subscribe(f"events:{user.id}")
    await pubsub.get_message(timeout=1)  # subscribe confirmation
    try:
        n = await notify(db, user.id, "test.hello", "Hello", "Body text", link="/x")
        msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1)
    finally:
        await pubsub.aclose()
    event = json.loads(msg["data"])
    assert event == {"type": "notification.created", "data": {"id": str(n.id)}}

    r = await client.get("/api/notifications")
    [item] = r.json()["notifications"]
    assert item["title"] == "Hello" and item["link"] == "/x" and item["read_at"] is None


async def test_mark_read_and_read_all_are_user_scoped(client, db, login, make_user):
    me = await login()
    other = await make_user()
    n1 = await notify(db, me.id, "k", "One", "b")
    await notify(db, me.id, "k", "Two", "b")
    theirs = await notify(db, other.id, "k", "Theirs", "b")

    r = await client.post(f"/api/notifications/{theirs.id}/read")
    assert r.status_code == 404
    r = await client.post(f"/api/notifications/{n1.id}/read")
    assert r.status_code == 200
    r = await client.get("/api/notifications", params={"unread": "true"})
    assert [n["title"] for n in r.json()["notifications"]] == ["Two"]

    r = await client.post("/api/notifications/read-all")
    assert r.status_code == 200
    r = await client.get("/api/notifications", params={"unread": "true"})
    assert r.json()["notifications"] == []
    await db.refresh(theirs)
    assert theirs.read_at is None
