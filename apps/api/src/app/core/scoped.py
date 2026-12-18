import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession


class UserScopedRepo:
    """Reads and writes rows of one model, always limited to one user's rows.

    Use as UserScopedRepo[Model](session, user_id).
    """

    model: type

    def __class_getitem__(cls, model: type):
        return type(f"UserScopedRepo[{model.__name__}]", (cls,), {"model": model})

    def __init__(self, session: AsyncSession, user_id: uuid.UUID):
        self.session = session
        self.user_id = user_id

    async def get(self, id: uuid.UUID):
        stmt = select(self.model).where(self.model.id == id, self.model.user_id == self.user_id)
        return await self.session.scalar(stmt)

    async def list(self, **filters) -> list:
        stmt = select(self.model).where(self.model.user_id == self.user_id).filter_by(**filters)
        return list(await self.session.scalars(stmt))

    async def add(self, obj):
        obj.user_id = self.user_id
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def delete(self, id: uuid.UUID) -> bool:
        stmt = delete(self.model).where(self.model.id == id, self.model.user_id == self.user_id)
        result = await self.session.execute(stmt)
        return result.rowcount > 0
