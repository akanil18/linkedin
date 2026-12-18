import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, PositiveInt
from sqlalchemy import or_, select

from app.activity.service import list_actions
from app.admin.settings import PlatformSettings, get_platform_settings
from app.auth.deps import Db, require_admin
from app.auth.router import user_out
from app.auth.sessions import revoke_all_sessions
from app.core.config import get_settings
from app.core.errors import AppError
from app.events import publish
from app.invites.models import Invite
from app.invites.service import InviteService
from app.users.models import User

Admin = Annotated[User, Depends(require_admin)]
router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])

Board = Literal["linkedin", "naukri", "indeed", "google"]
Action = Literal["connection_requests", "messages", "comments", "likes", "posts", "profile_views"]


class InviteIn(BaseModel):
    email: str | None = None
    note: str | None = None
    expires_at: datetime | None = None


class SettingsPatch(BaseModel):
    require_proxy_for_linkedin: bool | None = None
    browser_concurrency: int | None = Field(None, ge=1)
    enabled_job_boards: list[Board] | None = None
    hard_max: dict[Action, PositiveInt] | None = None


def admin_user_out(user: User) -> dict:
    return {**user_out(user), "status": user.status, "created_at": user.created_at}


def invite_out(invite: Invite) -> dict:
    return {
        "id": str(invite.id),
        "email": invite.email,
        "note": invite.note,
        "expires_at": invite.expires_at,
        "used_by": str(invite.used_by) if invite.used_by else None,
        "used_at": invite.used_at,
        "revoked_at": invite.revoked_at,
        "created_at": invite.created_at,
    }


def settings_out(s: PlatformSettings) -> dict:
    return {
        "require_proxy_for_linkedin": s.require_proxy_for_linkedin,
        "browser_concurrency": s.browser_concurrency,
        "enabled_job_boards": s.enabled_job_boards,
        "hard_max": s.hard_max,
    }


async def target_user(db: Db, id: uuid.UUID, admin: User) -> User:
    if id == admin.id:
        raise AppError("cannot_modify_self", "You can't do this to your own account.")
    user = await db.get(User, id)
    if user is None:
        raise AppError("not_found", "Not found.", 404)
    return user


@router.get("/users")
async def list_users(db: Db, query: str = "", status: str = ""):
    stmt = select(User).order_by(User.created_at).limit(100)
    if query:
        stmt = stmt.where(or_(User.email.ilike(f"%{query}%"), User.name.ilike(f"%{query}%")))
    if status:
        stmt = stmt.where(User.status == status)
    return {"users": [admin_user_out(u) for u in await db.scalars(stmt)]}


@router.post("/users/{id}/suspend")
async def suspend_user(id: uuid.UUID, db: Db, admin: Admin):
    user = await target_user(db, id, admin)
    user.status = "suspended"
    await revoke_all_sessions(db, user.id)  # commits the status change too
    await publish(user.id, "account.suspended", {})
    return {"user": admin_user_out(user)}


@router.post("/users/{id}/reactivate")
async def reactivate_user(id: uuid.UUID, db: Db, admin: Admin):
    user = await target_user(db, id, admin)
    user.status = "active"
    await db.commit()
    return {"user": admin_user_out(user)}


@router.delete("/users/{id}")
async def delete_user(id: uuid.UUID, db: Db, admin: Admin):
    user = await target_user(db, id, admin)
    await revoke_all_sessions(db, user.id)
    await db.delete(user)
    await db.commit()
    return {"ok": True}


@router.get("/activity")
async def all_activity(
    db: Db,
    user_id: uuid.UUID | None = None,
    kind: str | None = None,
    before: datetime | None = None,
    limit: int = Query(50, ge=1, le=100),
):
    return {"activity": await list_actions(db, user_id, kind, before, limit)}


@router.get("/invites")
async def list_invites(db: Db):
    invites = await db.scalars(select(Invite).order_by(Invite.created_at.desc()))
    return {"invites": [invite_out(i) for i in invites]}


@router.post("/invites", status_code=201)
async def create_invite(body: InviteIn, db: Db, admin: Admin):
    invite, token = await InviteService(db).create(admin.id, body.email, body.note, body.expires_at)
    await db.commit()
    link = f"{get_settings().public_base_url}/signup?invite={token}"
    return {"invite": invite_out(invite), "link": link}


@router.post("/invites/{id}/revoke")
async def revoke_invite(id: uuid.UUID, db: Db):
    await InviteService(db).revoke(id)
    await db.commit()
    return {"ok": True}


@router.get("/settings")
async def read_settings(db: Db):
    return {"settings": settings_out(await get_platform_settings(db))}


@router.patch("/settings")
async def update_settings(body: SettingsPatch, db: Db):
    s = await get_platform_settings(db)
    changes = body.model_dump(exclude_none=True)
    if "hard_max" in changes:
        changes["hard_max"] = {**s.hard_max, **changes["hard_max"]}
    for key, value in changes.items():
        setattr(s, key, value)
    await db.commit()
    return {"settings": settings_out(s)}
