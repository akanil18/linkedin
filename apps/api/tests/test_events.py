import json

from app import events
from app.core.redis import get_redis


async def test_sse_delivers_only_own_events(client, db, login, make_user):
    user = await login()
    other = await make_user()
    stream = events.stream(db, client.cookies["sid"], user.id)
    try:
        assert await anext(stream) == ": connected\n\n"
        await events.publish(other.id, "test.event", {"for": "other"})
        await events.publish(user.id, "test.event", {"for": "me"})
        chunk = await anext(stream)
    finally:
        await stream.aclose()
    assert chunk.startswith("data: ") and chunk.endswith("\n\n")
    assert json.loads(chunk[6:]) == {"type": "test.event", "data": {"for": "me"}}


async def test_sse_stream_closes_after_suspension(client, db, login, monkeypatch):
    monkeypatch.setattr(events, "HEARTBEAT_S", 0.05)
    user = await login()
    stream = events.stream(db, client.cookies["sid"], user.id)
    assert await anext(stream) == ": connected\n\n"
    assert await anext(stream) == ": ping\n\n"  # session still valid

    pubsub = get_redis().pubsub()  # a second listener, to see the event deterministically
    await pubsub.subscribe(f"events:{user.id}")
    await pubsub.get_message(timeout=1)
    await login(role="admin")
    r = await client.post(f"/api/admin/users/{user.id}/suspend")
    assert r.status_code == 200
    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1)
    await pubsub.aclose()
    assert json.loads(msg["data"]) == {"type": "account.suspended", "data": {}}

    rest = [chunk async for chunk in stream]  # ends at the next heartbeat
    assert rest in ([], ['data: {"type": "account.suspended", "data": {}}\n\n'])


async def test_events_endpoint_needs_login(client):
    r = await client.get("/api/events")
    assert r.status_code == 401
