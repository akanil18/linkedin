import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.events import publish
from app.notifications.models import Notification


async def notify(
    db: AsyncSession, user_id: uuid.UUID, kind: str, title: str, body: str, link: str | None = None
) -> Notification:
    """Save a notification, commit, then tell the user's open pages about it."""
    n = Notification(user_id=user_id, kind=kind, title=title, body=body, link=link)
    db.add(n)
    await db.commit()
    await publish(user_id, "notification.created", {"id": str(n.id)})
    return n
