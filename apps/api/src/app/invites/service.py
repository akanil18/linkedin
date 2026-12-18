import uuid
from datetime import datetime

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.errors import AppError
from app.core.security import hash_token, new_token, normalize_email
from app.invites.models import Invite


def _usable(raw_token: str, email: str) -> list:
    now = clock.now()
    return [
        Invite.token_hash == hash_token(raw_token),
        Invite.used_at.is_(None),
        Invite.revoked_at.is_(None),
        or_(Invite.expires_at.is_(None), Invite.expires_at > now),
        or_(Invite.email.is_(None), Invite.email == normalize_email(email)),
    ]


class InviteService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        created_by: uuid.UUID,
        email: str | None = None,
        note: str | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[Invite, str]:
        token = new_token()
        invite = Invite(
            token_hash=hash_token(token),
            created_by=created_by,
            email=normalize_email(email) if email else None,
            note=note,
            expires_at=expires_at,
        )
        self.session.add(invite)
        await self.session.flush()
        return invite, token

    async def check(self, raw_token: str, email: str) -> None:
        """Raise invite_invalid unless the invite is usable now (does not use it)."""
        if await self.session.scalar(select(Invite.id).where(*_usable(raw_token, email))) is None:
            raise AppError("invite_invalid", "This invite link is invalid, used or expired.")

    async def consume(self, raw_token: str, email: str, user_id: uuid.UUID) -> None:
        # One atomic UPDATE: of two concurrent sign-ups only one can match used_at IS NULL.
        stmt = (
            update(Invite)
            .where(*_usable(raw_token, email))
            .values(used_by=user_id, used_at=clock.now())
            .returning(Invite.id)
        )
        if await self.session.scalar(stmt) is None:
            raise AppError("invite_invalid", "This invite link is invalid, used or expired.")

    async def revoke(self, id: uuid.UUID) -> None:
        stmt = (
            update(Invite)
            .where(Invite.id == id, Invite.revoked_at.is_(None))
            .values(revoked_at=clock.now())
        )
        await self.session.execute(stmt)
