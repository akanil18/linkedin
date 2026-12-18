from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.activity.service import log_action
from app.auth import service
from app.auth.deps import CurrentUser, Db, set_session_cookie
from app.auth.sessions import revoke_all_sessions, revoke_session
from app.users.models import User

router = APIRouter(prefix="/api/auth")


class SignupIn(BaseModel):
    invite_token: str
    email: str
    password: str
    name: str


class LoginIn(BaseModel):
    email: str
    password: str


class TokenIn(BaseModel):
    token: str


class ResetRequestIn(BaseModel):
    email: str


class ResetConfirmIn(BaseModel):
    token: str
    password: str


def user_out(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "email_verified": user.email_verified_at is not None,
        "consent_accepted": user.consent_accepted_at is not None,
        "timezone": user.timezone,
        "work_start": user.work_start.strftime("%H:%M"),
        "work_end": user.work_end.strftime("%H:%M"),
    }


@router.post("/signup", status_code=201)
async def signup(body: SignupIn, session: Db):
    user = await service.signup(session, body.invite_token, body.email, body.password, body.name)
    await log_action(session, user.id, "auth.signup")
    await session.commit()
    return {"user": user_out(user)}


@router.post("/verify-email")
async def verify_email(body: TokenIn, session: Db):
    await service.verify_email(session, body.token)
    return {"ok": True}


@router.post("/login")
async def login(body: LoginIn, request: Request, response: Response, session: Db):
    ip = request.client.host if request.client else None
    user, raw = await service.login(
        session, body.email, body.password, ip, request.headers.get("user-agent")
    )
    await log_action(session, user.id, "auth.login", detail={"ip": ip})
    await session.commit()
    set_session_cookie(response, raw)
    return {"user": user_out(user)}


@router.post("/logout")
async def logout(request: Request, response: Response, session: Db):
    if raw := request.cookies.get("sid"):
        await revoke_session(session, raw)
    response.delete_cookie("sid")
    return {"ok": True}


@router.post("/logout-all")
async def logout_all(user: CurrentUser, request: Request, session: Db):
    await revoke_all_sessions(session, user.id, except_raw=request.cookies.get("sid"))
    return {"ok": True}


@router.post("/password-reset/request", status_code=202)
async def password_reset_request(body: ResetRequestIn, request: Request, session: Db):
    ip = request.client.host if request.client else None
    await service.request_password_reset(session, body.email, ip)
    return {"ok": True}


@router.post("/password-reset/confirm")
async def password_reset_confirm(body: ResetConfirmIn, session: Db):
    user_id = await service.confirm_password_reset(session, body.token, body.password)
    await log_action(session, user_id, "auth.password_reset")
    await session.commit()
    return {"ok": True}


@router.get("/me")
async def me(user: CurrentUser):
    return {"user": user_out(user)}
