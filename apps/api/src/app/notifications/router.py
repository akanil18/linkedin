import uuid

from fastapi import APIRouter
from sqlalchemy import select, update

from app.auth.deps import CurrentUser, Db
from app.core import clock
from app.core.errors import AppError
from app.notifications.models import Notification

router = APIRouter(prefix="/api/notifications")


def notification_out(n: Notification) -> dict:
    return {
        "id": str(n.id),
        "kind": n.kind,
        "title": n.title,
        "body": n.body,
        "link": n.link,
        "read_at": n.read_at,
        "created_at": n.created_at,
    }


@router.get("")
async def list_notifications(user: CurrentUser, db: Db, unread: bool = False):
    stmt = (
        select(Notification)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
    )
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    return {"notifications": [notification_out(n) for n in await db.scalars(stmt)]}


@router.post("/read-all")
async def read_all(user: CurrentUser, db: Db):
    await db.execute(
        update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=clock.now())
    )
    await db.commit()
    return {"ok": True}


@router.post("/{id}/read")
async def read_one(id: uuid.UUID, user: CurrentUser, db: Db):
    n = await db.get(Notification, id)
    if n is None or n.user_id != user.id:
        raise AppError("not_found", "Not found.", 404)
    n.read_at = n.read_at or clock.now()
    await db.commit()
    return {"notification": notification_out(n)}
