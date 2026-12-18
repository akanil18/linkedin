from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.sessions import LIFETIME, resolve_session
from app.core.config import get_settings
from app.core.db import get_session
from app.core.errors import AppError
from app.users.models import User

Db = Annotated[AsyncSession, Depends(get_session)]


def set_session_cookie(response: Response, raw: str) -> None:
    response.set_cookie(
        "sid",
        raw,
        max_age=int(LIFETIME.total_seconds()),
        httponly=True,
        secure=get_settings().app_env not in ("dev", "test"),
        samesite="lax",
    )


async def current_user(request: Request, response: Response, db: Db) -> User:
    raw = request.cookies.get("sid")
    user = await resolve_session(db, raw)
    if user is None:
        raise AppError("not_authenticated", "Sign in to continue.", 401)
    set_session_cookie(response, raw)  # keeps the browser cookie in step with the sliding expiry
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise AppError("forbidden", "Only admins can do this.", 403)
    return user
