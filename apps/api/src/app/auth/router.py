from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service
from app.core.db import get_session
from app.users.models import User

router = APIRouter(prefix="/api/auth")
Db = Annotated[AsyncSession, Depends(get_session)]


class SignupIn(BaseModel):
    invite_token: str
    email: str
    password: str
    name: str


class TokenIn(BaseModel):
    token: str


def user_out(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "email_verified": user.email_verified_at is not None,
    }


@router.post("/signup", status_code=201)
async def signup(body: SignupIn, session: Db):
    user = await service.signup(session, body.invite_token, body.email, body.password, body.name)
    return {"user": user_out(user)}


@router.post("/verify-email")
async def verify_email(body: TokenIn, session: Db):
    await service.verify_email(session, body.token)
    return {"ok": True}
