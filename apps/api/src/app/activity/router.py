from datetime import datetime

from fastapi import APIRouter, Query

from app.activity.service import list_actions
from app.auth.deps import CurrentUser, Db

router = APIRouter(prefix="/api/activity")


@router.get("")
async def my_activity(
    user: CurrentUser,
    db: Db,
    kind: str | None = None,
    before: datetime | None = None,
    limit: int = Query(50, ge=1, le=100),
):
    return {"activity": await list_actions(db, user.id, kind, before, limit)}
