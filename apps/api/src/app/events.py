import json
import time
import uuid

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import CurrentUser, Db
from app.auth.sessions import resolve_session
from app.core.redis import get_redis

HEARTBEAT_S = 25  # tests shorten this

router = APIRouter()


async def publish(user_id: uuid.UUID, type: str, data: dict) -> None:
    await get_redis().publish(f"events:{user_id}", json.dumps({"type": type, "data": data}))


async def stream(db: AsyncSession, raw_sid: str, user_id: uuid.UUID):
    """Server-sent events for one user; ends at a heartbeat once the session is no longer valid."""
    pubsub = get_redis().pubsub()
    try:
        await pubsub.subscribe(f"events:{user_id}")
        await pubsub.get_message(timeout=1)  # wait until Redis confirms the subscription
        yield ": connected\n\n"
        next_check = time.monotonic() + HEARTBEAT_S
        while True:
            wait = max(next_check - time.monotonic(), 0)
            msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=wait)
            if msg:
                yield f"data: {msg['data'].decode()}\n\n"
            if time.monotonic() >= next_check:
                user = await resolve_session(db, raw_sid)
                await db.commit()  # don't hold a database connection between heartbeats
                if user is None:
                    return
                yield ": ping\n\n"
                next_check = time.monotonic() + HEARTBEAT_S
    finally:
        await pubsub.aclose()


@router.get("/api/events")
async def events(request: Request, user: CurrentUser, db: Db):
    return StreamingResponse(
        stream(db, request.cookies["sid"], user.id), media_type="text/event-stream"
    )
