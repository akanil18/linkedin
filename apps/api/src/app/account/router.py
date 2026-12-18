from datetime import time
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.activity.models import ActionLog
from app.activity.service import log_action
from app.auth.deps import CurrentUser, Db
from app.auth.router import user_out
from app.auth.sessions import Session, revoke_all_sessions
from app.core import clock
from app.core.errors import AppError
from app.core.security import verify_password
from app.events import publish
from app.invites.models import Invite
from app.notifications.models import Notification
from app.users.models import User
from app.vault.models import Credential

CONSENT_VERSION = "2026-12-18"
HHMM = r"^([01][0-9]|2[0-3]):[0-5][0-9]$"

router = APIRouter(prefix="/api/account")


async def require_consent(user: CurrentUser) -> User:
    """For routes that act on LinkedIn or send email for the user."""
    if user.consent_accepted_at is None:
        raise AppError("consent_required", "Accept the risk notice to continue.", 403)
    return user


class ProfileIn(BaseModel):
    name: str | None = None
    timezone: str | None = None
    work_start: str | None = Field(None, pattern=HHMM)
    work_end: str | None = Field(None, pattern=HHMM)


class DeleteIn(BaseModel):
    password: str


@router.post("/consent")
async def consent(user: CurrentUser, db: Db):
    if user.consent_accepted_at is None:
        user.consent_accepted_at = clock.now()
        await log_action(db, user.id, "account.consent", detail={"version": CONSENT_VERSION})
        await db.commit()
    return {"user": user_out(user)}


@router.patch("/profile")
async def update_profile(body: ProfileIn, user: CurrentUser, db: Db):
    if body.timezone is not None:
        try:
            ZoneInfo(body.timezone)
        except (KeyError, ValueError, OSError):  # unknown name, bad path, folder
            raise AppError("invalid_timezone", "Choose a valid time zone.") from None
    start = time.fromisoformat(body.work_start) if body.work_start else user.work_start
    end = time.fromisoformat(body.work_end) if body.work_end else user.work_end
    if start >= end:
        raise AppError("invalid_hours", "Work start must be before work end.")
    if body.name is not None:
        user.name = body.name
    if body.timezone is not None:
        user.timezone = body.timezone
    user.work_start, user.work_end = start, end
    await db.commit()
    return {"user": user_out(user)}


@router.get("/export")
async def export(user: CurrentUser, db: Db):
    async def fetch(model, where):
        return list(await db.scalars(select(model).where(where).order_by(model.created_at)))

    credentials = await fetch(Credential, Credential.user_id == user.id)
    activity = await fetch(ActionLog, ActionLog.user_id == user.id)
    notifications = await fetch(Notification, Notification.user_id == user.id)
    invites = await fetch(Invite, Invite.created_by == user.id)
    sessions = await fetch(Session, Session.user_id == user.id)
    data = {
        "profile": {
            **user_out(user),
            "created_at": user.created_at,
            "consent_accepted_at": user.consent_accepted_at,
        },
        "credentials": [
            {
                "provider": c.provider,
                "label": c.label,
                "config": c.config,
                "last4": c.last4,
                "status": c.status,
                "created_at": c.created_at,
            }
            for c in credentials
        ],
        "activity": [
            {
                "kind": a.kind,
                "target": a.target,
                "result": a.result,
                "detail": a.detail,
                "created_at": a.created_at,
            }
            for a in activity
        ],
        "notifications": [
            {
                "kind": n.kind,
                "title": n.title,
                "body": n.body,
                "link": n.link,
                "read_at": n.read_at,
                "created_at": n.created_at,
            }
            for n in notifications
        ],
        "invites": [
            {
                "email": i.email,
                "note": i.note,
                "expires_at": i.expires_at,
                "used_at": i.used_at,
                "revoked_at": i.revoked_at,
                "created_at": i.created_at,
            }
            for i in invites
        ],
        "sessions": [
            {
                "created_at": s.created_at,
                "last_seen_at": s.last_seen_at,
                "user_agent": s.user_agent,
                "ip": s.ip,
            }
            for s in sessions
        ],
    }
    return JSONResponse(
        jsonable_encoder(data),
        headers={"Content-Disposition": 'attachment; filename="my-data.json"'},
    )


@router.delete("", status_code=204)
async def delete_account(body: DeleteIn, user: CurrentUser, db: Db):
    if not verify_password(body.password, user.password_hash):
        raise AppError("invalid_credentials", "Wrong password.", 401)
    await revoke_all_sessions(db, user.id)
    await db.delete(user)  # the database cascade removes every row the user owns
    await db.commit()
    await publish(user.id, "account.deleted", {})
    response = Response(status_code=204)
    response.delete_cookie("sid")
    return response
