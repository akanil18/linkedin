import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.activity.models import ActionLog


async def log_action(
    db: AsyncSession,
    user_id: uuid.UUID,
    kind: str,
    target: str | None = None,
    result: str = "ok",
    detail: dict | None = None,
) -> ActionLog:
    """Add an entry to the user's activity log; the caller commits."""
    entry = ActionLog(user_id=user_id, kind=kind, target=target, result=result, detail=detail or {})
    db.add(entry)
    await db.flush()
    return entry


async def list_actions(
    db: AsyncSession,
    user_id: uuid.UUID | None,
    kind: str | None,
    before: datetime | None,
    limit: int,
) -> list[dict]:
    """Newest first; pass the last entry's created_at as `before` for the next page."""
    stmt = select(ActionLog).order_by(ActionLog.created_at.desc()).limit(limit)
    if user_id:
        stmt = stmt.where(ActionLog.user_id == user_id)
    if kind:
        stmt = stmt.where(ActionLog.kind == kind)
    if before:
        stmt = stmt.where(ActionLog.created_at < before)
    return [
        {
            "id": str(a.id),
            "user_id": str(a.user_id),
            "kind": a.kind,
            "target": a.target,
            "result": a.result,
            "detail": a.detail,
            "created_at": a.created_at,
        }
        for a in await db.scalars(stmt)
    ]
