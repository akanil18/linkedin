import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import normalize_email
from app.users.models import User


class UserRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == normalize_email(email)))

    async def by_id(self, id: uuid.UUID) -> User | None:
        return await self.session.get(User, id)

    async def create(self, email: str, password_hash: str, name: str, role: str = "user") -> User:
        user = User(email=normalize_email(email), password_hash=password_hash, name=name, role=role)
        try:
            async with self.session.begin_nested():
                self.session.add(user)
        except IntegrityError:
            raise AppError(
                "email_taken", "An account with this email already exists.", 409
            ) from None
        return user
